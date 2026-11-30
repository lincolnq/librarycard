# License evidence: ocha-hdx

## Snapshots
- `2026-11-30-data-humdata-org-api-3-action-license-list.txt` — https://data.humdata.org/api/3/action/license_list — retrieved 2026-11-30T21:07:29+00:00 — sha256 6532f0b0269a0073…
- `2026-11-30-data-humdata-org-about-terms-unavailable.txt` — https://data.humdata.org/about/terms — FETCH FAILED 2026-11-30T21:07:30+00:00: HTTP 202 from https://data.humdata.org/about/terms:
- `2026-11-30-data-humdata-org-hapi-terms-unavailable.txt` — https://data.humdata.org/hapi/terms — FETCH FAILED 2026-11-30T21:07:30+00:00: HTTP 202 from https://data.humdata.org/hapi/terms:
- `2026-11-30-hdx-hapi-readthedocs-io-en-latest-getting-started.txt` — https://hdx-hapi.readthedocs.io/en/latest/getting-started/ — retrieved 2026-11-30T21:07:30+00:00 — sha256 a9587a55a70a8008…
- `2026-11-30-data-humdata-org-api-3-action-package-search.txt` — https://data.humdata.org/api/3/action/package_search?rows=0&facet.field=%5B%22license_id%22%5D&facet.limit=50 — retrieved 2026-11-30T21:07:43+00:00 — sha256 781cc8dea5cc5eef…

## Operative terms
- HDX is a catalog of datasets contributed by hundreds of organisations; each dataset carries its own `license_id`.
  `...-license-list.txt` lists the licences HDX offers: CC BY-IGO, CC BY, CC BY-SA, ODC-ODbL, ODC-BY, PDDL,
  "Public Domain / No restrictions (CC0)", "Multiple Licenses" (`hdx-multi`) and "Other" (`hdx-other`).
- `...-package-search.txt` (license_id facet over all 27,653 public datasets on 2026-11-30): cc-by 10,148; hdx-other
  5,453; cc-by-igo 3,948; hdx-odc-odbl 3,554; cc-by-sa 2,499; other-pd-nr 851; plus smaller counts of free-text ids
  ("CC BY 3.0 IGO", "odc-odbl", "Public Domain", "ODbL", ...), hdx-multi 7 and cc-by-nc 1. About a fifth of datasets
  are "Other", whose terms are only in each dataset's description.
- The HDX Terms of Service (https://data.humdata.org/about/terms) and HDX HAPI Terms of Use
  (https://data.humdata.org/hapi/terms) pages returned an AWS WAF JavaScript challenge (HTTP 202, empty body,
  `x-amzn-waf-action: challenge`) to scripts on 2026-11-30, so their text could not be captured
  (`*-unavailable.txt`). The CKAN Action API (/api/3/action/...) on the same host answered normally without a key.
- HAPI getting-started snapshot (`...-getting-started.txt`): "To access HAPI you need to generate an app identifier.
  ... Enter your application name and email address and it will return the app identifier. The key must be included as
  a query string parameter". A request without one returned `{"error":"Invalid app identifier"}` (HTTP 403, 2026-11-30).

## Classification
- Entry type: catalog-only discovery/aggregator entry (`access.method: restricted`, `auth: none`, `adapter: null`),
  modelled on `data-commons`. The CKAN search API is keyless, but there is no single dataset to serve: licences,
  formats and hosting (many resources link to third-party hosts) vary per dataset, and some datasets are HDX Connect
  "request data" entries with no public file.
- redistribution: **link_only**. No blanket licence; the site terms could not be read (WAF challenge -> treat as
  unclear, POLICY Licensing 2); ~20% of datasets are "Other". Individual HDX datasets under CC BY / CC BY-IGO / ODbL /
  PDDL could be onboarded later as their own `allowed` entries after a per-dataset licence check.
- commercial_use: **unclear** (varies by dataset).
- HDX HAPI: requires an `app_identifier` (base64 of an application name and an email address). POLICY Credentials says a
  source that needs any key is restricted; this identifier is self-issued but tied to an email, so we treat it as a key.
  HAPI's terms page was also unreadable. Not queued as a mirror candidate; recorded in `ops/queue.yaml` (reason
  `credentials`) for an operator decision on whether a self-issued app identifier counts as a key.
