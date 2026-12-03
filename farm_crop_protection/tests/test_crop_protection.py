"""Phase 2: plant protection. The BVL API is replaced by fixture data."""
import csv
import io
import json
from datetime import date

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, tagged

from odoo.addons.farm_core.tests.common import FarmCase

from .bvl_fixture import FIXTURE, make_fake_get


@tagged("post_install", "-at_install", "farm")
class TestCropProtection(FarmCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.fixture = {k: list(v) for k, v in FIXTURE.items()}
        cls.calls = []
        cls.classPatch(type(env["farm.ppp.bvl"]), "_get", make_fake_get(cls.fixture, cls.calls))
        litre = env.ref("uom.product_uom_litre")

        def ppp(name, kennr, uom=litre):
            p = env["product.product"].create({
                "name": name, "type": "consu", "is_storable": True, "uom_id": uom.id,
                "standard_price": 40.0, "farm_ppp_approval_number": kennr})
            env["stock.quant"]._update_available_quantity(p, cls.stock, 100)
            return p

        cls.fungicide = ppp("Demo-Fungizid", "000001-00")
        cls.fungicide_ml = ppp("Demo-Fungizid (ml)", "000001-00", env.ref("uom.product_uom_milliliter"))
        env["stock.quant"]._update_available_quantity(cls.fungicide_ml, cls.stock, 100000)
        cls.old_insecticide = ppp("Alt-Insektizid", "000002-00")
        cls.ancient_herbicide = ppp("Uralt-Herbizid", "000003-00")
        cls.unknown = ppp("Unbekanntes Mittel", "000099-00")

        cls.celeriac = env["product.product"].create({
            "name": "Knollensellerie", "type": "consu", "is_storable": True, "tracking": "lot",
            "farm_eppo_code": "APUGD"})
        cls.lettuce = env["product.product"].create({
            "name": "Kopfsalat", "type": "consu", "is_storable": True, "tracking": "lot",
            "farm_eppo_code": "LACSA"})
        cls.emp_a.write({"farm_sachkunde_number": "RP-12345", "farm_sachkunde_valid_until": date(2030, 12, 31)})
        env["farm.ppp.bvl"].sync_all()

        cls.carrot_cycle = cls.cycles[0]                                      # 0.4 ha carrot
        bed = env["farm.bed"].create({"field_id": cls.field2.id, "name": "002-1", "area_ha": 0.5})
        cls.celeriac_cycle = env["farm.crop.cycle"].create({
            "bed_id": bed.id, "product_id": cls.celeriac.id, "harvest_year": 2027, "area_ha": 0.2})
        cls.lettuce_cycle = env["farm.crop.cycle"].create({
            "bed_id": bed.id, "product_id": cls.lettuce.id, "harvest_year": 2027, "area_ha": 0.2})

    def _spray(self, cycle, product, dose, when="2027-06-01 08:00:00", employees=None, target="Möhrenschwärze",
               bbch="41", area=None, reason=None):
        employees = [self.emp_a] if employees is None else employees
        return self.env["farm.measure"].create({
            "measure_type": "plant_protection",
            "date_start": when,
            "date_end": when.replace("08:00", "09:30"),
            "line_ids": [(0, 0, {"crop_cycle_id": cycle.id, "area_ha": area or cycle.area_ha, "bbch_stage": bbch})],
            "input_ids": [(0, 0, {"product_id": product.id, "dose_per_ha": dose, "ppp_target": target})],
            "employee_line_ids": [(0, 0, {"employee_id": e.id, "hours": 1.0}) for e in employees],
            "equipment_line_ids": [(0, 0, {"equipment_id": self.tractor.id, "hours": 1.0})],
            "ppp_override_reason": reason,
        })

    def _rules(self, measure, level):
        return set(measure.ppp_check_ids.filtered(lambda c: c.level == level).mapped("rule"))

    def _assert_blocked(self, measure, rule):
        """The 'Check' button shows the result; confirm then refuses and books nothing."""
        measure.action_ppp_check()
        self.assertIn(rule, self._rules(measure, "block"))
        with self.assertRaises(ValidationError):
            measure.action_confirm()
        self.assertEqual(measure.state, "draft")
        self.assertFalse(measure.move_ids)

    # ---------------------------------------------------------------- sync
    def test_sync_targeted_and_idempotent(self):
        Product = self.env["farm.ppp.product"]
        self.assertEqual(set(Product.search([]).mapped("kennr")), {"000001-00", "000002-00", "000003-00"})
        demo = Product.search([("kennr", "=", "000001-00")])
        self.assertEqual(len(demo.use_ids), 2)
        use = demo.use_ids.filtered(lambda u: u.awg_id == "000001-00/00-001")
        self.assertEqual(use.max_per_crop, 2)
        self.assertEqual(use.max_dose(), (1.5, "LH"))
        self.assertEqual(self.env["farm.ppp.code"].text_for("LH", list_no=25), "l/ha")
        self.assertEqual(self.env["farm.ppp.code"].text_for("FX"), "Freiland", "unblocked code wins")
        self.assertEqual((use.max_per_crop, use.max_per_infestation, use.bbch_from, use.bbch_to), (2, 1, "13", "49"))
        self.assertEqual(sorted(use.crop_ids.mapped("crop_code")), ["APUGD", "XWURZ"])
        self.assertTrue(use.crop_ids.filtered(lambda c: c.crop_code == "APUGD").excluded)
        old = Product.search([("kennr", "=", "000002-00")])
        self.assertTrue(old.expired)
        self.assertEqual(old.use_up_until, date(2027, 12, 31))
        self.assertEqual(self.fungicide.farm_ppp_product_id, demo)
        self.assertEqual(self.env["farm.ppp.crop.group"].lineage("DAUCS"), ["DAUCS", "XWURZ", "XGEMU"])
        self.assertEqual(self.env["farm.ppp.code"].text_for("DAUCS"), "Möhre")
        self.assertEqual(self.env["ir.config_parameter"].sudo().get_str("farm_crop_protection.bvl_stand"), "2026-11-01")
        # only products and crops in use were requested
        self.assertNotIn(("mittel", (("kennr", "999999-00"),)), self.calls)

        counts = (len(Product.search([])), self.env["farm.ppp.use"].search_count([]),
                  self.env["farm.ppp.use.crop"].search_count([]), self.env["farm.ppp.use.wait"].search_count([]),
                  self.env["farm.ppp.crop.group"].search_count([]))
        self.env["farm.ppp.bvl"].sync_all()
        self.assertEqual(counts, (len(Product.search([])), self.env["farm.ppp.use"].search_count([]),
                                  self.env["farm.ppp.use.crop"].search_count([]),
                                  self.env["farm.ppp.use.wait"].search_count([]),
                                  self.env["farm.ppp.crop.group"].search_count([])))
        # BVL withdraws use 002 -> removed locally on next sync
        key = ("awg", (("kennr", "000001-00"),))
        saved = self.fixture[key]
        self.fixture[key] = saved[:1]
        try:
            self.env["farm.ppp.bvl"].sync_all()
            self.assertEqual(demo.use_ids.mapped("awg_id"), ["000001-00/00-001"])
            withdrawn = self.env["farm.ppp.use"].with_context(active_test=False).search(
                [("awg_id", "=", "000001-00/00-002")])
            self.assertTrue(withdrawn, "withdrawn uses are archived, not deleted")
            self.assertFalse(withdrawn.active)
        finally:
            self.fixture[key] = saved

    # ---------------------------------------------------------------- checks
    def test_approved_application_creates_record(self):
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m.action_confirm()
        self.assertEqual(m.state, "confirmed")
        self.assertFalse(self._rules(m, "block"))
        rec = m.ppp_application_ids
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec.kennr, "000001-00")
        self.assertEqual(rec.use_id.awg_id, "000001-00/00-001")
        self.assertEqual(rec.crop_eppo, "DAUCS")
        self.assertEqual(rec.bbch_stage, "41")
        self.assertEqual(rec.target, "Möhrenschwärze")
        self.assertAlmostEqual(rec.dose_per_ha, 1.2)
        self.assertAlmostEqual(rec.area_ha, 0.4)
        self.assertAlmostEqual(rec.total_quantity, 0.48)
        self.assertEqual(rec.applicator_ids, self.emp_a)
        self.assertEqual(rec.waiting_days, 21, "Most specific pre-harvest interval (DAUCS before XWURZ)")
        self.assertEqual(rec.harvest_allowed_from, date(2027, 6, 22))
        self.assertEqual(self.carrot_cycle.harvest_allowed_from, date(2027, 6, 22))
        # the stock and cost flow of farm_core is unchanged
        self.assertAlmostEqual(m.move_ids.quantity, 0.48)

    def test_crop_not_approved_or_excluded(self):
        excluded = self._spray(self.celeriac_cycle, self.fungicide, 1.0)
        self._assert_blocked(excluded, "crop")
        # lettuce is covered by the second use, which has no day count -> warning
        lettuce = self._spray(self.lettuce_cycle, self.fungicide, 0.8, target="Falscher Mehltau")
        lettuce.action_confirm()
        self.assertEqual(lettuce.ppp_application_ids.use_id.awg_id, "000001-00/00-002")
        self.assertIn("waiting_time", self._rules(lettuce, "warning"))
        self.assertFalse(lettuce.ppp_application_ids.waiting_known)

    def test_dose_limit_and_unit_conversion(self):
        too_much = self._spray(self.carrot_cycle, self.fungicide, 1.6)
        self._assert_blocked(too_much, "dose")
        in_ml = self._spray(self.carrot_cycle, self.fungicide_ml, 1400)   # 1.4 l/ha
        in_ml.action_confirm()
        self.assertFalse(self._rules(in_ml, "block"))

    def test_max_applications_and_interval(self):
        self._spray(self.carrot_cycle, self.fungicide, 1.0, when="2027-06-01 08:00:00").action_confirm()
        second = self._spray(self.carrot_cycle, self.fungicide, 1.0, when="2027-06-05 08:00:00")
        second.action_confirm()
        self.assertIn("interval", self._rules(second, "warning"))
        third = self._spray(self.carrot_cycle, self.fungicide, 1.0, when="2027-06-20 08:00:00")
        self._assert_blocked(third, "max_applications")

    def test_certificate_and_manager_override(self):
        m = self._spray(self.carrot_cycle, self.fungicide, 1.0, employees=[self.emp_b])
        self._assert_blocked(m, "certificate")
        nobody = self._spray(self.carrot_cycle, self.fungicide, 1.0, employees=[])
        self._assert_blocked(nobody, "applicator")
        # a stock user cannot override
        user = self.env["res.users"].create({
            "name": "Feldarbeiter", "login": "feld",
            "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id,
                                  self.env.ref("base.group_user").id])]})
        m.ppp_override_reason = "Betriebsleiter anwesend"
        with self.assertRaises(ValidationError):
            m.with_user(user).action_confirm()
        # a manager can, with a reason that ends up in the record
        m.action_confirm()
        self.assertEqual(m.state, "confirmed")
        self.assertEqual(m.ppp_override_by_id, self.env.user)
        self.assertEqual(m.ppp_application_ids.override_reason, "Betriebsleiter anwesend")

    def test_expired_products(self):
        use_up = self._spray(self.carrot_cycle, self.old_insecticide, 0.2, when="2027-05-01 08:00:00")
        use_up.action_confirm()
        self.assertIn("use_up", self._rules(use_up, "warning"))
        too_late = self._spray(self.carrot_cycle, self.ancient_herbicide, 1.0, when="2027-05-01 08:00:00")
        self._assert_blocked(too_late, "expired")
        unknown = self._spray(self.carrot_cycle, self.unknown, 1.0)
        self._assert_blocked(unknown, "bvl_missing")

    # ---------------------------------------------------------------- harvest
    def test_pre_harvest_interval_blocks_harvest(self):
        self._spray(self.carrot_cycle, self.fungicide, 1.2).action_confirm()    # harvest from 22.06.
        early = self.env["farm.harvest"].create({
            "crop_cycle_id": self.carrot_cycle.id, "date": date(2027, 6, 10), "quantity": 100})
        with self.assertRaises(ValidationError):
            early.action_confirm()
        # quick entry goes through the same check
        wiz = self.env["farm.quick.entry"].create({
            "entry_type": "harvest", "crop_cycle_id": self.carrot_cycle.id,
            "date": "2027-06-10 10:00:00", "harvest_qty": 50})
        with self.assertRaises(ValidationError):
            wiz.action_save()
        early.waiting_override_reason = "Laborbefund rückstandsfrei"
        early.action_confirm()
        self.assertEqual(early.state, "done")
        ok = self.env["farm.harvest"].create({
            "crop_cycle_id": self.carrot_cycle.id, "date": date(2027, 6, 25), "quantity": 100})
        ok.action_confirm()
        self.assertEqual(ok.state, "done")

    def test_return_reverses_records(self):
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m.action_confirm()
        self.assertTrue(self.carrot_cycle.harvest_allowed_from)
        m.return_reason = "Falsche Fläche"
        m.action_return()
        self.assertEqual(m.ppp_application_ids.state, "reversed")
        self.assertFalse(self.carrot_cycle.harvest_allowed_from)
        # a reversed application no longer counts towards the maximum
        self._spray(self.carrot_cycle, self.fungicide, 1.0, when="2027-06-10 08:00:00").action_confirm()
        self._spray(self.carrot_cycle, self.fungicide, 1.0, when="2027-06-20 08:00:00").action_confirm()

    # ---------------------------------------------------------------- records
    def test_export_csv_and_json(self):
        self._spray(self.carrot_cycle, self.fungicide, 1.2).action_confirm()
        reversed_m = self._spray(self.lettuce_cycle, self.fungicide, 0.8, when="2027-06-03 08:00:00",
                                 target="Falscher Mehltau")
        reversed_m.action_confirm()
        reversed_m.return_reason = "Test"
        reversed_m.action_return()
        wiz = self.env["farm.ppp.export"].create({"date_from": date(2027, 1, 1), "date_to": date(2027, 12, 31)})
        wiz.action_export()
        self.assertEqual(wiz.record_count, 1)
        text = bytes(wiz.csv_file).decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text), delimiter=";"))
        header = rows[0]
        self.assertIn("Zulassungsnummer", header)
        row = dict(zip(header, rows[1]))
        self.assertEqual(row["Zulassungsnummer"], "000001-00")
        self.assertEqual(row["Kultur (EPPO)"], "DAUCS")
        self.assertEqual(row["Aufwandmenge je ha"], "1,2")
        self.assertEqual(row["Schlag-Nr."], "016")
        self.assertEqual(row["Wartezeit (Tage)"], "21")
        payload = json.loads(bytes(wiz.json_file))
        self.assertEqual(payload["records"][0]["approval_no"], "000001-00")
        self.assertEqual(payload["records"][0]["applicators"], "Klaus Schmidt")
        wiz.include_reversed = True
        wiz.action_export()
        self.assertEqual(wiz.record_count, 2)

    def test_fertilizer_unaffected_and_quick_entry(self):
        fert = self._measure(areas=(0.4, 0.3, 0.2))
        fert.action_confirm()
        self.assertFalse(fert.is_plant_protection)
        self.assertFalse(fert.ppp_check_ids)
        self.assertFalse(fert.ppp_application_ids)

        wiz = Form(self.env["farm.quick.entry"])
        wiz.entry_type = "weeding"                       # switched to plant protection by the product
        wiz.crop_cycle_id = self.carrot_cycle
        wiz.date = "2027-06-01 08:00:00"
        wiz.product_id = self.fungicide
        wiz.dose_per_ha = 1.0
        wiz.ppp_target = "Möhrenschwärze"
        wiz.bbch_stage = "45"
        wiz.employee_id = self.emp_a
        wiz.hours = 0.5
        action = wiz.save().action_save()
        measure = self.env["farm.measure"].browse(action["res_id"])
        self.assertEqual(measure.measure_type, "plant_protection")
        rec = measure.ppp_application_ids
        self.assertEqual((rec.target, rec.bbch_stage, rec.waiting_days), ("Möhrenschwärze", "45", 21))

    # ---------------------------------------------------------------- review fixes
    def _code(self, code, text):
        self.env["farm.ppp.code"].create({"code": code, "list_no": 4, "lang": "DE", "text": text})

    def test_area_of_use_against_production_system(self):
        """ANWENDUNGSBEREICH: a greenhouse-only use blocks on open-field beds and vice versa."""
        self._code("G", "Gewächshaus")
        self._code("F", "Freiland")
        uses = self.fungicide.farm_ppp_product_id.use_ids
        uses.write({"area_code": "G"})
        self._assert_blocked(self._spray(self.carrot_cycle, self.fungicide, 1.2), "area")
        self.carrot_cycle.bed_id.production_system = "greenhouse"
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m.action_ppp_check()
        self.assertNotIn("area", self._rules(m, "block") | self._rules(m, "warning"))
        self.carrot_cycle.bed_id.production_system = "tunnel"      # tunnel: label decides, no block
        m2 = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m2.action_ppp_check()
        self.assertNotIn("area", self._rules(m2, "block"))
        uses.write({"area_code": "X9"})                             # unknown code -> warning only
        self.carrot_cycle.bed_id.production_system = "open_field"
        m3 = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m3.action_ppp_check()
        self.assertIn("area", self._rules(m3, "warning"))

    def test_waiting_time_respects_area_of_use(self):
        self._code("G", "Gewächshaus")
        self._code("F", "Freiland")
        use = self.fungicide.farm_ppp_product_id.use_ids.filtered(lambda u: u.awg_id == "000001-00/00-001")
        wait = use.wait_ids.filtered(lambda w: w.crop_code == "DAUCS")
        self.assertEqual(use.waiting_days("DAUCS", "open_field")[0], 21)
        wait.area_code = "G"           # the specific row is for greenhouses only
        self.assertEqual(use.waiting_days("DAUCS", "open_field")[0], 14)   # falls back to group row
        self.assertEqual(use.waiting_days("DAUCS", "greenhouse")[0], 21)

    def test_dose_conditions_are_flagged(self):
        use = self.fungicide.farm_ppp_product_id.use_ids.filtered(lambda u: u.awg_id == "000001-00/00-001")
        use.dose_ids[:1].condition = "bei 200-400 l Wasser/ha"
        use.write({"dose_ids": [(0, 0, {"condition": "bei Bandspritzung", "max_amount": 0.8, "unit": "l/ha"})]})
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m.action_ppp_check()
        self.assertIn("dose_condition", self._rules(m, "warning"))

    def test_stale_bvl_data_warns(self):
        params = self.env["ir.config_parameter"].sudo()
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m.action_ppp_check()
        self.assertNotIn("bvl_stale", self._rules(m, "warning"))
        params.set_str("farm_crop_protection.last_sync", "2020-01-01 00:00:00")
        m.action_ppp_check()
        self.assertIn("bvl_stale", self._rules(m, "warning"))

    def test_sync_error_isolated_per_product(self):
        key = ("mittel", (("kennr", "000002-00"),))
        saved = self.fixture.get(key)
        self.fixture[key] = "boom"          # make the fake raise for this product only
        try:
            errors = self.env["farm.ppp.bvl"].sync_products(["000001-00", "000002-00"])
        finally:
            self.fixture[key] = saved
        self.assertEqual(len(errors), 1)
        self.assertIn("000002-00", errors[0])
        self.assertTrue(self.env["farm.ppp.product"].search([("kennr", "=", "000001-00")]))

    def test_check_rows_read_only_for_users(self):
        from odoo.exceptions import AccessError  # noqa: PLC0415
        user = self.env["res.users"].create({
            "name": "Feld PS", "login": "feld_ppp",
            "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id])]})
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2).with_user(user)
        m.action_ppp_check()
        with self.assertRaises(AccessError):
            m.ppp_check_ids.unlink()

    def test_field_passport_lists_records(self):
        m = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        m.action_confirm()
        wiz = self.env["farm.field.passport"].create({"field_ids": [(6, 0, self.field.ids)], "year": 2027})
        html = self.env["ir.actions.report"]._render_qweb_html("farm_core.report_field_passport", wiz.ids)[0]
        self.assertIn(b"Plant protection", html)
        self.assertIn(b"000001-00", html)

    # ---------------------------------------------------------------- phase 2b
    def _spray_with(self, cycle, items, when="2027-06-01 08:00:00", equipment=None):
        return self.env["farm.measure"].create({
            "measure_type": "plant_protection", "date_start": when, "date_end": when.replace("08:00", "09:30"),
            "line_ids": [(0, 0, {"crop_cycle_id": cycle.id, "area_ha": cycle.area_ha, "bbch_stage": "41"})],
            "input_ids": [(0, 0, {"product_id": p.id, "dose_per_ha": d, "ppp_target": "Möhrenschwärze"})
                          for p, d in items],
            "employee_line_ids": [(0, 0, {"employee_id": self.emp_a.id, "hours": 1.0})],
            "equipment_line_ids": [(0, 0, {"equipment_id": (equipment or self.tractor).id, "hours": 1.0})],
        })

    def _msgs(self, measure, rule):
        return measure.ppp_check_ids.filtered(lambda c: c.rule == rule)

    def test_sync_substances_conditions_partners(self):
        demo = self.fungicide.farm_ppp_product_id
        self.assertEqual(demo.substance_text, "Demostrobin 250 g/l")
        self.assertEqual(sorted(demo.condition_ids.mapped("code")), ["NW262", "NW606", "SF245-02"])
        self.assertFalse(demo.condition_ids.filtered(lambda c: c.code == "NW262").has_distance,
                         "hazard statement, no distance")
        nw = demo.condition_ids.filtered(lambda c: c.code == "NW606")
        self.assertEqual((nw.kind, nw.distance_m, nw.is_regulation), ("water", 10.0, True))
        self.assertEqual(nw.text, "Abstand zu Oberflächengewässern (Test)")
        self.assertEqual(nw.required_distance(None)[0], 10.0)
        self.assertEqual(nw.required_distance("75")[0], 5.0)
        self.assertEqual(nw.required_distance("90")[0], 1.0)
        use1 = demo.use_ids.filtered(lambda u: u.awg_id == "000001-00/00-001")
        self.assertEqual(use1.partner_ids.partner_kennr, "000002-00")
        self.assertFalse(use1.partner_ids.required)
        # crop-specific condition only for its crop
        self.assertNotIn("WH951", use1.all_conditions("DAUCS").mapped("code"))
        self.assertIn("WH951", use1.all_conditions("APUGD").mapped("code"))
        # idempotent
        counts = [self.env[m].search_count([]) for m in ("farm.ppp.substance", "farm.ppp.product.substance",
                                                          "farm.ppp.condition", "farm.ppp.use.partner",
                                                          "farm.ppp.condition.reduction")]
        self.env["farm.ppp.bvl"].sync_all()
        self.assertEqual(counts, [self.env[m].search_count([]) for m in (
            "farm.ppp.substance", "farm.ppp.product.substance", "farm.ppp.condition", "farm.ppp.use.partner",
            "farm.ppp.condition.reduction")])

    def test_water_distance(self):
        """NW606: 10 m without drift reduction, 5/5/1 m with 50/75/90 %. NW607-1 (use level):
        only with drift-reducing equipment, 20/15/15 m."""
        bed = self.carrot_cycle.bed_id
        m = self._spray_with(self.carrot_cycle, [(self.fungicide, 1.2)])
        m.action_ppp_check()
        self.assertEqual(set(self._msgs(m, "water_distance").mapped("level")), {"info"})   # no water nearby
        bed.write({"farm_water_adjacent": True, "farm_water_distance_m": 3})
        self._assert_blocked(m, "water_distance")                     # no drift class: NW607-1 not allowed
        msgs = self._msgs(m, "water_distance").filtered(lambda c: c.level == "block").mapped("message")
        self.assertTrue(any("NW607-1" in x for x in msgs) and any("NW606" in x for x in msgs))
        self.tractor.farm_drift_class = "75"                          # NW606 5 m, NW607-1 15 m
        m.action_ppp_check()
        self.assertIn("block", self._msgs(m, "water_distance").mapped("level"))
        m.ppp_water_distance_m = 16                                   # untreated strip on this application
        m.action_ppp_check()
        self.assertNotIn("block", self._msgs(m, "water_distance").mapped("level"))
        m.ppp_water_distance_m = 0
        self.tractor.farm_drift_class = "90"                          # NW606 1 m, NW607-1 still 15 m
        m.action_ppp_check()
        self.assertIn("block", self._msgs(m, "water_distance").mapped("level"))
        bed.farm_water_distance_m = 15
        m.action_ppp_check()
        self.assertNotIn("block", self._msgs(m, "water_distance").mapped("level"))
        m.action_confirm()
        rec = m.ppp_application_ids
        self.assertEqual((rec.water_distance_m, rec.drift_class), (15.0, "90"))
        self.assertEqual(rec.active_substances, "Demostrobin 250 g/l")

    def test_reductions_parsed_from_text(self):
        """Without auflage_redu rows the REDU_ABSTAND text is parsed ('*' = Landesrecht)."""
        cond = self.env["farm.ppp.condition"].create({
            "code": "NW607-1", "condition_nr": "999", "reducible": "50 % 20,75 % 15,90 % *"})
        self.assertEqual(cond._reductions(), {50.0: 20.0, 75.0: 15.0, 90.0: None})
        self.assertEqual(cond.required_distance(None)[0], None)
        self.assertEqual(cond.required_distance("75")[0], 15.0)
        distance, note = cond.required_distance("90")
        self.assertEqual(distance, 15.0)
        self.assertTrue(note)

    def test_bbch_range(self):
        m = self._spray_with(self.carrot_cycle, [(self.fungicide, 1.2)])
        m.line_ids.bbch_stage = "41"
        m.action_ppp_check()
        self.assertFalse(self._msgs(m, "bbch"))
        m.line_ids.bbch_stage = "61"
        m.action_ppp_check()
        self.assertEqual(self._msgs(m, "bbch").mapped("level"), ["warning"])

    def test_unit_codes(self):
        """BVL delivers unit codes (list 25); LA = l/100 m2 = 100 l/ha."""
        self.env["farm.ppp.code"].create({"code": "LA", "list_no": 25, "lang": "DE", "text": "l/100 m²"})
        item = self._spray(self.carrot_cycle, self.fungicide, 1.5).input_ids
        self.assertAlmostEqual(item._ppp_dose_in("LH"), 1.5)
        self.assertAlmostEqual(item._ppp_dose_in("LA"), 0.015)
        self.assertIsNone(item._ppp_dose_in("KH"))

    def test_tank_mix(self):
        m = self._spray_with(self.carrot_cycle, [(self.fungicide, 1.2), (self.old_insecticide, 0.1)])
        m.action_ppp_check()
        mix = self._msgs(m, "tank_mix").filtered(lambda c: c.product_id == self.fungicide)
        self.assertEqual(mix.mapped("level"), ["info"])
        self.assertIn(self.old_insecticide.display_name, mix.message)   # language-independent
        m2 = self._spray_with(self.carrot_cycle, [(self.fungicide, 1.2), (self.old_insecticide, 0.2)])
        m2.action_ppp_check()
        self.assertIn("warning", self._msgs(m2, "tank_mix").filtered(
            lambda c: c.product_id == self.fungicide).mapped("level"))          # 0.2 > 0.15 l/ha in the mix
        # a use that prescribes a tank mix partner blocks without it
        self.env["farm.ppp.code"].create({"code": "VM", "list_no": 82, "lang": "DE",
                                          "text": "Tankmischung vorgeschrieben (Test)"})
        use2 = self.fungicide.farm_ppp_product_id.use_ids.filtered(lambda u: u.awg_id == "000001-00/00-002")
        use2.write({"partner_ids": [(0, 0, {"partner_kennr": "000003-00", "mix_type": "VM"})]})
        self.assertTrue(use2.partner_ids.required)
        m3 = self._spray_with(self.lettuce_cycle, [(self.fungicide, 0.8)])
        self._assert_blocked(m3, "tank_mix")

    def test_dose_per_square_metre(self):
        """BVL dose in l/m2: 1.5 l/ha = 0.00015 l/m2 (was multiplied instead of divided)."""
        item = self._spray(self.carrot_cycle, self.fungicide, 1.5).input_ids
        self.assertAlmostEqual(item._ppp_dose_in("l/m2"), 0.00015)
        self.assertAlmostEqual(item._ppp_dose_in("l/ha"), 1.5)
        self.assertIsNone(item._ppp_dose_in("kg/ha"))

    def test_export_has_substances_and_distance(self):
        self.carrot_cycle.bed_id.write({"farm_water_adjacent": True, "farm_water_distance_m": 16})
        self.tractor.farm_drift_class = "90"
        m = self._spray_with(self.carrot_cycle, [(self.fungicide, 1.2)])
        m.action_confirm()
        wiz = self.env["farm.ppp.export"].create({"date_from": "2027-01-01", "date_to": "2027-12-31"})
        wiz.action_export()
        content = bytes(wiz.csv_file).decode("utf-8-sig")
        header, row = content.splitlines()[:2]
        self.assertIn("Wirkstoffe", header)
        self.assertIn("Abstand Gewässer (m)", header)
        self.assertIn("Demostrobin 250 g/l", row)


    def test_ppp_application_records_are_server_generated_and_read_only(self):
        user = self.env["res.users"].create({
            "name": "Feldarbeiter records", "login": "feld_records",
            "group_ids": [(6, 0, [self.env.ref("stock.group_stock_user").id,
                                  self.env.ref("base.group_user").id])]})
        measure = self._spray(self.carrot_cycle, self.fungicide, 1.2)
        # Exercise the same private creator called by action_confirm, but with
        # the ordinary user's environment. The internal creator must use sudo.
        measure.action_ppp_check()
        self.env["farm.ppp.application"].with_user(user)._create_for_measure(measure)
        record = measure.ppp_application_ids
        self.assertEqual(len(record), 1)

        forged = {
            "measure_id": measure.id,
            "crop_cycle_id": self.carrot_cycle.id,
            "date": measure.date_start.date(),
            "product_id": self.fungicide.id,
        }
        with self.assertRaises(AccessError):
            self.env["farm.ppp.application"].with_user(user).create(forged)
        with self.assertRaises(AccessError):
            record.with_user(user).write({"target": "forged"})
        with self.assertRaises(AccessError):
            record.with_user(user).unlink()


@tagged("post_install", "-at_install", "farm")
class TestBvlTransport(FarmCase):
    """The real HTTP client (not patched): ORDS paging and error handling."""

    def test_paging_and_errors(self):
        from unittest.mock import patch  # noqa: PLC0415

        pages = {0: {"items": [{"kennr": "A"}, {"kennr": "B"}], "hasMore": True},
                 2: {"items": [{"kennr": "C"}], "hasMore": False}}
        seen = []

        class Resp:
            def __init__(self, data):
                self.data = data

            def raise_for_status(self):
                pass

            def json(self):
                return self.data

        def fake_get(url, params=None, timeout=None):
            seen.append((url, dict(params)))
            return Resp(pages[params["offset"]])

        with patch("requests.get", fake_get):
            items = self.env["farm.ppp.bvl"]._get("mittel", kennr="X")
        self.assertEqual([i["kennr"] for i in items], ["A", "B", "C"])
        self.assertEqual(seen[0][0], "https://psm-api.bvl.bund.de/ords/psm/api-v1/mittel/")
        self.assertEqual([p["offset"] for _u, p in seen], [0, 2])
        self.assertEqual(seen[0][1]["kennr"], "X")

        def failing_get(url, params=None, timeout=None):
            raise ConnectionError("offline")

        from odoo.exceptions import UserError  # noqa: PLC0415
        with patch("requests.get", failing_get), self.assertRaises(UserError):
            self.env["farm.ppp.bvl"]._get("stand")
