# Odoo-datamodel: grøntsagsproduktion

Nedenfor er en konkret første datamodel, som kan bruges som grundlag for et Odoo-modul. Den adskiller **faste stamdata**, **planer** og **faktiske registreringer**. Det gør det muligt at planlægge på forhånd uden at miste historikken, når virkeligheden ændrer sig.

Modelnavnene er forslag. De tekniske Odoo-navne skal tilpasses den Odoo-version og de apps, I vælger.

## 1. Sammenhæng mellem modellerne

```mermaid
erDiagram
    FARM_PROPERTY ||--o{ FARM_FIELD : indeholder
    FARM_FIELD ||--o{ FARM_BED : opdeles_i
    FARM_BED ||--o{ FARM_SOIL_SAMPLE : har
    FARM_BED ||--o{ FARM_CROP_CYCLE : dyrkes_paa
    FARM_CROP ||--o{ FARM_CROP_VARIETY : har_sorter
    FARM_CROP_CYCLE }o--|| FARM_CROP_VARIETY : bruger
    FARM_CROP_CYCLE ||--o{ FARM_PLAN_TASK : planlaegger
    FARM_CROP_CYCLE ||--o{ FARM_ACTIVITY : registrerer
    FARM_CROP_CYCLE ||--o{ FARM_FERTILIZER_PLAN : har
    FARM_FERTILIZER_PLAN ||--o{ FARM_FERTILIZER_LINE : indeholder
    FARM_CROP_CYCLE ||--o{ FARM_HARVEST : giver
    FARM_ACTIVITY }o--o| PRODUCT_PRODUCT : forbruger
    FARM_HARVEST }o--o| PRODUCT_PRODUCT : opretter
```

Odoo har allerede modeller for produkter, lager, indkøb, fakturering og medarbejdere. Landbrugsmodulet bør så vidt muligt **henvise til** disse frem for at oprette parallelle produkt- og økonomisystemer.

## 2. Stamdata

### `farm.property` — ejendom eller driftsenhed

Samler ejendommens oplysninger og gør det muligt at have flere ejendomme i samme Odoo-database.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Ejendommens navn |
| `company_id` | Many2one → `res.company` | Odoo-virksomhed |
| `partner_id` | Many2one → `res.partner` | Ejer eller kontakt |
| `field_ids` | One2many → `farm.field` | Ejendommens markstykker |
| `currency_id` | Related | Normalt virksomhedens valuta |
| `active` | Boolean | Arkivering |

### `farm.field` — markstykke

Et større areal, som kan være opdelt i flere bede.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Navn eller marknummer |
| `property_id` | Many2one → `farm.property` | Ejendom |
| `area` | Float | Areal |
| `area_uom_id` | Many2one → `uom.uom` | Fx m² eller ha |
| `field_type` | Selection | Friland, tunnel, drivhus, andet |
| `soil_type_id` | Many2one → `farm.soil.type` | Jordtype |
| `geometry` | Geo-felt eller separat kortintegration | Polygon/GPS, hvis understøttet |
| `bed_ids` | One2many → `farm.bed` | Bede i markstykket |
| `active` | Boolean | Arkivering |

### `farm.bed` — bed

Den mindste praktiske enhed for dyrkningsplan og registrering. Et bed hører til ét markstykke.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Fx “Tunnel 1, bed 4” |
| `field_id` | Many2one → `farm.field` | Overordnet markstykke |
| `area` | Float | Bedets dyrkningsareal |
| `area_uom_id` | Many2one → `uom.uom` | Arealenhed |
| `width` / `length` | Float | Valgfrit, nyttigt ved faste bede |
| `soil_sample_ids` | One2many → `farm.soil.sample` | Jordprøver |
| `crop_cycle_ids` | One2many → `farm.crop.cycle` | Dyrkningsforløb |
| `active` | Boolean | Arkivering |

**Kontrol:** Bedets areal bør ikke overstige markstykkets areal uden en advarsel. Systemet skal tillade, at et bed ikke er i brug i alle sæsoner.

### `farm.soil.type` — jordtype

Et simpelt opslagsregister til jordtyper. Det kan senere udvides med lokale klassifikationer.

| Felt | Type |
|---|---|
| `name` | Char |
| `description` | Text |
| `active` | Boolean |

### `farm.soil.sample` — jordprøve

