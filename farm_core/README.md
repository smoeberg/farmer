# Farm Core – Odoo 20 Community

Grøntsagsproduktion på standard-Odoo. Fase 1 er prototype A (lager- og økonomiflowet) plus jordprøver, dyrkningsprofiler, feltopgaver, hurtigregistrering til telefonen og tysk oversættelse.

Modulet hed tidligere `farm_prototype_a` og er nu omdøbt til `farm_core`, så XML-ID'erne har skiftet præfiks.

**Testet:** Odoo 20.0 Community (GitHub-branch `20.0`, november 2026), PostgreSQL 16. Alle 16 tests består på tre friske databaser: uden demodata, med demodata, og med `l10n_de` + tysk sprog.

```
odoo-bin -d <db> -i farm_core --test-enable --test-tags /farm_core --stop-after-init
odoo-bin -d <db> --load-language=de_DE -u farm_core --stop-after-init   # tysk brugerflade
```

Afhængigheder: `stock_account`, `project_stock_account`, `hr_timesheet`, `maintenance` (alle Community).

## Modeller

| Model | Bygger på | Formål |
|---|---|---|
| `farm.field` | `_inherits stock.location` (view) | Schlag: nr., areal, bodenart, anbausystem, udgiftskonto, seneste jordprøve |
| `farm.bed` | `_inherits stock.location` (production) | Beet: areal, bodenart og anbausystem (arvet fra marken, kan overskrives) |
| `farm.crop.cycle` | egen + analytisk konto | Bed × kultur/sort × høstår. Profil, plan- og faktiske datoer, forventet og høstet udbytte, overlapsadvarsel |
| `farm.crop.batch` | egen | Satz på tværs af bede |
| `farm.crop.profile` + `.task.template` | egen | Kultur × anbausystem: forventet udbytte/ha, kulturdage, standardopgaver med dag-offset og timer/ha |
| `farm.soil.type` | egen | Bodenarten (8 som data: S, lS, SL, sL, L, LT, T, Mo) |
| `farm.soil.sample` + `.result` | egen + chatter | Dateret prøve, labor, dybde, én linje pr. måleværdi **med egen enhed og metode**. Låses ved godkendelse, nye prøver erstatter gamle |
| `farm.measure` (+ line, input, employee, equipment) | danner `stock.picking`, timesedler, analytiske linjer | Én arbejdsgang over flere dyrkningsforløb |
| `farm.harvest` | danner `stock.picking` + `stock.lot` | Én plukning, lot sporbart tilbage til bedet |
| `farm.quick.entry` | transient | Hurtigregistrering på telefonen: danner og bekræfter en almindelig Maßnahme eller høst |
| `project.task` | udvidelse | Feltopgave: dyrkningsforløb, aktivitetstype, planlagt areal, knappen **Erfassen** |

## Arbejdsgang

1. **Kulturprofil** (Konfiguration): fx "Möhre Freiland" med 50 t/ha, høst fra dag 80, standardopgaverne Säen (dag 0), Hacken (dag 21) og Ernte (dag 80).
2. **Dyrkningsforløb**: bed + kultur + profil + planlagt plantedato. **Aufgaben erzeugen** opretter projektopgaver med deadline og tildelte timer (timer/ha × areal). Det kan køres flere gange uden dubletter.
3. **Udførelse**: Åbn opgaven og tryk **Erfassen**. Så åbnes en udfyldt Maßnahme (eller høst). Når den bekræftes, lukkes opgaven, og dyrkningsforløbet bliver aktivt. Ved Saat/Pflanzung sættes den faktiske plantedato.
4. **I marken**: Menuen **Schnellerfassung**: vælg opgave eller dyrkningsforløb, og angiv betriebsmittel + dosis/ha, person + timer, maskine + timer, eller høstmængde. Det giver samme posteringer som den fulde formular.
5. **Opfølgning**: dyrkningsforløbet viser omkostninger, forventet mod høstet udbytte og høstet pr. ha.

## Resultater fra prototype A (gælder stadig)

1. Bed-lokation = `production`. Interne bede afvises (de giver forkerte omkostninger).
2. Lageromkostningen på dyrkningsforløbet sker native via `stock.move._get_analytic_distribution()`.
3. `project_stock_account` installeres automatisk og blokerer analytiske linjer på pickings uden projekt. Modulet bruger derfor egne operationstyper med `analytic_costs` og udvider `_get_valid_moves_domain()`.
4. Retur via `picking._create_return()`, med mængden sat af modulet.
5. Høst: kostpris 0 og ingen analytisk fordeling (ingen dobbeltregning).
6. Odoo 20 API: `ir.access.csv`, `stock.move.uom_id`, `move_ids`, `consu` + `is_storable`, `models.Constraint`.

