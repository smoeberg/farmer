# Farmer – markstyring til grøntsagsproduktion i Odoo 20

Native Odoo-moduler til en tysk grøntsagsbedrift. Odoo ejer lager, timer, opgaver og økonomi. Modulerne ejer mark-, bed- og afgrødedata og knytter dem til Odoos standardposter.

Mappen er en Odoo **addons-sti**: læg repoets rod i `--addons-path`.

| Mappe | Modul | Indhold |
|---|---|---|
| `farm_core/` | Farm Core (20.0.1.1.0) | Marker og bede (som lagerlokationer), dyrkningsforløb med analytisk konto, Sätze, Maßnahmen med lagertræk, timer og maskinomkostninger fordelt på areal, høst med lot-sporbarhed, jordprøver, afgrødeprofiler med opgaveskabeloner, hurtigregistrering til mobil |
| `farm_crop_protection/` | Farm Crop Protection (20.0.1.0.0) | BVL PSM-DB-synkronisering, kontrol af godkendelse, dosis, antal anvendelser, interval og Sachkunde før bogføring, karenstid der blokerer høst, optegnelser efter EU 2023/564, CSV/JSON-eksport |
| `archive/farm_prototype_a/` | Prototype A | Første prototype, erstattet af `farm_core`. Ligger uden for addons-stien og indlæses ikke |
| `docs/specs/` | — | Specifikationerne, prototypen blev bygget og rettet efter |

## Krav

- Odoo 20 Community (testet) – afhænger af `stock_account`, `project_stock_account`, `hr_timesheet`, `maintenance`
- `farm_crop_protection` kræver Python-pakken `requests` og netadgang til `https://psm-api.bvl.bund.de`

## Tests

```bash
odoo-bin -d farm_test --addons-path=<odoo>/addons,<repo> \
  -i farm_core,farm_crop_protection --test-enable --stop-after-init
```

30 tests, 0 fejl på friske databaser (uden demodata, med `l10n_de` + `de_DE`, og `farm_core` alene).

## Åbne punkter før produktion

1. Første rigtige synkronisering mod BVL-API'et (ikke kørt mod live-API endnu).
2. Bekræft BVL's dosisenheder mod mappingen i `ppp_checks.py`.
3. Anvendelsesområde (friland/væksthus) kontrolleres ikke mod bedets dyrkningsform endnu.
4. Optegnelsesfelter og eksportformat skal valideres af Landwirtschaftskammer.
5. Kør testene igen på kundens build, hvis der er Enterprise-moduler installeret.

Detaljer står i README'en i hvert modul. Næste fase: DüV (gødningsbehov og -plan).

Licens: LGPL-3.
