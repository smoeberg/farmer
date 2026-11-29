"""Farm-level totals shared by the checks before a fertilizer application and by the
annual summary (Anlage 5), so both use the same formula."""
from datetime import timedelta

from odoo import api, models

from .rules import COMPOST_KINDS


class FarmNutrientLedger(models.AbstractModel):
    _name = "farm.nutrient.ledger"
    _description = "Farm fertilizer totals"

    @api.model
    def _records(self, company, start, end, exclude_measure=None, extra=None):
        domain = [("company_id", "=", company.id), ("state", "=", "done"),
                  ("date", ">=", start), ("date", "<=", end)] + (extra or [])
        if exclude_measure:
            domain.append(("measure_id", "!=", exclude_measure.id))
        return self.env["farm.nutrient.application"].search(domain)

    @api.model
    def organic_n_kg(self, company, year, exclude_measure=None, years=3):
        """Total N from organic fertilizers counted for fertilizer year ``year`` (§ 6 (4)):
        other organic fertilizers in full in their year; compost spread evenly over
        ``years`` years (510 kg/ha in three years)."""
        start, end = company.farm_fertilizer_year_bounds(year)
        records = self._records(company, start, end, exclude_measure, [("is_organic", "=", True)])
        total = sum(r.n_total_kg for r in records if r.fertilizer_kind not in COMPOST_KINDS)
        cstart, _cend = company.farm_fertilizer_year_bounds(year - years + 1)
        compost = self._records(company, cstart, end, exclude_measure,
                                [("fertilizer_kind", "in", list(COMPOST_KINDS))])
        return total + sum(compost.mapped("n_total_kg")) / float(years or 1)

    @api.model
    def farm_area(self, company):
        return sum(self.env["farm.field"].search([("company_id", "=", company.id)]).mapped("area_ha"))

    @api.model
    def nitrate_totals(self, company, year, reduction_pct, exclude_measure=None):
        """§ 13a: (reduced requirement, requirement, applied available N) in kg on beds in
        nitrate areas for fertilizer year ``year``. Requirement = line 12 (without later
        surcharges) x area of the approved requirements of the crop cycles of that year."""
        plans = self.env["farm.nutrient.plan"].search([
            ("company_id", "=", company.id), ("state", "=", "approved"), ("nitrate_area", "=", True),
            ("harvest_year", "=", year)])
        requirement = sum(p.n_requirement_ha * p.area_ha for p in plans)
        start, end = company.farm_fertilizer_year_bounds(year)
        applied = sum(self._records(company, start, end, exclude_measure,
                                    [("nitrate_area", "=", True)]).mapped("n_available_kg"))
        return requirement * (1 - reduction_pct / 100.0), requirement, applied

    @api.model
    def dry_matter_t(self, bed, day, years=3, exclude_measure=None):
        """Bio-waste dry matter (t) applied on ``bed`` in the ``years`` years up to ``day`` (BioAbfV § 6)."""
        domain = [("bed_id", "=", bed.id), ("state", "=", "done"), ("bioabfv", "=", True),
                  ("date", ">", day - timedelta(days=365 * years)), ("date", "<=", day)]
        if exclude_measure:
            domain.append(("measure_id", "!=", exclude_measure.id))
        return sum(self.env["farm.nutrient.application"].search(domain).mapped("dry_matter_t"))