## Sikring efter review (nov. 2026)

- **Bekræftede Maßnahmen er låst på modelniveau** (også via RPC): kun note og returbegrundelse kan ændres; linjer kan ikke ændres/slettes. Bekræft/retur tager en rækkelås (`FOR UPDATE NOWAIT`), så to samtidige klik ikke bogfører dobbelt.
- **Én Maßnahme = ét lager og ét firma**; ellers afvises den med en tydelig besked.
- **Samme betriebsmittel to gange med forskellige lots** giver to lagerbevægelser, hver med sin inputlinjes lot (bevægelsen peger på inputlinjen, og Odoo må ikke slå dem sammen).
- **Høst kræver lot-sporing** af afgrødeproduktet (EU 178/2002 art. 18). Kan slås fra med systemparameteren `farm_core.require_harvest_lot = 0`.
- **Delhøst:** en høst holder dyrkningsforløbet aktivt; først høsten markeret *Letzte Ernte* sætter det til *høstet* og udfylder høstslut.
- **Omkostninger på dyrkningsforløbet** opdateres straks, når der kommer nye analytiske linjer (cache ryddes).
- **Jordprøver** kan have laboratoriets originalrapport vedhæftet; efter godkendelse kan den ikke fjernes.
- **Schlagpass** (*Stammdaten → Schlagpass*, eller fra marklisten): én side pr. mark og høstår med dyrkningsforløb, jordprøver, arbejder og høst. `farm_crop_protection` og `farm_nutrient` tilføjer deres optegnelser.
- Dyrkningsforløb kan arkiveres (`active`); marker og bede kan arkiveres via deres lagerlokation.
- Maskiner har nu felterne for timesats/ha-sats og pris på udstyrsformularen (de var ikke synlige før).

## Import af laboratorieresultater

*Stammdaten → Bodenanalyse importieren*: laboratoriets CSV- eller Excel-fil (.xlsx) indlæses efter en **laboratorieprofil** (*Konfiguration → Laborprofile*): skilletegn, decimaltegn, tegnsæt, overskriftsrække, datoformat og hvilke kolonner der er prøvenr., marknr., bed, dato og dybde, samt for hver resultatkolonne analyt, enhed og evt. omregningsfaktor (fx Mg → MgO 1,6582, P → P2O5 2,2914). En eksempelprofil følger med og kan kopieres.

- **Forhåndsvisning pr. række:** marken findes via marknummer eller navn (også når Excel har fjernet foranstillede nuller), bedet via nummer eller navn i marken. Fejl vises pr. række (ukendt mark/bed, ulæselig dato, tekst i talfelt).
- Værdier under bestemmelsesgrænsen ("<1,0") importeres med grænseværdien og noteres på prøven.
- Prøver, der allerede er importeret (samme prøvenr. og mark), springes over.
- Prøverne oprettes som **kladder**; godkendelse sker manuelt som før. Laboratoriets originalfil vedhæftes alle importerede prøver.
- *Leere Vorlage herunterladen* giver en tom CSV med profilens kolonner.

## Tests (29)

`test_flows.py`, prototype A: forbrugslokation og internt bed afvist, Maßnahme over 3 forløb med fordeling og afrunding, individuelle timer og flere maskiner, dosis/ha og tankblanding, returnering, høst og lot-sporbarhed, hierarki, perpetual valuation.

`test_phase1.py`: jordprøve med enhedskontrol pr. linje, låsning, erstatning og bed-fallback; bodenart og anbausystem arves fra marken; profildatoer og forventet/høstet udbytte; overlap giver advarsel og ikke blokering; opgavegenerering (deadline, timer, idempotent); opgave → Maßnahme lukker opgaven og sætter plantedato; hurtigregistrering med samme posteringer (30,00 € gødning, 10,00 € løn, 11,11 € maskine); hurtigregistrering af høst lukker høstopgaven; validering af ufuldstændige registreringer.

## Tysk oversættelse

`i18n/de.po` dækker modulets egne tekster (menuer, felter, knapper, valgværdier, fejlmeddelelser), 274 af 358. De resterende er tekniske standardfelter, som Odoo arver fra `stock.location` og `mail` (fx "Removal Strategy" og "Followers"). De vises på engelsk i formularer, hvor de forekommer.

## Andre moduler

Plantebeskyttelse: `farm_crop_protection`. Gødskning/DüV: `farm_nutrient`. Dækningsbidrag/BI: `farm_bi`. Ikke med endnu: se `docs/roadmap.md` (kort/GIS, import fra Agrarantrag, offline).
