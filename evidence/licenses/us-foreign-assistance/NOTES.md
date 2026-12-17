# License evidence: us-foreign-assistance

## Snapshots
- `2026-11-30-catalog-data-gov-dataset-foreignassistance-gov.txt` — https://catalog.data.gov/dataset/foreignassistance-gov — retrieved 2026-11-30T21:10:02+00:00 — sha256 6b66be68a5958e90…
- `2026-11-30-foreignassistance-gov-about.txt` — https://foreignassistance.gov/about — retrieved 2026-11-30T21:10:03+00:00 — sha256 604be1fd092fce0b…
- `2026-11-30-foreignassistance-gov-data.txt` — https://foreignassistance.gov/data — retrieved 2026-11-30T21:10:03+00:00 — sha256 9af68f66814d7c9e…
- `2026-11-30-foreignassistance-gov-assets-main-js-excerpt.txt` — https://foreignassistance.gov/assets/main.1078002fe7d1ff131d3d.js (the site's own JavaScript bundle, which renders /about and /data) — retrieved 2026-11-30 — excerpt of the "Open Data License" section and the Data Download links, with the bundle's sha256 in the header

Status: **onboarded 2026-11-30** as `catalog/us-foreign-assistance.yaml` from the contractor's S3 copy, by operator decision (see
"Operator decision" below). Until then it was queued in `ops/queue.yaml` with reason `publisher_blocked`.

## Operative terms
- `*-about.txt` and `*-data.txt` hold no text: foreignassistance.gov is a JavaScript single-page app (HTTP 200, 3.9 KB shell). Some
  requests from our client get a Cloudflare challenge instead (HTTP 403, `cf-mitigated: challenge`). The page text was taken from the
  site's own JavaScript bundle (POLICY §Licensing rule 8: the publisher's own source code for a JavaScript-only site).
- `*-assets-main-js-excerpt.txt` ("Open Data License" on the About page): "The Department of State provides data on
  ForeignAssistance.gov to the public to further the agency's values of transparency, participation, and collaboration in tangible
  ways that benefit the American people. This data is provided as a Government Work and is free of copyright." and "The Department of
  State asks that "ForeignAssistance.gov" be cited as the source of the data used from this website." The rest is a no-warranty /
  no-liability disclaimer and a note that links to other organisations' information are not endorsements. No conditions on use,
  purpose or deletion. No statement that the data contains third-party copyrighted or licensed content.
