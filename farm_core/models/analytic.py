from odoo import fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    farm_measure_id = fields.Many2one("farm.measure", index="btree_not_null", readonly=True)
    farm_crop_cycle_id = fields.Many2one("farm.crop.cycle", index="btree_not_null", readonly=True)
    farm_cost_kind = fields.Selection(
        [("labour", "Labour"), ("machine", "Machine")], readonly=True,
    )
    farm_is_reversal = fields.Boolean(readonly=True)
