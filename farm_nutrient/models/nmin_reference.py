"""Nmin values published by the Land authority (§ 4 (4) Nr. 1 b DüV).

In Schleswig-Holstein the Landwirtschaftskammer publishes long-term Nmin values per
natural region for a provisional requirement and, each spring, the results of the
Nitratmessdienst. Measured values take precedence; the plan must be corrected if
current values differ from the long-term mean by 10 kg N/ha or more."""
from odoo import _, api, fields, models

CORRECTION_KG = 10.0


class FarmNminRegion(models.Model):
    _name = "farm.nmin.region"
    _description = "Natural region for Nmin values"
    _order = "state_code, name"

    name = fields.Char(required=True, translate=False)
    state_code = fields.Char("Land", help="E.g. SH")
    active = fields.Boolean(default=True)
    reference_ids = fields.One2many("farm.nmin.reference", "region_id", "Nmin values")


class FarmNminReference(models.Model):
    _name = "farm.nmin.reference"
    _description = "Published Nmin value"
    _order = "date desc, id desc"
    _rec_names_search = ["name", "region_id", "crop_group"]

    region_id = fields.Many2one("farm.nmin.region", required=True, ondelete="cascade", index=True)
    kind = fields.Selection([("longterm", "Long-term value (provisional planning)"),
                             ("current", "Current measuring service")], required=True, default="current")
    name = fields.Char("Publication", required=True, help="E.g. 'LKSH Nitratmessdienst Teil 2'.")
    date = fields.Date("As of", required=True)
    crop_group = fields.Char("Crop / rotation",
                             help="Leave empty for a value of the whole region. Values for a crop or rotation "
                                  "are not chosen automatically.")
    depth = fields.Char(default="0-90 cm")
    nmin_kg_ha = fields.Float("Nmin (kg N/ha)", required=True)
    url = fields.Char("Link")
    note = fields.Text()

    @api.depends("name", "region_id", "date", "crop_group", "nmin_kg_ha")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = "%s, %s%s, %s: %g kg N/ha" % (
                rec.name, rec.region_id.name, (" (%s)" % rec.crop_group) if rec.crop_group else "",
                fields.Date.to_string(rec.date) if rec.date else "", rec.nmin_kg_ha)

    def reference_text(self):
        self.ensure_one()
        return _("%(n)s, %(r)s%(c)s, as of %(d)s (%(v)g kg N/ha %(depth)s)",
                 n=self.name, r=self.region_id.name, c=(", %s" % self.crop_group) if self.crop_group else "",
                 d=self.date.strftime("%d.%m.%Y"), v=self.nmin_kg_ha, depth=self.depth or "")

    @api.model
    def best_for(self, region, day):
        """Region-wide value for ``day``: the newest current value of the same year,
        else the newest long-term value."""
        if not region:
            return self
        refs = self.search([("region_id", "=", region.id), ("crop_group", "in", [False, ""]),
                            ("date", "<=", day)])
        current = refs.filtered(lambda r: r.kind == "current" and r.date.year == day.year)
        return current[:1] or refs.filtered(lambda r: r.kind == "longterm")[:1]


class FarmField(models.Model):
    _inherit = "farm.field"

    farm_nmin_region_id = fields.Many2one("farm.nmin.region", "Natural region (Nmin)",
                                          help="Used to propose the Land authority's Nmin value when the field has "
                                               "no own Nmin analysis.")


class FarmNutrientPlan(models.Model):
    _inherit = "farm.nutrient.plan"

    nmin_reference_id = fields.Many2one("farm.nmin.reference", "Published Nmin value")
    nmin_update_hint = fields.Char(compute="_compute_nmin_update_hint")

    @api.model
    def _farm_defaults(self, cycle, day=None, given=None):
        vals = super()._farm_defaults(cycle, day, given)
        vals["nmin_reference_id"] = False
        if vals.get("nmin_source"):        # own analysis takes precedence
            return vals
        day = fields.Date.to_date(day) or fields.Date.context_today(self)
        ref = self.env["farm.nmin.reference"].best_for(cycle.bed_id.field_id.farm_nmin_region_id, day)
        if ref:
            vals.update(nmin=ref.nmin_kg_ha, nmin_source="authority", nmin_reference=ref.reference_text(),
                        nmin_reference_id=ref.id)
        return vals

    @api.onchange("nmin_reference_id")
    def _onchange_nmin_reference_id(self):
        ref = self.nmin_reference_id
        if ref:
            self.nmin = ref.nmin_kg_ha
            self.nmin_source = "authority"
            self.nmin_reference = ref.reference_text()

    @api.depends("nmin_reference_id", "nmin", "state")
    def _compute_nmin_update_hint(self):
        Ref = self.env["farm.nmin.reference"]
        for rec in self:
            rec.nmin_update_hint = False
            used = rec.nmin_reference_id
            if not used or used.kind != "longterm" or rec.state == "cancel":
                continue
            newer = Ref.search([("region_id", "=", used.region_id.id), ("kind", "=", "current"),
                                ("crop_group", "in", [False, ""]), ("date", ">", used.date)], limit=1)
            if newer and abs(newer.nmin_kg_ha - rec.nmin) >= CORRECTION_KG:
                rec.nmin_update_hint = _(
                    "Current Nmin value %(v)g kg N/ha (%(n)s) differs by %(d)g kg from the value used: "
                    "correct the requirement.", v=newer.nmin_kg_ha, n=newer.name, d=abs(newer.nmin_kg_ha - rec.nmin))
