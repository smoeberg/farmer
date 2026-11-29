"""Schlagpass: everything that happened on a field in one harvest year, on paper.

The report is built from the operational records (crop cycles, measures, harvests);
farm_crop_protection and farm_nutrient add their sections by inheriting the template."""
from odoo import api, fields, models


class FarmFieldPassport(models.TransientModel):
    _name = "farm.field.passport"
    _description = "Field passport (Schlagpass)"

    field_ids = fields.Many2many("farm.field", string="Fields", required=True)
    year = fields.Integer("Harvest year", required=True,
                          default=lambda self: fields.Date.context_today(self).year)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get("active_model") == "farm.field" and self.env.context.get("active_ids"):
            res["field_ids"] = [(6, 0, self.env.context["active_ids"])]
        return res

    def _cycles(self, field):
        return self.env["farm.crop.cycle"].search(
            [("field_id", "=", field.id), ("harvest_year", "=", self.year), ("state", "!=", "cancel")],
            order="bed_id, planned_plant_date, id")

    def _measures(self, field):
        lines = self.env["farm.measure.line"].search([
            ("crop_cycle_id", "in", self._cycles(field).ids), ("measure_id.state", "=", "confirmed")])
        return lines.measure_id.sorted("date_start")

    def _harvests(self, field):
        return self.env["farm.harvest"].search(
            [("crop_cycle_id", "in", self._cycles(field).ids), ("state", "=", "done")], order="date, id")

    def action_print(self):
        return self.env.ref("farm_core.action_report_field_passport").report_action(self)
