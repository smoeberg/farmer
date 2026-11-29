from datetime import date, timedelta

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

    farm_fertilizer_year_start = fields.Selection(
        [(str(m), str(m)) for m in range(1, 13)], "Fertilizer year starts in month", default="1",
        help="Düngejahr (§ 2 DüV): calendar year by default; a farm may use another 12-month period. "
             "Annual summary, significant amounts and the 170 kg limit follow this period.")

    def farm_fertilizer_year(self, day):
        """(start, end, label year) of the fertilizer year containing ``day``. The label
        year is the calendar year in which the period starts."""
        self.ensure_one()
        month = int(self.farm_fertilizer_year_start or 1)
        year = day.year if day.month >= month else day.year - 1
        return self.farm_fertilizer_year_bounds(year) + (year,)

    def farm_fertilizer_year_bounds(self, year):
        month = int(self.farm_fertilizer_year_start or 1)
        start = date(year, month, 1)
        end = (date(year + 1, month, 1) if month > 1 else date(year + 1, 1, 1)) - timedelta(days=1)
        return start, end

    farm_organic = fields.Boolean(
        "Organic farm (EU 2018/848)",
        help="Fertilizers must be marked as permitted in organic production; others are blocked.")
