"""Import of soil analysis results from the laboratory's CSV or Excel file.

Each laboratory gets a profile once: which column holds the sample ID, field,
bed, date and depth, and which column is which analyte in which unit (with an
optional conversion factor, e.g. P -> P2O5). The import shows a preview per row
and creates draft soil samples; approval stays a manual step."""
import csv
import io
import re
from datetime import date, datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes

from odoo.exceptions import ValidationError

from ..models.farm_soil import ANALYTES, UNITLESS_ANALYTES, UNITS


class FarmSoilLabProfile(models.Model):
    _name = "farm.soil.lab.profile"
    _description = "Laboratory import profile"
    _order = "name"

    name = fields.Char(required=True)
    laboratory_id = fields.Many2one("res.partner", "Laboratory")
    active = fields.Boolean(default=True)
    delimiter = fields.Selection([(";", "Semicolon ;"), (",", "Comma ,"), ("\t", "Tab")], default=";",
                                 required=True)
    decimal = fields.Selection([(",", "Comma 1,5"), (".", "Point 1.5")], default=",", required=True)
    encoding = fields.Selection([("utf-8-sig", "UTF-8"), ("cp1252", "Windows-1252 (Excel)")],
                                default="utf-8-sig", required=True)
    header_row = fields.Integer("Header row", default=1, help="Row number of the column headings (1 = first row).")
    date_format = fields.Char(default="%d.%m.%Y", help="Python date format of the date column, e.g. %d.%m.%Y.")
    col_sample = fields.Char("Column sample ID", required=True)
    col_field = fields.Char("Column field number", required=True,
                            help="Matched against the field number, then the field name.")
    col_bed = fields.Char("Column bed", help="Optional. Matched against the bed number or name within the field.")
    col_date = fields.Char("Column sampling date", required=True)
    col_depth = fields.Char("Column depth")
    line_ids = fields.One2many("farm.soil.lab.profile.line", "profile_id", "Result columns", copy=True)


