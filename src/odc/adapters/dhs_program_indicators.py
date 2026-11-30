"""The DHS Program Indicator Data API (STATcompiler data). Catalog: catalog/dhs-program-indicators.yaml

Endpoints (keyless; an optional API key only raises the page size, and this repo never uses one):
* ``https://api.dhsprogram.com/rest/dhs/data`` - indicator values. Query parameters used: countryIds, indicatorIds,
  surveyIds, surveyYearStart, surveyYearEnd, breakdown (national|subnational|background|all), characteristicCategory,
  tagIds, page, perpage (max 1000 without a key), f=json. The API demands at least one of countryIds, indicatorIds,
  surveyIds (otherwise HTTP 400 with an HTML page).
  Response: ``{"TotalPages", "Data": [...], "RecordsReturned", "Page", "RecordCount"}``. Unknown codes return
  RecordCount 0 (no error).
* ``https://api.dhsprogram.com/rest/dhs/countries`` - country list, used to resolve ISO3 codes and names to DHS
  country codes (DHS codes are *not* ISO2: Niger is NI, Nigeria NG, Namibia NM, Burundi BU ...).

License: link_only (terms are a citation request only; contractor-produced, POLICY rule 9(d)). Never cached or
mirrored; ``cache_allowed`` is False for this source, and pages are fetched with plain ``http.get_json``.

Rows keep the publisher's field names. Empty strings (the API's "no value", e.g. CILow/CIHigh, denominators,
RegionId, LevelRank) become null. One column is added: ``ISO3_CountryCode`` (from the countries endpoint) for joins.
Large unfiltered requests are slow (~10 s per 1000-row page), so fetch pages only until ``limit`` is reached.
"""

from __future__ import annotations

from .. import http
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

API = "https://api.dhsprogram.com/rest/dhs"
DATA_URL = f"{API}/data"
COUNTRIES_URL = f"{API}/countries"
PAGE_SIZE = 1000  # maximum for anonymous users
BREAKDOWNS = ["national", "subnational", "background", "all"]
EXPECTED = ["Indicator", "Value", "DHS_CountryCode", "SurveyId", "SurveyYear", "IndicatorId",
            "CharacteristicCategory", "CharacteristicLabel", "IsPreferred"]

_countries: list[dict] | None = None


def _country_list() -> list[dict]:
    """The DHS country list (92 rows). Kept in memory for the process only; it is metadata, not data."""
    global _countries
    if _countries is None:
        d = http.get_json(COUNTRIES_URL, params={"f": "json", "perpage": 1000})
        data = d.get("Data") if isinstance(d, dict) else None
        require(isinstance(data, list) and data and "DHS_CountryCode" in data[0],
                f"unexpected countries response from {COUNTRIES_URL}")
        _countries = data
    return _countries


def resolve_country(value: str, countries: list[dict]) -> str:
    """DHS 2-letter code, ISO3 code or English country name -> DHS country code."""
    v = value.strip()
    up = v.upper()
    if len(v) == 2:
        for c in countries:
            if c["DHS_CountryCode"].upper() == up:
                return c["DHS_CountryCode"]
        iso = [c["DHS_CountryCode"] for c in countries if (c.get("ISO2_CountryCode") or "").upper() == up]
        hint = f" (ISO2 {up} is DHS code {iso[0]})" if iso else ""
        raise FilterError(f"unknown DHS country code {v!r}{hint}. Two-letter values are DHS codes, which differ from "
                          "ISO2 for some countries (India=IA, Niger=NI, Namibia=NM); you can also pass ISO3 or the name.")
    for c in countries:
        if (c.get("ISO3_CountryCode") or "").upper() == up or c["CountryName"].strip().lower() == v.lower():
            return c["DHS_CountryCode"]
    raise FilterError(f"unknown country {v!r}; pass a DHS country code (e.g. 'KE'), an ISO3 code ('KEN') or the "
                      f"country name as DHS spells it. List: {COUNTRIES_URL}")


