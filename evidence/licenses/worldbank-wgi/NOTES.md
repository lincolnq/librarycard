# License evidence: worldbank-wgi

## Snapshots
- `2026-12-02-g-worldbank-org-search-dataset-0038026-worldwide-governance-indicators.txt` — https://datacatalog.worldbank.org/search/dataset/0038026/worldwide-governance-indicators — retrieved 2026-12-02T15:43:45+00:00 — sha256 15b23d76c297332a…
- `2026-12-02-bank-org-en-publication-worldwide-governance-indicators-usage-advisory.txt` — https://www.worldbank.org/en/publication/worldwide-governance-indicators/usage-advisory — retrieved 2026-12-02T15:43:46+00:00 — sha256 6eede498d63cb85b…
- `2026-12-02-www-worldbank-org-en-publication-worldwide-governance-indicators.txt` — https://www.worldbank.org/en/publication/worldwide-governance-indicators — retrieved 2026-12-02T15:43:46+00:00 — sha256 e5ddea8011dc7ec1…
- `2026-12-02-datacatalog-worldbank-org-public-licenses.txt` — https://datacatalog.worldbank.org/public-licenses — retrieved 2026-12-02T15:43:47+00:00 — sha256 f7106582fe705d8e…
- `2026-12-02-wgi-csv-zip-wgiseries-license-excerpt.txt` — excerpt of `WGISeries.csv` inside https://databank.worldbank.org/data/download/WGI_CSV.zip (the file the adapter reads), with the archive's sha256 — written by hand 2026-12-02

## Operative terms

Dataset level, World Bank Data Catalog record 0038026 (`2026-12-02-g-worldbank-org-search-dataset-0038026-worldwide-governance-indicators.txt`,
lines 80-84): "Data Access and Licensing ... License : Creative Commons Attribution 4.0. This dataset is licensed under
Creative Commons Attribution 4.0". The page's JSON-LD also carries `"license":{"name":"Creative Commons Attribution 4.0"}`.

Metadata shipped in the download (`2026-12-02-wgi-csv-zip-wgiseries-license-excerpt.txt`): every one of the 36 WGI
series in `WGISeries.csv` has `License Type: CC BY-4.0`.

World Bank licence page (`2026-12-02-datacatalog-worldbank-org-public-licenses.txt`): "The Creative Commons
Attribution 4.0 International license allows users to copy, modify and distribute data in any format for any purpose,
including commercial use. Users are only obligated to give appropriate credit (attribution) and indicate if they have
made any changes". The World Bank adds mandatory dispute-resolution terms (mediation, then UNCITRAL arbitration) and
keeps its privileges and immunities.

Usage Advisory (`2026-12-02-bank-org-en-publication-worldwide-governance-indicators-usage-advisory.txt`):
- "The WGI are intended for research and policy analysis purposes. WGI data are not intended to serve as definitive
  criteria for use in credit assessments, sovereign credit ratings, investment risk, or other critical financial
  decisions. Users are advised to carefully consider the strengths and limitations ..."
- "Third-Party Proprietary Data: ... the Economist Intelligence Unit, Gallup World Poll, The PRS Group, S&P Global, and
  the World Economic Forum ... The standardized, rescaled values derived from these five sources may be used only for
  users' own analysis, research, or educational activities. Users may not redistribute, republish, or otherwise make
  these standardized, rescaled values publicly available ... without prior authorization from the relevant third-party
  data provider."

## Classification

- `redistribution: allowed`, `commercial_use: yes`. The dataset-level licence is CC BY 4.0 (catalog record and the
  metadata inside the file we read), a clear permissive licence (POLICY §Licensing rule 3). The dispute-resolution
  terms are not conditions on use, purpose or deletion (rule 7).
- The "Intended Use" paragraph is phrased as advice ("not intended to serve as definitive criteria ... Users are
  advised"), not as a licence condition, so it does not force `link_only`; it is repeated as a caveat.
- Third-party content (rule 6): the restriction covers only the rescaled *source-level* values of five proprietary
  sources, which the World Bank publishes in `wgidataset_with_sourcedata-2026.xlsx` and in the "Raw Data from
  Underlying Data Sources" workbook. librarycard does **not** read those files. The adapter reads only the DataBank
  bulk file `WGI_CSV.zip`, whose 36 series are the WGI composite outputs (estimate, standard error, 0-100 score and
  its 90% bounds, number of sources) for the six dimensions; it contains no source-level values. A caveat says so and
  tells users where to get the source-level data from the publisher.
- `attribution`: the World Bank's own suggested citation ("Worldwide Governance Indicators, 2026 Update, World Bank
  (www.govindicators.org)"), plus a note that librarycard reshaped the file to long format (CC BY "indicate if changes
  were made").
- Used by: `worldbank-wgi` only.
