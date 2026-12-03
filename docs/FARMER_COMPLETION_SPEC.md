# Farmer – komplet udviklings- og produktionsspecifikation

**Repository:** `smoeberg/farmer`  
**Platform:** Odoo 20 Community  
**Produkt:** Farmer – markstyring til professionel grøntsagsproduktion  
**Ejer:** Eira Systems  
**Status:** Arbejdsgrundlag – ikke en produktionsgodkendelse  
**Oprettet:** 2026-12-03

> Denne specifikation er den fælles backlog og acceptkontrakt for færdiggørelsen af Farmer. Status er vurderet ud fra repoets README, `docs/roadmap.md`, `docs/review-2026-11.md` og `docs/bvl-live-2026-11.md`. Den er **ikke** en ny linje-for-linje kodeaudit. Før et punkt erklæres ACCEPTED, skal implementering, tests og dokumentation kontrolleres i den aktuelle kode.

## 1. Produktmål

Farmer skal være et sammenhængende, driftssikkert Odoo-produkt til en professionel tysk grøntsagsbedrift. En bruger skal kunne følge data fra mark og dyrkningsforløb gennem planlægning, plantebeskyttelse, gødskning, arbejdsregistrering, høst, lot-sporing, lager og økonomisk opfølgning.

Odoo ejer standardområderne lager, timer, opgaver, indkøb, salg og økonomi. Farmer ejer de agronomiske mark-, bed-, afgrøde- og compliance-data og forbinder dem til Odoos standardposter.

**Produktprincipper**
- Ingen falsk grøn status: ukendte, forældede eller ikke-validerede forhold skal vises som ukendte/advarsler eller blokere, aldrig fremstilles som godkendte.
- Lovregler, datakilder og beregningsgrundlag skal kunne spores og versionsstyres.
- Alle kritiske kontroller skal ske på server-/modelniveau – ikke kun i brugerfladen.
- Integrationer skal være idempotente, fejltolerante og revisionssporbare.
- Eksisterende Odoo-standardmoduler genbruges frem for at bygge parallelle ERP-funktioner.
- Produktionsparathed kræver både automatiske tests og afprøvning med realistiske kundedata.

## 2. Statusmodel og dokumentationskrav

Hvert GAP/TECH-punkt har én status:

| Status | Betydning |
|---|---|
| NOT_STARTED | Ikke påbegyndt |
| IN_PROGRESS | Arbejde er i gang |
| IMPLEMENTED | Kode findes; accepttests mangler |
| TESTED | Automatiske tests består |
| VALIDATED | Valideret mod relevante eksterne kilder, myndighedskrav eller kundens arbejdsgang |
| ACCEPTED | Alle acceptkriterier, dokumentation og CI er godkendt |
| BLOCKED | Afventer ekstern adgang, format, beslutning eller anden afhængighed |

Status i dette dokument er en **foreløbig dokumentationsvurdering**:
- **DOCUMENTED_DONE:** Repoets dokumentation siger, at funktionen er implementeret. Skal stadig revideres mod kode og tests ved formel accept.
- **PARTIAL:** En del er implementeret, men et klart restarbejde er dokumenteret.
- **OPEN:** Dokumentationen angiver, at funktionen mangler.
- **BLOCKED:** Afhænger af ekstern adgang eller validering.

Et punkt må ikke flyttes til ACCEPTED alene på baggrund af en README-beskrivelse.

## 3. Nuværende baseline – det der allerede findes

Følgende områder er beskrevet som implementerede i repoets nuværende dokumentation:

