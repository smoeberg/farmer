"""Multi-company security regression tests for farm-owned records."""
from odoo.tests import tagged

from .common import FarmCase


@tagged("post_install", "-at_install", "farm")
class TestCompanyIsolation(FarmCase):

    def test_company_b_records_are_not_visible_to_company_a_user(self):
        company_b = self.env["res.company"].create({
            "name": "Farm security test B",
            "currency_id": self.company.currency_id.id,
        })
        # Installing stock creates the company's default warehouse. Reuse it
        # rather than creating a duplicate with the same (name, company) key.
        warehouse_b = self.env["stock.warehouse"].search(
            [("company_id", "=", company_b.id)], limit=1
        )
        self.assertTrue(warehouse_b, "Company B must have its default warehouse")
        field_b = self.env["farm.field"].create({
            "name": "Company B field",
            "field_number": "B-001",
            "warehouse_id": warehouse_b.id,
            "area_ha": 1.0,
        })
        bed_b = self.env["farm.bed"].create({
            "field_id": field_b.id,
            "name": "Company B bed",
            "bed_number": "1",
            "area_ha": 1.0,
        })
        cycle_b = self.env["farm.crop.cycle"].create({
            "bed_id": bed_b.id,
            "product_id": self.carrot.id,
            "harvest_year": 2027,
            "area_ha": 1.0,
        })
        measure_b = self.env["farm.measure"].create({
            "company_id": company_b.id,
            "measure_type": "other",
        })
        line_b = self.env["farm.measure.line"].create({
            "measure_id": measure_b.id,
            "crop_cycle_id": cycle_b.id,
            "area_ha": 1.0,
        })
        harvest_b = self.env["farm.harvest"].create({
            "crop_cycle_id": cycle_b.id,
            "date": "2026-12-01",
            "quantity": 1.0,
        })
        sample_b = self.env["farm.soil.sample"].create({
            "name": "B-SAMPLE-001",
            "field_id": field_b.id,
            "sample_date": "2026-12-01",
        })

        user = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Farm company A operator",
            "login": "farm-company-a-security-test",
            "company_id": self.company.id,
            "company_ids": [(6, 0, [self.company.id])],
            "group_ids": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("stock.group_stock_user").id,
            ])],
        })
        scoped = self.env["farm.field"].with_user(user).with_context(
            allowed_company_ids=[self.company.id]
        )
        self.assertTrue(
            scoped.search([("id", "=", self.field.id)]),
            "The user must retain access to records in their own company",
        )

        checks = (
            ("farm.field", field_b),
            ("farm.bed", bed_b),
            ("farm.crop.cycle", cycle_b),
            ("farm.measure", measure_b),
            ("farm.measure.line", line_b),
            ("farm.harvest", harvest_b),
            ("farm.soil.sample", sample_b),
        )
        for model_name, record in checks:
            with self.subTest(model=model_name):
                visible = self.env[model_name].with_user(user).with_context(
                    allowed_company_ids=[self.company.id]
                ).search([("id", "=", record.id)])
                self.assertFalse(
                    visible,
                    "%s exposed a record owned by a company outside the user's allowed companies"
                    % model_name,
                )
