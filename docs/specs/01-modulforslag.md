Her er et forslag til en logik, der kan bygges som Odoo-modul til grøntsagsgartnere. Jeg bruger Plantivo-siden, du delte, som funktionsreference: mark-/afgrødedokumentation, gødningsbehov og -registrering, plantebeskyttelse, advarsler, mobil registrering, applikationskort, rapporter og personlig rådgivning. Odoo kan samtidig være grundlag for lager, indkøb, produktion og økonomi.

## 1. Grundmodel: fra jord til økonomi

Tænk systemet som en kæde:

```mermaid
flowchart LR
    A[Bed / markstykke] --> B[Jordprøver og jordhistorik]
    B --> C[Afgrødeplan]
    C --> D[Næringsstof- og gødningsplan]
    D --> E[Arbejdsplan og kalender]
    E --> F[Registrering af udførte opgaver]
    F --> G[Høst og lager]
    G --> H[Salg og økonomi]
    F --> I[Forbrug: frø, gødning, planteværn, timer]
    I --> H
    F --> J[Rapporter og kontrolspor]
```

Den centrale idé er, at alle registreringer knyttes til **et bestemt bed/markstykke, en afgrødesæson og en afgrøde**. Så kan I følge både agronomi og økonomi for samme produktion.

## 2. De vigtigste datamodeller

### A. Bed / markstykke

Et bed eller markstykke bør have:

- Navn og entydig ID
- Areal og enhed: m², ha eller bedmål
- Placering, evt. GPS-polygon
- Jordtype og drænings-/vandingsforhold
- Dyrkningsform: friland, tunnel, drivhus, højbed
- Historik over afgrøder, jordprøver, behandlinger og høst
- Status: aktivt, i hvile, dækningsafgrøde, omlagt

Lav gerne separate felter for **dyrkningsarealet** og **det areal, en konkret aktivitet faktisk omfatter**. En gødningsbehandling kan eksempelvis kun dække en del af bedet.

### B. Jordprøver

En jordprøve bør være en dateret måling, ikke blot et sæt felter på bedet:

- Prøvedato, prøve-ID og laboratorium
- Dybde og prøveområde
- pH
- Kalkstatus, hvis laboratoriet måler det
- Organisk stof/humus
- N, P, K, Mg, Ca og evt. S
- Jordtype, tekstur og CEC, hvis tilgængeligt
- Måleenhed, analysemetode og laboratorium
- Vedhæftet analyserapport
- Kvalitetsstatus: foreløbig, godkendt eller erstattet

Gem både den oprindelige laboratorieværdi og en normaliseret værdi. Systemet må ikke sammenligne tal, før det ved, om de fx er angivet som mg/kg, kg/ha, procent eller en bestemt næringsstofform.

### C. Afgrøde og dyrkningsvariant

En afgrøde skal have en profil med krav og standarder:

- Afgrødeart og sort
- Dyrkningsform og produktionsmål
- Forventet udbytte
- Vækstperiode og sæson
- Næringsstofbehov eller optag pr. areal og udbyttemål
- Jord- og pH-præferencer
- Planteafstand, rækkebredde og frømængde
- Sædskiftefamilie og pausekrav
- Typiske så-, plante-, pleje- og høstvinduer
- Kilder og versionsdato for anbefalingerne

Undgå at gemme ét universelt “minimumskrav” pr. afgrøde. Behovet afhænger blandt andet af jordtype, dyrkningsform, sort, forventet udbytte og lokale anbefalinger. Vis derfor **anbefalet interval**, datagrundlag og en tydelig “skal vurderes”-status, når data er utilstrækkelige.

### D. Afgrødeplan / sæson

En planpost bør forbinde:

- Bed
- Afgrøde og sort
- Sæson/år
- Areal
- Så-/plantemetode
- Forventet udbytte
- Planlagt start og slut
- Forrige afgrøde og næste planlagte afgrøde
- Status: kladde, godkendt, aktiv, afsluttet

Tillad flere dyrkningsforløb på samme bed i løbet af året, fx salat → spinat → efterafgrøde. Det kræver, at systemet holder styr på perioder og eventuelle overlap.

## 3. Gødningsplan: beregningslogik

En enkel “afgrødekrav minus jordtal” er ikke tilstrækkelig. Jordprøver angiver ikke nødvendigvis den mængde næringsstof, afgrøden kan optage i den aktuelle sæson.

Brug i stedet en **sporbar beregningskæde** pr. næringsstof:

1. **Bestem afgrødens behov**  
   Brug afgrødeprofil, dyrkningsform og forventet udbytte.

