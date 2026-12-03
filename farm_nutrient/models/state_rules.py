"""State-level fertilizer ordinance inventory and explicit coverage warnings.

This module deliberately does not encode legal thresholds until they have an
official source, effective period, geographic scope, and reviewed interpretation.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


BUNDESLAENDER = [
    ("BW", "Baden-Württemberg"), ("BY", "Bayern"), ("BE", "Berlin"),
    ("BB", "Brandenburg"), ("HB", "Bremen"), ("HH", "Hamburg"),
    ("HE", "Hessen"), ("MV", "Mecklenburg-Vorpommern"), ("NI", "Niedersachsen"),
    ("NW", "Nordrhein-Westfalen"), ("RP", "Rheinland-Pfalz"), ("SL", "Saarland"),
    ("SN", "Sachsen"), ("ST", "Sachsen-Anhalt"), ("SH", "Schleswig-Holstein"),
    ("TH", "Thüringen"),
]


class FarmField(models.Model):
    _inherit = "farm.field"

    farm_bundesland = fields.Selection(
        BUNDESLAENDER,
        string="Bundesland",
        help="State used to identify applicable Landesdüngeverordnungen. "
             "Do not infer this value; confirm it from the farm/field address.",
    )


class FarmNutrientStateRuleSet(models.Model):
    _name = "farm.nutrient.state.rule.set"
    _description = "State fertilizer ordinance source and coverage"
    _order = "state_code, valid_from desc, id desc"

    name = fields.Char(required=True)
    state_code = fields.Selection(BUNDESLAENDER, required=True, index=True)
    valid_from = fields.Date(required=True, index=True)
    valid_to = fields.Date(index=True)
    source_url = fields.Char("Official source URL")
    source_provision = fields.Char("Provision / section")
    source_published = fields.Date("Source publication/version date")
    checked_on = fields.Date("Last checked")
    status = fields.Selection([
        ("research", "Research required"),
        ("source_verified", "Official source verified; rules not implemented"),
        ("implementation", "Implementation in progress"),
    ], required=True, default="research", index=True)
    geographic_scope = fields.Text(
        help="State-wide or exact sub-state geography. Nitrate-area designation is recorded separately.",
    )
    notes = fields.Text()

    @api.constrains("valid_from", "valid_to")
    def _check_validity(self):
        for rec in self:
            if rec.valid_to and rec.valid_to < rec.valid_from:
                raise ValidationError(_("The end of the validity period cannot precede its start."))

    @api.constrains("status", "source_url", "source_provision", "source_published", "checked_on")
    def _check_source_metadata(self):
        for rec in self:
            if rec.status in ("source_verified", "implementation") and not all((
                rec.source_url, rec.source_provision, rec.source_published, rec.checked_on
            )):
                raise ValidationError(_(
                    "A source-verified state rule set requires an official URL, provision, "
                    "publication date, and verification date."
                ))

    @api.model
    def _for_field_date(self, field, day):
        """Return the matching source record; only a unique applicable record is usable."""
        if not field or not field.farm_bundesland or not day:
            return self.browse()
        matches = self.search([
            ("state_code", "=", field.farm_bundesland),
            ("valid_from", "<=", day),
            "|", ("valid_to", "=", False), ("valid_to", ">=", day),
        ], order="valid_from desc, id desc")
        if len(matches) != 1:
            return self.browse()
        return matches


class FarmMeasure(models.Model):
    _inherit = "farm.measure"

    def _nutrient_evaluate(self):
        results = super()._nutrient_evaluate()
        self.ensure_one()
        day = fields.Date.to_date(self.date_start)
        seen = set()
        for line in self.line_ids:
            field = line.crop_cycle_id.field_id
            state = field.farm_bundesland
            # A missing state must be reported for each affected field. For a
            # known state, one warning per state is enough for this measure.
            key = (state, False) if state else (False, field.id)
            if key in seen:
                continue
            seen.add(key)
            state_name = dict(BUNDESLAENDER).get(state) if state else False
            if not state:
                message = _(
                    "%s: Bundesland is not set. State-specific fertilizer rules cannot be assessed; "
                    "the federal DüV check is not a complete state-law assessment.",
                    field.display_name,
                )
            else:
                rule_set = self.env["farm.nutrient.state.rule.set"]._for_field_date(field, day)
                if rule_set and rule_set.status == "source_verified":
                    detail = _("The official source is recorded, but state-specific rule evaluation is not implemented.")
                elif rule_set and rule_set.status == "implementation":
                    detail = _("State-specific rule implementation is still in progress.")
                elif rule_set:
                    detail = _("The state rule source has not yet been verified.")
                else:
                    detail = _("No unique, date-valid state rule source record exists.")
                message = _(
                    "%(field)s (%(state)s): %(detail)s The federal DüV check alone must not be treated "
                    "as confirmation of full Landesdüngeverordnung compliance.",
                    field=field.display_name, state=state_name, detail=detail,
                )
            results.append({
                "level": "warning",
                "rule": "state_rules_unverified",
                "crop_cycle_id": line.crop_cycle_id.id,
                "message": message,
            })
        return results
