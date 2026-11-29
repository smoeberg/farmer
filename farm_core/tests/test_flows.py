"""Prototype A acceptance tests (specification §8, tests 1-7, plus 8).

Run:  odoo-bin -d <db> -i farm_core --test-enable --test-tags /farm_core --stop-after-init
"""
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import FarmCase


@tagged("post_install", "-at_install", "farm")
class TestFlows(FarmCase):

    # ---------------------------------------------------------------- test 1
    def test_1_location_usage_and_consumption(self):
        """Bed = non-internal location: the application leaves valued stock,
        is valued at real cost and booked on the crop cycle's analytic account.
        Control: the same flow into an *internal* bed is a plain transfer, with
        no consumption value and no analytic cost (so beds must not be internal)."""
        bed = self.beds[0]
        self.assertEqual(bed.usage, "production")
        self.assertFalse(bed.stock_location_id.is_valued)
        self.assertEqual(bed.stock_location_id.location_id, self.field.stock_location_id)
        self.assertEqual(self.field.usage, "view")

        measure = self._measure(areas=(0.4, 0.3, 0.2))
        measure.action_confirm()
        move = measure.move_ids.filtered(lambda m: m.crop_cycle_id == self.cycles[0])
        self.assertEqual(move.state, "done")
        self.assertTrue(move.is_out, "Move to a production-usage bed must be an outgoing (valued) move")
        self.assertAlmostEqual(move.quantity, 100.0)          # 250 kg/ha x 0.4 ha
        self.assertAlmostEqual(move.value, -40.0)             # 100 kg x 0.40, outgoing = negative in Odoo 20
        lines = self._cycle_lines(self.cycles[0]).filtered(lambda l: l.product_id == self.ass)
        self.assertAlmostEqual(sum(lines.mapped("amount")), -40.0)
        # stock left the valued warehouse
        self.assertAlmostEqual(
            self.env["stock.quant"]._get_available_quantity(self.ass, self.stock), 5000 - 225)

        # Control: an internal bed is refused. (Measured during prototyping: into an
        # internal bed the move is not valued, the fertiliser stays as stock on the bed
        # and only an estimated analytic line is left behind -> inconsistent costs.)
        internal_bed = self.env["farm.bed"].create({
            "field_id": self.field2.id, "name": "002-int", "area_ha": 1.0, "usage": "internal"})
        self.assertTrue(internal_bed.stock_location_id.is_valued)
        cycle = self.env["farm.crop.cycle"].create({
            "bed_id": internal_bed.id, "product_id": self.carrot.id, "harvest_year": 2027, "area_ha": 1.0})
        m2 = self.env["farm.measure"].create({
            "measure_type": "fertilize",
            "line_ids": [(0, 0, {"crop_cycle_id": cycle.id, "area_ha": 1.0})],
            "input_ids": [(0, 0, {"product_id": self.ass.id, "dose_per_ha": 100.0})],
        })
        with self.assertRaises(ValidationError):
            m2.action_confirm()
        self.assertFalse(m2.move_ids)

    # ---------------------------------------------------------------- test 2
    def test_2_grouped_measure_three_cycles(self):
        measure = self._measure(
            areas=(0.4, 0.3, 0.2),
            employees=[(self.emp_a, 1.0)],
            equipment=[(self.tractor, 1.0)],
        )
        measure.action_confirm()
        # one picking per bed, one move per cycle, each to its own bed
        self.assertEqual(len(measure.picking_ids), 3)
        for cycle, qty in zip(self.cycles, (100.0, 75.0, 50.0)):
            move = measure.move_ids.filtered(lambda m: m.crop_cycle_id == cycle)
            self.assertEqual(move.location_dest_id, cycle.bed_id.stock_location_id)
            self.assertAlmostEqual(move.quantity, qty)
        self.assertAlmostEqual(sum(measure.move_ids.mapped("quantity")), 225.0)

        # machine 22.22 EUR split 0.4/0.3/0.2 -> rounded shares, remainder on last line
        machine = measure.analytic_line_ids.filtered(lambda l: l.farm_cost_kind == "machine")
        self.assertEqual(len(machine), 3)
        self.assertAlmostEqual(sum(machine.mapped("amount")), -22.22, places=2)
        shares = [-machine.filtered(lambda l, c=c: l.farm_crop_cycle_id == c).amount for c in self.cycles]
        self.assertEqual(shares, [9.88, 7.41, 4.93])
        labour = measure.analytic_line_ids.filtered(lambda l: l.farm_cost_kind == "labour")
        self.assertAlmostEqual(sum(labour.mapped("unit_amount")), 1.0, places=2)

        # idempotent: second confirm is refused and creates nothing
        n_moves, n_lines = len(measure.move_ids), len(measure.analytic_line_ids)
        with self.assertRaises(UserError):
            measure.action_confirm()
        self.assertEqual((len(measure.move_ids), len(measure.analytic_line_ids)), (n_moves, n_lines))

    # ---------------------------------------------------------------- test 3
    def test_3_individual_hours_and_several_machines(self):
        measure = self._measure(
            areas=(0.4, 0.3, 0.2),
            employees=[(self.emp_a, 2.0), (self.emp_b, 3.5)],
            equipment=[(self.tractor, 1.5), (self.grubber, 0.0)],
        )
        measure.action_confirm()
        labour = measure.analytic_line_ids.filtered(lambda l: l.farm_cost_kind == "labour")
        project = self.env.ref("farm_core.project_field_work")
        for emp, hours, rate in ((self.emp_a, 2.0, 30.0), (self.emp_b, 3.5, 20.0)):
            ts = labour.filtered(lambda l, e=emp: l.employee_id == e)
            self.assertEqual(len(ts), 3)
            self.assertAlmostEqual(sum(ts.mapped("unit_amount")), hours, places=2)
            self.assertAlmostEqual(sum(ts.mapped("amount")), -hours * rate, places=2)
            # real timesheets: project plan account AND crop-cycle plan account
            self.assertTrue(all(ts.mapped("project_id") == project for _ in [0]))
            self.assertEqual(ts.mapped("account_id"), project.account_id)
            self.assertEqual(set(ts.mapped(self.plan_fname)), set(self.cycles.analytic_account_id))
        machine = measure.analytic_line_ids.filtered(lambda l: l.farm_cost_kind == "machine")
        tractor_cost = -sum(machine.filtered(lambda l: "Fendt" in l.name).mapped("amount"))
        grubber_cost = -sum(machine.filtered(lambda l: "Grubber" in l.name).mapped("amount"))
        self.assertAlmostEqual(tractor_cost, 1.5 * 22.22, places=2)   # per hour
        self.assertAlmostEqual(grubber_cost, 0.9 * 3.0, places=2)     # per ha, treated area 0.9

    # ---------------------------------------------------------------- test 4
    def test_4_dose_per_hectare(self):
        measure = self._measure(
            areas=(0.4, 0.3, 0.2),
            inputs=[(self.ass, 250.0), (self.butisan, 2.5)],   # tank mix / two inputs, one pass
        )
        self.assertAlmostEqual(measure.input_ids.filtered(lambda i: i.product_id == self.butisan).total_quantity, 2.25)
        measure.action_confirm()
        bmoves = measure.move_ids.filtered(lambda m: m.product_id == self.butisan)
        self.assertEqual(len(bmoves), 3)
        self.assertAlmostEqual(sum(bmoves.mapped("quantity")), 2.25)
        self.assertEqual(len(measure.move_ids), 6)   # 2 inputs x 3 cycles, entered once

        with self.assertRaises(ValidationError):
            self._measure(inputs=[(self.ass, 0.0)])
        no_area = self._measure(areas=(0.0, 0.3, 0.2))
        with self.assertRaises(ValidationError):
            no_area.action_confirm()
        too_big = self._measure(areas=(0.5, 0.3, 0.2))     # bed 1 cycle is 0.4 ha
        with self.assertRaises(ValidationError):
            too_big.action_confirm()

    # ---------------------------------------------------------------- test 5
    def test_5_return(self):
        measure = self._measure(
            areas=(0.4, 0.3, 0.2),
            employees=[(self.emp_a, 2.0)],
            equipment=[(self.tractor, 1.0)],
        )
        measure.action_confirm()
        before = {c: sum(self._cycle_lines(c).mapped("amount")) for c in self.cycles}
        self.assertTrue(all(v < 0 for v in before.values()))
        with self.assertRaises(UserError):
            measure.action_return()                    # reason required
        measure.return_reason = "Wrong field registered"
        measure.action_return()
        self.assertEqual(measure.state, "returned")
        self.assertEqual(measure.returned_by_id, self.env.user)
        returns = measure.picking_ids.filtered("return_id")
        self.assertEqual(len(returns), 3)
        self.assertTrue(all(p.state == "done" for p in returns))
        for cycle in self.cycles[:3]:
            self.assertAlmostEqual(sum(self._cycle_lines(cycle).mapped("amount")), 0.0, places=2,
                                   msg="Net cost on %s after return" % cycle.name)
        # history kept
        self.assertTrue(measure.analytic_line_ids.filtered(lambda l: not l.farm_is_reversal))
        self.assertTrue(measure.analytic_line_ids.filtered("farm_is_reversal"))
        self.assertAlmostEqual(self.env["stock.quant"]._get_available_quantity(self.ass, self.stock), 5000)
        with self.assertRaises(UserError):
            measure.action_return()

    # ---------------------------------------------------------------- test 6
    def test_6_harvest_and_lot_traceability(self):
        cycle = self.cycles[1]
        cost_before = sum(self._cycle_lines(cycle).mapped("amount"))
        harvest = self.env["farm.harvest"].create({
            "crop_cycle_id": cycle.id, "quantity": 120.0, "quality": "Klasse I"})
        harvest.action_confirm()
        lot = harvest.lot_id
        self.assertTrue(lot.name.startswith("016-2-2027-"))
        self.assertEqual(lot.crop_cycle_id, cycle)
        self.assertEqual(lot.farm_bed_id, cycle.bed_id)
        self.assertEqual(lot.farm_field_id, self.field)
        quant_qty = self.env["stock.quant"]._get_available_quantity(self.carrot, self.stock, lot_id=lot)
        self.assertAlmostEqual(quant_qty, 120.0)
        move = harvest.picking_id.move_ids
        self.assertEqual(move.location_id, cycle.bed_id.stock_location_id, "Lot origin = the bed")
        self.assertEqual(move.move_line_ids.lot_id, lot)
        # no double counting: harvest adds no value and no analytic line to the cycle
        self.assertAlmostEqual(move.value, 0.0)
        self.assertAlmostEqual(sum(self._cycle_lines(cycle).mapped("amount")), cost_before)
        self.assertEqual(cycle.state, "active", "A first pick keeps the cycle active")
        # second pick, same day -> unique lot name; marked as last pick -> harvested
        h2 = self.env["farm.harvest"].create({"crop_cycle_id": cycle.id, "quantity": 30.0, "is_final": True})
        h2.action_confirm()
        self.assertNotEqual(h2.lot_id, lot)
        self.assertTrue(h2.lot_id.name.endswith("-2"))
        self.assertEqual(cycle.state, "harvested")
        self.assertEqual(cycle.actual_harvest_end, h2.date)

    # ---------------------------------------------------------------- test 7
    def test_7_hierarchy_consistency(self):
        bed = self.beds[2]
        bed.field_id = self.field2
        self.assertEqual(bed.stock_location_id.location_id, self.field2.stock_location_id)
        with self.assertRaises(UserError):
            bed.stock_location_id.location_id = self.field.stock_location_id
        self.assertEqual(bed.stock_location_id.location_id, self.field2.stock_location_id)
        # field area warning when beds exceed the field
        self.field2.area_ha = 0.1
        self.assertTrue(self.field2.area_warning)

    # ---------------------------------------------------------------- extra
    def test_8_perpetual_valuation_no_double_count(self):
        """Perpetual ('real_time') valuation: the application also creates a
        journal entry (expense from the bed's valuation account / stock), while
        the crop cycle still gets the cost exactly once (from the stock move)."""
        Account = self.env["account.account"]
        expense = Account.create({"name": "Düngemittelaufwand (test)", "code": "FARM4400", "account_type": "expense"})
        stock_val = Account.create({"name": "Vorräte RHB (test)", "code": "FARM3970", "account_type": "asset_current"})
        journal = self.company.account_stock_journal_id or self.env["account.journal"].create({
            "name": "Stock (test)", "code": "STKT", "type": "general"})
        self.company.account_stock_journal_id = journal
        categ = self.env["product.category"].create({
            "name": "Düngemittel (test)",
            "property_valuation": "real_time",
            "property_stock_valuation_account_id": stock_val.id,
        })
        fert = self.env["product.product"].create({
            "name": "KAS (test)", "type": "consu", "is_storable": True,
            "standard_price": 0.30, "categ_id": categ.id})
        self.env["stock.quant"]._update_available_quantity(fert, self.stock, 1000)
        field = self.env["farm.field"].create({
            "name": "Sonnenberg", "field_number": "006", "warehouse_id": self.warehouse.id,
            "area_ha": 5.0, "expense_account_id": expense.id})
        bed = self.env["farm.bed"].create({"field_id": field.id, "name": "006-1", "area_ha": 1.0})
        self.assertEqual(bed.valuation_account_id, expense)
        cycle = self.env["farm.crop.cycle"].create({
            "bed_id": bed.id, "product_id": self.carrot.id, "harvest_year": 2027, "area_ha": 1.0})
        measure = self.env["farm.measure"].create({
            "measure_type": "fertilize",
            "line_ids": [(0, 0, {"crop_cycle_id": cycle.id, "area_ha": 1.0})],
            "input_ids": [(0, 0, {"product_id": fert.id, "dose_per_ha": 320.0})],
        })
        measure.action_confirm()
        move = measure.move_ids
        self.assertTrue(move.account_move_id, "Perpetual valuation must post a journal entry")
        amls = move.account_move_id.line_ids
        self.assertAlmostEqual(sum(amls.filtered(lambda l: l.account_id == expense).mapped("balance")), 96.0)
        self.assertAlmostEqual(sum(amls.filtered(lambda l: l.account_id == stock_val).mapped("balance")), -96.0)
        self.assertAlmostEqual(sum(self._cycle_lines(cycle).mapped("amount")), -96.0,
                               msg="Cost reaches the crop cycle exactly once")


