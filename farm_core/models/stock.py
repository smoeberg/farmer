from odoo import _, fields, models
from odoo.fields import Domain
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    crop_cycle_id = fields.Many2one("farm.crop.cycle", index="btree_not_null", copy=True)
    farm_measure_id = fields.Many2one("farm.measure", index="btree_not_null", copy=True)
    farm_measure_input_id = fields.Many2one("farm.measure.input", "Measure input line", index="btree_not_null",
                                            copy=True, readonly=True)

    def _prepare_merge_moves_distinct_fields(self):
        # two input lines of the same product (e.g. two lots) stay two moves
        return super()._prepare_merge_moves_distinct_fields() + ["farm_measure_input_id", "crop_cycle_id"]
    farm_is_harvest = fields.Boolean(copy=True)

    def _get_analytic_distribution(self):
        """Odoo 20 hook (stock_account): consumption moves carry the crop
        cycle's analytic account, so stock_account books the move's real
        value on the crop cycle. Harvest moves are deliberately excluded:
        the crop cycle's result is sales minus costs, never the stock value
        of the harvest (that would count the costs twice)."""
        if self.crop_cycle_id.analytic_account_id and not self.farm_is_harvest:
            return {str(self.crop_cycle_id.analytic_account_id.id): 100}
        return super()._get_analytic_distribution()

    def _get_valid_moves_domain(self):
        """project_stock_account (auto-installed with project + stock_account)
        only books analytic lines for pickings linked to a project, and only
        for picking types with 'analytic_costs'. Farm application moves are
        valid too: they carry the crop cycle instead of a project."""
        return Domain.OR([
            super()._get_valid_moves_domain(),
            [("crop_cycle_id", "!=", False), ("farm_is_harvest", "=", False)],
        ])


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    farm_application_type_id = fields.Many2one("stock.picking.type", "Field application type", copy=False)
    farm_harvest_type_id = fields.Many2one("stock.picking.type", "Harvest type", copy=False)

    def _farm_picking_type(self, kind):
        """Dedicated operation types, created on first use:
        - application (stock -> bed): analytic_costs = True
        - harvest (bed -> stock):     analytic_costs = False"""
        self.ensure_one()
        fname = "farm_%s_type_id" % kind
        if not self[fname]:
            is_app = kind == "application"
            self.sudo()[fname] = self.env["stock.picking.type"].sudo().create({
                "name": _("Field application") if is_app else _("Harvest"),
                "code": "internal",
                "sequence_code": "FA" if is_app else "HV",
                "warehouse_id": self.id,
                "company_id": self.company_id.id,
                # required defaults; every farm picking sets its real locations (stock <-> bed)
                "default_location_src_id": self.lot_stock_id.id,
                "default_location_dest_id": self.lot_stock_id.id,
                "analytic_costs": is_app,
                "use_create_lots": not is_app,
                "use_existing_lots": True,
            })
        return self[fname]


class StockPicking(models.Model):
    _inherit = "stock.picking"

    farm_measure_id = fields.Many2one("farm.measure", index="btree_not_null", copy=False, readonly=True)
    farm_harvest_id = fields.Many2one("farm.harvest", index="btree_not_null", copy=False, readonly=True)


class StockLot(models.Model):
    _inherit = "stock.lot"

    crop_cycle_id = fields.Many2one("farm.crop.cycle", index="btree_not_null", readonly=True)
    farm_bed_id = fields.Many2one(related="crop_cycle_id.bed_id", store=True)
    farm_field_id = fields.Many2one(related="crop_cycle_id.bed_id.field_id", store=True)


class StockLocation(models.Model):
    _inherit = "stock.location"

    def write(self, vals):
        # Single hierarchy: a bed's parent is driven by farm.bed.field_id only.
        if "location_id" in vals and not self.env.context.get("farm_hierarchy_sync"):
            beds = self.env["farm.bed"].sudo().search([("stock_location_id", "in", self.ids)])
            for bed in beds:
                if vals["location_id"] != bed.field_id.location_id.id:
                    raise UserError(_(
                        "The parent of bed location '%(bed)s' is controlled by its field. "
                        "Change the bed's field instead.", bed=bed.display_name))
        return super().write(vals)
