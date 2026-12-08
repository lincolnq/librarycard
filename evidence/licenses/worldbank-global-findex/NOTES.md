# License evidence: worldbank-global-findex

## Snapshots
- `2026-12-08-datacatalog-worldbank-org-public-licenses.txt` — https://datacatalog.worldbank.org/public-licenses — retrieved 2026-12-08T22:07:40+00:00 — sha256 f7106582fe705d8e…
- `2026-12-08-www-worldbank-org-en-publication-globalfindex-download-data.txt` — https://www.worldbank.org/en/publication/globalfindex/download-data — retrieved 2026-12-08T22:07:41+00:00 — sha256 164c033d864184f9…
- `2026-12-08-www-worldbank-org-en-publication-globalfindex.txt` — https://www.worldbank.org/en/publication/globalfindex — retrieved 2026-12-08T22:07:41+00:00 — sha256 4651d52bd71541f7…

- `2026-12-08-findex-csv-zip-findexseries-license-excerpt.txt` — excerpt of `FINDEXSeries.csv` inside https://databank.worldbank.org/data/download/FINDEX_CSV.zip (the file the adapter reads), with the archive's sha256 — written by hand 2026-12-08

## Operative terms

Metadata shipped in the download (`2026-12-08-findex-csv-zip-findexseries-license-excerpt.txt`, POLICY §Licensing rule
8): every one of the 3,313 series in `FINDEXSeries.csv` has `License Type: CC BY-4.0`. This is the dataset-level
statement; it sits in the file the adapter reads.

World Bank licence page (`2026-12-08-datacatalog-worldbank-org-public-licenses.txt`): "The World Bank Group makes data
publicly available according to open data standards and licenses datasets under the Creative Commons Attribution 4.0
International license (CC-BY 4.0). Many datasets are available under other licenses. They are labeled accordingly" and
"The Creative Commons Attribution 4.0 International license allows users to copy, modify and distribute data in any
format for any purpose, including commercial use. Users are only obligated to give appropriate credit (attribution) and
indicate if they have made any changes".

The publication pages (`*-globalfindex.txt`, `*-globalfindex-download-data.txt`) carry no licence text and no usage
advisory; they are kept to show that, and for the download links. The World Bank Data Catalog record for Findex was not
snapshotted (the catalog search API answered HTTP 429 on 2026-12-08).

## Classification

- `redistribution: allowed`, `commercial_use: yes`. CC BY 4.0 stated per series in the metadata shipped with the data
  (rule 8) and confirmed as the World Bank's default licence: a clear permissive licence (rule 3).
- Third-party content (rule 6): the surveys are fielded by Gallup, Inc. as part of the Gallup World Poll, but the
  file contains only the World Bank's own aggregated indicators, each labelled CC BY 4.0. No series carries a
  different licence type, and unlike WGI there is no usage advisory restricting any part of the file. Respondent-level
  microdata are distributed separately by the World Bank Microdata Library under its own terms and are **not** read.
- `attribution`: names the database and edition with its URL and says librarycard reshaped the file and split the
  demographic group out of the series code (CC BY "indicate if changes were made").
- Used by: `worldbank-global-findex` only.
