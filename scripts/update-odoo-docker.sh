#!/bin/bash
# Updates the farm modules in an Odoo instance that runs on the official odoo image
# with an extra-addons folder (e.g. /root/odoo-docker). Run from anywhere:
#   /root/farmer/scripts/update-odoo-docker.sh            # defaults below
#   ADDONS=/srv/odoo/addons DB=farm CONTAINER=odoo /root/farmer/scripts/update-odoo-docker.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
: "${ADDONS:=/root/odoo-docker/odoo-addons}"     # host folder mounted as /mnt/extra-addons
: "${CONTAINER:=odoo-web}"
: "${DB_CONTAINER:=odoo-db}"
: "${DB:=farmer-test}"
: "${DB_HOST:=db}" "${DB_USER:=odoo}" "${DB_PASSWORD:=odoo}"
: "${MODULES:=farm_core farm_crop_protection farm_nutrient farm_bi}"

echo "== git pull ($REPO)"
git -C "$REPO" pull --ff-only

echo "== copy modules to $ADDONS"
for m in $MODULES; do
    rm -rf "${ADDONS:?}/$m"
    cp -r "$REPO/$m" "$ADDONS/"
done

sql() { docker exec "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB" -tAc "$1"; }
installed=$(sql "SELECT string_agg(name, ',') FROM ir_module_module WHERE state = 'installed' AND name LIKE 'farm%'")
list=$(echo $MODULES | tr ' ' ',')
if [ -n "$installed" ]; then
    echo "== update $installed in $DB"
    action=(-u "$installed")
else
    echo "== install $list in $DB"
    action=(-i "l10n_de,$list")
fi
docker exec "$CONTAINER" odoo -c /etc/odoo/odoo.conf --db_host="$DB_HOST" --db_user="$DB_USER" \
    --db_password="$DB_PASSWORD" -d "$DB" "${action[@]}" --stop-after-init --no-http

echo "== restart $CONTAINER"
docker restart "$CONTAINER" > /dev/null

sql "SELECT name, state, latest_version FROM ir_module_module WHERE name LIKE 'farm%' ORDER BY name"
echo "Done. Reload the browser with Ctrl+Shift+R."