Hver prøve er en særskilt, dateret post. Redigér ikke en gammel prøve, når en ny analyse kommer.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Prøve-ID |
| `bed_id` | Many2one → `farm.bed` | Prøveområde |
| `sample_date` | Date | Dato taget |
| `laboratory_id` | Many2one → `res.partner` | Laboratorium, hvis relevant |
| `depth_cm` | Float | Prøvedybde |
| `ph_value` | Float | pH |
| `organic_matter` | Float | Organisk stof |
| `n_value`, `p_value`, `k_value` | Float | Analyseværdier |
| `ca_value`, `mg_value`, `s_value` | Float | Valgfrie næringsstoffer |
| `value_unit` | Many2one → `uom.uom` eller kontrolleret valg | Enhed skal være tydelig |
| `analysis_method` | Char/Selection | Metode, hvis oplyst |
| `report_attachment_ids` | Many2many → `ir.attachment` | Laboratorierapport |
| `state` | Selection | Kladde, godkendt, erstattet |
| `supersedes_id` | Many2one → `farm.soil.sample` | Forbinder evt. erstattet prøve |

**Vigtig regel:** Værdier skal gemmes sammen med enhed og analysemetode. Systemet må ikke sammenligne fx mg/kg med kg/ha, som om det var samme måling.

## 3. Afgrøder og sæson

### `farm.crop` — afgrødeart

Eksempelvis gulerod, salat eller tomat.

| Felt | Type |
|---|---|
| `name` | Char |
| `crop_group_id` | Many2one → `farm.crop.group` |
| `botanical_name` | Char, valgfrit |
| `rotation_family` | Many2one → `farm.rotation.family` |
| `description` | Text |
| `active` | Boolean |

### `farm.crop.variety` — sort eller dyrkningsprofil

Sort og dyrkningsform bør kunne adskilles. En tomatsort i drivhus kan kræve en anden profil end samme type på friland.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Sort/profilnavn |
| `crop_id` | Many2one → `farm.crop` | Afgrødeart |
| `production_system` | Selection | Friland, tunnel, drivhus mv. |
| `seed_product_id` | Many2one → `product.product` | Frøprodukt fra Odoo, hvis relevant |
| `plant_product_id` | Many2one → `product.product` | Planteprodukt, hvis relevant |
| `target_yield` | Float | Forventet udbytte |
| `yield_uom_id` | Many2one → `uom.uom` | Fx kg |
| `cycle_days` | Integer | Vejledende dyrkningslængde |
| `tasks_template_ids` | One2many → `farm.crop.task.template` | Standardopgaver |
| `active` | Boolean | Arkivering |

### `farm.nutrient.requirement` — afgrødens behov

Gem behov separat fra afgrøden, så anbefalingerne kan være forskellige efter dyrkningsform eller udbyttemål.

| Felt | Type |
|---|---|
| `crop_variety_id` | Many2one → `farm.crop.variety` |
| `nutrient` | Selection: N, P, K, Ca, Mg, S |
| `minimum_value` | Float, hvis fagligt grundlag findes |
| `target_value` | Float, hvis fagligt grundlag findes |
| `maximum_value` | Float, hvis relevant |
| `uom_id` | Many2one → `uom.uom` |
| `basis` | Selection: pr. ha, pr. m², pr. forventet udbytte mv. |
| `valid_from` / `valid_to` | Date |
| `source_reference` | Char/Text |
| `region_id` | Valgfri reference til område |

Anbefalingsværdier bør have kilde, gyldighed og geografisk område. Brug ikke standardtal som om de var universelle.

### `farm.crop.cycle` — dyrkningsforløb

Den centrale post, som forbinder bed, afgrøde og sæson.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Fx “Gulerod – bed 4 – 2027” |
| `bed_id` | Many2one → `farm.bed` | Dyrkningssted |
| `crop_variety_id` | Many2one → `farm.crop.variety` | Afgrøde/sort |
| `season_year` | Integer | Produktionsår |
| `area` | Float | Faktisk planlagt areal |
| `area_uom_id` | Many2one → `uom.uom` | Arealenhed |
| `planned_sow_date` | Date | Plan |
| `actual_sow_date` | Date | Faktisk dato |
| `planned_plant_date` | Date | Plan |
| `actual_plant_date` | Date | Faktisk dato |
| `planned_harvest_start` | Date | Plan |
| `actual_harvest_end` | Date | Faktisk dato |
| `previous_cycle_id` | Many2one → `farm.crop.cycle` | Forrige afgrøde på bedet |
| `expected_yield` | Float | Forventet mængde |
| `expected_yield_uom_id` | Many2one → `uom.uom` | Enhed |
| `analytic_account_id` | Many2one → Odoos analytiske konto | Økonomisk spor |
| `state` | Selection | Kladde, planlagt, aktiv, høstet, afsluttet, annulleret |

