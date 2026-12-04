# GAP-05 – GIS-importens kompatibilitet og testgrænse

**Status pr. 2026-12-04:** Kodeinspektion af `farm_core/wizard/field_import.py` på `main` (Farm Core 20.0.1.4.2) sammenholdt med officielle SH-WFS-metadata. Dette er en statisk kompatibilitetsanalyse; ingen WFS-data er hentet, konverteret eller importeret i Odoo.

## 1. Hvad den eksisterende import faktisk accepterer

`FarmFieldImport._features()` håndterer:

- ZIP-shapefile (læses via `geo_files.read_shapefile_zip`)
- DBF
- GeoJSON/JSON
- CSV/Excel som tabel

Der er ingen GML-gren. Schleswig-Holsteins metadata beskriver både WFS_UWAT og WFS_BodenkundlicheKarten som WFS 2.0-tjenester med GML som dataformat. WFS-responsen kan derfor ikke sendes direkte til den nuværende wizard som dokumenteret.

Kilde: `farm_core/wizard/field_import.py`; UP-SH WFS-metadata:
- https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=E7ABB1D0-A702-4470-8F0A-F3AAB8AEEDB3
- https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=29835e59-7804-40bb-9ccb-31fdbbab0eaf

## 2. Feltimportens forventninger

Wizardens kolonnemapping genkender rollerne:

- marknummer (`number`) eller marknavn (`name`) – mindst én kræves
- FLIK (`flik`)
- areal (`area`)
- valgfrit delmark, afgrødekode og afgrødenavn

Geometriske features kan desuden levere polygonringe og CRS. Wizardens preview beregner outline-areal og gemmer GeoJSON, CRS og areal på `farm.field`.

Det er vigtigt at skelne mellem:

- **Agrarantrag:** bedriftens egne mark-/delmarkposter med marknummer, afgrøde og ansøgt areal.
- **Feldblöcke/LPIS:** myndighedens referenceblokke med FLIK og referencegeometri.
- **BK50:** regionale jordkortpolygoner med jordklassifikation.

Feldblöcke og BK50 er ikke Agrarantrag-poster. En offentlig referenceblok må ikke få opdigtede bedriftsmarknumre og derefter tælles som en reel bedriftstest.

## 3. Konsekvens for GAP-05-testen

Testen skal deles i to uafhængige spor:

### Spor A – GIS-format/geometry smoke test

1. Hent et lille, afgrænset WFS-udtræk fra en officiel referencekilde.
2. Registrér endpoint, feature type, hentetidspunkt, CRS, outputformat og checksum.
3. Konvertér GML til GeoJSON eller ZIP-shapefile uden at ændre geometri eller kildeattributter.
4. Registrér konverteringsværktøj og version samt transformation/akseorden.
5. Kontrollér featureantal før/efter, geometri-type, gyldighed, CRS og bevarede attributter.
6. Kør den konverterede fil gennem eksisterende import-wizard i en isoleret Odoo-testdatabase.
7. Markér resultatet som `REAL_REFERENCE_GIS_SMOKE_TEST`, ikke som CUSTOMER_REAL eller bestået Agrarantrag-import.

Hvis referencekilden ikke indeholder marknummer/-navn, må testfixturet ikke skjule det ved at opfinde en værdi. Enten anvendes en eksplicit dokumenteret testmapping i en særskilt fixture, eller også testes kun fil-/geometriparsing indtil wizardens påkrævede identifikator findes.

### Spor B – rigtig Agrarantrag-import

1. Skaff et anonymiseret/autoriseret eksportudtræk fra en rigtig bedrift.
2. Bevar marknummer, delmark, FLIK, kulturkode, areal, polygon og CRS.
3. Kør preview og afstem antal marker, delmarker, summeret areal og FLIK mod originaleksporten.
4. Kør import i testdatabase og verificér relationer, arealer og geometri i Odoo.
5. Dokumentér afvigelser; sletning eller lydløs geometri-reparation må ikke ske.

Offentlige LPIS- eller BK50-data kan ikke opfylde dette spor.

## 4. Beslutning: byg ikke GML-understøttelse endnu

Først gennemføres et reproducerbart konverteringsbaseret smoke test. Hvis GML er et tilbagevendende inputformat i reelle Agrarantrag-eksporter, oprettes en separat krav-/implementeringsopgave for GML-understøttelse med testfixtures. Vi ændrer ikke produktionsimporteren alene for at passe til en myndigheds-WFS-referencekilde.

## 5. Aktuel status

| Kontrol | Status |
|---|---|
| Eksisterende inputformater læst i kode | VERIFIED – statisk kodeinspektion |
| WFS-tjenestens GML-format | VERIFIED – UP-SH metadata |
| Direkte GML-understøttelse i wizard | NOT SUPPORTED – statisk kodeinspektion |
| WFS feature type og konkret CRS pr. lag | NOT VERIFIED – GetCapabilities-respons kunne ikke hentes |
| WFS-featureudtræk | NOT DONE |
| GML→GeoJSON konvertering | NOT DONE |
| Odoo-importtest med referencegeometri | NOT DONE |
| Importtest med CUSTOMER_REAL Agrarantrag | BLOCKED – anonymiserede/autoriserede bedriftsdata mangler |

## Kilder

- Farmer `farm_core/wizard/field_import.py` på `main`.
- UP-SH metadata for WFS Fachthemen Umwelt: https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=E7ABB1D0-A702-4470-8F0A-F3AAB8AEEDB3
- UP-SH metadata for BK50: https://umweltportal.schleswig-holstein.de/trefferanzeige?docuuid=29835e59-7804-40bb-9ccb-31fdbbab0eaf