class FarmSoilLabProfileLine(models.Model):
    _name = "farm.soil.lab.profile.line"
    _description = "Laboratory import profile: result column"
    _order = "profile_id, sequence, id"

    profile_id = fields.Many2one("farm.soil.lab.profile", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    column = fields.Char("Column heading", required=True)
    analyte = fields.Selection(ANALYTES, required=True)
    unit = fields.Selection(UNITS, required=True)
    factor = fields.Float(default=1.0, digits=(16, 4),
                          help="Multiply the lab value, e.g. 2.2914 to convert P to P2O5 or 1.2046 for K to K2O.")
    lab_label = fields.Char("Designation", help="Stored on the result, e.g. P2O5 (CAL). Default: the heading.")
    method = fields.Char()

    @api.constrains("analyte", "unit")
    def _check_unit(self):
        for rec in self:
            if (rec.analyte in UNITLESS_ANALYTES) != (rec.unit == "none"):
                raise ValidationError(_("%(c)s: pH has no unit; all other analytes need one.", c=rec.column))


class FarmSoilImport(models.TransientModel):
    _name = "farm.soil.import"
    _description = "Import soil analysis results"

    profile_id = fields.Many2one("farm.soil.lab.profile", required=True)
    file = fields.Binary(required=True, attachment=False)
    filename = fields.Char()
    state = fields.Selection([("upload", "Upload"), ("preview", "Preview"), ("done", "Done")], default="upload")
    line_ids = fields.One2many("farm.soil.import.line", "wizard_id", "Rows")
    ok_count = fields.Integer(compute="_compute_counts")
    error_count = fields.Integer(compute="_compute_counts")
    sample_ids = fields.Many2many("farm.soil.sample", string="Created samples")

    @api.depends("line_ids.status")
    def _compute_counts(self):
        for rec in self:
            rec.ok_count = len(rec.line_ids.filtered(lambda l: l.status == "ok"))
            rec.error_count = len(rec.line_ids.filtered(lambda l: l.status == "error"))

    # ------------------------------------------------------------------ reading
    def _rows(self):
        """Rows as dicts heading -> raw value (str, number or date)."""
        self.ensure_one()
        data = bytes(self.file or b"")
        if not data:
            raise UserError(_("Choose a file."))
        profile = self.profile_id
        skip = max(profile.header_row, 1) - 1
        if data[:2] == b"PK" or (self.filename or "").lower().endswith(".xlsx"):
            try:
                import openpyxl  # noqa: PLC0415 - optional, part of Odoo's requirements
            except ImportError as exc:
                raise UserError(_("Excel files need the Python package openpyxl.")) from exc
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            raw = [list(r) for r in book.worksheets[0].iter_rows(values_only=True)]
        else:
            try:
                text = data.decode(profile.encoding)
            except UnicodeDecodeError as exc:
                raise UserError(_("The file is not %s encoded. Change the encoding in the lab profile.",
                                  profile.encoding)) from exc
            raw = list(csv.reader(io.StringIO(text), delimiter=profile.delimiter))
        raw = raw[skip:]
        if not raw:
            raise UserError(_("The file has no header row."))
        headers = [str(h).strip() if h is not None else "" for h in raw[0]]
        rows = []
        for number, values in enumerate(raw[1:], start=skip + 2):
            if not any(v not in (None, "") and str(v).strip() for v in values):
                continue
            rows.append((number, {h: values[i] if i < len(values) else None for i, h in enumerate(headers) if h}))
        return headers, rows

    def _number(self, raw):
        """(value, below_limit) or (None, False). Accepts '1,5', '1.5', '<0,5', numbers."""
        if raw in (None, ""):
            return None, False
        if isinstance(raw, (int, float)):
            return float(raw), False
        text = str(raw).strip()
        below = text.startswith("<")
        text = text.lstrip("<>~ ").replace(" ", "")
        if self.profile_id.decimal == ",":
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
        if not re.fullmatch(r"-?\d+(\.\d+)?", text):
            return None, False
        return float(text), below

    @staticmethod
    def _key(raw):
        """Cell as text; whole numbers from Excel (16.0) become '16'."""
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
        return str(raw).strip() if raw not in (None, "") else ""

    def _date(self, raw):
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        text = str(raw or "").strip()
        for fmt in (self.profile_id.date_format or "%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None

    # ------------------------------------------------------------------ preview
    def action_preview(self):
        self.ensure_one()
        profile = self.profile_id
        headers, rows = self._rows()
        needed = [profile.col_sample, profile.col_field, profile.col_date] + profile.line_ids.mapped("column")
        missing = [h for h in needed if h and h not in headers]
        if missing:
            raise UserError(_("Columns missing in the file: %(m)s.\nFound: %(f)s",
                              m=", ".join(missing), f=", ".join(headers)))
        Field = self.env["farm.field"]
        Bed = self.env["farm.bed"]
        Sample = self.env["farm.soil.sample"]
        lines = []
        for number, row in rows:
            vals = {"row_number": number, "status": "ok", "message": False}
            problems = []
            name = str(row.get(profile.col_sample) or "").strip()
            if not name:
                problems.append(_("no sample ID"))
            field_key = self._key(row.get(profile.col_field))
            field = Field
            if field_key:
                field = Field.search([("field_number", "=", field_key)], limit=1) or \
                    Field.search([("name", "=ilike", field_key)], limit=1)
                if not field and field_key.isdigit():
                    # Excel drops leading zeros: 16 -> field number 016
                    field = Field.search([("field_number", "=like", "%" + field_key)]).filtered(
                        lambda f: (f.field_number or "").lstrip("0") == field_key.lstrip("0"))[:1]
            if not field:
                problems.append(_("field '%s' not found", field_key))
            bed = Bed
            if profile.col_bed and row.get(profile.col_bed) not in (None, "") and field:
                bed_key = self._key(row[profile.col_bed])
                bed = Bed.search([("field_id", "=", field.id), "|", ("bed_number", "=", bed_key),
                                  ("name", "=ilike", bed_key)], limit=1)
                if not bed:
                    problems.append(_("bed '%(b)s' not found in field %(f)s", b=bed_key, f=field.display_name))
            day = self._date(row.get(profile.col_date))
            if not day:
                problems.append(_("date '%s' not readable", row.get(profile.col_date)))
            results, below = [], []
            for col in profile.line_ids:
                value, is_below = self._number(row.get(col.column))
                if value is None:
                    if row.get(col.column) not in (None, ""):
                        problems.append(_("'%(c)s': '%(v)s' is not a number", c=col.column, v=row.get(col.column)))
                    continue
                results.append({"analyte": col.analyte, "unit": col.unit, "value": value * (col.factor or 1.0),
                                "lab_label": col.lab_label or col.column, "method": col.method,
                                "sequence": col.sequence})
                if is_below:
                    below.append(col.lab_label or col.column)
            if not results and not problems:
                problems.append(_("no result values"))
            if name and field and Sample.search_count([("name", "=", name), ("field_id", "=", field.id)]):
                vals.update(status="exists", message=_("sample already imported"))
            if problems:
                vals.update(status="error", message="; ".join(problems))
            depth = row.get(profile.col_depth) if profile.col_depth else None
            vals.update({
                "sample_name": name, "field_id": field.id, "bed_id": bed.id, "sample_date": day,
                "depth_cm": str(depth).strip() if depth not in (None, "") else False,
                "values_text": ", ".join("%s %g" % (r["lab_label"], r["value"]) for r in results),
                "below_text": ", ".join(below) or False,
                "payload": repr(results),
            })
            lines.append((0, 0, vals))
        self.line_ids.unlink()
        self.write({"line_ids": lines, "state": "preview"})
        return self._reopen()

    def action_import(self):
        self.ensure_one()
        if self.state != "preview":
            self.action_preview()
        import ast  # noqa: PLC0415
        ok = self.line_ids.filtered(lambda l: l.status == "ok")
        if not ok:
            raise UserError(_("There are no rows to import."))
        attachment = self.env["ir.attachment"]
        samples = self.env["farm.soil.sample"]
        for line in ok:
            results = ast.literal_eval(line.payload or "[]")
            note = _("Imported from %(f)s (row %(r)s).", f=self.filename or "-", r=line.row_number)
            if line.below_text:
                note += "\n" + _("Below the limit of quantification: %s", line.below_text)
            sample = samples.create({
                "name": line.sample_name, "field_id": line.field_id.id, "bed_id": line.bed_id.id,
                "sample_date": line.sample_date, "depth_cm": line.depth_cm,
                "laboratory_id": self.profile_id.laboratory_id.id,
                "result_ids": [(0, 0, r) for r in results],
                "note": note,
            })
            if not attachment:     # the lab's original file, kept with every imported sample
                attachment = attachment.create({
                    "name": self.filename or "laboratory-import", "raw": bytes(self.file),
                    "res_model": "farm.soil.sample", "res_id": sample.id})
            sample.report_attachment_ids = [(4, attachment.id)]
            samples |= sample
            line.status = "imported"
        self.write({"state": "done", "sample_ids": [(6, 0, samples.ids)]})
        return {
            "type": "ir.actions.act_window", "res_model": "farm.soil.sample", "name": _("Imported soil samples"),
            "view_mode": "list,form", "domain": [("id", "in", samples.ids)],
        }

    def _reopen(self):
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
                "view_mode": "form", "target": "new", "name": _("Import soil analysis")}

    def action_template(self):
        """Download an empty CSV with the headings of the profile."""
        self.ensure_one()
        p = self.profile_id
        heads = [h for h in (p.col_sample, p.col_field, p.col_bed, p.col_date, p.col_depth) if h]
        heads += p.line_ids.mapped("column")
        content = ("﻿" if p.encoding == "utf-8-sig" else "") + p.delimiter.join(heads) + "\r\n"
        self.write({"file": BinaryBytes(content.encode(p.encoding.replace("-sig", ""))),
                    "filename": "%s.csv" % re.sub(r"\W+", "_", p.name)})
        return {"type": "ir.actions.act_url", "target": "self",
                "url": "/web/content/farm.soil.import/%s/file/%s?download=true" % (self.id, self.filename)}


class FarmSoilImportLine(models.TransientModel):
    _name = "farm.soil.import.line"
    _description = "Import soil analysis results: row"
    _order = "row_number"

    wizard_id = fields.Many2one("farm.soil.import", required=True, ondelete="cascade")
    row_number = fields.Integer("Row")
    status = fields.Selection([("ok", "Ready"), ("exists", "Already imported"), ("error", "Error"),
                               ("imported", "Imported")], required=True)
    message = fields.Char()
    sample_name = fields.Char("Sample ID")
    field_id = fields.Many2one("farm.field")
    bed_id = fields.Many2one("farm.bed")
    sample_date = fields.Date()
    depth_cm = fields.Char("Depth (cm)")
    values_text = fields.Char("Values")
    below_text = fields.Char("Below limit")
    payload = fields.Text()
