{
    "name": "Farm BI",
    "author": "Eira-Systems",
    "website": "https://eira-systems.eu",
    "maintainer": "Eira-Systems",
    "version": "20.0.1.0.1",
    "category": "Inventory/Agriculture",
    "summary": "Contribution margin per crop cycle, crop, field and season: costs, labour, "
               "harvest and sales traced through harvest lots. Pivot/graph in Odoo and "
               "plain PostgreSQL views for external BI tools.",
    "description": "See README.md.",
    "license": "LGPL-3",
    "depends": ["farm_core", "sale_stock"],
    "data": [
        "security/ir.access.csv",
        "report/farm_report_views.xml",
    ],
    "installable": True,
    "application": False,
}
