# GAP-04 — ENDO-SH / DBE and fertilizer documentation

**Status:** implementation audit / specification in progress  
**Repository area:** `farm_nutrient`  
**Last reviewed:** 2026-12-03

## Objective

Complete the chain from fertilizer product master data, through the statutory
Düngebedarfsermittlung (DBE), to individual fertilizer application records and
the annual Anlage 5 summary. Prepare the data model for ENDO-SH exchange, but
do not claim an ENDO-SH integration until the official interface, schema,
authentication and acceptance process have been obtained and tested.

The application currently documents ENDO-SH as an open item: the roadmap says
that reporting of DBE and fertilizer documentation is pending access to
ENDO-SH fields/format. This is a genuine external dependency, not a missing
endpoint that can safely be guessed.

## Existing implementation — verified against main

### Product master (`farm_nutrient/models/product.py`)

Existing fertilizer-specific data includes:
- fertilizer kind;
- total N, available-N percentage, NH4-N, P2O5 and K2O per product unit;
- organic-production permission;
- dry matter, BioAbfV flags and a quality-document reference;
- DüV crop code and P2O5 removal factor.

**Observed limitation:** nutrient composition and quality evidence are entered as
product fields. The model has no structured, dated analysis/quality-document
record, no issuer/laboratory, sample or batch linkage, no source URL/file
metadata, and no explicit verification state. A free-text quality reference
cannot establish which analysis was valid for a particular delivery.

### DBE / fertilizer requirement (`farm_nutrient/models/plan.py`)

Existing DBE records are per crop cycle and include field/bed, area, date,
versioned DüV rule set, crop value, yield and Nmin inputs, soil humus,
previous organic N, compost history, crop-residue deduction, cover surcharge,
later surcharge with reason, phosphate requirement, calculated N/P results,
approval user and timestamp.

The rule set and crop values are versioned data. The model documentation says
that approved requirements retain the rule set and copies of the values used.
The UI exposes draft/approved/cancelled states and recalculation while draft.

**Audit questions to close in implementation:**
- Verify exactly which input and calculated values are frozen at approval,
  including all related records and any later rule/source edits.
- Ensure an approved DBE has explicit provenance for each material input
  (own sample, authority publication, comparable site, previous-year records,
  advisory value or manual override), not merely a free-text citation.
- Ensure the report is reproducible: rule-set version, crop-value row,
  source documents, calculation date, approving user and calculation inputs.
- Identify and report incomplete or contradictory inputs rather than presenting
  a numeric result as complete.

### Nmin reference data (`farm_nutrient/models/nmin_reference.py`)

Published Nmin references currently carry region, type, publication name,
date, crop group, depth, value, URL and note. Own soil sample data takes
precedence over regional published values. The SH seed data cites LKSH
publications and dates.

**Observed limitation:** references do not yet have explicit publisher,
publication identifier, retrieval date, checksum/attachment, review state or
validity interval. These fields may be required for robust source governance.

### Application records and annual summary

The module creates immutable/read-only fertilizer application records from
confirmed measures, including product, quantity, unit, nutrient quantities,
field/bed/crop cycle, date, and late/reversed state. The Schlagpass includes
DBE and application information. Anlage 5 produces annual totals by field and
farm.

**Audit questions:** verify exact statutory record fields and retention,
correction/reversal semantics, export completeness, and whether source product
analysis can be traced to the batch/delivery actually applied.

## Gap register

| ID | Gap | Required result |
|---|---|---|
| G04-01 | Fertilizer analysis evidence is a free-text reference and product-level numbers | Structured dated analysis/quality evidence with issuer, document, validity, verification and nutrient values |
| G04-02 | Product composition can change over time | Preserve the composition actually used by each application; link delivery/batch evidence where available |
| G04-03 | DBE input provenance is uneven | Source/provenance for each material input and explicit manual override reason |
| G04-04 | Approval reproducibility needs verification | Immutable approval snapshot of inputs, computed outputs, rule version and source references |
| G04-05 | Reports do not yet establish complete evidence chain | DBE and fertilizer record exports include source/verification status and identifiers |
| G04-06 | ENDO-SH schema/interface unavailable | Obtain official specification and test credentials; then implement a versioned adapter and contract tests |
| G04-07 | External legal/advisory validation pending | Validate statutory completeness with Landwirtschaftskammer / competent advisory body |

