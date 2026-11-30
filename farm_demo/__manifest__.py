{
    "name": "Farm Demo Data",
    "author": "Eira-Systems",
    "website": "https://eira-systems.eu",
    "maintainer": "Eira-Systems",
    "version": "20.0.1.0.1",
    "category": "Inventory/Agriculture",
    "summary": "Example vegetable farm for trying the farm modules: fields, beds, crops, "
               "a booked 2026 season with fertilizer requirements, work, harvests and sales, "
               "and a planned 2027 season. Do not install in production.",
    "description": "See README.md.",
    "license": "LGPL-3",
    "depends": ["farm_core", "farm_crop_protection", "farm_nutrient", "farm_bi"],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
