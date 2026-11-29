from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Beds are consumption points: products sent there leave the valued stock.
# In Odoo 20 (stock_account) only 'internal' and 'transit' locations are
# valued, so a bed must be non-internal for an application to be expensed
# (see test 1). 'production' is the default; 'inventory' behaves the same.
BED_USAGE_DEFAULT = "production"


class FarmField(models.Model):
    _name = "farm.field"
    _description = "Farm field (Schlag)"
    _inherits = {"stock.location": "stock_location_id"}
    _order = "field_number, name"

    stock_location_id = fields.Many2one(
        "stock.location", required=True, ondelete="cascade", index=True, readonly=True)
    field_number = fields.Char("Field no.", help="Schlag-Nr., e.g. 016")
    warehouse_id = fields.Many2one("stock.warehouse", required=True)
    area_ha = fields.Float("Area (ha)", digits=(16, 4), required=True, default=0.0)
    bed_ids = fields.One2many("farm.bed", "field_id")
    bed_area_ha = fields.Float("Area of beds (ha)", digits=(16, 4), compute="_compute_bed_area")
    area_warning = fields.Char(compute="_compute_bed_area")
    expense_account_id = fields.Many2one(
        "account.account", "Input expense account",
        help="Default valuation (expense) account for new beds of this field.")
    soil_type_id = fields.Many2one("farm.soil.type", "Soil type")
    production_system = fields.Selection(
        [("open_field", "Open field"), ("tunnel", "Tunnel"), ("greenhouse", "Greenhouse")],
        default="open_field", required=True)
    soil_sample_ids = fields.One2many("farm.soil.sample", "field_id")
    latest_soil_sample_id = fields.Many2one(
        "farm.soil.sample", compute="_compute_latest_soil_sample",
        help="Latest approved sample for the whole field (no bed).")

    @api.depends("soil_sample_ids.state", "soil_sample_ids.sample_date", "soil_sample_ids.bed_id")
    def _compute_latest_soil_sample(self):
        for rec in self:
            rec.latest_soil_sample_id = rec.soil_sample_ids.filtered(
                lambda s: s.state == "approved" and not s.bed_id
            ).sorted("sample_date", reverse=True)[:1]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("stock_location_id"):
                warehouse = self.env["stock.warehouse"].browse(vals.get("warehouse_id"))
                if not warehouse:
                    raise ValidationError(_("A warehouse is required to create a field."))
                vals["stock_location_id"] = self.env["stock.location"].create({
                    "name": vals.get("name") or vals.get("field_number") or _("New field"),
                    "usage": "view",
                    "location_id": warehouse.view_location_id.id,
                    "company_id": warehouse.company_id.id,
                }).id
                vals.pop("usage", None)
        return super().create(vals_list)

    @api.depends("area_ha", "bed_ids.area_ha")
    def _compute_bed_area(self):
        for rec in self:
            rec.bed_area_ha = sum(rec.bed_ids.mapped("area_ha"))
            rec.area_warning = (
                _("Beds cover %(beds).4f ha, more than the field's %(field).4f ha.",
                  beds=rec.bed_area_ha, field=rec.area_ha)
                if rec.bed_area_ha > rec.area_ha + 1e-6 else False
            )

    @api.constrains("area_ha")
    def _check_area(self):
        if any(rec.area_ha < 0 for rec in self):
            raise ValidationError(_("Area cannot be negative."))


class FarmBed(models.Model):
    _name = "farm.bed"
    _description = "Farm bed"
    _inherits = {"stock.location": "stock_location_id"}
    _order = "field_id, bed_number, name"

    stock_location_id = fields.Many2one(
        "stock.location", required=True, ondelete="cascade", index=True, readonly=True)
    field_id = fields.Many2one("farm.field", required=True, ondelete="restrict", index=True)
    bed_number = fields.Char("Bed no.")
    area_ha = fields.Float("Area (ha)", digits=(16, 4), required=True, default=0.0)
    cycle_ids = fields.One2many("farm.crop.cycle", "bed_id")
    soil_type_id = fields.Many2one("farm.soil.type", "Soil type",
                                   compute="_compute_soil_type", store=True, readonly=False)
    production_system = fields.Selection(
        [("open_field", "Open field"), ("tunnel", "Tunnel"), ("greenhouse", "Greenhouse")],
        compute="_compute_production_system", store=True, readonly=False,
        help="Defaults from the field; a tunnel can stand on an open field.")
    latest_soil_sample_id = fields.Many2one(
        "farm.soil.sample", compute="_compute_latest_soil_sample",
        help="Latest approved sample of this bed, else of its field.")

    @api.depends("field_id.soil_type_id")
    def _compute_soil_type(self):
        for rec in self:
            rec.soil_type_id = rec.soil_type_id or rec.field_id.soil_type_id

    @api.depends("field_id.production_system")
    def _compute_production_system(self):
        for rec in self:
            rec.production_system = rec.production_system or rec.field_id.production_system

    def _compute_latest_soil_sample(self):
        Sample = self.env["farm.soil.sample"]
        for rec in self:
            rec.latest_soil_sample_id = Sample.search(
                [("bed_id", "=", rec.id), ("state", "=", "approved")], order="sample_date desc", limit=1
            ) or rec.field_id.latest_soil_sample_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("stock_location_id"):
                field = self.env["farm.field"].browse(vals.get("field_id"))
                if not field:
                    raise ValidationError(_("A field is required to create a bed."))
                vals["stock_location_id"] = self.env["stock.location"].create({
                    "name": vals.get("name") or vals.get("bed_number") or _("New bed"),
                    "usage": vals.pop("usage", BED_USAGE_DEFAULT),
                    "location_id": field.stock_location_id.id,
                    "company_id": field.company_id.id,
                    "valuation_account_id": vals.pop("valuation_account_id", False)
                    or field.expense_account_id.id,
                }).id
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if "field_id" in vals:
            for bed in self:
                bed.stock_location_id.with_context(farm_hierarchy_sync=True).write(
                    {"location_id": bed.field_id.stock_location_id.id})
        return res

    @api.constrains("area_ha")
    def _check_area(self):
        if any(rec.area_ha < 0 for rec in self):
            raise ValidationError(_("Area cannot be negative."))
