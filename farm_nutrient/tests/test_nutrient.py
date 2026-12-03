"""Phase 3: DüV fertilizer requirement, checks, records and Anlage 5."""
from datetime import date, datetime, timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged

from odoo.addons.farm_core.tests.common import FarmCase


@tagged("post_install", "-at_install", "farm")
class TestNutrient(FarmCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        kg = env.ref("uom.product_uom_kgm")
        m3 = env.ref("uom.product_uom_cubic_meter")

        def fert(name, uom, n, kind, avail=100.0, p=0.0, qty=100000):
            prod = env["product.product"].create({
                "name": name, "type": "consu", "is_storable": True, "uom_id": uom.id, "standard_price": 0.3,
                "farm_fertilizer_kind": kind, "farm_n_per_unit": n, "farm_n_available_pct": avail,
                "farm_p2o5_per_unit": p})
            env["stock.quant"]._update_available_quantity(prod, cls.stock, qty)
            return prod

        cls.kas = fert("KAS 27", kg, 0.27, "mineral")
        cls.slurry = fert("Rindergülle", m3, 4.0, "liquid_manure", avail=50.0, p=1.5)
        cls.compost = fert("Grüngutkompost", kg, 0.012, "compost", avail=5.0, p=0.005)
        cls.carrot.farm_duev_code = "moehren_wasch"          # 125 kg N/ha at 700 dt/ha
        cls.rules = env.ref("farm_nutrient.rule_set_duev_2020")
        cls.cycle = cls.cycles[0]                             # bed 016-1, 0.4 ha
        cls.cycle.planned_plant_date = date(2027, 4, 1)

    # ---------------------------------------------------------------- helpers
    def _plan(self, cycle=None, approve=True, **vals):
        plan = self.env["farm.nutrient.plan"].create(dict({"crop_cycle_id": (cycle or self.cycle).id,
                                                           "date": date(2027, 3, 20)}, **vals))
        if approve:
            if not plan.nmin_source:
                plan.write({"nmin_source": "authority", "nmin_reference": "LWK Nmin-Richtwerte (Test)"})
            plan.action_approve()
        return plan

    def _fert_measure(self, product, dose, cycle=None, day=datetime(2027, 4, 15, 8, 0), area=None):
        cycle = cycle or self.cycle
        return self.env["farm.measure"].create({
            "measure_type": "fertilize", "date_start": day,
            "line_ids": [(0, 0, {"crop_cycle_id": cycle.id, "area_ha": area or cycle.area_ha})],
            "input_ids": [(0, 0, {"product_id": product.id, "dose_per_ha": dose})],
        })

    def _levels(self, measure, rule):
        measure.action_nutrient_check()
        return measure.nutrient_check_ids.filtered(lambda c: c.rule == rule).mapped("level")

    def _sample(self, bed, results):
        sample = self.env["farm.soil.sample"].create({
            "name": "LUFA-%s" % bed.name, "field_id": bed.field_id.id, "bed_id": bed.id,
            "sample_date": date(2027, 3, 10),
            "result_ids": [(0, 0, {"analyte": a, "value": v, "unit": u, "lab_label": a}) for a, v, u in results]})
        sample.action_approve()
        return sample

    # ---------------------------------------------------------------- tests
    def test_01_rule_data(self):
        """Anlage 4 Tabelle 4 is loaded as versioned data with Tabelle 5 steps."""
        values = self.rules.crop_value_ids
        self.assertEqual(len(values), 78)
        carrot = values.filtered(lambda v: v.code == "moehren_wasch")
        self.assertEqual((carrot.n_demand, carrot.yield_level_dt, carrot.residue_deduction, carrot.nmin_week),
                         (125, 700, 30, "6"))
        self.assertEqual(values.filtered(lambda v: v.code == "porree").yield_step_kg, 40)
        self.assertFalse(values.filtered(lambda v: v.code == "spargel_1_standjahr").residue_known)
        self.assertEqual(self.env["farm.nutrient.rule.set"]._for_date(date(2027, 1, 1)), self.rules)

    def test_02_requirement_from_soil_sample(self):
        """Nmin and humus come from the approved soil sample: 125 - 40 - 20 = 65."""
        sample = self._sample(self.cycle.bed_id, [("nmin", 40, "kg_ha"), ("humus", 4.5, "pct")])
        plan = self._plan(approve=False)
        self.assertEqual(plan.crop_value_id.code, "moehren_wasch")
        self.assertEqual((plan.nmin, plan.humus_pct, plan.nmin_sample_id), (40, 4.5, sample))
        self.assertEqual(plan.avg_yield_dt, 700)
        self.assertEqual(plan.humus_deduction, 20)
        self.assertAlmostEqual(plan.n_requirement_ha, 65)
        self.assertAlmostEqual(plan.n_limit_total, 65 * 0.4)

    def test_03_yield_difference(self):
        """Tabelle 5: 20 kg N/ha per full 20 % yield difference."""
        plan = self._plan(approve=False)
        for avg, expected in ((700, 0), (840, 20), (900, 20), (980, 40), (500, -20), (560, -20), (559, -20)):
            plan.avg_yield_dt = avg
            self.assertEqual(plan.yield_adjust, expected, "avg %s" % avg)
        plan.avg_yield_dt = 420
        self.assertEqual(plan.yield_adjust, -40)

    def test_04_previous_crop_residues(self):
        """Residues of the previous crop on the same bed are deducted (Kohlrabi: 30)."""
        kohlrabi = self.env["product.product"].create({
            "name": "Kohlrabi", "type": "consu", "farm_duev_code": "kohlrabi"})
        early = self.env["farm.crop.cycle"].create({
            "bed_id": self.cycle.bed_id.id, "product_id": kohlrabi.id, "harvest_year": 2027,
            "area_ha": 0.4, "planned_plant_date": date(2027, 3, 1), "planned_end": date(2027, 5, 15)})
        self.cycle.planned_plant_date = date(2027, 5, 20)
        plan = self._plan(approve=False)
        self.assertEqual(plan.previous_cycle_id, early)
        self.assertEqual(plan.residue_deduction, 30)
        plan.residue_late_nmin = True
        plan.action_recalculate()
        self.assertAlmostEqual(plan.residue_deduction, 10)
        self.assertAlmostEqual(plan.n_requirement_ha, 125 - 10)

    def test_05_no_requirement_blocks_significant_amounts(self):
        """Without an approved requirement only up to 50 kg N/ha per year may be applied."""
        small = self._fert_measure(self.kas, 150)              # 40.5 kg N/ha
        self.assertEqual(self._levels(small, "no_plan"), ["info"])
        small.action_confirm()
        record = small.nutrient_application_ids
        self.assertEqual(len(record), 1)
        self.assertAlmostEqual(record.quantity, 60)
        self.assertAlmostEqual(record.n_total_kg, 16.2)
        self.assertAlmostEqual(record.n_total_ha, 40.5)
        big = self._fert_measure(self.kas, 50)                 # cumulative 54 kg N/ha
        self.assertEqual(self._levels(big, "no_plan"), ["block"])
        with self.assertRaises(ValidationError):
            big.action_confirm()
        big.nutrient_override_reason = "DBE beim Berater, Nachtrag folgt"
        big.action_confirm()
        self.assertEqual(big.nutrient_override_by_id, self.env.user)
        self.assertEqual(big.nutrient_application_ids.override_reason, "DBE beim Berater, Nachtrag folgt")

    def test_06_requirement_limits_available_n(self):
        """Available N (here slurry at 50 %) is checked against the approved requirement."""
        plan = self._plan()                                    # 125 kg N/ha, no Nmin
        first = self._fert_measure(self.slurry, 25)            # 100 total, 50 available kg N/ha
        first.action_confirm()
        rec = first.nutrient_application_ids
        self.assertAlmostEqual(rec.n_total_ha, 100)
        self.assertAlmostEqual(rec.n_available_ha, 50)
        self.assertAlmostEqual(rec.p2o5_kg, 25 * 0.4 * 1.5)
        self.assertEqual(rec.plan_id, plan)
        self.assertAlmostEqual(plan.remaining_n_ha, 75)
        second = self._fert_measure(self.kas, 300)             # +81 -> 131 > 125
        self.assertEqual(self._levels(second, "n_requirement"), ["block"])
        ok = self._fert_measure(self.kas, 250)                 # +67.5 -> 117.5
        self.assertEqual(self._levels(ok, "n_requirement"), ["info"])
        ok.action_confirm()
        self.assertEqual(ok.state, "confirmed")

    def test_07_later_surcharge(self):
        """§ 3 (3): at most 10 % later surcharge, only with a reason; allowed after approval."""
        plan = self._plan()
        with self.assertRaises(ValidationError):
            plan.later_surcharge_ha = 10
        with self.assertRaises(ValidationError):
            plan.write({"later_surcharge_ha": 13, "later_surcharge_reason": "Starkregen"})
        plan.write({"later_surcharge_ha": 12, "later_surcharge_reason": "Starkregen, Auswaschung"})
        self.assertAlmostEqual(plan.n_limit_ha, 137)
        with self.assertRaises(UserError):
            plan.nmin = 10

    def test_08_blackout_periods(self):
        """Sperrfristen: N to vegetables until 1 Dec; compost/solid manure 1 Dec-15 Jan; stricter in nitrate areas."""
        self._plan()
        winter = self._fert_measure(self.kas, 50, day=datetime(2027, 12, 10, 9, 0))
        self.assertIn("block", self._levels(winter, "blackout"))
        november = self._fert_measure(self.kas, 50, day=datetime(2027, 11, 28, 9, 0))
        self.assertFalse(self._levels(november, "blackout"))
        compost_jan10 = self._fert_measure(self.compost, 1000, day=datetime(2027, 1, 10, 9, 0))
        self.assertIn("block", self._levels(compost_jan10, "blackout"))
        compost_jan20 = self._fert_measure(self.compost, 1000, day=datetime(2027, 1, 20, 9, 0))
        self.assertFalse(self._levels(compost_jan20, "blackout"))
        self.field.farm_nitrate_area = True
        self.assertIn("block", self._levels(compost_jan20, "blackout"))
        self.cycle.bed_id.production_system = "greenhouse"
        self.assertFalse(self._levels(winter, "blackout"))

    def test_09_locks(self):
        plan = self._plan()
        with self.assertRaises(ValidationError):
            self._plan()                                       # second approved plan
        with self.assertRaises(UserError):
            self.rules.significant_n = 60
        with self.assertRaises(UserError):
            plan.crop_value_id.n_demand = 200
        plan.action_cancel()
        self._plan()                                           # new version after cancel

    def test_10_return_reverses_records(self):
        plan = self._plan()
        measure = self._fert_measure(self.kas, 200)
        measure.action_confirm()
        self.assertAlmostEqual(plan.applied_n_available_ha, 54)
        measure.return_reason = "Falsches Beet"
        measure.action_return()
        self.assertEqual(measure.nutrient_application_ids.state, "reversed")
        self.assertAlmostEqual(plan.applied_n_available_ha, 0)

    def test_11_organic_previous_year(self):
        """10 % of the organic total N of the previous year on the bed is deducted."""
        old = self.env["farm.crop.cycle"].create({
            "bed_id": self.cycle.bed_id.id, "product_id": self.carrot.id, "harvest_year": 2026, "area_ha": 0.4})
        measure = self._fert_measure(self.slurry, 10, cycle=old, day=datetime(2026, 4, 1, 9, 0))  # 40 kg N/ha
        measure.nutrient_override_reason = "test"
        measure.action_confirm()
        plan = self._plan(approve=False)
        self.assertAlmostEqual(plan.organic_prev_n_ha, 40)
        self.assertAlmostEqual(plan.organic_deduction, 4)
        self.assertAlmostEqual(plan.n_requirement_ha, 121)

    def test_12_late_recording(self):
        day = datetime.combine(date.today() - timedelta(days=20), datetime.min.time())
        measure = self._fert_measure(self.kas, 100, day=day)
        self.assertEqual(self._levels(measure, "record_deadline"), ["warning"])
        measure.action_confirm()
        self.assertTrue(measure.nutrient_application_ids.late)

    def test_13_history_yield(self):
        """The average yield defaults to harvested cycles of the last 5 years (kg -> dt)."""
        kg = self.env.ref("uom.product_uom_kgm")
        onion = self.env["product.product"].create({
            "name": "Zwiebel", "type": "consu", "is_storable": True, "uom_id": kg.id, "tracking": "lot",
            "farm_duev_code": "zwiebel_trocken"})
        past = self.env["farm.crop.cycle"].create({
            "bed_id": self.beds[1].id, "product_id": onion.id, "harvest_year": 2025, "area_ha": 0.3})
        self.env["farm.harvest"].create({"crop_cycle_id": past.id, "quantity": 21000, "is_final": True,
                                         "date": date(2025, 9, 1)}).action_confirm()
        now = self.env["farm.crop.cycle"].create({
            "bed_id": self.beds[2].id, "product_id": onion.id, "harvest_year": 2027, "area_ha": 0.3})
        plan = self._plan(cycle=now, approve=False)
        self.assertAlmostEqual(plan.avg_yield_dt, 700)        # 21 t / 0.3 ha = 700 dt/ha
        self.assertEqual(plan.yield_adjust, 0)                # 600 -> +16.7 %: no full step

    def test_14_annual_summary(self):
        """Anlage 5: totals of requirements and applications; CSV and report."""
        self._plan()
        self._fert_measure(self.kas, 200).action_confirm()     # 21.6 kg N
        self._fert_measure(self.slurry, 10).action_confirm()   # 16 kg N total, 8 available, 6 P2O5
        annual = self.env["farm.nutrient.annual"].create({"year": 2027})
        annual.action_compute()
        self.assertEqual(annual.deadline, date(2028, 3, 31))
        self.assertAlmostEqual(annual.n_requirement, 125 * 0.4)
        self.assertAlmostEqual(annual.n_total_mineral, 21.6)
        self.assertAlmostEqual(annual.n_total_organic, 16)
        self.assertAlmostEqual(annual.n_available, 29.6)
        self.assertAlmostEqual(annual.p2o5, 6)
        area = sum(self.env["farm.field"].search([]).mapped("area_ha"))
        self.assertAlmostEqual(annual.organic_n_per_ha, 16 / area, places=1)
        self.assertEqual(annual.line_ids.field_id, self.field)
        annual.action_export_records()
        content = bytes(annual.export_file).decode("utf-8")
        self.assertTrue(content.startswith("﻿Datum;Schlag"))
        self.assertIn("21,600", content)
        html = self.env["ir.actions.report"]._render_qweb_html("farm_nutrient.report_anlage5", annual.ids)[0]
        self.assertIn(b"Anlage 5", html)
        annual.action_finalize()
        with self.assertRaises(UserError):
            annual.action_compute()

    def test_15_quick_entry_sets_fertilize(self):
        form = Form(self.env["farm.quick.entry"])
        form.entry_type = "other"
        form.crop_cycle_id = self.cycle
        form.product_id = self.kas
        form.dose_per_ha = 100
        # Keep this compliance test independent of the CI runner's current date.
        # 15 April is outside the DüV winter blackout period.
        form.date = datetime(2027, 4, 15, 8, 0)
        action = form.save().action_save()
        measure = self.env["farm.measure"].browse(action["res_id"])
        self.assertEqual(measure.measure_type, "fertilize")
        self.assertEqual(len(measure.nutrient_application_ids), 1)

    def test_16_organic_farm(self):
        """Organic farm: only fertilizers permitted under Reg. (EU) 2021/1165 Annex II."""
        self.env.company.farm_organic = True
        measure = self._fert_measure(self.kas, 100)
        self.assertEqual(self._levels(measure, "organic"), ["block"])
        self.compost.farm_organic_permitted = True
        self.assertFalse(self._levels(self._fert_measure(self.compost, 1000), "organic"))

    def test_17_checks_read_only_for_users(self):
        user = self.env["res.users"].create({
            "name": "Feld", "login": "feld_nutrient",
            "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id])]})
        measure = self._fert_measure(self.kas, 100).with_user(user)
        measure.action_nutrient_check()
        self.assertTrue(measure.nutrient_check_ids)
        from odoo.exceptions import AccessError
        with self.assertRaises(AccessError):
            measure.nutrient_check_ids.unlink()

    def test_18_field_passport(self):
        self._plan()
        self._fert_measure(self.kas, 200).action_confirm()
        wiz = self.env["farm.field.passport"].create({"field_ids": [(6, 0, self.field.ids)], "year": 2027})
        html = self.env["ir.actions.report"]._render_qweb_html("farm_core.report_field_passport", wiz.ids)[0]
        self.assertIn(b"016", html)
        self.assertIn(b"KAS 27", html)
        self.assertIn(b"Fertilizing (D", html)

    def test_19_fertilizer_year(self):
        """Düngejahr July-June: a record of March 2027 belongs to the year 2026."""
        self.env.company.farm_fertilizer_year_start = "7"
        self.assertEqual(self.env.company.farm_fertilizer_year(date(2027, 3, 1)),
                         (date(2026, 7, 1), date(2027, 6, 30), 2026))
        self._plan()
        self._fert_measure(self.kas, 200, day=datetime(2027, 3, 1, 8)).action_confirm()
        annual = self.env["farm.nutrient.annual"].create({"year": 2026})
        self.assertEqual((annual.period_start, annual.period_end, annual.deadline),
                         (date(2026, 7, 1), date(2027, 6, 30), date(2028, 3, 31)))
        annual.action_compute()
        self.assertAlmostEqual(annual.n_total_mineral, 21.6)

    def test_20_reopen_needs_reason(self):
        annual = self.env["farm.nutrient.annual"].create({"year": 2027})
        annual.action_finalize()
        with self.assertRaises(UserError):
            annual.action_reset_draft()
        annual.reset_reason = "Korrektur Gülleanalyse"
        annual.action_reset_draft()
        self.assertEqual(annual.state, "draft")
        self.assertIn("Korrektur Gülleanalyse", annual.message_ids[:1].body)

    def test_21_soil_p_analysis_every_6_years(self):
        self._plan()
        measure = self._fert_measure(self.slurry, 10)
        self.assertEqual(self._levels(measure, "soil_p"), ["warning"])
        self._sample(self.cycle.bed_id, [("p2o5", 18, "mg_100g")])
        self.assertFalse(self._levels(measure, "soil_p"))
        plan = self._plan(cycle=self.cycles[1], approve=False)
        self.assertEqual(plan.soil_p2o5, 0.0, "the sample is on bed 016-1, not 016-2")

    def test_22_compost_three_years(self):
        """§ 6 (4): compost counts with a third per year for the 170 kg limit; § 4 (1) Nr. 5:
        4 % / 3 % / 3 % of its N are credited in the three following years."""
        kg = self.env.ref("uom.product_uom_kgm")
        compost = self.env["product.product"].create({
            "name": "Biokompost", "type": "consu", "is_storable": True, "uom_id": kg.id,
            "farm_fertilizer_kind": "compost", "farm_n_per_unit": 0.012, "farm_n_available_pct": 5.0})
        self.env["stock.quant"]._update_available_quantity(compost, self.stock, 10 ** 6)
        old = self.env["farm.crop.cycle"].create({
            "bed_id": self.cycle.bed_id.id, "product_id": self.carrot.id, "harvest_year": 2025, "area_ha": 0.4})
        m = self._fert_measure(compost, 30000, cycle=old, day=datetime(2025, 9, 1, 8))   # 360 kg N/ha
        m.nutrient_override_reason = "test"
        m.action_confirm()
        ledger = self.env["farm.nutrient.ledger"]
        n = m.nutrient_application_ids.n_total_kg                                          # 144 kg
        for year in (2025, 2026, 2027):
            self.assertAlmostEqual(ledger.organic_n_kg(self.env.company, year), n / 3)
        self.assertAlmostEqual(ledger.organic_n_kg(self.env.company, 2028), 0.0)
        plan = self._plan(approve=False)                        # carrot 2027, planted April 2027
        self.assertAlmostEqual(plan.compost_n2_ha, 360)          # compost 2 fertilizer years before
        self.assertAlmostEqual(plan.organic_prev_n_ha, 0.0)
        self.assertAlmostEqual(plan.organic_deduction, 360 * 0.03)

    def test_23_bioabfv_dry_matter(self):
        """BioAbfV § 6: 20 t (low heavy metals 30 t) dry matter per ha in three years."""
        kg = self.env.ref("uom.product_uom_kgm")
        bio = self.env["product.product"].create({
            "name": "Bioabfallkompost", "type": "consu", "is_storable": True, "uom_id": kg.id,
            "farm_fertilizer_kind": "compost", "farm_n_per_unit": 0.001, "farm_n_available_pct": 5.0,
            "farm_bioabfv": True, "farm_dry_matter_pct": 65.0, "farm_quality_reference": "RAL GZ 251 / 2027-03"})
        self.env["stock.quant"]._update_available_quantity(bio, self.stock, 10 ** 6)
        first = self._fert_measure(bio, 25000, day=datetime(2027, 3, 1, 8))           # 16.25 t TM/ha
        self.assertEqual(self._levels(first, "bioabfv"), ["info"])
        first.action_confirm()
        self.assertAlmostEqual(first.nutrient_application_ids.dry_matter_t, 25000 * 0.4 * 0.65 / 1000)
        second = self._fert_measure(bio, 10000, day=datetime(2027, 9, 1, 8))          # +6.5 -> 22.75
        self.assertIn("block", self._levels(second, "bioabfv"))
        bio.farm_bioabfv_low_metal = True                                                # 30 t
        self.assertNotIn("block", self._levels(second, "bioabfv"))
        bio.farm_dry_matter_pct = 0
        self.assertEqual(self._levels(second, "bioabfv"), ["warning"])

    def test_24_nitrate_area_farm_total(self):
        self.field.farm_nitrate_area = True
        self._plan()                                            # 125 kg/ha x 0.4 ha = 50 kg -> 40 kg reduced
        ok = self._fert_measure(self.kas, 300)                  # 32.4 kg available
        self.assertFalse(self._levels(ok, "nitrate_farm"))
        ok.action_confirm()
        more = self._fert_measure(self.kas, 100)                # +10.8 -> 43.2 > 40
        self.assertEqual(self._levels(more, "nitrate_farm"), ["warning"])
        annual = self.env["farm.nutrient.annual"].create({"year": 2027})
        annual.action_compute()
        self.assertAlmostEqual(annual.n_requirement_nitrate, 40.0)

    def test_25_nmin_source_required(self):
        plan = self._plan(approve=False)
        self.assertFalse(plan.nmin_source)
        with self.assertRaises(ValidationError):
            plan.action_approve()
        plan.nmin_source = "authority"
        with self.assertRaises(ValidationError):
            plan.action_approve()                                # reference missing
        plan.nmin_reference = "LWK Niedersachsen Nmin 2027"
        plan.action_approve()
        sampled = self._plan(cycle=self.cycles[1], approve=False)
        self._sample(self.cycles[2].bed_id, [("nmin", 30, "kg_ha")])
        sampled2 = self._plan(cycle=self.cycles[2], approve=False)
        self.assertEqual((sampled2.nmin_source, sampled2.nmin), ("sample", 30))
        sampled2.action_approve()
        self.assertFalse(sampled.nmin_source)

    def test_26_annual_by_harvest_year_and_limit(self):
        """A requirement determined in December for next year's crop counts in that year."""
        plan = self._plan(date=date(2026, 12, 15))
        plan.write({"later_surcharge_ha": 10, "later_surcharge_reason": "Starkregen"})
        annual = self.env["farm.nutrient.annual"].create({"year": 2027})
        annual.action_compute()
        self.assertAlmostEqual(annual.n_requirement, 125 * 0.4)
        self.assertAlmostEqual(annual.n_limit, 135 * 0.4)
        self.assertAlmostEqual(annual.line_ids.n_limit, 135 * 0.4)

    def test_27_anlage3_defaults(self):
        form = Form(self.env["product.template"])
        form.name = "Grüngutkompost Test"
        form.farm_fertilizer_kind = "compost_green"
        self.assertEqual(form.farm_n_available_pct, 3.0)
        form.farm_fertilizer_kind = "liquid_manure"
        self.assertEqual(form.farm_n_available_pct, 60.0)
        form.farm_n_available_pct = 55.0
        form.farm_fertilizer_kind = "compost"
        self.assertEqual(form.farm_n_available_pct, 55.0, "a value entered by the user is kept")

    def test_28_residue_notice(self):
        other = self.env["product.product"].create({"name": "Ringelblume", "type": "consu"})
        self.env["farm.crop.cycle"].create({
            "bed_id": self.cycle.bed_id.id, "product_id": other.id, "harvest_year": 2027, "area_ha": 0.4,
            "planned_plant_date": date(2027, 1, 10), "planned_end": date(2027, 3, 1)})
        plan = self._plan(approve=False)
        self.assertIn("Ringelblume", plan.residue_notice)
        plan.write({"nmin_source": "comparable", "nmin_reference": "Nachbarschlag 017"})
        plan.action_approve()
        self.assertIn("Ringelblume", plan.message_ids[:1].body)

    def test_29_organic_association(self):
        """Association (Bioland): positive list blocks; credited N 75 % for slurry,
        approved compost 2 kg N per t fresh mass; purchased vs. own production."""
        bioland = self.env.ref("farm_nutrient.association_bioland")
        self.env.company.write({"farm_organic": True, "farm_association_id": bioland.id})
        kg = self.env.ref("uom.product_uom_kgm")
        compost = self.env["product.product"].create({
            "name": "Grüngutkompost Bioland", "type": "consu", "is_storable": True, "uom_id": kg.id,
            "farm_fertilizer_kind": "compost_green", "farm_n_per_unit": 0.012, "farm_n_available_pct": 3.0,
            "farm_organic_permitted": True})
        self.env["stock.quant"]._update_available_quantity(compost, self.stock, 10 ** 6)
        m = self._fert_measure(compost, 10000)                          # 4 t FM on 0.4 ha, 48 kg N
        self.assertEqual(self._levels(m, "association"), ["block"])
        compost.farm_association_ids = bioland
        self.assertFalse(self._levels(m, "association"))
        m.nutrient_override_reason = "test"
        m.action_confirm()
        ledger = self.env["farm.nutrient.ledger"]
        self.assertAlmostEqual(m.nutrient_application_ids.fresh_mass_t, 4.0)
        total, purchased = ledger.association_n_kg(self.env.company, bioland, 2027)
        self.assertAlmostEqual((total, purchased), (8.0, 8.0))          # flat 2 kg N/t FM
        compost.farm_association_ids = False                            # not approved: 50 % of 48 kg
        self.assertAlmostEqual(ledger.association_n_kg(self.env.company, bioland, 2027)[0], 24.0)
        compost.farm_association_ids = bioland
        self.slurry.product_tmpl_id.write({"farm_association_ids": [(4, bioland.id)],
                                           "farm_own_production": True})
        area = ledger.association_area(self.env.company, bioland)
        dose = int((110 * area - 8.0) / (0.4 * 4.0 * 0.75)) + 2         # just above 110 kg/ha
        over = self._fert_measure(self.slurry, dose)
        self.assertEqual(self._levels(over, "association"), ["warning"])
        over.nutrient_override_reason = "test"
        over.action_confirm()
        total, purchased = ledger.association_n_kg(self.env.company, bioland, 2027)
        self.assertAlmostEqual(purchased, 8.0, msg="own slurry is not purchased")
        annual = self.env["farm.nutrient.annual"].create({"year": 2027})
        annual.action_compute()
        self.assertTrue(annual.association_exceeded)
        self.assertAlmostEqual(annual.association_n_ha, total / area, places=1)

    def test_30_nmin_land_reference(self):
        """No own Nmin analysis: the long-term value of the field's natural region (LKSH)
        is proposed; a current measuring-service value of the same spring wins; a
        difference of 10 kg or more to the value used is flagged."""
        geest = self.env.ref("farm_nutrient.nmin_region_sh_geest")
        self.field.farm_nmin_region_id = geest
        plan = self._plan(approve=False)
        self.assertEqual((plan.nmin, plan.nmin_source), (18.0, "authority"))
        self.assertIn("Geest", plan.nmin_reference)
        self.assertIn("15.10.2025", plan.nmin_reference)
        self.assertFalse(plan.nmin_update_hint)
        current = self.env["farm.nmin.reference"].create({
            "region_id": geest.id, "kind": "current", "name": "LKSH Nitratmessdienst Teil 2",
            "date": date(2027, 3, 11), "nmin_kg_ha": 31})
        plan.invalidate_recordset(["nmin_update_hint"])
        self.assertIn("31", plan.nmin_update_hint)                     # 13 kg above the long-term value
        plan.action_recalculate()
        self.assertEqual((plan.nmin, plan.nmin_reference_id), (31.0, current))
        self.assertFalse(plan.nmin_update_hint)
        plan.action_approve()
        # a crop-specific value is not chosen automatically
        self.env["farm.nmin.reference"].create({
            "region_id": geest.id, "kind": "current", "name": "LKSH Nitratmessdienst Teil 2",
            "crop_group": "Getreide nach Raps", "date": date(2027, 3, 12), "nmin_kg_ha": 60})
        other = self.cycles.filtered(lambda c: c.bed_id.field_id == self.field and c != self.cycle)[:1]
        self.assertTrue(other)
        self.assertEqual(self._plan(cycle=other, approve=False).nmin, 31.0)


    def test_nutrient_application_records_are_server_generated_and_read_only(self):
        user = self.env["res.users"].create({
            "name": "Feldarbeiter nutrient records", "login": "feld_nutrient_records",
            "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id,
                                  self.env.ref("base.group_user").id])]})
        measure = self._fert_measure(self.kas, 150)
        # Exercise the same private creator called by action_confirm with an
        # ordinary user's environment. The internal creator must use sudo.
        measure.action_nutrient_check()
        self.env["farm.nutrient.application"].with_user(user)._create_for_measure(measure)
        record = measure.nutrient_application_ids
        self.assertEqual(len(record), 1)

        forged = {
            "measure_id": measure.id,
            "crop_cycle_id": self.cycle.id,
            "date": measure.date_start.date(),
            "product_id": self.kas.id,
        }
        with self.assertRaises(AccessError):
            self.env["farm.nutrient.application"].with_user(user).create(forged)
        with self.assertRaises(AccessError):
            record.with_user(user).write({"product_name": "forged"})
        with self.assertRaises(AccessError):
            record.with_user(user).unlink()


    def test_fertilizer_analysis_requires_reference_and_verification(self):
        analysis = self.env["farm.fertilizer.analysis"].create({
            "name": "KAS supplier certificate",
            "product_tmpl_id": self.kas.product_tmpl_id.id,
            "issuer": "Test laboratory",
            "document_date": date(2027, 3, 1),
            "n_total_pct": 27.0,
            "n_available_pct": 27.0,
        })
        with self.assertRaises(ValidationError):
            analysis.action_mark_supplied()
        analysis.source_url = "https://example.invalid/certificate/123"
        analysis.action_mark_supplied()
        self.assertEqual(analysis.state, "supplied")
        analysis.sudo().action_mark_reviewed()
        self.assertEqual(analysis.state, "reviewed")
        analysis.sudo().action_verify()
        self.assertEqual(analysis.state, "verified")
        self.assertTrue(analysis.reviewed_by_id)
        with self.assertRaises(UserError):
            analysis.write({"n_total_pct": 26.0})

    def test_application_keeps_quality_evidence_snapshot(self):
        analysis = self.env["farm.fertilizer.analysis"].create({
            "name": "KAS batch certificate",
            "product_tmpl_id": self.kas.product_tmpl_id.id,
            "issuer": "Independent laboratory",
            "document_reference": "LAB-2027-0042",
            "document_date": date(2027, 3, 1),
            "source_url": "https://example.invalid/lab/0042",
            "n_total_pct": 27.0,
            "n_available_pct": 27.0,
            "p2o5_pct": 0.0,
        })
        analysis.action_mark_supplied()
        analysis.sudo().action_mark_reviewed()
        analysis.sudo().action_verify()
        self.kas.product_tmpl_id.farm_analysis_id = analysis
        measure = self._fert_measure(self.kas, 100)
        records = self.env["farm.nutrient.application"]._create_for_measure(measure)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record.analysis_id, analysis)
        self.assertEqual(record.analysis_issuer, "Independent laboratory")
        self.assertEqual(record.analysis_reference, "LAB-2027-0042")
        self.assertEqual(record.analysis_date, date(2027, 3, 1))
        self.assertEqual(record.analysis_n_total_pct, 27.0)
        self.assertEqual(record.analysis_state, "verified")
