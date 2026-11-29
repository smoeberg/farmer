from odoo import api, fields, models

from .rules import FERTILIZER_KINDS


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
    farm_is_fertilizer = fields.Boolean("Fertilizer", compute="_compute_farm_is_fertilizer", store=True)
    farm_duev_code = fields.Char("DüV crop code",
                                 help="Code of the crop in the DüV rule set (Anlage 4 Tabelle 4), e.g. moehren_wasch.")
    farm_p2o5_removal_per_dt = fields.Float("P2O5 removal (kg per dt yield)", digits=(16, 3),
                                            help="Used for the phosphate requirement (removal with the harvest).")

    @api.depends("farm_n_per_unit", "farm_p2o5_per_unit")
    def _compute_farm_is_fertilizer(self):
        for rec in self:
            rec.farm_is_fertilizer = rec.farm_n_per_unit > 0 or rec.farm_p2o5_per_unit > 0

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
