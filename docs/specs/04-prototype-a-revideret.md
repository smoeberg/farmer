# Revideret teknisk specifikation — Prototype A

Denne version indarbejder de otte modelrettelser og udvider prototypens testplan. Hovedprincippet er stadig: **Odoo ejer lager, timer og økonomi; landbrugsmodulet ejer bed-, afgrøde- og aktivitetsdata og forbinder dem med Odoo-posterne.**

## 1. Modeller i Prototype A

Prototype A omfatter disse egne modeller:

- `farm.field` — markstykke, udvidelse af `stock.location`
- `farm.bed` — bed, udvidelse af `stock.location`
- `farm.crop.cycle` — dyrkningsforløb
- `farm.measure` — én arbejdsgang/måling, fx gødskning
- `farm.measure.line` — fordeling af arbejdsgangen på dyrkningsforløb
- `farm.measure.employee.line` — person og vedkommendes egne timer
- `farm.measure.equipment.line` — maskine/redskab og anvendelsestid eller -mængde

Jordprøver, jordtyper og gødningsplaner tilføjes i efterfølgende faser. Afgrøder og sorter forbindes i første omgang til Odoos produktmodel.

## 2. Markstykke og bed som lokationer

### `farm.field`

Markstykket udvider `stock.location` og har lokationstypen `view`, så det kan fungere som en overordnet node i lokationshierarkiet uden selv at være en lagerbeholdning.

### `farm.bed`

Bedet udvider ligeledes `stock.location`. Det har blandt andet:

| Felt | Type |
|---|---|
| `field_id` | Many2one → `farm.field` |
| `area_ha` | Float |
| `bed_number` | Char |

**Hierarkiregel:** `field_id` styrer bedets lokationsforælder. Ændring af `field_id` skal opdatere `stock.location.location_id`. Direkte redigering af lokationens forælder skal enten afvises eller synkroniseres tilbage. Der må ikke eksistere to uafhængige hierarkier.

### Bedets `usage`: åbent prototypevalg

Valget af `stock.location.usage` for bedet skal afgøres gennem en test i den konkrete Odoo 20-instans. Det påvirker, om udbringning bliver behandlet som forbrug eller som lagerflytning.

Test som minimum **de lokationstyper, der er relevante i den valgte Odoo-konfiguration**, herunder `production` og `inventory`, og kontrollér:

- om beholdningen bliver liggende på bedet
- om bevægelsen værdiansættes korrekt
- hvilken modkonto eller bevægelsestype der anvendes
- om bevægelsen giver en analytisk omkostning på dyrkningsforløbet

Specifikationen fastlåser derfor ikke endnu én `usage`-værdi. Den skal vælges ud fra prototype A’s bogføringsresultat.

## 3. Dyrkningsforløb

### `farm.crop.cycle`

Dyrkningsforløbet forbinder afgrøde, sort, bed, høstår og økonomi.

| Felt | Type | Beskrivelse |
|---|---|---|
| `bed_id` | Many2one → `farm.bed` | Bed |
| `product_id` | Many2one → `product.product` | Afgrøde/sort; ingen separat template-reference |
| `crop_profile_id` | Many2one → `farm.crop.profile` | Dyrkningsprofil, når den introduceres |
| `harvest_year` | Integer | Høstår, ikke kalender-/sæsonår |
| `area_ha` | Float | Dyrket areal i hektar |
| `crop_batch_id` | Many2one → `farm.crop.batch`, valgfrit | Samler flere dyrkningsforløb i samme Satz |
| `analytic_account_id` | Many2one → Odoos analytiske konto | Oprettes automatisk |
| `state` | Selection | Kladde, planlagt, aktiv, høstet, afsluttet, annulleret |

**Afgrødedata fra første version:** Afgrødeproduktet skal kunne have en EPPO-kode. Plantebeskyttelsesprodukter skal kunne have et godkendelsesnummer, så senere lovpligtig dokumentation ikke kræver en datamodelændring. De relevante felter og datakilder skal kvalitetssikres før brug i compliance-kontroller.

### Satz-gruppering

Hvis et Satz kan omfatte flere bede, skal det modelleres som en gruppering — ikke som tekst på hvert dyrkningsforløb.

Foreslået `farm.crop.batch`:

