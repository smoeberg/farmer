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


    def _check_stock_manager(self):
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise UserError(_("Only stock managers may review or verify fertilizer analyses."))

    def action_mark_supplied(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft analyses can be submitted."))
            if not (rec.document or rec.source_url):
                raise ValidationError(_("Attach the certificate or provide its source URL before submitting evidence."))
            super(FarmFertilizerAnalysis, rec).write({"state": "supplied"})
        return True

    def action_mark_reviewed(self):
        self._check_stock_manager()
        for rec in self:
            if rec.state != "supplied":
                raise UserError(_("Only submitted analyses can be marked as reviewed."))
            super(FarmFertilizerAnalysis, rec).write({
                "state": "reviewed",
                "reviewed_by_id": self.env.user.id,
                "reviewed_on": fields.Datetime.now(),
            })
        return True

    def action_verify(self):
        self._check_stock_manager()
        for rec in self:
            if rec.state != "reviewed":
                raise UserError(_("Only reviewed analyses can be verified."))
            super(FarmFertilizerAnalysis, rec).write({"state": "verified"})
        return True

    def write(self, vals):
        if any(rec.state == "verified" for rec in self):
            raise UserError(_("Verified fertilizer analyses are immutable."))
        if "state" in vals:
            raise UserError(_("Use the analysis workflow actions to change its state."))
        return super().write(vals)

    def unlink(self):
        if any(rec.state == "verified" for rec in self):
            raise UserError(_("Verified fertilizer analyses cannot be deleted."))
        return super().unlink()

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

