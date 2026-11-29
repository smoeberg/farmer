"""Phase 2b: active substances, conditions of use (Auflagen / Anwendungsbestimmungen)
with distances to surface water, and approved tank mixtures (awg_partner) from the
BVL PSM-DB, plus the checks that use them.

BVL endpoints (bundesAPI OpenAPI spec): wirkstoff, wirkstoff_gehalt, auflagen
(EBENE = approval number or AWG_ID), auflage_redu (reduced distances per drift
reduction class), awg_partner, awg_partner_aufwand, kode (code texts)."""
import re

from odoo import _, api, fields, models

DRIFT_CLASSES = [("50", "50 %"), ("75", "75 %"), ("90", "90 %"), ("95", "95 %"), ("99", "99 %")]
REQUIRED_MIX_WORDS = ("vorgeschrieben", "zwingend", "notwendig", "obligator", "nur in mischung", "pflicht")


def _num(value):
    """First number in a BVL string field ('5', '5 m', '*' -> None)."""
    if value in (None, False, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"\d+(?:[.,]\d+)?", str(value))
    return float(match.group().replace(",", ".")) if match else None


class FarmPppSubstance(models.Model):
    _name = "farm.ppp.substance"
    _description = "Active substance (BVL wirkstoff)"
    _order = "name"

    wirknr = fields.Char("Substance no.", required=True, index=True)
    name = fields.Char(required=True)
    name_en = fields.Char("Name (EN)")
    approved = fields.Boolean("Approved in the EU")
    category = fields.Char()

    _wirknr_unique = models.Constraint("UNIQUE(wirknr)", "Substance exists.")


class FarmPppProductSubstance(models.Model):
    _name = "farm.ppp.product.substance"
    _description = "Active substance content of a plant protection product"

    ppp_product_id = fields.Many2one("farm.ppp.product", required=True, ondelete="cascade", index=True)
    substance_id = fields.Many2one("farm.ppp.substance", required=True, ondelete="restrict")
    variant = fields.Char()
    content = fields.Float(digits=(16, 4))
    unit = fields.Char()
    display = fields.Char(compute="_compute_display")

    @api.depends("substance_id.name", "content", "unit")
    def _compute_display(self):
        for rec in self:
            amount = ("%g %s" % (rec.content, rec.unit or "")).strip() if rec.content else ""
            rec.display = ("%s %s" % (rec.substance_id.name or "", amount)).strip()


class FarmPppCondition(models.Model):
    """One Auflage / Anwendungsbestimmung, on the product (EBENE = approval no.)
    or on one approved use (EBENE = AWG_ID)."""
    _name = "farm.ppp.condition"
    _description = "Condition of use (BVL Auflage)"
    _order = "code"

    ppp_product_id = fields.Many2one("farm.ppp.product", ondelete="cascade", index=True)
    use_id = fields.Many2one("farm.ppp.use", ondelete="cascade", index=True)
    code = fields.Char(required=True, index=True)                       # AUFLAGE
    condition_nr = fields.Char("Condition no.", index=True)             # AUFLAGENR
    text = fields.Char(compute="_compute_text")
    distance_m = fields.Float("Distance (m)")                           # ABSTAND
    reducible = fields.Char("Reduction possible")                       # REDU_ABSTAND
    crop_code = fields.Char("Only for crop")                            # KULTUR
    technique = fields.Char()                                           # ANWENDUNGSTECHNIK
    further_condition = fields.Char()                                   # WEITERE_BEDINGUNG
    is_regulation = fields.Boolean("Anwendungsbestimmung", help="Legally binding condition of use (ANWENDBEST).")
    kind = fields.Selection([("water", "Distance to surface water"), ("terrestrial", "Distance to field margins"),
                             ("other", "Other")], compute="_compute_kind", store=True)

    @api.depends("code")
    def _compute_kind(self):
        for rec in self:
            code = (rec.code or "").upper()
            rec.kind = "water" if code.startswith("NW") else "terrestrial" if code.startswith("NT") else "other"

    def _compute_text(self):
        Code = self.env["farm.ppp.code"]
        for rec in self:
            rec.text = Code.text_for(rec.code)

    def required_distance(self, drift_class):
        """Distance (m) that applies with equipment of ``drift_class`` (None = no
        drift-reducing equipment). Returns (metres or None if not determinable, note)."""
        self.ensure_one()
        if not drift_class:
            return self.distance_m, ""
        best, note = self.distance_m, ""
        rows = self.env["farm.ppp.condition.reduction"].search([("condition_nr", "=", self.condition_nr)])
        for row in rows:
            category = _num(row.category)
            if category is None or category > float(drift_class):
                continue
            value = _num(row.reduced)
            if value is None:
                note = _("reduced distance '%(v)s' for %(c)s %% equipment (Landesrecht / label)",
                         v=row.reduced, c=row.category)
                continue
            if value < best:
                best = value
        return best, note


