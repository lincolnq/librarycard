# License evidence: census-saipe

## Snapshots
- `2026-12-29-www-census-gov-data-json-excerpt.json` — excerpt of https://www.census.gov/data.json (pattern `Small Area Income and Poverty`, 2 matches) — retrieved 2026-12-29T14:13:01+00:00
- `2026-11-24-www-census-gov-programs-surveys-saipe-html.txt` — https://www.census.gov/programs-surveys/saipe.html — retrieved 2026-11-24T23:39:58+00:00 — sha256 4d0a5e4eef7f888f…
- `2026-11-24-www-census-gov-about-policies-citation-html.txt` — https://www.census.gov/about/policies/citation.html — retrieved 2026-11-24T23:39:59+00:00 — sha256 4311912c4aeb7382…
- `2026-11-24-www-census-gov-data-json-excerpt.json` — excerpt of https://www.census.gov/data.json via scripts/pod_license_excerpt.py — retrieved 2026-11-24
- `2026-12-29-www-census-gov-programs-surveys-saipe-html.txt` — https://www.census.gov/programs-surveys/saipe.html — retrieved 2026-12-29T14:07:39+00:00 — sha256 0c004798f40e5d16…
- `2026-12-29-www-census-gov-about-policies-citation-html.txt` — https://www.census.gov/about/policies/citation.html — retrieved 2026-12-29T14:07:39+00:00 — sha256 60266ab45d1a7d8c…
- 2026-12-29 re-check (2025 estimates released, issue #44): the citation page text is identical to 2026-11-24; the
  SAIPE program page differs only in content (a new "Age and Sex" menu item, the 2025 school-district release);
  data.json still lists both SAIPE datasets under CC0 1.0. Classification unchanged.

## Operative terms
- `2026-11-24-www-census-gov-data-json-excerpt.json`: "Time Series Small Area Income and Poverty Estimates: State and County" and "...: School Districts" both have `"license": "https://creativecommons.org/publicdomain/zero/1.0/"`.
- `2026-11-24-www-census-gov-about-policies-citation-html.txt`: Census asks users to cite the source.
- `2026-11-24-www-census-gov-programs-surveys-saipe-html.txt`: program page, no additional restrictions.

## Classification
- redistribution: **allowed** — dataset-level license is CC0 1.0. The bulk fixed-width files carry the same estimates as the catalogued API datasets.
- commercial_use: **yes** — CC0.
- attribution: "U.S. Census Bureau, Small Area Income and Poverty Estimates (SAIPE) Program, <YEAR> estimates."
