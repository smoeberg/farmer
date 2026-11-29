"""BI layer: read-only PostgreSQL views over the operational data.

    farm_report_cost       one row per analytic line on a crop cycle (inputs, labour, machines, other)
    farm_report_sale       one row per delivered/returned move line to/from customers, traced to the
                           crop cycle through the harvest lot when there is one
    farm_report_cycle      one row per crop cycle: area, costs by kind, harvest, revenue, margin
    farm_report_crop_year  crop x harvest year x production system, per-ha values weighted by area
    farm_report_field_year field x harvest year, incl. utilisation of the field area

Every view is self-contained SQL, so external BI tools (Power BI, Metabase, ...) can read
them directly with a read-only database role (see sql/bi_readonly_role.sql).

Revenue of a crop cycle = sales traced through its lots + the not (yet) traced part of the
harvest valued at the average sales price of the crop in that year. Costs are what the
operational modules booked on the cycle's analytic account (stock valuation of inputs,
timesheets, machine rates, vendor bills distributed to the cycle).
"""
from odoo import fields, models, tools

KINDS = [("input", "Inputs"), ("labour", "Labour"), ("machine", "Machines"),
         ("other", "Other costs"), ("revenue", "Revenue (invoices)")]
PRODUCTION_SYSTEMS = [("open_field", "Open field"), ("tunnel", "Tunnel"), ("greenhouse", "Greenhouse")]


def _crop_column(env):
    return env.ref("farm_core.analytic_plan_crop_cycle")._column_name()


def cost_sql(env):
    col = _crop_column(env)
    return f"""
        SELECT aal.id AS id,
               aal.date AS date,
               aal.company_id AS company_id,
               c.id AS crop_cycle_id,
               c.field_id AS field_id,
               c.bed_id AS bed_id,
               c.product_id AS crop_product_id,
               c.harvest_year AS harvest_year,
               c.crop_batch_id AS crop_batch_id,
               b.production_system AS production_system,
               CASE
                   WHEN aal.farm_cost_kind IS NOT NULL THEN aal.farm_cost_kind
                   WHEN aal.project_id IS NOT NULL THEN 'labour'
                   WHEN aal.category = 'invoice' THEN 'revenue'
                   WHEN aal.category = 'picking_entry'
                        OR (aal.category = 'other' AND aal.product_id IS NOT NULL) THEN 'input'
                   ELSE 'other'
               END AS kind,
               -aal.amount AS cost,
               aal.amount AS amount,
               aal.unit_amount AS unit_amount,
               aal.product_id AS input_product_id,
               aal.employee_id AS employee_id,
               COALESCE(aal.farm_is_reversal, FALSE) AS is_reversal
          FROM account_analytic_line aal
          JOIN farm_crop_cycle c ON c.analytic_account_id = aal."{col}"
          JOIN farm_bed b ON b.id = c.bed_id
    """


SALE_SQL = """
        SELECT ml.id AS id,
               ml.date::date AS date,
               ml.company_id AS company_id,
               lot.crop_cycle_id AS crop_cycle_id,
               c.field_id AS field_id,
               c.bed_id AS bed_id,
               c.harvest_year AS harvest_year,
               ml.product_id AS crop_product_id,
               ml.lot_id AS lot_id,
               COALESCE(so.partner_id, sp.partner_id) AS partner_id,
               sol.order_id AS sale_order_id,
               sgn.s * ml.quantity_product_uom AS quantity,
               sgn.s * ml.quantity_product_uom * CASE
                   WHEN sol.id IS NOT NULL AND sol.product_uom_qty * solu.factor <> 0
                   THEN sol.price_subtotal / (sol.product_uom_qty * solu.factor / pu.factor)
                   ELSE 0 END AS revenue
          FROM stock_move_line ml
          JOIN stock_move m ON m.id = ml.move_id
          JOIN stock_location src ON src.id = ml.location_id
          JOIN stock_location dst ON dst.id = ml.location_dest_id
          JOIN product_product pp ON pp.id = ml.product_id
          JOIN product_template pt ON pt.id = pp.product_tmpl_id
          JOIN uom_uom pu ON pu.id = pt.uom_id
          LEFT JOIN stock_lot lot ON lot.id = ml.lot_id
          LEFT JOIN farm_crop_cycle c ON c.id = lot.crop_cycle_id
          LEFT JOIN sale_order_line sol ON sol.id = m.sale_line_id
          LEFT JOIN uom_uom solu ON solu.id = sol.product_uom_id
          LEFT JOIN sale_order so ON so.id = sol.order_id
          LEFT JOIN stock_picking sp ON sp.id = ml.picking_id
          CROSS JOIN LATERAL (SELECT CASE WHEN dst.usage = 'customer' THEN 1 ELSE -1 END AS s) sgn
         WHERE m.state = 'done'
           AND (dst.usage = 'customer') <> (src.usage = 'customer')
"""


