{
    "name": "Farm Core",
    "author": "Eira-Systems",
    "website": "https://eira-systems.eu",
    "maintainer": "Eira-Systems",
    "version": "20.0.1.4.2",
    "category": "Inventory/Agriculture",
    "summary": "Vegetable production on standard Odoo: fields and beds as stock locations, "
               "crop cycles with analytic costs, field measures, harvest lots, soil samples, "
               "crop profiles, field tasks and quick registration",
    "description": "See README.md.",
    "license": "LGPL-3",
    "depends": [
        "stock_account",
        "project_stock_account",
        "hr_timesheet",
        "maintenance",
    ],
    "data": [
        "security/ir.access.csv",
        "security/farm_company_rules.xml",
        "data/farm_data.xml",
        "data/soil_lab_profile_data.xml",
        "views/farm_views.xml",
        "views/farm_phase1_views.xml",
        "report/field_passport_report.xml",
        "wizard/field_passport_views.xml",
        "wizard/soil_import_views.xml",
        "wizard/field_import_views.xml",
    ],
    "installable": True,
    "application": True,
    "assets": {
        # before everything else, so the fallback exists when Odoo's modules read it
        "web.assets_backend": [("prepend", "farm_core/static/src/js/clipboard_fallback.js")],
    },
}
