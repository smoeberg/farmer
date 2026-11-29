from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

from .farm_crop_profile import FARM_ACTIVITY_TYPES


def allocate(total, weights, digits=2):
    """Split ``total`` proportionally to ``weights``. Every share is rounded to
    ``digits``; the rounding remainder goes to the last share so that the
    shares always add up to ``total`` exactly (spec: visible rounding rest)."""
    weight_sum = sum(weights)
    if not weights or weight_sum <= 0:
        raise ValidationError(_("Cannot allocate on zero area."))
    shares = [float_round(total * w / weight_sum, precision_digits=digits) for w in weights[:-1]]
    shares.append(float_round(total - sum(shares), precision_digits=digits))
    return shares


class FarmMeasure(models.Model):
    _name = "farm.measure"
    _description = "Field measure (one work pass, possibly over several crop cycles)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_start desc, id desc"

    name = fields.Char(required=True, copy=False, readonly=True, default=lambda self: _("New"))
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    measure_type = fields.Selection(
        [t for t in FARM_ACTIVITY_TYPES if t[0] != "harvest"],
        required=True, default="other", tracking=True)
    task_id = fields.Many2one("project.task", "Planned task", index="btree_not_null",
                              domain="[('crop_cycle_id', '!=', False)]")
    date_start = fields.Datetime(required=True, default=fields.Datetime.now, tracking=True)
    date_end = fields.Datetime()
    line_ids = fields.One2many("farm.measure.line", "measure_id", "Crop cycles", copy=True)
    input_ids = fields.One2many("farm.measure.input", "measure_id", "Inputs", copy=True)
    employee_line_ids = fields.One2many("farm.measure.employee.line", "measure_id", "People", copy=True)
    equipment_line_ids = fields.One2many("farm.measure.equipment.line", "measure_id", "Machines", copy=True)
    picking_ids = fields.One2many("stock.picking", "farm_measure_id", "Transfers", readonly=True)
    move_ids = fields.One2many("stock.move", "farm_measure_id", readonly=True)
    analytic_line_ids = fields.One2many("account.analytic.line", "farm_measure_id", readonly=True)
    total_area_ha = fields.Float(digits=(16, 4), compute="_compute_total_area")
    state = fields.Selection(
        [("draft", "Draft"), ("confirmed", "Confirmed"), ("returned", "Returned")],
        default="draft", required=True, tracking=True, copy=False)
    return_reason = fields.Text(copy=False, tracking=True)
    returned_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    returned_date = fields.Datetime(readonly=True, copy=False)
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals["name"] in ("New", "/", _("New")):
                vals["name"] = self.env["ir.sequence"].next_by_code("farm.measure") or "/"
        return super().create(vals_list)

    @api.depends("line_ids.area_ha")
    def _compute_total_area(self):
        for rec in self:
            rec.total_area_ha = sum(rec.line_ids.mapped("area_ha"))

    # ------------------------------------------------------------------ confirm
    # Fields that may still change once a measure is confirmed or returned.
    _FARM_EDITABLE_AFTER_CONFIRM = {
        "note", "return_reason", "message_follower_ids", "message_ids", "activity_ids",
        "message_main_attachment_id",
    }

    def write(self, vals):
        if not self.env.context.get("farm_measure_internal") and any(rec.state != "draft" for rec in self):
            locked = set(vals) - self._FARM_EDITABLE_AFTER_CONFIRM
            if locked:
                raise UserError(_(
                    "Confirmed or returned measures cannot be changed (%s). Return the measure "
                    "and register a new one.", ", ".join(sorted(locked))))
        return super().write(vals)

    def _farm_lock_row(self):
        """Serialise concurrent confirm/return of the same measure (second click,
        two devices): the second transaction fails instead of booking twice."""
        self.env.cr.execute("SELECT id FROM farm_measure WHERE id IN %s FOR UPDATE NOWAIT", [tuple(self.ids)])
        self.invalidate_recordset(["state"])

    def action_confirm(self):
        self._farm_lock_row()
        for measure in self:
            if measure.state != "draft" or measure.picking_ids or measure.analytic_line_ids:
                raise UserError(_("Measure %s is already confirmed; it cannot be confirmed twice.", measure.name))
            measure._check_before_confirm()
            measure._create_and_validate_pickings()
            measure._create_labour_lines()
            measure._create_machine_lines()
            measure.with_context(farm_measure_internal=True).state = "confirmed"
            measure.task_id._farm_mark_done()
            cycles = measure.line_ids.crop_cycle_id.filtered(lambda c: c.state in ("draft", "planned"))
            cycles.state = "active"
            if measure.measure_type == "sowing":
                for cycle in measure.line_ids.crop_cycle_id.filtered(lambda c: not c.actual_plant_date):
                    cycle.actual_plant_date = fields.Date.to_date(measure.date_start)
        return True

    def _check_before_confirm(self):
        self.ensure_one()
        if not self.line_ids:
            raise ValidationError(_("Add at least one crop cycle."))
        for line in self.line_ids:
            if line.area_ha <= 0:
                raise ValidationError(_("Treated area must be positive (%s).", line.crop_cycle_id.name))
            if line.area_ha > line.crop_cycle_id.area_ha + 1e-6:
                raise ValidationError(_("Treated area exceeds the crop-cycle area (%s).", line.crop_cycle_id.name))
        valued_beds = self.line_ids.crop_cycle_id.bed_id.filtered(lambda b: b.usage in ("internal", "transit"))
        if valued_beds:
            # Prototype A, test 1: into an internal bed the input stays as stock on the
            # bed, the move is not valued, and Odoo leaves only an *estimated* analytic
            # line - inconsistent costs. Beds must be consumption (non-internal) locations.
            raise ValidationError(_(
                "Bed(s) %s are internal stock locations. Field applications require "
                "consumption beds (usage 'production' or 'inventory').",
                ", ".join(valued_beds.mapped("display_name"))))
        warehouses = self.line_ids.crop_cycle_id.bed_id.field_id.warehouse_id
        if len(warehouses) > 1:
            raise ValidationError(_(
                "One measure cannot span several warehouses (%s). Register one measure per warehouse.",
                ", ".join(warehouses.mapped("name"))))
        foreign = self.line_ids.crop_cycle_id.filtered(lambda c: c.company_id != self.company_id)
        if foreign:
            raise ValidationError(_("Crop cycles %(c)s belong to another company than measure %(m)s.",
                                    c=", ".join(foreign.mapped("name")), m=self.name))

    def _create_and_validate_pickings(self):
        """One stock move per input x crop cycle, destination = that cycle's
        bed. One picking per bed. The move carries crop_cycle_id, so the
        stock_account hook books its real value on the cycle's analytic account."""
        self.ensure_one()
        if not self.input_ids:
            return self.env["stock.picking"]
        warehouse = self.line_ids.crop_cycle_id.bed_id.field_id.warehouse_id
        picking_type = warehouse._farm_picking_type("application")
        source = warehouse.lot_stock_id
        moves_by_bed = defaultdict(list)
        for line in self.line_ids:
            for item in self.input_ids:
                qty = line.area_ha * item.dose_per_ha
                if qty <= 0:
                    raise ValidationError(_("Calculated quantity must be positive."))
                moves_by_bed[line.crop_cycle_id.bed_id].append((line, item, qty))
        pickings = self.env["stock.picking"]
        for bed, rows in moves_by_bed.items():
            picking = self.env["stock.picking"].create({
                "picking_type_id": picking_type.id,
                "location_id": source.id,
                "location_dest_id": bed.stock_location_id.id,
                "origin": self.name,
                "company_id": self.company_id.id,
                "farm_measure_id": self.id,
            })
            self.env["stock.move"].create([{
                "picking_id": picking.id,
                "product_id": item.product_id.id,
                "uom_id": item.product_id.uom_id.id,
                "product_uom_qty": qty,
                "location_id": source.id,
                "location_dest_id": bed.stock_location_id.id,
                "company_id": self.company_id.id,
                "crop_cycle_id": line.crop_cycle_id.id,
                "farm_measure_id": self.id,
                "farm_measure_input_id": item.id,
            } for line, item, qty in rows])
            picking.action_confirm()
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
                item = move.farm_measure_input_id      # the input line this move comes from
                if item.lot_id:
                    move.move_line_ids.lot_id = item.lot_id
            res = picking.button_validate()
            if res is not True or picking.state != "done":
                raise UserError(_("Transfer %s could not be validated automatically.", picking.name))
            pickings |= picking
        return pickings

    def _crop_column(self):
        return self.env["farm.crop.cycle"]._crop_plan()._column_name()

    def _create_labour_lines(self):
        """Each person's own hours become real timesheets (project 'Field work'),
        split over the crop cycles by area. The crop-cycle plan column is set
        explicitly; hr_timesheet keeps it (it only fills missing plan columns)."""
        self.ensure_one()
        project = self.env.ref("farm_core.project_field_work")
        fname = self._crop_column()
        weights = self.line_ids.mapped("area_ha")
        vals_list = []
        for emp_line in self.employee_line_ids:
            if emp_line.hours <= 0:
                raise ValidationError(_("Hours must be positive for %s.", emp_line.employee_id.name))
            for line, hours in zip(self.line_ids, allocate(emp_line.hours, weights)):
                vals_list.append({
                    "name": "%s – %s" % (self.name, dict(self._fields["measure_type"].selection)[self.measure_type]),
                    "project_id": project.id,
                    "employee_id": emp_line.employee_id.id,
                    "unit_amount": hours,
                    "date": fields.Date.to_date(self.date_start),
                    fname: line.crop_cycle_id.analytic_account_id.id,
                    "farm_measure_id": self.id,
                    "farm_crop_cycle_id": line.crop_cycle_id.id,
                    "farm_cost_kind": "labour",
                })
        return self.env["account.analytic.line"].create(vals_list)

    def _create_machine_lines(self):
        self.ensure_one()
        fname = self._crop_column()
        weights = self.line_ids.mapped("area_ha")
        currency = self.company_id.currency_id
        vals_list = []
        for eq_line in self.equipment_line_ids:
            cost = eq_line.cost
            if currency.is_zero(cost):
                continue
            for line, share in zip(self.line_ids, allocate(cost, weights, currency.decimal_places)):
                vals_list.append({
                    "name": "%s – %s" % (self.name, eq_line.equipment_id.name),
                    "amount": -share,
                    "unit_amount": eq_line.basis_quantity * line.area_ha / sum(weights),
                    "date": fields.Date.to_date(self.date_start),
                    "company_id": self.company_id.id,
                    fname: line.crop_cycle_id.analytic_account_id.id,
                    "farm_measure_id": self.id,
                    "farm_crop_cycle_id": line.crop_cycle_id.id,
                    "farm_cost_kind": "machine",
                })
        return self.env["account.analytic.line"].create(vals_list)

    # ------------------------------------------------------------------ return
    def action_return(self):
        """A confirmed measure is never deleted: stock comes back through a return
        transfer (stock_account reverses the analytic cost of the stock moves),
        labour and machine lines get explicit counter-lines."""
        self._farm_lock_row()
        for measure in self:
            if measure.state != "confirmed":
                raise UserError(_("Only confirmed measures can be returned."))
            if not (measure.return_reason or "").strip():
                raise UserError(_("Enter a reason before returning measure %s.", measure.name))
            for picking in measure.picking_ids.filtered(lambda p: p.state == "done" and not p.return_id):
                ret = picking._create_return()
                ret.farm_measure_id = measure
                ret.action_confirm()
                for move in ret.move_ids:
                    # Odoo 20 creates return moves with 0 demand (quantities are
                    # normally entered in the UI); return the full original quantity.
                    qty = move.origin_returned_move_id.quantity
                    move.product_uom_qty = qty
                    move.quantity = qty
                    move.picked = True
                res = ret.button_validate()
                if res is not True or ret.state != "done":
                    raise UserError(_("Return transfer %s could not be validated.", ret.name))
            originals = measure.analytic_line_ids.filtered(
                lambda l: l.farm_cost_kind in ("labour", "machine") and not l.farm_is_reversal)
            fname = measure._crop_column()
            counter = []
            for line in originals:
                vals = {
                    "name": _("Reversal: %s", line.name),
                    "unit_amount": -line.unit_amount,
                    "date": fields.Date.context_today(self),
                    fname: line[fname].id,
                    "farm_measure_id": measure.id,
                    "farm_crop_cycle_id": line.farm_crop_cycle_id.id,
                    "farm_cost_kind": line.farm_cost_kind,
                    "farm_is_reversal": True,
                    "company_id": line.company_id.id,
                }
                if line.project_id:   # timesheet: amount is recomputed from hours
                    vals.update(project_id=line.project_id.id, employee_id=line.employee_id.id)
                else:
                    vals["amount"] = -line.amount
                counter.append(vals)
            self.env["account.analytic.line"].create(counter)
            measure.with_context(farm_measure_internal=True).write({
                "state": "returned",
                "returned_by_id": self.env.user.id,
                "returned_date": fields.Datetime.now(),
            })
        return True


