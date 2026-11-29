from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    farm_measure_id = fields.Many2one("farm.measure", index="btree_not_null", readonly=True)
    farm_crop_cycle_id = fields.Many2one("farm.crop.cycle", index="btree_not_null", readonly=True)
    farm_cost_kind = fields.Selection(
        [("labour", "Labour"), ("machine", "Machine")], readonly=True,
    )
    farm_is_reversal = fields.Boolean(readonly=True)

    # farm.crop.cycle.cost_total / analytic_line_ids are non-stored and read the
    # lines with a search; drop their cache whenever lines change in this transaction.
    def _farm_invalidate_cycle_costs(self):
        self.env["farm.crop.cycle"].invalidate_model(["analytic_line_ids", "cost_total"])

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        self._farm_invalidate_cycle_costs()
        return res

    def write(self, vals):
        res = super().write(vals)
        self._farm_invalidate_cycle_costs()
        return res

    def unlink(self):
        res = super().unlink()
        self._farm_invalidate_cycle_costs()
        return res
