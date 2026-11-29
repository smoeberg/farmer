"""Shared fixtures for farm_core tests."""
from odoo.tests import TransactionCase


class FarmCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.warehouse = env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.plan_fname = env.ref("farm_core.analytic_plan_crop_cycle")._column_name()

        # Inputs: storable, standard cost
        cls.ass = env["product.product"].create({
            "name": "Ammonsulfatsalpeter (ASS)", "type": "consu", "is_storable": True,
            "standard_price": 0.40,
        })
        cls.butisan = env["product.product"].create({
            "name": "Butisan Gold", "type": "consu", "is_storable": True,
            "standard_price": 30.0,  # no approval no.: farm_crop_protection would check it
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

