"""Fertilizer requirement (Düngebedarfsermittlung, § 4 and Anlage 4 Tabelle 1 DüV)
per crop cycle. Each Satz on a bed is its own cycle and gets its own
requirement; the residues of the previous crop on the same bed are deducted.

Line numbers follow Anlage 4 Tabelle 1 so the form can be read next to the
official worksheet. All per-hectare values are kg/ha."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .rules import COMPOST_KINDS, ORGANIC_KINDS

LOCKED_STATES = ("approved", "cancel")


def _dt_per_ha(product, qty_per_ha):
    """Yield per ha in dt, if the crop is measured in a weight unit; else None."""
    env = product.env
    kg = env.ref("uom.product_uom_kgm")
    uom = product.uom_id

    def root(u):
        while u.relative_uom_id:
            u = u.relative_uom_id
        return u
    if root(uom) != root(kg):
        return None
    return uom._compute_quantity(qty_per_ha, kg, round=False) / 100.0


class FarmNutrientPlan(models.Model):
    _name = "farm.nutrient.plan"
    _description = "Fertilizer requirement (Düngebedarfsermittlung)"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", required=True, ondelete="restrict", index=True, tracking=True)
    company_id = fields.Many2one(related="crop_cycle_id.company_id", store=True)
    bed_id = fields.Many2one(related="crop_cycle_id.bed_id", store=True)
    field_id = fields.Many2one(related="crop_cycle_id.field_id", store=True)
    harvest_year = fields.Integer(related="crop_cycle_id.harvest_year", store=True)
    product_id = fields.Many2one(related="crop_cycle_id.product_id", string="Crop")
    date = fields.Date("Determined on", required=True, default=fields.Date.context_today, tracking=True)
    state = fields.Selection([("draft", "Draft"), ("approved", "Approved"), ("cancel", "Cancelled")],
                             default="draft", required=True, tracking=True, copy=False)
    approved_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    approved_date = fields.Datetime(readonly=True, copy=False)

    # Inputs: filled with defaults from the cycle, soil samples, history and the
    # rule set when created (or with "Recalculate"), then frozen by approval.
    rule_set_id = fields.Many2one("farm.nutrient.rule.set", required=True, ondelete="restrict")
    crop_value_id = fields.Many2one("farm.nutrient.crop.value", "Crop (DüV)", ondelete="restrict",
                                    domain="[('rule_set_id', '=', rule_set_id)]")
    area_ha = fields.Float("Area (ha)", digits=(16, 4))
    nitrate_area = fields.Boolean("Nitrate area")
    n_demand = fields.Float("2 N requirement value")
    yield_level_dt = fields.Float("3 Yield level (dt/ha)")
    yield_step_kg = fields.Float("Per yield step (kg N/ha)")
    avg_yield_dt = fields.Float("4 Average yield (dt/ha)",
                                help="Actual farm average of the last years for this crop (default: harvested "
                                     "cycles of the same crop in the previous 5 years, else the yield level).")
    nmin = fields.Float("6 Nmin in soil (kg N/ha)")
    nmin_sample_id = fields.Many2one("farm.soil.sample", "Nmin / humus from sample")
    nmin_source = fields.Selection([
        ("sample", "Own representative soil sample"),
        ("authority", "Recommendation of the Land authority / advisory service"),
        ("comparable", "Results of comparable sites"),
    ], "Nmin determined by", help="§ 4 (4) Nr. 1 DüV. Required for approval.")
    nmin_reference = fields.Char("Nmin reference", help="E.g. 'LWK Nmin-Richtwerte 15.03.2027' or a lab report no.")
    humus_pct = fields.Float("Humus (%)")
    organic_prev_n_ha = fields.Float("Organic N previous year (kg N/ha)",
                                     help="Total N of organic fertilizers except compost, previous fertilizer year.")
    compost_n1_ha = fields.Float("Compost N 1 year before (kg N/ha)")
    compost_n2_ha = fields.Float("Compost N 2 years before (kg N/ha)")
    compost_n3_ha = fields.Float("Compost N 3 years before (kg N/ha)")
    residue_notice = fields.Char(compute="_compute_residue_notice")
    previous_cycle_id = fields.Many2one("farm.crop.cycle", "Previous crop on the bed")
    residue_late_nmin = fields.Boolean(
        "Nmin ≥ 4 weeks after incorporating residues",
        help="Notes to Tabelle 4: the deduction for crop residues may then be reduced by up to two thirds.")
    residue_deduction = fields.Float("10 Deduction previous crop")
    cover_surcharge = fields.Float("11 Surcharge foil / fleece", help="§ 4 (1) no. 2 DüV.")
    later_surcharge_ha = fields.Float("13 Later surcharge", tracking=True,
                                      help="§ 3 (3): only for later events (crop development, weather), with reason.")
    later_surcharge_reason = fields.Text("Reason for later surcharge", tracking=True)
    p2o5_requirement_ha = fields.Float(
        "P2O5 requirement (kg/ha)",
        help="Default: removal with the expected harvest. On soils with high P supply (above 20 mg "
             "P2O5/100 g CAL, § 3 (6) DüV) at most the removal may be applied; on lower supply classes "
             "the requirement can be higher - enter it from the advisory recommendation.")
    soil_p2o5 = fields.Float("Soil P2O5 (mg/100 g)", help="From the latest approved soil sample of the bed/field.")
    p_note = fields.Char(compute="_compute_p_note")

    # Results (Anlage 4 Tabelle 1) - depend only on the frozen inputs above.
    yield_diff_dt = fields.Float("5 Yield difference (dt/ha)", compute="_compute_requirement", store=True)
    yield_adjust = fields.Float("7 Surcharge/deduction for yield difference", compute="_compute_requirement", store=True)
    humus_deduction = fields.Float("8 Deduction soil supply (humus)", compute="_compute_requirement", store=True)
    organic_deduction = fields.Float("9 Deduction organic fertilizing previous year", compute="_compute_requirement",
                                     store=True)
    n_requirement_ha = fields.Float("12 N requirement during vegetation", compute="_compute_requirement", store=True)
    n_limit_ha = fields.Float("N limit (kg N/ha)", compute="_compute_requirement", store=True,
                              help="Line 12 + line 13: the available N that may be applied.")
    n_limit_total = fields.Float("N limit total (kg N)", compute="_compute_requirement", store=True)
    n_reduced_ha = fields.Float("Nitrate area: reduced requirement (kg N/ha)", compute="_compute_requirement",
                                store=True, help="Indicative per bed; the 20 % applies to the farm total (§ 13a).")
    p2o5_requirement_total = fields.Float("P2O5 requirement total (kg)", compute="_compute_requirement", store=True)

    applied_n_available_ha = fields.Float("Applied available N (kg/ha)", compute="_compute_applied")
    applied_p2o5_ha = fields.Float("Applied P2O5 (kg/ha)", compute="_compute_applied")
    remaining_n_ha = fields.Float("Remaining N (kg/ha)", compute="_compute_applied")
    note = fields.Text()

    # ------------------------------------------------------------------ defaults
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            cycle = self.env["farm.crop.cycle"].browse(vals.get("crop_cycle_id"))
            if cycle:
                defaults = self._farm_defaults(cycle, vals.get("date"), vals)
                for key, value in defaults.items():
                    vals.setdefault(key, value)
        return super().create(vals_list)

    @api.model
    def _farm_defaults(self, cycle, day=None, given=None):
        """Default inputs for ``cycle``; values in ``given`` take precedence."""
        given = given or {}
        day = fields.Date.to_date(day) or fields.Date.context_today(self)
        rules = self.env["farm.nutrient.rule.set"].browse(given.get("rule_set_id")) \
            or self.env["farm.nutrient.rule.set"]._for_date(day)
        code = cycle.product_id.farm_duev_code
        value = self.env["farm.nutrient.crop.value"].browse(given.get("crop_value_id")) \
            or (code and rules.crop_value_ids.filtered(lambda v: v.code == code)[:1]) \
            or self.env["farm.nutrient.crop.value"]
        sample = cycle.bed_id.latest_soil_sample_id
        nmin, unit = sample.value_of("nmin") if sample else (None, None)
        humus, hunit = sample.value_of("humus") if sample else (None, None)
        previous = self._farm_previous_cycle(cycle)
        avg = self._farm_history_yield_dt(cycle) or value.yield_level_dt
        p2o5, punit = sample.value_of("p2o5") if sample else (None, None)
        return {
            "soil_p2o5": p2o5 if p2o5 is not None and punit == "mg_100g" else 0.0,
            "rule_set_id": rules.id,
            "crop_value_id": value.id,
            "area_ha": cycle.area_ha,
            "nitrate_area": cycle.bed_id.farm_nitrate_area,
            "n_demand": value.n_demand,
            "yield_level_dt": value.yield_level_dt,
            "yield_step_kg": value.yield_step_kg,
            "avg_yield_dt": avg,
            "nmin": nmin if nmin is not None and unit == "kg_ha" else 0.0,
            "humus_pct": humus if humus is not None and hunit == "pct" else 0.0,
            "nmin_sample_id": sample.id if (nmin is not None or humus is not None) else False,
            "nmin_source": "sample" if nmin is not None and unit == "kg_ha" else False,
            **self._farm_organic_history(cycle),
            "previous_cycle_id": previous.id,
            "residue_deduction": self._farm_residue(rules, previous, given.get("residue_late_nmin")),
            "p2o5_requirement_ha": avg * cycle.product_id.farm_p2o5_removal_per_dt,
        }

    @api.model
    def _farm_history_yield_dt(self, cycle):
        past = self.env["farm.crop.cycle"].search([
            ("product_id", "=", cycle.product_id.id), ("company_id", "=", cycle.company_id.id),
            ("harvest_year", ">=", cycle.harvest_year - 5), ("harvest_year", "<", cycle.harvest_year),
            ("state", "in", ("harvested", "done")), ("area_ha", ">", 0)])
        area = sum(past.mapped("area_ha"))
        qty = sum(past.mapped("harvested_qty"))
        if not area or not qty:
            return 0.0
        return _dt_per_ha(cycle.product_id, qty / area) or 0.0

    @api.model
    def _farm_organic_history(self, cycle):
        """Organic N on the bed in the previous fertilizer years (§ 4 (1) Nr. 5): other organic
        fertilizers of the previous year; compost of the three previous years. The fertilizer
        year is that of the planting date (or 1 January of the harvest year)."""
        company = cycle.company_id
        ref = cycle.actual_plant_date or cycle.planned_plant_date or fields.Date.to_date(
            "%s-01-01" % cycle.harvest_year)
        _s, _e, year = company.farm_fertilizer_year(ref)
        area = cycle.bed_id.area_ha or 0.0
        Record = self.env["farm.nutrient.application"]

        def per_ha(back, compost):
            start, end = company.farm_fertilizer_year_bounds(year - back)
            records = Record.search([
                ("bed_id", "=", cycle.bed_id.id), ("state", "=", "done"),
                ("date", ">=", start), ("date", "<=", end),
                ("fertilizer_kind", "in", list(COMPOST_KINDS if compost else ORGANIC_KINDS - COMPOST_KINDS))])
            return sum(records.mapped("n_total_kg")) / area if area else 0.0
        return {"organic_prev_n_ha": per_ha(1, False), "compost_n1_ha": per_ha(1, True),
                "compost_n2_ha": per_ha(2, True), "compost_n3_ha": per_ha(3, True)}

    @api.model
    def _farm_previous_cycle(self, cycle):
        start = cycle.actual_plant_date or cycle.planned_plant_date
        candidates = self.env["farm.crop.cycle"].search([
            ("bed_id", "=", cycle.bed_id.id), ("id", "!=", cycle.id), ("state", "!=", "cancel"),
            ("harvest_year", ">=", cycle.harvest_year - 1), ("harvest_year", "<=", cycle.harvest_year)])

        def end_of(c):
            return c.actual_harvest_end or c.planned_end
        if start:
            candidates = candidates.filtered(lambda c: end_of(c) and end_of(c) <= start)
        else:
            candidates = candidates.filtered(lambda c: c.harvest_year < cycle.harvest_year and end_of(c))
        if not candidates:
            return candidates
        return max(candidates, key=lambda c: (end_of(c), c.id))

    @api.model
    def _farm_residue(self, rules, previous, late):
        code = previous.product_id.farm_duev_code
        value = code and rules.crop_value_ids.filtered(lambda v: v.code == code)[:1]
        deduction = value.residue_deduction if value and value.residue_known else 0.0
        return deduction / 3.0 if late else deduction

    def action_recalculate(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft requirements can be recalculated."))
            rec.write(self._farm_defaults(rec.crop_cycle_id, rec.date, {
                "residue_late_nmin": rec.residue_late_nmin}))
        return True

    @api.onchange("crop_value_id")
    def _onchange_crop_value(self):
        if self.crop_value_id:
            self.n_demand = self.crop_value_id.n_demand
            self.yield_level_dt = self.crop_value_id.yield_level_dt
            self.yield_step_kg = self.crop_value_id.yield_step_kg

    @api.onchange("residue_late_nmin", "previous_cycle_id")
    def _onchange_residue(self):
        self.residue_deduction = self._farm_residue(self.rule_set_id, self.previous_cycle_id, self.residue_late_nmin)

    # ------------------------------------------------------------------ computes
    @api.depends("crop_cycle_id.name", "date")
    def _compute_name(self):
        for rec in self:
            rec.name = _("DBE %(c)s (%(d)s)", c=rec.crop_cycle_id.name or "", d=rec.date or "")

    @api.depends("n_demand", "yield_level_dt", "yield_step_kg", "avg_yield_dt", "nmin", "humus_pct",
                 "organic_prev_n_ha", "compost_n1_ha", "compost_n2_ha", "compost_n3_ha", "residue_deduction", "cover_surcharge", "later_surcharge_ha", "area_ha",
                 "nitrate_area", "p2o5_requirement_ha", "rule_set_id")
    def _compute_requirement(self):
        for rec in self:
            rules = rec.rule_set_id
            rec.yield_diff_dt = rec.avg_yield_dt - rec.yield_level_dt if rec.yield_level_dt else 0.0
            adjust = 0.0
            if rec.yield_level_dt and rules.yield_step_pct:
                pct = 100.0 * rec.yield_diff_dt / rec.yield_level_dt
                steps = int(abs(pct) // rules.yield_step_pct + 1e-9)
                adjust = steps * rec.yield_step_kg * (1 if pct > 0 else -1)
            rec.yield_adjust = adjust
            rec.humus_deduction = rules.humus_deduction if rec.humus_pct > rules.humus_threshold_pct else 0.0
            rec.organic_deduction = (rec.organic_prev_n_ha * rules.organic_prev_year_pct
                                     + rec.compost_n1_ha * rules.compost_followup_first_pct
                                     + (rec.compost_n2_ha + rec.compost_n3_ha) * rules.compost_followup_next_pct
                                     ) / 100.0
            requirement = (rec.n_demand - rec.nmin + adjust - rec.humus_deduction - rec.organic_deduction
                           - rec.residue_deduction + rec.cover_surcharge)
            rec.n_requirement_ha = max(0.0, requirement)
            rec.n_limit_ha = rec.n_requirement_ha + rec.later_surcharge_ha
            rec.n_limit_total = rec.n_limit_ha * rec.area_ha
            factor = 1 - rules.red_area_reduction_pct / 100.0 if rec.nitrate_area else 1.0
            rec.n_reduced_ha = rec.n_requirement_ha * factor
            rec.p2o5_requirement_total = rec.p2o5_requirement_ha * rec.area_ha

    @api.depends("soil_p2o5", "p2o5_requirement_ha")
    def _compute_p_note(self):
        for rec in self:
            if not rec.soil_p2o5:
                rec.p_note = _("No soil P2O5 analysis: the phosphate requirement is the removal only.")
            elif rec.soil_p2o5 > 20:
                rec.p_note = _("High P supply (> 20 mg P2O5/100 g): at most the removal may be applied.")
            else:
                rec.p_note = _("Removal-based value; on lower supply classes the requirement may be higher.")

    def _compute_applied(self):
        for rec in self:
            records = self.env["farm.nutrient.application"].search([
                ("crop_cycle_id", "=", rec.crop_cycle_id.id), ("state", "=", "done")])
            area = rec.area_ha or 0.0
            rec.applied_n_available_ha = sum(records.mapped("n_available_kg")) / area if area else 0.0
            rec.applied_p2o5_ha = sum(records.mapped("p2o5_kg")) / area if area else 0.0
            rec.remaining_n_ha = rec.n_limit_ha - rec.applied_n_available_ha

    # ------------------------------------------------------------------ rules
    @api.constrains("later_surcharge_ha", "later_surcharge_reason", "n_requirement_ha")
    def _check_surcharge(self):
        for rec in self:
            if rec.later_surcharge_ha < 0:
                raise ValidationError(_("The later surcharge cannot be negative."))
            if rec.later_surcharge_ha and not (rec.later_surcharge_reason or "").strip():
                raise ValidationError(_("A later surcharge needs a reason (§ 3 (3) DüV)."))
            limit = rec.n_requirement_ha * rec.rule_set_id.surcharge_max_pct / 100.0
            if rec.later_surcharge_ha > limit + 1e-6:
                raise ValidationError(_("The later surcharge (%(s).1f kg N/ha) exceeds %(p)s %% of the requirement "
                                        "(%(l).1f kg N/ha).", s=rec.later_surcharge_ha,
                                        p=rec.rule_set_id.surcharge_max_pct, l=limit))

    @api.constrains("state", "crop_cycle_id")
    def _check_one_approved(self):
        for rec in self.filtered(lambda r: r.state == "approved"):
            if self.search_count([("crop_cycle_id", "=", rec.crop_cycle_id.id), ("state", "=", "approved"),
                                  ("id", "!=", rec.id)]):
                raise ValidationError(_("%s already has an approved fertilizer requirement. Cancel it first.",
                                        rec.crop_cycle_id.name))

    def write(self, vals):
        allowed = {"state", "approved_by_id", "approved_date", "note", "later_surcharge_ha",
                   "later_surcharge_reason", "message_follower_ids", "message_ids"}
        if set(vals) - allowed and any(rec.state in LOCKED_STATES for rec in self):
            raise UserError(_("An approved fertilizer requirement cannot be changed. "
                              "Cancel it and determine a new one."))
        return super().write(vals)

    @api.depends("previous_cycle_id", "rule_set_id", "residue_deduction")
    def _compute_residue_notice(self):
        for rec in self:
            prev = rec.previous_cycle_id
            code = prev.product_id.farm_duev_code
            value = code and rec.rule_set_id.crop_value_ids.filtered(lambda v: v.code == code)[:1]
            if prev and not code:
                rec.residue_notice = _("%s has no DüV crop code: no deduction for crop residues. Check it.",
                                       prev.product_id.display_name)
            elif prev and not value:
                rec.residue_notice = _("DüV code %s of the previous crop is not in the rule set.", code)
            elif prev and value and not value.residue_known:
                rec.residue_notice = _("The DüV table gives no residue deduction for %s.", value.name)
            else:
                rec.residue_notice = False

    def action_approve(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft requirements can be approved."))
            if not rec.crop_value_id:
                raise ValidationError(_("Choose the crop (DüV) for %s.", rec.crop_cycle_id.name))
            # § 4 (4) Nr. 1: Nmin from a sample, the Land authority's recommendation or comparable sites
            if not rec.nmin_source:
                raise ValidationError(_(
                    "%s: state how Nmin was determined (own sample, recommendation of the Land authority "
                    "or comparable sites) before approving (§ 4 (4) DüV).", rec.crop_cycle_id.name))
            if rec.nmin_source == "sample" and rec.nmin_sample_id.state != "approved":
                raise ValidationError(_("%s: the Nmin soil sample is missing or not approved.", rec.crop_cycle_id.name))
            if rec.nmin_source != "sample" and not (rec.nmin_reference or "").strip():
                raise ValidationError(_("%s: enter the source of the Nmin value (reference).", rec.crop_cycle_id.name))
            if rec.residue_notice:
                rec.message_post(body=rec.residue_notice)
            rec.write({"state": "approved", "approved_by_id": self.env.user.id,
                       "approved_date": fields.Datetime.now()})
        return True

    def action_cancel(self):
        for rec in self:
            rec.state = "cancel"
        return True


class FarmCropCycle(models.Model):
    _inherit = "farm.crop.cycle"

    nutrient_plan_ids = fields.One2many("farm.nutrient.plan", "crop_cycle_id", "Fertilizer requirements")
    nutrient_plan_id = fields.Many2one("farm.nutrient.plan", "Approved fertilizer requirement",
                                       compute="_compute_nutrient_plan")
    nutrient_application_ids = fields.One2many("farm.nutrient.application", "crop_cycle_id", "Fertilizer records")

    def _compute_nutrient_plan(self):
        for rec in self:
            rec.nutrient_plan_id = rec.nutrient_plan_ids.filtered(lambda p: p.state == "approved")[:1]

    def action_new_nutrient_plan(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "res_model": "farm.nutrient.plan", "view_mode": "form",
            "context": {"default_crop_cycle_id": self.id},
        }