Et dyrkningsforløb skal kunne oprettes flere gange på samme bed i samme år, fx salat efterfulgt af spinat. Kontroller derfor datooverlap, men lad brugeren bekræfte eller forklare tilladte overlap.

## 4. Planlagte opgaver og faktisk arbejde

### `farm.plan.task` — planlagt opgave

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Fx såning eller lugning |
| `crop_cycle_id` | Many2one → `farm.crop.cycle` | Tilhørende forløb |
| `planned_date` | Date/Datetime | Planlagt tidspunkt |
| `activity_type` | Selection/Many2one | Såning, vanding, høst mv. |
| `assigned_user_id` | Many2one → `res.users` | Ansvarlig |
| `state` | Selection | Planlagt, i gang, udført, udsat, annulleret |
| `activity_id` | Many2one → `farm.activity` | Faktisk registrering, når opgaven udføres |

### `farm.activity` — faktisk aktivitet

Dette er journalen over det, der rent faktisk skete.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Aktivitet |
| `crop_cycle_id` | Many2one → `farm.crop.cycle` | Dyrkningsforløb |
| `bed_id` | Related eller Many2one | Muliggør filtrering |
| `date_start` / `date_end` | Datetime | Faktisk tidspunkt |
| `activity_type` | Selection/Many2one | Såning, gødskning, vanding, høst mv. |
| `employee_id` | Many2one → `hr.employee` | Medarbejder |
| `duration_hours` | Float | Arbejdstid |
| `input_line_ids` | One2many → `farm.activity.input` | Forbrugte produkter |
| `note` | Text | Kommentar |
| `attachment_ids` | Many2many → `ir.attachment` | Billeder, dokumenter |

En udført aktivitet skal ikke ændre den oprindelige plan. Gem plan og udførelse særskilt, så I senere kan se afvigelser.

### `farm.activity.input` — forbrugt input

| Felt | Type | Bemærkning |
|---|---|---|
| `activity_id` | Many2one → `farm.activity` |
| `product_id` | Many2one → `product.product` |
| `quantity` | Float |
| `product_uom_id` | Many2one → `uom.uom` |
| `lot_id` | Many2one → `stock.lot`, valgfrit |
| `stock_move_id` | Many2one → `stock.move`, valgfrit |
| `unit_cost` | Related eller beregnet fra Odoo-lager/indkøb |

Knyt lagerforbrug til Odoos produkter og eventuelt lagerbevægelser. Undgå at føre ét separat lager i landbrugsmodulet.

## 5. Gødningsplan

### `farm.fertilizer.plan` — beregningsversion

En plan skal kunne revideres. Gem inputgrundlag, metode og beregningsdato, så et tidligere resultat kan forklares.

| Felt | Type | Bemærkning |
|---|---|---|
| `name` | Char | Fx “Gødningsplan – bed 4 – 2027 – v1” |
| `crop_cycle_id` | Many2one → `farm.crop.cycle` |
| `soil_sample_id` | Many2one → `farm.soil.sample` | Anvendt prøve |
| `calculation_date` | Date |
| `method_version` | Char | Version af beregningsmetode |
| `region_id` | Valgfri reference | Relevant område |
| `state` | Selection | Kladde, beregnet, godkendt, erstattet |
| `line_ids` | One2many → `farm.fertilizer.line` |
| `approved_by` | Many2one → `res.users` |
| `approved_date` | Datetime |

### `farm.fertilizer.line` — behov pr. næringsstof

| Felt | Type | Bemærkning |
|---|---|---|
| `plan_id` | Many2one → `farm.fertilizer.plan` |
| `nutrient` | Selection: N, P, K, Ca, Mg, S |
| `crop_requirement` | Float | Afgrødens behov |
| `soil_credit` | Float | Beregnet jordbidrag |
| `other_credits` | Float | Andre dokumenterede bidrag |
| `planned_supply` | Float | Planlagt tilførsel |
| `residual_need` | Float | Restbehov |
| `uom_id` | Many2one → `uom.uom` |
| `warning` | Text | Forklaring på advarsler |

### `farm.fertilizer.application` — konkret gødningsudbringning