- `*-catalog-data-gov-dataset-foreignassistance-gov.txt` (State's Project Open Data record, publisher "U.S. Department of State Office
  of Foreign Assistance Oversight", identifier 216284, accessLevel public): `rights`: "This data is provided as a Government Work and
  is free of copyright. The Department of State asks that ForeignAssistance.gov be cited as the source of the data used from this
  website." Distribution accessURL http://foreignassistance.gov/data (CSV, XLSX, API).

## Classification
- If onboarded from the official host: redistribution **allowed**, commercial_use **yes** (POLICY §Licensing rule 9: data produced and
  published by US federal agencies, here State and formerly USAID, with an explicit "Government Work ... free of copyright" statement).
  None of the exceptions applies: (a) there are no use, purpose or deletion conditions; (b) there is no third-party-content warning;
  (c) the complete dataset has no Dun & Bradstreet or other licensed columns (header checked 2026-11-30: country, region, income
  group, managing/funding agency, implementing partner category and name, sectors, funding account, activity id, name and description,
  transaction type, fiscal year, date, current and constant dollars); (d) the data comes from agencies' own reporting. The site is run
  by a contractor (DevTech Systems, under USAID's ADVISE contract) on the government's behalf, which does not change that.
- attribution: "U.S. Department of State, ForeignAssistance.gov (https://foreignassistance.gov). The Department of State asks that
  ForeignAssistance.gov be cited as the source of the data."
- Implementing-partner names are organisations. Rows for individual awardees are not checked yet; check them before onboarding.

## Why it is not onboarded (2026-11-30)
- The official bulk files (`https://foreignassistance.gov/static/us_foreign_aid_complete.csv`, 3,775,113,209 bytes, Last-Modified
  2026-10-30) and the official API (`/api/...`, `/api-docs`) are on foreignassistance.gov behind Cloudflare bot management. Requests
  from our honest client get `HTTP 403`, `cf-mitigated: challenge` ("Just a moment...") intermittently, including the first request
  on a new connection. Other requests succeed. POLICY §Publisher-side blocks: do not solve or work around challenges.
- A copy with the same file names sits in the contractor's S3 bucket
  (`https://s3.amazonaws.com/files.explorer.devtechlab.com/us_foreign_aid_complete.csv`, 3,753,448,682 bytes, Last-Modified
  2026-09-02, no challenge). The current site does not link it, and it is older than the /static/ files. We could not confirm that it
  is a publisher-sanctioned distribution, so it was not used. Whether to use it is an operator decision.

## Operator decision (2026-11-30)
- The operator approved using the contractor's S3 copy
  (`https://s3.amazonaws.com/files.explorer.devtechlab.com/us_foreign_aid_complete.csv`, 3,753,448,682 bytes, Last-Modified
  2026-09-02, ETag `"fa6633c50e525e3dafc26ff71fb0b4fa-219"`), labelled honestly as the **September 2026 release**. The bucket belongs to
  DevTech Systems, the contractor that runs ForeignAssistance.gov for the government. The entry was removed from `ops/queue.yaml`.
- Classification is unchanged: **allowed / commercial_use yes** under POLICY §Licensing rule 9. The S3 file is a copy of the
  same State Department Government Work (identical 56-column layout and data dictionary); the contractor adds no terms.
- How the entry stays honest about it: the first caveat names the S3 copy and its date, says the official 2026-10-30 file is newer
  and may contain updated or added transactions, and cites ForeignAssistance.gov as the official source. Every fetch's `notes` and
  `metadata` (`release_label`, `upstream_file`, `upstream_last_modified`, `official_file_probe`) repeat which file was read.
- Official file first: the adapter makes one plain HEAD of `https://foreignassistance.gov/static/us_foreign_aid_complete.csv` per
  run and reads the official file only if it returns HTTP 200 with a CSV content type; change detection
  (`change_detection.preferred_url`) records the same probe in its detail. A 403 Cloudflare challenge is recorded and never parsed.
  We never try to pass the challenge. **Observed 2026-11-30:** the challenge on /static/ is intermittent for our httpx client
  (2 of 5 HEADs returned 200 text/csv, then a third request was challenged; curl got 403 every time). So: if a later request in the
  same fetch or mirror plan is challenged, the adapter switches that operation to the S3 copy once (no retries against the official
  host), and the probe is not part of the change fingerprint (it would flip on every check). The operator may want to revisit the
  "prefer official" rule while the challenge stays intermittent.
- The data dictionary was read from the same S3 bucket
  (`https://s3.amazonaws.com/files.explorer.devtechlab.com/DataDictionary_ForeignAssistancegov.pdf`, 218,265 bytes, Last-Modified
  2026-07-08, sha256 3f3d6f03830736a5c190be93920e7e07b444da0cf0752993e3005f8812933ac8, "Prepared by Department of State, Office of
  Foreign Assistance Oversight on July 1, 2026"); the official copy on foreignassistance.gov/static/ is challenged too. It is
  documentation, not licence evidence, so it is not snapshotted here.

## Personal data (POLICY §Scope 3), checked 2026-11-30
- Full scan of the 2026-09-02 file: 3,990,705 rows, 14,591 distinct `Implementing Partner Name` values in 20 category/sub-category
  pairs. There is **no "Individual" category**; individuals appear as partners in the Enterprises sub-categories (sole-proprietor
  contractors) and, rarely, in NGO and Church sub-categories.
- The publisher already masks many recipients with placeholders ("Enterprise - United States Redacted", "NGO - Non United States
  Redacted", "Multilateral Organizations - Redacted", ...) and pools personal services contractors as "Personal Services Contractors -
  USAID" (142,996 rows) and "... - Treasury" (23,255 rows). `Activity Project Number` is often "redacted ID". These are kept.
- Method: names without organisation words or digits were listed (all Enterprises candidates, 732 names, read by hand), plus
  pattern searches over all names ("Surname, Given", ", FOP", "Dr./Mr.", "Binti/Bin", common given names). **123 names (2,675 rows)
  are private individuals**, e.g. "Surname, Given Middle" sole proprietors in Latin America, US individual contractors, Ukrainian FOP
  (sole proprietor) entries. Businesses that merely carry a person's name ("... General Contracting", "... Bureau", "... Workshop",
  law and architecture firms) are organisations and are kept.
- Treatment (adapter `redact_partner()`): the name becomes "Individual (redacted)"; category, sub-category and the publisher's numeric
  `Implementing Partner ID` are kept; an exact copy of the name in Activity Name/Description/Project Number is replaced too. The
  reviewed names are stored only as truncated SHA-256 hashes (`INDIVIDUAL_NAME_SHA16`) so the repository does not publish them.
  For later releases, rules catch new names of the same shapes ("Surname, Given", ", FOP", Enterprises/NGO names of 2-5 plain words
  starting or ending with a common given name), with a short list of reviewed organisations that the rules would otherwise flag.
  When this source is re-ingested after a `source-changed` issue, repeat the review for new partner names (list names without
  organisation words in the Enterprises categories).


## Summary and budget files (added 2026-11-30, adapter 1.1.0)
- Files: `us_foreign_aid_implementing.csv` (site label "Managing Agency Summary"), `us_foreign_aid_funding.csv`, `us_foreign_aid_country.csv`,
  `us_foreign_aid_dac_sector.csv`, `us_foreign_aid_usg_sector.csv` and `us_foreign_budget_complete.csv`, all in the same contractor S3
  bucket the operator approved for the complete file (Last-Modified 2026-09-02, the same release), with official copies under
  `https://foreignassistance.gov/static/<file>` behind the same Cloudflare challenge. Same rule: one plain HEAD of an official file, and
  only when the complete file itself is read from the official host; otherwise the S3 copy. A challenge page is never parsed (exact
  header check on every read).
- Classification unchanged: these are the same State Department Government Work (aggregates of the complete file, and the budget
  dataset), **allowed / commercial_use yes**.
- Personal data: none. The summaries hold agency, account, country, sector, transaction type, fiscal year and amounts. The budget file
  (63,030 rows, checked 2026-11-30) has 327 distinct Activity Names, all budget lines such as "Budget for Development Assistance"; no
  implementing partners.

## Operator-supplied official file (2026-12-17)
- The operator downloaded the official complete CSV (`https://foreignassistance.gov/static/us_foreign_aid_complete.csv`,
  Last-Modified 2026-10-30) in a browser and shared it with the maintainer agent as a zip via a Google Drive link on
  2026-12-17. The agent did not contact the challenged host to get it.
- Zip: 117,488,197 bytes, sha256 `a6a73b0fcf7e32b5fb4899fe5f3dfc7f8dc9a0bafe64f1fe06fad05983e8b0a7`, holding
  `us_foreign_aid_complete.csv` (plus a macOS `__MACOSX/` resource-fork entry, ignored).
- Checks: the CSV is 3,775,113,209 bytes, exactly the Content-Length the official host reported for the 2026-10-30 file;
  the header is the expected 56 columns; 4,003,635 rows, none malformed; fiscal years through FY2026 (39,125 FY2026 rows,
  vs 27,824 in the 2026-09-02 S3 copy). USAID disbursements to Kenya in FY2023 are $680,084,453, as in the September files.
  No publisher checksum is published, so the size match and layout checks are the integrity check.
- Use: the mirror's `transactions` table is built from this file (adapter 1.2.0, `ODC_FA_OPERATOR_COPY`), labelled the
  **October 2026 release** and described as operator-supplied in the caveats, notes and metadata. The summary and budget
  files were not supplied and stay on the 2026-09-02 S3 copies (September 2026 release), labelled as such.
- Classification unchanged (allowed / commercial_use yes): same Government Work, same publisher, same terms.
- The local copy was deleted after ingest; it is not stored in R2 (the R2 REST API caps objects at ~100 MB). A rebuild
  from an older upstream file is skipped (`keep_current`), so a re-ingest needs this file again or a newer upstream file.
