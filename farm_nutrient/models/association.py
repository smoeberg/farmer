"""Rules of organic associations (Bioland, Naturland, ...) on top of EU organic and DüV.

Association rules are private standards that change often, so all figures are data
on ``farm.organic.association``. The checks use them only when the company is an
organic farm and has an association set."""
from odoo import api, fields, models

from .rules import COMPOST_KINDS, SOLID_KINDS

CREDIT_SLOW_KINDS = SOLID_KINDS  # solid manure and compost: C-rich, slow-acting


class FarmOrganicAssociation(models.Model):
    _name = "farm.organic.association"
    _description = "Organic association (fertilizer rules)"
    _order = "name"

    name = fields.Char(required=True, translate=False)
    active = fields.Boolean(default=True)
    rules_version = fields.Char("Guidelines version", help="E.g. 'Bioland-Richtlinien 23./24.03.2026'.")
    verified = fields.Boolean("Figures checked against the guidelines",
                              help="Leave unchecked until the figures have been compared with the current guidelines.")
    n_limit_ha = fields.Float(
        "N limit outdoor vegetables (kg N/ha and year)",
        help="Credited N from farm manure and organic fertilizers, average of the outdoor area. 0 = not checked.")
    purchased_n_limit_ha = fields.Float(
        "Purchased N limit (kg N/ha and year)",
        help="Credited N from fertilizers not produced on the farm. 0 = not checked.")
    exclude_greenhouse = fields.Boolean("Greenhouses not included", default=True,
                                        help="Greenhouse beds and their applications are left out of the average.")
    credit_slow_pct = fields.Float("Credited share, solid manure / compost (%)", default=100.0)
    credit_fast_pct = fields.Float("Credited share, slurry / commercial organic (%)", default=100.0)
    compost_flat_kg_per_t = fields.Float(
        "Approved compost: kg N per t fresh mass",
        help="If set, compost marked as approved by the association counts with this flat value instead of "
             "the credited share (Bioland Anhang 5.12.2: 2 kg N/t FM).")
    compost_tm_limit_t = fields.Float("Compost limit (t dry matter/ha in 3 years)",
                                      help="Stricter limit of the association; 0 = only BioAbfV.")
    compost_tm_limit_certified_t = fields.Float("Compost limit, quality-assured (t dry matter/ha in 3 years)",
                                                help="For compost marked as quality-assured (RAL/BGK); 0 = as above.")
    note = fields.Text()

    def credited_n(self, kind, n_total, fresh_mass_t, approved_compost):
        """kg N credited against the association limits for one application."""
        self.ensure_one()
        if kind in COMPOST_KINDS and approved_compost and self.compost_flat_kg_per_t and fresh_mass_t:
            return fresh_mass_t * self.compost_flat_kg_per_t
        pct = self.credit_slow_pct if kind in CREDIT_SLOW_KINDS else self.credit_fast_pct
        return n_total * pct / 100.0

    def compost_limit(self, quality_assured):
        self.ensure_one()
        if quality_assured and self.compost_tm_limit_certified_t:
            return self.compost_tm_limit_certified_t
        return self.compost_tm_limit_t


class ResCompany(models.Model):
    _inherit = "res.company"

    farm_association_id = fields.Many2one(
        "farm.organic.association", "Organic association",
        help="Its fertilizer rules apply in addition to EU organic and DüV (only for organic farms).")

    def _farm_association(self):
        self.ensure_one()
        return self.farm_association_id if self.farm_organic else self.env["farm.organic.association"]


class ProductTemplate(models.Model):
    _inherit = "product.template"

    farm_association_ids = fields.Many2many(
        "farm.organic.association", "farm_product_association_rel", "product_tmpl_id", "association_id",
        "Permitted by associations",
        help="The association's positive list (e.g. Bioland Anhang 5.12.3) or the supplier's "
             "'geeignet für ...' mark on the Prüfzeugnis.")
    farm_own_production = fields.Boolean(
        "Produced on the farm", help="Own farm manure or compost; otherwise the product counts as purchased.")
    farm_quality_assured = fields.Boolean("Quality-assured (RAL/BGK)")

    def _farm_fresh_mass_t(self, qty):
        """Tonnes of fresh mass in ``qty`` units, or None if the product is not sold by weight."""
        self.ensure_one()
        kg = self.env.ref("uom.product_uom_kgm")

        def root(u):
            while u.relative_uom_id:
                u = u.relative_uom_id
            return u
        if root(self.uom_id) != root(kg):
            return None
        return self.uom_id._compute_quantity(qty, kg, round=False) / 1000.0


class FarmNutrientLedger(models.AbstractModel):
    _inherit = "farm.nutrient.ledger"

    @api.model
    def association_area(self, company, association):
        beds = self.env["farm.bed"].search([("field_id.company_id", "=", company.id)])
        if association.exclude_greenhouse:
            beds = beds.filtered(lambda b: b.production_system != "greenhouse")
        return sum(beds.mapped("area_ha"))

    @api.model
    def association_n_kg(self, company, association, year, exclude_measure=None):
        """(credited N, credited purchased N) in kg for fertilizer year ``year``."""
        start, end = company.farm_fertilizer_year_bounds(year)
        records = self._records(company, start, end, exclude_measure)
        if association.exclude_greenhouse:
            records = records.filtered(lambda r: r.bed_id.production_system != "greenhouse")
        total = purchased = 0.0
        for r in records:
            tmpl = r.product_id.product_tmpl_id
            n = association.credited_n(r.fertilizer_kind, r.n_total_kg, r.fresh_mass_t,
                                       association in tmpl.farm_association_ids)
            total += n
            if not r.own_production:
                purchased += n
        return total, purchased
