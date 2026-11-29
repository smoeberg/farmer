"""Local copy of the BVL plant protection database (PSM-DB, psm-api.bvl.bund.de).

Only what the checks need is kept, and only for the products and crops the farm
actually uses (targeted sync). Field names follow the BVL columns in comments.
"""
from collections import deque

from odoo import api, fields, models


# BVL code lists of the fields used here (endpoint kodeliste_feldname)
CODE_LISTS = {"area": 4, "unit": 25, "technique": 27, "condition": 28, "interval": 29, "condition_code": 74,
              "mix": 82}

class FarmPppProduct(models.Model):
    _name = "farm.ppp.product"
    _description = "Plant protection product (BVL Mittel)"
    _order = "name"
    _rec_names_search = ["name", "kennr"]

    kennr = fields.Char("Approval no.", required=True, index=True)          # KENNR
    name = fields.Char(required=True)                                       # MITTELNAME
    formulation = fields.Char()                                             # FORMULIERUNG_ART
    approval_start = fields.Date("Approved since")                          # ZUL_ERSTMALIG_AM
    approval_end = fields.Date("Approval ends")                             # ZUL_ENDE
    use_up_until = fields.Date("Use-up period ends",
                               help="Aufbrauchfrist of an expired product.")  # AUFBRAUCHFRIST
    expired = fields.Boolean(help="Only found in BVL 'mittel_abgelaufen'.")
    use_ids = fields.One2many("farm.ppp.use", "ppp_product_id", "Approved uses")
    last_sync = fields.Datetime(readonly=True)

    _kennr_unique = models.Constraint("UNIQUE(kennr)", "Approval number must be unique.")

    @api.depends("name", "kennr")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = "%s (%s)" % (rec.name, rec.kennr)

    def status_on(self, day):
        """'approved', 'use_up' (expired, within Aufbrauchfrist) or 'expired'."""
        self.ensure_one()
        if not self.approval_end or self.approval_end >= day:
            return "approved"
        if self.use_up_until and self.use_up_until >= day:
            return "use_up"
        return "expired"


