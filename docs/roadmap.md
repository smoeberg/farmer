# Roadmap og status mod Plantivo (nov. 2026)

Plantivo.de bruges som målbillede for en tysk Ackerschlagkartei. Status for funktionsområderne efter fase 1–4:

| Område | Status | Hvor |
|---|---|---|
| Marker, bede, dyrkningsforløb, Sätze, opgaver | ✅ | `farm_core` |
| Arbejder (Maßnahmen) over flere bede/forløb, også samlet | ✅ | `farm_core` |
| Høst med lot-sporing, delhøst | ✅ | `farm_core` |
| Jordprøver med enheder, låsning og laboratorierapport | ✅ | `farm_core` |
| Schlagpass pr. mark og høstår | ✅ | `farm_core` (+ PS/DüV-afsnit) |
| BVL-kontrol: godkendelse, område, dosis, antal, interval, BBCH, Sachkunde, karenstid | ✅ (live-API afprøvet 29.11.2026) | `farm_crop_protection` |
| PS-optegnelser og maskinlæsbar eksport (2027) | 🟡 CSV/JSON klar, officielt format afventes | `farm_crop_protection` |
| DüV: behovsberegning, Nmin-kilde, restmængde, advarsler, Sperrfristen, Nitratgebiete (også bedriftsniveau), 170/510 kg inkl. kompost | ✅ (forbundsregler) | `farm_nutrient` |
| BioAbfV: tørstofgrænse 20/30 t på 3 år | ✅ | `farm_nutrient` |
| Nmin-værdier fra delstaten (SH: LKSH naturregioner, Nitratmessdienst, ±10 kg-korrektur) | ✅ | `farm_nutrient` |
| ENDO-SH: melding af DBE og gødningsdokumentation | ⬜ | afventer adgang til ENDO-SH's felter/format |
| Anbauverband (Bioland afstemt, Naturland som skabelon): positivliste, N-grænser med anrechnung | ✅ | `farm_nutrient` |
| Anlage 5-årssum | ✅ | `farm_nutrient` |
| Økologisk drift: kun tilladte gødninger | ✅ (flag pr. produkt) | `farm_nutrient` |
| Dækningsbidrag pr. forløb, afgrøde, mark og år | ✅ | `farm_bi` |
| Testinstans (Docker) med demogård | ✅ afprøvet i CI | `docker-compose.yml`, `farm_demo` |
| Delstatsregler (Landesdüngeverordnung) | 🟡 som eget regelsæt (data) | `farm_nutrient` |
| Aktivstoffer, pålæg med afstand til vand (abdriftsklasse), tankblandingspartnere | ✅ (live-API afprøvet; tankblanding ikke set live) | `farm_crop_protection` |
| Import af marker fra Agrarantrag (CSV/Excel, shapefile, GeoJSON) inkl. omrids | ✅ (afprøvet med syntetiske filer; rigtig eksport fra kundens portal mangler) | `farm_core` |
| Import af laboratorieresultater (CSV/Excel, profil pr. laboratorium) | ✅ | `farm_core` |
| Kort/GIS (polygoner, georefererede prøver) | ⬜ | kræver geo-felt (fx `base_geoengine` fra OCA) |
| Offline mobil | ⬜ | afklar behov; Odoo-appen kræver net |
| Nmin-simulering, Stoffstrom-/Humusbilanz | ⬜ | Stoffstrombilanz er afskaffet (2025); humusbilanz efter behov |
| Applikationskort, ISOBUS/ISOXML | ⬜ | særskilt Precision Farming-spor |
| Pacht, lønarbejde, græsning | – | uden for scope for en grøntsagsgartner (Pacht kan ligge i Odoo-regnskab) |

Foreslået rækkefølge: (1) testinstans hos kunden (`docker compose up`) med kundens egne marker, bede og midler oprettet i Odoo og en BVL-synk, (2) import af kundens marker fra Agrarantrag, (3) kort ud fra de importerede omrids, (4) precision farming efter behov. Der importeres ikke data fra Plantivo.