| Område | Dokumenteret status | Primært modul |
|---|---|---|
| Marker, bede, dyrkningsforløb, Sätze og opgaver | DOCUMENTED_DONE | `farm_core` |
| Maßnahmen på flere bede/forløb, lagertræk, timer og maskinomkostninger | DOCUMENTED_DONE | `farm_core` |
| Høst, delhøst og obligatorisk lot-sporing | DOCUMENTED_DONE | `farm_core` |
| Jordprøver, laboratorierapporter og CSV/Excel-import | DOCUMENTED_DONE | `farm_core` |
| Agrarantrag-import af marker fra CSV/Excel, shapefile og GeoJSON | PARTIAL – syntetiske filer afprøvet; kundens portaleksport mangler | `farm_core` |
| Schlagpass pr. mark/høstår | DOCUMENTED_DONE | `farm_core` |
| BVL-synk og kontroller af plantebeskyttelsesmidler | PARTIAL – live-synk er afprøvet; tankblandingsdata og enkelte pålægstyper mangler live-validering | `farm_crop_protection` |
| PS-optegnelser og CSV/JSON-eksport | PARTIAL – officielt format afventes | `farm_crop_protection` |
| DüV-behov, forbundsregler, Nmin-kilder, Sperrfristen, Nitratgebiete, 170/510 kg og Anlage 5 | DOCUMENTED_DONE – forbundsregler | `farm_nutrient` |
| Nmin-data for Schleswig-Holstein | DOCUMENTED_DONE ifølge roadmap; kontrolleres mod kilde og versionsdato | `farm_nutrient` |
| Anbauverband-regler | PARTIAL – Bioland afstemt; Naturland er udtrykkeligt ikke afstemt | `farm_nutrient` |
| Dækningsbidrag pr. dyrkningsforløb, afgrøde, mark og år | DOCUMENTED_DONE | `farm_bi` |
| Docker-testinstans og demogård | DOCUMENTED_DONE | `farm_demo` og Docker |
| Automatiske Odoo 20 Community-tests | DOCUMENTED_DONE – README angiver 99 tests; skal genkøres på aktuel branch | CI |

Disse funktioner skal ikke genimplementeres uden en konkret audit, der viser en fejl eller et hul.

## 4. P0 – Produktionskritiske åbne punkter

### GAP-01 – Produktionsaudit af eksisterende kernefunktioner
**Status:** OPEN  
**Formål:** Fastslå, at de dokumenterede kernefunktioner faktisk er dækket af kode, sikkerhedskontrol og tests.

**Arbejde**
- Gennemgå modeller, beregninger, constraints, adgangsregler, views, cron-jobs, imports/exports og tests i alle eksisterende moduler.
- Sammenhold hver funktion i afsnit 3 med konkret kode og test.
- Registrer mangler, fejl og udokumenterede antagelser som underpunkter – ikke som generelle udsagn.

**Accept**
- Hvert område i baseline har referencer til model/metode, adgangsregel og mindst én relevant test, hvor det er relevant.
- Alle fund har reproduktionstrin, alvorlighed, ansvarligt modul og beslutning.
- Ingen kendte kritiske fejl står uden ejer eller plan.

### GAP-02 – GIS og markgeometri
**Status:** PARTIAL – import, GeoJSON-lagring og arealberegning findes allerede  
**Modul:** Vurder separat modul `farm_gis` eller en velbegrundet udvidelse af `farm_core`.  
**Formål:** Understøtte reelle markpolygoner og geografisk visning.

**Arbejde**
- Vælg og dokumentér Odoo 20-kompatibel geospatial afhængighed (fx OCA base_geoengine efter kompatibilitets- og licenskontrol).
- Gem geometri i et egnet geospatialt format med SRID/koordinatreferencesystem.
- Importér polygoner fra de kunderelevante Agrarantrag-formater.
- Beregn areal fra geometri med dokumenteret enhed og tolerance; bevar også officielt deklareret areal.
- Vis kort, markgrænser og relevante lag; håndtér ugyldig geometri, overlap og manglende koordinatsystem.
- Versionshistorik på geometri, så ændringer kan spores.

**Accept**
- Test med rigtige, anonymiserede eksportfiler fra mindst én kunde/portal.
- Arealberegning er testet mod kendt reference og tolerancer dokumenteret.
- Ugyldig geometri afvises med forståelig fejl; import må ikke overskrive gyldige data ved delvis fejl.
- Import er idempotent og har revisionslog.
- Adgangsregler for geodata er testet.

### GAP-03 – Delstatsregler for gødskning (Landesdüngeverordnungen)
**Status:** PARTIAL  
**Modul:** `farm_nutrient`  
**Formål:** Udvide de dokumenterede forbundsregler med de relevante delstatsspecifikke regler.

