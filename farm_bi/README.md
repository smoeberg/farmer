# Farm BI (fase 4)

Dækningsbidrag pr. dyrkningsforløb, afgrøde, mark og sæson – direkte på de data, `farm_core` allerede bogfører. Intet tastes ind to gange.

## Visninger (Farm > Analyse)

| Rapport | Kornet | Indhold |
|---|---|---|
| Dækningsbidrag pr. dyrkningsforløb | ét forløb | areal, forventet og høstet mængde, solgt (sporet), indtægt, omkostninger fordelt på input/løn/maskiner/øvrigt, timer, DB |
| Afgrøde × år | afgrøde, høstår, dyrkningsform | samme summer + vægtede tal pr. ha (udbytte, indtægt, omkostning, DB, timer) |
| Mark × år | mark, høstår | dyrket areal, udnyttelse i % (over 100 % ved flere Sätze), DB pr. mark-ha |
| Omkostninger | analytisk linje | type, input, medarbejder, timer, beløb, tilbageførsler |
| Salg | leveret linje | kunde, produkt, lot, forløb, mark, mængde (returer negative), omsætning |

Alle visninger har pivot, graf og liste. Tal pr. ha summeres ikke i pivot (de er kun rigtige pr. række); brug Afgrøde × år eller Mark × år, hvor de er vægtet med arealet.

## Sådan regnes det

- **Omkostninger** er alt, der står på forløbets analytiske konto i planen "Crop cycles": lagerværdi af input (stock_account), timesedler, maskinsatser, leverandørfakturaer fordelt på forløbet (= "øvrigt").
- **Indtægt** = salg sporet via høst-lot (salgsordrelinjens pris × leveret mængde, returer trækkes fra) + kundefakturaer fordelt direkte på forløbet + **estimat** for den høstede mængde, der endnu ikke er sporet til et salg, til afgrødens gennemsnitspris i høståret (ellers alle år).
- **DB** = indtægt − variable omkostninger. Faste omkostninger (afskrivninger, forpagtning uden fordeling, administration) er ikke med, medmindre de bogføres på forløbet.

## Forbehold

- Salgspriser er ordrelinjens subtotal (ekskl. moms) i ordrens valuta; der omregnes ikke mellem valutaer.
- Uden lot-sporing (produkt uden `tracking`) kan salg ikke henføres til et forløb; så bruges kun estimatet.
- Omkostningstypen "input" kendes på lagerposter (`picking_entry`) og analytiske linjer med produkt.

## Ekstern BI

Visningerne er almindelige PostgreSQL-views (`farm_report_cost`, `farm_report_sale`, `farm_report_cycle`, `farm_report_crop_year`, `farm_report_field_year`). `sql/bi_readonly_role.sql` opretter en læse-rolle til Power BI, Metabase o.l. Oversættelige navne (fx `product_template.name`) er JSONB: `name->>'de_DE'`.
