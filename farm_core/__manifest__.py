{
    "name": "Farm Core",
    "author": "WM-group / Digi-consult",
    "version": "20.0.1.2.0",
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
        "data/farm_data.xml",
        "views/farm_views.xml",
        "views/farm_phase1_views.xml",
        "report/field_passport_report.xml",
        "wizard/field_passport_views.xml",
    ],
    "installable": True,
    "application": True,
}