class _FarmMeasureChildLock(models.AbstractModel):
    """Lines of a confirmed measure are part of the booking; they cannot change."""
    _name = "farm.measure.child.lock"
    _description = "Lock measure lines after confirmation"

    def _farm_check_parent_draft(self, measures):
        if not self.env.context.get("farm_measure_internal") and any(m.state != "draft" for m in measures):
            raise UserError(_("Lines of a confirmed or returned measure cannot be changed."))

    @api.model_create_multi
    def create(self, vals_list):
        self._farm_check_parent_draft(self.env["farm.measure"].browse(
            [v.get("measure_id") for v in vals_list if v.get("measure_id")]))
        return super().create(vals_list)

    def write(self, vals):
        self._farm_check_parent_draft(self.measure_id)
        return super().write(vals)

    def unlink(self):
        self._farm_check_parent_draft(self.measure_id)
        return super().unlink()


class FarmMeasureLine(models.Model):
    _inherit = ["farm.measure.child.lock"]
    _name = "farm.measure.line"
    _description = "Crop cycle covered by a measure"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="cascade", index=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", required=True, ondelete="restrict")
    bed_id = fields.Many2one(related="crop_cycle_id.bed_id")
    area_ha = fields.Float("Treated area (ha)", digits=(16, 4), required=True)

    @api.onchange("crop_cycle_id")
    def _onchange_crop_cycle(self):
        if self.crop_cycle_id and not self.area_ha:
            self.area_ha = self.crop_cycle_id.area_ha


