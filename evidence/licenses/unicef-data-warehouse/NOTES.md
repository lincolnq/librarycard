# License evidence: unicef-data-warehouse

## Snapshots
- `2026-11-30-data-unicef-org-terms-of-use-unavailable.txt` — https://data.unicef.org/terms-of-use/ — FETCH FAILED 2026-11-30T21:08:38+00:00: HTTP 403 from https://data.unicef.org/terms-of-use/: <!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"><meta htt
- `2026-11-30-hdx-package-show-unicef-im-dtp3.txt` — https://data.humdata.org/api/3/action/package_show?id=unicef-im-dtp3 — retrieved 2026-11-30T21:08:38+00:00 — sha256 ac8363a519bb9860…
- `2026-11-30-www-unicef-org-legal.txt` — https://www.unicef.org/legal — retrieved 2026-11-30T21:08:39+00:00 — sha256 a3716b8848ed750e…
- `2026-11-30-hdx-package-show-unicef-cme-pnd.txt` — https://data.humdata.org/api/3/action/package_show?id=unicef-cme-pnd — retrieved 2026-11-30T21:08:50+00:00 — sha256 b9f249742625bf07…
- `2026-11-30-hdx-unicef-data-org-licenses.txt` — https://data.humdata.org/api/3/action/package_search?fq=organization:unicef-data&rows=1000&fl=name,license_id — retrieved 2026-11-30T21:08:50+00:00 — sha256 7b04b85dde594cc0…

- Search-result excerpt (2026-11-30, web search; the page itself is behind the same Cloudflare challenge): UNICEF Data
  blog post "UNICEF indicators on the state of children and women now 100 percent open data compliant"
  (https://data.unicef.org/data-for-action/unicef-indicators-on-the-state-of-children-and-women-now-100-percent-open-data-compliant/),
  summarised as: in June 2021 UNICEF attached the CC BY 3.0 IGO licence to its indicators on children and women as the
  last step of making them open data. Not saved as a snapshot (no fetchable page); recorded here as corroboration only.
- `2026-12-15-data-unicef-org-terms-of-use-unavailable.txt` — https://data.unicef.org/terms-of-use/ — FETCH FAILED 2026-12-15T14:08:07+00:00: HTTP 403 from https://data.unicef.org/terms-of-use/: <!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"><meta htt
- `2026-12-15-www-unicef-org-legal.txt` — https://www.unicef.org/legal — retrieved 2026-12-15T14:08:08+00:00 — sha256 be58adec31c95e0a…
- `2026-12-15-hdx-package-show-unicef-cme-pnd.txt` — https://data.humdata.org/api/3/action/package_show?id=unicef-cme-pnd — retrieved 2026-12-15T14:08:09+00:00 — sha256 83de51e40e7bebeb…
- `2026-12-15-hdx-package-show-unicef-im-dtp3.txt` — https://data.humdata.org/api/3/action/package_show?id=unicef-im-dtp3 — retrieved 2026-12-15T14:08:38+00:00 — sha256 186c556c842e1797…
- 2026-12-15 re-check (dataflow-list change signal, issue #32): both HDX records still carry the same licence fields
  (`cc-by-igo` / "CC BY 3.0 IGO"); www.unicef.org/legal page text is identical to 2026-11-30; data.unicef.org/terms-of-use
  is still behind the Cloudflare challenge (not worked around). Classification unchanged. The HDX licence-list search
  was not re-run.

## Operative terms
- `2026-11-30-data-unicef-org-terms-of-use-unavailable.txt`: data.unicef.org (including /terms-of-use/ and the data
  explorer) answers scripts with a Cloudflare "Just a moment..." JavaScript challenge (HTTP 403, `cf-mitigated:
  challenge`). This is publisher-side bot protection, not our network allowlist. Per POLICY we did not try to get around it.
  The SDMX API host sdmx.data.unicef.org is not challenged and is the documented machine endpoint.
- `2026-11-30-hdx-package-show-unicef-im-dtp3.txt` (dataset record published by the organisation "UNICEF Data and
  Analytics (HQ)", package_creator "unicefdata", on HDX): `"license_id": "cc-by-igo"`, `"license_title": "Creative
  Commons Attribution for Intergovernmental Organisations (CC BY-IGO)"`, `"license_url":
  "http://creativecommons.org/licenses/by/3.0/igo/legalcode"`. Its resources are exactly our endpoint:
  `https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,IMMUNISATION,1.0/.IM_DTP3..?format=csv`.
- `2026-11-30-hdx-package-show-unicef-cme-pnd.txt`: same organisation, `"license_id": "CC BY 3.0 IGO"`, resource
  `https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,CME,1.0/.CME_PND.?format=csv`. Its dataset_source says
  "The indicator data draw on inter-agency estimates and nationally representative household surveys such as Multiple
  Indicator Cluster Surveys (MICS) and Demographic and Health Surveys (DHS). In addition, data from administrative sources
  and other United Nations organizations have been used."
- `2026-11-30-hdx-unicef-data-org-licenses.txt`: all 358 datasets of that organisation carry CC BY licences ("CC BY 3.0
  IGO" 301, "cc-by-igo" 49, "cc-by" 8). They cover the indicator families ws (WASH), hva (HIV), nt (nutrition), mnch, cme,
  pv (poverty), pt (protection), ed (education), im (immunisation), dm, mg, econ, gn (gender), spp (social protection),
  ecd, fd (functional difficulty), wt.
- `2026-11-30-www-unicef-org-legal.txt` (site-level, www.unicef.org): "UNICEF reserves all copyrights on material on its
  Web pages, including photographs and graphic designs ... The use of UNICEF Internet material for any purpose ... is
  prohibited unless prior written permission is obtained." This is about www.unicef.org web content and publications.
  Per POLICY §Licensing rule 1, the dataset-level statement wins.

## Classification
- redistribution: **allowed**. The dataset-level licence, published by UNICEF's own data account (POLICY §Licensing
  rule 8: "from the publisher's own account"), is CC BY 3.0 IGO. Those records point at the same SDMX queries this
  adapter makes. CC BY 3.0 IGO is `allowed` (POLICY rule 3, and the onboarding brief: "CC BY 3.0/4.0 IGO is allowed").
  The blocked terms-of-use page does not make the terms unclear: the dataset-level statement is explicit, and it is
  corroborated by UNICEF's own 2021 announcement.
- commercial_use: **yes**. CC BY permits commercial use with attribution.
- attribution: "UNICEF Data Warehouse, data.unicef.org ... Licence: CC BY 3.0 IGO". We also ask users to cite each
  value's DATA_SOURCE.
- Third-party content (precaution, by analogy with rule 6): the warehouse also relays other agencies' databases. We
  serve and mirror only dataflows that are UNICEF's own or that UNICEF co-leads (UN IGME, WUENIC, JMP, JME, MICS-based
  indicators, UNAIDS-UNICEF-WHO HIV estimates for children). For those families UNICEF itself publishes CC BY 3.0 IGO
  records on HDX. We exclude these relays: CAUSE_OF_DEATH (WHO Global Health Estimates, under WHO's own terms),
  EDUCATION_UIS_SDG (UNESCO UIS), DM/DM_PROJECTIONS (UN WPP), MG/MG_FLOW (UN DESA/UNHCR) and ECONOMIC (World Bank/IMF).
  The list is in DATAFLOWS in src/odc/adapters/unicef_data_warehouse.py.
- Re-check: when data.unicef.org/terms-of-use becomes fetchable, snapshot it. If it contradicts CC BY 3.0 IGO,
  reclassify.
