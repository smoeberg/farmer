"""Fertilizer records (§ 10 (2) DüV) and the checks run before a measure with
fertilizers is booked.

One record per fertilizer x crop cycle of a confirmed measure: bed/field and its
size, type and amount of the fertilizer, total N, available N and P2O5. Records
are never deleted; returning the measure marks them 'reversed'."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .rules import COMPOST_KINDS, FERTILIZER_KINDS, ORGANIC_KINDS, SOLID_KINDS


class FarmNutrientApplication(models.Model):
    _name = "farm.nutrient.application"
    _description = "Fertilizer record (§ 10 DüV)"
    _order = "date desc, id desc"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="restrict", index=True, readonly=True)
    company_id = fields.Many2one(related="measure_id.company_id", store=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", required=True, ondelete="restrict", index=True, readonly=True)
    field_id = fields.Many2one(related="crop_cycle_id.field_id", store=True, string="Field")
    bed_id = fields.Many2one(related="crop_cycle_id.bed_id", store=True)
    bed_area_ha = fields.Float("Bed size (ha)", digits=(16, 4), readonly=True)
    nitrate_area = fields.Boolean(readonly=True)
    date = fields.Date(required=True, index=True, readonly=True)
    record_date = fields.Date("Recorded on", readonly=True)
    late = fields.Boolean("Recorded late", readonly=True)
    product_id = fields.Many2one("product.product", required=True, readonly=True)
    product_name = fields.Char("Fertilizer", readonly=True)
    fertilizer_kind = fields.Selection(FERTILIZER_KINDS, readonly=True, index=True)
    is_organic = fields.Boolean(readonly=True)
    dose_per_ha = fields.Float(digits=(16, 4), readonly=True)
    quantity = fields.Float(digits=(16, 4), readonly=True)
    uom_id = fields.Many2one("uom.uom", "Unit", readonly=True)
    area_ha = fields.Float("Treated area (ha)", digits=(16, 4), readonly=True)
    n_total_kg = fields.Float("Total N (kg)", digits=(16, 3), readonly=True)
    n_available_kg = fields.Float("Available N (kg)", digits=(16, 3), readonly=True)
    nh4_kg = fields.Float("NH4-N (kg)", digits=(16, 3), readonly=True)
    p2o5_kg = fields.Float("P2O5 (kg)", digits=(16, 3), readonly=True)
    k2o_kg = fields.Float("K2O (kg)", digits=(16, 3), readonly=True)
    bioabfv = fields.Boolean("Bio-waste (BioAbfV)", readonly=True)
    dry_matter_t = fields.Float("Dry matter (t)", digits=(16, 3), readonly=True)
    quality_reference = fields.Char("Quality document", readonly=True)
    analysis_id = fields.Many2one("farm.fertilizer.analysis", "Quality analysis used", readonly=True, ondelete="restrict")
    analysis_state = fields.Selection([
        ("draft", "Draft"),
        ("supplied", "Evidence supplied"),
        ("reviewed", "Reviewed"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ], string="Analysis status at booking", readonly=True)
    analysis_issuer = fields.Char("Analysis issuer snapshot", readonly=True)
    analysis_reference = fields.Char("Analysis reference snapshot", readonly=True)
    analysis_date = fields.Date("Analysis date snapshot", readonly=True)
    analysis_source_url = fields.Char("Analysis source snapshot", readonly=True)
    analysis_n_total_pct = fields.Float("Analysis total N (%)", readonly=True, digits=(16, 4))
    analysis_available_n_pct = fields.Float("Analysis available N (%)", readonly=True, digits=(16, 4))
    analysis_p2o5_pct = fields.Float("Analysis P2O5 (%)", readonly=True, digits=(16, 4))
    fresh_mass_t = fields.Float("Fresh mass (t)", digits=(16, 3), readonly=True)
    own_production = fields.Boolean("Produced on the farm", readonly=True)
    n_total_ha = fields.Float("Total N (kg/ha)", digits=(16, 2), readonly=True)
    n_available_ha = fields.Float("Available N (kg/ha)", digits=(16, 2), readonly=True)
    p2o5_ha = fields.Float("P2O5 (kg/ha)", digits=(16, 2), readonly=True)
    plan_id = fields.Many2one("farm.nutrient.plan", "Fertilizer requirement", readonly=True)
    override_reason = fields.Text(readonly=True)
    state = fields.Selection([("done", "Done"), ("reversed", "Reversed")], default="done", required=True,
                             readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        self.env["farm.nutrient.plan"].invalidate_model(
            ["applied_n_available_ha", "applied_p2o5_ha", "remaining_n_ha"])
        return res

    def write(self, vals):
        res = super().write(vals)
        self.env["farm.nutrient.plan"].invalidate_model(
            ["applied_n_available_ha", "applied_p2o5_ha", "remaining_n_ha"])
        return res

    @api.model
    def _create_for_measure(self, measure):
        day = fields.Date.to_date(measure.date_start)
        today = fields.Date.context_today(self)
        rules = self.env["farm.nutrient.rule.set"]._for_date(day)
        vals_list = []
        for item in measure.input_ids.filtered(lambda i: i.product_id.farm_is_fertilizer):
            tmpl = item.product_id.product_tmpl_id
            for line in measure.line_ids:
                cycle = line.crop_cycle_id
                qty = line.area_ha * item.dose_per_ha
                nut = tmpl._farm_nutrients(qty)
                area = line.area_ha or 1.0
                vals_list.append({
                    "measure_id": measure.id,
                    "crop_cycle_id": cycle.id,
                    "bed_area_ha": cycle.bed_id.area_ha,
                    "nitrate_area": cycle.bed_id.farm_nitrate_area,
                    "date": day,
                    "record_date": today,
                    "late": bool(rules) and (today - day).days > rules.record_deadline_days,
                    "product_id": item.product_id.id,
                    "product_name": item.product_id.display_name,
                    "fertilizer_kind": nut["kind"],
                    "is_organic": nut["kind"] in ORGANIC_KINDS,
                    "dose_per_ha": item.dose_per_ha,
                    "quantity": qty,
                    "uom_id": item.product_id.uom_id.id,
                    "area_ha": line.area_ha,
                    "n_total_kg": nut["n_total"],
                    "n_available_kg": nut["n_available"],
                    "nh4_kg": nut["nh4"],
                    "p2o5_kg": nut["p2o5"],
                    "k2o_kg": nut["k2o"],
                    "bioabfv": tmpl.farm_bioabfv,
                    "dry_matter_t": tmpl._farm_dry_matter_t(qty) or 0.0,
                    "quality_reference": tmpl.farm_quality_reference,
                    "analysis_id": tmpl.farm_analysis_id.id,
                    "analysis_state": tmpl.farm_analysis_id.state,
                    "analysis_issuer": tmpl.farm_analysis_id.issuer,
                    "analysis_reference": tmpl.farm_analysis_id.document_reference,
                    "analysis_date": tmpl.farm_analysis_id.document_date,
                    "analysis_source_url": tmpl.farm_analysis_id.source_url,
                    "analysis_n_total_pct": tmpl.farm_analysis_id.n_total_pct,
                    "analysis_available_n_pct": tmpl.farm_analysis_id.n_available_pct,
                    "analysis_p2o5_pct": tmpl.farm_analysis_id.p2o5_pct,
                    "fresh_mass_t": tmpl._farm_fresh_mass_t(qty) or 0.0,
                    "own_production": tmpl.farm_own_production,
                    "n_total_ha": nut["n_total"] / area,
                    "n_available_ha": nut["n_available"] / area,
                    "p2o5_ha": nut["p2o5"] / area,
                    "plan_id": cycle.nutrient_plan_id.id,
                    "override_reason": measure.nutrient_override_reason if measure.nutrient_override_by_id else False,
                })
        # Compliance records are generated only by this trusted server-side flow.
        # Ordinary users have read-only ACLs on the record model.
        return self.sudo().create(vals_list)


class FarmNutrientCheck(models.Model):
    _name = "farm.nutrient.check"
    _description = "Fertilizer check result"
    _order = "measure_id, level_order, id"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="cascade", index=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle")
    product_id = fields.Many2one("product.product")
    level = fields.Selection([("info", "Info"), ("warning", "Warning"), ("block", "Blocking")], required=True)
    level_order = fields.Integer(compute="_compute_level_order", store=True)
    rule = fields.Char(required=True)
    message = fields.Char(required=True)

    @api.depends("level")
    def _compute_level_order(self):
        order = {"block": 0, "warning": 1, "info": 2}
        for rec in self:
            rec.level_order = order.get(rec.level, 3)


class FarmMeasure(models.Model):
    _inherit = "farm.measure"

    is_fertilization = fields.Boolean(compute="_compute_is_fertilization")
    nutrient_check_ids = fields.One2many("farm.nutrient.check", "measure_id", "Fertilizer checks")
    nutrient_blocking = fields.Boolean(compute="_compute_nutrient_blocking")
    nutrient_override_reason = fields.Text("Fertilizer override reason", tracking=True,
                                           help="Only stock managers; required to book despite blocking checks.")
    nutrient_override_by_id = fields.Many2one("res.users", "Fertilizer checks overridden by", readonly=True,
                                              copy=False)
    nutrient_application_ids = fields.One2many("farm.nutrient.application", "measure_id", "Fertilizer records")

    @api.depends("input_ids.product_id")
    def _compute_is_fertilization(self):
        for rec in self:
            rec.is_fertilization = any(rec.input_ids.product_id.mapped("farm_is_fertilizer"))

    @api.depends("nutrient_check_ids.level")
    def _compute_nutrient_blocking(self):
        for rec in self:
            rec.nutrient_blocking = any(c.level == "block" for c in rec.nutrient_check_ids)

    def action_nutrient_check(self):
        for rec in self:
            rec.nutrient_check_ids.sudo().unlink()
            self.env["farm.nutrient.check"].sudo().create(
                [dict(vals, measure_id=rec.id) for vals in rec._nutrient_evaluate()])
        return True

    def _nutrient_evaluate(self):
        self.ensure_one()
        day = fields.Date.to_date(self.date_start)
        today = fields.Date.context_today(self)
        rules = self.env["farm.nutrient.rule.set"]._for_date(day)
        out = []
        if not rules:
            return [{"level": "block", "rule": "rule_set", "message": _(
                "No fertilizer rule set (DüV) is valid on %s.", day)}]
        fert_items = self.input_ids.filtered(lambda i: i.product_id.farm_is_fertilizer)
        if self.measure_type == "fertilize":
            for item in self.input_ids - fert_items:
                out.append({"level": "warning", "rule": "contents", "product_id": item.product_id.id,
                            "message": _("%s has no nutrient contents; it is not recorded under the DüV.",
                                         item.product_id.display_name)})
        if not fert_items:
            return out
        if self.company_id.farm_organic:
            for item in fert_items.filtered(lambda i: not i.product_id.farm_organic_permitted):
                out.append({"level": "block", "rule": "organic", "product_id": item.product_id.id, "message": _(
                    "%s is not marked as permitted in organic production (Reg. (EU) 2021/1165 Annex II).",
                    item.product_id.display_name)})
        late_days = (today - day).days
        if late_days > rules.record_deadline_days:
            out.append({"level": "warning", "rule": "record_deadline", "message": _(
                "Recorded %(n)s days after the application; § 10 (2) DüV requires recording within %(m)s days.",
                n=late_days, m=rules.record_deadline_days)})
        Record = self.env["farm.nutrient.application"]
        for line in self.line_ids:
            cycle = line.crop_cycle_id
            bed = cycle.bed_id
            area = line.area_ha
            this = {"n_total": 0.0, "n_available": 0.0, "p2o5": 0.0}
            for item in fert_items:
                tmpl = item.product_id.product_tmpl_id
                nut = tmpl._farm_nutrients(area * item.dose_per_ha)
                for key in this:
                    this[key] += nut[key]
                has_n, has_p = nut["n_total"] > 0, nut["p2o5"] > 0
                for blackout in rules.blackout_ids:
                    if blackout.red_area_only and not bed.farm_nitrate_area:
                        continue
                    if blackout.exempt_greenhouse and bed.production_system == "greenhouse":
                        continue
                    if blackout.covers(day) and blackout.applies(nut["kind"], has_n, has_p):
                        out.append({"level": blackout.level, "rule": "blackout", "crop_cycle_id": cycle.id,
                                    "product_id": item.product_id.id, "message": _(
                                        "%(p)s on %(d)s: blackout period - %(b)s",
                                        p=item.product_id.display_name, d=day, b=blackout.name)})
                if tmpl.farm_bioabfv:
                    out.extend(self._nutrient_check_bioabfv(rules, day, cycle, item, area))
                if cycle.state in ("harvested", "done") and has_n and nut["kind"] not in SOLID_KINDS:
                    out.append({"level": "warning", "rule": "after_harvest", "crop_cycle_id": cycle.id,
                                "product_id": item.product_id.id, "message": _(
                                    "%s is already harvested. On arable land the N blackout starts after the "
                                    "harvest of the last main crop (vegetables: N allowed until 1 Dec).",
                                    cycle.name)})
            # cumulative values on the bed in the calendar year (significant amounts)
            fy_start, fy_end, _fy = self.company_id.farm_fertilizer_year(day)
            year_records = Record.search([
                ("bed_id", "=", bed.id), ("state", "=", "done"), ("measure_id", "!=", self.id),
                ("date", ">=", fy_start), ("date", "<=", fy_end)])
            bed_area = bed.area_ha or area or 1.0
            year_n_ha = (sum(year_records.mapped("n_total_kg")) + this["n_total"]) / bed_area
            year_p_ha = (sum(year_records.mapped("p2o5_kg")) + this["p2o5"]) / bed_area
            if this["p2o5"] > 0 and (bed.field_id.area_ha or 0) >= 1.0:
                since = day.replace(year=day.year - 6)
                has_p = self.env["farm.soil.sample.result"].search_count([
                    ("analyte", "=", "p2o5"), ("sample_id.state", "=", "approved"),
                    ("sample_id.field_id", "=", bed.field_id.id), ("sample_id.sample_date", ">=", since)])
                if not has_p:
                    out.append({"level": "warning", "rule": "soil_p", "crop_cycle_id": cycle.id, "message": _(
                        "%s: no approved P2O5 soil analysis in the last 6 years (§ 4 (4) DüV, fields of 1 ha "
                        "or more).", bed.field_id.display_name)})
            plan = cycle.nutrient_plan_id
            if not plan:
                if year_n_ha > rules.significant_n + 1e-6 or year_p_ha > rules.significant_p + 1e-6:
                    out.append({"level": "block", "rule": "no_plan", "crop_cycle_id": cycle.id, "message": _(
                        "%(c)s: no approved fertilizer requirement. Required before applying more than "
                        "%(n)s kg N or %(p)s kg P2O5 per ha and year (now %(yn).1f kg N, %(yp).1f kg P2O5).",
                        c=cycle.name, n=rules.significant_n, p=rules.significant_p, yn=year_n_ha, yp=year_p_ha)})
                else:
                    out.append({"level": "info", "rule": "no_plan", "crop_cycle_id": cycle.id, "message": _(
                        "%s: below significant amounts; no fertilizer requirement needed yet.", cycle.name)})
                continue
            prev = Record.search([("crop_cycle_id", "=", cycle.id), ("state", "=", "done"),
                                  ("measure_id", "!=", self.id)])
            cycle_area = cycle.area_ha or area or 1.0
            n_ha = (sum(prev.mapped("n_available_kg")) + this["n_available"]) / cycle_area
            p_ha = (sum(prev.mapped("p2o5_kg")) + this["p2o5"]) / cycle_area
            if n_ha > plan.n_limit_ha + 1e-6:
                out.append({"level": "block", "rule": "n_requirement", "crop_cycle_id": cycle.id, "message": _(
                    "%(c)s: available N %(a).1f kg/ha exceeds the fertilizer requirement %(r).1f kg/ha.",
                    c=cycle.name, a=n_ha, r=plan.n_limit_ha)})
            else:
                out.append({"level": "info", "rule": "n_requirement", "crop_cycle_id": cycle.id, "message": _(
                    "%(c)s: available N %(a).1f of %(r).1f kg/ha.", c=cycle.name, a=n_ha, r=plan.n_limit_ha)})
            if plan.p2o5_requirement_ha and p_ha > plan.p2o5_requirement_ha + 1e-6:
                out.append({"level": "warning", "rule": "p_requirement", "crop_cycle_id": cycle.id, "message": _(
                    "%(c)s: P2O5 %(a).1f kg/ha exceeds the phosphate requirement %(r).1f kg/ha.",
                    c=cycle.name, a=p_ha, r=plan.p2o5_requirement_ha)})
            if bed.farm_nitrate_area and n_ha > plan.n_reduced_ha + 1e-6:
                out.append({"level": "warning", "rule": "nitrate_area", "crop_cycle_id": cycle.id, "message": _(
                    "%(c)s lies in a nitrate area: %(a).1f kg N/ha is above the reduced requirement %(r).1f. "
                    "The farm total for nitrate areas must stay %(p)s %% below the requirement.",
                    c=cycle.name, a=n_ha, r=plan.n_reduced_ha, p=rules.red_area_reduction_pct)})
        out.extend(self._nutrient_check_organic_limit(rules, day, fert_items))
        out.extend(self._nutrient_check_nitrate_farm(rules, day, fert_items))
        out.extend(self._nutrient_check_association(day, fert_items))
        return out

    def _nutrient_check_association(self, day, fert_items):
        """Organic association: positive list (blocking) and N limits on the outdoor
        area average (warning)."""
        assoc = self.company_id._farm_association()
        if not assoc:
            return []
        out = []
        for item in fert_items.filtered(lambda i: assoc not in i.product_id.farm_association_ids):
            out.append({"level": "block", "rule": "association", "product_id": item.product_id.id, "message": _(
                "%(p)s is not marked as permitted by %(a)s.", p=item.product_id.display_name, a=assoc.name)})
        if not (assoc.n_limit_ha or assoc.purchased_n_limit_ha):
            return out
        total_now = purchased_now = 0.0
        lines = self.line_ids
        if assoc.exclude_greenhouse:
            lines = lines.filtered(lambda l: l.crop_cycle_id.bed_id.production_system != "greenhouse")
        area_now = sum(lines.mapped("area_ha"))
        for item in fert_items:
            tmpl = item.product_id.product_tmpl_id
            qty = item.dose_per_ha * area_now
            nut = tmpl._farm_nutrients(qty)
            n = assoc.credited_n(nut["kind"], nut["n_total"], tmpl._farm_fresh_mass_t(qty) or 0.0,
                                 assoc in tmpl.farm_association_ids)
            total_now += n
            if not tmpl.farm_own_production:
                purchased_now += n
        if not total_now:
            return out
        ledger = self.env["farm.nutrient.ledger"]
        area = ledger.association_area(self.company_id, assoc)
        if not area:
            return out
        _s, _e, year = self.company_id.farm_fertilizer_year(day)
        total, purchased = ledger.association_n_kg(self.company_id, assoc, year, exclude_measure=self)
        for limit, value, label in (
                (assoc.n_limit_ha, (total + total_now) / area, _("credited N")),
                (assoc.purchased_n_limit_ha, (purchased + purchased_now) / area, _("credited purchased N"))):
            if limit and value > limit + 1e-6:
                out.append({"level": "warning", "rule": "association", "message": _(
                    "%(a)s, %(y)s: %(what)s %(v).1f kg N/ha (average of %(ha).2f ha) above %(l)g kg N/ha.",
                    a=assoc.name, y=year, what=label, v=value, ha=area, l=limit)})
        return out

    def _nutrient_check_bioabfv(self, rules, day, cycle, item, area):
        """§ 6 (1) BioAbfV: at most 20 (low heavy metals: 30) t dry matter of bio-waste
        per ha within three years, on the bed."""
        tmpl = item.product_id.product_tmpl_id
        name = item.product_id.display_name
        this_t = tmpl._farm_dry_matter_t(area * item.dose_per_ha)
        base = {"crop_cycle_id": cycle.id, "product_id": item.product_id.id, "rule": "bioabfv"}
        if this_t is None:
            return [dict(base, level="warning", message=_(
                "%s: dry matter content or a weight unit is missing; the BioAbfV limit cannot be checked.", name))]
        bed = cycle.bed_id
        before = self.env["farm.nutrient.ledger"].dry_matter_t(bed, day, exclude_measure=self)
        per_ha = (before + this_t) / (bed.area_ha or area or 1.0)
        limit = rules.bioabfv_limit_low_metal_t if tmpl.farm_bioabfv_low_metal else rules.bioabfv_limit_t
        assoc = self.company_id._farm_association()
        assoc_limit = assoc.compost_limit(tmpl.farm_quality_assured) if assoc else 0.0
        source = _("BioAbfV § 6")
        if assoc_limit and assoc_limit < limit:
            limit, source = assoc_limit, assoc.name
        out = []
        if not tmpl.farm_quality_reference:
            out.append(dict(base, level="warning", message=_(
                "%s: no quality document (Prüfzeugnis / delivery note) recorded on the product.", name)))
        if per_ha > limit + 1e-6:
            out.append(dict(base, level="block", message=_(
                "%(p)s: %(a).1f t dry matter per ha of bio-waste on %(b)s in three years, above %(l)g t (%(s)s).",
                p=name, a=per_ha, b=bed.name, l=limit, s=source)))
        else:
            out.append(dict(base, level="info", message=_(
                "%(p)s: %(a).1f of %(l)g t dry matter per ha in three years on %(b)s.",
                p=name, a=per_ha, l=limit, b=bed.name)))
        return out

    def _nutrient_check_nitrate_farm(self, rules, day, fert_items):
        """§ 13a: farm total of available N on nitrate-area beds against the requirement
        reduced by 20 % (same formula as the annual summary)."""
        this_n = 0.0
        for line in self.line_ids.filtered(lambda l: l.crop_cycle_id.bed_id.farm_nitrate_area):
            for item in fert_items:
                this_n += item.product_id.product_tmpl_id._farm_nutrients(line.area_ha * item.dose_per_ha)["n_available"]
        if not this_n:
            return []
        _start, _end, year = self.company_id.farm_fertilizer_year(fields.Date.to_date(self.date_start))
        reduced, requirement, applied = self.env["farm.nutrient.ledger"].nitrate_totals(
            self.company_id, year, rules.red_area_reduction_pct, exclude_measure=self)
        if requirement and applied + this_n > reduced + 1e-6:
            return [{"level": "warning", "rule": "nitrate_farm", "message": _(
                "Nitrate areas (farm, %(y)s): available N %(a).1f kg exceeds the reduced requirement %(r).1f kg "
                "(%(t).1f kg minus %(p)s %%).", y=year, a=applied + this_n, r=reduced, t=requirement,
                p=rules.red_area_reduction_pct)}]
        return []

    def _nutrient_check_organic_limit(self, rules, day, fert_items):
        """§ 6 (4): organic N at most 170 kg N/ha and year on farm average; compost
        510 kg/ha in three years (counted with a third per year)."""
        years = rules.compost_years or 3
        organic_now = 0.0
        for item in fert_items:
            tmpl = item.product_id.product_tmpl_id
            kind = tmpl.farm_fertilizer_kind or "mineral"
            if kind in ORGANIC_KINDS:
                n = tmpl._farm_nutrients(item.dose_per_ha * self.total_area_ha)["n_total"]
                organic_now += n / years if kind in COMPOST_KINDS else n
        if not organic_now:
            return []
        ledger = self.env["farm.nutrient.ledger"]
        farm_area = ledger.farm_area(self.company_id)
        if not farm_area:
            return []
        _s, _e, year = self.company_id.farm_fertilizer_year(day)
        per_ha = (ledger.organic_n_kg(self.company_id, year, exclude_measure=self, years=years)
                  + organic_now) / farm_area
        if per_ha > rules.organic_n_limit + 1e-6:
            return [{"level": "warning", "rule": "organic_limit", "message": _(
                "Organic N this year: %(a).1f kg N/ha farm average, above the limit of %(l)s kg N/ha.",
                a=per_ha, l=rules.organic_n_limit)}]
        return []

    # ------------------------------------------------------------------ confirm
    def _check_before_confirm(self):
        super()._check_before_confirm()
        if not self.is_fertilization and self.measure_type != "fertilize":
            return
        self.action_nutrient_check()
        if not self.nutrient_blocking:
            return
        lines = "\n".join("• " + c.message for c in self.nutrient_check_ids.filtered(lambda c: c.level == "block"))
        if not (self.nutrient_override_reason or "").strip():
            raise ValidationError(_("Fertilizer checks failed for %(m)s:\n%(l)s", m=self.name, l=lines))
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise ValidationError(_("Only a stock manager can override blocking fertilizer checks."))
        self.nutrient_override_by_id = self.env.user
        self.message_post(body=_("Fertilizer checks overridden by %(u)s: %(r)s\n%(l)s",
                                 u=self.env.user.name, r=self.nutrient_override_reason, l=lines))

    def action_confirm(self):
        res = super().action_confirm()
        for measure in self.filtered("is_fertilization"):
            self.env["farm.nutrient.application"]._create_for_measure(measure)
        return res

    def action_return(self):
        res = super().action_return()
        self.nutrient_application_ids.sudo().write({"state": "reversed"})
        return res


class FarmQuickEntry(models.TransientModel):
    _inherit = "farm.quick.entry"

    def _prepare_measure_vals(self, area):
        vals = super()._prepare_measure_vals(area)
        if self.product_id.farm_is_fertilizer and vals.get("measure_type") not in ("fertilize", "sowing"):
            vals["measure_type"] = "fertilize"
        return vals
