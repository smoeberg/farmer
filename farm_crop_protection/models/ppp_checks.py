"""Checks run on every plant protection application before it is booked.

Levels: 'block' stops confirmation (a stock manager may override with a written
reason, which is kept on the record), 'warning' is shown and kept, 'info' only
documents. The checks support the farmer; they do not replace reading the label.
"""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# BVL dose units (M_AUFWAND_EINHEIT) -> (uom xmlid, factor to that uom) per hectare.
# The live API delivers codes of list 25 (LH = l/ha, KH = kg/ha, LA = l/100 m2 ...);
# they are translated with the synced code texts, then looked up here.
BVL_DOSE_UNITS = {
    "l/ha": ("uom.product_uom_litre", 1.0),
    "ml/ha": ("uom.product_uom_milliliter", 1.0),
    "kg/ha": ("uom.product_uom_kgm", 1.0),
    "g/ha": ("uom.product_uom_gram", 1.0),
    "l/100m2": ("uom.product_uom_litre", 100.0),
    "ml/100m2": ("uom.product_uom_milliliter", 100.0),
    "kg/100m2": ("uom.product_uom_kgm", 100.0),
    "g/100m2": ("uom.product_uom_gram", 100.0),
    "l/m2": ("uom.product_uom_litre", 10000.0),
    "ml/m2": ("uom.product_uom_milliliter", 10000.0),
    "kg/m2": ("uom.product_uom_kgm", 10000.0),
    "g/m2": ("uom.product_uom_gram", 10000.0),
}
DAY_UNITS = {"t", "tag", "tage", "d", "day", "days", "tag(e)"}
WEEK_UNITS = {"w", "woche", "wochen", "woche(n)", "week", "weeks"}


def _unit_key(text):
    return (text or "").strip().lower().replace(" ", "").replace("²", "2").replace("je100", "/100")


def _uom_root(uom):
    while uom.relative_uom_id:
        uom = uom.relative_uom_id
    return uom


class FarmPppCheck(models.Model):
    _name = "farm.ppp.check"
    _description = "Plant protection check result"
    _order = "measure_id, level_order, id"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="cascade", index=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle")
    product_id = fields.Many2one("product.product")
    use_id = fields.Many2one("farm.ppp.use", "Approved use")
    level = fields.Selection([("info", "Info"), ("warning", "Warning"), ("block", "Blocking")], required=True)
    level_order = fields.Integer(compute="_compute_level_order", store=True)
    rule = fields.Char(required=True)
    message = fields.Char(required=True)

    @api.depends("level")
    def _compute_level_order(self):
        order = {"block": 0, "warning": 1, "info": 2}
        for rec in self:
            rec.level_order = order.get(rec.level, 3)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    farm_sachkunde_number = fields.Char("Plant protection certificate no.",
                                        help="Sachkundenachweis Pflanzenschutz")
    farm_sachkunde_valid_until = fields.Date("Certificate valid until")


class FarmMeasureLine(models.Model):
    _inherit = "farm.measure.line"

    bbch_stage = fields.Char("BBCH", help="Growth stage of the crop at application, e.g. 14")


class FarmMeasureInput(models.Model):
    _inherit = "farm.measure.input"

    is_ppp = fields.Boolean(related="product_id.farm_is_ppp")
    ppp_target = fields.Char("Target / reason", help="Harmful organism or purpose (Schadorganismus)")


    def _ppp_dose_in(self, bvl_unit):
        """Dose per ha of this input expressed in the BVL unit (e.g. 'l/ha', 'l/m2');
        None if the unit is unknown or not convertible."""
        self.ensure_one()
        spec = BVL_DOSE_UNITS.get(_unit_key(bvl_unit))
        if not spec and bvl_unit:
            text = self.env["farm.ppp.code"].text_for(bvl_unit.strip(), list_no=25)
            spec = BVL_DOSE_UNITS.get(_unit_key(text))
        if not spec:
            return None
        bvl_uom = self.env.ref(spec[0])
        product_uom = self.product_id.uom_id
        if _uom_root(bvl_uom) != _uom_root(product_uom):
            return None
        # spec[1] = hectare equivalent of one BVL unit (1 l/m2 = 10 000 l/ha)
        return product_uom._compute_quantity(self.dose_per_ha, bvl_uom, round=False) / spec[1]