- `name` eller Satz-nummer
- `harvest_year`
- `crop_product_id` eller afgrødeafgrænsning efter forretningsbehov
- `crop_cycle_ids`
- eventuelt mark/driftsenhed

Bekræft først med kunden, om et Satz altid svarer til ét bed. Hvis ikke, medtages denne model i den tidlige datamodel, selv om den ikke er del af den første bogføringsprototype.

## 4. Samlingsregistrering med målelinjer

Én `farm.measure` repræsenterer én arbejdsgang, som kan omfatte flere dyrkningsforløb — eksempelvis én gødningsudbringning på tre bede.

### `farm.measure`

| Felt | Type | Beskrivelse |
|---|---|---|
| `name` | Char | Målingens reference |
| `measure_type` | Selection | Fx gødskning, såning, plantebeskyttelse |
| `date_start` / `date_end` | Datetime | Udført tidspunkt |
| `line_ids` | One2many → `farm.measure.line` | Berørte dyrkningsforløb |
| `employee_line_ids` | One2many → `farm.measure.employee.line` | Medarbejdere og individuelle timer |
| `equipment_line_ids` | One2many → `farm.measure.equipment.line` | Traktor, redskab og øvrige maskiner |
| `picking_id` | Many2one → `stock.picking` | Oprettet lagerbevægelse, hvis relevant |
| `state` | Selection | Kladde, bekræftet, returneret |
| `note` | Text | Kommentar |

### `farm.measure.line`

Én linje pr. dyrkningsforløb, som arbejdsgangen omfatter.

| Felt | Type | Beskrivelse |
|---|---|---|
| `measure_id` | Many2one → `farm.measure` |
| `crop_cycle_id` | Many2one → `farm.crop.cycle` |
| `area_ha` | Float | Behandlet areal for dette forløb |
| `dose_per_ha` | Float | Dosis pr. hektar, hvor relevant |
| `dose_uom_id` | Many2one → `uom.uom` | Fx kg/ha eller l/ha |
| `total_quantity` | Float, beregnet | Samlet mængde til lagerbevægelse |
| `product_id` | Many2one → `product.product` | Inputprodukt, hvis relevant |

**Dosisregel:** Gem både dosis pr. hektar og samlet forbrug. For linjer med dosis beregnes samlet mængde som:

`dosis pr. ha × behandlet areal i ha = samlet mængde`

Systemet skal kontrollere kompatible enheder og gemme den anvendte konvertering.

### Medarbejderlinjer

`farm.measure.employee.line` knytter én medarbejder til målingen og gemmer vedkommendes egne timer. Bekræftelse opretter én tilsvarende Odoo-timeseddel/analytisk linje på det relevante dyrkningsforløbs analytiske konto.

Hvis en arbejdsgang omfatter flere dyrkningsforløb, skal arbejdstiden fordeles efter en eksplicit fordelingsregel. Standardreglen i prototype A kan være **arealvægtet fordeling**, men det skal være muligt at se den beregnede fordeling og eventuelle afrundingsrester.

### Maskinlinjer

`farm.measure.equipment.line` tillader flere maskiner eller redskaber pr. måling, fx traktor og grubber.

| Felt | Type |
|---|---|
| `measure_id` | Many2one → `farm.measure` |
| `equipment_id` | Many2one → `maintenance.equipment` |
| `hours` eller `area_ha` | Float |
| `cost_rate` | Float eller reference til konfiguration |
| `cost` | Beregnet |
| `analytic_account_id` | Many2one → Odoos analytisk konto |

Maskinomkostningen fordeles på dyrkningsforløbene efter den aftalte regel, som i prototype A som udgangspunkt er arealvægtet. Satsens kilde og fordelingsmetode skal kunne ses.

## 5. Odoo-poster, som målingen danner

Ved bekræftelse af en måling:

1. **Materialer:** Opret en `stock.picking` og tilhørende `stock.move` fra inputlageret til den valgte bed-lokation.
2. **Timer:** Opret timesedler/analytiske linjer pr. medarbejder på dyrkningsforløbenes analytiske konti.
3. **Maskiner:** Opret analytiske omkostningslinjer pr. maskinlinje og fordelt på dyrkningsforløbene.
4. **Sporing:** Gem referencerne mellem målingen og alle Odoo-poster, den har oprettet.

Bekræftelse skal være idempotent: gentagen bekræftelse må ikke skabe ekstra picking, timer eller omkostninger.

