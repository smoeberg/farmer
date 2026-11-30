"""Import of fields (Schläge) from the area aid application (Agrarantrag).

Accepts the Flächenverzeichnis as CSV/Excel, a zipped shapefile, a bare .dbf or
GeoJSON from the Land portals (ANDI, iBALIS, ELAN, profil inet, FIONA ...).
Columns are recognised by their usual German headings and can be corrected
before importing. Rows with the same field number (a Schlag across several
Feldblöcke) are merged. Existing fields are matched by field number, then name;
they are updated, never deleted."""
import csv
import io
import re
import unicodedata

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import geo_files

# normalised heading -> role; first match wins, so the more specific names come first
COLUMN_ALIASES = {
    "number": ["schlagnr", "schlagnummer", "schlagnrbetrieb", "snr", "schlag", "schlagid", "slnr", "nr"],
    "part": ["teilschlag", "teilschlagnr", "tsnr", "teilflaeche", "teil"],
    "name": ["schlagbezeichnung", "schlagname", "bezeichnung", "name", "schlagbez", "lagebezeichnung",
             "bez"],
    "flik": ["flik", "feldblock", "feldblockid", "feldblockident", "fbi", "fbid", "flek", "flikschlag",
             "referenzparzelle", "fb"],
    "area": ["flaecheha", "groesseha", "schlagflaeche", "nettoflaeche", "beantragteflaeche", "flaeche",
             "groesse", "areaha", "area", "ha", "flaecheqm", "flaechem2", "flaechea", "flaechear"],
    "use_code": ["nutzungscode", "nc", "nutzcode", "kulturcode", "code", "nutzungnc", "kc"],
    "use_name": ["nutzung", "kultur", "kulturart", "fruchtart", "nutzungsart", "hauptkultur"],
}


def _norm(text):
    text = unicodedata.normalize("NFC", str(text or "").lower())
    text = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("m²", "m2")
    return re.sub(r"[^a-z0-9]", "", text)


def detect_columns(headers):
    found = {}
    norm = {h: _norm(h) for h in headers}
    for role, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            match = next((h for h in headers if norm[h] == alias and h not in found.values()), None)
            if match:
                found[role] = match
                break
    return found


def area_factor(heading):
    """Factor to hectares from the heading's unit; None if it gives none."""
    n = _norm(heading)
    if n.endswith(("m2", "qm")) or "inm2" in n or "inqm" in n:
        return 0.0001
    if n.endswith("ha") or "inha" in n:
        return 1.0
    if n.endswith(("ar", "flaechea")) or "inar" in n:
        return 0.01
    return None


class FarmField(models.Model):
    _inherit = "farm.field"

    flik = fields.Char("FLIK", help="Feldblock identifier(s) from the area aid application.")
    land_use_code = fields.Char("Use code (NC)", help="Nutzungscode of the area aid application.")
    land_use_name = fields.Char("Use (application)")
    geometry = fields.Text("Geometry (GeoJSON)", readonly=True,
                           help="Outline from the imported shapefile/GeoJSON in the coordinate system of the file.")
    geometry_crs = fields.Char("Coordinate system", readonly=True)
    geometry_area_ha = fields.Float("Area of outline (ha)", digits=(16, 4), readonly=True)
    import_source = fields.Char("Imported from", readonly=True)