**Arbejde**
- Lav en komplet matrice over delstater, relevante bestemmelser, geografisk anvendelse, kildedokument, gyldighedsperiode og implementeringsstatus.
- Implementér regelsæt som data med version, kilde-URL, dato og gyldig-fra/til.
- Vælg korrekt regelsæt ud fra bedriftens/markens placering.
- Skeln mellem generelle regler, Nitratgebiete og andre geografiske zoner.
- Ukendt geografisk dækning eller manglende regeldata må ikke give grøn godkendelse.

**Accept**
- Hver implementeret regel kan spores til officiel kilde og paragraf.
- Grænsetilfælde og datoovergange er testet.
- Test dækker mindst en positiv og negativ case pr. implementeret delstatsregel.
- Delstater uden implementeret regelsæt vises tydeligt som ikke dækket.

### GAP-04 – ENDO-SH / DBE og gødningsdokumentation
**Status:** BLOCKED  
**Modul:** `farm_nutrient`  
**Formål:** Understøtte indberetning til Schleswig-Holsteins ENDO-SH, når adgang og format er afklaret.

**Arbejde**
- Indhent officielle felter, valideringsregler, autentificeringskrav og integrations-/importformat.
- Afklar om der findes et understøttet API. Hvis ikke, implementér et kontrolleret eksport-/importforløb – opfind ikke et API.
- Map DBE- og gødningsoptegnelser til det officielle format.
- Håndtér afvisninger, rettelser, genindsendelse og kvitteringer.
- Gem payload-reference, tidspunkt, bruger, regelsætversion og myndighedskvittering.

**Accept**
- Formatet er dokumenteret med officiel kilde og testeksempler.
- En indsendelse kan genkøres uden dubletter.
- Fejl og afvisninger er synlige og kan genbehandles.
- Gennemført validering med ENDO-SH eller ansvarlig myndighed før ACCEPTED.

### GAP-05 – Ekstern validering af compliance-optegnelser og eksport
**Status:** BLOCKED  
**Moduler:** `farm_crop_protection`, `farm_nutrient`

**Arbejde**
- Få plantebeskyttelsesoptegnelser, gødningsoptegnelser, Schlagpass og eksportformater gennemgået mod gældende krav hos relevant Landwirtschaftskammer/myndighed.
- Registrér krav pr. dokumenttype, obligatoriske felter, frister, format og opbevaring.
- Skeln mellem juridisk krav, anbefalet praksis og kundespecifikt ønske.
- Ret systemet ud fra dokumenterede fund.

**Accept**
- Skriftlig valideringsreference eller dokumenteret myndigheds-/faglig gennemgang.
- Testdata dækker obligatoriske felter, manglende data, rettelser og eksport.
- Ingen uafklarede kritiske compliance-fund.

### GAP-06 – BVL: komplet live-validering af plantebeskyttelse
**Status:** PARTIAL  
**Modul:** `farm_crop_protection`

**Arbejde**
- Afprøv tankblandingspartner og `mischung_art` mod live-data.
- Afprøv pålæg med `*` (Landesrecht) og NW7xx-krav; vis klart hvilke forhold der kræver terræn-/markdata.
- Kontrollér etiketter for et repræsentativt udvalg af kundens faktiske midler.
- Definér friskhedsgrænser, synkfejl og fallback. Gammel eller manglende datakilde må aldrig fremstilles som aktuel godkendelse.
- Bevar rå kilde-/synkmetadata til audit.

**Accept**
- Live-test med mindst ét middel i hver relevant datakategori.
- Tankblandingskrav er testet for påkrævet, tilladt, forbudt og ukendt.
- Landesrecht/NW7xx er enten kontrolleret eller tydeligt markeret som ikke automatisk vurderet.
- CI har deterministiske mock-/fixturetests; live-probe er supplerende og må ikke være eneste gate.

### GAP-07 – Agrarantrag-import med kundedata
**Status:** PARTIAL  
**Modul:** `farm_core`

**Arbejde**
- Indhent reelle eksportfiler fra kundens portal.
- Byg importerprofiler pr. portal/format og versionsstyr dem.
- Valider identiteter, marknumre, arealer, geometri og koordinatsystem.
- Vis import-preview, konflikter og mapping før commit.
- Understøt genimport, ændringer, slettede/udgåede marker og auditspor.

