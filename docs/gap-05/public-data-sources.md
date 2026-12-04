# GAP-05 – offentlige testdatakilder (Schleswig-Holstein)

**Status pr. 2026-12-04:** kildekatalog etableret. Statistikfilen i `data/gap-05/` er indsamlet. GIS- og BVL-kilder er verificeret som tilgængelige tjenester, men store originalfiler/API-udtræk er ikke kopieret ind i Git endnu. Nmin-publicering kræver særskilt rettighedsafklaring.

## Dataklasser

- **REAL_PUBLIC_AGGREGATE** – faktiske offentlige statistikdata på delstatsniveau; ikke bedriftsdata.
- **REAL_REFERENCE** – officielle geodata, lov-/myndighedsdata eller målinger; kan bruges som reference, ikke som kundens egne poster.
- **SYNTHETIC_SCENARIO** – konstrueret bedriftsscenarie, må aldrig mærkes som virkelig bedrift.
- **CUSTOMER_REAL** – anonymiserede/godkendte data fra en rigtig bedrift; fortsat ikke modtaget.

## Kilder

| Kilde | Klasse | Data/brug | Format/adgang | Licens/rettighed | Status |
|---|---|---|---|---|---|
| Statistikamt Nord, Gemüse und Erdbeeren 2025, C I 3 – j 25 SH | REAL_PUBLIC_AGGREGATE | Kultur, areal, antal bedrifter, udbytte og høstmængde på delstatsniveau | PDF/XLSX | Kildeangivelse; se originalrapport | Udvalgte tabeller indsamlet i CSV |
| Feldblöcke / LPIS / FLIK, UP-SH | REAL_REFERENCE | FLIK, areal, gyldighed, hovedanvendelse, ugunstigt område, miljøfølsomt græsland og nitratflag | WFS; SH-filformater via Umweltportal | Datenlizenz Deutschland Namensnennung 2.0 (kilde: MLLEV/UP-SH Feldblöcke-metadata) | Service identificeret; endnu ikke udtrukket |
| Bodenkarte SH 1:50.000 (BK50), LfU | REAL_REFERENCE | Jordtype, jordartssekvens, geogenese, stratigrafi og polygonareal | WFS/WMS; Shapefile ZIP (ca. 524.6 MB) | Datenlizenz Deutschland Namensnennung 2.0, Quellenvermerk LfU-SH | WFS verificeret; landsdækkende ZIP for stor til ukritisk repo-commit |
| BVL PSM-API | REAL_REFERENCE | Midler, godkendelser, anvendelser, kultur, skadegører, pålæg, ventetid, aktivstoffer og datoer | REST/JSON; tabeller inkl. `mittel`, `awg`, `auflagen`, `wirkstoff`, `stand` | Følg BVL's aktuelle brugsvilkår | API-dokumentation verificeret; udtræk/snapshot mangler |
| LKSH Nitratmessdienst 1/2026 | REAL_REFERENCE | Faktiske Nmin-målinger og regionale/kulturrelaterede referenceværdier | PDF/forsøgsdatabase | LKSH angiver begrænsning mod videreformidling uden tilladelse | Må ikke kopieres til repo før skriftlig tilladelse |
| Landwirtschaftskammer SH – Nmin/DüV vejledning | REAL_REFERENCE | Fortolkning af Nmin-reference og anvendelse i DüV | Web/PDF | Følg LKSH-vilkår | Kilde identificeret |
| Statistik Nord øvrige afgrøde-/arealtabeller | REAL_PUBLIC_AGGREGATE | Krydstjek og historik | XLSX/PDF | Kildeangivelse | Udvides efter behov |

## Verificerede officielle links

- Statistik Nord 2025 PDF: https://www.statistik-nord.de/fileadmin/Dokumente/C_I_3_j_25_SH.pdf
- Statistik Nord 2025 XLSX: https://www.statistik-nord.de/fileadmin/Dokumente/C_I_3_j_25_SH.xlsx
- Feldblöcke metadata: https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=C6219AFC-EEC9-4835-92FA-C7C0BF2DED37
- Feldblockfinder metadata: https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=938527BB-3BEB-4FFB-886B-EABE37C7EFCB
- BK50 metadata: https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=29835e59-7804-40bb-9ccb-31fdbbab0eaf
- BK50 WFS GetCapabilities: https://umweltgeodienste.schleswig-holstein.de/WFS_BodenkundlicheKarten?REQUEST=GetCapabilities&SERVICE=WFS
- WFS Fachthemen Umwelt GetCapabilities (herunder Feldblöcke-relaterede lag): https://umweltgeodienste.schleswig-holstein.de/WFS_UWAT?SERVICE=WFS&REQUEST=GetCapabilities
- BVL PSM-API Swagger: https://psm-api.bvl.bund.de/
- BVL API explanatory PDF: https://www.bvl.bund.de/SharedDocs/Downloads/04_Pflanzenschutzmittel/PSM_API_Erlaeuterungen.pdf?__blob=publicationFile&v=2
- LKSH Nmin service: https://www.lksh.de/landwirtschaft/duengung/nitratmessdienst/

## GIS – data handling decisions

1. Use WFS first for a bounded test extraction; do not commit the 524.6 MB statewide BK50 shapefile.
2. For Feldblöcke, use the WFS Fachthemen Umwelt endpoint (`WFS_UWAT`); for BK50 use `WFS_BodenkundlicheKarten`. Inspect GetCapabilities and record exact type names, CRS and supported output formats before any extraction.
3. For Farmer import tests, preserve original CRS and source attributes; create a derived, documented GeoJSON test slice only after selecting a spatial test area.
4. Feldblöcke are LPIS reference blocks, not a customer's Agrarantrag export or individual farm boundary. They validate geometry ingestion and reference attributes only.
5. BK50 metadata explicitly says the map is not suitable for parcel-level advice/planning. Use it for broad soil classification only, never as a replacement for soil sampling.

## BVL – data handling decisions

- API documentation states monthly refresh and provides `getAll`/`getByID` endpoints; `STAND` reports the database update date.
- The API documentation warns that some fields present in the monthly Access database may not yet be exposed through the API. Compare required fields against the module's actual use cases before claiming completeness.
- For a reproducible test fixture, capture retrieval timestamp, `STAND`, endpoint/table, response checksum and record IDs. Do not treat a successful HTTP response as proof that all legal label constraints are represented.

## Nmin – rights gate

The LKSH 2026 Nitratmessdienst publication states that redistribution/republication requires permission. Do not copy the measurement tables to this repository without written permission. Keep the public source URL and bibliographic metadata only until written permission is obtained. For local private validation, obtain the source lawfully and retain it outside the public repository if its terms require that.

## GAP-05 acceptance boundary

This catalogue and the aggregate CSV do **not** close GAP-05. They do not contain a real individual farm's Agrarantrag, field/bed/crop-cycle relations, fertilizer applications, soil test results, or pesticide application records. Record these as **not tested / cannot assess** until approved customer data are available.
