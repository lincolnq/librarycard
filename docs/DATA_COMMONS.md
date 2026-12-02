# Data Commons overlap audit (2026-11-25)

How librarycard relates to Google Data Commons (DC): DC is the harmonised-indicator layer; librarycard is the
source-faithful, record-level, fine-geography, caveated layer. This audit classifies each fetchable source as
`duplicate`, `partial` or `none` relative to DC, records DC variable/place ids for joining, and lists gaps.
Re-run it when onboarding sources (see docs/ADDING_A_SOURCE.md).

> Policy note: transaction-level FEC contributions name private donors and are out of scope (POLICY §Scope 3),
> even though DC lacks them. Committee-level aggregates are fine.


Audited 2026-11-25 against the live Data Commons MCP server (`search_indicators`, `get_variable_metadata`, `get_child_observations`, `get_observations`). The catalog at `/home/user/open-data-catalog/catalog/*.yaml` was only read; no repo files were changed.

**Process caveat:** the playbooks `skill://data-commons-researcher/SKILL.md` and `skill://data-commons-child-places-researcher/SKILL.md` could not be read. This session has no MCP resource-reading tool: ToolSearch for "ReadMcpResource", "read mcp resource" and "Data Commons" surfaced none. All place and variable DCIDs below were still resolved through the search tools, never guessed. The place-search tool takes place *names* and rejects raw DCIDs as `places`. Tract and block-group DCIDs were found by child enumeration of a small county.

## Scope

- The catalog has 33 entries. 7 have `access.method: restricted` and were skipped: `census-data-api`, `congress-gov-api`, `data-commons`, `fbi-crime-data-explorer`, `hud-fair-market-rents`, `mit-election-county-president` and `mit-election-house`.
  - `data-commons` is a pointer to Data Commons itself, through its hosted MCP server at `https://api.datacommons.org/mcp`.
- All 26 non-restricted sources were assessed.

## Summary table

