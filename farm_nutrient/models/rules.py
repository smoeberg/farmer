"""Versioned DüV rule sets. Every legal number used by the checks and the
fertilizer requirement lives here as data, so a change in the regulation (or a
stricter Land rule) is a new rule set, not a code change. Approved fertilizer
requirements keep a reference to the rule set and copies of the values used."""
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

FERTILIZER_KINDS = [
    ("mineral", "Mineral"),
    ("organo_mineral", "Organic-mineral"),
    ("liquid_manure", "Liquid manure / digestate"),
    ("solid_manure", "Solid manure (hoofed / cloven-hoofed animals)"),
    ("compost", "Compost (other)"),
    ("compost_green", "Green waste compost"),
    ("organic_other", "Other organic"),
]
ORGANIC_KINDS = {"organo_mineral", "liquid_manure", "solid_manure", "compost", "compost_green", "organic_other"}
SOLID_KINDS = {"solid_manure", "compost", "compost_green"}
COMPOST_KINDS = {"compost", "compost_green"}
# Anlage 3 DüV: minimum N efficiency in the year of application (% of total N), arable land
ANLAGE3_DEFAULT_PCT = {"liquid_manure": 60.0, "solid_manure": 25.0, "compost": 5.0, "compost_green": 3.0}


class FarmNutrientRuleSet(models.Model):
    _name = "farm.nutrient.rule.set"
    _description = "Fertilizer regulation rule set (DüV version)"
    _order = "valid_from desc, id desc"

    name = fields.Char(required=True)
    valid_from = fields.Date(required=True)
    valid_to = fields.Date()
    source = fields.Text(help="Legal basis and version the values were taken from.")
    active = fields.Boolean(default=True)
    significant_n = fields.Float("Significant N (kg N/ha/year)", default=50,
                                 help="Above this a fertilizer requirement must exist before applying (§ 3 (2), § 10 (3)).")
    significant_p = fields.Float("Significant P (kg P2O5/ha/year)", default=30)
    record_deadline_days = fields.Integer("Record within (days)", default=14, help="§ 10 (2) DüV.")
    organic_prev_year_pct = fields.Float("Organic N of previous year credited (%)", default=10,
                                         help="§ 4 (1) no. 5 DüV: share of total N from organic fertilizers of the previous year.")
    humus_threshold_pct = fields.Float("Humus above (%)", default=4.0)
    humus_deduction = fields.Float("Humus deduction (kg N/ha)", default=20, help="Anlage 4 Tabelle 6.")
    surcharge_max_pct = fields.Float("Later surcharge max. (%)", default=10,
                                     help="§ 3 (3): later surcharges for crop development or weather.")
    red_area_reduction_pct = fields.Float("Nitrate area reduction (%)", default=20, help="§ 13a (2) no. 1 DüV.")
    organic_n_limit = fields.Float("Organic N limit (kg N/ha farm average)", default=170, help="§ 6 (4) DüV.")
    compost_years = fields.Integer("Compost: averaging period (years)", default=3,
                                   help="§ 6 (4) Satz 2: compost N may be averaged over three years (510 kg/ha).")
    compost_followup_first_pct = fields.Float("Compost: N credited 1st following year (%)", default=4,
                                              help="§ 4 (1) Nr. 5 DüV.")
    compost_followup_next_pct = fields.Float("Compost: N credited 2nd and 3rd following year (%)", default=3)
    bioabfv_limit_t = fields.Float("BioAbfV: dry matter limit (t/ha in 3 years)", default=20, help="§ 6 (1) BioAbfV.")
    bioabfv_limit_low_metal_t = fields.Float("BioAbfV: limit with low heavy metals (t/ha)", default=30,
                                             help="§ 6 (1) Satz 2 BioAbfV: heavy metals below § 4 (3) Satz 2.")
    yield_step_pct = fields.Float("Yield step (%)", default=20, help="Anlage 4 Tabelle 5.")
    crop_value_ids = fields.One2many("farm.nutrient.crop.value", "rule_set_id", "N requirement values")
    blackout_ids = fields.One2many("farm.nutrient.blackout", "rule_set_id", "Blackout periods")

    @api.model
    def _for_date(self, day):
        day = day or fields.Date.context_today(self)
        return self.search([("valid_from", "<=", day), "|", ("valid_to", "=", False), ("valid_to", ">=", day)],
                           order="valid_from desc", limit=1)

    def write(self, vals):
        if self.env["farm.nutrient.plan"].search_count([("rule_set_id", "in", self.ids), ("state", "=", "approved")]):
            harmless = {"active", "valid_to", "source", "name"}
            if set(vals) - harmless:
                raise UserError(_("This rule set is used by approved fertilizer requirements. "
                                  "Create a new rule set (new version) instead of changing it."))
        return super().write(vals)


