"""Structured supplier/laboratory evidence for fertilizer composition."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class FarmFertilizerAnalysis(models.Model):
    _name = "farm.fertilizer.analysis"
    _description = "Fertilizer quality analysis / certificate"
    _order = "document_date desc, id desc"

    name = fields.Char(required=True, index=True)
    product_tmpl_id = fields.Many2one("product.template", required=True, ondelete="restrict", index=True)
    state = fields.Selection([
        ("draft", "Draft"),
        ("supplied", "Evidence supplied"),
        ("reviewed", "Reviewed"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ], required=True, default="draft")
    issuer = fields.Char("Issuer / laboratory", required=True)
    document_reference = fields.Char("Certificate / report number")
    document_date = fields.Date(required=True)
    valid_from = fields.Date()
    valid_to = fields.Date()
    source_url = fields.Char()
    document = fields.Binary(attachment=True)
    document_filename = fields.Char()
    n_total_pct = fields.Float("Total N (%)", digits=(16, 4))
    n_available_pct = fields.Float("Available N (%)", digits=(16, 4))
    nh4_pct = fields.Float("NH4-N (%)", digits=(16, 4))
    p2o5_pct = fields.Float("P2O5 (%)", digits=(16, 4))
    k2o_pct = fields.Float("K2O (%)", digits=(16, 4))
    dry_matter_pct = fields.Float("Dry matter (%)", digits=(16, 4))
    reviewed_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    reviewed_on = fields.Datetime(readonly=True, copy=False)
    review_note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["state"] = "draft"
        return super().create(vals_list)

    @api.constrains("valid_from", "valid_to", "n_total_pct", "n_available_pct", "nh4_pct", "p2o5_pct", "k2o_pct", "dry_matter_pct")
    def _check_analysis_values(self):
        for rec in self:
            if rec.valid_from and rec.valid_to and rec.valid_to < rec.valid_from:
                raise ValidationError(_("The end of the validity period cannot precede its start."))
            for field_name in ("n_total_pct", "n_available_pct", "nh4_pct", "p2o5_pct", "k2o_pct",
                               "dry_matter_pct"):
                value = getattr(rec, field_name)
                if value < 0 or value > 100:
                    raise ValidationError(_("Analysis percentage values must be between 0 and 100."))

    @api.constrains("n_total_pct", "n_available_pct", "nh4_pct", "p2o5_pct", "k2o_pct", "dry_matter_pct")
    def _check_percentages(self):
        for rec in self:
            for field_name in ("n_total_pct", "n_available_pct", "nh4_pct", "p2o5_pct", "k2o_pct",
                               "dry_matter_pct"):
                if getattr(rec, field_name) > 100:
                    raise ValidationError(_("Analysis percentage values cannot exceed 100."))

    def action_mark_supplied(self):
        for rec in self:
            if not (rec.document or rec.source_url or rec.document_reference):
                raise ValidationError(_("Attach the certificate or provide a source reference before submission."))
            rec.with_context(_allow_fertilizer_analysis_transition=True).write({"state": "supplied"})
        return True

    def action_mark_reviewed(self):
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise UserError(_("Only a stock manager can review fertilizer analysis evidence."))
        for rec in self:
            if rec.state not in ("supplied", "reviewed"):
                raise UserError(_("Only supplied evidence can be reviewed."))
            rec.with_context(_allow_fertilizer_analysis_transition=True).write({"state": "reviewed", "reviewed_by_id": self.env.user.id,
                       "reviewed_on": fields.Datetime.now()})
        return True

    def action_verify(self):
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise UserError(_("Only a stock manager can verify fertilizer analysis evidence."))
        for rec in self:
            if rec.state != "reviewed":
                raise UserError(_("Review the evidence before verifying it."))
            if not (rec.document or rec.source_url or rec.document_reference):
                raise ValidationError(_("Verified evidence must retain a document or source reference."))
            rec.with_context(_allow_fertilizer_analysis_transition=True).write({"state": "verified", "reviewed_by_id": self.env.user.id,
                       "reviewed_on": fields.Datetime.now()})
        return True

    def write(self, vals):
        if set(vals) & {"state", "reviewed_by_id", "reviewed_on"} and not self.env.context.get("_allow_fertilizer_analysis_transition"):
            raise UserError(_("Use the evidence workflow buttons to change the verification state."))
        if any(rec.state == "verified" for rec in self):
            raise UserError(_("Verified evidence is immutable. Create a new analysis record instead."))
        return super().write(vals)
