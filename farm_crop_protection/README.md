# Farm Crop Protection – Odoo 20 Community (fase 2)

Plantebeskyttelse oven på `farm_core`. Modulet henter BVL's godkendelsesdata, kontrollerer hver udbringning, inden den bogføres, styrer karenstiden mod høst, fører de lovpligtige optegnelser og eksporterer dem.

**Testet:** Odoo 20.0 Community, PostgreSQL 16. Testsuiten for `farm_core` og `farm_crop_protection` består samlet på friske databaser uden demodata, med demodata og med `l10n_de` + tysk sprog. BVL-API'et er erstattet af fiktive testdata i samme format som API'et (`tests/bvl_fixture.py`). **Modulet er ikke kørt mod det rigtige BVL-API**, fordi testmiljøet ikke har adgang til det. Se "Før produktion".

```
odoo-bin -d <db> -i farm_crop_protection --test-enable --test-tags /farm_core,/farm_crop_protection --stop-after-init
```

## Hvad modulet gør

**1. BVL-data (`farm.ppp.product`, `farm.ppp.use` + afgrøder, doser, karenstider, afgrødegrupper, koder)**
- Kilde: `https://psm-api.bvl.bund.de/ords/psm/api-v1` (BVL opdaterer månedligt), med ORDS-paging (`offset`/`limit`/`hasMore`).
- **Målrettet synkronisering:** Kun de midler, hvis godkendelsesnr. står på et Odoo-produkt, og kun de afgrøder (EPPO), der står på afgrødeprodukter. For hvert middel hentes `mittel` (eller `mittel_abgelaufen` med opbrugsfrist), `awg`, `awg_zulassung`, `awg_kultur`, `awg_aufwand`, `awg_wartezeit` og `awg_wartezeit_ausg_kultur`. For hver afgrøde hentes hele afgrødetræet opad via `kultur_gruppe` samt tyske navne fra `kode`.
- Idempotent: Afgrøder, doser og karenstider erstattes pr. anvendelse, og anvendelser, som BVL har trukket tilbage, slettes lokalt.
- Planlagt opgave hver uge, plus knappen "BVL-Daten jetzt abgleichen" på listen over BVL-midler.

**2. Kontroller ved hver udbringning** (knappen *Pflanzenschutz prüfen*, og automatisk ved *Bestätigen*)

| Kontrol | Niveau |
|---|---|
| Midlet findes ikke i BVL-data | blokerer |
| Godkendelsen er udløbet: inden for opbrugsfristen / efter | advarsel / blokerer |
| Afgrøden (EPPO) er ikke omfattet af en gyldig anvendelse, enten direkte eller via afgrødegruppe, eller den er undtaget (`AUSGENOMMEN=J`) | blokerer |
| Dosis/ha over maksimum. Omregnes fra produktets enhed (fx ml) til BVL's enhed (l/ha, ml/ha, kg/ha, g/ha) | blokerer |
| Dosisenheden kan ikke sammenlignes | advarsel |
| Antal anvendelser pr. afgrøde over maksimum | blokerer |
| Mindsteinterval mellem anvendelser er ikke overholdt (når enheden er dage) | advarsel |
| Ingen anvender, eller anvender uden gyldigt Sachkundenachweis | blokerer |
| Mangler skadegører/begrundelse | advarsel |
| Karenstid uden antal dage (BVL-bemærkning) | advarsel |

Blokerende kontroller kan kun tilsidesættes af en **lagerchef** (`stock.group_stock_manager`) med en skriftlig begrundelse. Begrundelsen gemmes på optegnelsen og i chatten. Når en blokering stopper bekræftelsen, bogføres der hverken lager, timer eller omkostninger.

**3. Optegnelser (`farm.ppp.application`)**: én linje pr. middel × dyrkningsforløb × udbringning med dato og klokkeslæt (start/slut), mark/bed, areal, afgrøde (EPPO + navn), BBCH, middel + godkendelsesnr., anvendelses-ID, dosis/ha + enhed, samlet mængde, skadegører/begrundelse, anvender(e), maskine, karenstid og "høst tidligst" samt evt. begrundelse for tilsidesættelse. Optegnelser slettes aldrig. Returneres en Maßnahme, markeres de som *storniert* og tæller så ikke længere med i antal anvendelser eller karenstid.

**4. Karenstid:** Dyrkningsforløbet får *Ernte frühestens* (det seneste karenstidsudløb). En høst før den dato afvises, også fra hurtigregistreringen. Kun en lagerchef kan godkende den med begrundelse. Karenstiden er den mest specifikke række for afgrøden (selve afgrøden går foran afgrødegruppen), og afgrøder, der er undtaget fra karenstidsrækken, springes over.

**5. Eksport** (*Pflanzenschutz → Export*): Periode og marker giver en CSV (semikolon, decimalkomma, UTF-8 med BOM til Excel) og en JSON-fil (`farm_core.ppp_records.v1`). Kolonnerne er defineret ét sted (`wizard/ppp_export.py`, `COLUMNS`), så de kan tilpasses det officielle maskinlæsbare format.

**Andet:** Sachkundenachweis (nr. + gyldig til) på medarbejderen. BBCH pr. dyrkningsforløb og skadegører pr. middel på Maßnahmen. Hurtigregistreringen har felterne skadegører og BBCH og sætter automatisk typen *Pflanzenschutz*, når der vælges et plantebeskyttelsesmiddel. Produktformularen viser koblingen til BVL-midlet.

## Afprøvet mod det rigtige BVL-API (29.11.2026)

