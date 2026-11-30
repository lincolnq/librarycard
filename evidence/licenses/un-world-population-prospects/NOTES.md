# License evidence: un-world-population-prospects

## Snapshots
- `2026-11-30-population-un-org-wpp-assets-downloads-json.txt` — https://population.un.org/wpp/assets/downloads.json — retrieved 2026-11-30T21:10:36+00:00 — sha256 5a088f7691f39ad5…
- `2026-11-30-creativecommons-org-licenses-by-3-0-igo-legalcode.txt` — https://creativecommons.org/licenses/by/3.0/igo/legalcode — retrieved 2026-11-30T21:10:37+00:00 — sha256 2013ded9092fb98c…
- `2026-11-30-www-un-org-en-about-us-copyright.txt` — https://www.un.org/en/about-us/copyright — retrieved 2026-11-30T21:10:37+00:00 — sha256 8aa871f1a009f8b6…

## Operative terms

Dataset level (`2026-11-30-population-un-org-wpp-assets-downloads-json.txt`). The WPP site is an Angular app; its
download page is rendered from the publisher's own manifest `https://population.un.org/wpp/assets/downloads.json`
(POLICY §Licensing rule 8: the publisher's own site source when the site is JavaScript-only). The footer of the
"CSV format" group, which lists the WPP2024 CSV files this entry serves, and of 16 other download groups, reads:

> "Copyright © 2024 by United Nations, made available under a Creative Commons license CC BY 3.0 IGO:
> http://creativecommons.org/licenses/by/3.0/igo/ ... Suggested citation: United Nations, Department of Economic and
> Social Affairs, Population Division (2024). World Population Prospects 2024, Online Edition."

The "Interim Update" group (Togo correction, released 19 January 2026, `WPP2024_CSV_files_update.zip`) has an empty
footer, but it is an erratum to the same WPP 2024 publication and is published in the same manifest; we apply it under
the same licence.

Licence text (`2026-11-30-creativecommons-org-licenses-by-3-0-igo-legalcode.txt`): CC BY 3.0 IGO grants a worldwide,
royalty-free licence to "reproduce, distribute and publicly perform the Work" and "Adaptations", including
commercially, subject to attribution, and states that it does not waive the IGO's privileges and immunities.

Site level (`2026-11-30-www-un-org-en-about-us-copyright.txt`): the general un.org copyright page says "All rights
reserved ... except as provided for in the Terms and Conditions of Use". Per POLICY §Licensing rule 1,
dataset-level terms beat site-level terms, and the WPP download page grants CC BY 3.0 IGO explicitly.

## Classification

- `redistribution: allowed`: CC BY 3.0 IGO is a clear, permissive licence (POLICY §Licensing rule 3; the onboarding
  brief also lists CC BY 3.0/4.0 IGO as `allowed`). The operator's 2026-11-30 non-commercial update does not apply:
  the licence has no NC term.
- `commercial_use: yes`: CC BY permits commercial use.
- `attribution`: the publisher's suggested citation, plus a note that librarycard rows apply the January 2026 Togo
  interim update and are reformatted (typed values, a `table` column), not the original files.
- Used by: `un-world-population-prospects` only.
