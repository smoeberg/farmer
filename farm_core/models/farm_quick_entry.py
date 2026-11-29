from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .farm_crop_profile import FARM_ACTIVITY_TYPES


class FarmQuickEntry(models.TransientModel):
    """One-screen registration for the phone: one crop cycle, at most one
    input, one person, one machine. It creates and confirms a normal
    farm.measure (or farm.harvest), so all postings are identical to the
    full form. Several cycles or a tank mix -> use the full measure form."""
    _name = "farm.quick.entry"
    _description = "Quick field registration"

    entry_type = fields.Selection(FARM_ACTIVITY_TYPES, "What", required=True, default="weeding")
    task_id = fields.Many2one("project.task", "Planned task",
                              domain="[('crop_cycle_id', '!=', False), ('is_closed', '=', False)]")
    crop_cycle_id = fields.Many2one("farm.crop.cycle", "Crop / bed", required=True,
                                    domain="[('state', 'not in', ('done', 'cancel'))]")
    date = fields.Datetime(required=True, default=fields.Datetime.now)
    area_ha = fields.Float("Area (ha)", digits=(16, 4))
    product_id = fields.Many2one("product.product", "Input", domain=[("is_storable", "=", True)])
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="Unit per ha")
    dose_per_ha = fields.Float("Dose per ha", digits="Product Unit")
    employee_id = fields.Many2one("hr.employee", "Person", default=lambda self: self.env.user.employee_id)
    hours = fields.Float()
    equipment_id = fields.Many2one("maintenance.equipment", "Machine")
    equipment_hours = fields.Float("Machine hours")
    harvest_qty = fields.Float("Harvested quantity", digits="Product Unit")
    harvest_uom_id = fields.Many2one(related="crop_cycle_id.product_id.uom_id", string="Harvest unit")
    quality = fields.Char()
    harvest_final = fields.Boolean("Last pick")
    note = fields.Text()

    @api.onchange("task_id")
    def _onchange_task(self):
        if self.task_id:
            self.crop_cycle_id = self.task_id.crop_cycle_id
            if self.task_id.farm_activity_type:
                self.entry_type = self.task_id.farm_activity_type
            if self.task_id.farm_planned_area_ha:
                self.area_ha = self.task_id.farm_planned_area_ha

    @api.onchange("crop_cycle_id")
    def _onchange_cycle(self):
        if self.crop_cycle_id and not self.area_ha:
            self.area_ha = self.crop_cycle_id.area_ha

    def _check(self):
        if self.entry_type == "harvest":
            if self.harvest_qty <= 0:
                raise ValidationError(_("Enter the harvested quantity."))
            return
        if (self.product_id and self.dose_per_ha <= 0) or (self.dose_per_ha and not self.product_id):
            raise ValidationError(_("Input and dose per ha belong together."))
        if self.hours and not self.employee_id:
            raise ValidationError(_("Hours need a person."))
        if self.equipment_id and self.equipment_id.farm_rate_basis == "hour" and self.equipment_hours <= 0:
            raise ValidationError(_("Enter the machine hours."))
        if not (self.product_id or self.hours or self.equipment_id):
            raise ValidationError(_("Nothing to register: add an input, hours or a machine."))

    def _prepare_measure_vals(self, area):
        """Hook for extensions (e.g. plant protection adds target and BBCH)."""
        return {
            "measure_type": self.entry_type,
            "date_start": self.date,
            "task_id": self.task_id.id,
            "note": self.note,
            "line_ids": [(0, 0, {"crop_cycle_id": self.crop_cycle_id.id, "area_ha": area})],
            "input_ids": [(0, 0, {"product_id": self.product_id.id, "dose_per_ha": self.dose_per_ha})]
            if self.product_id else [],
            "employee_line_ids": [(0, 0, {"employee_id": self.employee_id.id, "hours": self.hours})]
            if self.hours else [],
            "equipment_line_ids": [(0, 0, {"equipment_id": self.equipment_id.id,
                                           "hours": self.equipment_hours})]
            if self.equipment_id else [],
        }

    def action_save(self):
        self.ensure_one()
        self._check()
        area = self.area_ha or self.crop_cycle_id.area_ha
        if self.entry_type == "harvest":
            record = self.env["farm.harvest"].create({
                "crop_cycle_id": self.crop_cycle_id.id,
                "date": fields.Date.to_date(self.date),
                "quantity": self.harvest_qty,
                "is_final": self.harvest_final,
                "quality": self.quality,
                "task_id": self.task_id.id,
            })
        else:
            record = self.env["farm.measure"].create(self._prepare_measure_vals(area))
        record.action_confirm()
        return {
            "type": "ir.actions.act_window",
            "res_model": record._name,
            "res_id": record.id,
            "view_mode": "form",
            "target": "current",
        }
