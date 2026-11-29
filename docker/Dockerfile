# Odoo 20.0 Community + the farm modules, for test and demo instances.
FROM python:3.12-slim-bookworm

ARG ODOO_REF=20.0
ENV PYTHONUNBUFFERED=1 LANG=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
        git build-essential libpq-dev libldap2-dev libsasl2-dev libxml2-dev libxslt1-dev \
        libjpeg62-turbo-dev zlib1g-dev postgresql-client curl fonts-dejavu-core wkhtmltopdf \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 --branch "${ODOO_REF}" https://github.com/odoo/odoo.git /opt/odoo \
    && pip install --no-cache-dir -r /opt/odoo/requirements.txt requests \
    && useradd --create-home --home-dir /var/lib/odoo --shell /bin/bash odoo \
    && mkdir -p /etc/odoo /opt/farm && chown odoo /var/lib/odoo

COPY farm_core /opt/farm/farm_core
COPY farm_crop_protection /opt/farm/farm_crop_protection
COPY farm_nutrient /opt/farm/farm_nutrient
COPY farm_bi /opt/farm/farm_bi
COPY farm_demo /opt/farm/farm_demo
COPY docker/odoo.conf /etc/odoo/odoo.conf
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER odoo
VOLUME ["/var/lib/odoo"]
EXPOSE 8069
HEALTHCHECK --interval=30s --timeout=10s --start-period=600s --retries=5 \
    CMD curl -fs http://localhost:8069/web/login > /dev/null || exit 1
ENTRYPOINT ["/entrypoint.sh"]