@tagged("post_install", "-at_install", "farm")
class TestReviewFixes(FarmCase):
    """Findings of the external code reviews (Nov 2026)."""

    def test_multi_warehouse_measure_refused(self):
        wh2 = self.env["stock.warehouse"].create({"name": "Außenbetrieb", "code": "AB"})
        field = self.env["farm.field"].create({"name": "Fern", "field_number": "090",
                                               "warehouse_id": wh2.id, "area_ha": 1.0})
        bed = self.env["farm.bed"].create({"field_id": field.id, "name": "090-1", "area_ha": 0.5})
        cycle = self.env["farm.crop.cycle"].create({"bed_id": bed.id, "product_id": self.carrot.id,
                                                    "harvest_year": 2027, "area_ha": 0.5})
        measure = self.env["farm.measure"].create({
            "measure_type": "fertilize",
            "line_ids": [(0, 0, {"crop_cycle_id": c.id, "area_ha": 0.2}) for c in (self.cycles[0], cycle)],
            "input_ids": [(0, 0, {"product_id": self.ass.id, "dose_per_ha": 100})],
        })
        with self.assertRaises(ValidationError):    # message is translated with de_DE
            measure.action_confirm()
        self.assertFalse(measure.picking_ids)

    def test_same_product_two_lots(self):
        """Each move takes the lot of its own input line."""
        self.ass.tracking = "lot"
        lots = self.env["stock.lot"].create([{"name": n, "product_id": self.ass.id} for n in ("ASS-A", "ASS-B")])
        for lot in lots:
            self.env["stock.quant"]._update_available_quantity(self.ass, self.stock, 1000, lot_id=lot)
        measure = self.env["farm.measure"].create({
            "measure_type": "fertilize",
            "line_ids": [(0, 0, {"crop_cycle_id": self.cycles[0].id, "area_ha": 0.4})],
            "input_ids": [(0, 0, {"product_id": self.ass.id, "dose_per_ha": d, "lot_id": lot.id})
                          for d, lot in ((100, lots[0]), (50, lots[1]))],
        })
        measure.action_confirm()
        by_lot = {ml.lot_id.name: ml.quantity for ml in measure.move_ids.move_line_ids}
        self.assertEqual(by_lot, {"ASS-A": 40.0, "ASS-B": 20.0})

    def test_harvest_requires_lot_tracking(self):
        untracked = self.env["product.product"].create({"name": "Kürbis", "type": "consu", "is_storable": True})
        cycle = self.env["farm.crop.cycle"].create({"bed_id": self.beds[2].id, "product_id": untracked.id,
                                                    "harvest_year": 2027, "area_ha": 0.3})
        harvest = self.env["farm.harvest"].create({"crop_cycle_id": cycle.id, "quantity": 10})
        with self.assertRaises(ValidationError):
            harvest.action_confirm()
        self.env["ir.config_parameter"].sudo().set_str("farm_core.require_harvest_lot", "0")
        harvest.action_confirm()
        self.assertEqual(harvest.state, "done")

    def test_confirmed_measure_is_locked(self):
        measure = self._measure()
        measure.action_confirm()
        with self.assertRaises(UserError):
            measure.state = "draft"
        with self.assertRaises(UserError):
            measure.line_ids[0].area_ha = 0.1
        with self.assertRaises(UserError):
            measure.input_ids.unlink()
        measure.note = "Notiz nach Buchung"          # still allowed
        measure.return_reason = "Test"
        measure.action_return()
        self.assertEqual(measure.state, "returned")

    def test_cost_total_follows_new_lines(self):
        cycle = self.cycles[0]
        self.assertEqual(cycle.cost_total, 0.0)
        self.env["account.analytic.line"].create({
            "name": "Pacht", "amount": -25.0, self.plan_fname: cycle.analytic_account_id.id})
        self.assertAlmostEqual(cycle.cost_total, 25.0)

    def test_cycle_name_generated_without_translation(self):
        cycle = self.env["farm.crop.cycle"].create({
            "name": "New", "bed_id": self.beds[1].id, "product_id": self.carrot.id,
            "harvest_year": 2028, "area_ha": 0.3})
        self.assertTrue(cycle.name.startswith("016-2-2028"))