def cycle_sql(env):
    return f"""
        WITH cost AS (
            SELECT crop_cycle_id,
                   SUM(cost) FILTER (WHERE kind = 'input') AS cost_input,
                   SUM(cost) FILTER (WHERE kind = 'labour') AS cost_labour,
                   SUM(cost) FILTER (WHERE kind = 'machine') AS cost_machine,
                   SUM(cost) FILTER (WHERE kind = 'other') AS cost_other,
                   SUM(amount) FILTER (WHERE kind = 'revenue') AS revenue_invoiced,
                   SUM(unit_amount) FILTER (WHERE kind = 'labour') AS hours
              FROM ({cost_sql(env)}) x
             GROUP BY crop_cycle_id
        ), sale AS ({SALE_SQL}
        ), sold AS (
            SELECT crop_cycle_id, SUM(quantity) AS qty, SUM(revenue) AS revenue
              FROM sale WHERE crop_cycle_id IS NOT NULL GROUP BY crop_cycle_id
        ), price_year AS (
            SELECT crop_product_id, EXTRACT(YEAR FROM date)::int AS year,
                   SUM(revenue) / NULLIF(SUM(quantity), 0) AS price
              FROM sale WHERE revenue <> 0 GROUP BY crop_product_id, EXTRACT(YEAR FROM date)
        ), price_all AS (
            SELECT crop_product_id, SUM(revenue) / NULLIF(SUM(quantity), 0) AS price
              FROM sale WHERE revenue <> 0 GROUP BY crop_product_id
        ), harvest AS (
            SELECT crop_cycle_id, SUM(quantity) AS qty
              FROM farm_harvest WHERE state = 'done' GROUP BY crop_cycle_id
        ), base AS (
            SELECT c.id AS id,
                   c.id AS crop_cycle_id,
                   c.company_id, c.field_id, c.bed_id, c.product_id AS crop_product_id,
                   c.harvest_year, c.crop_batch_id, c.state, b.production_system,
                   c.area_ha,
                   COALESCE(prof.expected_yield_per_ha, 0) * c.area_ha AS expected_qty,
                   COALESCE(h.qty, 0) AS harvested_qty,
                   COALESCE(s.qty, 0) AS sold_qty,
                   COALESCE(s.revenue, 0) AS revenue_traced,
                   COALESCE(k.revenue_invoiced, 0) AS revenue_invoiced,
                   COALESCE(py.price, pa.price, 0) AS avg_price,
                   COALESCE(k.cost_input, 0) AS cost_input,
                   COALESCE(k.cost_labour, 0) AS cost_labour,
                   COALESCE(k.cost_machine, 0) AS cost_machine,
                   COALESCE(k.cost_other, 0) AS cost_other,
                   COALESCE(k.hours, 0) AS hours
              FROM farm_crop_cycle c
              JOIN farm_bed b ON b.id = c.bed_id
              LEFT JOIN farm_crop_profile prof ON prof.id = c.profile_id
              LEFT JOIN cost k ON k.crop_cycle_id = c.id
              LEFT JOIN sold s ON s.crop_cycle_id = c.id
              LEFT JOIN harvest h ON h.crop_cycle_id = c.id
              LEFT JOIN price_year py ON py.crop_product_id = c.product_id AND py.year = c.harvest_year
              LEFT JOIN price_all pa ON pa.crop_product_id = c.product_id
             WHERE c.state <> 'cancel'
        ), calc AS (
            SELECT base.*,
                   GREATEST(harvested_qty - sold_qty, 0) * avg_price AS revenue_estimated,
                   cost_input + cost_labour + cost_machine + cost_other AS cost_total
              FROM base
        )
        SELECT calc.*,
               revenue_traced + revenue_invoiced + revenue_estimated AS revenue,
               revenue_traced + revenue_invoiced + revenue_estimated - cost_total AS margin
          FROM calc
    """


