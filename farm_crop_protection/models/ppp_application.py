"""Plant protection records: one line per product x crop cycle x application.

Fields follow the record-keeping duty of Art. 67 Reg. (EC) 1107/2009 as specified by
Implementing Reg. (EU) 2023/564 (user, product name + approval number, date/time,
dose, area, crop (EPPO), location; plus BBCH, target and pre-harvest interval).
Records are never deleted: a returned measure marks them 'reversed'.
"""
from datetime import timedelta

from odoo import api, fields, models


class FarmPppApplication(models.Model):
    _name = "farm.ppp.application"
    _description = "Plant protection record"
    _order = "date desc, id desc"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="restrict", index=True, readonly=True)
    company_id = fields.Many2one(related="measure_id.company_id", store=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", required=True, ondelete="restrict", index=True, readonly=True)
    field_id = fields.Many2one(related="crop_cycle_id.field_id", store=True, string="Field")
    bed_id = fields.Many2one(related="crop_cycle_id.bed_id", store=True)
    date = fields.Date(required=True, index=True, readonly=True)
    datetime_start = fields.Datetime("Start", readonly=True)
    datetime_end = fields.Datetime("End", readonly=True)
    product_id = fields.Many2one("product.product", required=True, readonly=True)
    product_name = fields.Char(readonly=True)
    kennr = fields.Char("Approval no.", index=True, readonly=True)
    use_id = fields.Many2one("farm.ppp.use", "Approved use", readonly=True)
    crop_eppo = fields.Char("Crop (EPPO)", readonly=True)
    crop_name = fields.Char(readonly=True)
    bbch_stage = fields.Char("BBCH", readonly=True)
    target = fields.Char("Target / reason", readonly=True)
    dose_per_ha = fields.Float(digits=(16, 4), readonly=True)
    uom_id = fields.Many2one("uom.uom", "Unit", readonly=True)
    area_ha = fields.Float("Treated area (ha)", digits=(16, 4), readonly=True)
    total_quantity = fields.Float(digits=(16, 4), readonly=True)
    applicator_ids = fields.Many2many("hr.employee", string="Applicators", readonly=True)
    applicator_names = fields.Char(readonly=True)
    equipment_names = fields.Char("Equipment", readonly=True)
    waiting_days = fields.Integer("Pre-harvest interval (days)", readonly=True)
    waiting_known = fields.Boolean(readonly=True)
    harvest_allowed_from = fields.Date(readonly=True, index=True)
    override_reason = fields.Text(readonly=True)
    state = fields.Selection([("done", "Done"), ("reversed", "Reversed")], default="done", required=True,
                             readonly=True, index=True)

    @api.model
    def _create_for_measure(self, measure):
        day = fields.Date.to_date(measure.date_start)
        checks = measure.ppp_check_ids
        vals_list = []
        for item in measure.input_ids.filtered("is_ppp"):
            for line in measure.line_ids:
                cycle = line.crop_cycle_id
                chosen = checks.filtered(lambda c, cy=cycle, it=item: c.rule == "use"
                                         and c.crop_cycle_id == cy and c.product_id == it.product_id)[:1]
                use = chosen.use_id
                days, known = 0, False
                if use and cycle.eppo_code:
                    wait, _remark, _rec = use.waiting_days(cycle.eppo_code, cycle.bed_id.production_system)
                    if wait is not None:
                        days, known = wait, True
                vals_list.append({
                    "measure_id": measure.id,
                    "crop_cycle_id": cycle.id,
                    "date": day,
                    "datetime_start": measure.date_start,
                    "datetime_end": measure.date_end,
                    "product_id": item.product_id.id,
                    "product_name": item.product_id.farm_ppp_product_id.name or item.product_id.name,
                    "kennr": item.product_id.farm_ppp_approval_number,
                    "use_id": use.id,
                    "crop_eppo": cycle.eppo_code,
                    "crop_name": cycle.product_id.display_name,
                    "bbch_stage": line.bbch_stage,
                    "target": item.ppp_target,
                    "dose_per_ha": item.dose_per_ha,
                    "uom_id": item.product_id.uom_id.id,
                    "area_ha": line.area_ha,
                    "total_quantity": item.dose_per_ha * line.area_ha,
                    "applicator_ids": [(6, 0, measure.employee_line_ids.employee_id.ids)],
                    "applicator_names": ", ".join(measure.employee_line_ids.employee_id.mapped("name")),
                    "equipment_names": ", ".join(measure.equipment_line_ids.equipment_id.mapped("name")),
                    "waiting_days": days,
                    "waiting_known": known,
                    "harvest_allowed_from": day + timedelta(days=days),
                    "override_reason": measure.ppp_override_reason if measure.ppp_override_by_id else False,
                })
        # Compliance records are generated only by this trusted server-side flow.
        # Ordinary users have read-only ACLs on the record model.
        return self.sudo().create(vals_list)


class FarmCropCycle(models.Model):
    _inherit = "farm.crop.cycle"

    ppp_application_ids = fields.One2many("farm.ppp.application", "crop_cycle_id", "PPP records")
    harvest_allowed_from = fields.Date(
        compute="_compute_harvest_allowed_from", store=True,
        help="Latest end of a pre-harvest interval from plant protection on this crop cycle.")

    @api.depends("ppp_application_ids.state", "ppp_application_ids.harvest_allowed_from")
    def _compute_harvest_allowed_from(self):
        for rec in self:
            dates = rec.ppp_application_ids.filtered(lambda a: a.state == "done").mapped("harvest_allowed_from")
            rec.harvest_allowed_from = max(dates) if dates else False