class FarmPppConditionReduction(models.Model):
    _name = "farm.ppp.condition.reduction"
    _description = "Reduced distance with drift-reducing equipment (BVL auflage_redu)"

    condition_nr = fields.Char(required=True, index=True)               # AUFLAGENR
    category = fields.Char("Drift reduction class", required=True)      # KATEGORIE
    reduced = fields.Char("Reduced distance")                           # REDU_ABSTAND


class FarmPppUsePartner(models.Model):
    _name = "farm.ppp.use.partner"
    _description = "Tank mix partner of an approved use (BVL awg_partner)"

    use_id = fields.Many2one("farm.ppp.use", required=True, ondelete="cascade", index=True)
    partner_kennr = fields.Char("Partner approval no.", required=True, index=True)
    mix_type = fields.Char()                                            # MISCHUNG_ART
    mix_text = fields.Char(compute="_compute_mix_text")
    required = fields.Boolean(compute="_compute_mix_text")
    max_amount = fields.Float("Max. partner dose", digits=(16, 4))      # awg_partner_aufwand.M_AUFWAND
    unit = fields.Char()
    condition = fields.Char()

    @api.depends("mix_type")
    def _compute_mix_text(self):
        Code = self.env["farm.ppp.code"]
        for rec in self:
            rec.mix_text = Code.text_for(rec.mix_type) if rec.mix_type else ""
            rec.required = any(w in (rec.mix_text or "").lower() for w in REQUIRED_MIX_WORDS)


class FarmPppProduct(models.Model):
    _inherit = "farm.ppp.product"

    substance_ids = fields.One2many("farm.ppp.product.substance", "ppp_product_id", "Active substances")
    substance_text = fields.Char("Active substances", compute="_compute_substance_text")
    condition_ids = fields.One2many("farm.ppp.condition", "ppp_product_id", "Conditions of use")

    def _compute_substance_text(self):
        for rec in self:
            rec.substance_text = "; ".join(rec.substance_ids.mapped("display"))


class FarmPppUse(models.Model):
    _inherit = "farm.ppp.use"

    condition_ids = fields.One2many("farm.ppp.condition", "use_id", "Conditions of use")
    partner_ids = fields.One2many("farm.ppp.use.partner", "use_id", "Tank mix partners")

    def all_conditions(self, eppo=None):
        """Conditions of the use and of its product; crop-specific ones only if they
        match ``eppo`` (or one of its crop groups)."""
        self.ensure_one()
        conditions = self.condition_ids | self.ppp_product_id.condition_ids
        if eppo:
            lineage = self.env["farm.ppp.crop.group"].lineage(eppo)
            conditions = conditions.filtered(lambda c: not c.crop_code or c.crop_code in lineage)
        return conditions


class FarmBed(models.Model):
    _inherit = "farm.bed"

    farm_water_adjacent = fields.Boolean("Borders surface water",
                                         help="A ditch, stream or pond (Oberflächengewässer) borders the bed.")
    farm_water_distance_m = fields.Float("Distance to surface water (m)",
                                         help="Distance kept from the bank top (Böschungsoberkante) when spraying.")


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    farm_drift_class = fields.Selection(DRIFT_CLASSES, "Drift reduction class",
                                        help="Abdriftminderungsklasse of the sprayer / nozzles (JKI list).")