class FarmReportCost(models.Model):
    _name = "farm.report.cost"
    _description = "Farm BI: costs per crop cycle"
    _auto = False
    _order = "date desc"

    date = fields.Date(readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", readonly=True)
    field_id = fields.Many2one("farm.field", "Field", readonly=True)
    bed_id = fields.Many2one("farm.bed", readonly=True)
    crop_product_id = fields.Many2one("product.product", "Crop", readonly=True)
    harvest_year = fields.Integer(readonly=True, aggregator=None)
    crop_batch_id = fields.Many2one("farm.crop.batch", "Satz", readonly=True)
    production_system = fields.Selection(PRODUCTION_SYSTEMS, readonly=True)
    kind = fields.Selection(KINDS, readonly=True)
    cost = fields.Float(readonly=True)
    amount = fields.Float(readonly=True)
    unit_amount = fields.Float("Quantity / hours", readonly=True)
    input_product_id = fields.Many2one("product.product", "Input", readonly=True)
    employee_id = fields.Many2one("hr.employee", readonly=True)
    is_reversal = fields.Boolean(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"CREATE OR REPLACE VIEW {self._table} AS ({cost_sql(self.env)})")


class FarmReportSale(models.Model):
    _name = "farm.report.sale"
    _description = "Farm BI: sales (customer deliveries)"
    _auto = False
    _order = "date desc"

    date = fields.Date(readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", readonly=True)
    field_id = fields.Many2one("farm.field", "Field", readonly=True)
    bed_id = fields.Many2one("farm.bed", readonly=True)
    harvest_year = fields.Integer(readonly=True, aggregator=None)
    crop_product_id = fields.Many2one("product.product", "Product", readonly=True)
    lot_id = fields.Many2one("stock.lot", readonly=True)
    partner_id = fields.Many2one("res.partner", "Customer", readonly=True)
    sale_order_id = fields.Many2one("sale.order", readonly=True)
    quantity = fields.Float(readonly=True, help="In the product's unit; returns are negative.")
    revenue = fields.Float(readonly=True, help="Sales order line subtotal (untaxed) for the delivered quantity.")

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"CREATE OR REPLACE VIEW {self._table} AS ({SALE_SQL})")


class FarmReportCycle(models.Model):
    _name = "farm.report.cycle"
    _description = "Farm BI: contribution margin per crop cycle"
    _auto = False
    _order = "harvest_year desc, field_id"

    company_id = fields.Many2one("res.company", readonly=True)
    crop_cycle_id = fields.Many2one("farm.crop.cycle", "Crop cycle", readonly=True)
    field_id = fields.Many2one("farm.field", "Field", readonly=True)
    bed_id = fields.Many2one("farm.bed", readonly=True)
    crop_product_id = fields.Many2one("product.product", "Crop", readonly=True)
    harvest_year = fields.Integer(readonly=True, aggregator=None)
    crop_batch_id = fields.Many2one("farm.crop.batch", "Satz", readonly=True)
    state = fields.Selection([("draft", "Draft"), ("planned", "Planned"), ("active", "Active"),
                              ("harvested", "Harvested"), ("done", "Done")], readonly=True)
    production_system = fields.Selection(PRODUCTION_SYSTEMS, readonly=True)
    area_ha = fields.Float("Area (ha)", digits=(16, 4), readonly=True)
    expected_qty = fields.Float("Expected yield", readonly=True)
    harvested_qty = fields.Float("Harvested", readonly=True)
    sold_qty = fields.Float("Sold (traced)", readonly=True)
    avg_price = fields.Float("Average price", readonly=True, aggregator="avg")
    revenue_traced = fields.Float("Revenue traced via lots", readonly=True)
    revenue_invoiced = fields.Float("Revenue invoiced on the cycle", readonly=True)
    revenue_estimated = fields.Float("Revenue estimated (untraced harvest)", readonly=True)
    revenue = fields.Float(readonly=True)
    cost_input = fields.Float("Inputs", readonly=True)
    cost_labour = fields.Float("Labour", readonly=True)
    cost_machine = fields.Float("Machines", readonly=True)
    cost_other = fields.Float("Other costs", readonly=True)
    cost_total = fields.Float("Variable costs", readonly=True)
    hours = fields.Float(readonly=True)
    margin = fields.Float("Contribution margin", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"CREATE OR REPLACE VIEW {self._table} AS ({cycle_sql(self.env)})")


class _PerHaMixin(models.AbstractModel):
    _name = "farm.report.per.ha.mixin"
    _description = "Farm BI: shared measures of grouped reports"

    company_id = fields.Many2one("res.company", readonly=True)
    harvest_year = fields.Integer(readonly=True, aggregator=None)
    cycle_count = fields.Integer("Crop cycles", readonly=True)
    area_ha = fields.Float("Cultivated area (ha)", digits=(16, 4), readonly=True)
    harvested_qty = fields.Float("Harvested", readonly=True)
    revenue = fields.Float(readonly=True)
    cost_input = fields.Float("Inputs", readonly=True)
    cost_labour = fields.Float("Labour", readonly=True)
    cost_machine = fields.Float("Machines", readonly=True)
    cost_other = fields.Float("Other costs", readonly=True)
    cost_total = fields.Float("Variable costs", readonly=True)
    hours = fields.Float(readonly=True)
    margin = fields.Float("Contribution margin", readonly=True)
    # Ratios are only correct per row (weighted by area); they are not summed.
    yield_per_ha = fields.Float("Yield per ha", readonly=True, aggregator=None)
    revenue_per_ha = fields.Float("Revenue per ha", readonly=True, aggregator=None)
    cost_per_ha = fields.Float("Costs per ha", readonly=True, aggregator=None)
    margin_per_ha = fields.Float("Margin per ha", readonly=True, aggregator=None)
    hours_per_ha = fields.Float("Hours per ha", readonly=True, aggregator=None)

    _MEASURES = """
           COUNT(*) AS cycle_count,
           SUM(area_ha) AS area_ha,
           SUM(harvested_qty) AS harvested_qty,
           SUM(revenue) AS revenue,
           SUM(cost_input) AS cost_input, SUM(cost_labour) AS cost_labour,
           SUM(cost_machine) AS cost_machine, SUM(cost_other) AS cost_other,
           SUM(cost_total) AS cost_total, SUM(hours) AS hours, SUM(margin) AS margin,
           SUM(harvested_qty) / NULLIF(SUM(area_ha), 0) AS yield_per_ha,
           SUM(revenue) / NULLIF(SUM(area_ha), 0) AS revenue_per_ha,
           SUM(cost_total) / NULLIF(SUM(area_ha), 0) AS cost_per_ha,
           SUM(margin) / NULLIF(SUM(area_ha), 0) AS margin_per_ha,
           SUM(hours) / NULLIF(SUM(area_ha), 0) AS hours_per_ha"""


class FarmReportCropYear(models.Model):
    _name = "farm.report.crop.year"
    _inherit = ["farm.report.per.ha.mixin"]
    _description = "Farm BI: crop x harvest year"
    _auto = False
    _order = "harvest_year desc, margin_per_ha desc"

    crop_product_id = fields.Many2one("product.product", "Crop", readonly=True)
    production_system = fields.Selection(PRODUCTION_SYSTEMS, readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT ROW_NUMBER() OVER (ORDER BY company_id, harvest_year, crop_product_id,
                                          production_system) AS id,
                       company_id, harvest_year, crop_product_id, production_system, {self._MEASURES}
                  FROM ({cycle_sql(self.env)}) cyc
                 GROUP BY company_id, harvest_year, crop_product_id, production_system
            )""")


class FarmReportFieldYear(models.Model):
    _name = "farm.report.field.year"
    _inherit = ["farm.report.per.ha.mixin"]
    _description = "Farm BI: field x harvest year"
    _auto = False
    _order = "harvest_year desc, field_id"

    field_id = fields.Many2one("farm.field", "Field", readonly=True)
    field_area_ha = fields.Float("Field area (ha)", digits=(16, 4), readonly=True, aggregator="max")
    utilisation_pct = fields.Float("Utilisation (%)", readonly=True, aggregator=None,
                                   help="Cultivated area of all crop cycles in the year / field area. "
                                        "Above 100 % with several Sätze per bed.")
    margin_per_field_ha = fields.Float("Margin per field ha", readonly=True, aggregator=None)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT ROW_NUMBER() OVER (ORDER BY cyc.company_id, cyc.harvest_year, cyc.field_id) AS id,
                       cyc.company_id, cyc.harvest_year, cyc.field_id,
                       MAX(f.f_area) AS field_area_ha,
                       100.0 * SUM(cyc.area_ha) / NULLIF(MAX(f.f_area), 0) AS utilisation_pct,
                       SUM(cyc.margin) / NULLIF(MAX(f.f_area), 0) AS margin_per_field_ha,
                       {self._MEASURES}
                  FROM ({cycle_sql(self.env)}) cyc
                  JOIN (SELECT id AS fid, area_ha AS f_area FROM farm_field) f ON f.fid = cyc.field_id
                 GROUP BY cyc.company_id, cyc.harvest_year, cyc.field_id
            )""")