| source id | classification | what librarycard adds | DC variables (DCIDs) | DC finest US geography | DC latest date (vs ours) |
|---|---|---|---|---|---|
| census-acs-summary-file | partial | Margins of error (`_M` columns); every detailed table, not only curated stat vars; ACS **1-year 2025** (DC's ACS 1-yr facet stops at 2019); GEO_ID-native rows | `Median_Income_Household` (B19013_E001), `Count_Person` (B01003_E001), `Count_Person_BelowPovertyLevelInThePast12Months`, `Count_Person_EnrolledInSchool` | Census block group (`CensusACS5yrSurvey`); also ZCTA, congressional district, school district | 5-yr 2024 (2020-24); next refresh due 2026-12-11. Ours: 5-yr 2024 + 1-yr 2025 |
| census-decennial-2020-pl | partial | Block level and VTD/precinct; housing occupancy (H001) and GQ (P005) detail; area/internal-point fields | `Count_Person` (P0010001; facet `USDecennialCensus_RedistrictingRelease`) | Census block group (no blocks seen) | 2020 (same) |
| census-pep | partial | Components of change (natural change, domestic/international migration, residual, GQ) and rates; vintage-specific series | `Count_Person` (POPESTIMATE; facet `USCensusPEP_Annual_Population`); `Count_BirthEvent_LiveBirth` is CDC WONDER, not PEP | County, city (`CensusPEPSurvey`) | 2025 (same) |
| census-saipe | partial | SAIPE model-based estimates (DC poverty and income come from ACS); **school-district** poverty for ages 5-17 (Title I); single-year county estimates | ACS analogues only: `Count_Person_BelowPovertyLevelInThePast12Months`, `Median_Income_Household` | ACS: block group / school district (`geoId/sch0622710` has data) | No SAIPE facet seen. ACS 2024 vs SAIPE 2024 |
| census-cbp | duplicate | Noise and employment-size flags (`emp_nf`, `empflag`), legal form of organization (`lfo`), full NAICS depth | `WagesAnnual_Establishment` (ap; facet `CensusCountyBusinessPatterns`), `Count_Worker_NAICS*` (CBP facet); `Count_Establishment_NAICS*` is mostly BLS QCEW | County, CBSA, **ZCTA** (ZBP) | 2023 (same) |
| census-gazetteer | none | Land and water area, internal-point lat/long, GEOIDFQ crosswalk; reference geography that DC does not expose as stat vars | none found (land-area search returned only land-cover fractions) | n/a | n/a (ours 2026) |
| bls-laus | duplicate | Raw BLS series ids and footnote codes; possibly 1-2 newer months | `UnemploymentRate_Person`, `Count_Person_InLaborForce`, `Count_Person_Unemployed` (facet `BLS_LAUS`, monthly SA/NSA plus annual) | City / town (`City`, `Town`, `Village`); county | **2026-07** (LA County, NSA). Ours: monthly, current |
| bea-regional | partial | Personal income / per-capita personal income (CAINC tables, not found in DC); quarterly state series (2026:Q2); state annual 2025; full LineCode tables and (D)/(NA) notes | `Amount_EconomicActivity_GrossDomesticProduction_RealValue` (CAGDP; facet `BEAGDPv2`), `Amount_..._NAICS*_RealValue`, `USStateQuarterlyIndustryGDP_NAICS_*` | County (also City in scope) | GDP 2024 (ours: county 2024, state 2025, quarterly 2026:Q2) |
| cdc-places | partial (thin) | Confidence limits (`low_/high_confidence_limit`); denominators; lat/long | `Percent_Person_Obesity`, `Percent_Person_WithDiabetes`, `Percent_Person_WithHighBloodPressure`, `Percent_Person_Smoking`, `Percent_Person_18To64Years_ReceivedNoHealthInsurance` (facet `CDC500`, crude and age-adjusted) | **Census tract** (tract `geoId/06003010000` has data), ZCTA, city | 2023 (same) |
| cdc-svi | partial | Percentile ranks `RPL_THEMES`/`RPL_THEME1-4` and flags (`F_TOTAL`) not found; tract and ZCTA files; MOEs (`M_*`/`MP_*`) | Component estimates only, via facet `CDC_Social_Vulnerability_Index` on `Count_Person`, `UnemploymentRate_Person` (2010-2022) | County (no tract in facet scope) | 2022 (same) |
| county-health-rankings | partial | Premature death / YPLL (`v001`) not found; rankings; numerators, denominators, CIs and flags; race-specific values | DC has the inputs from other upstreams: `Percent_Person_Obesity` (v011), `Percent_Person_Smoking` (v009) via CDC PLACES; `Count_Person_NoHealthInsurance` via ACS (CHR v085 uses SAHIE) | Tract (PLACES) / block group (ACS) | 2023 / 2024 (ours: 2025 release) |
| cms-medicare-geographic-variation | none | Medicare FFS and MA counts, standardized spending per capita by service, readmissions, PQIs | none (only ACS `Count_Person_WithMedicareCoverage`, a different concept) | n/a | n/a (ours 2024) |
| lehd-lodes | partial (weak) | **Census block** workplace and residence jobs; **origin-destination flows**; age, earnings and industry segments | Only county-level QCEW/CBP analogues: `Count_Worker_NAICS*` | County | QCEW 2025-12 monthly; nothing LODES-sourced |
| noaa-nclimgrid-daily | partial | **Daily** county and state area-averaged tmax/tmin/tavg/prcp (gridded nClimGrid), current to within weeks | `Mean_Rainfall` (facet `NOAA_EPA_Observed_Historical_Weather`, monthly, to 2024-03; plus 16-day GFS forecast); CMIP6 projections `MaxTemp_Daily_Hist_*` | County / ZCTA (station-based) | Observed 2024-03 monthly (ours: daily, current) |
| eac-eavs | none | Registered voters, turnout by method, mail and provisional ballots, UOCAVA, precincts and poll workers at jurisdiction level | none (voter-registration search returned only enrollment vars) | n/a | n/a (ours 2024) |
| mit-election-president-state | none | Candidate-level vote returns | none surfaced by stat-var search ("total votes", "votes cast for president") | n/a | n/a (ours 2024) |
| mit-election-senate-state | none | Candidate-level Senate returns, specials and runoffs | none surfaced | n/a | n/a (ours 2024) |
| fec-all-candidates | none | Candidate finance records | none | n/a | n/a |
| federal-register-documents | none | Document-level regulatory records | none | n/a | n/a |
| fema-disaster-declarations | none | Declaration-level records by county and program | Related but different: `FemaNaturalHazardRiskIndex_NaturalHazardImpact*`, `FemaSocialVulnerability_NaturalHazardImpact` (National Risk Index, tract-level scores) | (NRI: tract) | n/a |
| fhfa-hpi | none | Repeat-sales HPI (state, metro, **tract**), quarterly to 2026Q3 | none (only ACS home-value bins `Count_HousingUnit_HomeValue*`) | n/a | n/a |
| unitedstates-congress-legislators | none | Legislator records and crosswalk ids (bioguide, FEC, ICPSR) | none | n/a | n/a |
| voteview-congress | none | Roll-call votes, NOMINATE scores | none | n/a | n/a |
| urban-education-data-ccd | none | NCES administrative enrollment (by grade, race and sex) and district finance (revenue and expenditure) | ACS survey analogue only: `Count_Person_EnrolledInSchool` at school district (resident enrollment, a different concept) | School district (`geoId/sch<leaid>`) | ACS 2024 (ours 2024) |
| usaspending-spending-by-geography | none | Federal obligations and outlays by state, county and district | none (closest: `Count_Establishment_FederalGovernmentOwnedEstablishment_*`) | n/a | n/a |
| usda-ers-rural-urban-codes | none | RUCC 2023 / UIC 2024 classifications | none (search returned land-cover fractions) | n/a | n/a |
| ihme-gbd-results (catalog-only, restricted) | none | GBD cause-, risk-, age- and sex-specific deaths, DALYs, YLLs, YLDs, prevalence and incidence with 95% UIs, plus subnational estimates for ~17 countries; DC has no GBD/DALY variables (checked 2026-11-30: "DALYs by cause" for Nigeria returned nothing; "deaths by cause" returned only all-cause death rate, suicide, life expectancy and SDG infant/neonatal/maternal series) | none (closest: `LifeExpectancy_Person`, `Count_Death_AsAFractionOfCount_Person`, `sdg/SH_STA_MORT.SEX--F`) | Country (`country/NGA`) | n/a (GBD 2023, 1990-2023) |
| ocha-hdx (catalog-only aggregator) | none | Discovery of ~27,600 humanitarian datasets (3W operational presence, IDP/refugee site data, IPC, food prices, CODs) at admin1/admin2/site level; DC has only national SDG disaster and refugee series (checked 2026-11-30: "internally displaced persons" for Somalia returned `sdg/VC_DSR_*` and `sdg/SM_POP_REFG_OR`) | none for IDPs/3W; national analogues `sdg/SM_POP_REFG_OR`, `sdg/VC_DSR_AFFCT` | Country (`country/SOM`) | n/a (varies by dataset) |
| dhs-program-indicators | partial | The survey's own estimates with 95% CIs and denominators; **admin1 survey-region** and background (wealth, residence, education) breakdowns; ~4,600 indicators incl. many DC lacks (malaria RDT, bednets, women's empowerment). Not mirrored (link_only). | National analogues only, from UN SDG (modelled IGME/JME): `sdg/SH_STA_STNT.AGE--Y0T4` (stunting), `sdg/SH_DYN_IMRT.AGE--Y0` (infant mortality). Join on `ISO3_CountryCode` → `country/<ISO3>` | Country (no admin1 value for e.g. Mombasa County, `wikidataId/Q1112885`, checked 2026-11-30) | Modelled annual vs ours survey-year points to 2025 |
| oecd-crs | partial | **Project-level** CRS records (donor, agency, purpose code, channel, modality, finance type, titles/descriptions, policy markers) for every donor-recipient pair; commitments as well as disbursements; current and constant USD | Recipient-level SDG aggregates derived from the CRS: `sdg/DC_TOF_HLTHL` / `sdg/DC_TOF_HLTHNT` (3.b.2 ODA to medical research and basic health), `sdg/DC_TOF_WASHL`, `sdg/DC_TOF_AGRL`, `sdg/DC_ODA_POVLG` (checked 2026-11-30, Kenya) | Country (`country/KEN`) | Annual aggregates only (ours: 2025 records, Oct 2026 release) |
| unicef-data-warehouse | partial | Survey disaggregations (wealth quintile, residence, mother's education, age), IGME/JME uncertainty bounds, source-level survey data points, **admin1/admin2** child mortality (CME_SUBNATIONAL) and survey-region WASH, UNICEF-only indicators (ECD index, FGM, violent discipline, child poverty) | Headline national SDG series only: `sdg/SH_DYN_MORT.AGE--Y0T4` (U5MR, by sex), `sdg/SH_DYN_NMRT.AGE--M0`, `sdg/SH_ACS_DTP3`, `sdg/SH_STA_STNT.AGE--Y0T4` (stunting), `sdg/SH_STA_WAST.AGE--Y0T4`; no wealth-quintile series surfaced (checked 2026-11-30, Kenya) | Country (`country/KEN`) | SDG-database vintage (ours: live UNICEF warehouse, mirrored monthly) |
| who-gho | partial (link_only) | The full GHO catalogue (~3,100 indicators: NCD risk factors, tobacco/alcohol policy, health workforce, financing, UHC, environment), Low/High uncertainty bounds, Dim1-3 disaggregations, WHO region and income-group aggregates | `LifeExpectancy_Person` (+ `_Female`/`_Male`), SDG versions of WHO series such as `sdg/SH_MED_DEN.OCCUPATION--ISCO08_221` (doctor density), `sdg/SH_ACS_DTP3` (checked 2026-11-30, Kenya) | Country | Varies by indicator (ours: live API) |
| un-world-population-prospects | partial | Projections 2024-2100 (Medium plus 12 scenarios and 80/95% prediction intervals); population by single year of age and sex and by 5-year age group for every variant; 1950-1959; UN regional, income-group and special aggregates; WPP 2024 values with the Jan 2026 Togo correction | `Count_Person`, `FertilityRate_Person_Female`, `GrowthRate_Count_Person`, `Count_BirthEvent_LiveBirth_AsFractionOf_Count_Person` (Nigeria `country/NGA`: facets from World Bank WDI, which republishes WPP estimates) | Country (`country/<ISO3>`) | WDI 2024-2025 estimates, no projections (ours: estimates 1950-2023, projections to 2100) |
| us-foreign-assistance | partial | US government's own **transaction-level** foreign aid records (ForeignAssistance.gov): obligations and disbursements by recipient, US fiscal year (1946-2026), managing/funding agency, Treasury account, implementing partner, USG and DAC sectors, activity; regional/worldwide programmes as separate recipients | Only all-donor recipient aggregates (no US-only series found): `sdg/DC_TOF_HLTHL`, `sdg/DC_TRF_TOTL`, `sdg/DC_FTA_TOTAL`, `sdg/DC_ODA_POVLG` (checked 2026-11-30, Kenya) | Country (`country/KEN`) | Annual aggregates only (ours: FY2026 partial, S3 copy of 2026-09-02) |
| nhtsa-fars | none | Record-level fatal-crash census (FARS): every fatal crash, vehicle and person 2010-2024 with location, time, road, person type (pedestrian, bicyclist, occupant), injury, age, restraint and alcohol fields, by state; plus librarycard-computed deaths by state, year and person type | none (checked 2026-12-01 for California: "pedestrian traffic fatalities" and "fatal motor vehicle crashes count FARS" returned only all-cause and ICD-10 chapter death counts and a walk-to-work commuting variable) | n/a | n/a (ours: 2023 final, 2024 Annual Report File) |
| worldbank-wgi | none | All six WGI dimensions for 216 economies, 1996-2025 (2026 update): estimate **with standard error**, the 0-100 score **with its 90% interval**, and the **number of sources**; the 2025-revision series recalculated back to 1996. DC has no WGI variables (checked 2026-12-02: "worldwide governance indicators control of corruption estimate", "rule of law estimate governance" and "political stability and absence of violence/terrorism" for Kenya, and "government effectiveness regulatory quality voice and accountability" with no place, returned only SDG 16 bribery, homicide, detention and access-to-information series) | none (closest: `sdg/IU_COR_BRIB`, `sdg/IC_FRM_BRIB` bribery prevalence) | Country (`country/KEN`) | n/a (ours: 2026 update, Sept 2026) |
| wjp-rule-of-law-index (link_only) | none | WJP overall, 8 factor and 44 sub-factor rule-of-law scores for up to 143 countries, editions 2012-2013 to 2026 (fetched on demand, not mirrored). DC has nothing from WJP (checked 2026-12-02: "World Justice Project rule of law index score" for the United States returned only SDG homicide, police-reporting and unsentenced-detainee series) | none (closest: `sdg/VC_PRS_UNSNT`, `sdg/VC_PRR_PHYV`) | Country (`country/USA`) | n/a (ours: 2026 edition, Nov 2026) |

Totals: **duplicate 2** (cbp, laus), **partial 16**, **none 17** (recounted 2026-11-30, including the global health & development sources; nhtsa-fars added 2026-12-01; worldbank-wgi and wjp-rule-of-law-index added 2026-12-02).

Added 2026-11-30 (`un-world-population-prospects`, checked with `search_indicators` and `get_observations` for Nigeria): DC's
fertility and total-population series for countries come from World Bank WDI and stop at the latest estimate year.

## Proposed `data_commons_variable` mappings (key_variables)

Only clear equivalents are listed.

| source | key_variable | data_commons_variable | note |
|---|---|---|---|
| census-acs-summary-file | B19013_E001 | `Median_Income_Household` | ACS5 facet `dc/base/CensusACS5YearSurvey` |
| census-acs-summary-file | B01003_E001 | `Count_Person` | Pick the ACS5 facet; other facets are PEP and decennial |
| census-decennial-2020-pl | P0010001 | `Count_Person` | Facet `USDecennialCensus_RedistrictingRelease` |
| census-pep | POPESTIMATE<YEAR> | `Count_Person` | Facet `USCensusPEP_Annual_Population` |
| census-cbp | ap | `WagesAnnual_Establishment` | Facet `CensusCountyBusinessPatterns` |
| census-cbp | emp (by NAICS) | `Count_Worker_NAICS<Sector>` | CBP facet exists alongside QCEW |
| bls-laus | measure = unemployment rate | `UnemploymentRate_Person` | |
| bls-laus | measure = labor force | `Count_Person_InLaborForce` | |
| bls-laus | measure = unemployment | `Count_Person_Unemployed` | |
| bea-regional | CAGDP real GDP line | `Amount_EconomicActivity_GrossDomesticProduction_RealValue` | Chained 2017 USD |
| cdc-places | measureid OBESITY | `Percent_Person_Obesity` | Crude vs age-adjusted = measurementMethod |
| cdc-places | measureid DIABETES | `Percent_Person_WithDiabetes` | |
| cdc-places | measureid BPHIGH | `Percent_Person_WithHighBloodPressure` | |
| cdc-places | measureid CSMOKING | `Percent_Person_Smoking` | |
| cdc-places | measureid ACCESS2 | `Percent_Person_18To64Years_ReceivedNoHealthInsurance` | |
| county-health-rankings | v011_rawvalue | `Percent_Person_Obesity` | Different upstream vintage; approximate |
| county-health-rankings | v009_rawvalue | `Percent_Person_Smoking` | Approximate |
| census-saipe | SAEPOVALL_PT | `Count_Person_BelowPovertyLevelInThePast12Months` | Concept match only (ACS, not SAIPE) |
| census-saipe | SAEMHI_PT | `Median_Income_Household` | Concept match only (ACS) |

## US place-DCID conventions (probe evidence)

| level | DCID pattern | probe evidence |
|---|---|---|
| State | `geoId/<2-digit state FIPS>` | "California" → `geoId/06`; Rhode Island `geoId/44`, Wyoming `geoId/56`, Delaware `geoId/10` |
| County | `geoId/<5-digit state+county FIPS>` | "Los Angeles County" → `geoId/06037`; "Alpine County" → `geoId/06003` |
| Census tract | `geoId/<11-digit>` | Child tract of `geoId/06003` → `geoId/06003010000` ("Census Tract 100, Alpine County") |
| Block group | `geoId/<12-digit>` | `geoId/060030100001`, `geoId/060030100002` |
| Place / city | `geoId/<7-digit state+place FIPS>` | "Los Angeles, California" → `geoId/0644000` (type City) |
| Congressional district | `geoId/<2-digit state><2-digit district>`, at-large = `00` | RI children → `geoId/4401`, `geoId/4402`; Wyoming → `geoId/5600` |
| ZCTA | `zip/<5-digit>` | "90012" → `zip/90012` (type CensusZipCodeTabulationArea) |
| School district | `geoId/sch<7-digit NCES LEA id>` | "Los Angeles Unified" → `geoId/sch0622710`, the same as the CCD `leaid` 0622710 |

Notes:
- **Congressional district DCIDs do not encode the Congress number.** `geoId/4401` is reused across redistricting.
  - The display names still read "(113th Congress)", for example "Congressional District 1 (113th Congress), Rhode Island", but the 2024 ACS values are attached to the same id.
  - So a district DCID does not tell you which boundary vintage applies. Join on `state FIPS + district` and treat the boundaries as the current ones.
- Free-text name resolution can misfire. "California's 12th congressional district" resolved to `wikidataId/Q1002264`, not a `geoId/06xx`. "Census tract 2071 Los Angeles County" failed outright.
  - Resolve districts and tracts by child enumeration (`get_child_observations` with child type `CongressionalDistrict` or `CensusTract`) from a state or county.
- The mapping from catalog GEOIDs is mechanical: Census `GEOID` → `geoId/<GEOID>`, ZCTA → `zip/<ZCTA5>`, NCES `leaid` → `geoId/sch<leaid>`.
  - Exception: a congressional-district GEOID (state+CD, 4 digits) matches directly, but check the boundary vintage.

## Where librarycard adds the most value (ranked)

1. **Election administration and returns** (`eac-eavs`, `mit-election-*`, plus the restricted county and house MIT files). No vote, registration or turnout stat vars surfaced in DC at all.
2. **Political and legislative record data** (`voteview-congress`, `unitedstates-congress-legislators`, `fec-all-candidates`, `federal-register-documents`). These are record-level data with no DC equivalent, and the core of a civic catalog.
3. **Fine-grain and flow data** (`lehd-lodes`). Block-level jobs and origin-destination flows. DC stops at county QCEW totals.
4. **Administrative spending and program data** (`usaspending-spending-by-geography`, `cms-medicare-geographic-variation`, `urban-education-data-ccd` finance and enrollment, `fema-disaster-declarations`). None has a DC equivalent.
5. **Housing prices and fresh, high-frequency series** (`fhfa-hpi`, tract HPI to 2026Q3; `noaa-nclimgrid-daily`, daily and current where DC's observed weather stops at 2024-03; `bea-regional`, quarterly 2026:Q2 and personal income).
6. **Uncertainty and full-table depth for Census products** (`census-acs-summary-file` MOEs and ACS 1-yr 2025; `census-decennial-2020-pl` blocks and VTDs; `cdc-svi` ranks; `county-health-rankings` YPLL, ranks and CIs; `census-saipe` school-district Title I estimates).
7. **Low added value**: `census-cbp` and `bls-laus` are effectively duplicated in DC. `cdc-places` differs only by its confidence intervals. For headline values, these could defer to DC.

## Onboarding priorities to complement Data Commons

- **Election results below state level**: precinct, county and district returns (for example, open versions of the restricted MIT county and house files, and state SOS certified results), plus redistricting crosswalks that tie district ids to a specific Congress. DC's district DCIDs carry no vintage.
- **Campaign finance at transaction level** (FEC individual contributions and independent expenditures) and lobbying disclosures (LDA).
- **Federal and administrative program records**: Medicaid/CHIP enrollment, SNAP by county, HUD (open alternatives to the restricted FMR entry), IRS SOI county/ZIP income and migration flows, and Education finance.
- **Fine-geography, high-frequency economic data**: QCEW county files direct (DC is about a quarter behind), and Census building permits.
- **Public safety and justice**: an open path to FBI data (the current entry is restricted), and court and incarceration data.
- **Boundary and crosswalk assets** (gazetteer-like): tract↔ZCTA↔CD↔county relationship files, so librarycard data can be joined with DC DCIDs. These would feed the proposed `data_commons_variable` / place-id mapping work.
- **De-prioritise** new sources that only re-serve ACS, PEP, LAUS, CBP or PLACES headline values. Instead, link those key_variables to their DC variable DCIDs.
