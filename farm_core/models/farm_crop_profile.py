from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

FARM_ACTIVITY_TYPES = [
    ("soil", "Soil preparation"),
    ("sowing", "Sowing / planting"),
    ("fertilize", "Fertilizing"),
    ("plant_protection", "Plant protection"),
    ("irrigation", "Irrigation"),
    ("weeding", "Weeding / hoeing"),
    ("cultivation", "Cultivation"),
    ("harvest", "Harvest"),
    ("clearing", "Clearing / crop end"),
    ("other", "Other"),
]


class FarmCropProfile(models.Model):
    """How a crop is grown in one production system: expected yield, cycle
    length and the standard work plan. Values are planning figures with a
    source, not legal norms (DüV values come later as versioned rule sets)."""
    _name = "farm.crop.profile"
    _description = "Crop profile (crop x production system)"
    _order = "product_tmpl_id, production_system, name"

    name = fields.Char(required=True, translate=True)
    product_tmpl_id = fields.Many2one("product.template", "Crop", required=True, index=True)
    production_system = fields.Selection(
        [("open_field", "Open field"), ("tunnel", "Tunnel"), ("greenhouse", "Greenhouse")],
        default="open_field", required=True)
    expected_yield_per_ha = fields.Float("Expected yield per ha", digits=(16, 2),
                                         help="In the crop product's unit of measure.")
    uom_id = fields.Many2one(related="product_tmpl_id.uom_id", string="Yield unit")
    cycle_days = fields.Integer("Cycle length (days)", help="Planting to end of harvest.")
    harvest_start_offset = fields.Integer("Harvest starts after (days)")
    plant_family = fields.Char(help="For rotation checks, e.g. Brassicaceae, Apiaceae.")
    source = fields.Char(help="Where the planning figures come from, and their version/date.")
    task_template_ids = fields.One2many("farm.crop.task.template", "profile_id", "Standard tasks", copy=True)
    active = fields.Boolean(default=True)

    @api.constrains("expected_yield_per_ha", "cycle_days", "harvest_start_offset")
    def _check_numbers(self):
        for rec in self:
            if min(rec.expected_yield_per_ha, rec.cycle_days, rec.harvest_start_offset) < 0:
                raise ValidationError(_("Profile figures cannot be negative."))


class FarmCropTaskTemplate(models.Model):
    _name = "farm.crop.task.template"
    _description = "Standard task of a crop profile"
    _order = "profile_id, offset_days, sequence, id"

    profile_id = fields.Many2one("farm.crop.profile", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, translate=True)
    activity_type = fields.Selection(FARM_ACTIVITY_TYPES, required=True, default="other")
    offset_days = fields.Integer("Day", help="Days after planting (negative = before planting).")
    planned_hours_per_ha = fields.Float("Planned hours per ha")