Denne model holder **planlagt** gødskning adskilt fra **faktisk udbragt** gødning.

| Felt | Type |
|---|---|
| `crop_cycle_id` | Many2one → `farm.crop.cycle` |
| `activity_id` | Many2one → `farm.activity` |
| `product_id` | Many2one → `product.product` |
| `planned_quantity` | Float |
| `actual_quantity` | Float |
| `product_uom_id` | Many2one → `uom.uom` |
| `area_treated` | Float |
| `application_date` | Date |
| `nutrient_content_snapshot` | Felter/JSON | Gem produktindholdet, som det var ved brug |
| `lot_id` | Many2one → `stock.lot`, valgfrit |
| `state` | Selection | Planlagt, udført, annulleret |

**Beregningen bør som minimum følge denne struktur:**

`afgrødebehov − beregnet jordbidrag − øvrige dokumenterede bidrag = restbehov`

Derefter beregnes produktmængden ud fra produktets deklarerede indhold. Systemet bør ikke automatisk godkende en plan, hvis enheder, analysegrundlag eller nødvendige oplysninger mangler.

## 6. Høst og salg

### `farm.harvest` — høstregistrering

| Felt | Type | Bemærkning |
|---|---|---|
| `crop_cycle_id` | Many2one → `farm.crop.cycle` |
| `harvest_date` | Date |
| `quantity` | Float |
| `uom_id` | Many2one → `uom.uom` |
| `quality_grade` | Selection/Many2one |
| `waste_quantity` | Float |
| `product_id` | Many2one → `product.product` |
| `lot_id` | Many2one → `stock.lot` |
| `stock_move_id` | Many2one → `stock.move` |
| `sales_order_line_id` | Valgfri reference | Hvis høsten knyttes til en ordre |

En høstregistrering kan oprette eller øge lagerbeholdningen af et høstparti. Det giver sporbarhed fra afgrøde og bed til lagerparti og videre til salg.

## 7. Odoo-koblinger

| Landbrugsdata | Odoo-kobling |
|---|---|
| Gødning, frø, emballage | `product.product` og `product.template` |
| Lager og batchnumre | Inventory, `stock.lot`, `stock.move` |
| Indkøb | Purchase og leverandørfakturaer |
| Medarbejder og timer | Employees og evt. Timesheets |
| Opgaver og kalender | Project, Planning eller Calendar, afhængigt af jeres arbejdsgang |
| Omkostninger og salg | Accounting |
| Økonomi pr. bed/sæson | Analytisk konto eller analytiske dimensioner |
| Dokumenter og analyser | `ir.attachment` |
| Brugeradgang | Odoos grupper og adgangsregler |

Jeg vil anbefale, at **dyrkningsforløbet har en analytisk konto eller anden analytisk dimension**. Så kan udgifter til frø, gødning og arbejdstid samt indtægter fra høst følges pr. afgrøde og sæson.

## 8. Grundlæggende kontroller

1. Et bed skal tilhøre ét markstykke.
2. En jordprøve skal være dateret og have en enhed for hver måleværdi.
3. En planlagt gødningsberegning skal pege på den jordprøve og metodeversion, den brugte.
4. En udført aktivitet skal have dato, bed/dyrkningsforløb og ansvarlig bruger.
5. Registreret produktforbrug skal bruge Odoos produkt og en kompatibel enhed.
6. Høst og kassation skal være særskilte mængder.
7. Ændringer efter godkendelse bør skabe en ny version eller ændringshistorik — ikke overskrive det godkendte grundlag.
8. Advarsler skal forklare årsagen, fx “mangler jordprøve” eller “enhed kan ikke konverteres”, ikke blot vise et rødt ikon.

## 9. Forslag til første Odoo-version

Start med disse modeller:

- `farm.property`
- `farm.field`
- `farm.bed`
- `farm.soil.sample`
- `farm.crop`
- `farm.crop.variety`
- `farm.crop.cycle`
- `farm.plan.task`
- `farm.activity`
- `farm.activity.input`
- `farm.fertilizer.plan`
- `farm.fertilizer.line`
- `farm.harvest`

Vent med automatiske gødningsanbefalinger, plantebeskyttelsesregler og ISOBUS, til datagrundlaget og de relevante metoder er afklaret. I første version kan systemet samle jordprøver, planer, udført arbejde, lagerforbrug, høst og økonomi — og vise tydeligt, hvilke beregninger der er manuelle eller foreløbige.