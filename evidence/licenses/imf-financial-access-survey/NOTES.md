# License evidence: imf-financial-access-survey

## Snapshots
- `2026-12-08-www-imf-org-en-about-copyright-and-terms.txt` — https://www.imf.org/en/about/copyright-and-terms — retrieved 2026-12-08T22:03:29+00:00 — sha256 c1d932fb11f68f22…
- `2026-12-08-data-imf-org-en-datasets-imf-sta-fas.txt` — https://data.imf.org/en/datasets/IMF.STA:FAS — retrieved 2026-12-08T22:03:29+00:00 — sha256 8c99ebd621fc52c9…
- `2026-12-29-www-imf-org-en-about-copyright-and-terms.txt` — https://www.imf.org/en/about/copyright-and-terms — retrieved 2026-12-29T14:07:40+00:00 — sha256 c1d932fb11f68f22…
- `2026-12-29-data-imf-org-en-datasets-imf-sta-fas.txt` — https://data.imf.org/en/datasets/IMF.STA:FAS — retrieved 2026-12-29T14:07:40+00:00 — sha256 60386591fd49ad8e…
- 2026-12-29 re-check (2026 annual release, issue #45): the Copyright and Usage page is byte-identical to 2026-12-08
  (same sha256); the dataset page differs only in the annual-report link and a press-release item. Classification
  unchanged (`link_only`).

## Operative terms

All quotes are from `2026-12-08-www-imf-org-en-about-copyright-and-terms.txt` (IMF "Copyright and Usage"), section
"Special Terms for Statistical Data ("Data")". The Financial Access Survey is statistical data published on
data.imf.org with the IMF as publisher (the API's PUBLISHER attribute is `IMF`, ACCESS_SHARING_LEVEL `PUBLIC_OPEN`), so
these special terms apply: "Most statistical data available on www.IMF.org, www.data.IMF.org, or the iData Portal that
explicitly identify the International Monetary Fund as the source."

- Grant: "Users may download, extract, copy, create derivative works, publish, distribute, and use Data obtained from
  IMF Sites subject to these conditions:"
- Attribution: "Distributed or reproduced Data must appear accurately with attribution to the IMF as the source, e.g.
  "Source: International Monetary Fund, Database Name, <<link to the dataset>>.""
- Integrity: "If material transformation occurs, it must be stated explicitly along with the required source citation."
- Downstream users: "Users who make IMF Data available to other Users through any type of distribution or download
  environment agree to take reasonable efforts to communicate and promote compliance by their users with these terms."
- Commercial: "If IMF Data is sold by Users as a standalone product, sellers must inform purchasers that the Data is
  available free of charge from the IMF." and "For any potential commercial reuse of IMF Data, email copyright@imf.org
  to request permission."
- General terms that still apply ("Except as stated in the Section on Data Usage, all other terms set forth in the
  general terms and conditions continue to apply to use of IMF Data"): "The IMF prohibits bulk download of information
  by automated technology without explicit permission and reserves the right to terminate access to its Sites or
  Content." and "The IMF does not permit use of its Content or Sites for the training of large language models (LLMs)
  without explicit permission."

The dataset page (`2026-12-08-data-imf-org-en-datasets-imf-sta-fas.txt`) carries no dataset-level licence; the API's
LICENSE attribute is empty for FAS rows. Site-level terms therefore govern.

## Classification

- `redistribution: link_only`. The data terms do grant copying and distribution with attribution, but POLICY
  §Licensing rule 7 says conditions on downstream users force `link_only`, and these terms have one ("agree to take
  reasonable efforts to communicate and promote compliance by their users"). Two more points push the same way and are
  not resolved in the permissive direction (rule 3): building a mirror would mean an automated download of the whole
  dataflow, which the general terms prohibit "without explicit permission"; and commercial reuse needs the IMF's
  permission, which is not a plain non-commercial licence under rule 10.
- `commercial_use: unclear`. Selling the data is contemplated ("If IMF Data is sold ..."), yet "any potential
  commercial reuse" requires asking the IMF first.
- Adapter behaviour that follows from the terms: nothing is cached or mirrored; every request must name a country or
  an indicator (at most 30 countries), so the adapter never bulk-downloads the dataflow; it uses the IMF's own public,
  keyless SDMX API, which exists for programmatic access. The terms are repeated in the first caveat and in every
  fetch's notes (attribution, state transformations, pass the terms on, ask before commercial reuse, no LLM training).
- `attribution`: the IMF's own form ("Source: International Monetary Fund, Financial Access Survey (FAS), <link>"),
  plus a statement of what librarycard changed (rows without a value omitted, columns renamed).
- To upgrade to `allowed`: written permission from the IMF (copyright@imf.org) for automated retrieval and
  redistribution. That is an operator decision.
- Used by: `imf-financial-access-survey` only.
