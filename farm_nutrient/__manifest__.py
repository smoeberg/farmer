{
    "name": "Farm Nutrient (DüV)",
    "author": "WM-group / Digi-consult",
    "version": "20.0.1.2.0",
    "category": "Inventory/Agriculture",
    "summary": "Fertilizer requirement (Düngebedarfsermittlung), checks on every fertilizer "
               "application, § 10 records and the Anlage 5 annual summary (German DüV)",
    "description": "See README.md.",
    "license": "LGPL-3",
    "depends": ["farm_core"],
    "data": [
        "security/ir.access.csv",
        "data/duev_2020_rules.xml",
        "data/duev_2020_crop_values.xml",
        "data/organic_associations.xml",
        "data/nmin_sh.xml",
        "views/nutrient_views.xml",
        "report/anlage5_report.xml",
        "report/nutrient_passport.xml",
    ],
    "installable": True,
    "application": False,
}
