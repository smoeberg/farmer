# GAP-05 – public data foundation (initial)

**Status:** initial public-data collection; not a real-farm acceptance dataset.

## Included data

- `crops_2025_sh.csv`: statewide crop-level outdoor vegetable statistics for Schleswig-Holstein 2025, transcribed from Statistikamt Nord report C I 3 - j 25 SH.
- `crop_area_2020_2025.csv`: selected outdoor vegetable area series, 2020–2025.
- `sources.csv`: source inventory, official links and rights/usage notes.

## Data classes

| Class | Meaning | Included |
|---|---|---|
| REAL_PUBLIC_STATISTICS | Actual official aggregated statistics | Yes |
| REAL_MEASUREMENTS | Official measured Nmin data | Source identified; permission required before redistribution |
| REFERENCE_GEOSPATIAL | Official field-block and soil reference layers | Source identified; original geodata not vendored yet |
| REAL_FARM_RECORDS | Individual farm field register, crop rotations, fertilizer and pesticide logs | No |
| SYNTHETIC | Constructed farm scenarios | No |

## Important limitations

1. These statistics are state-level aggregates. They are useful for plausible crop and production reference values, but cannot validate a specific farm's fields, rotations, fertilizer ledger or yields.
2. Feldblöcke/FLIK are LPIS reference geometries, not a farm's actual submitted Agrarantrag geometries.
3. The LKSH Nitratmessdienst 1/2026 PDF states that redistribution or analogous publication without permission is not allowed. The Nmin values are therefore not copied into this repository. Obtain written permission from LKSH before creating a redistributable fixture.
4. The BVL PSM-API is a live official data source; do not snapshot the entire API response into this repository until the relevant terms, volume and update strategy have been reviewed.

## Source and transcription

Primary statistical source: Statistisches Amt für Hamburg und Schleswig-Holstein, *Der Anbau von Gemüse und Erdbeeren in Schleswig-Holstein 2025*, C I 3 - j 25 SH, published 28 April 2026.

- PDF: https://www.statistik-nord.de/fileadmin/Dokumente/C_I_3_j_25_SH.pdf
- XLSX: https://www.statistik-nord.de/fileadmin/Dokumente/C_I_3_j_25_SH.xlsx

The report permits excerpt reproduction with source attribution. Statistical suppression markers are preserved as text:
- `/`: value not reliable enough to publish
- `·`: unknown or suppressed for confidentiality
- `×`: table cell not meaningful

These markers must not be interpreted as zero.

## Next validation steps

1. Obtain and inspect the official Feldblöcke WFS/GML or shape download; record exact layer name, CRS, date and checksum.
2. Obtain BK50 soil shapefile and inspect attribute dictionary and CRS.
3. Ask LKSH for written permission or a suitable redistribution-cleared Nmin dataset.
4. Use the BVL API to export a narrow, reproducible test selection with retrieval timestamp and source IDs.
5. Keep all downloaded originals immutable; store derived/normalized fixtures separately with provenance.
6. Do not mark GAP-05 as accepted until a real farm dataset has been tested.