class FarmPppBvl(models.AbstractModel):
    _inherit = "farm.ppp.bvl"

    @api.model
    def _sync_product(self, kennr):
        res = super()._sync_product(kennr)
        product = self.env["farm.ppp.product"].sudo().search([("kennr", "=", kennr)], limit=1)
        if product:
            self._sync_details(product)
        return res

    @api.model
    def _sync_details(self, product):
        v = self._v
        Substance = self.env["farm.ppp.substance"].sudo()
        codes = set()
        # active substances
        rows = self._get("wirkstoff_gehalt", kennr=product.kennr)
        product.substance_ids.unlink()
        lines = []
        for row in rows:
            wirknr = str(v(row, "WIRKNR") or "")
            if not wirknr:
                continue
            substance = Substance.search([("wirknr", "=", wirknr)], limit=1)
            info = self._get("wirkstoff", wirknr=wirknr)
            svals = {"wirknr": wirknr}
            if info:
                svals.update({"name": v(info[0], "WIRKSTOFFNAME") or wirknr,
                              "name_en": v(info[0], "WIRKSTOFFNAME_EN"),
                              "approved": v(info[0], "GENEHMIGT") == "J",
                              "category": v(info[0], "KATEGORIE")})
            if substance:
                substance.write(svals)
            else:
                substance = Substance.create(dict({"name": wirknr}, **svals))
            lines.append((0, 0, {"substance_id": substance.id, "variant": v(row, "WIRKVAR"),
                                 "content": float(v(row, "GEHALT_REIN") or 0), "unit": v(row, "GEHALT_EINHEIT")}))
        product.write({"substance_ids": lines})
        # conditions on the product and on each use
        product.condition_ids.unlink()
        product.write({"condition_ids": [(0, 0, vals) for vals in self._condition_vals(product.kennr, codes)]})
        for use in product.use_ids:
            use.condition_ids.unlink()
            use.partner_ids.unlink()
            partners = {}
            for row in self._get("awg_partner", awg_id=use.awg_id):
                kennr = v(row, "PARTNER_KENNR")
                partners[kennr] = {"partner_kennr": kennr, "mix_type": v(row, "MISCHUNG_ART")}
                if v(row, "MISCHUNG_ART"):
                    codes.add(v(row, "MISCHUNG_ART"))
            for row in self._get("awg_partner_aufwand", awg_id=use.awg_id):
                kennr = v(row, "PARTNER_KENNR")
                if kennr in partners and not partners[kennr].get("max_amount"):
                    partners[kennr].update({"max_amount": float(v(row, "M_AUFWAND") or 0),
                                            "unit": v(row, "M_AUFWAND_EINHEIT"),
                                            "condition": v(row, "AUFWANDBEDINGUNG")})
            use.write({
                "condition_ids": [(0, 0, vals) for vals in self._condition_vals(use.awg_id, codes)],
                "partner_ids": [(0, 0, vals) for vals in partners.values()],
            })
        self._sync_codes(codes)
        return True

    @api.model
    def _condition_vals(self, ebene, codes):
        v = self._v
        Reduction = self.env["farm.ppp.condition.reduction"].sudo()
        out = []
        for row in self._get("auflagen", ebene=ebene):
            code = v(row, "AUFLAGE")
            if not code:
                continue
            codes.add(code)
            nr = str(v(row, "AUFLAGENR") or "")
            if nr and (v(row, "REDU_ABSTAND") or "").upper() not in ("", "N"):
                Reduction.search([("condition_nr", "=", nr)]).unlink()
                Reduction.create([{"condition_nr": nr, "category": str(v(r, "KATEGORIE") or ""),
                                   "reduced": str(v(r, "REDU_ABSTAND") or "")}
                                  for r in self._get("auflage_redu", auflagenr=nr) if v(r, "KATEGORIE")])
            out.append({
                "code": code, "condition_nr": nr,
                "distance_m": float(v(row, "ABSTAND") or 0),
                "reducible": v(row, "REDU_ABSTAND"),
                "crop_code": v(row, "KULTUR"),
                "technique": v(row, "ANWENDUNGSTECHNIK"),
                "further_condition": v(row, "WEITERE_BEDINGUNG"),
                "is_regulation": (v(row, "ANWENDBEST") or "").upper() == "J",
            })
        return out