**Accept**
- Mindst én reel kundedatakilde er gennemført ende-til-ende.
- Importen er idempotent og bevarer eksisterende dyrkningshistorik.
- Konflikter kræver eksplicit håndtering; ingen tavs overskrivning.

### GAP-08 – Mobil hurtigregistrering i marken
**Status:** PARTIAL  
**Modul:** `farm_core` / eventuelt `farm_mobile`

**Arbejde**
- Afprøv hurtigregistrering på telefon/tablet med rigtige arbejdsgange.
- Gør de vigtigste registreringer brugbare med få tryk: Maßnahme, middel/gødning, areal, bed/mark, tidspunkt, medarbejder og dokumentation.
- Genbrug samme server-side validering som desktop.
- Test kamera/vedhæftning, læsbarhed, store trykflader og fejl ved ustabil forbindelse.

**Accept**
- Dokumenteret feltprøve med repræsentativ bruger og enhed.
- Kritiske registreringer kan udføres uden desktop.
- Ingen sikkerheds- eller compliancekontrol omgås via mobil.

### GAP-09 – Produktionsbackup og restore
**Status:** OPEN – skal verificeres i repoets driftsopsætning  
**Område:** Deployment/operations

**Arbejde**
- Dokumentér backup af PostgreSQL, filestore, konfiguration, secrets og versions-/modulmetadata.
- Automatisér backup med retention og offsite-kopi.
- Beskriv restore til ren server og kompatibel Odoo-version.
- Afprøv konsistens mellem database og filestore.

**Accept**
- Gennemført restore-test fra backup i isoleret miljø.
- RPO/RTO fastlagt med kunden.
- Backupfejl alarmeres; backupstatus er ikke blot en loglinje.
- Ingen hemmeligheder eller kundedata lækkes i logs/artifacts.

### GAP-10 – Adgangskontrol, flerfirma og revisionsspor
**Status:** OPEN – skal verificeres mod nuværende sikkerhedsregler  
**Område:** Alle moduler

**Arbejde**
- Revider ACL, record rules, grupper, multi-company og adgang via RPC/import/cron.
- Test at medarbejdere kun ser og ændrer tilladte bedrifter, marker og dokumenter.
- Beskyt godkendte optegnelser og historiske beregningsresultater mod uautoriseret ændring.
- Dokumentér hvem der må oprette, godkende, genåbne og eksportere compliance-data.

**Accept**
- Negativ adgangstest for hver rolle og følsom model.
- Multi-company tests for lækage og krydsfirmaoperationer.
- Kritiske handlinger logges med bruger, tidspunkt og begrundelse.

## 5. P1 – Faglig udvidelse og automatisering

### GAP-11 – Offline mobil og synkronisering
**Status:** OPEN  
**Afhængighed:** GAP-08

**Arbejde:** Afklar først om offline er et kundekrav. Hvis ja, design lokal kø, identitetsnøgler, konfliktstrategi, kryptering, udløb og sikker genafspilning. Undgå at kopiere hele Odoo-databasen til klienten.

**Accept:** Test med afbrudt net, gentagne synkroniseringer, konflikter, mistet enhed og brugerrettigheder. Ingen dobbeltregistreringer eller tavse datatab.

### GAP-12 – Nmin- og humusberegning
**Status:** PARTIAL / OPEN  
**Modul:** `farm_nutrient`

**Arbejde:** Afgræns præcist hvilke Nmin-scenarier og humusbalancer der efterspørges. Dokumentér agronomiske formler, datakilder, afgrødekoefficienter, usikkerhed og versionsdato. Stoffstrombilanz behandles ikke som et aktuelt krav uden ny juridisk kilde.

**Accept:** Formel- og referencecases godkendt af fagkyndig; enhedstests, grænsetests og historisk reproducerbarhed.

### GAP-13 – Nmin-dækning ud over Schleswig-Holstein
**Status:** OPEN  
**Modul:** `farm_nutrient`

**Arbejde:** Kortlæg officielle delstatskilder, geografisk opløsning, publiceringsfrekvens, licens og historik. Ingen syntetiske værdier må præsenteres som officielle målinger.

