# GAP-03 — Landesdüngeverordnungen

**Status:** IN_PROGRESS — architecture and source inventory  
**Module:** `farm_nutrient`  
**Baseline:** Federal DüV rule set is versioned in `farm.nutrient.rule.set`. State-specific ordinances and nitrate-area delineations are not currently represented as independently versioned, source-traceable rule data.

## Objective

Apply the federal DüV baseline together with the applicable state-level rules for the Bundesland and date of the field/application. State-level requirements must remain distinct from federal requirements and from the designation of a field as a nitrate-polluted area.

## Existing implementation confirmed on main

- `farm_nutrient/models/rules.py`: versioned federal rule set, crop values and blackout periods.
- `farm_nutrient/data/duev_2020_rules.xml`: federal DüV baseline, including federal blackout periods.
- `farm_nutrient/models/field.py`: a manually maintained Boolean `farm_nitrate_area`; no Bundesland identifier or source/version metadata.
- `farm_nutrient/models/plan.py`: snapshots federal rule-set values into a fertilizer requirement.
- `farm_nutrient/models/application.py`: evaluates federal blackout rules and nitrate-area checks, but cannot resolve a state ordinance from field geography.
- `farm_nutrient/README.md`: explicitly says state rules are not included. It contains a Schleswig-Holstein enforcement note that must not be generalized to other Länder.

## Required state coverage inventory

The following is a work-tracking inventory, not a legal conclusion. Each state remains uncovered until an official current source, effective date, geographic scope, and relevant provisions have been checked.

| Bundesland | Official ordinance/source | Effective period | Nitrate-area delineation | Rule extraction | Validation |
|---|---|---|---|---|---|
| Baden-Württemberg | OPEN | OPEN | OPEN | OPEN | OPEN |
| Bayern | OPEN | OPEN | OPEN | OPEN | OPEN |
| Berlin | OPEN | OPEN | OPEN | OPEN | OPEN |
| Brandenburg | OPEN | OPEN | OPEN | OPEN | OPEN |
| Bremen | OPEN | OPEN | OPEN | OPEN | OPEN |
| Hamburg | OPEN | OPEN | OPEN | OPEN | OPEN |
| Hessen | OPEN | OPEN | OPEN | OPEN | OPEN |
| Mecklenburg-Vorpommern | OPEN | OPEN | OPEN | OPEN | OPEN |
| Niedersachsen | OPEN | OPEN | OPEN | OPEN | OPEN |
| Nordrhein-Westfalen | OPEN | OPEN | OPEN | OPEN | OPEN |
| Rheinland-Pfalz | OPEN | OPEN | OPEN | OPEN | OPEN |
| Saarland | OPEN | OPEN | OPEN | OPEN | OPEN |
| Sachsen | OPEN | OPEN | OPEN | OPEN | OPEN |
| Sachsen-Anhalt | OPEN | OPEN | OPEN | OPEN | OPEN |
| Schleswig-Holstein | OPEN | OPEN | OPEN | OPEN | OPEN |
| Thüringen | OPEN | OPEN | OPEN | OPEN | OPEN |

## Data and evaluation requirements

A state rule set must carry at least:
- Bundesland code and human-readable name;
- valid-from and valid-to dates;
- official source URL and exact provision/section;
- source publication/version date and date last verified;
- geographic scope (state-wide or an explicitly defined zone);
- review state (draft, verified, superseded);
- structured rule values and/or restrictions, with units and applicability conditions.

Selection must be deterministic for the field and the relevant legal date. Overlapping active versions, missing state identity, missing source metadata, or absent coverage must be visible and must never be represented as a verified state-law assessment.

Nitrate-area status must be sourced and dated separately from the existence of a state ordinance. A state-wide rule set must not imply that every field is in a nitrate area.

## Implementation sequence

1. Add Bundesland identity to the field/bed data model.
2. Add versioned state-rule-set and source/provision records.
3. Add deterministic resolver for state + date; test boundaries and overlaps.
4. Expose coverage/verification status in DBE and fertilizer checks. Unknown state coverage must be explicit.
5. Add structured state-specific restrictions only after their official source and interpretation are reviewed.
6. Add fixtures and tests for each implemented rule; keep legal-source checks out of network-dependent CI.
7. Validate selected state cases with an agricultural legal/advisory specialist before marking them validated.

## Non-goals / safeguards

- Do not invent a state API or assume a common national interface.
- Do not infer a Bundesland from language, customer name, or a coarse location.
- Do not copy federal thresholds into a state rule set and label them state law.
- Do not generalize Schleswig-Holstein enforcement practice to other states.
- Do not turn missing source data into a green compliance result.

## Acceptance

- Every implemented rule has an official source, provision, effective period, geography, unit, and regression tests.
- Resolver handles state and date boundaries, superseded versions, and missing/overlapping coverage.
- The UI and server-side evaluation distinguish federal checks from state-law coverage.
- Unknown or unverified state rules remain visibly unknown.
- Odoo 20 Community CI is green.
- External validation is recorded; no automatic merge.