## Implementation principles

1. **No invented ENDO-SH contract.** Do not create guessed field names, endpoints,
   payloads or authentication assumptions. Keep the adapter blocked until the
   official specification is available.
2. **Evidence is not compliance.** A document reference or user-entered value
   must not silently become verified. Distinguish missing, supplied, reviewed
   and verified evidence.
3. **Historical reproducibility.** An approved DBE or posted application must
   retain the values and rule/source versions used at the time. Later edits to
   product master data or legal tables must not rewrite history.
4. **No false-green output.** Incomplete source evidence or unresolved
   interpretation must remain visible in reports and exports.
5. **Compatibility first.** Extend the existing Odoo models and workflows;
   do not introduce a parallel fertilizer ledger or duplicate DBE workflow.
6. **Data minimisation.** Store only evidence and identifiers needed for
   traceability and the statutory purpose.

## Acceptance criteria

- [ ] Every fertilizer nutrient value used in an application is traceable to
  the product data and, where supplied, a dated quality analysis/document.
- [ ] Changes to product composition do not alter historical application
  nutrient totals.
- [ ] Approved DBE inputs, outputs, rule version and provenance are reproducible.
- [ ] Manual or advisory values carry source and reason; missing evidence is
  visibly marked.
- [ ] Application records preserve the legal record fields and correction
  history without destructive edits.
- [ ] Schlagpass and Anlage 5 exports expose relevant record identifiers and
  evidence status without claiming unverified compliance.
- [ ] Regression tests cover historical immutability, missing evidence,
  verification state, source changes and export content.
- [ ] ENDO-SH adapter contract tests are added only after the official schema
  and access are provided.
- [ ] All relevant CI jobs pass; PR remains Draft until then.

## External inputs required

- Official ENDO-SH interface/schema documentation and version.
- Test access / credentials and test environment, if ENDO-SH provides one.
- Current official instructions for which DBE and fertilizer-documentation
  fields are mandatory and which submission formats are accepted.
- Sample anonymised export or accepted submission for contract validation.
- Review from Landwirtschaftskammer or a qualified German fertilizer-law
  adviser for statutory completeness.

## Current decision

Proceed first with G04-01 through G04-05 inside the existing module. Treat
G04-06 as an integration discovery task, not as permission to guess an API.
No statutory threshold or legal interpretation is introduced by this
specification.


## Implementation progress (PR #4)

### G04-01 — structured fertilizer quality evidence (first slice)

Implemented on the feature branch:
- New `farm.fertilizer.analysis` model linked to a fertilizer product.
- Issuer/laboratory, document reference/date, validity dates, source URL and
  attached certificate file.
- Structured analysis values for total N, available N, NH4-N, P2O5, K2O and
  dry matter.
- Explicit workflow: draft → supplied → reviewed → verified. Submission
  requires a retained document or source reference; review/verification is
  restricted to stock managers; verified records cannot be edited.
- Product master can select a supporting analysis. This is evidence metadata
  only: it does not silently overwrite the operational nutrient values.
- Fertilizer application records copy the selected analysis identity and key
  evidence values at booking time, so later product-master selection changes
  do not rewrite the recorded reference.
- User/manager ACLs, configuration screen and regression tests added.

**Important boundary:** the selected analysis is not yet used to calculate the
fertilizer dose or nutrient quantities. The existing product master remains the
operational calculation source. The copied analysis values make the evidence
visible and auditable, but a separate reconciliation step is still required
before the system can assert that the master values match the certificate.

### Remaining before GAP-04 can be accepted

- [ ] Add delivery/batch-level linkage where products are received in varying
  compositions; product-level analysis is not sufficient for every material.
- [ ] Define reconciliation/approval of master nutrient values against the
  selected certificate, including unit and basis conversions (fresh matter,
  dry matter, kg, m³).
- [ ] Verify and harden the complete DBE approval snapshot and source lineage.
- [ ] Include evidence identifiers/status in all relevant exports and field
  passport output.
- [ ] Run the complete CI matrix and fix all failures.
- [ ] Validate statutory completeness with the competent German advisory body.
- [ ] Obtain ENDO-SH's official interface contract before implementing an
  integration adapter.
