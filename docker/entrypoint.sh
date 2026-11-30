#!/bin/bash
# Waits for PostgreSQL, creates and initialises the database on the first start
# (modules, German language, optional demo farm), then runs Odoo.
set -euo pipefail

: "${DB_HOST:=db}" "${DB_PORT:=5432}" "${DB_USER:=odoo}" "${DB_PASSWORD:=odoo}" "${DB_NAME:=farm}"
: "${FARM_MODULES:=l10n_de,farm_core,farm_crop_protection,farm_nutrient,farm_bi}"
: "${FARM_DEMO:=1}" "${FARM_LANG:=de_DE}"

export PGPASSWORD="$DB_PASSWORD"
DB_ARGS=(--db_host="$DB_HOST" --db_port="$DB_PORT" --db_user="$DB_USER" --db_password="$DB_PASSWORD")
ODOO=(python /opt/odoo/odoo-bin -c /etc/odoo/odoo.conf "${DB_ARGS[@]}")

if [ "${ODOO_PROXY_MODE:-0}" = "1" ]; then
    ODOO+=(--proxy-mode)
fi
if [ -n "${ODOO_MASTER_PASSWORD:-}" ]; then
    ODOO+=(--admin_passwd="$ODOO_MASTER_PASSWORD")
fi

echo "Waiting for PostgreSQL at $DB_HOST:$DB_PORT ..."
until pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" > /dev/null 2>&1; do sleep 2; done

installed() {
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -tAc \
        "SELECT 1 FROM ir_module_module WHERE name = 'farm_core' AND state = 'installed'" 2>/dev/null | grep -q 1
}

if ! installed; then
    modules="$FARM_MODULES"
    if [ "$FARM_DEMO" = "1" ]; then modules="$modules,farm_demo"; fi
    echo "Initialising database $DB_NAME with: $modules"
    "${ODOO[@]}" -d "$DB_NAME" -i "$modules" --load-language="$FARM_LANG" --stop-after-init
    if [ -n "$FARM_LANG" ]; then
        psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -qc \
            "UPDATE res_partner SET lang = '$FARM_LANG' WHERE id IN (SELECT partner_id FROM res_users)"
    fi
fi

exec "${ODOO[@]}" -d "$DB_NAME" --db-filter="^${DB_NAME}\$" "$@"
