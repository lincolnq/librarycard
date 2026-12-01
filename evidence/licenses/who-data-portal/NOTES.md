# License evidence: who-data-portal

## Snapshots
- `2026-12-01-data-who-int-about-data-terms-and-conditions.txt` — https://data.who.int/about/data/terms-and-conditions — retrieved 2026-12-01T22:23:17+00:00 — sha256 cafa22762654d425…
- `2026-12-01-data-who-int-indicators-i-b9d9e6a-d6176e2.txt` — https://data.who.int/indicators/i/B9D9E6A/D6176E2 — retrieved 2026-12-01T22:23:18+00:00 — sha256 799f8848660889fb…
- `2026-12-01-data-who-int-indicators-i-eb68992-2674b39.txt` — https://data.who.int/indicators/i/EB68992/2674B39 — retrieved 2026-12-01T22:23:18+00:00 — sha256 3fbbb4cfb0db813b…
- `2026-12-01-data-who-int-api-datadot-ddiindicatorperspectives.txt` — https://data.who.int/api/datadot/ddiindicatorperspectives?sf_provider=dynamicProvider358&sf_culture=en&$select=FullName,ItemDefaultUrl,DataUpdateLast&$top=100 — retrieved 2026-12-01T22:23:19+00:00 — sha256 a61b5d83acbe072f…
- `2026-12-01-creativecommons-org-licenses-by-4-0-legalcode-en.txt` — https://creativecommons.org/licenses/by/4.0/legalcode.en — retrieved 2026-12-01T22:23:19+00:00 — sha256 e857fba32a010f93…

## Operative terms
- `2026-12-01-data-who-int-indicators-i-b9d9e6a-d6176e2.txt` and `...-eb68992-2674b39.txt` (dataset level, the
  "Metadata" tab of each indicator page): "Copyright: Attribution 4.0 International (CC BY 4.0)". The "License" field
  under it reproduces the opening of the portal terms: "By using the Datasets ... you agree to be bound by these Terms
  and Conditions, as may be amended from time to time by WHO at its sole discretion. Unless specifically indicated
  otherwise, these Datasets are provided to you under a Creative Commons Attribution 4.0 International License (CC BY
  4.0), with the additional terms below. ... you agree to comply with the terms of the CC BY 4.0 license, as well as the
  following mandatory and binding addition: [conciliation/UNCITRAL arbitration]". The excerpt stops there.
  All 88 indicator pages listed by the portal (checked 2026-12-01) carry the same Copyright and License fields; none
  states different terms. So the CC BY statement covers every data.who.int indicator, but always together with the
  portal terms.
- `2026-12-01-data-who-int-about-data-terms-and-conditions.txt` ("Terms and Conditions for WHO Datasets available
  through data.who.int", the full text the excerpt calls "these Terms and Conditions"). Besides the CC BY grant it says:
  - Termination: "WHO shall have the right to terminate this Agreement, and the licence and rights granted hereunder, at
    any time by written notice to you ... Upon receipt of a written request from WHO to that effect, you will promptly
    cease all use of, and destroy any and all copies of, the Datasets provided by WHO, and will confirm to WHO in writing
    ... no later than seven (7) days after receipt of WHO's notification."
  - "By continuing to use the Datasets subsequent to WHO making available an amended version of these Terms and
    Conditions, you acknowledge, agree and consent to such amendment."
  - "Without the prior written approval of WHO, you will not use the name (or any abbreviation thereof) and/or emblem
    of the World Health Organization." Also: no implied endorsement, no de-anonymisation, no misrepresentation,
    indemnification of WHO.
  - Citation: "World Health Organization {YEAR} data.who.int, {ITEM_NAME} [{ITEM_TYPE}]. {URL} (Accessed on {ACCESS DATE})".
- `2026-12-01-creativecommons-org-licenses-by-4-0-legalcode-en.txt`: CC BY 4.0 §6(a) ends the licence only on failure
  to comply, and §6(c) says the licensor "may also offer the Licensed Material under separate terms or conditions or
  stop distributing ... however, doing so will not terminate this Public License." §7(b): "Any arrangements,
  understandings, or agreements regarding the Licensed Material not stated herein are separate from and independent of
  the terms and conditions of this Public License."
- `2026-12-01-data-who-int-api-datadot-ddiindicatorperspectives.txt`: the portal's indicator list (88 entries) from the
  site's own Sitefinity OData endpoint (`/api/datadot/...`, used by the /indicators page; not documented as a public
  API). Snapshotted as a record of what was checked, not as licence evidence.

