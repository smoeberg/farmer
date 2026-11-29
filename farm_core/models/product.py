from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    farm_eppo_code = fields.Char(
        "EPPO code",
        help="EPPO code of the crop (e.g. DAUCS for carrot). Required for plant "
             "protection records under EU Regulation 2023/564.",
    )
    farm_ppp_approval_number = fields.Char(
        "PPP approval no.",
        help="Approval number (Zulassungsnummer) of a plant protection product, "
             "e.g. 006790-00.",
    )
