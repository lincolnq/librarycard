# License evidence: ihme-gbd-results

## Snapshots
- `2026-11-30-ealthdata-org-data-tools-practices-data-practices-terms-and-conditions.txt` — https://www.healthdata.org/data-tools-practices/data-practices/terms-and-conditions — retrieved 2026-11-30T21:07:27+00:00 — sha256 4f5159617a3ed688…
- `2026-11-30-ractices-data-practices-ihme-free-charge-non-commercial-user-agreement.txt` — https://www.healthdata.org/Data-tools-practices/data-practices/ihme-free-charge-non-commercial-user-agreement — retrieved 2026-11-30T21:07:27+00:00 — sha256 fef496d568dec5cd…
- `2026-11-30-www-healthdata-org-data-tools-practices-data-access.txt` — https://www.healthdata.org/data-tools-practices/data-access — retrieved 2026-11-30T21:07:27+00:00 — sha256 03d58d7f42cd12d4…
- `2026-11-30-ww-healthdata-org-data-tools-practices-interactive-visuals-gbd-results.txt` — https://www.healthdata.org/data-tools-practices/interactive-visuals/gbd-results — retrieved 2026-11-30T21:07:28+00:00 — sha256 617ead11e3b474e9…
- `2026-11-30-www-healthdata-org-explore-gbd-2023-study-estimates-claude.txt` — https://www.healthdata.org/explore-gbd-2023-study-estimates-claude — retrieved 2026-11-30T21:07:29+00:00 — sha256 ba707cf4f933e70a…
- `2026-11-30-ghdx-healthdata-org-unavailable.txt` — https://ghdx.healthdata.org/ — FETCH FAILED 2026-11-30T21:07:29+00:00: HTTP 403 from https://ghdx.healthdata.org/: <!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"><meta http-equiv="

## Operative terms
- Terms and conditions snapshot (`...-terms-and-conditions.txt`): "Commercial organizations wishing to acquire a license to
  access and download IHME data should contact [email protected]." ... "Data made available for download on IHME Websites
  can be used, shared, modified, or built upon by non-commercial users in accordance with the IHME FREE-OF-CHARGE
  NON-COMMERCIAL USER AGREEMENT." (Only text, graphs and screenshots of visualizations are offered under CC BY-NC-ND 4.0,
  not the data.)
- User agreement snapshot (`...-ihme-free-charge-non-commercial-user-agreement.txt`): accepted "by checking the field on
  IHME's website"; "User may not without written permission from UW provide to third parties the ability to download IHME
  Data Sets from User-provided hosting facilities; User may publish links to IHME's hosting and downloading facilities."
  Restrictions: User will not "(i) copy, reproduce or duplicate the IHME Data or Data Sets; (ii) reveal, publish, transfer,
  disclose, disseminate, distribute ... or otherwise make the IHME Data or Data Sets available to any person or
  organization other than User's employees ..."; "(iv) utilize in any manner the IHME Data or Data Sets to develop data sets
  similar in function to the Data Sets". Required credit: "Source: Institute for Health Metrics and Evaluation. Used with
  permission. All rights reserved." UW may terminate "for any reason and at its sole discretion".
- GBD Results page snapshot (`...-interactive-visuals-gbd-results.txt`): "We require all users to create an account in
  order to search and download GBD data." Citation: "Institute for Health Metrics and Evaluation (IHME). GBD Results.
  Seattle, WA: IHME, University of Washington, 2025. Available from https://vizhub.healthdata.org/gbd-results/."
- Data access snapshot (`...-data-access.txt`): "The current maximum limit for a single data request through the GBD
  Results tool is 100,000 rows of data"; increases need a request form; "We restrict the creation of independent global
  papers using GBD results".
- GBD 2023 MCP page (`...-explore-gbd-2023-study-estimates-claude.txt`): IHME runs an "IHME GBD" connector for Claude;
  "You'll need a Claude account (any plan) and a free IHME account." "Free for non-commercial use".
- GHDx (ghdx.healthdata.org, which hosts GBD 2021 and older downloads) returned a Cloudflare "Just a moment..." JavaScript
  challenge (HTTP 403) to scripts on 2026-11-30 (`2026-11-30-ghdx-healthdata-org-unavailable.txt`). That is
  publisher-side bot protection; per POLICY we do not work around it. GHDx downloads are covered by the same IHME terms
  and user agreement in any case.

## Classification
- Access: **restricted**, `auth: registration_required`. Downloads require an IHME account and click-through acceptance
  of the user agreement; the MCP connector also needs an IHME account. No keyless, stable download of any GBD results
  product was found (GHDx is behind a bot challenge and governed by the same agreement).
- redistribution: **link_only**. Not just non-commercial: the agreement forbids redistribution outright ("will not ...
  distribute ... or otherwise make the IHME Data ... available"; no third-party download hosting without written
  permission) and lets UW terminate at its discretion. The operator's 2026-11-30 non-commercial update (NC-only licences
  -> allowed) therefore does not apply: these terms forbid redistribution and require registration, both of which still
  force link_only/restricted.
- commercial_use: **no** (commercial users need a paid licence from IHME). First caveat states this (POLICY Licensing 10).
- attribution: IHME's required source line plus the GBD Results citation.