**Accept:** Hver datakilde har kilde, dato, geografi og licens; manglende dækning vises eksplicit; import kan genkøres idempotent.

### GAP-14 – Økologiske regelsæt og Anbauverbände
**Status:** PARTIAL  
**Modul:** `farm_nutrient`

**Arbejde:** Bevar Bioland-implementeringen med kilde og versionsdato. Afstem Naturland mod gældende originalretningslinjer før regler aktiveres. Tilføj andre forbund kun efter prioritering og kildegrundlag. Regler må ikke kopieres fra skabeloner uden verificering.

**Accept:** Regelmatrix pr. forbund, officiel kilde, gyldighed, tests og tydelig status for ikke-afstemte regler. Ikke-afstemte regelsæt må ikke give en grøn compliance-status.

### GAP-15 – Applikationskort / Precision Farming
**Status:** OPEN  
**Modul:** Eventuelt `farm_precision`

**Arbejde:** Afklar datakilder, maskinpark, variabel dosering, zoner, filformater og arbejdsgang. Definér først et neutralt internt datamodel-/eksportformat; undgå producentbinding uden beslutning.

**Accept:** Import/eksport testet med faktiske maskindata og valideret areal/enheder. Ingen applikationsfil markeres klar uden format- og maskinvalidering.

### GAP-16 – ISOBUS / ISOXML
**Status:** OPEN  
**Afhængighed:** GAP-15

**Arbejde:** Undersøg relevante ISOXML-versioner, TaskData, implementeringsbegrænsninger og kompatibilitet med kundens terminaler. Udpeg testpartner og referencefiler.

**Accept:** Rundturstest med referencefiler og faktisk terminal/leverandør; fejlbehæftede filer afvises før eksport.

### GAP-17 – Afgrøderotation og sygdoms-/skadedyrsrisiko
**Status:** OPEN – produktudvidelse

**Arbejde:** Modellér rotationsregler, værtsfamilier, pauser, forfrugter og risikofaktorer som versionerbare agronomiske regler. Giv forklaringer og kilder; anbefalinger må ikke udgive sig for myndighedsgodkendelser.

**Accept:** Agronomisk validerede cases, forklarlige advarsler og test for historik/markskifte.

### GAP-18 – Vanding
**Status:** OPEN – produktudvidelse

**Arbejde:** Afklar omfang: manuel registrering, vandingsplan, sensorer, vandmængde eller integration. Modellér måleenheder, vandkilde og mark-/bedfordeling.

**Accept:** Beregninger og registreringer kan spores; enheder og datakilder valideres; integrationer har fejlhåndtering.

### GAP-19 – Kvalitet, sortering og emballering
**Status:** OPEN – produktudvidelse

**Arbejde:** Knyt kvalitetsklasser, sortering, emballage og kassation til høstlots og Odoo-lagerbevægelser. Genbrug Odoo stock og lot-sporing.

**Accept:** Lot kan spores fra mark/høst til sortering, lager og leverance; mængdeafstemning og kassation testes.

### GAP-20 – Indkøb og lager af driftsmidler
**Status:** OPEN – produktudvidelse / Odoo-standard

**Arbejde:** Afklar produktdata, leverandører, batch/lot, beholdning og udlevering. Brug Odoo Purchase/Stock hvor muligt; undgå parallelle lagerregistre.

**Accept:** Indkøb, modtagelse, lot, udlevering og forbrug afstemmes i Odoo.

### GAP-21 – Salg og leverance
**Status:** PARTIAL – BI bruger salgsdata; fuld salgsproces skal afklares  
**Område:** Odoo Sale/Stock/Accounting og `farm_bi`

**Arbejde:** Afklar ordre, pris, kunde, pakning, levering, faktura og sporbarhed. Genbrug Odoo standardmoduler.

**Accept:** Ende-til-ende test fra høstlot til salgsordre, levering, faktura og dækningsbidrag.

### GAP-22 – Arbejdskraft, kapacitet og maskiner
**Status:** PARTIAL – timer og maskinomkostninger er beskrevet; planlægning skal afklares  
**Område:** Odoo HR/Project/Maintenance

