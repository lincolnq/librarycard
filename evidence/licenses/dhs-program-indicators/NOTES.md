# License evidence: dhs-program-indicators

## Snapshots
- `2026-11-30-api-dhsprogram-com-html-terms-cfm.txt` — https://api.dhsprogram.com/html/terms.cfm — retrieved 2026-11-30T21:10:14+00:00 — sha256 5ea6c093fb7de417…
- `2026-11-30-api-dhsprogram-com-html-introdevelop-html.txt` — https://api.dhsprogram.com/html/introdevelop.html — retrieved 2026-11-30T21:10:14+00:00 — sha256 de2006b547cd583e…
- `2026-11-30-api-dhsprogram-com-html-api-advancedqueries-cfm.txt` — https://api.dhsprogram.com/html/api-advancedqueries.cfm — retrieved 2026-11-30T21:10:15+00:00 — sha256 d91f7ff7d532dc13…
- `2026-11-30-api-dhsprogram-com-html-introdata-html.txt` — https://api.dhsprogram.com/html/introdata.html — retrieved 2026-11-30T21:10:15+00:00 — sha256 2e2b1f3e9800e443…
- `2026-11-30-api-dhsprogram-com-rest-dhs-info-citation.txt` — https://api.dhsprogram.com/rest/dhs/info/citation — retrieved 2026-11-30T21:10:15+00:00 — sha256 f103dad9d0c48051…
- `2026-11-30-dhsprogram-com-data-terms-of-use-cfm.txt` — https://dhsprogram.com/Data/terms-of-use.cfm — retrieved 2026-11-30T21:10:16+00:00 — sha256 658c7860d3282039…
- `2026-11-30-dhsprogram-com-publications-recommended-citations-cfm.txt` — https://dhsprogram.com/publications/Recommended-Citations.cfm — retrieved 2026-11-30T21:10:16+00:00 — sha256 c5b25acef08cc4f0…

## Operative terms

API "Terms & Conditions" page (`2026-11-30-api-dhsprogram-com-html-terms-cfm.txt`), the whole of its content:
> "Users of the API should add the following citation to any application, website, tool or document that receives
> data from The DHS Program Indicator Data API: The DHS Program Indicator Data API, The Demographic and Health Surveys
> (DHS) Program. ICF. Originally funded by the United States Agency for International Development (USAID). Available
> from api.dhsprogram.com. [Accessed MM-DD-YYYY]"

"Get Connected" page (`2026-11-30-api-dhsprogram-com-html-introdevelop-html.txt`):
> "The DHS Program API provides open access to DHS indicator data for all users. You are free to begin using the API
> to develop applications to support your activities. Or, you can register to be an official DHS API partner. When
> you register ... You will receive an API key, allowing you a larger number of entries per page returned"

Advanced queries (`2026-11-30-api-dhsprogram-com-html-api-advancedqueries-cfm.txt`): "perpage ... Maximum is 1000
for non-authenticated users, and 5000 for authenticated users." So the key is optional (only raises the page size);
anonymous access works (verified 2026-11-30: `/rest/dhs/data?countryIds=KE...` HTTP 200 with no key).

Introduction (`2026-11-30-api-dhsprogram-com-html-introdata-html.txt`): "The DHS Program indicator data provided
through the API are the same indicator level data provided through the DHS STATcompiler."

Dataset (microdata) terms (`2026-11-30-dhsprogram-com-data-terms-of-use-cfm.txt`) apply "to all datasets downloaded
from The DHS Program website" (registration, research-only, no redistribution, no commercial use). They govern the
recode microdata files, not the aggregate API; recorded here because they show the publisher's general posture.
They are the basis of the separate `dhs-program-microdata` entry.

Recommended citations (`2026-11-30-dhsprogram-com-publications-recommended-citations-cfm.txt`): STATcompiler is
cited as "ICF, 2012. The DHS Program STATcompiler. Originally funded by USAID."

No page states a licence (no CC licence, no public-domain statement, no permission to redistribute or mirror, no
statement on commercial use) for the API or STATcompiler data. Searched: the API docs (all pages linked from the
API nav, incl. terms.cfm and the MCP overview), dhsprogram.com terms of use, recommended citations, STATcompiler
landing page. USAID's Development Data Library (data.usaid.gov/data.json) was unreachable on 2026-11-30
(connect failure; USAID has been wound down), so no POD dataset-level licence could be checked.

## Classification

- `redistribution: link_only`. The aggregate-data terms consist only of a citation request; they are silent on
  redistribution, mirroring and licensing. POLICY §Licensing rule 3: silent/unclear terms → `link_only`.
- Rule 9 (US federal works public domain) does **not** apply: the API, STATcompiler and the survey estimates are
  produced and hosted by ICF (a private contractor; "ICF" is the named author in every citation) under a USAID
  contract, with national statistics offices as survey implementers. That is rule 9(d), "not actually produced by
  the federal government (contractor-owned ...)". No federal statement dedicates the data to the public domain.
- Not the operator's 2026-11-30 non-commercial rule either: there is no NC licence here, just no licence at all.
- `commercial_use: unclear` (not prohibited for the aggregate data, not clearly permitted).
- Access: keyless, so a live-fetch adapter is allowed (the local `odc-server` fetches from the publisher on
  demand; the production Worker returns `how_to_access`). Not mirrored, not cached.
- `attribution`: the API's own citation text (above).
- Upgrade path: a written statement from ICF/The DHS Program (api@dhsprogram.com) permitting redistribution of the
  API indicator data would make this `allowed` and mirrorable.

