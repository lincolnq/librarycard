"""IMF Financial Access Survey (FAS): supply-side access to and use of financial services, incl. mobile money.
Catalog: catalog/imf-financial-access-survey.yaml

API used (IMF Data SDMX 2.1 REST API, keyless; checked 2026-12-08):
  https://api.imf.org/external/sdmx/2.1/data/IMF.STA,FAS/<key>?startPeriod=YYYY&endPeriod=YYYY
  with header  Accept: application/vnd.sdmx.data+csv;version=1.0.0   (the `format` query parameter is ignored)
  <key> = COUNTRY.INDICATOR.SECTOR.COUNTERPARTY_SECTOR.SEX.TYPE_OF_TRANSFORMATION.FREQUENCY, `+` joins values and an
  empty slot means all, e.g. `KEN+UGA.FA67+FA63.....`.
The CSV has one row per observation plus rows that carry only series attributes (no TIME_PERIOD); the adapter drops
the latter and observations with no value (STATUS 'NA' = not available / not reported). OBS_VALUE is in full units
(Kenya FA65 2022 = 7,908,830,000,000 KES); SCALE is the publisher's display scale and is returned as `display_scale`
only so that nobody multiplies by it. An unknown country or indicator code returns 200 with a header only.

IMF's terms forbid automated bulk download without permission, so the adapter never requests the whole dataflow:
a query must name at least one country or indicator (or topic). license.redistribution is link_only: nothing is
cached or mirrored.
"""

from __future__ import annotations

import csv
import io
import re

from .. import http
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

BASE = "https://api.imf.org/external/sdmx/2.1/data/IMF.STA,FAS"
ACCEPT = "application/vnd.sdmx.data+csv;version=1.0.0"
FIRST_YEAR = 2004
MAX_COUNTRIES = 30
# FAS mobile money series (codelist CL_FAS_INDICATOR). FA57's NUM series is mislabelled "Geographical Outreach" in
# the publisher's SERIES_NAME; indicator_name uses these codelist names instead.
MOBILE_MONEY = {
    "FA67": "Registered mobile money accounts",
    "FA63": "Active mobile money accounts",
    "FA57": "Registered mobile money agent outlets",
    "FA5": "Active mobile money agent outlets",
    "FA66": "Mobile money transactions (during the reference year)",
    "FA65": "Value of mobile money transactions (during the reference year)",
    "FA64": "Outstanding balances on active mobile money accounts",
    "FA1": "Average number of mobile money transactions per active mobile money account",
}
TRANSFORMATIONS = {
    "NUM": "number", "XDC": "domestic currency (full units)", "POGDP": "percent of GDP",
    "PTADLT_NUM": "per 1,000 adults", "PHTADLT_NUM": "per 100,000 adults", "PTKM2_NUM": "per 1,000 square km",
    "PONFC": "percent of non-financial corporations",
}
REQUIRED = ["COUNTRY", "INDICATOR", "SECTOR", "COUNTERPARTY_SECTOR", "SEX", "TYPE_OF_TRANSFORMATION", "TIME_PERIOD",
            "OBS_VALUE", "SERIES_NAME"]
COLUMNS = ["country_code", "indicator", "indicator_name", "sector", "counterparty_sector", "sex", "transformation",
           "year", "value", "unit", "display_scale", "series_name"]


def data_url(countries: list[str], indicators: list[str], transformations: list[str]) -> str:
    return f"{BASE}/{'+'.join(countries)}.{'+'.join(indicators)}....{'+'.join(transformations)}."