**Arbejde:** Afklar sæsonplanlægning, medarbejderkapacitet, maskinvedligehold og omkostningsfordeling. Tilføj kun Farmer-specifikke modeller hvor Odoo-standard ikke dækker behovet.

**Accept:** Timer og omkostninger kan afstemmes mod Odoo; planlagte og faktisk udførte aktiviteter kan sammenlignes.

### GAP-23 – Ledelsesdashboard og driftsalarmer
**Status:** PARTIAL – grundlæggende BI findes  
**Modul:** `farm_bi`

**Arbejde:** Definér KPI'er med formler og ejerskab: DB/ha, udbytte, omkostning pr. afgrøde, arbejdskraft, compliance-undtagelser, lager og plan vs. faktisk. Vis datakvalitet og seneste opdatering.

**Accept:** KPI'er afstemmes mod underliggende Odoo-poster; filtre respekterer adgangsregler; ingen skjulte nuller eller manglende datakilder.

## 6. TECH – tværgående produktionskrav

### TECH-01 – Modulopgraderinger og migrationssikkerhed
**Status:** OPEN – skal verificeres  
**Accept**
- Test fra mindst én tidligere understøttet modulversion til ny version på kopi af realistisk database.
- Test opgradering af alle moduler i korrekt rækkefølge.
- Ingen datatab i marker, forløb, optegnelser, lots, lager eller analytiske poster.
- Gentagen opgradering er sikker og dokumenteret.

### TECH-02 – Integrationer: idempotens, timeout og fejlgenopretning
**Status:** PARTIAL – BVL-synk har dokumenterede forbedringer; tværgående audit mangler  
**Accept**
- Alle eksterne kald har timeout, kontrolleret retry/backoff og tydelig fejlstatus.
- Gentagelse skaber ikke dubletter.
- Delvise fejl isoleres; vellykkede poster rulles ikke tilbage unødigt.
- Credentials håndteres via secrets/config og aldrig i kildekode/log.

### TECH-03 – Ende-til-ende-test af den samlede værdikæde
**Status:** OPEN  
**Accept**
- Test mark → bed → dyrkningsforløb → Maßnahme → input/lot → høst → lot → lager → salg → BI.
- Test både normalforløb, delhøst, annullering/korrektion og ugyldige data.
- Test på ren Odoo 20 Community-database uden demoafhængighed.

### TECH-04 – Ydelse og datavækst
**Status:** OPEN  
**Accept**
- Definér realistisk datasæt for kundens antal marker, bede, sæsoner, optegnelser og lots.
- Mål tunge lister, beregninger, import og BI.
- Ingen N+1-forespørgsler eller fuld tabelscanning i kritiske flows uden begrundelse.
- Dokumentér mål og måleresultater.

### TECH-05 – Sikkerhed og secrets
**Status:** OPEN – skal verificeres  
**Accept**
- Ingen standardadgangskoder i produktionsmiljø.
- HTTPS, korrekt proxy_mode, database-/filestore-backup og mindst mulige netværksrettigheder.
- Secrets uden for repo og container-image.
- Adgangskontrol testes på modelniveau, også via RPC.

### TECH-06 – Logging, overvågning og driftsvejledning
**Status:** OPEN  
**Accept**
- Fejl i cron, BVL, imports, exports og integrationer kan ses af administrator uden at læse containerlogs.
- Health-/readiness-kontrol adskiller Odoo, database og eksterne integrationer.
- Runbooks beskriver backup/restore, opgradering, fejlsøgning og rollback.
- Logs indeholder ikke følsomme person- eller kundedata.

### TECH-07 – CI som reel kvalitetsgate
**Status:** PARTIAL – eksisterende tests/CI er beskrevet; gates skal kontrolleres  
**Accept**
- Alle moduler installeres og opgraderes i CI på understøttet Odoo 20 Community.
- Test for sikkerhed, import/eksport, migrations- og ende-til-ende-flow indgår.
- Live eksterne probes er supplerende; CI skal være deterministisk med fixtures.
- Ingen PR er klar til review, før obligatoriske checks er grønne.

### TECH-08 – Licenser og tredjepartsafhængigheder
**Status:** OPEN – løbende kontrol  
**Accept**
- Alle OCA-/tredjepartsmoduler og Python-afhængigheder har dokumenteret version, licens og kompatibilitet.
- Ingen Enterprise-afhængighed introduceres utilsigtet.
- SBOM eller tilsvarende afhængighedsoversigt ved release.

