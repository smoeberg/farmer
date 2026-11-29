"""Demo farm "Gemüsehof Beispiel" built through the normal business methods
(confirm measures, harvests, deliveries), so every booking, analytic line,
record and report is produced exactly as in real use. Names and figures are
invented; DüV values come from the shipped rule set."""
import logging
from datetime import date, datetime

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    env["farm.demo.loader"].load()


class FarmDemoLoader(models.AbstractModel):
    _name = "farm.demo.loader"
    _description = "Farm demo data"

    @api.model
    def load(self):
        if self.env["ir.config_parameter"].sudo().get_str("farm_demo.loaded"):
            return False
        env = self.env
        kg = env.ref("uom.product_uom_kgm")
        m3 = env.ref("uom.product_uom_cubic_meter")
        units = env.ref("uom.product_uom_unit")
        warehouse = env["stock.warehouse"].search([("company_id", "=", env.company.id)], limit=1)
        stock = warehouse.lot_stock_id
        soil = {x: env.ref("farm_core.soil_type_" + x) for x in ("lehmiger_sand", "sandiger_lehm")}

        # ---------------------------------------------------------------- master data
        fields_ = {}
        for number, name, area, soil_key, system, nitrate in (
                ("016", "Am Graben", 2.684, "lehmiger_sand", "open_field", False),
                ("002", "Am Wald", 7.264, "sandiger_lehm", "open_field", True),
                ("030", "Folientunnel Hof", 0.5, "lehmiger_sand", "tunnel", False)):
            fields_[number] = env["farm.field"].create({
                "name": name, "field_number": number, "warehouse_id": warehouse.id, "area_ha": area,
                "soil_type_id": soil[soil_key].id, "production_system": system, "farm_nitrate_area": nitrate})
        beds = {}
        for number, parts in (("016", (0.6, 0.6, 0.7, 0.7)), ("002", (2.0, 2.5, 2.7)), ("030", (0.25, 0.25))):
            for i, area in enumerate(parts, start=1):
                beds["%s-%s" % (number, i)] = env["farm.bed"].create({
                    "field_id": fields_[number].id, "bed_number": str(i), "name": "%s-%s" % (number, i),
                    "area_ha": area})
        beds["016-4"].write({"farm_water_adjacent": True, "farm_water_distance_m": 5.0})

        def crop(name, eppo, duev, p_removal):
            return env["product.product"].create({
                "name": name, "type": "consu", "is_storable": True, "tracking": "lot", "uom_id": kg.id,
                "standard_price": 0.0, "farm_eppo_code": eppo, "farm_duev_code": duev,
                "farm_p2o5_removal_per_dt": p_removal})
        carrot = crop("Möhre Nantaise", "DAUCS", "moehren_wasch", 0.08)
        lettuce = crop("Kopfsalat", "LACSA", "salate_kopfsalat", 0.05)
        leek = crop("Porree", "ALLPO", "porree", 0.07)

        def item(name, uom, price, qty, **extra):
            prod = env["product.product"].create(dict({
                "name": name, "type": "consu", "is_storable": True, "uom_id": uom.id, "standard_price": price},
                **extra))
            env["stock.quant"].with_context(inventory_mode=True).create({
                "product_id": prod.id, "location_id": stock.id, "inventory_quantity": qty,
            }).action_apply_inventory()
            return prod
        kas = item("KAS 27 % N", kg, 0.42, 20000, farm_fertilizer_kind="mineral", farm_n_per_unit=0.27)
        slurry = item("Rindergülle", m3, 4.0, 400, farm_fertilizer_kind="liquid_manure", farm_n_per_unit=4.0,
                      farm_n_available_pct=60.0, farm_nh4_per_unit=2.0, farm_p2o5_per_unit=1.5,
                      farm_k2o_per_unit=5.0)
        seed = item("Möhrensaatgut (Einheit 1 Mio. Korn)", units, 180.0, 20)
        plants = item("Jungpflanzen Salat (1000 Stk.)", units, 38.0, 400)
        leek_plants = item("Jungpflanzen Porree (1000 Stk.)", units, 45.0, 400)

        hourly = env["hr.employee"].create([
            {"name": "Anna Becker", "hourly_cost": 18.0},
            {"name": "Piotr Nowak", "hourly_cost": 16.0}])
        anna, piotr = hourly
        Equip = env["maintenance.equipment"]
        tractor = Equip.create({"name": "Traktor Fendt 312", "farm_rate_basis": "hour", "farm_cost_rate": 38.0})
        spreader = Equip.create({"name": "Düngerstreuer", "farm_rate_basis": "ha", "farm_cost_rate": 12.0})
        Equip.create({"name": "Feldspritze 15 m", "farm_rate_basis": "ha", "farm_cost_rate": 25.0,
                      "farm_drift_class": "75"})
        hoe = Equip.create({"name": "Hackgerät", "farm_rate_basis": "ha", "farm_cost_rate": 30.0})

        profile = env["farm.crop.profile"].create({
            "name": "Möhre Freiland", "product_tmpl_id": carrot.product_tmpl_id.id, "production_system": "open_field",
            "expected_yield_per_ha": 60000, "cycle_days": 160, "harvest_start_offset": 130,
            "plant_family": "Apiaceae", "source": "Demo-Werte",
            "task_template_ids": [(0, 0, v) for v in (
                {"sequence": 1, "name": "Grunddüngung", "activity_type": "fertilize", "offset_days": -5,
                 "planned_hours_per_ha": 1.0},
                {"sequence": 2, "name": "Aussaat", "activity_type": "sowing", "offset_days": 0,
                 "planned_hours_per_ha": 2.0},
                {"sequence": 3, "name": "Hacken", "activity_type": "weeding", "offset_days": 30,
                 "planned_hours_per_ha": 6.0},
                {"sequence": 4, "name": "Ernte", "activity_type": "harvest", "offset_days": 130,
                 "planned_hours_per_ha": 40.0})]})

        # ---------------------------------------------------------------- soil samples
        def sample(name, bed_or_field, day, results):
            is_bed = bed_or_field._name == "farm.bed"
            rec = env["farm.soil.sample"].create({
                "name": name, "field_id": (bed_or_field.field_id if is_bed else bed_or_field).id,
                "bed_id": bed_or_field.id if is_bed else False, "sample_date": day, "depth_cm": "0-60",
                "result_ids": [(0, 0, {"analyte": a, "value": v, "unit": u, "lab_label": a.upper()})
                               for a, v, u in results]})
            rec.action_approve()
            return rec
        sample("LUFA-26-0311", beds["016-1"], date(2026, 3, 10),
               [("nmin", 35, "kg_ha"), ("humus", 2.1, "pct"), ("ph", 6.4, "none"),
                ("p2o5", 18, "mg_100g"), ("k2o", 14, "mg_100g")])
        sample("LUFA-26-0312", fields_["002"], date(2026, 3, 10),
               [("nmin", 40, "kg_ha"), ("humus", 1.8, "pct"), ("ph", 6.1, "none"),
                ("p2o5", 12, "mg_100g"), ("k2o", 11, "mg_100g")])

        # ---------------------------------------------------------------- season 2026
        Cycle = env["farm.crop.cycle"]
        batch = env["farm.crop.batch"].create({"name": "Salat 2026 Satz 1-2", "harvest_year": 2026,
                                               "product_id": lettuce.id})
        c_carrot = Cycle.create({"bed_id": beds["016-1"].id, "product_id": carrot.id, "harvest_year": 2026,
                                 "area_ha": 0.6, "profile_id": profile.id, "planned_plant_date": date(2026, 4, 10)})
        c_let1 = Cycle.create({"bed_id": beds["002-1"].id, "product_id": lettuce.id, "harvest_year": 2026,
                               "area_ha": 2.0, "crop_batch_id": batch.id, "planned_plant_date": date(2026, 4, 20),
                               "planned_end": date(2026, 6, 25)})
        c_let2 = Cycle.create({"bed_id": beds["002-1"].id, "product_id": lettuce.id, "harvest_year": 2026,
                               "area_ha": 2.0, "crop_batch_id": batch.id, "planned_plant_date": date(2026, 7, 1),
                               "planned_end": date(2026, 9, 5)})
        c_leek = Cycle.create({"bed_id": beds["002-2"].id, "product_id": leek.id, "harvest_year": 2026,
                               "area_ha": 2.5, "planned_plant_date": date(2026, 5, 10)})

        Plan = env["farm.nutrient.plan"]
        for cycle, day in ((c_carrot, date(2026, 3, 25)), (c_let1, date(2026, 4, 15)),
                           (c_let2, date(2026, 6, 26)), (c_leek, date(2026, 4, 20))):
            Plan.create({"crop_cycle_id": cycle.id, "date": day}).action_approve()

        reason = "Demo-Daten: nachträglich erfasst"

        def measure(kind, when, cycles, inputs=(), people=(), machines=()):
            m = env["farm.measure"].create({
                "measure_type": kind, "date_start": when,
                "line_ids": [(0, 0, {"crop_cycle_id": c.id, "area_ha": c.area_ha}) for c in cycles],
                "input_ids": [(0, 0, {"product_id": p.id, "dose_per_ha": d}) for p, d in inputs],
                "employee_line_ids": [(0, 0, {"employee_id": e.id, "hours": h}) for e, h in people],
                "equipment_line_ids": [(0, 0, {"equipment_id": q.id, "hours": h}) for q, h in machines],
                "nutrient_override_reason": reason,
            })
            m.action_confirm()
            return m
        measure("fertilize", datetime(2026, 4, 5, 8), c_carrot, [(kas, 300)], [(anna, 1.0)], [(spreader, 0)])
        measure("sowing", datetime(2026, 4, 10, 8), c_carrot, [(seed, 2.0)], [(anna, 3.0)], [(tractor, 2.5)])
        measure("weeding", datetime(2026, 5, 12, 7), c_carrot, (), [(anna, 4.0), (piotr, 4.0)], [(hoe, 0)])
        measure("fertilize", datetime(2026, 4, 25, 9), c_leek, [(slurry, 20)], [(piotr, 3.0)], [(tractor, 3.0)])
        measure("sowing", datetime(2026, 5, 10, 7), c_leek, [(leek_plants, 160)], [(anna, 20), (piotr, 20)],
                [(tractor, 6.0)])
        measure("fertilize", datetime(2026, 4, 18, 8), c_let1, [(kas, 150)], [(piotr, 2.0)], [(spreader, 0)])
        measure("sowing", datetime(2026, 4, 20, 7), c_let1, [(plants, 60)], [(anna, 16), (piotr, 16)],
                [(tractor, 4.0)])
        measure("fertilize", datetime(2026, 6, 28, 8), c_let2, [(kas, 150)], [(piotr, 2.0)], [(spreader, 0)])
        measure("sowing", datetime(2026, 7, 1, 7), c_let2, [(plants, 60)], [(anna, 16), (piotr, 16)],
                [(tractor, 4.0)])
        measure("weeding", datetime(2026, 7, 20, 7), c_leek | c_let2, (), [(piotr, 10.0)], [(hoe, 0)])
        # harvest work (labour and machines of the picks)
        for cycle, day, hours in ((c_let1, datetime(2026, 6, 20, 6), 160), (c_let2, datetime(2026, 8, 30, 6), 150),
                                  (c_carrot, datetime(2026, 9, 15, 6), 45), (c_leek, datetime(2026, 10, 20, 6), 90)):
            measure("other", day, cycle, (), [(anna, hours / 2), (piotr, hours / 2)], [(tractor, hours / 10)])

        Harvest = env["farm.harvest"]
        lots = {}
        for cycle, day, qty, final in ((c_let1, date(2026, 6, 20), 70000, True),
                                       (c_let2, date(2026, 8, 30), 62000, True),
                                       (c_carrot, date(2026, 9, 15), 21000, False),
                                       (c_carrot, date(2026, 9, 29), 15000, True),
                                       (c_leek, date(2026, 10, 20), 50000, False)):
            h = Harvest.create({"crop_cycle_id": cycle.id, "date": day, "quantity": qty, "is_final": final,
                                "quality": "Klasse I"})
            h.action_confirm()
            lots.setdefault(cycle, []).append(h.lot_id)

        markt = env["res.partner"].create({"name": "Großmarkt Hamburg (Demo)", "is_company": True})
        bio = env["res.partner"].create({"name": "Bioladen Grünzeug (Demo)", "is_company": True})

        def sell(partner, product, lot, qty, price):
            order = env["sale.order"].create({
                "partner_id": partner.id,
                "order_line": [(0, 0, {"product_id": product.id, "product_uom_qty": qty, "price_unit": price})]})
            order.action_confirm()
            for picking in order.picking_ids:
                for move in picking.move_ids:
                    move.quantity = qty
                    move.move_line_ids.lot_id = lot
                    move.picked = True
                picking.button_validate()
            return order
        sell(markt, lettuce, lots[c_let1][0], 60000, 0.85)
        sell(bio, lettuce, lots[c_let2][0], 25000, 1.10)
        sell(markt, lettuce, lots[c_let2][0], 30000, 0.80)
        sell(markt, carrot, lots[c_carrot][0], 20000, 0.55)
        sell(bio, carrot, lots[c_carrot][1], 6000, 0.95)
        sell(markt, leek, lots[c_leek][0], 30000, 0.90)

        env["farm.nutrient.annual"].create({"year": 2026}).action_compute()

        # ---------------------------------------------------------------- season 2027 (planned)
        c27 = Cycle.create({"bed_id": beds["016-3"].id, "product_id": carrot.id, "harvest_year": 2027,
                            "area_ha": 0.7, "profile_id": profile.id, "planned_plant_date": date(2027, 4, 8)})
        c27.action_generate_tasks()
        Plan.create({"crop_cycle_id": c27.id, "date": date(2027, 3, 20)})
        Cycle.create({"bed_id": beds["002-1"].id, "product_id": lettuce.id, "harvest_year": 2027,
                      "area_ha": 2.0, "planned_plant_date": date(2027, 4, 22), "planned_end": date(2027, 6, 30)})

        self.env["ir.config_parameter"].sudo().set_str("farm_demo.loaded", fields.Datetime.to_string(
            fields.Datetime.now()))
        _logger.info("Farm demo data loaded")
        return True
