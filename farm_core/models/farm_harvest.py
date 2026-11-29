from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class FarmHarvest(models.Model):
    """Thin harvest registration. Once confirmed, the quantity lives on the
    stock move (bed -> harvest stock) and the lot; this record only keeps the
    agronomic context and the links."""
    _name = "farm.harvest"
    _description = "Harvest (one pick from one crop cycle)"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(related="crop_cycle_id.company_id", store=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", required=True, ondelete="restrict", index=True)
    bed_id = fields.Many2one(related="crop_cycle_id.bed_id", store=True)
    product_id = fields.Many2one(related="crop_cycle_id.product_id", store=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    quantity = fields.Float(required=True, digits="Product Unit")
    uom_id = fields.Many2one(related="product_id.uom_id")
    quality = fields.Char(help="Grade / quality class of this pick.")
    lot_id = fields.Many2one("stock.lot", readonly=True, copy=False)
    picking_id = fields.Many2one("stock.picking", readonly=True, copy=False)
    task_id = fields.Many2one("project.task", "Planned task", index="btree_not_null")
    state = fields.Selection([("draft", "Draft"), ("done", "Done")], default="draft", required=True, copy=False)
    is_final = fields.Boolean("Last pick", help="Harvest of this crop cycle is complete with this pick. "
                                                "Earlier picks keep the crop cycle active.")

    @api.depends("crop_cycle_id", "date")
    def _compute_name(self):
        for rec in self:
            rec.name = "%s / %s" % (rec.crop_cycle_id.name or "", rec.date or "")

    def _lot_name(self):
        """Convention: <field no.>-<bed>-<harvest year>-<YYYYMMDD>[-n]"""
        self.ensure_one()
        cycle = self.crop_cycle_id
        base = "%s-%s-%s-%s" % (
            cycle.bed_id.field_id.field_number or cycle.bed_id.field_id.name,
            cycle.bed_id.bed_number or cycle.bed_id.name,
            cycle.harvest_year,
            self.date.strftime("%Y%m%d"),
        )
        name, n = base, 1
        Lot = self.env["stock.lot"]
        while Lot.search_count([("name", "=", name), ("product_id", "=", self.product_id.id)]):
            n += 1
            name = "%s-%s" % (base, n)
        return name

    def action_confirm(self):
        for rec in self:
            if rec.state != "draft" or rec.picking_id:
                raise UserError(_("Harvest %s is already confirmed.", rec.name))
            if rec.quantity <= 0:
                raise ValidationError(_("Harvested quantity must be positive."))
            product = rec.product_id
            if not product.is_storable:
                raise ValidationError(_("The crop product must track inventory."))
            if not product.tracking and rec._farm_require_lot():
                raise ValidationError(_(
                    "%s is not tracked by lots. Harvests must be traceable to their crop cycle "
                    "(EU 178/2002 Art. 18): set 'Track by lots' on the crop product.", product.display_name))
            warehouse = rec.bed_id.field_id.warehouse_id
            picking_type = warehouse._farm_picking_type("harvest")
            lot = False
            if product.tracking:
                lot = self.env["stock.lot"].create({
                    "name": rec._lot_name(),
                    "product_id": product.id,
                    "company_id": rec.company_id.id,
                    "crop_cycle_id": rec.crop_cycle_id.id,
                })
            picking = self.env["stock.picking"].create({
                "picking_type_id": picking_type.id,
                "location_id": rec.bed_id.stock_location_id.id,
                "location_dest_id": warehouse.lot_stock_id.id,
                "origin": rec.name,
                "company_id": rec.company_id.id,
                "farm_harvest_id": rec.id,
            })
            move = self.env["stock.move"].create({
                "picking_id": picking.id,
                "product_id": product.id,
                "uom_id": product.uom_id.id,
                "product_uom_qty": rec.quantity,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "company_id": rec.company_id.id,
                "crop_cycle_id": rec.crop_cycle_id.id,
                "farm_is_harvest": True,
            })
            picking.action_confirm()
            move.quantity = rec.quantity
            move.picked = True
            if lot:
                move.move_line_ids.lot_id = lot
            res = picking.button_validate()
            if res is not True or picking.state != "done":
                raise UserError(_("Harvest transfer %s could not be validated.", picking.name))
            rec.write({"lot_id": lot.id if lot else False, "picking_id": picking.id, "state": "done"})
            rec.task_id._farm_mark_done()
            cycle = rec.crop_cycle_id
            if cycle.state in ("draft", "planned"):
                cycle.state = "active"
            if rec.is_final and cycle.state in ("draft", "planned", "active"):
                cycle.write({"state": "harvested", "actual_harvest_end": rec.date})
        return True

    @api.model
    def _farm_require_lot(self):
        """Lot tracking of crops is mandatory unless switched off explicitly
        (system parameter farm_core.require_harvest_lot = 0)."""
        value = self.env["ir.config_parameter"].sudo().get_str("farm_core.require_harvest_lot")
        return (value or "1").strip().lower() not in ("0", "false", "no")
