# Teknisk specifikation: Odoo-modul til grøntsagsproduktion

Specifikationen følger den reviderede model: Odoo skal eje lager, opgaver, timer og økonomi; landbrugsmodulet skal eje landbrugsdata og forbinde dem med Odoos standardposter.

**Forudsætning:** Odoo 20 er målversionen. Modeller, felter og bogføringsadfærd skal afprøves i en konkret Odoo 20-testinstans, før de fastlåses. Især koblingen mellem lagerbevægelser og analytisk omkostningsføring er en teknisk prototype-risiko — ikke en antagelse, der bør bygges videre på uden test.

## 1. Modulopdeling

Foreslåede tekniske moduler:

- `farm_core`: ejendomslokationer, markstykker, bede, jordprøver, afgrødeprofiler og dyrkningsforløb.
- `farm_measure`: registrering af udført arbejde og dannelse af Odoo-poster.
- `farm_crop_protection`: plantebeskyttelsesregistreringer og høst-/karenstidskontroller.
- `farm_nutrient`: gødningsplaner og versionerede beregningsregler, når beregningsgrundlaget er kvalitetssikret.

`farm_measure` og `farm_core` hører til fase 1. Plantebeskyttelse skal modelleres i arkitekturen fra starten, selvom den fulde regelmotor kommer i fase 2.

## 2. Modeller i `farm_core`

### `farm.field` — markstykke

Markstykket udvides fra Odoos `stock.location` med `_inherits`, hvis prototypen bekræfter, at det fungerer godt i den valgte Odoo-version.

**Formål:** Et geografisk og agronomisk areal, som kan rapporteres og summeres uafhængigt af lagerstrukturen.

Foreslåede felter:

| Felt | Type | Beskrivelse |
|---|---|---|
| `location_id` | Many2one → `stock.location` | Underliggende Odoo-lokation |
| `name` | Char | Markens navn eller nummer |
| `warehouse_id` | Many2one → `stock.warehouse` | Driftssted/lager |
| `area_ha` | Float | Areal normaliseret til hektar |
| `soil_type_id` | Many2one → `farm.soil.type` | Jordklassifikation |
| `geometry` | Valgfrit geo-felt | Markpolygon/GPS |
| `bed_ids` | One2many → `farm.bed` | Markens bede |
| `active` | Boolean | Arkivering |

### `farm.bed` — bed

Bedet er en lagerlokation og har agronomiske felter via arv fra `stock.location`. Det giver ét hierarki til lager og markregistrering.

| Felt | Type | Beskrivelse |
|---|---|---|
| `location_id` | Many2one → `stock.location` | Underliggende lokation |
| `field_id` | Many2one → `farm.field` | Overordnet mark |
| `area_ha` | Float | Bedets areal i ha |
| `bed_number` | Char | Lokalt nummer eller kode |
| `crop_cycle_ids` | One2many → `farm.crop.cycle` | Dyrkningsforløb |
| `soil_sample_ids` | One2many → `farm.soil.sample` | Prøver taget specifikt i bedet |

**Arealregel:** Areal lagres i én intern enhed — hektar. Visning kan tilbyde m², men konvertering skal ske ved indlæsning/visning, ikke med forskellige basisenheder på hver registrering.

**Kontrol:** Markrapportering skal summere bedenes areal og aktiviteter op på markstykket. Afvigelser mellem markareal og summen af bede skal vises som advarsel.

### `farm.soil.type` — jordtype

Opslagsmodel eller kontrolleret valg. Hvis målgruppen er tyske grøntsagsbedrifter, skal den valgte klassifikation passe til den relevante tyske faglige og juridiske terminologi. Den bør ikke være frit indtastet, hvis den indgår i beregninger.

### `farm.soil.sample` — jordprøve

En prøve er en tidsstemplet måling med egen historik. Hver analyseværdi skal have sin egen måleenhed eller måledefinition.

| Felt | Type | Beskrivelse |
|---|---|---|
| `field_id` / `bed_id` | Many2one | Prøveområde; mindst ét skal være udfyldt |
| `sample_date` | Date | Prøvedato |
| `laboratory_id` | Many2one → `res.partner` | Laboratorium |
| `depth_cm` | Float | Prøvedybde |
| `result_line_ids` | One2many → `farm.soil.sample.result` | Målinger |
| `report_attachment_ids` | Many2many → `ir.attachment` | Originalrapport |
| `state` | Selection | Kladde, godkendt, erstattet |
| `supersedes_id` | Many2one → `farm.soil.sample` | Evt. erstattet prøve |

**`farm.soil.sample.result`** bør indeholde analytten, måleværdi, måleenhed, metode og laboratoriets oprindelige betegnelse. Det undgår fejlagtigt at behandle fx pH, Nmin i kg/ha og P₂O₅ i mg/100 g som ensartede værdier.

### Afgrøde og dyrkningsprofil