class FarmMeasureInput(models.Model):
    _inherit = ["farm.measure.child.lock"]
    _name = "farm.measure.input"
    _description = "Input used in a measure (applies to every crop cycle line)"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="cascade", index=True)
    product_id = fields.Many2one("product.product", required=True, domain=[("is_storable", "=", True)])
    uom_id = fields.Many2one(related="product_id.uom_id", string="Unit (per ha)")
    dose_per_ha = fields.Float(
        "Dose per ha", required=True, digits="Product Unit",
        help="In the product's stock unit per hectare; '/ha' is implicit.")
    approval_number = fields.Char(related="product_id.farm_ppp_approval_number")
    lot_id = fields.Many2one("stock.lot", "Input batch", domain="[('product_id', '=', product_id)]")
    total_quantity = fields.Float(compute="_compute_total_quantity", digits="Product Unit")

    @api.depends("dose_per_ha", "measure_id.line_ids.area_ha")
    def _compute_total_quantity(self):
        for rec in self:
            rec.total_quantity = rec.dose_per_ha * sum(rec.measure_id.line_ids.mapped("area_ha"))

    @api.constrains("dose_per_ha")
    def _check_dose(self):
        if any(rec.dose_per_ha <= 0 for rec in self):
            raise ValidationError(_("Dose per hectare must be greater than zero."))


