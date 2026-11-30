# Farm Nutrient – DüV (fase 3)

Gødningsplanlægning og -dokumentation efter den tyske Düngeverordnung oven på `farm_core`.

## Funktioner

- **Regelsæt (versioneret):** alle lovtal ligger som data – væsentlige mængder (50 kg N / 30 kg P2O5 pr. ha og år), registreringsfrist (14 dage), 10 % organisk N fra forrige år, humusfradrag (>4 % → 20 kg N), maks. 10 % efterfølgende tillæg, 20 % reduktion i Nitratgebiete, 170 kg organisk N/ha, Sperrfristen. Et nyt lovtrin = et nyt regelsæt; godkendte beregninger kan ikke ændres bagud.
- **Anlage 4 Tabelle 4:** 78 grøntsagskulturer med N-Bedarfswert, Ertragsniveau, Probenahmetiefe, fradrag som forfrugt og trin for udbytteafvigelse (Tabelle 5: 20 eller 40 kg pr. 20 %). Kulturen kobles via feltet *DüV crop code* på afgrødeproduktet (fx `moehren_wasch`).
- **Düngebedarfsermittlung pr. dyrkningsforløb (Satz):** linjerne følger Anlage 4 Tabelle 1. Udfyldes automatisk: Nmin og humus fra godkendt jordprøve, gennemsnitsudbytte fra de seneste 5 års høst (kg → dt), organisk N fra forrige år på bedet, forfrugt på samme bed med fradrag (evt. reduceret med 2/3 ved sen Nmin-prøve). Organisk N regnes pr. Düngejahr: 10 % af forrige års organiske gødning uden kompost, kompost med 4 % / 3 % / 3 % i de tre følgende år (§ 4 (1) Nr. 5). Før godkendelse skal Nmin-kilden angives (§ 4 (4) Nr. 1): egen godkendt prøve, anbefaling fra delstatens myndighed eller sammenlignelige arealer (de to sidste med reference). Mangler fradrag for planterester (ingen DüV-kode eller ingen værdi), skrives en note på beregningen. Godkendes og låses; efterfølgende tillæg kun med begrundelse og højst 10 %.
- **Kontrol før hver gødskning:**
  - *Blokerer:* ingen godkendt DBE over væsentlige mængder; tilgængeligt N over behovet; Sperrfrist (N til grøntsager 1.12.–31.1.; fast gødning/kompost og P-gødning 1.12.–15.1.; fast gødning/kompost i Nitratgebiet 1.11.–31.1.; drivhus undtaget).
  - *Blokerer også:* bioaffald (BioAbfV) over 20 t tørstof/ha på tre år på bedet, 30 t ved lave tungmetaller (§ 6 BioAbfV).
  - *Advarer:* bioaffald uden tørstof-% eller kvalitetsdokument; bedriftens samlede tilgængelige N over det reducerede behov i Nitratgebiete (§ 13a); P2O5 over behov; over reduceret behov i Nitratgebiet; organisk N over 170 kg/ha (kompost tælles med en tredjedel i tre år, dvs. 510 kg/ha på tre år, § 6 (4)); registrering senere end 14 dage; gødskning efter høst; gødning uden næringsindhold.
  - Kun lagerchef kan tilsidesætte – med begrundelse, gemt på posten.
- **Økologisk drift (EU 2018/848):** markeres på firmaet; så blokeres gødninger, der ikke er markeret som tilladt (VO (EU) 2021/1165 bilag II).
- **Nmin fra delstaten (§ 4 (4) Nr. 1 b):** marken kan få en naturregion (SH: Östliches Hügelland, Geest, Marsch). Uden egen Nmin-analyse foreslår beregningen Landwirtschaftskammerens værdi: årets Nitratmessdienst, hvis den findes, ellers den langjährige værdi (LKSH, stand 15.10.2025: 35 / 18 / 49 kg N/ha i 0–90 cm). Kilde og reference udfyldes automatisk. Afviger en nyere målt værdi med 10 kg eller mere fra den langjährige, vises en advarsel om at korrigere. Nye værdier tastes under *Konfiguration → Nmin-Werte*; værdier for en bestemt afgrøde/sædskifte vælges manuelt.
- **Schleswig-Holstein, røde områder:** delstaten forfølger p.t. ikke overtrædelser af de skærpede regler, der kun gælder røde områder (efter BVerwG-dommen om den bayerske Landesdüngeverordnung). Modulets Nitratgebiet-tjek giver kun advarsler og kan stå uændret.
- **Anbauverband (Bioland, Naturland …):** vælges på firmaet ved økologisk drift. Alle tal er data på *Organic associations* (opdateres når retningslinjerne ændres):
  - *Blokerer:* gødning, der ikke er markeret som tilladt af forbundet (positivliste, fx Bioland Anhang 5.12.3, eller "geeignet für …" på Prüfzeugnis).
  - *Advarer:* anrechenbarer N over forbundets grænse som gennemsnit af frilandsarealet (drivhus kan holdes udenfor) – samlet og for indkøbt gødning (produkter markeret *Produced on the farm* tæller ikke som indkøb).
  - Anrechnung pr. type (fast gødning/kompost og gylle/handelsgødning) og evt. fast kg N pr. t friskvægt for godkendt kompost.
  - Strengere kompostgrænse (t TM/3 år) end BioAbfV, hvis forbundet har en; gælder bioaffaldskompost.
  - Årsopgørelsen viser forbundstallene separat – de er ikke en del af Anlage 5.
  - Bioland er lagt ind efter Bioland-Richtlinien 23./24.03.2026: grøntsager på friland højst 110 kg N/ha, indkøb højst 110 kg N/ha (ager/grønland 40), anrechnung 50 % / 75 %, godkendt grønkompost og Biotonne-kompost 2 kg N/t FM. Naturland er oprettet med 110 kg som *ikke afstemt* – tjek mod Naturlands aktuelle retningslinjer.
- **Schlagpass:** tilføjer DBE og gødningsoptegnelser til Schlagpass fra `farm_core`.
- **Optegnelser (§ 10 (2)):** én linje pr. gødning × forløb: mark, bed og størrelse, gødning, type og mængde, Gesamt-N, tilgængeligt N, NH4-N, P2O5, K2O, registreringsdato og "for sent". Slettes aldrig; retur → storniert.
- **Anlage 5 (årsopgørelse):** forløb efter høstår, N-behov (linje 12) og N-grænse inkl. efterfølgende tillæg hver for sig, behov P2O5, tilført N mineralsk/organisk, tilgængeligt N, P2O5, K2O, organisk N pr. ha, Nitratgebiet-kontrol, frist 31.3. Pr. mark, PDF-rapport, CSV-eksport af årets optegnelser. Kan låses.

## Produktdata

På gødningsprodukter (fanen *Fertilizer / DüV*): type, kg N, NH4-N, P2O5, K2O **pr. enhed af produktets måleenhed** (KAS 27 i kg → 0,27; gylle i m³ → fx 4,2) og tilgængeligt N i % (mineralsk 100; organisk efter NH4-andel / Mindestwirksamkeit Anlage 3). Kompost og bioaffald: tørstof-% (Prüfzeugnis), flag for BioAbfV og lave tungmetaller samt reference til kvalitetsdokumentet. Anlage 3-minimumsvirkning foreslås automatisk (gylle 60 %, fast gødning 25 %, kompost 5 %, grønkompost 3 %). Grænser i DüMV, EU 2019/1009 (fx Cd) og EU-Öko bilag II er markedsføringsregler for producenten; modulet gemmer kun dokumentreferencen og tjekker dem ikke. På afgrøder: DüV-kode og P2O5-fraførsel pr. dt.

## Forbehold – skal afklares før produktion

1. Tabelværdierne er overført fra Anlage 4 (gesetze-im-internet.de, nov. 2026) og bør stikprøvekontrolleres mod originalteksten.
2. Delstatsregler (Landesdüngeverordnung, afgrænsning af Nitratgebiete, ekstra krav dér) er ikke med – læg dem ind som eget regelsæt.
3. Sperrfrist "fra høst af sidste hovedafgrøde" kan ikke afgøres automatisk; modulet advarer kun.
4. P-behov er forenklet (fraførsel × udbytte); begrænsninger ved høj P-forsyningsklasse er ikke implementeret.
5. 170 kg-grænsen regnes på hele bedriftens markareal.
6. Format for Anlage 5 og optegnelser bør godkendes af Landwirtschaftskammer.

Beregningerne støtter landmanden, men erstatter ikke rådgivning.