class FarmFieldImport(models.TransientModel):
    _name = "farm.field.import"
    _description = "Import fields from the area aid application"

    file = fields.Binary(required=True, attachment=False)
    filename = fields.Char()
    state = fields.Selection([("upload", "Upload"), ("preview", "Preview"), ("done", "Done")], default="upload")
    warehouse_id = fields.Many2one(
        "stock.warehouse", required=True,
        default=lambda self: self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1),
        help="Warehouse of new fields.")
    update_area = fields.Boolean("Update the area of existing fields", default=True)
    area_from_outline = fields.Boolean(
        "Area from the outline", help="Use the area computed from the polygon even if the file has an area column.")
    create_bed = fields.Boolean("Create one bed per new field", default=True,
                                help="A bed covering the whole field, so it can be used at once.")
    col_number = fields.Char("Column field number")
    col_part = fields.Char("Column part field")
    col_name = fields.Char("Column name")
    col_flik = fields.Char("Column FLIK")
    col_area = fields.Char("Column area")
    col_use_code = fields.Char("Column use code")
    col_use_name = fields.Char("Column use")
    area_unit = fields.Selection([("auto", "From heading / automatic"), ("ha", "ha"), ("a", "a (ar)"),
                                  ("m2", "m²")], default="auto", required=True)
    headers = fields.Char("Columns in the file", readonly=True)
    file_kind = fields.Char("File type", readonly=True)
    line_ids = fields.One2many("farm.field.import.line", "wizard_id", "Fields")
    missing_text = fields.Text("Fields not in the file", readonly=True)
    count_create = fields.Integer(compute="_compute_counts")
    count_update = fields.Integer(compute="_compute_counts")
    count_error = fields.Integer(compute="_compute_counts")

    @api.depends("line_ids.action")
    def _compute_counts(self):
        for rec in self:
            rec.count_create = len(rec.line_ids.filtered(lambda l: l.action == "create"))
            rec.count_update = len(rec.line_ids.filtered(lambda l: l.action == "update"))
            rec.count_error = len(rec.line_ids.filtered(lambda l: l.action == "error"))

    # ------------------------------------------------------------------ reading
    def _features(self):
        self.ensure_one()
        data = bytes(self.file or b"")
        if not data:
            raise UserError(_("Choose a file."))
        name = (self.filename or "").lower()
        try:
            if data[:2] == b"PK" and not name.endswith(".xlsx"):
                return "shapefile", geo_files.read_shapefile_zip(data)
            if name.endswith(".dbf"):
                return "dbf", geo_files.read_dbf(data)
            if name.endswith((".geojson", ".json")) or data.lstrip()[:1] == b"{":
                return "geojson", geo_files.read_geojson(data)
        except geo_files.GeoFileError as exc:
            raise UserError(_("The file cannot be read: %s", exc)) from exc
        if name.endswith(".shp"):
            raise UserError(_("A .shp file alone has no attributes. Upload the shapefile as ZIP "
                              "(.shp, .dbf, .shx, .prj)."))
        return "table", self._read_table(data)

    def _read_table(self, data):
        if data[:2] == b"PK":
            try:
                import openpyxl  # noqa: PLC0415
            except ImportError as exc:
                raise UserError(_("Excel files need the Python package openpyxl.")) from exc
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            raw = [list(r) for r in book.worksheets[0].iter_rows(values_only=True)]
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", "replace")
            head = "\n".join(text.splitlines()[:20])
            delimiter = max((";", "\t", ","), key=head.count)
            raw = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        # header row: the first row in which a field number or FLIK column is recognised
        start = next((i for i, r in enumerate(raw[:20])
                      if {"number", "flik"} & set(detect_columns([str(c or "").strip() for c in r]))), 0)
        raw = raw[start:]
        if not raw:
            raise UserError(_("The file is empty."))
        headers = [str(h).strip() if h is not None else "" for h in raw[0]]
        out = []
        for number, values in enumerate(raw[1:], start=start + 2):
            if not any(v not in (None, "") and str(v).strip() for v in values):
                continue
            props = {h: values[i] if i < len(values) else None for i, h in enumerate(headers) if h}
            out.append(geo_files.Feature(number, props, [], ""))
        return out

    @staticmethod
    def _text(raw):
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
        return str(raw).strip() if raw not in (None, "") else ""

    @staticmethod
    def _float(raw):
        if raw in (None, ""):
            return None
        if isinstance(raw, (int, float)):
            return float(raw)
        text = str(raw).strip().replace(" ", "").replace(" ", "")
        if "," in text and "." in text:
            text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") \
                else text.replace(",", "")
        else:
            text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError:
            return None

    def _area_factor(self):
        if self.area_unit != "auto":
            return {"ha": 1.0, "a": 0.01, "m2": 0.0001}[self.area_unit]
        return area_factor(self.col_area or "")

    @staticmethod
    def _number_key(number):
        return number.lstrip("0") or number if number.isdigit() else number.lower()

    # ------------------------------------------------------------------ preview
    def action_preview(self):
        self.ensure_one()
        kind, features = self._features()
        headers = []
        for feat in features:
            headers += [h for h in feat.properties if h not in headers]
        cols = {"number": self.col_number, "part": self.col_part, "name": self.col_name, "flik": self.col_flik,
                "area": self.col_area, "use_code": self.col_use_code, "use_name": self.col_use_name}
        if not any(cols.values()):
            cols.update(detect_columns(headers))
            self.write({"col_" + k: v or False for k, v in cols.items()})
        unknown = [v for v in cols.values() if v and v not in headers]
        if unknown:
            raise UserError(_("Columns not in the file: %(c)s.\nFound: %(f)s",
                              c=", ".join(unknown), f=", ".join(headers)))
        if not (cols["number"] or cols["name"]):
            raise UserError(_("No column for the field number or name found. Enter it below.\nFound: %s",
                              ", ".join(headers)))
        factor = self._area_factor()

        # one entry per field number; several rows (Feldblöcke) are added up
        merged, order, errors = {}, [], []
        for feat in features:
            p = feat.properties
            number = self._text(p.get(cols["number"])) if cols["number"] else ""
            part = self._text(p.get(cols["part"])) if cols["part"] else ""
            name = self._text(p.get(cols["name"])) if cols["name"] else ""
            if part:
                number = "%s-%s" % (number, part) if number else part
            key = number or name
            if not key:
                errors.append({"row_number": feat.row, "action": "error",
                               "message": _("no field number or name")})
                continue
            area = self._float(p.get(cols["area"])) if cols["area"] else None
            if cols["area"] and area is None and p.get(cols["area"]) not in (None, ""):
                errors.append({"row_number": feat.row, "action": "error", "field_number": number, "name": name,
                               "message": _("area '%s' is not a number", p.get(cols["area"]))})
                continue
            outline, approx = geo_files.area_ha(feat.rings, feat.crs)
            entry = merged.get(key)
            if not entry:
                entry = merged[key] = {"row_number": feat.row, "rows": [], "field_number": number, "name": name,
                                       "fliks": [], "area_raw": None, "outline_ha": 0.0, "approx": False,
                                       "use_code": "", "use_name": "", "rings": [], "crs": feat.crs}
                order.append(key)
            entry["rows"].append(str(feat.row))
            flik = self._text(p.get(cols["flik"])) if cols["flik"] else ""
            if flik and flik not in entry["fliks"]:
                entry["fliks"].append(flik)
            if area is not None:
                entry["area_raw"] = (entry["area_raw"] or 0.0) + area
            entry["outline_ha"] += outline
            entry["approx"] = entry["approx"] or approx
            entry["rings"] += feat.rings
            entry["name"] = entry["name"] or name
            for k in ("use_code", "use_name"):
                value = self._text(p.get(cols[k])) if cols[k] else ""
                if value and value not in entry[k].split(", "):
                    entry[k] = ", ".join(filter(None, [entry[k], value]))

        Field = self.env["farm.field"]
        existing = Field.search([("company_id", "in", [self.warehouse_id.company_id.id, False])])
        by_number = {self._number_key(f.field_number): f for f in existing if f.field_number}
        by_name = {(f.name or "").strip().lower(): f for f in existing}
        lines, matched = [], Field
        for key in order:
            e = merged[key]
            notes = []
            if len(e["rows"]) > 1:
                notes.append(_("rows %s merged", ", ".join(e["rows"])))
            unit = factor
            area = None
            if e["area_raw"] is not None:
                if unit is None:          # no unit in the heading: hectares, unless clearly m²
                    unit = 0.0001 if e["area_raw"] > 500 else 1.0
                    if unit != 1.0:
                        notes.append(_("area read as m²"))
                area = e["area_raw"] * unit
            if (not area or self.area_from_outline) and e["outline_ha"]:
                area = e["outline_ha"]
                notes.append(_("area from the outline") + (_(" (approximate, lon/lat)") if e["approx"] else ""))
            elif area is not None and e["outline_ha"] and abs(area - e["outline_ha"]) > max(0.01, 0.02 * area):
                notes.append(_("outline gives %.4f ha", e["outline_ha"]))
            for flik in e["fliks"]:
                if not re.fullmatch(r"DE[A-Z]{2}[A-Z0-9]{12}", flik.replace(" ", "").upper()):
                    notes.append(_("FLIK %s does not look like DExx + 12 characters", flik))
            field = (by_number.get(self._number_key(e["field_number"])) if e["field_number"] else None) \
                or by_name.get((e["name"] or "").lower()) or Field
            vals = {
                "row_number": e["row_number"], "field_number": e["field_number"],
                "name": e["name"] or e["field_number"], "flik": ", ".join(e["fliks"]),
                "area_ha": area or 0.0, "geometry_area_ha": e["outline_ha"],
                "use_code": e["use_code"], "use_name": e["use_name"],
                "geometry": geo_files.to_geojson(e["rings"]) if e["rings"] else False,
                "crs": self._crs_name(e["crs"]) if e["rings"] else False,
                "field_id": field.id,
            }
            if not area:
                notes.append(_("no area"))
            if field:
                if field in matched:
                    vals.update(action="error")
                    notes.append(_("%s matched twice", field.display_name))
                else:
                    matched |= field
                    changes = self._changes(field, vals)
                    vals["action"] = "update" if changes else "unchanged"
                    if changes:
                        notes.insert(0, _("changes: %s", ", ".join(changes)))
                    if "area" in changes and field.bed_area_ha > (vals["area_ha"] or 0) + 1e-6:
                        notes.append(_("beds cover %.4f ha, more than the new area", field.bed_area_ha))
            else:
                vals["action"] = "create" if area else "error"
            vals["message"] = "; ".join(notes) or False
            lines.append((0, 0, vals))
        lines += [(0, 0, e) for e in errors]
        missing = existing - matched
        self.line_ids.unlink()
        self.write({
            "line_ids": lines, "state": "preview", "file_kind": kind, "headers": ", ".join(headers),
            "missing_text": "\n".join(f.display_name for f in missing) or False,
        })
        return self._reopen()

    @staticmethod
    def _crs_name(crs):
        m = re.match(r'\s*\w+\["([^"]+)"', crs or "")
        return m.group(1) if m else (crs or "")[:60]

    def _changes(self, field, vals):
        out = []
        if self.update_area and vals["area_ha"] and abs(field.area_ha - vals["area_ha"]) > 1e-4:
            out.append(_("area %(a).4f -> %(b).4f ha", a=field.area_ha, b=vals["area_ha"]))
        for fname, label in (("flik", _("FLIK")), ("land_use_code", _("use code")), ("land_use_name", _("use"))):
            new = vals[{"land_use_code": "use_code", "land_use_name": "use_name"}.get(fname, fname)]
            if new and new != (field[fname] or ""):
                out.append(label)
        if vals["geometry"] and vals["geometry"] != field.geometry:
            out.append(_("outline"))
        if vals["field_number"] and not field.field_number:
            out.append(_("field number"))
        return out

    # ------------------------------------------------------------------ import
    def action_import(self):
        self.ensure_one()
        if self.state != "preview":
            self.action_preview()
        todo = self.line_ids.filtered(lambda l: l.action in ("create", "update") and l.include)
        if not todo:
            raise UserError(_("Nothing to import."))
        source = _("%(f)s, %(d)s", f=self.filename or "-", d=fields.Date.context_today(self))
        Field = self.env["farm.field"]
        created = Field
        for line in todo:
            vals = {"flik": line.flik or False, "land_use_code": line.use_code or False,
                    "land_use_name": line.use_name or False, "import_source": source}
            if line.geometry:
                vals.update(geometry=line.geometry, geometry_crs=line.crs or False,
                            geometry_area_ha=line.geometry_area_ha)
            if line.action == "create":
                vals.update(name=line.name, field_number=line.field_number or False, area_ha=line.area_ha,
                            warehouse_id=self.warehouse_id.id)
                field = Field.create(vals)
                created |= field
                if self.create_bed:
                    self.env["farm.bed"].create({"field_id": field.id, "name": field.name, "bed_number": "1",
                                                 "area_ha": field.area_ha})
            else:
                field = line.field_id
                if self.update_area and line.area_ha:
                    vals["area_ha"] = line.area_ha
                if line.field_number and not field.field_number:
                    vals["field_number"] = line.field_number
                field.write({k: v for k, v in vals.items() if v or k == "area_ha"})
            line.write({"field_id": field.id, "action": "done"})
        self.state = "done"
        return {
            "type": "ir.actions.act_window", "res_model": "farm.field", "name": _("Imported fields"),
            "view_mode": "list,form", "domain": [("id", "in", todo.mapped("field_id").ids)],
        }

    def _reopen(self):
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
                "view_mode": "form", "target": "new", "name": _("Import fields (Agrarantrag)")}


class FarmFieldImportLine(models.TransientModel):
    _name = "farm.field.import.line"
    _description = "Import fields: row"
    _order = "row_number"

    wizard_id = fields.Many2one("farm.field.import", required=True, ondelete="cascade")
    include = fields.Boolean(default=True)
    row_number = fields.Integer("Row")
    action = fields.Selection([("create", "New"), ("update", "Update"), ("unchanged", "Unchanged"),
                               ("error", "Error"), ("done", "Imported")], required=True)
    field_id = fields.Many2one("farm.field", "Existing field")
    field_number = fields.Char("Field no.")
    name = fields.Char()
    flik = fields.Char("FLIK")
    area_ha = fields.Float("Area (ha)", digits=(16, 4))
    geometry_area_ha = fields.Float("Outline (ha)", digits=(16, 4))
    use_code = fields.Char("Use code")
    use_name = fields.Char("Use")
    geometry = fields.Text()
    crs = fields.Char()
    message = fields.Char()
