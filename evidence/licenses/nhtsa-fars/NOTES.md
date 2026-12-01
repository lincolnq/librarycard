# License evidence: nhtsa-fars

## Snapshots
- `2026-12-01-data-transportation-gov-data-json-excerpt.json` — excerpt of https://data.transportation.gov/data.json (pattern `^Fatality Analysis Reporting System`, 4 matches) — retrieved 2026-12-01T22:30:01+00:00
- `2026-12-01-data-transportation-gov-api-views-kcpj-k9k9-json.txt` — https://data.transportation.gov/api/views/kcpj-k9k9.json — retrieved 2026-12-01T22:29:56+00:00 — sha256 2be0ec3a97e99836…
- `2026-12-01-data-transportation-gov-api-views-mzrg-xkip-json.txt` — https://data.transportation.gov/api/views/mzrg-xkip.json — retrieved 2026-12-01T22:29:57+00:00 — sha256 43f83dd43967fb16…
- `2026-12-01-tic-nhtsa-gov-nhtsa-downloads-fars-2024-fars2024-20release-20notes-txt.txt` — https://static.nhtsa.gov/nhtsa/downloads/FARS/2024/FARS2024%20Release%20Notes.txt — retrieved 2026-12-01T22:29:58+00:00 — sha256 766ce1146fd5d0b0…
- `2026-12-01-www-nhtsa-gov-about-nhtsa-website-policies-unavailable.txt` — https://www.nhtsa.gov/about-nhtsa/website-policies — FETCH FAILED 2026-12-01T22:29:58+00:00: HTTP 403 from https://www.nhtsa.gov/about-nhtsa/website-policies: <HTML><HEAD> <TITLE>Access Denied</TITLE> </HEAD><BODY> <H1>Access Denied</H1> You don't have permission to access "http&#58;&#47;&#47

## Operative terms
- `2026-12-01-data-transportation-gov-data-json-excerpt.json` (DOT's Project Open Data catalog, data.transportation.gov/data.json):
  four FARS records ("Fatality Analysis Reporting System ( FARS )", "... - FTP Raw Data", "... - Online Query Tool"),
  `accessLevel: public`, **no `license` field** on the dataset or its distributions. Terms are therefore silent.
- `2026-12-01-data-transportation-gov-api-views-kcpj-k9k9-json.txt` and `...-mzrg-xkip-json.txt` (Socrata view
  metadata for the same records): `"Rights" : "public"`, `"Publisher" : "National Highway Traffic Safety
  Administration"`, `"Bureau Code" : ["021:18"]` (NHTSA), `categoryDesignation: Statistical`; no license, no use
  conditions, no third-party content notice.
- `2026-12-01-tic-nhtsa-gov-...-fars2024-20release-20notes-txt.txt` (release notes shipped next to the 2024 data):
  release history only ("This is the first release of the 2024 FARS annual file"); no terms or conditions.
- `2026-12-01-www-nhtsa-gov-about-nhtsa-website-policies-unavailable.txt`: NHTSA's site-level website policies page
  answers scripts with an Akamai "Access Denied" (HTTP 403), so it could not be read. www.transportation.gov/web-policies
  is blocked the same way. Neither is a dataset-level statement; nothing reachable mentions third-party content.

## Classification
- redistribution: **allowed**; commercial_use: **yes** — docs/POLICY.md §Licensing **rule 9** (US federal works are
  public domain under 17 U.S.C. §105, even without an explicit license statement).
  - Produced and published by a federal agency: FARS is compiled, coded to NHTSA's own standards, quality-controlled
    and published by NHTSA's National Center for Statistics and Analysis (DOT bureau 021:18), and distributed from
    NHTSA's own bucket (static.nhtsa.gov). State FARS analysts collect the source documents under NHTSA cooperative
    agreements, but the dataset is NHTSA's product, not relayed state data, so rule 9(d) does not apply.
  - 9(a) no use, purpose or deletion conditions in any reachable statement; 9(b) no third-party copyright warning in
    the dataset records (the blocked site-level policy page could not be checked; re-check it if it becomes
    reachable); 9(c) no licensed third-party data: the vPIC decode fields (VPICMAKE, VPICMODEL, ...) come from NHTSA's
    own Product Information Catalog and Vehicle Listing.
- attribution: "National Highway Traffic Safety Administration (NHTSA), Fatality Analysis Reporting System (FARS),
  <year> <final|Annual Report> file." The derived table is librarycard's computation and must not be attributed to
  NHTSA as an official statistic (caveat in the catalog entry).
- Personal data (POLICY §Scope 3): FARS public files are de-identified by NHTSA (no names, addresses, plate numbers,
  dates of birth; VINs truncated to 12 characters). librarycard additionally drops the 12-character VINs, trailer
  VINs and the driver's ZIP code (quasi-identifiers not needed for the catalog's purposes) and the masked CERT_NO.
  Crash location (latitude/longitude), date/time and person age/sex/race are kept, as NHTSA publishes them.