class FarmPppUse(models.Model):
    """One approved use (Anwendungsgebiet, AWG) of a product."""
    _name = "farm.ppp.use"
    _description = "Approved use of a plant protection product (BVL AWG)"
    _order = "awg_id"
    _rec_name = "awg_id"

    awg_id = fields.Char("Use ID", required=True, index=True)               # AWG_ID
    active = fields.Boolean(default=True, help="Uses withdrawn by BVL are archived, not deleted, "
                                               "so plant protection records keep their reference.")
    ppp_product_id = fields.Many2one("farm.ppp.product", required=True, ondelete="cascade", index=True)
    area_code = fields.Char("Area of use")                                  # ANWENDUNGSBEREICH
    technique = fields.Char()                                               # ANWENDUNGSTECHNIK
    purpose = fields.Char()                                                 # WIRKUNGSBEREICH
    crop_text = fields.Char("Crops (text)")                                 # KULTUR_ERL
    target_text = fields.Char("Targets (text)")                             # SCHADORG_ERL
    max_per_crop = fields.Integer("Max. applications per crop")             # ANWENDUNGEN_MAX_JE_KULTUR (if given)
    max_per_season = fields.Integer("Max. applications per season")         # ANWENDUNGEN_MAX_JE_VEGETATION
    interval_from = fields.Float("Min. interval")                           # AW_ABSTAND_VON
    interval_to = fields.Float("Max. interval")                             # AW_ABSTAND_BIS
    interval_unit = fields.Char()                                           # AW_ABSTAND_EINHEIT (list 29)
    max_per_infestation = fields.Integer("Max. applications per infestation")  # ANWENDUNGEN_ANZ_JE_BEFALL
    bbch_from = fields.Char("BBCH from")                                     # STADIUM_KULTUR_VON
    bbch_to = fields.Char("BBCH to")                                         # STADIUM_KULTUR_BIS
    approval_end = fields.Date("Use approved until")                        # awg_zulassung.ZUL_ENDE
    crop_ids = fields.One2many("farm.ppp.use.crop", "use_id", "Crops")
    dose_ids = fields.One2many("farm.ppp.use.dose", "use_id", "Doses")
    wait_ids = fields.One2many("farm.ppp.use.wait", "use_id", "Pre-harvest intervals")

    _awg_unique = models.Constraint("UNIQUE(awg_id)", "Use ID must be unique.")

    def covers_crop(self, eppo):
        """True if the use includes crop `eppo` directly or via a crop group, and
        neither the crop nor a group above it is listed as excluded (AUSGENOMMEN=J)."""
        self.ensure_one()
        if not eppo:
            return False
        lineage = self.env["farm.ppp.crop.group"].lineage(eppo)
        included = set(self.crop_ids.filtered(lambda c: not c.excluded).mapped("crop_code"))
        excluded = set(self.crop_ids.filtered("excluded").mapped("crop_code"))
        return bool(included & set(lineage)) and not (excluded & set(lineage))

    def area_class(self, code=None):
        """'open' (Freiland), 'protected' (Gewächshaus / unter Glas) or None (unknown),
        from the BVL code text of ANWENDUNGSBEREICH (or the code itself)."""
        code = self.area_code if code is None else code
        if not code:
            return None
        text = ("%s %s" % (code, self.env["farm.ppp.code"].text_for(code, list_no=CODE_LISTS["area"]))).lower()
        protected = any(k in text for k in ("gewächshaus", "gewaechshaus", "unter glas", "geschützt"))
        open_field = "freiland" in text
        if protected and not open_field:
            return "protected"
        if open_field and not protected:
            return "open"
        return None

    @staticmethod
    def system_classes(production_system):
        """Area classes a bed's production system may use. A walk-in tunnel is
        treated as both (the label decides) and therefore never blocks."""
        return {"open_field": {"open"}, "greenhouse": {"protected"}}.get(production_system, {"open", "protected"})

    def max_dose(self):
        """Largest permitted product amount per area as (amount, unit text) or (0, False)."""
        self.ensure_one()
        doses = self.dose_ids.filtered(lambda d: d.max_amount)
        if not doses:
            return 0.0, False
        top = max(doses, key=lambda d: d.max_amount)
        return top.max_amount, top.unit

    def dose_conditions(self):
        """Distinct (condition, max amount, unit) of the dose rows, if they differ by condition."""
        self.ensure_one()
        rows = self.dose_ids.filtered(lambda d: d.max_amount)
        conditions = {(d.condition or "", d.max_amount, d.unit or "") for d in rows}
        return sorted(conditions) if len({c[0] for c in conditions}) > 1 else []

    def waiting_days(self, eppo, production_system=None):
        """Pre-harvest interval (days) for crop `eppo`: the most specific matching row
        (the crop itself before its groups), skipping rows that exclude the crop and
        rows for another area of use (Freiland/Gewächshaus) than the bed's.
        Returns (days or None, remark, wait record)."""
        self.ensure_one()
        lineage = self.env["farm.ppp.crop.group"].lineage(eppo)
        allowed = self.system_classes(production_system) if production_system else None
        best = None
        for wait in self.wait_ids:
            if wait.crop_code not in lineage:
                continue
            area = self.area_class(wait.area_code) if wait.area_code else None
            if allowed and area and area not in allowed:
                continue
            excluded = set(filter(None, (wait.excluded_crop_codes or "").split(",")))
            if excluded & set(lineage):
                continue
            rank = lineage.index(wait.crop_code)
            if best is None or rank < best[0]:
                best = (rank, wait)
        if not best:
            return None, False, self.env["farm.ppp.use.wait"]
        wait = best[1]
        return (wait.days if wait.days_set else None), wait.remark, wait


class FarmPppUseCrop(models.Model):
    _name = "farm.ppp.use.crop"
    _description = "Crop of an approved use (BVL awg_kultur)"

    use_id = fields.Many2one("farm.ppp.use", required=True, ondelete="cascade", index=True)
    crop_code = fields.Char("Crop code (EPPO)", required=True)             # KULTUR
    excluded = fields.Boolean()                                            # AUSGENOMMEN = 'J'
    crop_name = fields.Char(compute="_compute_crop_name")

    def _compute_crop_name(self):
        Code = self.env["farm.ppp.code"]
        for rec in self:
            rec.crop_name = Code.text_for(rec.crop_code)


