# License evidence: oecd-crs

## Snapshots
- `2026-11-30-www-oecd-org-en-about-terms-conditions-html-unavailable.txt` — https://www.oecd.org/en/about/terms-conditions.html — FETCH FAILED 2026-11-30T21:11:17+00:00: HTTP 403, Cloudflare "Just a moment..." JavaScript challenge (publisher-side bot protection; every www.oecd.org page answers this way from here).
- `2026-11-30-oecd-data-api-documentation-excerpt.txt` — OECD Data API documentation PDF (OECD GitLab), sha256 7faab988…: says data and API are "subject to your acceptance of OECD Terms and Conditions".
- `2026-11-30-oecd-data-explorer-copyright-config-excerpt.txt` — Data Explorer page config: "© OECD", link to the terms page; no dataset-level licence in the SDMX metadata.
- `2026-11-30-terms-search-excerpt.txt` — secondary sources (web search result, third-party quote of the 2023 terms).

## Operative terms
- The governing text is the OECD Terms and Conditions (`2026-11-30-oecd-data-api-documentation-excerpt.txt`:
  "OECD data and the API service are offered subject to your acceptance of OECD Terms and Conditions."). We could not
  retrieve that page (`...-unavailable.txt`).
- Secondary copies of the October 2023 version (`2026-11-30-terms-search-excerpt.txt`) read: "Except where additional
  restrictions apply as stated above, You can extract from, download, copy, adapt, print, distribute, share and embed
  Data for any purpose, even for commercial use. You must give appropriate credit to the OECD", and "It is the User's
  responsibility to verify [...] whether the Data is fully or partially owned by third parties and/or whether
  additional restrictions may apply".
- No dataset-level licence statement for CRS was found in the SDMX dataflow metadata, the bulk-file readme, or the
  Data Explorer.

## Classification
- **redistribution: link_only**, **commercial_use: unclear**.
- Why: POLICY §Licensing rule 2: the publisher's terms page could not be fetched (Cloudflare challenge), so we classify
  as if the terms were unclear. The only text of the terms we hold is a third-party/search copy of a 2023 version,
  which is not publisher-domain evidence (rule 8). That copy also makes the user responsible for checking per-dataset
  third-party ownership and "additional restrictions"; CRS includes records reported by private philanthropic
  foundations and multilateral agencies, and we could not verify they carry no extra restrictions (rule 6 by analogy).
- The 2026-11-30 non-commercial rule (rule 10) does not change this: the problem is unverifiable terms, not an NC clause.
- **Path to `allowed`:** a human (or an environment where www.oecd.org does not serve a challenge) snapshots
  https://www.oecd.org/en/about/terms-conditions.html. If it still grants reuse "for any purpose, even for commercial
  use" with credit, and no CRS-specific restriction applies, reclassify as `allowed` / `commercial_use: yes` and add a
  `mirror_plan()` (see the adapter docstring for the measured per-year cost).
- attribution: "OECD (2026), Creditor Reporting System (CRS), OECD Data Explorer (DSD_CRS@DF_CRS), https://data-explorer.oecd.org/. Accessed via librarycard." — OECD asks for appropriate credit to the OECD.
