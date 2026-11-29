"""Phase 1 tests: soil samples, crop profiles, field tasks, quick registration."""
from datetime import date, timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .common import FarmCase


@tagged("post_install", "-at_install", "farm")
class TestPhase1(FarmCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lab = cls.env["res.partner"].create({"name": "LUFA Speyer"})
        cls.profile = cls.env["farm.crop.profile"].create({
            "name": "Möhre Freiland, Bund",
            "product_tmpl_id": cls.carrot.product_tmpl_id.id,
            "production_system": "open_field",
            "expected_yield_per_ha": 50000.0,
            "harvest_start_offset": 80,
            "cycle_days": 110,
            "source": "Betriebsplanung 2027 (test)",
            "task_template_ids": [
                (0, 0, {"name": "Säen", "activity_type": "sowing", "offset_days": 0, "planned_hours_per_ha": 4}),
                (0, 0, {"name": "Hacken", "activity_type": "weeding", "offset_days": 21, "planned_hours_per_ha": 30}),
                (0, 0, {"name": "Ernte", "activity_type": "harvest", "offset_days": 80, "planned_hours_per_ha": 200}),
            ],
        })
        cls.plant_date = date(2027, 4, 1)
        cls.cycles.write({"profile_id": cls.profile.id, "planned_plant_date": cls.plant_date})

    # ------------------------------------------------------------- soil
    def test_soil_sample_units_and_supersede(self):
        Sample = self.env["farm.soil.sample"]
        old = Sample.create({
            "name": "LUFA-2023-0815", "field_id": self.field.id, "sample_date": date(2023, 3, 1),
            "laboratory_id": self.lab.id, "depth_cm": "0-30",
            "result_ids": [
                (0, 0, {"analyte": "ph", "value": 6.0, "unit": "none"}),
                (0, 0, {"analyte": "p2o5", "lab_label": "P2O5 (CAL)", "value": 15.5, "unit": "mg_100g",
                        "method": "VDLUFA A 6.2.1.1"}),
            ],
        })
        with self.assertRaises(UserError):
            Sample.create({"name": "empty", "field_id": self.field.id}).action_approve()
        old.action_approve()
        self.assertEqual(self.field.latest_soil_sample_id, old)
        with self.assertRaises(UserError):
            old.sample_date = date(2023, 4, 1)          # approved = locked

        # units are checked per line
        with self.assertRaises(ValidationError):
            Sample.create({"name": "x", "field_id": self.field.id,
                           "result_ids": [(0, 0, {"analyte": "ph", "value": 6, "unit": "mg_100g"})]})
        with self.assertRaises(ValidationError):
            Sample.create({"name": "y", "field_id": self.field.id,
                           "result_ids": [(0, 0, {"analyte": "nmin", "value": 40, "unit": "none"})]})

        new = Sample.create({
            "name": "LUFA-2027-0101", "field_id": self.field.id, "sample_date": date(2027, 2, 15),
            "supersedes_id": old.id,
            "result_ids": [(0, 0, {"analyte": "nmin", "lab_label": "Nmin 0-90", "value": 42, "unit": "kg_ha"})],
        })
        new.action_approve()
        self.assertEqual(old.state, "superseded")
        self.assertEqual(old.superseded_by_id, new)
        self.assertEqual(self.field.latest_soil_sample_id, new)
        self.assertEqual(new.value_of("nmin"), (42.0, "kg_ha"))
        # bed falls back to the field sample, unless it has its own
        bed = self.beds[0]
        self.assertEqual(bed.latest_soil_sample_id, new)
        own = Sample.create({"name": "bed", "field_id": self.field.id, "bed_id": bed.id,
                             "result_ids": [(0, 0, {"analyte": "ph", "value": 6.4, "unit": "none"})]})
        own.action_approve()
        bed.invalidate_recordset(["latest_soil_sample_id"])
        self.assertEqual(bed.latest_soil_sample_id, own)
        with self.assertRaises(ValidationError):
            Sample.create({"name": "wrong bed", "field_id": self.field2.id, "bed_id": bed.id})

    def test_soil_type_and_production_system_defaults(self):
        lehm = self.env.ref("farm_core.soil_type_lehm")
        self.field2.write({"soil_type_id": lehm.id, "production_system": "tunnel"})
        bed = self.env["farm.bed"].create({"field_id": self.field2.id, "name": "T1", "area_ha": 0.05})
        self.assertEqual(bed.soil_type_id, lehm)
        self.assertEqual(bed.production_system, "tunnel")
        bed.production_system = "greenhouse"
        self.assertEqual(self.field2.production_system, "tunnel", "Bed override must not change the field")

    # ------------------------------------------------------------- profiles
    def test_profile_dates_and_expected_yield(self):
        cycle = self.cycles[0]                       # 0.4 ha
        self.assertEqual(cycle.planned_harvest_start, self.plant_date + timedelta(days=80))
        self.assertEqual(cycle.planned_end, self.plant_date + timedelta(days=110))
        self.assertAlmostEqual(cycle.expected_yield, 20000.0)
        self.env["farm.harvest"].create({"crop_cycle_id": cycle.id, "quantity": 5000.0}).action_confirm()
        self.assertAlmostEqual(cycle.harvested_qty, 5000.0)
        self.assertAlmostEqual(cycle.harvested_per_ha, 12500.0)

    def test_overlap_warning_not_block(self):
        bed = self.beds[0]
        second = self.env["farm.crop.cycle"].create({
            "bed_id": bed.id, "product_id": self.carrot.id, "harvest_year": 2027, "area_ha": 0.2,
            "profile_id": self.profile.id, "planned_plant_date": self.plant_date + timedelta(days=60)})
        self.assertTrue(second.overlap_warning)
        later = self.env["farm.crop.cycle"].create({
            "bed_id": bed.id, "product_id": self.carrot.id, "harvest_year": 2027, "area_ha": 0.2,
            "profile_id": self.profile.id, "planned_plant_date": self.plant_date + timedelta(days=180)})
        self.assertFalse(later.overlap_warning)

    # ------------------------------------------------------------- tasks
    def test_generate_tasks_idempotent(self):
        cycle = self.cycles[0]
        tasks = cycle.action_generate_tasks()
        self.assertEqual(len(tasks), 3)
        self.assertEqual(cycle.state, "planned")
        project = self.env.ref("farm_core.project_field_work")
        self.assertEqual(tasks.project_id, project)
        hacken = tasks.filtered(lambda t: t.farm_activity_type == "weeding")
        self.assertEqual(hacken.date_deadline.date(), self.plant_date + timedelta(days=21))
        self.assertAlmostEqual(hacken.allocated_hours, 12.0)          # 30 h/ha x 0.4 ha
        self.assertEqual(hacken.farm_bed_id, cycle.bed_id)
        self.assertFalse(cycle.action_generate_tasks(), "Second run creates nothing")
        self.assertEqual(cycle.task_count, 3)
        with self.assertRaises(UserError):
            self.env["farm.crop.cycle"].create({
                "bed_id": self.beds[1].id, "product_id": self.carrot.id, "harvest_year": 2028,
                "area_ha": 0.1}).action_generate_tasks()

    def test_task_to_measure_closes_task(self):
        cycle = self.cycles[0]
        tasks = cycle.action_generate_tasks()
        sow = tasks.filtered(lambda t: t.farm_activity_type == "sowing")
        action = sow.action_farm_register()
        self.assertEqual(action["res_model"], "farm.measure")
        measure_form = Form(self.env["farm.measure"].with_context(action["context"]))
        measure = measure_form.save()
        self.assertEqual(measure.task_id, sow)
        self.assertEqual(measure.measure_type, "sowing")
        self.assertEqual(measure.line_ids.crop_cycle_id, cycle)
        self.assertAlmostEqual(measure.line_ids.area_ha, 0.4)
        measure.write({"employee_line_ids": [(0, 0, {"employee_id": self.emp_a.id, "hours": 1.5})],
                       "date_start": "2027-04-02 08:00:00"})
        measure.action_confirm()
        self.assertEqual(sow.state, "1_done")
        self.assertEqual(cycle.state, "active")
        self.assertEqual(cycle.actual_plant_date, date(2027, 4, 2))
        self.assertAlmostEqual(sum(sow.farm_measure_ids.analytic_line_ids.mapped("unit_amount")), 1.5)

        harvest_task = tasks.filtered(lambda t: t.farm_activity_type == "harvest")
        self.assertEqual(harvest_task.action_farm_register()["res_model"], "farm.harvest")

    # ------------------------------------------------------------- quick entry
    def test_quick_entry_measure_same_postings(self):
        cycle = self.cycles[1]                     # 0.3 ha
        wiz = Form(self.env["farm.quick.entry"].with_user(self.env.user))
        wiz.entry_type = "fertilize"
        wiz.crop_cycle_id = cycle
        self.assertAlmostEqual(wiz.area_ha, 0.3)
        wiz.product_id = self.ass
        wiz.dose_per_ha = 250.0
        wiz.employee_id = self.emp_b
        wiz.hours = 0.5
        wiz.equipment_id = self.tractor
        wiz.equipment_hours = 0.5
        action = wiz.save().action_save()
        measure = self.env["farm.measure"].browse(action["res_id"])
        self.assertEqual(measure.state, "confirmed")
        self.assertAlmostEqual(measure.move_ids.quantity, 75.0)
        lines = self._cycle_lines(cycle)
        self.assertAlmostEqual(sum(lines.filtered(lambda l: l.product_id == self.ass).mapped("amount")), -30.0)
        self.assertAlmostEqual(sum(lines.filtered(lambda l: l.farm_cost_kind == "labour").mapped("amount")), -10.0)
        self.assertAlmostEqual(sum(lines.filtered(lambda l: l.farm_cost_kind == "machine").mapped("amount")), -11.11)

    def test_quick_entry_harvest_and_validation(self):
        cycle = self.cycles[2]
        tasks = cycle.action_generate_tasks()
        harvest_task = tasks.filtered(lambda t: t.farm_activity_type == "harvest")
        wiz = Form(self.env["farm.quick.entry"])
        wiz.task_id = harvest_task
        self.assertEqual(wiz.entry_type, "harvest")
        self.assertEqual(wiz.crop_cycle_id, cycle)
        wiz.harvest_qty = 800.0
        wiz.quality = "Klasse I"
        action = wiz.save().action_save()
        harvest = self.env["farm.harvest"].browse(action["res_id"])
        self.assertEqual(harvest.state, "done")
        self.assertEqual(harvest.lot_id.crop_cycle_id, cycle)
        self.assertEqual(harvest_task.state, "1_done")

        empty = self.env["farm.quick.entry"].create({"entry_type": "weeding", "crop_cycle_id": cycle.id})
        with self.assertRaises(ValidationError):
            empty.action_save()
        half = self.env["farm.quick.entry"].create({
            "entry_type": "fertilize", "crop_cycle_id": cycle.id, "product_id": self.ass.id})
        with self.assertRaises(ValidationError):
            half.action_save()

    def test_field_passport(self):
        measure = self._measure()
        measure.action_confirm()
        wiz = self.env["farm.field.passport"].with_context(
            active_model="farm.field", active_ids=self.field.ids).create({"year": 2027})
        self.assertEqual(wiz.field_ids, self.field)
        html = self.env["ir.actions.report"]._render_qweb_html("farm_core.report_field_passport", wiz.ids)[0]
        self.assertIn(measure.name.encode(), html)
        self.assertIn(b"016-1", html)