class FarmMeasure(models.Model):
    _inherit = "farm.measure"

    ppp_water_distance_m = fields.Float(
        "Kept distance to surface water (m)",
        help="If more than the bed's usual distance was kept on this application (e.g. untreated strip).")

    def _ppp_evaluate(self):
        results = super()._ppp_evaluate()
        uses = {}
        for row in results:
            if row.get("rule") == "use" and row.get("use_id"):
                uses[(row.get("crop_cycle_id"), row.get("product_id"))] = self.env["farm.ppp.use"].browse(row["use_id"])
        if not uses:
            return results
        drift = self._ppp_drift_class()
        ppp_items = self.input_ids.filtered("is_ppp")
        for line in self.line_ids:
            cycle = line.crop_cycle_id
            for item in ppp_items:
                use = uses.get((cycle.id, item.product_id.id))
                if not use:
                    continue
                base = {"crop_cycle_id": cycle.id, "product_id": item.product_id.id, "use_id": use.id}
                results += self._ppp_condition_checks(cycle, item, use, drift, base)
                results += self._ppp_mix_checks(item, use, ppp_items - item, base)
        return results

    def _ppp_drift_class(self):
        """Lowest drift reduction class of the equipment used (conservative); None if any
        piece of equipment has no class or there is no equipment."""
        classes = [e.farm_drift_class for e in self.equipment_line_ids.equipment_id]
        if not classes or not all(classes):
            return None
        return min(classes, key=float)

    def _ppp_condition_checks(self, cycle, item, use, drift, base):
        out = []
        bed = cycle.bed_id
        name = item.product_id.farm_ppp_product_id.name or item.product_id.name
        others = []
        for cond in use.all_conditions(cycle.eppo_code):
            label = "%s (%s)" % (cond.code, cond.text) if cond.text and cond.text != cond.code else cond.code
            if cond.kind == "water" and cond.distance_m:
                if not bed.farm_water_adjacent:
                    out.append(dict(base, level="info", rule="water_distance", message=_(
                        "%(p)s: %(c)s requires %(d)g m to surface water; %(b)s does not border water.",
                        p=name, c=label, d=cond.distance_m, b=bed.name)))
                    continue
                required, note = cond.required_distance(drift)
                kept = max(bed.farm_water_distance_m or 0.0, self.ppp_water_distance_m or 0.0)
                if not kept:
                    out.append(dict(base, level="warning", rule="water_distance", message=_(
                        "%(p)s: %(c)s requires %(d)g m to surface water; the distance kept on %(b)s is not "
                        "recorded.", p=name, c=label, d=required, b=bed.name)))
                elif kept + 1e-6 < required:
                    out.append(dict(base, level="block", rule="water_distance", message=_(
                        "%(p)s: %(c)s requires %(d)g m to surface water%(x)s, only %(k)g m kept on %(b)s.",
                        p=name, c=label, d=required, k=kept, b=bed.name,
                        x=_(" with drift class %s %%", drift) if drift else "")))
                else:
                    out.append(dict(base, level="info", rule="water_distance", message=_(
                        "%(p)s: %(c)s – %(k)g m kept, %(d)g m required.", p=name, c=label, k=kept, d=required)))
                if note:
                    out.append(dict(base, level="warning", rule="water_distance", message=_(
                        "%(p)s: %(n)s.", p=name, n=note)))
            elif cond.kind == "terrestrial":
                out.append(dict(base, level="info", rule="field_margin", message=_(
                    "%(p)s: %(c)s – distance / drift reduction towards field margins.", p=name, c=label)))
            else:
                others.append(label)
        if others:
            out.append(dict(base, level="info", rule="conditions", message=_(
                "%(p)s: observe conditions of use %(l)s.", p=name, l="; ".join(sorted(set(others))))))
        return out

    def _ppp_mix_checks(self, item, use, other_items, base):
        out = []
        name = item.product_id.farm_ppp_product_id.name or item.product_id.name
        partners = {p.partner_kennr: p for p in use.partner_ids}
        present = {i.product_id.farm_ppp_approval_number: i for i in other_items}
        for kennr, partner in partners.items():
            if partner.required and kennr not in present:
                out.append(dict(base, level="warning", rule="tank_mix", message=_(
                    "%(p)s: use %(u)s requires the tank mix partner %(k)s (%(t)s).",
                    p=name, u=use.awg_id, k=kennr, t=partner.mix_text)))
        for kennr, other in present.items():
            partner = partners.get(kennr)
            if not partner:
                out.append(dict(base, level="info", rule="tank_mix", message=_(
                    "%(p)s + %(o)s: not an approved tank mix of use %(u)s; follow the mixing advice on the labels.",
                    p=name, o=other.product_id.display_name, u=use.awg_id)))
                continue
            out.append(dict(base, level="info", rule="tank_mix", message=_(
                "%(p)s + %(o)s: approved tank mix of use %(u)s.", p=name, o=other.product_id.display_name,
                u=use.awg_id)))
            if partner.max_amount:
                dose = other._ppp_dose_in(partner.unit)
                if dose is not None and dose > partner.max_amount + 1e-6:
                    out.append(dict(base, level="warning", rule="tank_mix", message=_(
                        "%(o)s in the tank mix: %(d)g %(un)s exceeds %(m)g %(un)s for this mixture.",
                        o=other.product_id.display_name, d=dose, m=partner.max_amount, un=partner.unit)))
        return out


class FarmPppApplication(models.Model):
    _inherit = "farm.ppp.application"

    active_substances = fields.Char(readonly=True)
    water_distance_m = fields.Float("Distance to surface water kept (m)", readonly=True)
    drift_class = fields.Char("Drift reduction class", readonly=True)

    @api.model
    def _create_for_measure(self, measure):
        records = super()._create_for_measure(measure)
        drift = measure._ppp_drift_class()
        for rec in records:
            bed = rec.bed_id
            rec.write({
                "active_substances": rec.product_id.farm_ppp_product_id.substance_text or False,
                "water_distance_m": max(bed.farm_water_distance_m or 0.0, measure.ppp_water_distance_m or 0.0)
                if bed.farm_water_adjacent else 0.0,
                "drift_class": drift or False,
            })
        return records
