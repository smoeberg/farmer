# Farmer – første baseline-audit

**Dato:** 2026-12-03  
**Auditbranch:** `docs/farmer-completion-roadmap`  
**Kildebranch for kode:** `main`  
**Omfang:** Første dokumentations- og kildekodegennemgang. Ikke en fuld sikkerheds- eller produktionsaudit.

> Status i dette dokument skelner mellem det, der er direkte set i kildekoden, og det, der fortsat kræver fuld kontrol. Der er ikke kørt Odoo-tests fra denne gennemgang; CI-resultater er derfor ikke genbekræftet.

## 1. Bekræftede observationer

| ID | Område | Direkte kildeevidens | Foreløbig vurdering |
|---|---|---|---|
| AUD-01 | Odoo-modulstruktur | `farm_core/__manifest__.py` angiver Odoo 20-modulversion 20.0.1.4.2, LGPL-3 og afhængighederne `stock_account`, `project_stock_account`, `hr_timesheet`, `maintenance`. | Implementeret ifølge manifest; Community-kompatibilitet skal fortsat sikres i CI. |
| AUD-02 | Mark/bed-model | `farm_core/models/farm_field.py` definerer `farm.field` og `farm.bed` med delegation til `stock.location`, areal, bedrelation, jordtype og produktionssystem. | Kernefunktion findes. |
| AUD-03 | Dyrkningsforløb | `farm_core/models/farm_crop_cycle.py` definerer `farm.crop.batch` og `farm.crop.cycle`, analytic account, planlagte datoer, høst- og measure-relationer. | Kernefunktion findes. |
| AUD-04 | Markarbejde | `farm_core/models/farm_measure.py` indeholder draft/confirmed/returned, modelniveau-lås efter bekræftelse, række-låsning ved samtidige handlinger og kontroller før bogføring. | Væsentlig kontrol findes; komplet RPC-/rettighedsaudit mangler. |
| AUD-05 | Høst og lot | `farm_core/models/farm_harvest.py` opretter lagerplukning og lot ved høst, kontrollerer positiv mængde og storable produkt samt kræver lot-sporing efter konfiguration. | Kerneflow findes; fuld sporbarhedstest skal køres. |
| AUD-06 | GIS/import – vigtigt fund | `farm_core/wizard/field_import.py` udvider allerede `farm.field` med `geometry` (GeoJSON tekst), `geometry_crs`, `geometry_area_ha` og importkilde. Importen understøtter CSV/Excel, shapefile og GeoJSON. | GIS er **ikke helt fraværende**. Der findes geometriimport og lagring, men ikke dokumenteret komplet GIS-produkt. |
| AUD-07 | Geometri-test | `farm_core/tests/test_field_import.py` tester areal med polygonhul, GeoJSON, shapefile ZIP, CRS, CSV-import, FLIK-sammenlægning, genimport og fejlscenarier. | Syntetiske fixturetests findes. Kundens rigtige portaldata mangler ifølge roadmap. |
| AUD-08 | Plantebeskyttelse | `farm_crop_protection/models/__init__.py` indlæser BVL-data, synk, kontroller, applikationer, hooks og betingelser. `tests/test_crop_protection.py` indeholder tests for afstand, tankblanding, BBCH, enheder, eksport og BVL-transportfejl. | Omfattende kode/tests findes; live-valideringshuller er fortsat reelle. |
| AUD-09 | Gødskning | `farm_nutrient/models/__init__.py` indlæser rules, product, field, ledger, association, plan, application, annual og Nmin-reference. `tests/test_nutrient.py` indeholder regler, behovsberegning og kontrolflow. | Kernefunktion findes; delstats- og forbundsvalidering skal fortsat dokumenteres. |
| AUD-10 | BI | `farm_bi/report/farm_report.py` opretter SQL-baserede rapportviews for omkostninger, salg, cyklus, afgrødeår og markår. `tests/test_bi.py` tester omkostninger, lot-sporet salg, retur og aggregeringer. | BI-grundlag findes; komplet ende-til-ende-flow og rettighedsmodel skal verificeres. |
| AUD-11 | Adgangsregler | Alle fire primære moduler har `security/ir.access.csv`. De synlige regler bruger bl.a. `stock.group_stock_user` og `stock.group_stock_manager`. | ACL-filer findes. Record rules, modelmetoder, multi-company og RPC-adgang er ikke fuldt gennemgået. |
| AUD-12 | CI | `.github/workflows/tests.yml` definerer fire Odoo-testkombinationer (alle moduler, core alene, tysk lokalisering og demo) samt Docker-smoketest. BVL-live-probe er markeret `continue-on-error: true`. | CI-setup er mere omfattende end en enkelt testsuite. Aktuel grøn status er ikke genbekræftet i denne audit. |
| AUD-13 | Deployment | `docker-compose.yml` er tydeligt kommenteret som test/demo, men bruger standard DB-bruger/adgangskode `odoo/odoo`; README's HTTPS-kommando anvender samme compose-filer. | Før kundedrift skal production-konfiguration kræve secrets og særskilt stærk admin/master-adgangskode. |
| AUD-14 | Opdateringsscript | `scripts/update-odoo-docker.sh` udfører `git pull --ff-only`, kopierer moduler og opgraderer Odoo-moduler i kundens database. | Brugbar driftsgenvej; rollback, backup-gate, versionspinning og fejlsikker kopiering skal auditeres før produktion. |

