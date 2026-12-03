from odoo import _, api, fields, models\nfrom odoo.exceptions import ValidationError

from .rules import ANLAGE3_DEFAULT_PCT, FERTILIZER_KINDS


class ProductTemplate(models.Model):
    _inherit = "product.template"

    farm_fertilizer_kind = fields.Selection(FERTILIZER_KINDS, "Fertilizer type")
    farm_n_per_unit = fields.Float("Total N per unit (kg)", digits=(16, 4),
                                   help="kg total nitrogen per 1 unit of the product's unit of measure, "
                                        "e.g. 0.27 for KAS 27 % sold in kg, 4.2 for slurry in m³.")
    farm_n_available_pct = fields.Float("Available N (%)", default=100.0,
                                        help="Share of total N counted against the requirement. 100 % for mineral "
                                             "fertilizers; for organic fertilizers the NH4-N share or the minimum "
                                             "efficiency of Anlage 3 DüV.")
    farm_nh4_per_unit = fields.Float("NH4-N per unit (kg)", digits=(16, 4))
    farm_p2o5_per_unit = fields.Float("P2O5 per unit (kg)", digits=(16, 4))
    farm_k2o_per_unit = fields.Float("K2O per unit (kg)", digits=(16, 4))
    farm_organic_permitted = fields.Boolean(
        "Permitted in organic production",
        help="Listed in Annex II of Reg. (EU) 2021/1165 (and, if relevant, allowed by the organic association).")
    farm_dry_matter_pct = fields.Float("Dry matter (%)", help="TM of the product as delivered (Prüfzeugnis).")
    farm_bioabfv = fields.Boolean("Bio-waste (BioAbfV)",
                                  help="Compost or digestate from bio-waste: the BioAbfV dry matter limit applies.")
    farm_bioabfv_low_metal = fields.Boolean(
        "Heavy metals below § 4 (3) Satz 2 BioAbfV",
        help="Per the supplier's analysis: allows 30 instead of 20 t dry matter per ha in three years.")
    farm_analysis_ids = fields.One2many("farm.fertilizer.analysis", "product_tmpl_id", "Quality analyses")
    farm_analysis_id = fields.Many2one(
        "farm.fertilizer.analysis", "Current quality analysis",
        domain="[('product_tmpl_id', '=', id)]",
        help="Supporting evidence only; it does not automatically overwrite nutrient master values.")
    farm_quality_reference = fields.Char(
        "Quality document", help="Prüfzeugnis / delivery note with the analysis (BioAbfV, DüMV, RAL/BGK).")
    farm_is_fertilizer = fields.Boolean("Fertilizer", compute="_compute_farm_is_fertilizer", store=True)
    farm_duev_code = fields.Char("DüV crop code",
                                 help="Code of the crop in the DüV rule set (Anlage 4 Tabelle 4), e.g. moehren_wasch.")
    farm_p2o5_removal_per_dt = fields.Float("P2O5 removal (kg per dt yield)", digits=(16, 3),
                                            help="Used for the phosphate requirement (removal with the harvest).")

    @api.constrains("farm_analysis_id")
    def _check_farm_analysis_product(self):
        for rec in self:
            if rec.farm_analysis_id and rec.farm_analysis_id.product_tmpl_id != rec:
                raise ValidationError(_("The selected quality analysis belongs to another product."))

    @api.depends("farm_n_per_unit", "farm_p2o5_per_unit")
    def _compute_farm_is_fertilizer(self):
        for rec in self:
            rec.farm_is_fertilizer = rec.farm_n_per_unit > 0 or rec.farm_p2o5_per_unit > 0

    @api.onchange("farm_fertilizer_kind")
    def _onchange_farm_fertilizer_kind(self):
        """Anlage 3 minimum efficiency as a starting value (arable land)."""
        untouched = self.farm_n_available_pct in (0.0, 100.0, *ANLAGE3_DEFAULT_PCT.values())
        if untouched:
            self.farm_n_available_pct = ANLAGE3_DEFAULT_PCT.get(self.farm_fertilizer_kind, 100.0)

    def _farm_dry_matter_t(self, qty):
        """Tonnes of dry matter in ``qty`` units, or None if the product is not sold by weight
        or has no dry matter content."""
        self.ensure_one()
        if not self.farm_dry_matter_pct:
            return None
        kg = self.env.ref("uom.product_uom_kgm")

        def root(u):
            while u.relative_uom_id:
                u = u.relative_uom_id
            return u
        if root(self.uom_id) != root(kg):
            return None
        return self.uom_id._compute_quantity(qty, kg, round=False) / 1000.0 * self.farm_dry_matter_pct / 100.0

    def _farm_nutrients(self, qty):
        """Nutrients (kg) in ``qty`` units of the product's own UoM."""
        self.ensure_one()
        n_total = qty * self.farm_n_per_unit
        kind = self.farm_fertilizer_kind or "mineral"
        pct = self.farm_n_available_pct if self.farm_n_available_pct or kind != "mineral" else 100.0
        return {
            "n_total": n_total,
            "n_available": n_total * pct / 100.0,
            "nh4": qty * self.farm_nh4_per_unit,
            "p2o5": qty * self.farm_p2o5_per_unit,
            "k2o": qty * self.farm_k2o_per_unit,
            "kind": kind,
        }
