from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class FarmCropBatch(models.Model):
    _name = "farm.crop.batch"
    _description = "Satz: crop cycles planted together, possibly on several beds"
    _order = "harvest_year desc, name"

    name = fields.Char("Satz", required=True)
    harvest_year = fields.Integer(required=True)
    product_id = fields.Many2one("product.product", "Crop / variety")
    cycle_ids = fields.One2many("farm.crop.cycle", "crop_batch_id")
    area_ha = fields.Float(digits=(16, 4), compute="_compute_area")

    @api.depends("cycle_ids.area_ha")
    def _compute_area(self):
        for rec in self:
            rec.area_ha = sum(rec.cycle_ids.mapped("area_ha"))


class FarmCropCycle(models.Model):
    _name = "farm.crop.cycle"
    _description = "Crop cycle (bed x crop/variety x harvest year)"
    _inherit = ["mail.thread"]
    _order = "harvest_year desc, name"

    name = fields.Char(required=True, copy=False, default=lambda self: _("New"))
    company_id = fields.Many2one(related="bed_id.company_id", store=True)
    bed_id = fields.Many2one("farm.bed", required=True, ondelete="restrict", index=True, tracking=True)
    field_id = fields.Many2one(related="bed_id.field_id", store=True)
    product_id = fields.Many2one(
        "product.product", "Crop / variety", required=True, tracking=True,
        domain=[("type", "=", "consu")])
    eppo_code = fields.Char(related="product_id.farm_eppo_code")
    harvest_year = fields.Integer(required=True, index=True, tracking=True)
    crop_batch_id = fields.Many2one("farm.crop.batch", "Satz", index="btree_not_null")
    area_ha = fields.Float("Area (ha)", digits=(16, 4), required=True)
    analytic_account_id = fields.Many2one(
        "account.analytic.account", ondelete="restrict", readonly=True, copy=False)
    state = fields.Selection(
        [("draft", "Draft"), ("planned", "Planned"), ("active", "Active"),
         ("harvested", "Harvested"), ("done", "Done"), ("cancel", "Cancelled")],
        default="draft", required=True, tracking=True)
    measure_line_ids = fields.One2many("farm.measure.line", "crop_cycle_id")
    lot_ids = fields.One2many("stock.lot", "crop_cycle_id", "Harvest lots")
    analytic_line_ids = fields.One2many(
        "account.analytic.line", compute="_compute_costs", string="Cost lines")
    cost_total = fields.Float(compute="_compute_costs", string="Costs to date")

    @api.model
    def _crop_plan(self):
        return self.env.ref("farm_prototype_a.analytic_plan_crop_cycle")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        plan = self._crop_plan()
        for rec in records:
            if rec.name == _("New"):
                rec.name = "%s-%s-%s" % (
                    rec.bed_id.field_id.field_number or rec.bed_id.field_id.name,
                    rec.bed_id.bed_number or rec.bed_id.name,
                    rec.harvest_year,
                ) + (" %s" % rec.product_id.display_name)
            rec.analytic_account_id = self.env["account.analytic.account"].create({
                "name": rec.name,
                "plan_id": plan.id,
                "company_id": rec.company_id.id,
            })
        return records

    @api.depends("analytic_account_id")
    def _compute_costs(self):
        Line = self.env["account.analytic.line"]
        fname = self._crop_plan()._column_name()
        for rec in self:
            lines = Line.search([(fname, "=", rec.analytic_account_id.id)]) if rec.analytic_account_id else Line
            rec.analytic_line_ids = lines
            rec.cost_total = -sum(lines.mapped("amount"))

    @api.constrains("area_ha", "bed_id")
    def _check_area(self):
        for rec in self:
            if rec.area_ha <= 0:
                raise ValidationError(_("Crop-cycle area must be greater than zero."))
            if rec.area_ha > rec.bed_id.area_ha + 1e-6:
                raise ValidationError(_("Crop-cycle area cannot exceed the bed area."))