class DhsProgramIndicators(SourceAdapter):
    source_id = "dhs-program-indicators"
    version = "1.0.0"
    usage = ("One row per indicator value: survey x indicator x characteristic (national total, a subnational "
             "region, or a background group such as wealth quintile), with 95% CIs where published. Filter by country "
             "and indicator_id (find ids at https://api.dhsprogram.com/rest/dhs/indicators?f=html). Set "
             "breakdown='subnational' for admin1 regions or 'background' for urban/rural, wealth, education. "
             "Gotcha: several rows can share a survey+indicator+characteristic (e.g. mortality for 5- and 10-year "
             "periods, ByVariableLabel); keep IsPreferred=1 for the headline value.")
    filters = [
        FilterSpec("country", "string_list", "DHS country code(s), ISO3 code(s) or country names. Two-letter values are "
                   "DHS codes, which differ from ISO2 for 15 countries (India=IA, Niger=NI, Nicaragua=NC, Madagascar=MD, "
                   "Moldova=MB, Namibia=NM, Burundi=BU, Liberia=LB, ...); pass ISO3 ('IND') if unsure. At least one of "
                   "country, indicator_id, survey_id is required.", example="KE"),
        FilterSpec("indicator_id", "string_list", "DHS indicator id(s), e.g. CM_ECMR_C_U5M (under-5 mortality), "
                   "CN_NUTS_C_HA2 (stunting), CH_VACC_C_BAS (basic vaccination), FP_CUSA_W_MOD (modern contraception), "
                   "ML_PMAL_C_RDT (malaria RDT prevalence).", example="CM_ECMR_C_U5M"),
        FilterSpec("survey_id", "string_list", "DHS survey id(s), e.g. KE2022DHS, NG2021MIS.", example="KE2022DHS"),
        FilterSpec("survey_year_start", "integer", "Earliest survey year (inclusive).", example=2010),
        FilterSpec("survey_year_end", "integer", "Latest survey year (inclusive).", example=2024),
        FilterSpec("breakdown", "string", "national (default) | subnational (admin1 regions) | background "
                   "(urban/rural, education, wealth, age...) | all.", enum=BREAKDOWNS, default="national"),
        FilterSpec("characteristic_category", "string", "Exact characteristic category, case-insensitive, e.g. "
                   "'Wealth quintile', 'Residence', 'Region', 'Education'. Use with breakdown background/all.",
                   example="Wealth quintile"),
        FilterSpec("tag_id", "integer", "Indicator tag id, e.g. 32 Immunization, 75 Child Mortality Rates, 14 "
                   "Anthropometry, 79 Select Malaria Indicators (list: https://api.dhsprogram.com/rest/dhs/tags?f=html).",
                   example=32),
    ]
    contract = [
        ContractCase(
            name="kenya_under5_mortality_national_history",
            filters={"country": "KE", "indicator_id": "CM_ECMR_C_U5M", "survey_year_end": 2014},
            min_rows=6,
            required_columns=EXPECTED + ["CILow", "CIHigh", "ByVariableLabel", "ISO3_CountryCode"],
            checks=[Check("Value", numeric=True, min=20, max=250), Check("DHS_CountryCode", one_of=["KE"]),
                    Check("ISO3_CountryCode", one_of=["KEN"]), Check("SurveyId", regex=r"KE(19|20)\d\d[A-Z]{2,4}"),
                    Check("IndicatorId", one_of=["CM_ECMR_C_U5M"])],
            limit=100,
        ),
        ContractCase(
            name="kenya_2022_stunting_subnational",
            filters={"survey_id": "KE2022DHS", "indicator_id": "CN_NUTS_C_HA2", "breakdown": "subnational"},
            min_rows=45,
            required_columns=EXPECTED + ["RegionId", "LevelRank"],
            checks=[Check("Value", numeric=True, min=0, max=100), Check("CharacteristicCategory", one_of=["Region"]),
                    Check("RegionId", regex=r"KEDHS2022\d+")],
            limit=200,
        ),
        ContractCase(
            name="nigeria_2018_vaccination_by_wealth_iso3",
            filters={"country": "NGA", "survey_id": "NG2018DHS", "indicator_id": "CH_VACC_C_BAS",
                     "breakdown": "background", "characteristic_category": "Wealth quintile"},
            min_rows=5, max_rows=5,
            required_columns=EXPECTED,
            checks=[Check("Value", numeric=True, min=0, max=100),
                    Check("CharacteristicLabel", one_of=["Lowest", "Second", "Middle", "Fourth", "Highest"])],
            limit=20,
            custom=lambda rows: _check_gradient(rows),
        ),
    ]

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        if not any(k in f for k in ("country", "indicator_id", "survey_id")):
            raise FilterError("pass at least one of country, indicator_id or survey_id (the DHS API requires it), "
                              "e.g. {'country': 'KE', 'indicator_id': 'CM_ECMR_C_U5M'}")
        countries = _country_list()
        iso3 = {c["DHS_CountryCode"]: c.get("ISO3_CountryCode") or None for c in countries}
        params: dict = {"f": "json", "breakdown": f.get("breakdown", "national")}
        if "country" in f:
            params["countryIds"] = ",".join(resolve_country(c, countries) for c in f["country"])
        if "indicator_id" in f:
            params["indicatorIds"] = ",".join(s.strip().upper() for s in f["indicator_id"])
        if "survey_id" in f:
            params["surveyIds"] = ",".join(s.strip().upper() for s in f["survey_id"])
        if "survey_year_start" in f:
            params["surveyYearStart"] = f["survey_year_start"]
        if "survey_year_end" in f:
            params["surveyYearEnd"] = f["survey_year_end"]
        if "characteristic_category" in f:
            params["characteristicCategory"] = f["characteristic_category"]
        if "tag_id" in f:
            params["tagIds"] = f["tag_id"]

        rows: list[dict] = []
        urls: list[str] = []
        total = None
        page = 1
        perpage = max(1, min(PAGE_SIZE, limit))
        while True:
            p = dict(params, page=page, perpage=perpage)
            r = http.request("GET", DATA_URL, params=p, timeout=120)
            urls.append(str(r.request.url))
            try:
                d = r.json()
            except ValueError:
                raise http.SourceError(f"expected JSON from {r.request.url}, got: {r.text[:200]}", kind="parse",
                                       url=str(r.request.url)) from None
            require(isinstance(d, dict) and isinstance(d.get("Data"), list) and "RecordCount" in d,
                    f"unexpected response shape from {r.request.url}: keys {list(d)[:8] if isinstance(d, dict) else type(d)}")
            total = int(d["RecordCount"])
            data = d["Data"]
            if data:
                missing = [c for c in EXPECTED if c not in data[0]]
                require(not missing, f"DHS API rows lack expected fields {missing}")
            for rec in data:
                row = {k: (None if v == "" else v) for k, v in rec.items()}
                row["ISO3_CountryCode"] = iso3.get(rec.get("DHS_CountryCode"))
                rows.append(row)
            if len(rows) >= limit or not data or page >= int(d.get("TotalPages") or 0):
                break
            page += 1
        notes = ["Empty strings from the API (no CI, no denominator, national rows' RegionId) are returned as null.",
                 "Several rows can share survey+indicator+characteristic (different reference periods, ByVariableLabel); "
                 "IsPreferred=1 marks the headline value."]
        if total == 0:
            notes.append("No rows matched. Check codes: DHS country codes differ from ISO2 for some countries; "
                         "indicator ids are listed at https://api.dhsprogram.com/rest/dhs/indicators?f=html.")
        return FetchResult(rows[:limit], urls, notes=notes, total_available=total,
                           metadata={"fields_doc": f"{DATA_URL}/fields",
                                     "indicator_list": f"{API}/indicators?f=html"})


def _check_gradient(rows: list[dict]) -> None:
    v = {r["CharacteristicLabel"]: float(r["Value"]) for r in rows}
    # Basic vaccination coverage in Nigeria 2018 rises steeply with wealth (published: 14.5% lowest, 58.9% highest).
    assert v and v["Highest"] > v["Lowest"] + 20, f"expected a strong wealth gradient, got {v}"


ADAPTER = DhsProgramIndicators()