- **Afgrøde/art:** brug `product.template` som produktet, der høstes og sælges. Udvid med fx EPPO-kode og plantefamilie, når felterne er fagligt afklaret.
- **Sort:** repræsenteres af `product.product`-variant, hvis Odoos variantmodel passer til jeres produktkatalog.
- **Dyrkningsprofil:** opret `farm.crop.profile`. Den beskriver dyrkningssystemet — eksempelvis friland, tunnel eller drivhus — og indeholder standardopgaver, forventede dyrkningsintervaller og øvrige dyrkningsparametre.

Brug ikke afgrødens salgsenhed som implicit dyrkningsenhed. Produktet kan fx sælges i kasser, mens høst og udbytte registreres i kg.

### `farm.crop.cycle` — dyrkningsforløb

Dette er den agronomiske hovedpost og bliver koblingspunktet mellem jord, plan, arbejde, lager og økonomi.

| Felt | Type | Beskrivelse |
|---|---|---|
| `bed_id` | Many2one → `farm.bed` | Bed |
| `field_id` | Related eller beregnet | Mark til rapportering |
| `crop_product_id` | Many2one → `product.template` | Høstprodukt/afgrøde |
| `variety_product_id` | Many2one → `product.product` | Sort, hvis anvendt |
| `profile_id` | Many2one → `farm.crop.profile` | Dyrkningsprofil |
| `season_year` | Integer | Produktionsår |
| `area_ha` | Float | Dyrket areal |
| `satz_number` | Char | Sæt-nummer, hvis relevant for dyrknings- eller beregningsregler |
| `planned_dates` | Datoer | Planlagt såning, plantning og høst |
| `actual_dates` | Datoer | Faktisk såning, plantning og høst |
| `analytic_account_id` | Many2one → `account.analytic.account` | Oprettes automatisk |
| `state` | Selection | Kladde, planlagt, aktiv, høstet, afsluttet, annulleret |

Systemet skal tillade flere dyrkningsforløb på samme bed i løbet af et år. Datooverlap udløser advarsel og skal kunne forklares eller tilsidesættes af en bruger med relevant adgang.

## 3. Opgaver: genbrug `project.task`

Planlagte aktiviteter skal være `project.task`-poster, ikke en særskilt opgavemodel. Tilføj mindst:

- `crop_cycle_id` → `farm.crop.cycle`
- `field_id` og `bed_id`, enten som beregnede felter eller relaterede filtre
- `farm_activity_type_id` — fx såning, lugning eller høst
- `planned_area_ha`, hvis opgaven kun dækker en del af bedet
- eventuel forbindelse til plantebeskyttelses- eller gødningsplan

Brug Odoos opgavestatus, ansvarlige, planlagte datoer og aktivitetslog. Undgå at kopiere kalender- og opgavefunktionalitet ind i landbrugsmodulet.

## 4. Faktisk arbejde: `farm.measure`

`farm.measure` er en tynd registrerings- og orkestreringsmodel. Den opbevarer ikke sit eget parallelle lager eller et separat timesystem.

Den indeholder:

| Felt | Type | Beskrivelse |
|---|---|---|
| `crop_cycle_id` | Many2one → `farm.crop.cycle` | Dyrkningsforløb |
| `measure_type` | Selection | Fx gødskning, såning, vanding, plantebeskyttelse, høst |
| `date_start` / `date_end` | Datetime | Udført tidspunkt |
| `area_ha` | Float | Behandlet areal |
| `employee_ids` | Many2many → `hr.employee` | Deltagere, hvis relevant |
| `project_task_id` | Many2one → `project.task` | Opgaven, der udføres |
| `picking_id` | Many2one → `stock.picking` | Lagerbevægelse dannet af målingen |
| `analytic_line_ids` | One2many eller links | Analytiske linjer/timesedler |
| `equipment_id` | Many2one → `maintenance.equipment` | Anvendt maskine |
| `state` | Selection | Kladde, bekræftet, annulleret |
| `note` | Text | Kommentar |

Når en måling bekræftes, skal den — efter typen — danne eller forbinde til de relevante Odoo-poster:

- **Materialeforbrug:** Opret en `stock.picking` fra lagerlokationen til bedets lokation, med `stock.move`-linjer og eventuelt lot/batch.
- **Arbejde:** Opret timeseddel/analytisk linje på dyrkningsforløbets analytiske konto.
- **Maskine:** Opret analytisk omkostningslinje ud fra maskinens sats og registrerede timer eller hektar, efter den valgte beregningsregel.

Modulet skal gemme forbindelsen til de dannede poster, så en måling ikke kan bekræftes to gange og skabe dobbelte lagerbevægelser eller omkostninger.

## 5. Økonomisk flow og prototypekrav

For hvert dyrkningsforløb oprettes automatisk en analytisk konto eller tilsvarende analytisk dimension. Den knyttes til de poster, som målingen opretter.

### Materialer

1. Måling angiver produkt, mængde, lot og bed.
2. Bekræftelse opretter en picking fra lager til bedets lokation.
3. Lagerbevægelserne skal have forbindelsen til dyrkningsforløbet.
4. Systemet kontrollerer den analytiske omkostning, der faktisk når den analytiske konto.

### Timer

