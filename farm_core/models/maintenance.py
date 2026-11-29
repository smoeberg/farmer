from odoo import fields, models


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    farm_rate_basis = fields.Selection(
        [("hour", "Per hour"), ("ha", "Per hectare")],
        string="Cost basis", default="hour",
    )
    farm_cost_rate = fields.Float("Cost rate", help="Cost per hour or per hectare, see Cost basis.")
