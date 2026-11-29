# BVL PSM-API – afprøvning mod live-data (29.11.2026)

Workflowet `.github/workflows/bvl-probe.yml` (manuelt) henter rå svar fra `https://psm-api.bvl.bund.de/ords/psm/api-v1`; Docker-smoketesten i `tests.yml` synkroniserer derudover et rigtigt middel gennem modulet. Datastand: 04.11.2026.

## Resultat af synk gennem modulet (før rettelserne)

Middel 006867-63 (Pilzfrei Saprol Zierpflanzen AF): 6 anvendelser, aktivstoffer Tebuconazol og Trifloxystrobin, 15 pålæg (NW467, NW265, NW264, WMFG1, SS703 …), ingen synkfejl. Men: maks. dosis 0 (enhedskode ukendt), intet aktivstofindhold, maks. anvendelser 0.

## Afvigelser fra API-beskrivelsen og hvad modulet nu gør

| Felt | Live-data | Modulet |
|---|---|---|
| `awg_aufwand.m_aufwand_einheit` | `LH` (kodeliste 25 = l/ha) | koden oversættes via `kode`; kortlagt l, ml, kg, g pr. ha, pr. 100 m², pr. m² |
| `awg.aw_abstand_einheit` | `D` (kodeliste 29 = Tag(e)); `W` = Woche(n) | dage og uger kontrolleres |
| `awg.anwendungsbereich` | `FX` = Freiland (liste 4); samme kode = Frankreich i liste 3 (spærret) | opslag pr. kodeliste, spærrede koder fravælges |
| `awg.anwendungen_max_je_kultur` | findes ikke; `anwendungen_max_je_vegetation`, `anwendungen_anz_je_befall` | bruges |
| `awg.stadium_kultur_von/bis` | BBCH (kodeliste 151), fx 30–71 | BBCH-kontrol (advarsel) |
| `awg_aufwand.aufwandbedingung` | ofte `" "` | trimmes |
| `wirkstoff_gehalt.gehalt_rein` | 0; indholdet står i `gehalt_rein_grundstruktur` (fx 160), enhed `GL` = g/l | bruges |
| `auflagen.abstand` | tom for NW6xx | afstand fra `auflage_redu` (`kategorie` "50 %", `redu_abstand` " 20") eller fra teksten i `redu_abstand` ("50 % 20,75 % 15,90 % 15") |
| `auflagen.anwendbest` | `J` for anvendelsesbestemmelser (NW470, NW607-1, NW706 …), `N` for hinweise (NW262 "giftig für Algen") | gemmes; kun pålæg med afstand kontrolleres |
| `kode` | flere lister pr. kode, felt `sperre` | gemmes med liste og spærring |
| `awg_kultur?kultur=…` | filteret ignoreres | bruges kun med `awg_id` |

## Efter rettelserne (synk gennem modulet i CI, 29.11.2026)

- Aktivstoffer: "Tebuconazol 0.125 g/l; Trifloxystrobin 0.125 g/l".
- Anvendelse 006867-63/01-001: område `UG` = Gewächshaus → genkendt som beskyttet dyrkning; maks. dosis 100 `CQ` = ml/m²; en dosis på 100 l/ha omregnes korrekt til 10 ml/m²; interval 10 `D` (dage); maks. 3 anvendelser pr. vegetation.
- Live-API'et leverer dublerede rækker i `kultur_gruppe`, og cron-synken kan køre samtidig med en manuel synk – begge dele tåles nu.

## Stadig ikke afprøvet live

- `awg_partner` / `mischung_art`: det testede middel havde ingen tankblandingspartnere; teksten i kodeliste 82 ("vorgeschrieben" o.l.) er ikke set.
- Pålæg med `*` (Landesrecht) i den reducerede afstand.
- NW7xx (hældning > 2 %, bevokset randstribe) kræver terrændata og vises kun som påmindelse.
