# License evidence: oecd-crs

## Snapshots
- `2026-11-30-oecd-terms-conditions-operator-upload.txt` — **publisher's terms page, supplied by the operator.**
  https://www.oecd.org/en/about/terms-conditions.html ("Last updated on 1 July 2024"). Cloudflare blocks automated
  fetches of www.oecd.org from agent sessions, so on 2026-11-30 the operator opened the page in a browser, saved it
  (HTML, 1.9 MB, "Terms & Conditions | OECD", sha256
  930110c53e31b172e7ca8152f86d1a47ef140741e5949d55878704e6aeffce75; not committed because of its size, it is mostly
  site navigation) and uploaded it to the agent session. This file is the page's text extract (sha256
  f9c0ccdd62b483102e68ae773e8fa436e4addb92d35ddb8f1ecc0331e29199f7); the terms themselves are near the end
  (search for "3. Data").
- `2026-11-30-crs-dataflow-metadata-restrictions-check.txt` — the dataset-level check the terms require: CRS
  dataflow, DSD, reference metadata ("source" tab) and readme carry no additional restrictions or third-party
  ownership notes.
- `2026-11-30-www-oecd-org-en-about-terms-conditions-html-unavailable.txt` — https://www.oecd.org/en/about/terms-conditions.html — FETCH FAILED 2026-11-30T21:11:17+00:00: HTTP 403, Cloudflare "Just a moment..." JavaScript challenge (publisher-side bot protection; every www.oecd.org page answers this way from here).
- `2026-11-30-oecd-data-api-documentation-excerpt.txt` — OECD Data API documentation PDF (OECD GitLab), sha256 7faab988…: says data and API are "subject to your acceptance of OECD Terms and Conditions".
- `2026-11-30-oecd-data-explorer-copyright-config-excerpt.txt` — Data Explorer page config: "© OECD", link to the terms page; no dataset-level licence in the SDMX metadata.
- `2026-11-30-terms-search-excerpt.txt` — secondary sources (web search result, third-party quote of the 2023 terms).
- `2026-12-29-www-oecd-org-en-about-terms-conditions-html-unavailable.txt` — https://www.oecd.org/en/about/terms-conditions.html — FETCH FAILED 2026-12-29T14:07:38+00:00: HTTP 403, Cloudflare "Just a moment..." challenge again.
- `2026-12-29-crs-dataflow-1.8-metadata-restrictions-check.txt` — 2026-12-29 re-check (December 2026 release under
  dataflow version 1.8, issue #43): the dataset-level check repeated on 1.8, no additional restrictions or third-party
  notes. The terms page could not be re-read (challenge), so the operative text remains the operator-supplied copy of
  2026-11-30 and `license.checked_at` stays at that date. Classification unchanged.

## Operative terms (current: OECD Terms and Conditions, last updated 1 July 2024)
- §3 Data, "Permitted Use" (`2026-11-30-oecd-terms-conditions-operator-upload.txt`): "Except where additional
  restrictions apply as stated above, you can extract from, download, copy, adapt, print, distribute, share and embed
  Data for any purpose, even for commercial use. You must give appropriate credit to the OECD by using the citation
  associated with the relevant Data, or, if no specific citation is available, you must cite the source information
  using the following format: OECD (year), (dataset name),(data source) DOI or URL (accessed on (date)). When sharing
  or licensing work created using the Data, you agree to include the same acknowledgment requirement in any
  sub-licenses that you grant, along with the requirement that any further sub-licensees do the same."
- §3 Data, preamble: "Data may be subject to restrictions beyond the scope of these Terms and Conditions, either
  because specific terms apply to those Data or because third parties may have ownership interests. It is the user's
  responsibility to verify, either directly in the metadata or, if available, by clicking on the [information] icon
  and then referring to the "source" tab, whether the Data is fully or partially owned by third parties and/or whether
  additional restrictions may apply". Checked: none for DSD_CRS@DF_CRS
  (`2026-11-30-crs-dataflow-metadata-restrictions-check.txt`).
- Not data conditions: the API clauses (no modifying/decompiling the APIs; OECD may throttle or block IPs that strain
  its infrastructure) govern how we call the API, not reuse of the Data. "Availability of Data" lets OECD remove Data
  from its own service; it does not let OECD demand deletion of copies already obtained.

## Classification (2026-11-30, supersedes the link_only classification below)
- **redistribution: allowed**, **commercial_use: yes**.
- Why: POLICY §Licensing rules 1-3: the publisher's own terms page (operator-supplied snapshot) clearly permits
  distribution "for any purpose, even for commercial use". The conditions are credit in OECD's citation format and
  passing the same acknowledgment requirement on in sub-licences: attribution conditions we satisfy in
  `license.attribution` (returned in every fetch's provenance), so rule 7 does not force `link_only`. No condition on
  purpose, on downstream users beyond attribution, or deletion. Rule 6 (third-party content): the terms point to the
  dataset metadata for third-party ownership and extra restrictions, and the CRS metadata has none.
- attribution: "OECD (2026), Creditor Reporting System (CRS) (flows), OECD Data Explorer, dataflow OECD.DCD.FSD
  DSD_CRS@DF_CRS, <Data Explorer URL> (accessed on <date of retrieval>)" plus a note that sub-licences must carry
  the same acknowledgment requirement; this follows the format the terms prescribe (the dataflow has no
  dataset-specific citation).
- Consequence: the adapter gained `mirror_plan()` (adapter 1.1.0); see the catalog caveats for the mirror's scope.

## Earlier operative terms (2026-11-30, before the operator's upload)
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

## Earlier classification (superseded)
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
