from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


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
    active = fields.Boolean(default=True)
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
    profile_id = fields.Many2one(
        "farm.crop.profile", "Crop profile", domain="[('product_tmpl_id', '=', product_tmpl_id)]")
    product_tmpl_id = fields.Many2one(related="product_id.product_tmpl_id")
    planned_plant_date = fields.Date("Planned planting", tracking=True)
    planned_harvest_start = fields.Date(compute="_compute_planned_dates", store=True, readonly=False)
    planned_end = fields.Date("Planned end", compute="_compute_planned_dates", store=True, readonly=False)
    actual_plant_date = fields.Date("Actual planting", tracking=True)
    actual_harvest_end = fields.Date("Actual end of harvest", tracking=True)
    expected_yield = fields.Float(compute="_compute_yield", digits=(16, 2))
    harvested_qty = fields.Float("Harvested", compute="_compute_yield", digits=(16, 2))
    harvested_per_ha = fields.Float("Harvested per ha", compute="_compute_yield", digits=(16, 2))
    yield_uom_id = fields.Many2one(related="product_id.uom_id", string="Unit")
    harvest_ids = fields.One2many("farm.harvest", "crop_cycle_id")
    task_ids = fields.One2many("project.task", "crop_cycle_id", "Tasks")
    task_count = fields.Integer(compute="_compute_task_count")
    overlap_warning = fields.Char(compute="_compute_overlap_warning")
    measure_line_ids = fields.One2many("farm.measure.line", "crop_cycle_id")
    lot_ids = fields.One2many("stock.lot", "crop_cycle_id", "Harvest lots")
    analytic_line_ids = fields.One2many(
        "account.analytic.line", compute="_compute_costs", string="Cost lines")
    cost_total = fields.Float(compute="_compute_costs", string="Costs to date")

    @api.model
    def _crop_plan(self):
        return self.env.ref("farm_core.analytic_plan_crop_cycle")

    @api.model_create_multi
    def create(self, vals_list):
        # Name is generated when none is given; no comparison with a translated "New".
        auto = [not vals.get("name") or vals.get("name") in ("New", _("New")) for vals in vals_list]
        for vals, generate in zip(vals_list, auto):
            if generate:
                vals["name"] = "/"
        records = super().create(vals_list)
        plan = self._crop_plan()
        for rec, generate in zip(records, auto):
            if generate:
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

    @api.depends("profile_id.harvest_start_offset", "profile_id.cycle_days", "planned_plant_date")
    def _compute_planned_dates(self):
        for rec in self:
            if rec.planned_plant_date and rec.profile_id:
                rec.planned_harvest_start = rec.planned_plant_date + timedelta(days=rec.profile_id.harvest_start_offset)
                rec.planned_end = rec.planned_plant_date + timedelta(days=rec.profile_id.cycle_days)

    @api.depends("profile_id.expected_yield_per_ha", "area_ha", "harvest_ids.state", "harvest_ids.quantity")
    def _compute_yield(self):
        for rec in self:
            rec.expected_yield = rec.profile_id.expected_yield_per_ha * rec.area_ha
            rec.harvested_qty = sum(rec.harvest_ids.filtered(lambda h: h.state == "done").mapped("quantity"))
            rec.harvested_per_ha = rec.harvested_qty / rec.area_ha if rec.area_ha else 0.0

    def _compute_task_count(self):
        for rec in self:
            rec.task_count = len(rec.task_ids)

    def _period(self):
        start = self.actual_plant_date or self.planned_plant_date
        end = self.actual_harvest_end or self.planned_end
        return start, end

    @api.depends("bed_id", "planned_plant_date", "planned_end", "actual_plant_date", "actual_harvest_end", "state")
    def _compute_overlap_warning(self):
        """Several cycles per bed and year are normal (lettuce -> spinach).
        Overlapping periods only produce a warning, never a block."""
        for rec in self:
            rec.overlap_warning = False
            start, end = rec._period()
            if not (start and end) or not rec.bed_id:
                continue
            others = self.search([("bed_id", "=", rec.bed_id.id), ("id", "!=", rec._origin.id or 0),
                                  ("state", "!=", "cancel")])
            clashes = others.filtered(lambda o: o._period()[0] and o._period()[1]
                                      and o._period()[0] <= end and start <= o._period()[1])
            if clashes:
                rec.overlap_warning = _("Overlaps on this bed with: %s", ", ".join(clashes.mapped("name")))

    def action_generate_tasks(self):
        """Create project tasks from the profile's standard tasks. Idempotent:
        templates that already have a task on this cycle are skipped."""
        project = self.env.ref("farm_core.project_field_work")
        Task = self.env["project.task"]
        created = Task
        for rec in self:
            if not rec.profile_id:
                raise UserError(_("Set a crop profile on %s first.", rec.name))
            if not rec.planned_plant_date:
                raise UserError(_("Set the planned planting date on %s first.", rec.name))
            done_templates = rec.task_ids.farm_task_template_id
            vals_list = []
            for tmpl in rec.profile_id.task_template_ids - done_templates:
                vals_list.append({
                    "name": "%s – %s" % (tmpl.name, rec.name),
                    "project_id": project.id,
                    "crop_cycle_id": rec.id,
                    "farm_activity_type": tmpl.activity_type,
                    "farm_task_template_id": tmpl.id,
                    "farm_planned_area_ha": rec.area_ha,
                    "date_deadline": fields.Datetime.to_datetime(
                        rec.planned_plant_date + timedelta(days=tmpl.offset_days)),
                    "allocated_hours": tmpl.planned_hours_per_ha * rec.area_ha,
                })
            created |= Task.create(vals_list)
            if rec.state == "draft":
                rec.state = "planned"
        return created

    def action_view_tasks(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Tasks"),
            "res_model": "project.task",
            "view_mode": "list,form,kanban",
            "domain": [("crop_cycle_id", "=", self.id)],
            "context": {"default_crop_cycle_id": self.id,
                        "default_project_id": self.env.ref("farm_core.project_field_work").id},
        }

    @api.constrains("area_ha", "bed_id")
    def _check_area(self):
        for rec in self:
            if rec.area_ha <= 0:
                raise ValidationError(_("Crop-cycle area must be greater than zero."))
            if rec.area_ha > rec.bed_id.area_ha + 1e-6:
                raise ValidationError(_("Crop-cycle area cannot exceed the bed area."))