## 2. Justering af udviklingsspecifikationen

### GAP-02 GIS skal ikke starte fra nul

Den første specifikation beskrev GIS som OPEN. Kodegennemgangen viser, at dette var for groft:
- Polygondata kan allerede importeres og gemmes som GeoJSON-tekst.
- CRS og beregnet polygonareal gemmes.
- Arealberegning og polygonhuller har testdækning.
- Importen har preview og håndterer eksisterende marker.

Restarbejdet er derfor at færdiggøre GIS-laget – ikke at opfinde en ny import:
1. Afklar om GeoJSON-tekst skal suppleres/erstattes af en egentlig geospatial kolonne og spatial index.
2. Validér/normalisér CRS og koordinater; afvis ukendt eller inkonsistent CRS i stedet for at gætte.
3. Tilføj robust polygonvalidering (ringlukning, selvskæring, ugyldige huller, tom geometri, bounds).
4. Tilføj kortvisning og relevante lag i Odoo.
5. Versionsstyr geometriændringer og registrér kilde/tidspunkt.
6. Afprøv med rigtige kundedata og sammenhold areal mod portalens officielle tal.

### Produktionsdeployment

Demo-compose må ikke bruges uændret som produktionsopskrift. Der skal etableres en særskilt produktionskonfiguration med:
- secrets via miljø-/secret management, ikke standardværdier i compose;
- stærk Odoo master password og admin-login, som sættes ved første opstart;
- database og filestore backup før opgradering;
- restore-test og dokumenteret rollback;
- versionspinning af Odoo, image og Farmer-commit;
- intern databaseforbindelse og kun nødvendige offentlige porte.

## 3. Åbne auditspor – endnu ikke konklusioner

| ID | Kontrol | Status | Næste undersøgelse |
|---|---|---|---|
| AUD-N01 | Alle modeller og ACL/record rules i `farm_core` | UNVERIFIED | Gennemgå alle modelklasser, security XML/CSV og RPC-tilgængelige metoder. |
| AUD-N02 | Multi-company isolation | UNVERIFIED | Test alle relaterede modeller og cross-company flows. |
| AUD-N03 | Plantebeskyttelse: modelniveau-kontrol før enhver bogføring | UNVERIFIED | Følg hooks fra `farm_hooks.py` til stock moves; test alternative RPC-/importveje. |
| AUD-N04 | DüV-reglernes kilder, datoer og versionsvalg | PARTIAL | Gennemgå regelsæt og XML-data mod officielle kilder, inkl. delstatsregler. |
| AUD-N05 | Import robusthed og sikkerhed | PARTIAL | Test zip-bomber, store filer, shapefile-malformation, CRS, encoding og delvis import. Der er allerede en 200 MiB grænse for udpakning i `geo_files.py`. |
| AUD-N06 | BI-views og adgang | UNVERIFIED | Gennemgå SQL-viewdef, company-filtre og database-readonly rolle. |
| AUD-N07 | Backup/restore | UNVERIFIED | Gennemgå Docker volumes, backupstrategi og praktisk restore. |
| AUD-N08 | Migration og upgrade | UNVERIFIED | Gennemgå versioner, migrationshooks og opgradering fra tidligere modulversion. |
| AUD-N09 | Aktuel CI-status | UNVERIFIED | Hent seneste workflow-kørsler for den aktuelle `main`-SHA og gennemgå alle jobs. |
| AUD-N10 | Faktiske kundedata | BLOCKED | Afventer anonymiseret Agrarantrag-eksport, midler, markdata og arbejdsgange fra pilotkunden. |