def parse_csv(text: str, url: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    require(reader.fieldnames is not None and set(REQUIRED) <= set(reader.fieldnames),
            f"{url}: unexpected SDMX-CSV header {reader.fieldnames and reader.fieldnames[:12]}")
    out = []
    for r in reader:
        period, raw = (r["TIME_PERIOD"] or "").strip(), (r["OBS_VALUE"] or "").strip()
        if not period or not raw:
            continue  # series-attribute rows and not-available observations
        require(re.fullmatch(r"\d{4}", period) is not None, f"{url}: non-annual TIME_PERIOD {period!r}")
        try:
            num = float(raw)
        except ValueError:
            raise http.SourceError(f"{url}: non-numeric OBS_VALUE {raw!r}", kind="parse") from None
        code = r["INDICATOR"].strip()
        series = " ".join((r["SERIES_NAME"] or "").split())
        scale = (r.get("SCALE") or "").strip()
        out.append({
            "country_code": r["COUNTRY"].strip(), "indicator": code,
            "indicator_name": MOBILE_MONEY.get(code) or series.split(",")[0] or None,
            "sector": r["SECTOR"].strip(), "counterparty_sector": r["COUNTERPARTY_SECTOR"].strip(),
            "sex": r["SEX"].strip(), "transformation": r["TYPE_OF_TRANSFORMATION"].strip(),
            "year": int(period), "value": int(num) if num.is_integer() and "." not in raw and "e" not in raw.lower() else num,
            "unit": (r.get("UNIT") or "").strip() or None,
            "display_scale": int(scale) if scale.lstrip("-").isdigit() else None,
            "series_name": series or None})
    out.sort(key=lambda x: (x["country_code"], x["indicator"], x["sector"], x["counterparty_sector"], x["sex"],
                            x["transformation"], x["year"]))
    return out


class ImfFinancialAccessSurvey(SourceAdapter):
    source_id = "imf-financial-access-survey"
    version = "1.0.0"
    usage = ("One row per country x series x year (annual, 2004 onward) as reported to the IMF by central banks and "
             "regulators. Give country (ISO3) and/or indicator; topic='mobile_money' selects the eight mobile money "
             "series (FA67 registered and FA63 active accounts, FA57/FA5 agent outlets, FA66 number and FA65 value of "
             "transactions, FA64 balances, FA1 transactions per active account). Each series comes in several "
             "`transformation`s: NUM (count), XDC (domestic currency, full units), POGDP (% of GDP), PTADLT_NUM (per "
             "1,000 adults), PHTADLT_NUM (per 100,000 adults), PTKM2_NUM (per 1,000 km2); filter on it to avoid mixing "
             "units. Accounts are counted, not people: one person can hold several.")
    filters = [
        FilterSpec("country", "string_list", f"ISO3 country codes, at most {MAX_COUNTRIES} (e.g. 'KEN'). Required "
                   "unless indicator or topic is given.", example=["KEN", "UGA"]),
        FilterSpec("indicator", "string_list", "FAS indicator codes, e.g. FA67 (registered mobile money accounts), "
                   "FA18 (ATMs), FA29 (depositors). Required unless country is given.", example=["FA67"]),
        FilterSpec("topic", "string", "Shortcut for a set of indicators: mobile_money = " + ", ".join(MOBILE_MONEY) + ".",
                   enum=["mobile_money"], example="mobile_money"),
        FilterSpec("transformation", "string_list", "Unit/normalisation: " + "; ".join(f"{k} = {v}" for k, v in TRANSFORMATIONS.items()) + ".",
                   enum=list(TRANSFORMATIONS), example=["NUM"]),
        FilterSpec("year", "integer", f"Single reference year ({FIRST_YEAR} or later).", example=2023),
        FilterSpec("start_year", "integer", "First year to return."),
        FilterSpec("end_year", "integer", "Last year to return."),
    ]
    contract = [
        ContractCase(
            name="kenya_registered_mobile_money_accounts",
            filters={"country": ["KEN"], "indicator": ["FA67"], "transformation": ["NUM"], "start_year": 2007, "end_year": 2015},
            min_rows=9, max_rows=9,
            required_columns=COLUMNS,
            checks=[Check("value", numeric=True, min=1_000_000, max=60_000_000), Check("country_code", one_of=["KEN"]),
                    Check("indicator", one_of=["FA67"]), Check("transformation", one_of=["NUM"]),
                    Check("year", numeric=True, min=2007, max=2015)],
            limit=20,
            custom=lambda rows: _check_kenya(rows),
        ),
        ContractCase(
            name="east_africa_mobile_money_topic_2020",
            filters={"country": ["KEN", "UGA", "TZA"], "topic": "mobile_money", "year": 2020},
            min_rows=20,
            required_columns=["country_code", "indicator", "indicator_name", "transformation", "value"],
            checks=[Check("indicator", one_of=list(MOBILE_MONEY)), Check("country_code", one_of=["KEN", "UGA", "TZA"]),
                    Check("year", one_of=[2020]), Check("value", numeric=True, min=0)],
            limit=200,
        ),
    ]

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        countries = sorted({c.strip().upper() for c in f.get("country") or []})
        indicators = sorted({c.strip().upper() for c in f.get("indicator") or []})
        if f.get("topic") == "mobile_money":
            indicators = sorted(set(indicators) | set(MOBILE_MONEY))
        if not countries and not indicators:
            raise FilterError("give at least one of country (ISO3 codes, e.g. ['KEN']), indicator (e.g. ['FA67']) or "
                              "topic='mobile_money'; the whole survey is not fetched in one request")
        bad = [c for c in countries if not re.fullmatch(r"[A-Z0-9_]{2,6}", c)] + \
              [c for c in indicators if not re.fullmatch(r"[A-Z0-9_]{2,12}", c)]
        if bad:
            raise FilterError(f"not valid codes: {bad}. country takes ISO3 codes like 'KEN'; indicator takes FAS codes like 'FA67'")
        if len(countries) > MAX_COUNTRIES:
            raise FilterError(f"at most {MAX_COUNTRIES} countries per request (got {len(countries)}); split the query")
        y0, y1 = f.get("start_year"), f.get("end_year")
        if "year" in f:
            if y0 is not None or y1 is not None:
                raise FilterError("use either year or start_year/end_year, not both")
            y0 = y1 = f["year"]
        if y0 is not None and y1 is not None and y0 > y1:
            raise FilterError("start_year is after end_year")
        url = data_url(countries, indicators, sorted(f.get("transformation") or []))
        params = {k: str(v) for k, v in (("startPeriod", y0), ("endPeriod", y1)) if v is not None}
        r = http.request("GET", url, params=params, headers={"Accept": ACCEPT}, timeout=120)
        require("csv" in r.headers.get("content-type", "").lower(),
                f"{url}: expected SDMX-CSV, got content-type {r.headers.get('content-type')!r}")
        rows = parse_csv(r.text, url)
        if not rows:
            raise FilterError(
                f"IMF FAS returned no observations for country={countries or 'all'}, indicator={indicators or 'all'}, "
                f"years={y0}-{y1}. Check the codes (ISO3 countries; FAS indicator codes such as FA67), and note that many "
                "countries do not report mobile money series (no service, or not collected).")
        notes = ["Supply-side administrative counts reported to the IMF by national authorities; observations with no "
                 "value (not reported / not available) are omitted, so a missing year is not a zero.",
                 "`value` is in full units (XDC = units of domestic currency, not millions); display_scale is only the "
                 "publisher's display convention. Each series appears once per `transformation`; do not sum across them.",
                 "IMF terms apply to this data: cite 'Source: International Monetary Fund, Financial Access Survey "
                 "(FAS), https://data.imf.org/en/datasets/IMF.STA:FAS', state any transformation, and ask the IMF "
                 "(copyright@imf.org) before commercial reuse."]
        full = str(r.request.url) if getattr(r, "request", None) is not None else url
        return FetchResult(rows[:limit], [full], notes, total_available=len(rows),
                           metadata={"transformations": TRANSFORMATIONS, "mobile_money_indicators": MOBILE_MONEY,
                                     "accept_header": ACCEPT})


def _check_kenya(rows: list[dict]) -> None:
    by = {r["year"]: r["value"] for r in rows}
    assert sorted(by) == list(range(2007, 2016)), sorted(by)
    assert 1_000_000 < by[2007] < 2_000_000 and 15_000_000 < by[2010] < 18_000_000, by   # M-Pesa launched in 2007
    assert by[2015] > by[2007] * 10, by


ADAPTER = ImfFinancialAccessSurvey()
