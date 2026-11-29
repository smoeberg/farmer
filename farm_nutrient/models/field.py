from odoo import fields, models


class FarmField(models.Model):
    _inherit = "farm.field"

    farm_nitrate_area = fields.Boolean("Nitrate area (rotes Gebiet)",
                                       help="Field lies in a nitrate-polluted area under § 13a DüV / Land ordinance.")


class FarmBed(models.Model):
    _inherit = "farm.bed"

    farm_nitrate_area = fields.Boolean(related="field_id.farm_nitrate_area", store=True, string="Nitrate area")


class ResCompany(models.Model):
    _inherit = "res.company"

    farm_organic = fields.Boolean(
        "Organic farm (EU 2018/848)",
        help="Fertilizers must be marked as permitted in organic production; others are blocked.")
