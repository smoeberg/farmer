# GAP-05 – BK50-attributmapping til GIS-test

**Status pr. 2026-12-04:** Feltlisten nedenfor er aflæst fra LfU-SH's officielle dokumentation for BK50-attributtabellen (stand 08.12.2025). Dette er et importgrundlag – ikke et gennemført WFS-udtræk eller en bestået Farmer-importtest.

Officiel dokumentation: [Dokumentation zur Attributtabelle der Bodenkarte 1:50.000 (BK50), PDF](https://umweltportal.schleswig-holstein.de/documents/igc_llur/29835e59-7804-40bb-9ccb-31fdbbab0eaf/Doku_Attributtabelle_BK50_Dez_25.pdf).

## Felter og anbefalet håndtering

| Kildeattribut | Kildetype | Betydning | Importregel |
|---|---|---|---|
| `OBJECTID` / `FID` | Objekt-ID | Kildens feature-identifikator | Gem som `source_feature_id`; må ikke antages globalt stabil på tværs af publiceringer |
| `Shape` | Polygon | Geometri | Bevar original geometri og CRS; valider gyldighed før transformation |
| `LEG_NR` | Long | Entydig kombination af bodentype, jordart, geogenese og stratigrafi | Gem som kildeklassifikationskode; må ikke forveksles med farvelegendens `Sort` |
| `BT_BK50` | String | Bodentype-kode efter KA5 | Gem uændret som kildekode |
| `BA_BK50` | String | Jordartslagfølge/-sammensætning efter KA5 | Gem uændret; skråstreger og dybdeinddeling er semantiske |
| `Geo_BK50` | String | Geogenese-/udgangsmaterialelag | Gem uændret |
| `Strt_BK50` | String | Stratigrafisk lagfølge | Gem uændret |
| `Sort` | Double | Farvelegendekode knyttet til `BT_BK50` | Kun præsentation; ikke faglig klassifikationsnøgle |
| `Text_BT` | String | Bodentype i fuld tekst | Bevar som læsbart label |
| `Ebene1`, `Ebene2` | String | Over-/underordnet gruppering af bodentyper | Bevar som kategoriseringsmetadata |
| `FREQUENCY` | Long | Antal polygoner med samme `LEG_NR` | Statistikmetadata; ikke markens areal |
| `Shape_Area` | Double | Polygonareal i m² | Brug kun som kildeareal; sammenlign med beregnet areal efter CRS-kontrol |

## Importkontrakt for Farmer

1. Registrér kilde, hentetidspunkt, WFS-lag, CRS, outputformat og checksum sammen med testudtrækket.
2. Bevar rå attributter og rå geometri; normaliserede felter må ikke overskrive kildedata.
3. Kontrollér at geometri er polygon/multipolygon, ikke tom, og gyldig. Registrér ugyldige features som afvigelser – reparér dem ikke lydløst.
4. Kontrollér at `LEG_NR` er numerisk, at klassifikationsfelter bevares som tekst, og at `Shape_Area` ikke forveksles med `FREQUENCY`.
5. Kontrollér arealberegning efter reprojektion. Dokumentér CRS og enheder; beregn ikke m² direkte fra geografiske grader.
6. Markér BK50 som **REAL_REFERENCE**. Det er et regionalt jordkort i målestok 1:50.000 og må ikke bruges som erstatning for markens egne jordprøver eller laboratorieresultater.

## Hvad der stadig mangler

- WFS GetCapabilities kunne ikke hentes gennem den aktuelle webadgang; det konkrete feature type-navn, CRS og WFS-outputformat er derfor endnu ikke verificeret.
- Intet afgrænset BK50-featureudtræk er endnu hentet.
- Ingen Farmer-importtest er kørt på BK50-data.
- Et egentligt bedriftsscenarie kræver fortsat CUSTOMER_REAL-data; BK50 er kun en referencekilde.

## Kildebegrænsning

LfU-SH's dokumentation beskriver BK50-attributterne. Kortet er fladedækkende på delstatsniveau, men den geografiske målestok gør det uegnet til parcel-/markniveau-rådgivning. Brug det kun til grov jordklassifikation og GIS-importtest.