1. Brugeren registrerer medarbejder og tid på målingen.
2. Bekræftelse opretter en timeseddel/analytisk linje på dyrkningsforløbets konto.
3. Omkostningssatsen skal følge den valgte Odoo-løn-/timekostkonfiguration; målingen må ikke oprette en konkurrerende timeregistrering.

### Maskiner

Brug `maintenance.equipment` til maskinens identitet og vedligehold. Maskinsats og beregningsmetode skal specificeres som del af den økonomiske model — eksempelvis sats pr. time eller pr. hektar — og bogføres til samme analytiske konto.

### Obligatorisk prototype

Før fase 1 godkendes, skal en test i målversionen vise:

- picking fra centrallager til bed-lokation
- korrekt lot-sporbarhed
- korrekt værdiansættelse af lagerbevægelsen
- analytisk omkostning på dyrkningsforløbet
- ingen dobbeltføring ved gentagen bekræftelse
- korrekt tilbageførsel ved annullering, hvor det er muligt

Hvis lagerbevægelsen ikke automatisk får den nødvendige analytiske fordeling, må modulet oprette en analytisk linje ud fra bevægelsens værdiansættelse. Den præcise metode skal fastlægges efter prototypen — ikke antages på forhånd.

## 6. Høst, lager og kassation

Høst skal oprette en `stock.picking` af den relevante høsttype fra bedets lokation til høstlageret. `stock.lot` forbinder høstpartiet med dyrkningsforløbet og dermed mark, bed og sæson.

- Høstet mængde registreres som lagerbevægelse.
- Kvalitetsattributter kan knyttes til lot eller håndteres via Odoos Quality-funktioner, efter afprøvning.
- Kassation registreres med `stock.scrap` og årsag.
- Der bør ikke oprettes en separat `farm.harvest`-mængde, hvis den samme mængde allerede ligger på lagerbevægelsen. En tynd høstregistrering kan dog være nødvendig for agronomiske oplysninger, som `stock.picking` ikke dækker.

## 7. Plantebeskyttelse: datamodel fra begyndelsen

Selv hvis fuld plantebeskyttelsesfunktionalitet kommer i fase 2, bør fase 1 have felter eller en model, der kan koble en `farm.measure` til behandling, produkt, areal og høstfrist.

Mindstekrav til senere behandling:

- produkt og eventuelt batch
- dato og behandlet areal
- dosis og enhed
- afgrøde, mark og bed
- bruger/udfører
- relevant karenstid før høst
- begrundelse og eventuel observation
- advarsel eller blokering ved planlagt høst inden fristens udløb

Kontroller for lovlig anvendelse og karenstid skal baseres på gældende og versionsstyrede produktdata. De bør ikke hardcodes som generelle regler.

## 8. Gødningsplan: fase 3

I fase 3 tilføjes `farm.fertilizer.plan` og `farm.fertilizer.line`.

Planen skal gemme:

- dyrkningsforløb og areal
- anvendt jordprøve
- beregningsdato og regel-/metodeversion
- relevante kultur- og udbytteoplysninger
- beregnede til- og fradrag
- resultat pr. næringsstof
- bruger, der har godkendt planen

Gødningsplanen repræsenterer **planen**. Den udførte gødskning registreres via `farm.measure` og `stock.picking`. Dermed er planlagt mængde og faktisk forbrug adskilt uden at gemme samme udførte mængde to steder.

DüV-regler og behovsværdier bør implementeres som versionerede regelsæt pr. region og gyldighedsperiode. `Satz`-nummeret skal være tilgængeligt på dyrkningsforløbet, hvis det indgår i en relevant beregning.

## 9. Adgang og ændringshistorik

Foreslåede roller:

- **Gartner/registrant:** oprette målinger og udføre opgaver.
- **Driftsleder:** godkende dyrkningsforløb, målinger og planer.
- **Rådgiver:** læse og kommentere relevante planer og jordprøver.
- **Administrator:** konfigurere afgrøder, jordklassifikationer og regler.

Godkendte planer og bekræftede målinger bør ikke slettes eller overskrives direkte. Brug status, annullering/tilbageførsel og chatter-/ændringshistorik, så der er et dokumenterbart kontrolspor.

## 10. Implementeringsrækkefølge

**Prototype A — lager og analytik:** `farm.field`, `farm.bed`, et test-dyrkningsforløb og en `farm.measure`, der opretter picking og analytisk post.

**Fase 1 — grundsystem:** jordprøver, afgrødeprofil, dyrkningsforløb, `project.task`, målinger, lagerforbrug, timer og høst.

**Fase 2 — plantebeskyttelse:** produkt-/behandlingsdata, registrering, karenstidskontrol og rapporter.

**Fase 3 — gødningsplan:** versionerede regler, beregningsmetode, godkendelse og myndighedsrapporter.

Den første leverance bør derfor ikke være hele modulskelettet med alle regler. Den bør være **prototype A**: bevise, at en udbringning til en bed-lokation kan forbindes korrekt med dyrkningsforløbet og dets analytiske økonomispor i den faktiske Odoo-version.