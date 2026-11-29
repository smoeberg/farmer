from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "farm")
class TestDemo(TransactionCase):
    """The demo farm was built through the normal business flows at install."""

    def test_demo_season(self):
        env = self.env
        self.assertTrue(env["ir.config_parameter"].sudo().get_str("farm_demo.loaded"))
        self.assertFalse(env["farm.demo.loader"].load(), "loading twice does nothing")
        fields_ = env["farm.field"].search([("field_number", "in", ("016", "002", "030"))])
        self.assertEqual(len(fields_), 3)
        cycles = env["farm.crop.cycle"].search([("harvest_year", "=", 2026), ("field_id", "in", fields_.ids)])
        self.assertEqual(len(cycles), 4)
        self.assertEqual(sorted(set(cycles.mapped("state"))), ["active", "harvested"])
        measures = env["farm.measure"].search([("line_ids.crop_cycle_id", "in", cycles.ids)])
        self.assertEqual(set(measures.mapped("state")), {"confirmed"})
        self.assertTrue(all(c.cost_total > 0 for c in cycles))
        env.flush_all()
        report = env["farm.report.cycle"].search([("crop_cycle_id", "in", cycles.ids)])
        self.assertEqual(len(report), 4)
        self.assertTrue(all(r.revenue_traced > 0 for r in report))
        self.assertTrue(any(r.revenue_estimated > 0 for r in report), "unsold harvest is valued")
        crop_year = env["farm.report.crop.year"].search([("harvest_year", "=", 2026)])
        self.assertEqual(len(crop_year), 3)
        records = env["farm.nutrient.application"].search([("crop_cycle_id", "in", cycles.ids)])
        self.assertEqual(len(records), 4)
        annual = env["farm.nutrient.annual"].search([("year", "=", 2026)])
        self.assertGreater(annual.n_total, 0)
        self.assertGreater(annual.n_requirement, annual.n_available)
        planned = env["farm.crop.cycle"].search([("harvest_year", "=", 2027), ("field_id", "in", fields_.ids)])
        self.assertEqual(len(planned), 2)
        self.assertEqual(len(planned.task_ids), 4)