2. **Beregn jordens bidrag**  
   Brug godkendte lokale metoder på baggrund af jordprøve, jordtype og eventuelt historik. Vis, hvilken metode og prøve der er brugt.

3. **Medregn andre bidrag og fradrag**  
   Fx husdyrgødning, kompost, tidligere tilførsel, eftervirkning, dækningsafgrøde og eventuelt vandingsvand, hvis det er relevant og datagrundlaget findes.

4. **Beregn restbehov**  
   Systemet viser restbehov pr. næringsstof og markerer usikkerhed eller manglende data.

5. **Vælg gødningsprodukt**  
   Produktet har deklareret indhold pr. næringsstof, organisk/mineralsk type, enhed og eventuelt batchnummer.

6. **Beregn produktmængde**  
   Fordel behovet mellem produkter og behandlingstidspunkter. Vis resultatet både som produktmængde pr. bed og næringsstofmængde pr. areal.

7. **Kontrollér planen**  
   Advar ved overskridelser, manglende prøve, inkompatible enheder, ukendt produktindhold, lukkede perioder eller relevante lokale regler.

8. **Sammenlign plan med udført arbejde**  
   Den faktiske mængde og dato registreres separat. Planen må ikke overskrives af udførelsen.

Det er vigtigt at skelne mellem **jordens måleværdi**, **afgrødens behov**, **anbefalet tilførsel** og **faktisk udført tilførsel**. Systemet bør vise alle fire.

## 4. Produktionsflow og kalender

Kalenderen bør kombinere tilbagevendende afgrødeopgaver med faktiske arbejdsregistreringer:

- Såning, prikling og udplantning
- Jordbearbejdning og klargøring
- Gødskning og kalkning
- Vanding og vandingskontrol
- Ukrudtsbekæmpelse og jorddækning
- Plantebeskyttelse og observationer
- Høst, sortering, pakning og levering
- Rengøring, vedligehold og sæsonafslutning

Opgaver skal kunne dannes fra afgrødeprofilens intervaller, men kunne flyttes manuelt. En planlagt dato er ikke det samme som en udført dato. Registreringen bør som minimum have dato, bed, afgrøde, medarbejder, aktivitet, mængde, enhed, anvendt produkt og kommentar/billede.

### Startliste over afgrøder

Dette er en praktisk startliste til en grøntsagsproduktion — ikke en færdig database med dyrkningsdatoer. De konkrete datoer bør konfigureres efter land, region, dyrkningsform og sort.

| Gruppe | Afgrøder |
|---|---|
| Bladgrønt og salater | Hovedsalat, pluksalat, romainesalat, baby leaf, spinat, bladbede, mangold, grønkål, pak choi, mizuna, tatsoi, rucola, endivie, radicchio, feldsalat, cikorie |
| Kål | Hvidkål, rødkål, savojkål, spidskål, grønkål, rosenkål, blomkål, broccoli, romanesco, kinakål, kålrabi |
| Rodfrugter | Gulerod, pastinak, persillerod, selleri, rødbede, radise, ræddike, majroe, skorzonerrod, havrerod |
| Løg og porrer | Løg, rødløg, skalotteløg, forårsløg, porre, hvidløg, purløg |
| Bælgfrugter | Ært, sukkerært, bønne, buskbønne, stangbønne, hestebønne |
| Frugtgrøntsager | Tomat, cherrytomat, agurk, cornichon, peberfrugt, chili, aubergine, squash, courgette, græskar, melon |
| Kartofler og knolde | Kartoffel, sødkartoffel, jordskok |
| Majs og andre | Sukkermajs, fennikel, bladselleri, knoldselleri, asparges, rabarber |
| Urter | Persille, koriander, dild, basilikum, timian, oregano, rosmarin, salvie, mynte, estragon |
| Dæknings- og efterafgrøder | Phacelia, sennep, olieræddike, kløver, rajgræs, rug, havre, boghvede |

For hver afgrøde bør I senere tilføje sorter, dyrkningsforløb, så-/plantetider, høstvinduer og relevante krav. En tomat i drivhus og en tomat på friland bør fx kunne være to forskellige dyrkningsprofiler.

## 5. Odoo: hvad kan genbruges?

Odoo-version og installerede apps er ikke oplyst, så nedenstående er en løsningsskitse — de konkrete modelnavne og integrationer skal tilpasses jeres version.

