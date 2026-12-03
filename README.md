# Farmer – markstyring til grøntsagsproduktion i Odoo 20

Udviklet af **Eira-Systems** – [eira-systems.eu](https://eira-systems.eu). Licens LGPL-3.

Native Odoo-moduler til en tysk grøntsagsbedrift. Odoo ejer lager, timer, opgaver og økonomi. Modulerne ejer mark-, bed- og afgrødedata og knytter dem til Odoos standardposter.

Repoets rod er en Odoo **addons-sti**: læg den i `--addons-path`.

| Mappe | Modul | Indhold |
|---|---|---|
| `farm_core/` | Farm Core (20.0.1.4.2) | Marker og bede som lagerlokationer, dyrkningsforløb med analytisk konto, Sätze, Maßnahmen med lagertræk, timer og maskinomkostninger fordelt på areal, høst med obligatorisk lot-sporing og delhøst, jordprøver med laboratorierapport og import af laboratoriefiler (CSV/Excel), import af marker fra Agrarantrag (CSV/Excel, shapefile, GeoJSON), afgrødeprofiler med opgaveskabeloner, hurtigregistrering, Schlagpass |
| `farm_crop_protection/` | Farm Crop Protection (20.0.1.2.1) | BVL PSM-DB-synk med aktivstoffer, pålæg og tankblandingspartnere; kontrol af godkendelse, anvendelsesområde, dosis, antal, interval, Sachkunde, afstand til vand (med abdriftsklasse) og tankblanding før bogføring; karenstid der blokerer høst; optegnelser efter EU 2023/564, CSV/JSON-eksport |
| `farm_nutrient/` | Farm Nutrient – DüV (20.0.1.2.1) | Versionerede DüV-regelsæt med Anlage 4 Tabelle 4 (78 grøntsager), Düngebedarfsermittlung pr. Satz, kontrol før hver gødskning (behov, væsentlige mængder, Sperrfristen, Nitratgebiete, 170/510 kg inkl. kompost, BioAbfV-tørstof, Nmin-kilde, 14-dages registrering, økologisk drift og Anbauverband), § 10-optegnelser, Anlage 5-årsopgørelse |
| `farm_bi/` | Farm BI (20.0.1.0.1) | Dækningsbidrag pr. dyrkningsforløb, afgrøde × år og mark × år; omkostninger og salg sporet via høst-lots; pivot/graf i Odoo og PostgreSQL-views til ekstern BI |
| `farm_demo/` | Farm Demo Data (20.0.1.0.1) | Eksempelgård til test og fremvisning: 3 marker, 9 bede, jordprøver, sæson 2026 bogført (gødningsbehov, arbejder, høst, salg, Anlage 5) og sæson 2027 planlagt. **Ikke til produktion** |
| `archive/farm_prototype_a/` | Prototype A | Første prototype, erstattet af `farm_core`. Uden for addons-stien |
| `docs/` | — | Specifikationer, review-svar og roadmap |

## Udvikling og produktionsmodning

- [Komplet udviklings- og produktionsspecifikation](docs/FARMER_COMPLETION_SPEC.md)
- [Første baseline-audit](docs/FARMER_BASELINE_AUDIT.md)

## Krav

- Odoo 20 **Community** (alle afhængigheder er LGPL-moduler fra odoo/odoo 20.0, også `project_stock_account`): `stock_account`, `project_stock_account`, `hr_timesheet`, `maintenance`, `sale_stock` (kun `farm_bi`)
- `farm_crop_protection`: Python-pakken `requests` og netadgang til `https://psm-api.bvl.bund.de`

## Testinstans med Docker

```bash
docker compose up -d        # første start opretter databasen (et par minutter)
```

Åbn http://localhost:8069 og log ind med **admin / admin** (skift adgangskoden). Databasen `farm` oprettes automatisk med Odoo 20.0 Community, tysk kontoplan (`l10n_de`), tysk sprog, alle fire moduler og demogården. `FARM_DEMO: "0"` i `docker-compose.yml` giver en tom database. Data ligger i Docker-volumes (`docker compose down -v` sletter dem). Imaget bygges fra `docker/Dockerfile` og afprøves i CI ved hvert push (start, login, moduler og demodata).

**Eksisterende Odoo på det officielle `odoo`-image** (addons-mappe mountet som `/mnt/extra-addons`): klon repoet ved siden af og kør `scripts/update-odoo-docker.sh`. Det henter nyeste version, kopierer modulerne, installerer eller opdaterer dem og genstarter Odoo. Standard er `/root/odoo-docker/odoo-addons`, containeren `odoo-web`/`odoo-db` og databasen `farmer-test`; alt kan sættes med miljøvariabler (`ADDONS`, `CONTAINER`, `DB_CONTAINER`, `DB`).

**På en server, der kan nås fra internettet:** brug HTTPS, og skift `admin`-adgangskoden med det samme. Med et domæne, der peger på serveren, og port 80/443 åbne:

```bash
FARM_DOMAIN=farm.example.de docker compose -f docker-compose.yml -f docker-compose.https.yml up -d
```

Caddy henter selv et Let's Encrypt-certifikat, og Odoo kører bag den med `proxy_mode`. Over ren HTTP på en IP-adresse kører browseren i en *usikker kontekst* uden udklipsholder-API. Odoo 20's guidede ture fejler så ("Cannot destructure property 'TourInteractive'"). `farm_core` har en lille fallback, så klienten også virker der, og CI afprøver det, men HTTPS er den rigtige løsning.

## Tests

```bash
odoo-bin -d farm_test --addons-path=<odoo>/addons,<repo> \
  -i farm_core,farm_crop_protection,farm_nutrient,farm_bi \
  --test-tags /farm_core,/farm_crop_protection,/farm_nutrient,/farm_bi --stop-after-init
```

99 tests, 0 fejl på friske Odoo 20.0 Community-databaser (alle moduler: 96; `l10n_de` + `de_DE`; `farm_core` alene: 34; demogården: 3). `.github/workflows/tests.yml` kører de samme tre kombinationer på GitHub ved hvert push og ugentligt mod den nyeste Odoo 20.0, så ændringer i de hooks, modulerne bygger på (`_get_analytic_distribution`, `_get_valid_moves_domain`, timesheet-forbehandling), opdages.

## Åbne punkter før produktion

1. BVL-API'et er nu afprøvet live fra CI (se `docs/bvl-live-2026-11.md`); feltnavne, enhedskoder og afstande er rettet efter de rigtige data. Tilbage: en synk med kundens egne midler og en stikprøve mod etiketterne, især tankblandingstyper.
2. DüV-tabelværdier stikprøvekontrolleres mod originalteksten; delstatsregler lægges ind som eget regelsæt.
3. Optegnelser (plantebeskyttelse og gødskning) og eksportformater valideres af Landwirtschaftskammer.
4. Mobilbrug af hurtigregistreringen afprøves i marken; offline er ikke understøttet.

Se `docs/review-2026-11.md` for svar på de eksterne reviews og `docs/roadmap.md` for den videre plan.

Licens: LGPL-3 (`LICENSE`).
