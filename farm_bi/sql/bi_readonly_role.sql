-- Read-only role for external BI tools (Power BI, Metabase, Superset, Excel ...).
-- Run as a PostgreSQL superuser on the Odoo database. Replace the password.
-- The role can read the farm BI views and the dimension tables they reference,
-- nothing else, and cannot write.

CREATE ROLE farm_bi_reader LOGIN PASSWORD 'change-me' NOSUPERUSER NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE current_database_placeholder TO farm_bi_reader;  -- replace with the database name
GRANT USAGE ON SCHEMA public TO farm_bi_reader;

-- Facts (views created by farm_bi)
GRANT SELECT ON farm_report_cost, farm_report_sale, farm_report_cycle,
                farm_report_crop_year, farm_report_field_year TO farm_bi_reader;

-- Dimensions: names for the ids in the views
GRANT SELECT ON farm_field, farm_bed, farm_crop_cycle, farm_crop_batch,
                product_product, product_template, res_partner, res_company,
                hr_employee, stock_lot TO farm_bi_reader;

-- Note: product_template.name and similar translatable columns are JSONB in Odoo,
-- e.g. name->>'de_DE'. hr_employee contains personal data; drop it from the grant
-- if the BI users should not see employee names.