| Behov | Odoo-grundlag | Tilpasning |
|---|---|---|
| Kunder og leverandører | Contacts | Gartner, rådgiver, laboratorie, leverandør og aftager |
| Produkter og lager | Products, Inventory | Frø, gødning, planteværn, emballage og høstede varer; batch/lot og udløbsdato |
| Indkøb | Purchase | Bestilling af input og kobling til bed/sæson/projekt |
| Produktion | Manufacturing, hvis det passer til jeres proces | Produktionsordre eller tilpasset “dyrkningsforløb” pr. bed og afgrøde |
| Økonomi | Accounting | Fakturaer, omkostninger, indtægter og rapportering |
| Arbejdstid | Timesheets eller Planning | Timer pr. aktivitet, bed og sæson |
| Opgaver | Project, Planning eller Calendar | Agronomiske opgaver og sæsonplan |
| Sporbarhed | Inventory lots/serials | Batchnumre for input og høstpartier |
| Mobil brug | Odoo-mobil/web | Hurtig registrering i marken, evt. offlinebehov skal afklares |
| Egne data | Nyt modul | Bed, jordprøver, afgrødeprofiler, gødningsplan, markaktiviteter og plantebeskyttelseslog |

**Vigtigt:** En grøntsagshave er ikke automatisk en fabrik. Afprøv først, om Odoos Manufacturing passer til jeres behov, før I bygger hele dyrkningslogikken ovenpå produktionsordrer. I kan også lade et særskilt landbrugsmodul eje bed, sæson og agronomiske registreringer og sende forbrug, høst og omkostninger til Odoo.

## 6. Ressource- og økonomispor

For hver afgrøde pr. bed og sæson bør systemet kunne beregne:

- Frø og planter: planlagt og faktisk mængde samt kostpris
- Gødning, kalk og jordforbedring: produkt, mængde, batch og pris
- Plantebeskyttelse: produkt, mængde, dato og bruger
- Arbejdstid pr. aktivitet
- Maskiner, energi, vand og emballage, hvis I vil medregne dem
- Høstet mængde, kvalitet, kassation og salgbar andel
- Omsætning, direkte omkostninger og dækningsbidrag

Et godt Odoo-koblingspunkt er en **analytisk konto eller analytisk dimension pr. bed/sæson/afgrødeforløb**. Så kan indkøb, timer, fakturaer og omsætning samles økonomisk uden at blande dem sammen med de agronomiske planer.

## 7. Funktioner, der bringer modulet tættere på Plantivo

Ud fra Plantivo-siden bør I overveje disse funktionsområder:

1. **Mark-/bedjournal** med afgrødehistorik og mobil registrering.
2. **Jordprøver** med laboratoriedata, rapportbilag og historik.
3. **Gødningsplan og gødningsjournal** med planlagt vs. udført.
4. **Plantebeskyttelsesjournal** med produkt, dosering, areal, dato og bruger.
5. **Regel- og advarselsmotor** med versionsstyrede regler og tydelig forklaring af advarsler.
6. **Kalender og arbejdsopgaver** til sæsonplanlægning og udførelse.
7. **Lager og sporbarhed** for input og høst.
8. **Rapporter og dokumentation** til intern styring og relevante kontroller.
9. **Import og eksport** af felter, jordprøver og eksisterende data.
10. **Applikationskort/ISOBUS** som et senere udvidelsesområde — særligt hvis målgruppen bruger præcisionsudstyr.
11. **Rådgivningsfunktion** med deling af data, kommentarer og godkendelser.

Regler for gødskning og plantebeskyttelse varierer efter land, region, afgrøde og dato. Byg dem derfor som konfigurerbare, versionsstyrede regler — ikke som hårdkodede tal — og få beregningsmetoderne fagligt og juridisk kvalitetssikret for det land, systemet skal bruges i.

## 8. Foreslået rækkefølge

**Fase 1 — grundstammen:** bed, jordprøve, afgrøde, sæsonplan, opgaver, inputforbrug og simpel økonomisk opfølgning.

**Fase 2 — agronomien:** gødningsberegning, produktdeklarationer, plantebeskyttelsesregistrering, advarsler og rapporter.

**Fase 3 — integrationer:** dataimport, laboratorier, kort/GPS, applikationskort og evt. ISOBUS.

**Fase 4 — forbedring:** udbytteanalyse, dækningsbidrag pr. afgrøde, sædskifteanbefalinger og beslutningsstøtte.

Den første designbeslutning, der er vigtigst at få på plads, er jeres enhed for dyrkningsplanen: **bed**, **markstykke** eller begge dele. For grøntsagsgartnere vil jeg typisk modellere et større markstykke som et område, der kan opdeles i flere bede, og knytte den konkrete afgrødeplan til bedet.