GitHub Actions kan nå `psm-api.bvl.bund.de`. Docker-smoketesten synkroniserer et rigtigt middel, og workflowet *BVL API probe* viser de rå svar. Det rettede modulet på disse punkter (detaljer i `docs/bvl-live-2026-11.md`):

- **Enheder er koder** (kodeliste 25): `LH` = l/ha, `KH` = kg/ha, `GH` = g/ha, `LA` = l/100 m², `GL` = g/l; intervalenhed `D` = dage (kodeliste 29). Dosiskontrollen slog tidligere aldrig til med live-data; nu oversættes koderne.
- **Samme kode i flere kodelister** (`FX` = "Freiland" i liste 4, "Frankreich" i liste 3): opslag sker pr. kodeliste, spærrede koder (`SPERRE = J`) bruges ikke.
- **Maks. anvendelser** står i `anwendungen_max_je_vegetation` (og `anwendungen_anz_je_befall`); `…_je_kultur` leveres ikke.
- **Aktivstofindhold** står i `gehalt_rein_grundstruktur`, når `gehalt_rein` er 0.
- **Afstand til vand:** `abstand` er ofte tom; afstanden pr. abdriftsklasse står i `auflage_redu` ("50 %" / " 20") og i `redu_abstand` som tekst ("50 % 20,75 % 15,90 % 15"). Tom `abstand` med reducerede afstande betyder: kun med abdriftmindernde udstyr – det blokerer nu uden udstyrsklasse.
- **BBCH-interval** pr. anvendelse (`stadium_kultur_von/bis`) kontrolleres nu mod bedets BBCH (advarsel).
- **Påkrævet tankblandingspartner** blokerer nu (med override som de øvrige blokeringer).

## Før produktion: skal afklares

1. **Synk med kundens egne midler** og stikprøve mod etiketterne (live-API'et er afprøvet med andre midler).
2. **Dosisenheder:** de almindelige arealenheder er kortlagt; sjældne enheder (pr. plante, pr. m³, pr. 100 l) giver en advarsel, ikke en blokering.
3. **Anvendelsesområde (`ANWENDUNGSBEREICH`)** kontrolleres nu mod bedets dyrkningsform ud fra BVL's kodetekst (Freiland / Gewächshaus): forkert område blokerer, ukendt kode giver en advarsel, folietunnel blokerer aldrig (etiketten afgør). Kodeteksterne skal bekræftes ved første live-synk.
4. **Intervalenhed:** Mindsteintervallet kontrolleres kun, når enheden er dage (`T`/`Tag`).
5. **Optegnelsernes indhold og eksportformat** skal bekræftes af Landwirtschaftskammer eller en rådgiver ud fra VO (EU) 2023/564 og den tyske gennemførelse. Formatet for den maskinlæsbare levering er ikke fastlagt her.
6. Kontrollerne støtter landmanden, men **erstatter ikke brugsanvisningen** (Anwendungsbestimmungen, Auflagen, afstandskrav er ikke med).

## Sikring efter review (nov. 2026)

- Anvendelsesområde kontrolleres (se ovenfor); karenstid vælges kun blandt rækker for bedets område.
- Afhænger maksimal dosis af en betingelse (`AUFWANDBEDINGUNG`), vises en advarsel med alle betingelser og værdier.
- Advarsel, når BVL-data er ældre end 40 dage eller aldrig synkroniseret (`farm_crop_protection.max_data_age_days`).
- Synkronisering pr. godkendelsesnummer i eget savepoint: én fejl stopper ikke resten; fejl gemmes i `farm_crop_protection.last_sync_errors`.
- Anvendelser, som BVL trækker tilbage, arkiveres i stedet for at blive slettet.
- Kontrolrækker er skrivebeskyttede for brugere; optegnelser kan ikke ændres eller slettes af brugere.

## Del 2: aktivstoffer, pålæg og tankblanding (nov. 2026)

- **Aktivstoffer** (`wirkstoff`, `wirkstoff_gehalt`): vises på BVL-midlet, gemmes på hver optegnelse og kommer med i eksporten ("Wirkstoffe").
- **Pålæg og anvendelsesbestemmelser** (`auflagen`, både på middel og pr. anvendelse; kulturspecifikke kun for den kultur): koder og tekster vises.
  - **Afstand til overfladevand (NW-koder):** bedet registreres med *grænser op til vand* og den afstand, der normalt holdes. Udstyret får en **abdriftsklasse** (50/75/90/95/99 %); den reducerede afstand hentes fra `auflage_redu`. For kort afstand blokerer, ukendt afstand advarer, og en ekstra afstand på den enkelte Maßnahme (fx usprøjtet stribe) kan angives. Afstand og abdriftsklasse gemmes på optegnelsen og eksporteres.
  - **Saumstrukturer (NT-koder)** og øvrige pålæg vises som påmindelse.
- **Tankblanding** (`awg_partner`, `awg_partner_aufwand`): godkendt blanding vises; partnerens maksimale dosis i blandingen kontrolleres (advarsel); en påkrævet partner, der mangler, giver en advarsel; ikke-listede blandinger får en henvisning til etiketten.
- **Rettet:** dosis i BVL-enheden l/m² blev ganget i stedet for divideret (1 l/m² = 10.000 l/ha).

Klassifikationen af pålæg (NW/NT) og af blandingstyper ("vorgeschrieben" i kodeteksten) bygger på BVL's koder og skal bekræftes ved første live-synk.

## Ikke med (endnu)
Hældnings-/ranker-pålæg, der kræver geodata; GHS-faremærkning; automatisk kontrol af Saum-afstande.