class FarmNutrientCropValue(models.Model):
    """One row of Anlage 4 Tabelle 4 (vegetables): N requirement at a yield level."""
    _name = "farm.nutrient.crop.value"
    _description = "N requirement value of a crop (Anlage 4 DüV)"
    _order = "rule_set_id, name"

    rule_set_id = fields.Many2one("farm.nutrient.rule.set", required=True, ondelete="cascade", index=True)
    name = fields.Char("Crop (DüV)", required=True)
    code = fields.Char(required=True, index=True, help="Stable key; set the same code on the crop product.")
    yield_level_dt = fields.Float("Yield level (dt/ha)")
    n_demand = fields.Float("N requirement (kg N/ha)")
    sampling_depth = fields.Char("Nmin sampling depth (cm)")
    residue_deduction = fields.Float("Deduction as previous crop (kg N/ha)",
                                     help="Applied to the following crop for the residues of this crop (Tabelle 4, column 5).")
    residue_known = fields.Boolean("Deduction given", default=True)
    nmin_week = fields.Selection([("none", "At planting"), ("4", "4th week of cultivation"),
                                  ("6", "6th week of cultivation")], "Nmin sampling", default="none")
    yield_step_kg = fields.Float("Surcharge/deduction per yield step (kg N/ha)", default=20,
                                 help="Anlage 4 Tabelle 5: per 20 % yield difference.")

    _code_uniq = models.Constraint("unique(rule_set_id, code)", "The crop code must be unique per rule set.")

    def write(self, vals):
        if self.env["farm.nutrient.plan"].search_count([("crop_value_id", "in", self.ids), ("state", "=", "approved")]):
            raise UserError(_("This value is used by approved fertilizer requirements. Create a new rule set version."))
        return super().write(vals)


class FarmNutrientBlackout(models.Model):
    _name = "farm.nutrient.blackout"
    _description = "Fertilizer blackout period (Sperrfrist)"
    _order = "rule_set_id, start_month, start_day"

    rule_set_id = fields.Many2one("farm.nutrient.rule.set", required=True, ondelete="cascade", index=True)
    name = fields.Char(required=True, translate=True)
    applies_to = fields.Selection([
        ("n", "N fertilizers except solid manure and compost"),
        ("solid", "Solid manure and compost"),
        ("p", "Fertilizers with significant phosphate"),
        ("all", "All fertilizers"),
    ], required=True, default="n")
    red_area_only = fields.Boolean("Nitrate areas only")
    exempt_greenhouse = fields.Boolean("Not for greenhouses", default=True,
                                       help="Blackouts apply to arable land, not to protected cultivation in greenhouses.")
    start_month = fields.Integer(required=True)
    start_day = fields.Integer(required=True)
    end_month = fields.Integer(required=True)
    end_day = fields.Integer(required=True)
    level = fields.Selection([("block", "Blocking"), ("warning", "Warning")], required=True, default="block")

    @api.constrains("start_month", "start_day", "end_month", "end_day")
    def _check_dates(self):
        for rec in self:
            try:
                date(2024, rec.start_month, rec.start_day)
                date(2024, rec.end_month, rec.end_day)
            except ValueError:
                raise ValidationError(_("Invalid day or month in blackout period %s.", rec.name)) from None

    def covers(self, day):
        """True if ``day`` lies in the period; periods may run over New Year."""
        self.ensure_one()
        key = (day.month, day.day)
        start, end = (self.start_month, self.start_day), (self.end_month, self.end_day)
        if start <= end:
            return start <= key <= end
        return key >= start or key <= end

    def applies(self, kind, has_n, has_p):
        self.ensure_one()
        if self.applies_to == "all":
            return has_n or has_p
        if self.applies_to == "n":
            return has_n and kind not in SOLID_KINDS
        if self.applies_to == "solid":
            return kind in SOLID_KINDS
        return has_p
