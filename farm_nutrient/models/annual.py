"""Anlage 5 DüV: annual farm totals of the fertilizer requirement and of the
nutrients applied, to be recorded by 31 March of the following year (§ 10 (1)
and (2)). Computed from approved requirements and fertilizer records, then
finalised (locked)."""
import csv
import io
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes

from .rules import COMPOST_KINDS



class FarmNutrientAnnual(models.Model):
    _name = "farm.nutrient.annual"
    _description = "Annual fertilizer summary (Anlage 5 DüV)"
    _inherit = ["mail.thread"]
    _order = "year desc"

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    year = fields.Integer(required=True, default=lambda self: fields.Date.context_today(self).year - 1)
    deadline = fields.Date(compute="_compute_name", store=True,
                           help="31 March of the calendar year after the fertilizer year.")
    period_start = fields.Date(compute="_compute_name", store=True)
    period_end = fields.Date(compute="_compute_name", store=True)
    reset_reason = fields.Text("Reason for reopening", help="Required to reopen a final summary.")
    state = fields.Selection([("draft", "Draft"), ("final", "Final")], default="draft", required=True,
                             tracking=True)
    rule_set_id = fields.Many2one("farm.nutrient.rule.set", readonly=True)
    line_ids = fields.One2many("farm.nutrient.annual.line", "annual_id", "Fields", readonly=True)
    area_ha = fields.Float("Farm area (ha)", digits=(16, 4), readonly=True)
    n_requirement = fields.Float("N requirement (kg N)", readonly=True,
                                 help="Line 12 of the fertilizer requirements x area, without later surcharges.")
    n_limit = fields.Float("N limit incl. later surcharges (kg N)", readonly=True)
    n_compost = fields.Float("Total N from compost (kg)", readonly=True)
    n_requirement_nitrate = fields.Float("N requirement in nitrate areas, reduced (kg N)", readonly=True,
                                         help="§ 13a (2) no. 1: total requirement of nitrate-area beds minus 20 %.")
    p2o5_requirement = fields.Float("P2O5 requirement (kg)", readonly=True)
    n_total_mineral = fields.Float("Total N mineral (kg)", readonly=True)
    n_total_organic = fields.Float("Total N organic (kg)", readonly=True)
    n_total = fields.Float("Total N applied (kg)", readonly=True)
    n_available = fields.Float("Available N applied (kg)", readonly=True)
    n_available_nitrate = fields.Float("Available N applied in nitrate areas (kg)", readonly=True)
    p2o5 = fields.Float("P2O5 applied (kg)", readonly=True)
    k2o = fields.Float("K2O applied (kg)", readonly=True)
    organic_n_per_ha = fields.Float("Organic N (kg N/ha farm average)", readonly=True, digits=(16, 1),
                                    help="§ 6 (4): compost counted with a third in each of three years.")
    organic_limit_exceeded = fields.Boolean(readonly=True)
    nitrate_exceeded = fields.Boolean("Nitrate area total exceeded", readonly=True)
    late_record_count = fields.Integer("Records entered late", readonly=True)
    association_id = fields.Many2one("farm.organic.association", "Organic association", readonly=True)
    association_n_ha = fields.Float("Association: credited N (kg N/ha)", digits=(16, 1), readonly=True)
    association_purchased_n_ha = fields.Float("Association: credited purchased N (kg N/ha)", digits=(16, 1),
                                              readonly=True)
    association_exceeded = fields.Boolean(readonly=True)
    export_file = fields.Binary(readonly=True, attachment=False)
    export_filename = fields.Char(readonly=True)

    _year_uniq = models.Constraint("unique(company_id, year)", "There is already a summary for this year.")

    @api.depends("year", "company_id.farm_fertilizer_year_start")
    def _compute_name(self):
        for rec in self:
            rec.name = _("Anlage 5 DüV %s", rec.year)
            if not rec.year:
                rec.deadline = rec.period_start = rec.period_end = False
                continue
            start, end = rec.company_id.farm_fertilizer_year_bounds(rec.year)
            rec.period_start, rec.period_end = start, end
            rec.deadline = date(end.year + 1, 3, 31)

    def action_compute(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("A final summary cannot be recomputed."))
            rec.line_ids.unlink()
            rec._compute_totals()
        return True

    def _compute_totals(self):
        self.ensure_one()
        start, end = self.company_id.farm_fertilizer_year_bounds(self.year)
        rules = self.env["farm.nutrient.rule.set"]._for_date(end)
        # requirements of the crop cycles of this year (a DBE may be made before the year starts)
        plans = self.env["farm.nutrient.plan"].search([
            ("company_id", "=", self.company_id.id), ("state", "=", "approved"),
            ("harvest_year", "=", self.year)])
        records = self.env["farm.nutrient.application"].search([
            ("company_id", "=", self.company_id.id), ("state", "=", "done"),
            ("date", ">=", start), ("date", "<=", end)])
        fields_ = self.env["farm.field"].search([("company_id", "=", self.company_id.id)])
        lines = []
        for fld in fields_ | plans.field_id | records.field_id:
            fplans = plans.filtered(lambda p, f=fld: p.field_id == f)
            frec = records.filtered(lambda r, f=fld: r.field_id == f)
            if not (fplans or frec):
                continue
            lines.append({
                "field_id": fld.id,
                "area_ha": fld.area_ha,
                "nitrate_area": fld.farm_nitrate_area,
                "n_requirement": sum(p.n_requirement_ha * p.area_ha for p in fplans),
                "n_limit": sum(fplans.mapped("n_limit_total")),
                "p2o5_requirement": sum(fplans.mapped("p2o5_requirement_total")),
                "n_total_mineral": sum(frec.filtered(lambda r: not r.is_organic).mapped("n_total_kg")),
                "n_total_organic": sum(frec.filtered("is_organic").mapped("n_total_kg")),
                "n_available": sum(frec.mapped("n_available_kg")),
                "p2o5": sum(frec.mapped("p2o5_kg")),
                "k2o": sum(frec.mapped("k2o_kg")),
            })
        ledger = self.env["farm.nutrient.ledger"]
        reduction_pct = rules.red_area_reduction_pct if rules else 20.0
        n_req_nitrate, n_req_nitrate_full, n_av_nitrate = ledger.nitrate_totals(self.company_id, self.year,
                                                                                reduction_pct)
        area = ledger.farm_area(self.company_id)
        organic = sum(records.filtered("is_organic").mapped("n_total_kg"))
        organic_counted = ledger.organic_n_kg(self.company_id, self.year, years=rules.compost_years or 3)
        self.write({
            "rule_set_id": rules.id,
            "line_ids": [(0, 0, v) for v in lines],
            "area_ha": area,
            "n_requirement": sum(p.n_requirement_ha * p.area_ha for p in plans),
            "n_limit": sum(plans.mapped("n_limit_total")),
            "n_requirement_nitrate": n_req_nitrate,
            "p2o5_requirement": sum(plans.mapped("p2o5_requirement_total")),
            "n_total_mineral": sum(records.filtered(lambda r: not r.is_organic).mapped("n_total_kg")),
            "n_total_organic": organic,
            "n_total": sum(records.mapped("n_total_kg")),
            "n_available": sum(records.mapped("n_available_kg")),
            "n_available_nitrate": n_av_nitrate,
            "p2o5": sum(records.mapped("p2o5_kg")),
            "k2o": sum(records.mapped("k2o_kg")),
            "n_compost": sum(records.filtered(lambda r: r.fertilizer_kind in COMPOST_KINDS).mapped("n_total_kg")),
            "organic_n_per_ha": organic_counted / area if area else 0.0,
            "organic_limit_exceeded": bool(area) and organic_counted / area > (rules.organic_n_limit if rules else 170)
            + 1e-6,
            "nitrate_exceeded": bool(n_req_nitrate_full) and n_av_nitrate > n_req_nitrate + 1e-6,
            "late_record_count": len(records.filtered("late")),
        })
        self._compute_association()

    def _compute_association(self):
        assoc = self.company_id._farm_association()
        vals = {"association_id": assoc.id, "association_n_ha": 0.0, "association_purchased_n_ha": 0.0,
                "association_exceeded": False}
        ledger = self.env["farm.nutrient.ledger"]
        area = ledger.association_area(self.company_id, assoc) if assoc else 0.0
        if area:
            total, purchased = ledger.association_n_kg(self.company_id, assoc, self.year)
            vals.update(association_n_ha=total / area, association_purchased_n_ha=purchased / area)
            vals["association_exceeded"] = bool(
                (assoc.n_limit_ha and total / area > assoc.n_limit_ha + 1e-6)
                or (assoc.purchased_n_limit_ha and purchased / area > assoc.purchased_n_limit_ha + 1e-6))
        self.write(vals)

    def action_finalize(self):
        for rec in self:
            if rec.state != "draft":
                continue
            rec.action_compute()
            rec.state = "final"
            rec.message_post(body=_("Finalised by %s.", self.env.user.name))
        return True

    def action_reset_draft(self):
        """Reopening a final summary needs a stock manager and a reason, kept in the chatter."""
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise UserError(_("Only a stock manager can reopen a final annual summary."))
        for rec in self.filtered(lambda r: r.state == "final"):
            if not (rec.reset_reason or "").strip():
                raise UserError(_("Enter the reason for reopening %s.", rec.name))
            rec.message_post(body=_("Reopened by %(u)s: %(r)s", u=self.env.user.name, r=rec.reset_reason))
            rec.write({"state": "draft", "reset_reason": False})
        return True

    # ------------------------------------------------------------------ export
    RECORD_COLUMNS = [
        ("Datum", lambda r: r.date and r.date.strftime("%d.%m.%Y")),
        ("Schlag", lambda r: r.field_id.display_name),
        ("Bewirtschaftungseinheit (Beet)", lambda r: r.bed_id.display_name),
        ("Größe (ha)", lambda r: r.bed_area_ha),
        ("Behandelte Fläche (ha)", lambda r: r.area_ha),
        ("Kultur", lambda r: r.crop_cycle_id.product_id.display_name),
        ("Düngemittel", lambda r: r.product_name),
        ("Qualitätsnachweis-Status", lambda r: dict(r._fields["analysis_state"].selection).get(r.analysis_state, "")),
        ("Qualitätsnachweis-Aussteller", lambda r: r.analysis_issuer),
        ("Qualitätsnachweis-Referenz", lambda r: r.analysis_reference),
        ("Qualitätsnachweis-Datum", lambda r: r.analysis_date and r.analysis_date.strftime("%d.%m.%Y")),
        ("Qualitätsnachweis-URL", lambda r: r.analysis_source_url),
        ("Art", lambda r: dict(r._fields["fertilizer_kind"].selection).get(r.fertilizer_kind, "")),
        ("Menge", lambda r: r.quantity),
        ("Einheit", lambda r: r.uom_id.name),
        ("Gesamt-N (kg)", lambda r: r.n_total_kg),
        ("Verfügbarer N (kg)", lambda r: r.n_available_kg),
        ("P2O5 (kg)", lambda r: r.p2o5_kg),
        ("K2O (kg)", lambda r: r.k2o_kg),
        ("Gesamt-N (kg/ha)", lambda r: r.n_total_ha),
        ("Nitratgebiet", lambda r: "ja" if r.nitrate_area else "nein"),
        ("Aufgezeichnet am", lambda r: r.record_date and r.record_date.strftime("%d.%m.%Y")),
        ("Status", lambda r: "storniert" if r.state == "reversed" else ""),
    ]

    @staticmethod
    def _fmt(value):
        if isinstance(value, float):
            return ("%.3f" % value).replace(".", ",")
        return value if value not in (False, None) else ""

    def action_export_records(self):
        """§ 10 (2) records of the year as CSV (semicolon, decimal comma, UTF-8 BOM)."""
        self.ensure_one()
        records = self.env["farm.nutrient.application"].search([
            ("company_id", "=", self.company_id.id),
            ("date", ">=", self.period_start), ("date", "<=", self.period_end)], order="date, id")
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow([c[0] for c in self.RECORD_COLUMNS])
        for rec in records:
            writer.writerow([self._fmt(getter(rec)) for _col, getter in self.RECORD_COLUMNS])
        self.write({
            "export_file": BinaryBytes(("﻿" + buf.getvalue()).encode("utf-8")),
            "export_filename": "Duengung_Aufzeichnungen_%s.csv" % self.year,
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/farm.nutrient.annual/%s/export_file/%s?download=true"
                   % (self.id, self.export_filename),
            "target": "self",
        }


class FarmNutrientAnnualLine(models.Model):
    _name = "farm.nutrient.annual.line"
    _description = "Annual fertilizer summary per field"
    _order = "annual_id, field_id"

    annual_id = fields.Many2one("farm.nutrient.annual", required=True, ondelete="cascade", index=True)
    field_id = fields.Many2one("farm.field", required=True)
    area_ha = fields.Float(digits=(16, 4))
    nitrate_area = fields.Boolean()
    n_requirement = fields.Float("N requirement (kg)")
    n_limit = fields.Float("N limit incl. surcharges (kg)")
    p2o5_requirement = fields.Float("P2O5 requirement (kg)")
    n_total_mineral = fields.Float("N mineral (kg)")
    n_total_organic = fields.Float("N organic (kg)")
    n_available = fields.Float("Available N (kg)")
    p2o5 = fields.Float("P2O5 (kg)")
    k2o = fields.Float("K2O (kg)")


class FarmFieldPassport(models.TransientModel):
    _inherit = "farm.field.passport"

    def _nutrient_plans(self, field):
        return self.env["farm.nutrient.plan"].search([
            ("field_id", "=", field.id), ("harvest_year", "=", self.year), ("state", "=", "approved")])

    def _nutrient_records(self, field):
        return self.env["farm.nutrient.application"].search([
            ("field_id", "=", field.id), ("crop_cycle_id.harvest_year", "=", self.year)], order="date, id")
