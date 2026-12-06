{
    "name": "Farm Crop Protection",
    "author": "Eira-Systems",
    "website": "https://eira-systems.eu",
    "maintainer": "Eira-Systems",
    "version": "20.0.1.2.1",
    "category": "Inventory/Agriculture",
    "summary": "Plant protection on farm_core: BVL approval data, checks on every "
               "application, pre-harvest intervals, records and export (EU 2023/564)",
    "description": "See README.md.",
    "license": "LGPL-3",
    "depends": ["farm_core"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.access.csv",
        "security/farm_company_rules.xml",
        "data/ppp_data.xml",
        "wizard/ppp_export_views.xml",
        "views/ppp_views.xml",
        "views/ppp_passport.xml",
    ],
    "installable": True,
    "application": False,
}
