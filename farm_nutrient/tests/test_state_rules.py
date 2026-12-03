from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.farm_core.tests.common import FarmCase
from odoo.addons.farm_nutrient.models.state_rules import BUNDESLAENDER


@tagged("post_install", "-at_install", "farm")
class TestStateFertilizerRules(FarmCase):

    def test_all_sixteen_states_are_available(self):
        self.assertEqual(len(BUNDESLAENDER), 16)
        self.assertEqual(len({code for code, _name in BUNDESLAENDER}), 16)

    def test_field_state_and_date_resolver(self):
        self.field.farm_bundesland = "SH"
        RuleSet = self.env["farm.nutrient.state.rule.set"]
        rule = RuleSet.create({
            "name": "SH source inventory",
            "state_code": "SH",
            "valid_from": date(2026, 1, 1),
            "valid_to": date(2026, 12, 31),
            "status": "research",
        })
        self.assertEqual(RuleSet._for_field_date(self.field, date(2026, 6, 1)), rule)
        self.assertFalse(RuleSet._for_field_date(self.field, date(2027, 1, 1)))

    def test_missing_field_state_has_no_resolved_rule(self):
        self.assertFalse(self.field.farm_bundesland)
        self.assertFalse(
            self.env["farm.nutrient.state.rule.set"]._for_field_date(self.field, date(2026, 6, 1))
        )

    def test_overlapping_state_sources_are_not_silently_selected(self):
        self.field.farm_bundesland = "NI"
        RuleSet = self.env["farm.nutrient.state.rule.set"]
        values = {
            "state_code": "NI",
            "valid_from": date(2026, 1, 1),
            "status": "research",
        }
        RuleSet.create(dict(values, name="Source A", valid_to=date(2026, 12, 31)))
        RuleSet.create(dict(values, name="Source B", valid_to=date(2026, 8, 31)))
        self.assertFalse(RuleSet._for_field_date(self.field, date(2026, 6, 1)))

    def test_source_verified_requires_traceable_metadata(self):
        with self.assertRaises(ValidationError):
            self.env["farm.nutrient.state.rule.set"].create({
                "name": "Incomplete source",
                "state_code": "BY",
                "valid_from": date(2026, 1, 1),
                "status": "source_verified",
            })
