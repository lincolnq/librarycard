# License evidence: who-gho

## Snapshots
- `2026-11-30-www-who-int-about-policies-publishing-data-policy-terms-and-conditions.txt` — https://www.who.int/about/policies/publishing/data-policy/terms-and-conditions — retrieved 2026-11-30T21:08:40+00:00 — sha256 6f603643671945cf…
- `2026-11-30-www-who-int-data-gho-info-gho-odata-api.txt` — https://www.who.int/data/gho/info/gho-odata-api — retrieved 2026-11-30T21:08:40+00:00 — sha256 8c15fec13d00b1ea…
- `2026-11-30-www-who-int-about-policies-publishing-copyright.txt` — https://www.who.int/about/policies/publishing/copyright — retrieved 2026-11-30T21:08:40+00:00 — sha256 d34bacdd3da9b8d5…
- `2026-11-30-data-who-int-about-data-terms-and-conditions.txt` — https://data.who.int/about/data/terms-and-conditions — retrieved 2026-11-30T21:08:41+00:00 — sha256 cafa22762654d425…
- `2026-12-15-www-who-int-about-policies-publishing-data-policy-terms-and-conditions.txt` — https://www.who.int/about/policies/publishing/data-policy/terms-and-conditions — retrieved 2026-12-15T14:08:09+00:00 — sha256 89368713523c594b…
- `2026-12-15-www-who-int-data-gho-info-gho-odata-api.txt` — https://www.who.int/data/gho/info/gho-odata-api — retrieved 2026-12-15T14:08:10+00:00 — sha256 6bf9d997610da846…
- `2026-12-15-www-who-int-about-policies-publishing-copyright.txt` — https://www.who.int/about/policies/publishing/copyright — retrieved 2026-12-15T14:08:10+00:00 — sha256 194f2edf75908021…
- `2026-12-15-data-who-int-about-data-terms-and-conditions.txt` — https://data.who.int/about/data/terms-and-conditions — retrieved 2026-12-15T14:08:11+00:00 — sha256 0045fdcb24b07f43…
- 2026-12-15 re-check (dimension-list change signal, issue #33): www.who.int restyled its site navigation (pages
  grew from ~105 KB to ~190 KB; the only words removed are a footer "Terms of use / Publications" link group). Every
  operative sentence quoted below is still present verbatim in the 2026-12-15 snapshots, and the data.who.int terms
  text is identical. Classification unchanged (link_only).

## Operative terms
- `2026-11-30-www-who-int-about-policies-publishing-data-policy-terms-and-conditions.txt`: "Terms and conditions of use
  for WHO data compilations, aggregations, evaluations and analyses". These cover "the data that it collects and
  publishes on its web site www.who.int", where the GHO portal and its OData API documentation live. Operative sentences:
  - "WHO grants to you the royalty-free, worldwide, non-exclusive right to use, reproduce, extract, download, copy,
    distribute, display or include the Datasets and data contained therein in other products for public health purposes."
  - "you may minimally alter or adapt figures and tables ... Any other alteration or modification of the Datasets
    (including abbreviations, additions, or deletions) may be made only with the prior written authorization of WHO."
  - "You will not sell or otherwise transfer the Datasets ... except within the Licensed Use. ... Datasets shall not be
    used for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or service(s)".
  - "WHO shall have the right to terminate this Agreement ... at any time by written notice ... Upon receipt of a written
    request from WHO to that effect, you will promptly cease all use of, and destroy any and all copies of, the Datasets
    ... no later than seven (7) days after receipt".
  - Attribution format: "WHO, title of dataset, year, date of access, acknowledgement of the country or countries having
    provided the underlying data."
- `2026-11-30-www-who-int-data-gho-info-gho-odata-api.txt`: the API documentation page, on www.who.int. Its footer links
  only to the site-wide Terms of use and Permissions and licensing. It names no separate licence.
- `2026-11-30-www-who-int-about-policies-publishing-copyright.txt`: CC BY-NC-SA 3.0 IGO applies to "all publications
  published by WHO". It is about publications, not the datasets. The data-specific terms above are the dataset-level
  statement.
- `2026-11-30-data-who-int-about-data-terms-and-conditions.txt`: "Terms and Conditions for WHO Datasets available through
  data.who.int ... Unless specifically indicated otherwise, these Datasets are provided to you under a Creative Commons
  Attribution 4.0 International License (CC BY 4.0), with the additional terms below." These cover WHO's newer portal
  data.who.int and its downloads (e.g. https://srhdpeuwpubsa.blob.core.windows.net/whdh/DATADOT/INDICATOR/<id>_ALL_LATEST.csv),
  which offer a subset of indicators. Those terms do not say they apply to the GHO OData API (ghoapi.azureedge.net).

## Classification
- redistribution: **link_only**. The terms that cover the GHO (www.who.int data-policy terms) restrict purpose ("for
  public health purposes"), forbid modification without written authorisation and let WHO demand deletion of all copies.
  POLICY §Licensing rule 7, and rule 10 as amended on 2026-11-30, keep purpose restrictions and deletion demands
  `link_only`, even though non-commercial-only licences are now `allowed`. The GHO data is not licensed CC BY-NC-SA 3.0
  IGO (that licence covers WHO publications), so the amended rule 10 does not apply.
  The more permissive CC BY 4.0 terms on data.who.int cover a different portal. For the same estimates, WHO's two term
  sets conflict. Under rule 3 ("never guess in the permissive direction") we follow the terms of the portal and API we
  actually call.
- commercial_use: **no**. Selling the datasets and using them with the promotion of a commercial enterprise are
  prohibited, and use is limited to public-health purposes.
- attribution: WHO's required format (dataset title, year, access date, acknowledgement of the reporting countries).
- Consequence: no mirror and no cache. The local odc-server fetches live from the OData API, and the production Worker
  returns how_to_access.
- Correction 2026-12-01: data.who.int is **not** plainly CC BY 4.0. Its CC BY grant is "with the additional terms below",
  and those terms let WHO terminate and require destruction of all copies within 7 days, the same deletion clause as
  here. It is queued as `who-data-portal` (reason `license`); see `evidence/licenses/who-data-portal/NOTES.md`.