class FarmMeasureEmployeeLine(models.Model):
    _inherit = ["farm.measure.child.lock"]
    _name = "farm.measure.employee.line"
    _description = "Person working on a measure, with own hours"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="cascade", index=True)
    employee_id = fields.Many2one("hr.employee", required=True)
    hours = fields.Float(required=True)


class FarmMeasureEquipmentLine(models.Model):
    _inherit = ["farm.measure.child.lock"]
    _name = "farm.measure.equipment.line"
    _description = "Machine or implement used in a measure"

    measure_id = fields.Many2one("farm.measure", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="measure_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    equipment_id = fields.Many2one("maintenance.equipment", required=True)
    rate_basis = fields.Selection(related="equipment_id.farm_rate_basis")
    hours = fields.Float()
    cost_rate = fields.Float(compute="_compute_cost_rate", store=True, readonly=False)
    basis_quantity = fields.Float(compute="_compute_cost", store=True)
    cost = fields.Monetary(compute="_compute_cost", store=True)

    @api.depends("equipment_id")
    def _compute_cost_rate(self):
        for rec in self:
            rec.cost_rate = rec.equipment_id.farm_cost_rate

    @api.depends("hours", "cost_rate", "rate_basis", "measure_id.line_ids.area_ha")
    def _compute_cost(self):
        for rec in self:
            rec.basis_quantity = rec.hours if rec.rate_basis == "hour" else rec.measure_id.total_area_ha
            rec.cost = rec.basis_quantity * rec.cost_rate