## 7. Foreslået udviklingsrækkefølge

Udviklingen organiseres i små, uafhængige branches/PR'er. Ingen automatisk merge til `main`.

| Etape | Indhold | Resultat |
|---|---|---|
| A – Baseline | GAP-01, TECH-01, TECH-05, TECH-07, TECH-08 | Kode- og CI-baseline med verificerede gaps |
| B – Produktionsdrift | GAP-09, GAP-10, TECH-02, TECH-06 | Backup/restore, adgangskontrol, robust integration og drift |
| C – Compliance | GAP-03, GAP-04, GAP-05, GAP-06, GAP-14 | Versionsstyrede regler og validerede optegnelser |
| D – Kundedata og GIS | GAP-02, GAP-07 | Rigtige markdata, geometri og kort |
| E – Mobil | GAP-08, GAP-11 | Feltklar mobil; offline kun hvis behov bekræftes |
| F – Agronomi | GAP-12, GAP-13, GAP-17, GAP-18 | Nmin/humus, datadækning, rotation og vanding |
| G – Precision | GAP-15, GAP-16 | Applikationskort og ISOXML |
| H – Kommerciel drift | GAP-19 til GAP-23, TECH-03, TECH-04 | Kvalitet, salg, kapacitet, BI og skalerbarhed |

Etape A er første konkrete udviklingsmål. P0-punkter med eksterne afhængigheder kan udvikles parallelt, men må ikke erklæres valideret uden den eksterne dokumentation.

## 8. Definition of Done for hvert GAP/TECH

Et punkt kan først erklæres ACCEPTED, når alt relevant nedenstående er opfyldt:

1. Krav og afgrænsning er præcise og godkendte.
2. Implementeringen ligger i en dedikeret branch fra opdateret `main`.
3. Kode følger eksisterende modulstruktur og Odoo 20 Community-konventioner.
4. Adgangsregler og server-side validering er implementeret.
5. Automatiske tests dækker normalforløb, grænsetilfælde, fejl og rettigheder.
6. Migration/upgrade er testet, hvis datamodel eller data ændres.
7. Dokumentation og bruger-/driftsvejledning er opdateret.
8. CI er grøn; testresultat og commit SHA er registreret.
9. Ekstern validering er vedlagt, når kravet afhænger af myndighed, standard, leverandør eller kundedata.
10. PR indeholder kort diff-resumé, tests, risici og resterende åbne forhold.
11. Ejer gennemgår og merger manuelt. Ingen agent må auto-merge.

## 9. Første arbejdsordre

**Start med Etape A – GAP-01:**

1. Læs repoets eksisterende dokumentation og eventuelle contributor-instruktioner.
2. Kortlæg alle modeller, adgangsregler, views, data, cron-jobs, imports/exports og tests i `farm_core`, `farm_crop_protection`, `farm_nutrient`, `farm_bi` og `farm_demo`.
3. Opret en auditmatrix med kolonnerne: krav-ID, konkret fil/model/metode, eksisterende test, faktisk status (DONE/PARTIAL/MISSING/UNVERIFIED), fund, alvorlighed og næste handling.
4. Sammenhold auditten med baseline i afsnit 3 og ret denne specifikation, hvis dokumentationen er forkert.
5. Kør den eksisterende CI/testmatrix på den aktuelle commit.
6. Opret først derefter konkrete issues for bekræftede gaps.

**Begrænsning:** Denne første arbejdsordre må ikke ændre funktionel kode. Den skal levere en faktabaseret baseline, så udviklingen ikke bygger på antagelser eller genimplementerer eksisterende funktionalitet.

## 10. Kilder i repoet

- `README.md` – moduloversigt, afhængigheder, tests og åbne punkter.
- `docs/roadmap.md` – funktionel status og foreslået rækkefølge.
- `docs/review-2026-11.md` – eksterne reviewfund, rettelser og compliancevurderinger.
- `docs/bvl-live-2026-11.md` – live-test af BVL-API og resterende uafprøvede datatyper.