## 6. Annullering efter bekræftelse

En bekræftet lagerbevægelse må ikke blot slettes eller sættes tilbage til kladde. Annullering skal:

1. Oprette en **returpicking** med reference til den oprindelige picking.
2. Modpostere analytiske linjer og timesedler, hvor Odoos posttype tillader det.
3. Bevare den oprindelige måling og de oprindelige poster i historikken.
4. Markere målingen som returneret/annulleret og gemme tidspunkt, bruger og begrundelse.

Hvis timeregistrering eller analytiske linjer ikke kan tilbageføres direkte i målversionen, skal modulet oprette tydelige modposteringer i stedet for at slette historikken.

## 7. Høstsporing

Høst fra en bed-lokation til høstlageret skal oprettes som lagerbevægelse. Prototypen skal verificere, at:

- høstlageret får den korrekte beholdning
- der oprettes eller knyttes et `stock.lot`
- lot-sporbarheden forbinder høstpartiet tilbage til bedet og dyrkningsforløbet

Kassation skal i den senere høstfunktion håndteres via `stock.scrap`, ikke via en parallel kassationsmængde, der ikke påvirker lageret.

## 8. Prototype A’s testplan

### Test 1 — Lokationstype og forbrug

- Opret mark som `view`-lokation og bed som barn.
- Afprøv de mulige bed-`usage`-værdier, der er relevante i Odoo 20-testinstansen.
- Udbring et lagerført input til bedet.
- Kontroller beholdning, værdiansættelse, modkonto og analytisk omkostning.
- Vælg først bedets endelige `usage`, når resultatet er dokumenteret.

### Test 2 — Samlingsmåling over tre dyrkningsforløb

- Opret én måling med linjer for tre dyrkningsforløb og forskellige arealer.
- Bekræft målingen.
- Kontroller, at lagerforbruget svarer til summen af linjerne.
- Kontroller, at timer og maskinomkostninger fordeles efter areal, inklusive afrunding.
- Bekræft målingen igen, og verificér, at der ikke oprettes dubletter.

### Test 3 — Individuelle medarbejdertimer og flere maskiner

- Registrer mindst to medarbejdere med forskellige timetal.
- Registrer traktor og redskab som separate udstyrslinjer.
- Kontroller, at de analytiske linjer bruger de individuelle timer og korrekte udstyrssatser.

### Test 4 — Dosis pr. hektar

- Indtast dosis pr. ha og behandlet areal på flere målelinjer.
- Kontroller beregnet samlet mængde pr. linje og total for picking.
- Afprøv enhedsfejl og manglende areal; systemet skal give en forståelig fejl eller advarsel.

### Test 5 — Annullering

- Bekræft en måling med lagerbevægelse og analytiske linjer.
- Annuller målingen.
- Kontroller, at der oprettes returpicking, og at økonomiske poster modposteres.
- Verificér, at original måling og poster fortsat kan ses i historikken.

### Test 6 — Høst og lot-sporbarhed

- Registrer høst fra bed-lokation til høstlager.
- Kontroller lagerbeholdning, lot-oprettelse og sporbarhed fra lot til bed og dyrkningsforløb.

### Test 7 — Hierarkikonsistens

- Skift bedets markstykke via `field_id`.
- Kontroller, at lokationens forælder følger med.
- Forsøg at ændre lokationsforælderen direkte; ændringen skal enten afvises eller synkroniseres korrekt.

## 9. Beslutninger, der skal være afklaret før byggearbejdet

1. Hvilken Odoo 20-udgave og hvilke installerede apps er målet?
2. Skal bedet være `production`, `inventory` eller en anden lokationstype? Afgøres gennem test 1.
3. Skal ét Satz kunne rumme flere bede? Hvis ja, skal `farm.crop.batch` indgå tidligt.
4. Hvilken regel gælder for fordeling af timer og maskinomkostninger: areal, faktisk tidsforbrug pr. bed eller manuel fordeling?
5. Hvilke produktdata og kilder skal bruges til EPPO-koder og plantebeskyttelsesgodkendelser?

**Godkendelseskriterium for prototype A:** Alle syv tests skal kunne gennemføres på testinstansen, især korrekt bogføring ved bed-lokation, flerbedssamling, returflow og lot-sporbarhed. Først derefter bør lager- og økonomiflowet betragtes som fastlagt.