from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# Analytes as reported by German soil labs (VDLUFA methods). The unit is stored
# per result line: pH has none, P2O5/K2O/MgO are mg/100 g, Nmin is kg N/ha.
ANALYTES = [
    ("ph", "pH"),
    ("nmin", "Nmin"),
    ("p2o5", "P2O5"),
    ("k2o", "K2O"),
    ("mgo", "MgO"),
    ("humus", "Humus / organic matter"),
    ("n_total", "N total"),
    ("s", "S"),
    ("other", "Other"),
]
UNITS = [
    ("none", "(no unit)"),
    ("mg_100g", "mg/100 g soil"),
    ("mg_kg", "mg/kg soil"),
    ("kg_ha", "kg/ha"),
    ("pct", "%"),
]
UNITLESS_ANALYTES = {"ph"}


class FarmSoilType(models.Model):
    _name = "farm.soil.type"
    _description = "Soil type (Bodenart)"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(help="Short code, e.g. lS for lehmiger Sand")
    sequence = fields.Integer(default=10)
    description = fields.Text(translate=True)
    active = fields.Boolean(default=True)


class FarmSoilSample(models.Model):
    """A dated, immutable-once-approved measurement. A new lab result never
    overwrites an old sample: it supersedes it."""
    _name = "farm.soil.sample"
    _description = "Soil sample"
    _inherit = ["mail.thread"]
    _order = "sample_date desc, id desc"

    name = fields.Char("Sample ID", required=True, tracking=True)
    field_id = fields.Many2one("farm.field", required=True, index=True, tracking=True)
    bed_id = fields.Many2one("farm.bed", index="btree_not_null", domain="[('field_id', '=', field_id)]",
                             help="Leave empty when the sample represents the whole field.")
    sample_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    laboratory_id = fields.Many2one("res.partner", "Laboratory")
    depth_cm = fields.Char("Depth (cm)", help="e.g. 0-30 or 0-30/30-60/60-90 for Nmin")
    result_ids = fields.One2many("farm.soil.sample.result", "sample_id", "Results", copy=True)
    state = fields.Selection(
        [("draft", "Draft"), ("approved", "Approved"), ("superseded", "Superseded")],
        default="draft", required=True, tracking=True, copy=False)
    supersedes_id = fields.Many2one("farm.soil.sample", "Supersedes", copy=False,
                                    domain="[('field_id', '=', field_id), ('state', '=', 'approved')]")
    superseded_by_id = fields.Many2one("farm.soil.sample", compute="_compute_superseded_by")
    report_attachment_ids = fields.Many2many(
        "ir.attachment", "farm_soil_sample_attachment_rel", "sample_id", "attachment_id",
        "Laboratory report", help="Original report of the laboratory (PDF); kept with the sample.")
    note = fields.Text()

    @api.constrains("bed_id", "field_id")
    def _check_bed_field(self):
        for rec in self:
            if rec.bed_id and rec.bed_id.field_id != rec.field_id:
                raise ValidationError(_("The bed of a soil sample must belong to its field."))

    def _compute_superseded_by(self):
        for rec in self:
            rec.superseded_by_id = self.search([("supersedes_id", "=", rec.id)], limit=1)

    def action_approve(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft samples can be approved."))
            if not rec.result_ids:
                raise ValidationError(_("A sample needs at least one result before approval."))
            if rec.supersedes_id:
                rec.supersedes_id.state = "superseded"
            rec.state = "approved"
        return True

    def write(self, vals):
        locked = {"name", "field_id", "bed_id", "sample_date", "result_ids", "depth_cm"}
        if "report_attachment_ids" in vals and any(rec.state != "draft" for rec in self):
            # attachments may be added after approval, never removed
            for cmd in vals["report_attachment_ids"]:
                if cmd[0] in (2, 3, 5) or (cmd[0] == 6 and set(self.report_attachment_ids.ids) - set(cmd[2])):
                    raise UserError(_("The laboratory report of an approved sample cannot be removed."))
        if locked & set(vals) and any(rec.state != "draft" for rec in self):
            raise UserError(_("Approved samples cannot be changed. Register a new sample that supersedes it."))
        return super().write(vals)

    def value_of(self, analyte):
        """Convenience for later rules: (value, unit) of one analyte or (None, None)."""
        self.ensure_one()
        line = self.result_ids.filtered(lambda r: r.analyte == analyte)[:1]
        return (line.value, line.unit) if line else (None, None)


class FarmSoilSampleResult(models.Model):
    _name = "farm.soil.sample.result"
    _description = "Soil sample result line"
    _order = "sample_id, sequence, id"

    sample_id = fields.Many2one("farm.soil.sample", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    analyte = fields.Selection(ANALYTES, required=True)
    lab_label = fields.Char("Lab designation", help="Name exactly as printed by the laboratory, e.g. P2O5 (CAL)")
    value = fields.Float(required=True, digits=(16, 3))
    unit = fields.Selection(UNITS, required=True)
    method = fields.Char(help="Analysis method, e.g. VDLUFA A 6.2.1.1 (CAL)")

    _unique_analyte = models.Constraint(
        "UNIQUE(sample_id, analyte, lab_label)",
        "The same analyte is already on this sample.",
    )

    @api.constrains("analyte", "unit")
    def _check_unit(self):
        for rec in self:
            if rec.analyte in UNITLESS_ANALYTES and rec.unit != "none":
                raise ValidationError(_("pH has no unit."))
            if rec.analyte not in UNITLESS_ANALYTES and rec.unit == "none":
                raise ValidationError(_("%s needs a unit.", dict(ANALYTES)[rec.analyte]))
