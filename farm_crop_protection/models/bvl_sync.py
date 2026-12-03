"""Targeted, idempotent sync from the BVL PSM-DB REST API (Oracle ORDS).

API: https://psm-api.bvl.bund.de/ords/psm/api-v1/<endpoint>/  (monthly data,
same content as the BVL Access dump). Responses: {"items": [...], "hasMore": bool,
"limit", "offset", ...}. Only products with an approval number on an Odoo product
and the crop codes used on crop products are fetched.
"""
import logging

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DEFAULT_URL = "https://psm-api.bvl.bund.de/ords/psm/api-v1"
PAGE = 500


def _date(value):
    return fields.Date.to_date(value[:10]) if value else False


class FarmPppBvl(models.AbstractModel):
    _name = "farm.ppp.bvl"
    _description = "BVL PSM-DB client"

    # ------------------------------------------------------------------ transport
    @api.model
    def _base_url(self):
        return (self.env["ir.config_parameter"].sudo().get_str(
            "farm_crop_protection.bvl_url") or DEFAULT_URL).rstrip("/")

    @api.model
    def _get(self, endpoint, **params):
        """All items of one endpoint, following ORDS paging. Tests patch this."""
        import requests  # noqa: PLC0415  (only needed when really syncing)
        url = "%s/%s/" % (self._base_url(), endpoint)
        items, offset = [], 0
        while True:
            try:
                resp = requests.get(url, params=dict(params, offset=offset, limit=PAGE), timeout=60)
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                raise UserError(_("BVL database not reachable (%(url)s): %(err)s", url=url, err=exc)) from exc
            batch = data.get("items") or []
            items.extend(batch)
            if not data.get("hasMore") or not batch:
                return items
            offset += len(batch)

    # ------------------------------------------------------------------ sync
    @api.model
    def _set_config_parameter(self, key, value):
        """Set a parameter safely when two BVL syncs start at the same time.

        ir.config_parameter.set_str() performs a read-then-create for missing
        keys. Concurrent cron/manual syncs can both observe a missing key and
        race on the unique key constraint. Isolate that insert in a savepoint;
        if the other transaction won, update its row instead.
        """
        params = self.env["ir.config_parameter"].sudo()
        try:
            with self.env.cr.savepoint():
                params.set_str(key, value)
        except psycopg2.IntegrityError:
            parameter = params.search([("key", "=", key)], limit=1)
            if not parameter:
                raise
            parameter.write({"value": value})

    @api.model
    def sync_all(self):
        """Cron / button: refresh every product the farm uses and the crop tree
        above every crop it grows."""
        kennrs = sorted(set(filter(None, (
            n.strip() for n in self.env["product.template"].with_context(active_test=False).search(
                [("farm_ppp_approval_number", "!=", False)]).mapped("farm_ppp_approval_number")))))
        crops = sorted(set(filter(None, self.env["product.template"].with_context(active_test=False).search(
            [("farm_eppo_code", "!=", False)]).mapped("farm_eppo_code"))))
        errors = self.sync_products(kennrs)
        self.sync_crop_tree(crops)
        stand = self._get("stand")
        if stand:
            self._set_config_parameter(
                "farm_crop_protection.bvl_stand", (stand[0].get("datum") or stand[0].get("DATUM") or "")[:10])
        self._set_config_parameter(
            "farm_crop_protection.last_sync", fields.Datetime.to_string(fields.Datetime.now()))
        self._set_config_parameter("farm_crop_protection.last_sync_errors", "; ".join(errors))
        _logger.info("BVL sync: %s products, %s crops, %s errors", len(kennrs), len(crops), len(errors))
        return True

    @staticmethod
    def _v(row, key):
        """ORDS returns lower-case keys; the OpenAPI spec lists them upper-case."""
        return row.get(key.lower(), row.get(key))

    @api.model
    def sync_products(self, kennrs):
        """Each approval number in its own savepoint: one failing product (network,
        bad data) does not roll back the others. Returns the error messages."""
        errors = []
        for kennr in kennrs:
            try:
                with self.env.cr.savepoint():
                    self._sync_product(kennr)
            except Exception as exc:  # noqa: BLE001
                _logger.warning("BVL sync of %s failed: %s", kennr, exc)
                errors.append("%s: %s" % (kennr, exc))
        return errors

    @api.model
    def _sync_product(self, kennr):
        Product = self.env["farm.ppp.product"].sudo()
        now = fields.Datetime.now()
        v = self._v
        rows = self._get("mittel", kennr=kennr)
        expired = False
        if not rows:
            rows = self._get("mittel_abgelaufen", kennr=kennr)
            expired = bool(rows)
        if not rows:
            _logger.warning("BVL: approval number %s not found", kennr)
            return False
        row = rows[0]
        vals = {
            "kennr": kennr,
            "name": v(row, "MITTELNAME"),
            "formulation": v(row, "FORMULIERUNG_ART"),
            "approval_start": _date(v(row, "ZUL_ERSTMALIG_AM")),
            "approval_end": _date(v(row, "ZUL_ENDE")),
            "use_up_until": _date(v(row, "AUFBRAUCHFRIST")),
            "expired": expired,
            "last_sync": now,
        }
        product = Product.search([("kennr", "=", kennr)], limit=1)
        if product:
            product.write(vals)
        else:
            product = Product.create(vals)
        self._sync_uses(product)
        return True

    @api.model
    def _sync_uses(self, product):
        Use = self.env["farm.ppp.use"].sudo()
        v = self._v
        seen = Use
        for row in self._get("awg", kennr=product.kennr):
            awg_id = v(row, "AWG_ID")
            zul = self._get("awg_zulassung", awg_id=awg_id)
            vals = {
                "awg_id": awg_id,
                "ppp_product_id": product.id,
                "area_code": v(row, "ANWENDUNGSBEREICH"),
                "technique": v(row, "ANWENDUNGSTECHNIK"),
                "purpose": v(row, "WIRKUNGSBEREICH"),
                "crop_text": v(row, "KULTUR_ERL"),
                "target_text": v(row, "SCHADORG_ERL"),
                # live API (2026): ANWENDUNGEN_MAX_JE_VEGETATION and _ANZ_JE_BEFALL; _JE_KULTUR is not delivered
                "max_per_crop": int(v(row, "ANWENDUNGEN_MAX_JE_KULTUR")
                                    or v(row, "ANWENDUNGEN_MAX_JE_VEGETATION") or 0),
                "max_per_season": int(v(row, "ANWENDUNGEN_MAX_JE_VEGETATION") or 0),
                "max_per_infestation": int(v(row, "ANWENDUNGEN_ANZ_JE_BEFALL") or 0),
                "bbch_from": (v(row, "STADIUM_KULTUR_VON") or "").strip() or False,
                "bbch_to": (v(row, "STADIUM_KULTUR_BIS") or "").strip() or False,
                "interval_from": float(v(row, "AW_ABSTAND_VON") or 0),
                "interval_to": float(v(row, "AW_ABSTAND_BIS") or 0),
                "interval_unit": v(row, "AW_ABSTAND_EINHEIT"),
                "approval_end": _date(v(zul[0], "ZUL_ENDE")) if zul else False,
            }
            vals["active"] = True
            use = Use.with_context(active_test=False).search([("awg_id", "=", awg_id)], limit=1)
            if use:
                use.write(vals)
                use.crop_ids.unlink()
                use.dose_ids.unlink()
                use.wait_ids.unlink()
            else:
                use = Use.create(vals)
            use.write({
                "crop_ids": [(0, 0, {"crop_code": v(c, "KULTUR"), "excluded": v(c, "AUSGENOMMEN") == "J"})
                             for c in self._get("awg_kultur", awg_id=awg_id)],
                "dose_ids": [(0, 0, {
                    "sequence": int(v(d, "SORTIER_NR") or 0),
                    "condition": (v(d, "AUFWANDBEDINGUNG") or "").strip() or False,
                    "max_amount": float(v(d, "M_AUFWAND") or 0),
                    "unit": v(d, "M_AUFWAND_EINHEIT"),
                    "water_from": float(v(d, "W_AUFWAND_VON") or 0),
                    "water_to": float(v(d, "W_AUFWAND_BIS") or 0),
                    "water_unit": v(d, "W_AUFWAND_EINHEIT"),
                }) for d in self._get("awg_aufwand", awg_id=awg_id)],
                "wait_ids": [(0, 0, self._wait_vals(w)) for w in self._get("awg_wartezeit", awg_id=awg_id)],
            })
            seen |= use
        (product.use_ids - seen).write({"active": False})     # withdrawn by BVL: archive, keep history
        return seen

    @api.model
    def _wait_vals(self, w):
        v = self._v
        nr = str(v(w, "AWG_WARTEZEIT_NR") or "")
        days = v(w, "GESETZT_WARTEZEIT")
        excluded = self._get("awg_wartezeit_ausg_kultur", awg_wartezeit_nr=nr) if nr else []
        return {
            "wait_nr": nr,
            "sequence": int(v(w, "SORTIER_NR") or 0),
            "crop_code": v(w, "KULTUR"),
            "area_code": v(w, "ANWENDUNGSBEREICH"),
            "days": int(days) if days not in (None, "") else 0,
            "days_set": days not in (None, ""),
            "remark": v(w, "GESETZT_WARTEZEIT_BEM"),
            "note": v(w, "ERLAEUTERUNG"),
            "excluded_crop_codes": ",".join(filter(None, (v(e, "KULTUR") for e in excluded))),
        }

    @api.model
    def sync_crop_tree(self, codes):
        """Fetch all ancestors of the given crop codes (kultur_gruppe?kultur=X gives
        the direct parents) and the German names of the codes."""
        Group = self.env["farm.ppp.crop.group"].sudo()
        todo, done = list(codes), set()
        while todo:
            code = todo.pop()
            if code in done:
                continue
            done.add(code)
            # live API: the same parent can be delivered more than once, and another
            # transaction (cron) may insert the pair meanwhile -> dedupe and tolerate
            parents = {self._v(row, "KULTUR_GRUPPE") for row in self._get("kultur_gruppe", kultur=code)} - {None, ""}
            for parent in sorted(parents):
                if not Group.search_count([("crop_code", "=", code), ("group_code", "=", parent)]):
                    try:
                        with self.env.cr.savepoint():
                            Group.create({"crop_code": code, "group_code": parent})
                    except psycopg2.IntegrityError:
                        _logger.info("BVL crop group %s -> %s already exists", code, parent)
                todo.append(parent)
        self._sync_codes(done)
        return done

    @api.model
    def _sync_codes(self, codes):
        Code = self.env["farm.ppp.code"].sudo()
        for code in codes:
            for row in self._get("kode", kode=code, sprache="DE"):
                vals = {"code": code, "list_no": int(self._v(row, "KODELISTE") or 0),
                        "lang": self._v(row, "SPRACHE") or "DE", "text": self._v(row, "KODETEXT"),
                        "blocked": self._v(row, "SPERRE") == "J"}
                existing = Code.search([("code", "=", code), ("list_no", "=", vals["list_no"]),
                                        ("lang", "=", vals["lang"])], limit=1)
                if existing:
                    existing.write(vals)
                else:
                    try:
                        with self.env.cr.savepoint():
                            Code.create(vals)
                    except psycopg2.IntegrityError:      # created meanwhile by another sync
                        _logger.info("BVL code %s/%s already exists", code, vals["list_no"])