## Classification
- redistribution: **link_only** (not onboarded; queued in `ops/queue.yaml` as `who-data-portal`, reason `license`).
  The dataset-level label is CC BY 4.0, but WHO grants it "with the additional terms below" and binds every user to the
  portal's Terms and Conditions, which keep WHO's right to terminate the licence at any time and to demand that all
  copies be destroyed within 7 days. POLICY §Licensing rule 7 ("letting the publisher demand deletion **do** force
  `link_only`") and rule 10 ("Still `link_only`: ... let the publisher demand deletion") apply. Unilateral amendment
  ("as may be amended ... at its sole discretion") adds to the uncertainty.
- Counter-argument, recorded for the operator: CC BY 4.0 §6(c) and §7(b) say the public licence cannot be revoked by
  the licensor's separate terms, so the CC BY grant arguably survives WHO's termination clause, and the dataset pages'
  own licence excerpt omits the termination clause. But WHO's terms explicitly claim the right to terminate "the licence
  and rights granted hereunder", and the two texts conflict. POLICY §Licensing rule 3 says never to resolve such a
  conflict in the permissive direction. The data.who.int terms are therefore **not** more permissive than the
  www.who.int data-policy terms on the deletion point (both contain the same termination clause), only on purpose
  (no "public health purposes" limit) and modification. This corrects `evidence/licenses/who-gho/NOTES.md`
  (2026-11-30) and the WHO lesson in docs/ADDING_A_SOURCE.md, which describe data.who.int as CC BY 4.0 and suggest a
  data.who.int entry would be `allowed`; neither mentions its termination clause.
- commercial_use: **unclear** (CC BY permits it; the termination and name-use clauses are separate conditions).
- attribution (if ever onboarded): "World Health Organization <year> data.who.int, <indicator name> [Indicator].
  <indicator URL> (Accessed on <date>)".
- What would change this: an operator decision that a CC BY 4.0 dataset-level label prevails over a portal-wide
  termination clause (a POLICY amendment, since rule 7 is explicit), or WHO dropping the termination clause from the
  data.who.int terms. Re-check the terms page on any revisit.

## Technical findings (2026-12-01), for whoever revisits
- 88 indicators are listed. 55 indicator pages link a keyless CSV,
  `https://srhdpeuwpubsa.blob.core.windows.net/whdh/DATADOT/INDICATOR/<IND_UUID>_ALL_LATEST.csv` (55 files, 92.7 MB
  uncompressed; largest 11.2 MB). Columns: IND_ID, IND_CODE (GHO code, e.g. RS_198), IND_UUID, DIM_TIME, DIM_TIME_TYPE,
  DIM_GEO_CODE_M49, DIM_GEO_CODE_TYPE, DIM_SEX/AGE/... per indicator, GEO_NAME_SHORT, and a value column named after
  the value type (e.g. RATE_PER_100000_N, with _NL/_NU bounds where published).
- The 33 TB indicators (WHO Global TB Programme) have no CSV link on their pages.
- The blob container does not allow listing (404 on `?restype=container&comp=list`), and the "_LATEST" name is
  overwritten in place. The only machine-readable list of indicators is the site's undocumented `/api/datadot/` OData
  endpoint (max $top=100), so a stable public listing route is itself doubtful under POLICY §Publisher-side blocks.
- Most of these indicators are World Health Statistics / SDG headline series that the GHO OData API (`who-gho`) also
  serves under their GHO codes (IND_CODE), and many are in Data Commons as `sdg/*` variables.