class FarmPppUseDose(models.Model):
    _name = "farm.ppp.use.dose"
    _description = "Permitted dose of an approved use (BVL awg_aufwand)"
    _order = "use_id, sequence"

    use_id = fields.Many2one("farm.ppp.use", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer()                                            # SORTIER_NR
    condition = fields.Char()                                              # AUFWANDBEDINGUNG
    max_amount = fields.Float("Max. product amount", digits=(16, 4))       # M_AUFWAND
    unit = fields.Char()                                                   # M_AUFWAND_EINHEIT
    water_from = fields.Float()                                            # W_AUFWAND_VON
    water_to = fields.Float()                                              # W_AUFWAND_BIS
    water_unit = fields.Char()                                             # W_AUFWAND_EINHEIT


class FarmPppUseWait(models.Model):
    _name = "farm.ppp.use.wait"
    _description = "Pre-harvest interval of an approved use (BVL awg_wartezeit)"
    _order = "use_id, sequence"

    use_id = fields.Many2one("farm.ppp.use", required=True, ondelete="cascade", index=True)
    wait_nr = fields.Char(index=True)                                      # AWG_WARTEZEIT_NR
    sequence = fields.Integer()                                            # SORTIER_NR
    crop_code = fields.Char(required=True)                                 # KULTUR
    area_code = fields.Char()                                              # ANWENDUNGSBEREICH
    days = fields.Integer()                                                # GESETZT_WARTEZEIT
    days_set = fields.Boolean(help="False when BVL gives a remark instead of a number of days.")
    remark = fields.Char()                                                 # GESETZT_WARTEZEIT_BEM (code list 89)
    note = fields.Char()                                                   # ERLAEUTERUNG
    excluded_crop_codes = fields.Char(help="Comma separated (awg_wartezeit_ausg_kultur).")


class FarmPppCropGroup(models.Model):
    """BVL crop tree (kultur_gruppe): parent group -> child crop, several levels,
    a crop may have several parents."""
    _name = "farm.ppp.crop.group"
    _description = "BVL crop group link"

    crop_code = fields.Char(required=True, index=True)                     # KULTUR (child)
    group_code = fields.Char(required=True, index=True)                    # KULTUR_GRUPPE (parent)

    _pair_unique = models.Constraint("UNIQUE(crop_code, group_code)", "Crop group link exists.")

    @api.model
    def lineage(self, code):
        """[code, parents..., grandparents...] breadth-first, without duplicates.
        Index in the list = specificity (0 = the crop itself)."""
        result, queue = [code], deque([code])
        while queue:
            current = queue.popleft()
            for parent in self.search([("crop_code", "=", current)]).mapped("group_code"):
                if parent not in result:
                    result.append(parent)
                    queue.append(parent)
        return result


class FarmPppCode(models.Model):
    _name = "farm.ppp.code"
    _description = "BVL code text (kode)"

    code = fields.Char(required=True, index=True)
    list_no = fields.Integer("Code list")
    lang = fields.Char(default="DE")
    text = fields.Char()
    blocked = fields.Boolean(help="SPERRE = J: code no longer used by BVL.")

    _code_unique = models.Constraint("UNIQUE(code, list_no, lang)", "Code exists.")

    @api.model
    def text_for(self, code, lang="DE", list_no=None):
        """Text of a BVL code. The same code exists in several code lists (FX =
        'Freiland' in list 4, 'Frankreich' in list 3), so pass ``list_no`` where the
        field's list is known (kodeliste_feldname); otherwise unblocked codes win."""
        if not code:
            return code
        domain = [("code", "=", code), ("lang", "=", lang)]
        if list_no:
            domain.append(("list_no", "=", list_no))
        rec = self.search(domain, order="blocked, list_no", limit=1)
        return rec.text or code


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # not stored: always resolves against the current BVL copy (after every sync)
    farm_ppp_product_id = fields.Many2one(
        "farm.ppp.product", "BVL product", compute="_compute_farm_ppp_product")
    farm_is_ppp = fields.Boolean("Plant protection product", compute="_compute_farm_is_ppp", store=True)

    @api.depends("farm_ppp_approval_number")
    def _compute_farm_is_ppp(self):
        for rec in self:
            rec.farm_is_ppp = bool((rec.farm_ppp_approval_number or "").strip())

    @api.depends("farm_ppp_approval_number")
    def _compute_farm_ppp_product(self):
        Ppp = self.env["farm.ppp.product"]
        for rec in self:
            number = (rec.farm_ppp_approval_number or "").strip()
            rec.farm_ppp_product_id = Ppp.search([("kennr", "=", number)], limit=1) if number else False
