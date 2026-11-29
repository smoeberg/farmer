# Farm Prototype A – Odoo 20 Community

Prototype af lager- og økonomiflowet for grøntsagsproduktion: marker og bede som lagerlokationer, dyrkningsforløb med egen analytisk konto, samlede Maßnahmen over flere dyrkningsforløb, høst med lot.

**Testet:** Odoo 20.0 Community (GitHub-branch `20.0`, november 2026), PostgreSQL 16. Alle 8 tests består på tre databaser: uden demodata, med `l10n_de` og en frisk installation med demodata.

```
odoo-bin -d <db> -i farm_prototype_a --test-enable --test-tags /farm_prototype_a --stop-after-init
```

## Afhængigheder
`stock_account`, `project_stock_account`, `hr_timesheet`, `maintenance` (alle Community).

## Sådan fungerer det

| Hændelse | Odoo-poster | Omkostning på dyrkningsforløbet |
|---|---|---|
| Maßnahme bekræftes | Én picking pr. bed (typen *Field application*), én `stock.move` pr. input × dyrkningsforløb | Odoo selv (stock_account): bevægelsens faktiske værdi via `_get_analytic_distribution()` |
| Medarbejdertimer | Rigtige timesedler i projektet *Field work (farm)*, fordelt efter areal | Timesedlen har både projektets konto og dyrkningsforløbets konto (plan *Crop cycles*) |
| Maskiner | Analytisk linje pr. dyrkningsforløb: sats × timer eller × ha | Direkte |
| Returnér | Returpicking (`_create_return()`) + modposteringer for timer og maskiner | Netto 0, historikken bevares |
| Høst | Picking bed → lager af typen *Harvest*, lot `<marknr>-<bed>-<høstår>-<YYYYMMDD>[-n]` med `crop_cycle_id` | **Ingen.** Høst må ikke dobbeltregne |

## Resultater fra prototypen (fastlagte beslutninger)

1. **Bed-lokationens usage = `production`** (eller `inventory`). I Odoo 20 værdisættes kun `internal`/`transit`. Med et internt bed bliver gødningen liggende som lager på bedet, bevægelsen værdisættes ikke, og Odoo efterlader en *estimeret* analytisk linje. Det giver forkerte omkostninger. Modulet afviser derfor Maßnahmen på interne bede (test 1).
2. **Analytisk omkostning er native.** `stock.move._get_analytic_distribution()` er en hook i Odoo 20, og modulet bogfører ikke selv lageromkostninger.
3. **`project_stock_account` skal tages i betragtning.** Det installeres automatisk med project + stock_account og laver kun analytiske linjer for pickings med projekt og for operationstyper med `analytic_costs`. Modulet opretter derfor sin egen operationstype (`analytic_costs = True`) og udvider `_get_valid_moves_domain()` med dyrkningsforløb. Uden det kommer der stille og roligt **ingen** omkostning.
4. **Returnering i Odoo 20:** Wizarden `stock.return.picking` findes ikke længere. `picking._create_return()` laver returbevægelser med efterspurgt mængde 0, så modulet sætter selv den oprindelige mængde.
5. **Perpetual valuation (test 8):** Med `real_time` og udgiftskonto på marken (→ bedets `valuation_account_id`) bogføres udgift mod lager, og dyrkningsforløbet får stadig kun omkostningen én gang.
6. **Høst:** Høstprodukter bør have kostpris 0. Høstbevægelser får aldrig analytisk fordeling (DB = salg − omkostninger).
7. **Odoo 20 API-ændringer**, som det oprindelige skelet ramte: `ir.access.csv` (ikke `ir.model.access.csv`), `stock.move.uom_id` (ikke `product_uom`), `move_ids` (ikke `move_ids_without_package`), produkttype `consu` + `is_storable`.

## Testoversigt (spec §8)

| Test | Indhold |
|---|---|
| 1 | Bed = forbrugslokation, værdi −40,00 € på dyrkningsforløbet, lager reduceret. Internt bed afvises |
| 2 | Én Maßnahme over 3 forløb: 3 pickings, 100/75/50 kg til hvert sit bed, maskine 22,22 € → 9,88/7,41/4,93 (rest på sidste linje). Anden bekræftelse afvises uden dubletter |
| 3 | To medarbejdere med egne timer og takster, traktor pr. time + grubber pr. ha |
| 4 | Dosis/ha × areal, tankblanding (2 input i én arbejdsgang = 6 bevægelser), fejl ved dosis 0, areal 0 og areal > forløb |
| 5 | Returnering: årsag kræves, 3 returpickings, netto 0 pr. forløb, lager tilbage, historik bevaret |
| 6 | Høst: lot-navn, lot → forløb/bed/mark, lager pr. lot, oprindelse = bed, værdi 0, ingen omkostning. 2. plukning giver nyt lot |
| 7 | Hierarki: skift af mark flytter lokationen, direkte ændring af lokationsforælder afvises, arealadvarsel |
| 8 | Perpetual valuation: postering udgift/lager 96 €, omkostning på forløbet én gang |

## Ikke med i prototype A
Jordprøver, dyrkningsprofiler, plantebeskyttelsesregler/BVL, DüV, opgaver (`project.task`), mobilvisning, kort, rapporter, tyske oversættelser. Input med lot-sporing understøttes via `lot_id` på inputlinjen, men er ikke dækket af tests.
