"""Phase 4: BI views - costs, traced sales and contribution margin."""
from datetime import date

from odoo.tests import tagged

from odoo.addons.farm_core.tests.common import FarmCase


@tagged("post_install", "-at_install", "farm")
class TestFarmBI(FarmCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.customer = env["res.partner"].create({"name": "Großmarkt Hamburg"})
        measure = cls._measure_cls(cls, areas=(0.4, 0.3, 0.3),
                                   employees=[(cls.emp_a, 2.0)], equipment=[(cls.tractor, 1.0)])
        measure.action_confirm()
        cls.measure = measure
        cls.c1, cls.c2, cls.c3 = cls.cycles
        cls.h1 = env["farm.harvest"].create({"crop_cycle_id": cls.c1.id, "quantity": 1000, "date": date(2027, 8, 1)})
        cls.h2 = env["farm.harvest"].create({"crop_cycle_id": cls.c2.id, "quantity": 500, "date": date(2027, 8, 2)})
        (cls.h1 | cls.h2).action_confirm()

    @staticmethod
    def _measure_cls(cls, **kw):
        return FarmCase._measure(cls, **kw)

    def _sell(self, lot, qty, price):
        order = self.env["sale.order"].create({
            "partner_id": self.customer.id,
            "order_line": [(0, 0, {"product_id": self.carrot.id, "product_uom_qty": qty, "price_unit": price})],
        })
        order.action_confirm()
        picking = order.picking_ids
        move = picking.move_ids
        move.quantity = qty
        move.move_line_ids.lot_id = lot
        move.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return order, picking

    def _row(self, model, **domain):
        self.env.flush_all()          # SQL views read the database, not the ORM cache
        self.env.invalidate_all()
        return self.env[model].search([(k, "=", v) for k, v in domain.items()])

    def test_01_costs_by_kind(self):
        rows = self._row("farm.report.cost", crop_cycle_id=self.c1.id)
        by_kind = {k: sum(rows.filtered(lambda r, k=k: r.kind == k).mapped("cost")) for k in set(rows.mapped("kind"))}
        self.assertAlmostEqual(by_kind["input"], 250 * 0.4 * 0.40)          # ASS 0.40 per unit
        self.assertAlmostEqual(by_kind["labour"], 2.0 * 0.4 * 30.0)         # 40 % of 2 h at 30
        self.assertAlmostEqual(by_kind["machine"], round(22.22 * 0.4, 2))
        self.env["account.analytic.line"].create({
            "name": "Pacht anteilig", "amount": -50.0, "date": date(2027, 1, 1),
            self.plan_fname: self.c1.analytic_account_id.id})
        rows = self._row("farm.report.cost", crop_cycle_id=self.c1.id, kind="other")
        self.assertAlmostEqual(sum(rows.mapped("cost")), 50.0)

    def test_02_margin_traced_and_estimated(self):
        lot1 = self.h1.lot_id
        self._sell(lot1, 600, 2.0)
        sale = self._row("farm.report.sale", lot_id=lot1.id)
        self.assertEqual(sale.crop_cycle_id, self.c1)
        self.assertEqual(sale.partner_id, self.customer)
        self.assertAlmostEqual(sale.quantity, 600)
        self.assertAlmostEqual(sale.revenue, 1200)

        r1 = self._row("farm.report.cycle", crop_cycle_id=self.c1.id)
        self.assertAlmostEqual(r1.harvested_qty, 1000)
        self.assertAlmostEqual(r1.sold_qty, 600)
        self.assertAlmostEqual(r1.revenue_traced, 1200)
        self.assertAlmostEqual(r1.avg_price, 2.0)
        self.assertAlmostEqual(r1.revenue_estimated, 400 * 2.0)
        self.assertAlmostEqual(r1.revenue, 2000)
        cost = 40.0 + 24.0 + round(22.22 * 0.4, 2)
        self.assertAlmostEqual(r1.cost_total, cost)
        self.assertAlmostEqual(r1.margin, 2000 - cost)
        r2 = self._row("farm.report.cycle", crop_cycle_id=self.c2.id)
        self.assertAlmostEqual(r2.revenue_traced, 0)
        self.assertAlmostEqual(r2.revenue, 500 * 2.0)

    def test_03_customer_return(self):
        lot1 = self.h1.lot_id
        _order, picking = self._sell(lot1, 600, 2.0)
        ret = picking._create_return()
        ret.action_confirm()
        for move in ret.move_ids:
            move.product_uom_qty = 100
            move.quantity = 100
            move.move_line_ids.lot_id = lot1
            move.picked = True
        ret.button_validate()
        rows = self._row("farm.report.sale", lot_id=lot1.id)
        self.assertAlmostEqual(sum(rows.mapped("quantity")), 500)
        self.assertAlmostEqual(sum(rows.mapped("revenue")), 1000)
        r1 = self._row("farm.report.cycle", crop_cycle_id=self.c1.id)
        self.assertAlmostEqual(r1.sold_qty, 500)
        self.assertAlmostEqual(r1.revenue, 1000 + 500 * 2.0)

    def test_04_grouped_views(self):
        self._sell(self.h1.lot_id, 600, 2.0)
        crop = self._row("farm.report.crop.year", crop_product_id=self.carrot.id, harvest_year=2027)
        self.assertEqual(len(crop), 1)
        self.assertEqual(crop.cycle_count, 3)
        self.assertAlmostEqual(crop.area_ha, 1.0)
        self.assertAlmostEqual(crop.harvested_qty, 1500)
        self.assertAlmostEqual(crop.yield_per_ha, 1500)
        self.assertAlmostEqual(crop.revenue, 2000 + 1000)
        self.assertAlmostEqual(crop.margin_per_ha, crop.margin / 1.0)
        fy = self._row("farm.report.field.year", field_id=self.field.id, harvest_year=2027)
        self.assertAlmostEqual(fy.field_area_ha, 2.684)
        self.assertAlmostEqual(fy.utilisation_pct, 100.0 / 2.684, places=3)
        self.assertAlmostEqual(fy.margin_per_field_ha, fy.margin / 2.684, places=3)
        # ratios must not be summed in pivots
        groups = self.env["farm.report.crop.year"]._read_group([], ["harvest_year"], ["margin:sum", "area_ha:sum"])
        self.assertTrue(groups)
        self.assertIsNone(self.env["farm.report.crop.year"]._fields["margin_per_ha"].aggregator)

    def test_05_return_of_measure_shows_reversals(self):
        self.measure.return_reason = "Fehlbuchung"
        self.measure.action_return()
        r1 = self._row("farm.report.cycle", crop_cycle_id=self.c1.id)
        self.assertAlmostEqual(r1.cost_total, 0.0)
        self.assertTrue(self._row("farm.report.cost", crop_cycle_id=self.c1.id, is_reversal=True))
