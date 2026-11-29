# Farm Demo Data

Eksempelgården "Gemüsehof Beispiel" til test, undervisning og fremvisning. Installeres automatisk af Docker-opsætningen (`FARM_DEMO=1`). **Må ikke installeres i en produktionsdatabase.**

Alt oprettes gennem de almindelige forretningsmetoder (bekræft Maßnahme, høst, levering), så lagerposter, analytiske linjer, timesedler, optegnelser og rapporter er præcis som ved rigtig brug.

- **Marker og bede:** 016 Am Graben (4 bede, et bed ved vand), 002 Am Wald (Nitratgebiet, 3 bede), 030 Folientunnel (2 bede); godkendte jordprøver med Nmin og humus.
- **Stamdata:** Möhre, Kopfsalat, Porree (lot-sporet, DüV-kode); KAS 27, Rindergülle, såsæd og planter på lager; 2 medarbejdere; traktor, gødningsspreder, marksprøjte (abdriftsklasse 75 %), hakkemaskine; afgrødeprofil Möhre Freiland med opgaveskabeloner.
- **Sæson 2026 (bogført):** gødningsbehov godkendt pr. dyrkningsforløb, gødskning, såning/plantning, hakning og høstarbejde; salat i to Sätze; porre med delhøst (forløbet er stadig aktivt); salg til to kunder via høst-lots; Anlage 5 for 2026 beregnet.
- **Sæson 2027 (planlagt):** Möhre med genererede opgaver og et udkast til gødningsbehov; Kopfsalat.

Plantebeskyttelse er ikke med i demodata, fordi den kræver rigtige BVL-data (kør BVL-synkroniseringen og opret et middel med godkendelsesnummer). Gødskningerne er registreret mere end 14 dage efter udbringningen og står derfor som "for sent registreret" i optegnelserne.
