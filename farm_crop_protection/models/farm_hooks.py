from odoo import _, fields, models
from odoo.exceptions import ValidationError


class FarmMeasure(models.Model):
    _inherit = "farm.measure"

    def action_confirm(self):
        res = super().action_confirm()
        for measure in self.filtered("is_plant_protection"):
            self.env["farm.ppp.application"]._create_for_measure(measure)
        return res

    def action_return(self):
        res = super().action_return()
        self.ppp_application_ids.sudo().write({"state": "reversed"})
        return res


class FarmHarvest(models.Model):
    _inherit = "farm.harvest"

    harvest_allowed_from = fields.Date(related="crop_cycle_id.harvest_allowed_from")
    waiting_override_reason = fields.Text(
        "Pre-harvest interval override", tracking=True,
        help="Only stock managers; required to harvest before the pre-harvest interval has ended.")

    def action_confirm(self):
        for rec in self:
            allowed = rec.crop_cycle_id.harvest_allowed_from
            if allowed and rec.date < allowed:
                if not (rec.waiting_override_reason or "").strip():
                    raise ValidationError(_(
                        "Pre-harvest interval: %(c)s may be harvested from %(d)s at the earliest "
                        "(plant protection records).", c=rec.crop_cycle_id.name, d=allowed))
                if not self.env.user.has_group("stock.group_stock_manager"):
                    raise ValidationError(_("Only a stock manager can override the pre-harvest interval."))
                rec.message_post(body=_("Harvest before end of pre-harvest interval (%(d)s) approved by %(u)s: %(r)s",
                                        d=allowed, u=self.env.user.name, r=rec.waiting_override_reason))
        return super().action_confirm()


class FarmQuickEntry(models.TransientModel):
    _inherit = "farm.quick.entry"

    is_ppp = fields.Boolean(related="product_id.farm_is_ppp")
    ppp_target = fields.Char("Target / reason")
    bbch_stage = fields.Char("BBCH")

    def _prepare_measure_vals(self, area):
        vals = super()._prepare_measure_vals(area)
        if self.ppp_target and vals.get("input_ids"):
            vals["input_ids"][0][2]["ppp_target"] = self.ppp_target
        if self.bbch_stage:
            vals["line_ids"][0][2]["bbch_stage"] = self.bbch_stage
        if self.is_ppp and vals.get("measure_type") not in ("plant_protection",):
            vals["measure_type"] = "plant_protection"
        return vals


class FarmFieldPassport(models.TransientModel):
    _inherit = "farm.field.passport"

    def _ppp_records(self, field):
        return self.env["farm.ppp.application"].search([
            ("field_id", "=", field.id), ("crop_cycle_id.harvest_year", "=", self.year)], order="date, id")
