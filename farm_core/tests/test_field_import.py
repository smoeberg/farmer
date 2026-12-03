"""Import of fields from the area aid application (CSV, shapefile, GeoJSON)."""
import io
import json
import struct
import zipfile

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import BinaryBytes

from odoo.addons.farm_core.wizard import geo_files

from .common import FarmCase

UTM = ('PROJCS["ETRS_1989_UTM_Zone_32N",GEOGCS["GCS_ETRS_1989",DATUM["D_ETRS_1989",'
       'SPHEROID["GRS_1980",6378137.0,298.257222101]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
       'PROJECTION["Transverse_Mercator"],UNIT["Meter",1.0]]')


def square(x0, y0, side, clockwise=True):
    pts = [(x0, y0), (x0, y0 + side), (x0 + side, y0 + side), (x0 + side, y0)]
    return pts if clockwise else pts[::-1]


def make_shp(shapes):
    """Polygon shapefile (type 5); ``shapes`` is a list of ring lists."""
    records = b""
    for i, rings in enumerate(shapes, start=1):
        points = [p for ring in rings for p in ring + [ring[0]]]
        parts, n = [], 0
        for ring in rings:
            parts.append(n)
            n += len(ring) + 1
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        content = struct.pack("<i4d2i", 5, min(xs), min(ys), max(xs), max(ys), len(parts), len(points))
        content += struct.pack("<%di" % len(parts), *parts)
        content += b"".join(struct.pack("<2d", *p) for p in points)
        records += struct.pack(">2i", i, len(content) // 2) + content
    header = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(records)) // 2) + struct.pack("<2i", 1000, 5)
    header += struct.pack("<8d", 0, 0, 0, 0, 0, 0, 0, 0)
    return header + records


def make_dbf(fields, rows, codec="cp1252"):
    """fields: (name, type, length, decimals)."""
    record_len = 1 + sum(f[2] for f in fields)
    header_len = 32 + 32 * len(fields) + 1
    out = struct.pack("<BBBBIHH", 3, 126, 1, 1, len(rows), header_len, record_len) + b"\x00" * 17 + b"\x57" + b"\x00" * 2
    for name, kind, length, dec in fields:
        out += name.encode().ljust(11, b"\x00") + kind.encode() + b"\x00" * 4 + bytes([length, dec]) + b"\x00" * 14
    out += b"\x0d"
    for row in rows:
        out += b" "
        for (name, kind, length, dec), value in zip(fields, row):
            text = ("%.*f" % (dec, value) if kind == "N" and dec else str(value)).encode(codec)
            out += text.rjust(length) if kind == "N" else text.ljust(length)
    return out + b"\x1a"