class FarmMeasure(models.Model):
    _inherit = "farm.measure"

    is_plant_protection = fields.Boolean(compute="_compute_is_plant_protection", store=True)
    ppp_check_ids = fields.One2many("farm.ppp.check", "measure_id", "Checks", readonly=True)
    ppp_blocking = fields.Boolean(compute="_compute_ppp_blocking")
    ppp_override_reason = fields.Text("Override reason", tracking=True,
                                      help="Required to confirm despite blocking checks (stock managers only).")
    ppp_override_by_id = fields.Many2one("res.users", "Overridden by", readonly=True, copy=False)
    ppp_application_ids = fields.One2many("farm.ppp.application", "measure_id", "PPP records", readonly=True)

    @api.depends("input_ids.product_id.farm_is_ppp")
    def _compute_is_plant_protection(self):
        for rec in self:
            rec.is_plant_protection = any(rec.input_ids.mapped("product_id.farm_is_ppp"))

    @api.depends("ppp_check_ids.level")
    def _compute_ppp_blocking(self):
        for rec in self:
            rec.ppp_blocking = any(c.level == "block" for c in rec.ppp_check_ids)

    # ------------------------------------------------------------------ engine
    def action_ppp_check(self):
        for rec in self:
            # check rows document the evaluation: users read them, only this code writes them
            rec.ppp_check_ids.sudo().unlink()
            results = rec._ppp_evaluate()
            self.env["farm.ppp.check"].sudo().create([dict(r, measure_id=rec.id) for r in results])
        return True

    def _ppp_evaluate(self):
        """List of check dicts. For every (crop cycle, product) that matches an
        approved use, one 'use' info row records the chosen use; the application
        records are built from it."""
        self.ensure_one()
        day = fields.Date.to_date(self.date_start)
        results = []
        ppp_inputs = self.input_ids.filtered("is_ppp")
        if not ppp_inputs:
            return results

        # BVL data age: checks are only as good as the last successful sync
        params = self.env["ir.config_parameter"].sudo()
        last = params.get_str("farm_crop_protection.last_sync")
        max_age = int(params.get_str("farm_crop_protection.max_data_age_days") or 40)
        last_dt = fields.Datetime.to_datetime(last) if last else None
        if not last_dt or (fields.Datetime.now() - last_dt).days > max_age:
            results.append({"level": "warning", "rule": "bvl_stale", "message": _(
                "BVL data last synchronised %(d)s (older than %(n)s days or never). Run the BVL sync.",
                d=last or "-", n=max_age)})

        # applicator: certificate of competence (Sachkunde)
        if not self.employee_line_ids:
            results.append({"level": "block", "rule": "applicator",
                            "message": _("Plant protection needs the applying person(s).")})
        # certificate fields are HR-private; field staff confirming need not have HR rights
        for emp in self.employee_line_ids.employee_id.sudo():
            if not emp.farm_sachkunde_number:
                results.append({"level": "block", "rule": "certificate",
                                "message": _("%s has no plant protection certificate (Sachkundenachweis).", emp.name)})
            elif emp.farm_sachkunde_valid_until and emp.farm_sachkunde_valid_until < day:
                results.append({"level": "block", "rule": "certificate",
                                "message": _("Certificate of %(n)s expired on %(d)s.", n=emp.name,
                                             d=emp.farm_sachkunde_valid_until)})

        for item in ppp_inputs:
            ppp = item.product_id.farm_ppp_product_id
            base = {"product_id": item.product_id.id}
            if not ppp:
                results.append(dict(base, level="block", rule="bvl_missing", message=_(
                    "%(p)s (approval no. %(n)s) is not in the BVL data. Run the BVL sync or check the number.",
                    p=item.product_id.display_name, n=item.product_id.farm_ppp_approval_number)))
                continue
            status = ppp.status_on(day)
            if status == "use_up":
                results.append(dict(base, level="warning", rule="use_up", message=_(
                    "Approval of %(p)s ended on %(e)s; use-up period runs until %(u)s.",
                    p=ppp.name, e=ppp.approval_end, u=ppp.use_up_until)))
            elif status == "expired":
                results.append(dict(base, level="block", rule="expired", message=_(
                    "%(p)s may no longer be used (approval ended %(e)s, use-up period %(u)s).",
                    p=ppp.name, e=ppp.approval_end, u=ppp.use_up_until or "-")))
            if not item.ppp_target:
                results.append(dict(base, level="warning", rule="target", message=_(
                    "Enter the target organism / reason for %s.", item.product_id.display_name)))

            for line in self.line_ids:
                cycle = line.crop_cycle_id
                cbase = dict(base, crop_cycle_id=cycle.id)
                eppo = cycle.eppo_code
                if not eppo:
                    results.append(dict(cbase, level="block", rule="eppo", message=_(
                        "Crop of %s has no EPPO code; approval cannot be checked.", cycle.name)))
                    continue
                uses = ppp.use_ids.filtered(
                    lambda u: u.covers_crop(eppo) and (not u.approval_end or u.approval_end >= day))
                if not uses:
                    results.append(dict(cbase, level="block", rule="crop", message=_(
                        "%(p)s is not approved in %(c)s (%(e)s).",
                        p=ppp.name, c=cycle.product_id.display_name, e=eppo)))
                    continue
                # area of use (ANWENDUNGSBEREICH) against the bed's production system
                system = cycle.bed_id.production_system
                allowed = ppp.use_ids.system_classes(system)
                fitting = uses.filtered(lambda u: u.area_class() in allowed)
                unknown = uses.filtered(lambda u: u.area_class() is None)
                if not fitting and not unknown:
                    results.append(dict(cbase, level="block", rule="area", message=_(
                        "%(p)s is approved in %(c)s only for %(a)s, not for this bed (%(s)s).",
                        p=ppp.name, c=eppo, s=dict(cycle.bed_id._fields["production_system"].selection).get(system),
                        a=", ".join(sorted({self.env["farm.ppp.code"].text_for(u.area_code) for u in uses})))))
                    continue
                if fitting and unknown:
                    results.append(dict(cbase, level="info", rule="area", message=_(
                        "%(p)s: uses %(u)s with an unknown area of use were not considered.",
                        p=ppp.name, u=", ".join(unknown.mapped("awg_id")))))
                uses = fitting or unknown
                use, dose_msg = self._ppp_pick_use(uses, item)
                if dose_msg:
                    results.append(dict(cbase, use_id=use.id if use else False, **dose_msg))
                if not use:
                    continue
                results.append(dict(cbase, use_id=use.id, level="info", rule="use", message=_(
                    "Approved use %(u)s: %(t)s", u=use.awg_id, t=use.target_text or use.purpose or "")))
                if use.area_class() is None:
                    results.append(dict(cbase, use_id=use.id, level="warning", rule="area", message=_(
                        "Area of use of %(u)s (%(a)s) could not be compared with the bed's production system. "
                        "Check the label.", u=use.awg_id, a=use.area_code or "-")))
                conditions = use.dose_conditions()
                if conditions:
                    results.append(dict(cbase, use_id=use.id, level="warning", rule="dose_condition", message=_(
                        "The maximum dose of %(u)s depends on conditions: %(c)s. Checked against the highest "
                        "value; make sure its condition applies.", u=use.awg_id, c="; ".join(
                            "%s: %s %s" % (c or "-", a, unit) for c, a, unit in conditions))))
                results.extend(dict(cbase, use_id=use.id, **r)
                               for r in self._ppp_count_and_interval(use, cycle, ppp, day))
                wait_days, remark, _wait = use.waiting_days(eppo, cycle.bed_id.production_system)
                if wait_days is None:
                    results.append(dict(cbase, use_id=use.id, level="warning", rule="waiting_time", message=_(
                        "No pre-harvest interval in days for %(c)s (remark: %(r)s). Check the label.",
                        c=eppo, r=remark or "-")))
                else:
                    results.append(dict(cbase, use_id=use.id, level="info", rule="waiting_time", message=_(
                        "Pre-harvest interval %(d)s days: harvest from %(h)s (use %(u)s).",
                        d=wait_days, h=day + timedelta(days=wait_days), u=use.awg_id)))
        return results

    def _ppp_pick_use(self, uses, item):
        """Choose the approved use whose maximum dose covers the input's dose."""
        product_uom = item.product_id.uom_id
        checked, unknown = [], []
        for use in uses:
            amount, unit = use.max_dose()
            dose_in_bvl = item._ppp_dose_in(unit) if amount else None
            if dose_in_bvl is None:
                unknown.append(use)
                continue
            checked.append((use, amount, unit, dose_in_bvl))
        fitting = [c for c in checked if c[3] <= c[1] + 1e-9]
        if fitting:
            return max(fitting, key=lambda c: c[1])[0], None
        if checked and not unknown:
            use, amount, unit, dose = max(checked, key=lambda c: c[1])
            return use, {"level": "block", "rule": "dose", "message": _(
                "Dose %(d).3f %(u)s exceeds the permitted maximum %(m).3f %(u)s (%(a)s).",
                d=dose, u=self.env["farm.ppp.code"].text_for(unit, list_no=25), m=amount, a=use.awg_id)}
        use = unknown[0]
        return use, {"level": "warning", "rule": "dose", "message": _(
            "Dose not checked automatically for %s (unit not comparable). Check the label.", use.awg_id)}

    def _ppp_count_and_interval(self, use, cycle, ppp, day):
        out = []
        previous = self.env["farm.ppp.application"].search([
            ("crop_cycle_id", "=", cycle.id), ("kennr", "=", ppp.kennr),
            ("state", "=", "done"), ("measure_id", "!=", self.id)], order="date desc")
        limit = use.max_per_crop or use.max_per_season
        if limit and len(previous) + 1 > limit:
            out.append({"level": "block", "rule": "max_applications", "message": _(
                "%(p)s: application %(n)s exceeds the maximum of %(m)s per crop on %(c)s.",
                p=ppp.name, n=len(previous) + 1, m=limit, c=cycle.name)})
        if previous and use.interval_from:
            unit = (use.interval_unit or "").strip().lower()
            text = (self.env["farm.ppp.code"].text_for(use.interval_unit.strip(), list_no=29) or "").lower() \
                if use.interval_unit else ""
            days = use.interval_from * (7 if unit in WEEK_UNITS or text in WEEK_UNITS else 1)
            gap = (day - previous[0].date).days
            if (unit in DAY_UNITS | WEEK_UNITS or text in DAY_UNITS | WEEK_UNITS) and gap < days:
                out.append({"level": "warning", "rule": "interval", "message": _(
                    "Only %(g)s days since the last application of %(p)s; minimum interval %(m)s days.",
                    g=gap, p=ppp.name, m=int(days))})
        return out

    # ------------------------------------------------------------------ confirm
    def _check_before_confirm(self):
        super()._check_before_confirm()
        if not self.is_plant_protection:
            return
        self.action_ppp_check()
        if not self.ppp_blocking:
            return
        lines = "\n".join("• " + c.message for c in self.ppp_check_ids.filtered(lambda c: c.level == "block"))
        if not (self.ppp_override_reason or "").strip():
            raise ValidationError(_(
                "Plant protection checks failed for %(m)s:\n%(l)s", m=self.name, l=lines))
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise ValidationError(_("Only a stock manager can override blocking plant protection checks."))
        self.ppp_override_by_id = self.env.user
        self.message_post(body=_("Plant protection checks overridden by %(u)s: %(r)s\n%(l)s",
                                 u=self.env.user.name, r=self.ppp_override_reason, l=lines))
