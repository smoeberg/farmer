"""Prototype A acceptance tests (specification §8, tests 1-7).

Run:  odoo-bin -d <db> -i farm_prototype_a --test-enable --test-tags /farm_prototype_a --stop-after-init
"""
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "farm")
class TestPrototypeA(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.warehouse = env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.plan_fname = env.ref("farm_prototype_a.analytic_plan_crop_cycle")._column_name()

        # Inputs: storable, standard cost
        cls.ass = env["product.product"].create({
            "name": "Ammonsulfatsalpeter (ASS)", "type": "consu", "is_storable": True,
            "standard_price": 0.40,
        })
        cls.butisan = env["product.product"].create({
            "name": "Butisan Gold", "type": "consu", "is_storable": True,
            "standard_price": 30.0, "farm_ppp_approval_number": "006790-00",
        })
        for product, qty in ((cls.ass, 5000), (cls.butisan, 100)):
            env["stock.quant"]._update_available_quantity(product, cls.stock, qty)

        # Crop: storable, lot-tracked, cost 0 (harvest must not create value)
        cls.carrot = env["product.product"].create({
            "name": "Möhre Nantaise", "type": "consu", "is_storable": True,
            "tracking": "lot", "standard_price": 0.0, "farm_eppo_code": "DAUCS",
        })

        cls.emp_a = env["hr.employee"].create({"name": "Klaus Schmidt", "hourly_cost": 30.0})
        cls.emp_b = env["hr.employee"].create({"name": "Peter Meier", "hourly_cost": 20.0})
        cls.tractor = env["maintenance.equipment"].create({
            "name": "Fendt 826", "farm_rate_basis": "hour", "farm_cost_rate": 22.22})
        cls.grubber = env["maintenance.equipment"].create({
            "name": "Grubber", "farm_rate_basis": "ha", "farm_cost_rate": 3.0})

        cls.field = env["farm.field"].create({
            "name": "Am Graben", "field_number": "016",
            "warehouse_id": cls.warehouse.id, "area_ha": 2.684})
        cls.field2 = env["farm.field"].create({
            "name": "Am Wald", "field_number": "002",
            "warehouse_id": cls.warehouse.id, "area_ha": 7.264})
        cls.beds = env["farm.bed"].create([
            {"field_id": cls.field.id, "bed_number": str(i), "name": "016-%s" % i, "area_ha": a}
            for i, a in ((1, 0.4), (2, 0.3), (3, 0.3))
        ])
        cls.cycles = env["farm.crop.cycle"].create([
            {"bed_id": bed.id, "product_id": cls.carrot.id, "harvest_year": 2027, "area_ha": bed.area_ha}
            for bed in cls.beds
        ])

    # ---------------------------------------------------------------- helpers
    def _measure(self, areas=(0.4, 0.3, 0.2), inputs=None, employees=None, equipment=None):
        inputs = inputs if inputs is not None else [(self.ass, 250.0)]
        return self.env["farm.measure"].create({
            "measure_type": "fertilize",
            "line_ids": [(0, 0, {"crop_cycle_id": c.id, "area_ha": a}) for c, a in zip(self.cycles, areas)],
            "input_ids": [(0, 0, {"product_id": p.id, "dose_per_ha": d}) for p, d in inputs],
            "employee_line_ids": [(0, 0, {"employee_id": e.id, "hours": h}) for e, h in (employees or [])],
            "equipment_line_ids": [(0, 0, {"equipment_id": q.id, "hours": h}) for q, h in (equipment or [])],
        })

    def _cycle_lines(self, cycle):
        return self.env["account.analytic.line"].search([(self.plan_fname, "=", cycle.analytic_account_id.id)])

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
        project = self.env.ref("farm_prototype_a.project_field_work")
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
        self.assertEqual(cycle.state, "harvested")
        # second pick, same day -> unique lot name
        h2 = self.env["farm.harvest"].create({"crop_cycle_id": cycle.id, "quantity": 30.0})
        h2.action_confirm()
        self.assertNotEqual(h2.lot_id, lot)
        self.assertTrue(h2.lot_id.name.endswith("-2"))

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