@tagged("post_install", "-at_install", "farm")
class TestFieldImport(FarmCase):

    def _wizard(self, data, filename, **vals):
        return self.env["farm.field.import"].create(dict({"file": BinaryBytes(data), "filename": filename}, **vals))

    def test_geometry_area(self):
        outer, hole = square(500000, 5800000, 200), square(500050, 5800050, 100, clockwise=False)
        self.assertAlmostEqual(geo_files.area_ha([outer, hole], UTM)[0], 3.0)        # 4 ha - 1 ha
        geo = json.loads(geo_files.to_geojson([outer, hole]))
        self.assertEqual((geo["type"], len(geo["coordinates"]), len(geo["coordinates"][0])), ("MultiPolygon", 1, 2))
        # lon/lat: about 100 m x 100 m near 52 deg N
        lon = [(10.0, 52.0), (10.0, 52.0008993), (10.0014607, 52.0008993), (10.0014607, 52.0)]
        area, approx = geo_files.area_ha([lon], "")
        self.assertTrue(approx)
        self.assertAlmostEqual(area, 1.0, delta=0.01)

    def test_csv_flaechenverzeichnis(self):
        """German headings, title row, decimal comma, a Schlag in two Feldblöcke,
        matching 16 -> 016, unchanged fields and fields not in the file."""
        csv_text = ("Flächenverzeichnis 2027;;;;\n"
                    "Schlag-Nr.;Schlagbezeichnung;FLIK;Fläche (ha);NC;Nutzung\n"
                    "16;Am Graben;DENILI0512345678;1,9000;620;Gemüse\n"
                    "16;Am Graben;DENILI0512345679;0,8000;620;Gemüse\n"
                    "002;Am Wald;DENILI0587654321;7,2640;;\n"
                    "031;Hinterm Hof;DENILI05ABCDEF12;3,1500;620;Gemüse\n")
        wiz = self._wizard(csv_text.encode("cp1252"), "fv.csv")
        wiz.action_preview()
        self.assertEqual((wiz.col_number, wiz.col_flik, wiz.col_area, wiz.col_use_code),
                         ("Schlag-Nr.", "FLIK", "Fläche (ha)", "NC"))
        lines = {l.field_number: l for l in wiz.line_ids}
        self.assertEqual(lines["16"].field_id, self.field)
        self.assertEqual(lines["16"].action, "update")
        self.assertAlmostEqual(lines["16"].area_ha, 2.7)
        self.assertEqual(lines["16"].flik, "DENILI0512345678, DENILI0512345679")
        self.assertEqual(lines["002"].field_id, self.field2)
        self.assertEqual(lines["002"].action, "update")             # FLIK is new, area unchanged
        self.assertEqual(lines["031"].action, "create")
        wiz.action_import()
        self.assertAlmostEqual(self.field.area_ha, 2.7)
        self.assertEqual(self.field.land_use_code, "620")
        new = self.env["farm.field"].search([("field_number", "=", "031")])
        self.assertEqual((new.name, new.area_ha, new.flik), ("Hinterm Hof", 3.15, "DENILI05ABCDEF12"))
        self.assertAlmostEqual(new.bed_ids.area_ha, 3.15)
        again = self._wizard(csv_text.encode("cp1252"), "fv.csv")
        again.action_preview()
        self.assertEqual(set(again.line_ids.mapped("action")), {"unchanged"})
        with self.assertRaises(UserError):
            again.action_import()

    def test_shapefile_zip(self):
        dbf = make_dbf([("SCHLAGNR", "C", 10, 0), ("BEZ", "C", 30, 0), ("FLIK", "C", 16, 0),
                        ("FLAECHE", "N", 12, 4), ("NC", "N", 4, 0)],
                       [("016", "Am Graben", "DENILI0512345678", 2.684, 620),
                        ("040", "Große Wiese", "DENILI0599999999", 0.0, 460)])
        shp = make_shp([[square(500000, 5800000, 100)],
                        [square(501000, 5800000, 200), square(501050, 5800050, 100, clockwise=False)]])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Schlaege_2027.shp", shp)
            z.writestr("Schlaege_2027.dbf", dbf)
            z.writestr("Schlaege_2027.prj", UTM)
            z.writestr("Schlaege_2027.cpg", "1252")
        wiz = self._wizard(buf.getvalue(), "Schlaege_2027.zip")
        wiz.action_preview()
        self.assertEqual(wiz.file_kind, "shapefile")
        lines = {l.field_number: l for l in wiz.line_ids}
        self.assertEqual(lines["016"].action, "update")                # FLIK and outline are new
        self.assertAlmostEqual(lines["016"].area_ha, 2.684)            # area column wins
        self.assertIn("1.0000", lines["016"].message)                  # outline differs: noted
        self.assertEqual(lines["040"].name, "Große Wiese")
        self.assertAlmostEqual(lines["040"].area_ha, 3.0)              # 0 in the column -> outline
        wiz.action_import()
        new = self.env["farm.field"].search([("field_number", "=", "040")])
        self.assertEqual(new.geometry_crs, "ETRS_1989_UTM_Zone_32N")
        self.assertEqual(json.loads(new.geometry)["type"], "MultiPolygon")
        self.assertAlmostEqual(self.field.geometry_area_ha, 1.0)

    def test_geojson_and_m2(self):
        doc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"schlagnummer": "5", "name": "Koppel", "flaeche_m2": 12500},
             "geometry": {"type": "Polygon", "coordinates": [[[10.0, 52.0], [10.0014607, 52.0],
                                                              [10.0014607, 52.0008993], [10.0, 52.0008993],
                                                              [10.0, 52.0]]]}}]}
        wiz = self._wizard(json.dumps(doc).encode(), "flaechen.geojson")
        wiz.action_preview()
        line = wiz.line_ids
        self.assertEqual((line.field_number, line.action), ("5", "create"))
        self.assertAlmostEqual(line.area_ha, 1.25)
        self.assertAlmostEqual(line.geometry_area_ha, 1.0, delta=0.01)

    def test_rejects_invalid_geojson_polygons(self):
        def document(ring, geometry_type="Polygon"):
            return {"type": "FeatureCollection", "features": [{
                "type": "Feature", "properties": {"schlagnummer": "9"},
                "geometry": {"type": geometry_type, "coordinates": [ring]},
            }]}

        valid = [[10.0, 52.0], [10.001, 52.0], [10.001, 52.001], [10.0, 52.0]]
        self.assertEqual(len(geo_files.read_geojson(json.dumps(document(valid)).encode())), 1)
        duplicate = [[10.0, 52.0], [10.0, 52.0], [10.001, 52.0], [10.0, 52.0]]
        with self.assertRaises(geo_files.GeoFileError):
            geo_files.read_geojson(json.dumps(document(duplicate)).encode())
        non_finite = [[10.0, 52.0], [float("nan"), 52.0], [10.001, 52.001], [10.0, 52.0]]
        with self.assertRaises(geo_files.GeoFileError):
            geo_files.read_geojson(json.dumps(document(non_finite)).encode())
        with self.assertRaises(geo_files.GeoFileError):
            geo_files.read_geojson(json.dumps(document(valid, "Point")).encode())

    def test_rejects_truncated_shapefile(self):
        shp = make_shp([[square(500000, 5800000, 100)]])
        with self.assertRaises(geo_files.GeoFileError):
            geo_files._read_shp(shp[:-12])

    def test_errors(self):
        with self.assertRaises(UserError):
            self._wizard(b"Kultur;Menge\nMoehre;3\n", "x.csv").action_preview()
        wiz = self._wizard("Schlag-Nr.;Fläche\n7;viel\n".encode(), "x.csv")
        wiz.action_preview()
        self.assertEqual(wiz.line_ids.action, "error")
        with self.assertRaises(UserError):
            self._wizard(b"PK\x03\x04broken", "x.zip").action_preview()