## 4. Filer undersøgt i første gennemgang

- `README.md`
- `docs/roadmap.md`
- `docs/review-2026-11.md`
- `docs/bvl-live-2026-11.md`
- `farm_core/__manifest__.py`
- `farm_core/models/__init__.py`
- `farm_core/models/farm_field.py`
- `farm_core/models/farm_crop_cycle.py`
- `farm_core/models/farm_measure.py`
- `farm_core/models/farm_harvest.py`
- `farm_core/wizard/geo_files.py`
- `farm_core/wizard/field_import.py`
- `farm_core/security/ir.access.csv`
- `farm_core/tests/test_flows.py`
- `farm_core/tests/test_phase1.py`
- `farm_core/tests/test_field_import.py`
- `farm_crop_protection/__manifest__.py`
- `farm_crop_protection/models/__init__.py`
- `farm_crop_protection/security/ir.access.csv`
- `farm_crop_protection/tests/test_crop_protection.py`
- `farm_nutrient/__manifest__.py`
- `farm_nutrient/models/__init__.py`
- `farm_nutrient/security/ir.access.csv`
- `farm_nutrient/tests/test_nutrient.py`
- `farm_bi/__manifest__.py`
- `farm_bi/report/farm_report.py`
- `farm_bi/security/ir.access.csv`
- `farm_bi/tests/test_bi.py`
- `.github/workflows/tests.yml`
- `docker-compose.yml`
- `scripts/update-odoo-docker.sh`

## 5. Næste konkrete arbejdsordre

Fortsæt GAP-01 med en fokuseret audit af:
1. alle modelklasser og adgangsregler i de fire produktionsmoduler;
2. compliance-hooks og bogføringsveje;
3. BI SQL-views og multi-company-filtrering;
4. Docker-produktionssikkerhed, backup og opgradering.

Ingen funktionel kodeændring før disse fund er klassificeret. Opret herefter små, testbare issues/branches for bekræftede mangler.

## 6. Højprioriteret integritetsfund – compliance-optegnelser

**AUD-15 – HIGH / bekræftet ud fra ACL og modelkode; negativ test afventer CI.**

- `farm_crop_protection/security/ir.access.csv` gav `stock.group_stock_user` adgang `cr` til `farm.ppp.application`.
- `farm_nutrient/security/ir.access.csv` gav samme gruppe adgang `cr` til `farm.nutrient.application`.
- `readonly=True` på felter er primært en UI-begrænsning; de to modeller havde ikke en server-side oprettelsesvalidering, der bandt en optegnelse til en korrekt bekræftet Maßnahme og de gennemførte kontroller.
- En almindelig lagerbruger kunne derfor potentielt oprette en falsk compliance-optegnelse via ORM/RPC. Det er en integritetsrisiko, ikke blot et UI-problem.

**Afhjælpning under udvikling:** Branch `fix/immutable-compliance-records` ændrer bruger-ACL til read-only og lader de interne, private serverflows oprette optegnelser med `sudo()`. Der er tilføjet negative tests for oprettelse, ændring og sletning samt tests for, at almindelig bruger stadig kan gennemføre det legitime bogføringsflow.

**Status:** Implementeret på separat branch; ikke accepteret før Odoo 20 CI er grøn og testen er gennemgået. Ingen merge er udført.
