{
    "name": "Farm Prototype A",
    "author": "WM-group / Digi-consult",
    "version": "20.0.1.1.0",
    "category": "Inventory/Agriculture",
    "summary": "Fields and beds as stock locations, crop cycles, grouped field measures "
               "with stock, timesheet and machine costs on the crop cycle's analytic account",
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
    ],
    "installable": True,
    "application": True,
}
