from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .farm_crop_profile import FARM_ACTIVITY_TYPES


class ProjectTask(models.Model):
    """Planned field work is an ordinary project task (deadline, assignees,
    stages, Gantt, activities, mobile). The farm only adds the link to the crop
    cycle and a button that turns the task into a measure or a harvest."""
    _inherit = "project.task"

    crop_cycle_id = fields.Many2one("farm.crop.cycle", index="btree_not_null", tracking=True)
    farm_bed_id = fields.Many2one(related="crop_cycle_id.bed_id", store=True, string="Bed")
    farm_field_id = fields.Many2one(related="crop_cycle_id.field_id", store=True, string="Farm field")
    farm_activity_type = fields.Selection(FARM_ACTIVITY_TYPES, string="Field activity")
    farm_task_template_id = fields.Many2one("farm.crop.task.template", readonly=True, copy=False)
    farm_planned_area_ha = fields.Float("Planned area (ha)", digits=(16, 4))
    farm_measure_ids = fields.One2many("farm.measure", "task_id", "Measures")
    farm_harvest_ids = fields.One2many("farm.harvest", "task_id", "Harvests")

    def action_farm_register(self):
        """Open a pre-filled measure (or harvest) for this task."""
        self.ensure_one()
        if not self.crop_cycle_id:
            raise UserError(_("Link the task to a crop cycle first."))
        area = self.farm_planned_area_ha or self.crop_cycle_id.area_ha
        if self.farm_activity_type == "harvest":
            return {
                "type": "ir.actions.act_window",
                "res_model": "farm.harvest",
                "view_mode": "form",
                "target": "current",
                "context": {"default_crop_cycle_id": self.crop_cycle_id.id, "default_task_id": self.id},
            }
        return {
            "type": "ir.actions.act_window",
            "res_model": "farm.measure",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_task_id": self.id,
                "default_measure_type": self.farm_activity_type or "other",
                "default_line_ids": [(0, 0, {"crop_cycle_id": self.crop_cycle_id.id, "area_ha": area})],
            },
        }

    def _farm_mark_done(self):
        open_tasks = self.filtered(lambda t: not t.is_closed)
        if open_tasks:
            open_tasks.state = "1_done"
