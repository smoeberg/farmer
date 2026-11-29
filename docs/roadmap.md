# Roadmap og status mod Plantivo (nov. 2026)

Plantivo.de bruges som målbillede for en tysk Ackerschlagkartei. Status for funktionsområderne efter fase 1–4:

| Område | Status | Hvor |
|---|---|---|
| Marker, bede, dyrkningsforløb, Sätze, opgaver | ✅ | `farm_core` |
| Arbejder (Maßnahmen) over flere bede/forløb, også samlet | ✅ | `farm_core` |
| Høst med lot-sporing, delhøst | ✅ | `farm_core` |
| Jordprøver med enheder, låsning og laboratorierapport | ✅ | `farm_core` |
| Schlagpass pr. mark og høstår | ✅ | `farm_core` (+ PS/DüV-afsnit) |
| BVL-kontrol: godkendelse, område, dosis, antal, interval, Sachkunde, karenstid | ✅ (live-API ikke afprøvet) | `farm_crop_protection` |
| PS-optegnelser og maskinlæsbar eksport (2027) | 🟡 CSV/JSON klar, officielt format afventes | `farm_crop_protection` |
| DüV: behovsberegning, restmængde, advarsler, Sperrfristen, Nitratgebiete, 170 kg | ✅ (forbundsregler) | `farm_nutrient` |
| Anlage 5-årssum | ✅ | `farm_nutrient` |
| Økologisk drift: kun tilladte gødninger | ✅ (flag pr. produkt) | `farm_nutrient` |
| Dækningsbidrag pr. forløb, afgrøde, mark og år | ✅ | `farm_bi` |
| Delstatsregler (Landesdüngeverordnung) | 🟡 som eget regelsæt (data) | `farm_nutrient` |
| Aktivstoffer, pålæg med afstand til vand (abdriftsklasse), tankblandingspartnere | ✅ (live-API ikke afprøvet) | `farm_crop_protection` |
| Import af marker fra Agrarantrag / Shape | ⬜ | foreslået: import af FLIK/Schlag-CSV og Shape → `farm.field` |
| Import af laboratorieresultater (CSV/Excel, profil pr. laboratorium) | ✅ | `farm_core` |
| Kort/GIS (polygoner, georefererede prøver) | ⬜ | kræver geo-felt (fx `base_geoengine` fra OCA) |
| Offline mobil | ⬜ | afklar behov; Odoo-appen kræver net |
| Nmin-simulering, Stoffstrom-/Humusbilanz | ⬜ | Stoffstrombilanz er afskaffet (2025); humusbilanz efter behov |
| Applikationskort, ISOBUS/ISOXML | ⬜ | særskilt Precision Farming-spor |
| Pacht, lønarbejde, græsning | – | uden for scope for en grøntsagsgartner (Pacht kan ligge i Odoo-regnskab) |

Foreslået rækkefølge: (1) testinstans med live BVL-synk, hvor marker og bede oprettes direkte i Odoo, (2) evt. import af marker fra Agrarantrag/Shape, (3) kort, (4) precision farming efter behov. Der importeres ikke data fra Plantivo.
