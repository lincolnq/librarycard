# License evidence: us-foreign-assistance

## Snapshots
- `2026-11-30-catalog-data-gov-dataset-foreignassistance-gov.txt` — https://catalog.data.gov/dataset/foreignassistance-gov — retrieved 2026-11-30T21:10:02+00:00 — sha256 6b66be68a5958e90…
- `2026-11-30-foreignassistance-gov-about.txt` — https://foreignassistance.gov/about — retrieved 2026-11-30T21:10:03+00:00 — sha256 604be1fd092fce0b…
- `2026-11-30-foreignassistance-gov-data.txt` — https://foreignassistance.gov/data — retrieved 2026-11-30T21:10:03+00:00 — sha256 9af68f66814d7c9e…
- `2026-11-30-foreignassistance-gov-assets-main-js-excerpt.txt` — https://foreignassistance.gov/assets/main.1078002fe7d1ff131d3d.js (the site's own JavaScript bundle, which renders /about and /data) — retrieved 2026-11-30 — excerpt of the "Open Data License" section and the Data Download links, with the bundle's sha256 in the header

Status: the source is **not onboarded**; it is queued in `ops/queue.yaml` (`us-foreign-assistance`, reason `publisher_blocked`).
This evidence is kept for the agent or operator who revisits it. No catalog entry uses it yet.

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

## Classification
<!-- redistribution: allowed | link_only ; commercial_use: yes | no | unclear ; and WHY, per docs/POLICY.md#licensing -->
