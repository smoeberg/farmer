"""Import of soil analysis results from laboratory CSV / Excel files."""
import io
from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import BinaryBytes

from .common import FarmCase

CSV = (
    "﻿Probe-Nr.;Schlag-Nr.;Beet;Probenahme;Tiefe (cm);pH;P2O5 (CAL) mg/100g;K2O (CAL) mg/100g;"
    "Mg mg/100g;Humus %;Nmin kg N/ha\r\n"
    "L-1001;016;1;12.03.2027;0-30;6,4;18,5;14;6,0;2,1;45\r\n"
    "L-1002;016;;12.03.2027;0-30;6,1;<1,0;12;5;;\r\n"
    "L-1003;099;1;12.03.2027;0-30;6,0;10;10;5;2;30\r\n"
    "L-1004;Am Wald;;31.02.2027;0-30;abc;10;10;5;2;30\r\n"
    ";;;;;;;;;;\r\n"
)


@tagged("post_install", "-at_install", "farm")
class TestSoilImport(FarmCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.profile = cls.env.ref("farm_core.lab_profile_example")

    def _wizard(self, content, filename="lab.csv"):
        return self.env["farm.soil.import"].create({
            "profile_id": self.profile.id, "file": BinaryBytes(content), "filename": filename})

    def test_preview_and_import(self):
        wiz = self._wizard(CSV.encode("utf-8"))
        wiz.action_preview()
        rows = {l.sample_name: l for l in wiz.line_ids}
        self.assertEqual(len(wiz.line_ids), 4, "empty rows are skipped")
        self.assertEqual((wiz.ok_count, wiz.error_count), (2, 2))
        self.assertEqual(rows["L-1001"].bed_id, self.beds[0])
        self.assertFalse(rows["L-1002"].bed_id, "no bed column value -> field-level sample")
        self.assertEqual(rows["L-1002"].below_text, "P2O5 (CAL)")
        self.assertIn("099", rows["L-1003"].message)
        self.assertIn("31.02.2027", rows["L-1004"].message)
        self.assertIn("abc", rows["L-1004"].message)

        action = wiz.action_import()
        samples = self.env["farm.soil.sample"].browse(action["domain"][0][2])
        self.assertEqual(sorted(samples.mapped("name")), ["L-1001", "L-1002"])
        s1 = samples.filtered(lambda s: s.name == "L-1001")
        self.assertEqual((s1.field_id, s1.bed_id, s1.sample_date, s1.depth_cm, s1.state),
                         (self.field, self.beds[0], date(2027, 3, 12), "0-30", "draft"))
        values = {r.analyte: (r.value, r.unit) for r in s1.result_ids}
        self.assertEqual(values["ph"], (6.4, "none"))
        self.assertEqual(values["p2o5"], (18.5, "mg_100g"))
        self.assertAlmostEqual(values["mgo"][0], 6.0 * 1.6582, places=3)       # Mg -> MgO
        self.assertEqual(values["nmin"], (45.0, "kg_ha"))
        self.assertEqual(s1.value_of("humus"), (2.1, "pct"))
        self.assertTrue(s1.report_attachment_ids, "the lab file is kept with the sample")
        self.assertEqual(s1.report_attachment_ids, samples.filtered(lambda s: s.name == "L-1002").report_attachment_ids)
        s2 = samples.filtered(lambda s: s.name == "L-1002")
        self.assertIn("P2O5 (CAL)", s2.note)
        self.assertEqual(len(s2.result_ids), 4, "empty cells give no result")

        # second import of the same file: nothing new
        again = self._wizard(CSV.encode("utf-8"))
        again.action_preview()
        self.assertEqual(set(again.line_ids.mapped("status")), {"exists", "error"})
        with self.assertRaises(UserError):
            again.action_import()

    def test_excel_and_windows_csv(self):
        import openpyxl  # noqa: PLC0415
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.append(["Probe-Nr.", "Schlag-Nr.", "Beet", "Probenahme", "Tiefe (cm)", "pH", "P2O5 (CAL) mg/100g",
                      "K2O (CAL) mg/100g", "Mg mg/100g", "Humus %", "Nmin kg N/ha"])
        sheet.append(["X-1", 16, 2, date(2027, 4, 1), "0-60", 6.8, 20, 15, 7, 1.8, 60])
        buf = io.BytesIO()
        book.save(buf)
        wiz = self._wizard(buf.getvalue(), "lab.xlsx")
        wiz.action_preview()
        line = wiz.line_ids
        self.assertEqual((line.status, line.field_id, line.bed_id, line.sample_date),
                         ("ok", self.field, self.beds[1], date(2027, 4, 1)))
        self.profile.write({"encoding": "cp1252"})
        wiz2 = self._wizard(CSV.replace("﻿", "").encode("cp1252"))
        wiz2.action_preview()
        self.assertEqual(wiz2.ok_count, 2)

    def test_missing_columns_and_profile_rules(self):
        wiz = self._wizard("Probe;Schlag\r\n1;016\r\n".encode("utf-8"))
        with self.assertRaises(UserError):
            wiz.action_preview()
        with self.assertRaises(ValidationError):
            self.profile.line_ids[:1].unit = "pct"                # pH must not have a unit

    def test_template(self):
        wiz = self.env["farm.soil.import"].create({"profile_id": self.profile.id, "file": BinaryBytes(b"x")})
        wiz.action_template()
        head = bytes(wiz.file).decode("utf-8-sig").splitlines()[0]
        self.assertTrue(head.startswith("Probe-Nr.;Schlag-Nr.;Beet;Probenahme;Tiefe (cm);pH;"))
