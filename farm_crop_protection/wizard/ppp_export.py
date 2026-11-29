import csv
import io
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes

# Column order and keys of the export. Kept in one place so the file can be
# adapted to the official German machine-readable format once it is published.
COLUMNS = [
    ("date", "Datum"),
    ("time_start", "Beginn"),
    ("time_end", "Ende"),
    ("field_no", "Schlag-Nr."),
    ("field", "Schlag"),
    ("bed", "Beet"),
    ("area_ha", "Fläche (ha)"),
    ("crop_eppo", "Kultur (EPPO)"),
    ("crop", "Kultur"),
    ("bbch", "BBCH"),
    ("product", "Mittel"),
    ("approval_no", "Zulassungsnummer"),
    ("active_substances", "Wirkstoffe"),
    ("use_id", "Anwendungsgebiet"),
    ("dose_per_ha", "Aufwandmenge je ha"),
    ("unit", "Einheit"),
    ("total_quantity", "Gesamtmenge"),
    ("target", "Schadorganismus / Grund"),
    ("applicators", "Anwender"),
    ("equipment", "Gerät"),
    ("drift_class", "Abdriftminderungsklasse (%)"),
    ("water_distance_m", "Abstand Gewässer (m)"),
    ("waiting_days", "Wartezeit (Tage)"),
    ("harvest_allowed_from", "Ernte frühestens"),
    ("state", "Status"),
    ("override_reason", "Begründung Abweichung"),
]


class FarmPppExport(models.TransientModel):
    _name = "farm.ppp.export"
    _description = "Export plant protection records"

    date_from = fields.Date(required=True, default=lambda self: fields.Date.today().replace(month=1, day=1))
    date_to = fields.Date(required=True, default=fields.Date.today)
    field_ids = fields.Many2many("farm.field", string="Fields", help="Empty = all fields")
    include_reversed = fields.Boolean("Include reversed records")
    csv_file = fields.Binary(readonly=True, attachment=False)
    csv_name = fields.Char(readonly=True)
    json_file = fields.Binary(readonly=True, attachment=False)
    json_name = fields.Char(readonly=True)
    record_count = fields.Integer(readonly=True)

    def _records(self):
        domain = [("date", ">=", self.date_from), ("date", "<=", self.date_to),
                  ("company_id", "=", self.env.company.id)]
        if self.field_ids:
            domain.append(("field_id", "in", self.field_ids.ids))
        if not self.include_reversed:
            domain.append(("state", "=", "done"))
        return self.env["farm.ppp.application"].search(domain, order="date, id")

    @api.model
    def _row(self, rec):
        tz_start = fields.Datetime.context_timestamp(self, rec.datetime_start) if rec.datetime_start else False
        tz_end = fields.Datetime.context_timestamp(self, rec.datetime_end) if rec.datetime_end else False
        return {
            "date": rec.date.isoformat(),
            "time_start": tz_start.strftime("%H:%M") if tz_start else "",
            "time_end": tz_end.strftime("%H:%M") if tz_end else "",
            "field_no": rec.field_id.field_number or "",
            "field": rec.field_id.name or "",
            "bed": rec.bed_id.name or "",
            "area_ha": round(rec.area_ha, 4),
            "crop_eppo": rec.crop_eppo or "",
            "crop": rec.crop_name or "",
            "bbch": rec.bbch_stage or "",
            "product": rec.product_name or "",
            "approval_no": rec.kennr or "",
            "active_substances": rec.active_substances or "",
            "use_id": rec.use_id.awg_id or "",
            "dose_per_ha": round(rec.dose_per_ha, 4),
            "unit": rec.uom_id.name or "",
            "total_quantity": round(rec.total_quantity, 4),
            "target": rec.target or "",
            "applicators": rec.applicator_names or "",
            "equipment": rec.equipment_names or "",
            "drift_class": rec.drift_class or "",
            "water_distance_m": round(rec.water_distance_m, 1) if rec.water_distance_m else "",
            "waiting_days": rec.waiting_days if rec.waiting_known else "",
            "harvest_allowed_from": rec.harvest_allowed_from.isoformat() if rec.harvest_allowed_from else "",
            "state": rec.state,
            "override_reason": rec.override_reason or "",
        }

    def action_export(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("The start date is after the end date."))
        rows = [self._row(r) for r in self._records()]
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        writer.writerow([label for _key, label in COLUMNS])
        for row in rows:
            writer.writerow([str(row[key]).replace(".", ",") if isinstance(row[key], float) else row[key]
                             for key, _label in COLUMNS])
        company = self.env.company
        payload = {
            "format": "farm_core.ppp_records.v1",
            "company": company.name,
            "vat": company.vat or "",
            "period": {"from": self.date_from.isoformat(), "to": self.date_to.isoformat()},
            "records": rows,
        }
        stem = "Pflanzenschutz_%s_%s" % (self.date_from.isoformat(), self.date_to.isoformat())
        self.write({
            "csv_file": BinaryBytes(("\ufeff" + buf.getvalue()).encode("utf-8")),  # BOM for Excel
            "csv_name": stem + ".csv",
            "json_file": BinaryBytes(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")),
            "json_name": stem + ".json",
            "record_count": len(rows),
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }
