# Farm Nutrient – DüV (fase 3)

Gødningsplanlægning og -dokumentation efter den tyske Düngeverordnung oven på `farm_core`.

## Funktioner

- **Regelsæt (versioneret):** alle lovtal ligger som data – væsentlige mængder (50 kg N / 30 kg P2O5 pr. ha og år), registreringsfrist (14 dage), 10 % organisk N fra forrige år, humusfradrag (>4 % → 20 kg N), maks. 10 % efterfølgende tillæg, 20 % reduktion i Nitratgebiete, 170 kg organisk N/ha, Sperrfristen. Et nyt lovtrin = et nyt regelsæt; godkendte beregninger kan ikke ændres bagud.
- **Anlage 4 Tabelle 4:** 78 grøntsagskulturer med N-Bedarfswert, Ertragsniveau, Probenahmetiefe, fradrag som forfrugt og trin for udbytteafvigelse (Tabelle 5: 20 eller 40 kg pr. 20 %). Kulturen kobles via feltet *DüV crop code* på afgrødeproduktet (fx `moehren_wasch`).
- **Düngebedarfsermittlung pr. dyrkningsforløb (Satz):** linjerne følger Anlage 4 Tabelle 1. Udfyldes automatisk: Nmin og humus fra godkendt jordprøve, gennemsnitsudbytte fra de seneste 5 års høst (kg → dt), organisk N fra forrige år på bedet, forfrugt på samme bed med fradrag (evt. reduceret med 2/3 ved sen Nmin-prøve). Godkendes og låses; efterfølgende tillæg kun med begrundelse og højst 10 %.
- **Kontrol før hver gødskning:**
  - *Blokerer:* ingen godkendt DBE over væsentlige mængder; tilgængeligt N over behovet; Sperrfrist (N til grøntsager 1.12.–31.1.; fast gødning/kompost og P-gødning 1.12.–15.1.; fast gødning/kompost i Nitratgebiet 1.11.–31.1.; drivhus undtaget).
  - *Advarer:* P2O5 over behov; over reduceret behov i Nitratgebiet; organisk N over 170 kg/ha; registrering senere end 14 dage; gødskning efter høst; gødning uden næringsindhold.
  - Kun lagerchef kan tilsidesætte – med begrundelse, gemt på posten.
- **Økologisk drift (EU 2018/848):** markeres på firmaet; så blokeres gødninger, der ikke er markeret som tilladt (VO (EU) 2021/1165 bilag II).
- **Schlagpass:** tilføjer DBE og gødningsoptegnelser til Schlagpass fra `farm_core`.
- **Optegnelser (§ 10 (2)):** én linje pr. gødning × forløb: mark, bed og størrelse, gødning, type og mængde, Gesamt-N, tilgængeligt N, NH4-N, P2O5, K2O, registreringsdato og "for sent". Slettes aldrig; retur → storniert.
- **Anlage 5 (årsopgørelse):** behov N/P2O5, tilført N mineralsk/organisk, tilgængeligt N, P2O5, K2O, organisk N pr. ha, Nitratgebiet-kontrol, frist 31.3. Pr. mark, PDF-rapport, CSV-eksport af årets optegnelser. Kan låses.

## Produktdata

På gødningsprodukter (fanen *Fertilizer / DüV*): type, kg N, NH4-N, P2O5, K2O **pr. enhed af produktets måleenhed** (KAS 27 i kg → 0,27; gylle i m³ → fx 4,2) og tilgængeligt N i % (mineralsk 100; organisk efter NH4-andel / Mindestwirksamkeit Anlage 3). På afgrøder: DüV-kode og P2O5-fraførsel pr. dt.

## Forbehold – skal afklares før produktion

1. Tabelværdierne er overført fra Anlage 4 (gesetze-im-internet.de, nov. 2026) og bør stikprøvekontrolleres mod originalteksten.
2. Delstatsregler (Landesdüngeverordnung, afgrænsning af Nitratgebiete, ekstra krav dér) er ikke med – læg dem ind som eget regelsæt.
3. Sperrfrist "fra høst af sidste hovedafgrøde" kan ikke afgøres automatisk; modulet advarer kun.
4. P-behov er forenklet (fraførsel × udbytte); begrænsninger ved høj P-forsyningsklasse er ikke implementeret.
5. 170 kg-grænsen regnes på hele bedriftens markareal; kompostens 3-års-fordeling er ikke med.
6. Format for Anlage 5 og optegnelser bør godkendes af Landwirtschaftskammer.

Beregningerne støtter landmanden, men erstatter ikke rådgivning.
