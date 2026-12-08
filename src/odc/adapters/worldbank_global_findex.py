"""World Bank Global Findex Database (financial inclusion and digital connectivity survey indicators).
Catalog: catalog/worldbank-global-findex.yaml

File used (DataBank bulk download for source 28 "Global Findex database", checked 2026-12-08):
  https://databank.worldbank.org/data/download/FINDEX_CSV.zip   (~80 MB; 301 -> databankfiles.worldbank.org)
    FINDEXCSV.csv      wide: Country Name, Country Code, Indicator Name, Indicator Code, 2011, 2014, 2017, 2021, 2022, 2024
    FINDEXCountry.csv  one row per economy or aggregate: Country Code, Region, Income Group, ... (aggregates: no Region)
    FINDEXSeries.csv   3,313 series with definitions and 'License Type' (CC BY-4.0 for every series)
Series codes: a base code (e.g. `mobileaccount.t.d`, `fin13e`, `con1`) is the indicator for all adults; the same code
with a numeric suffix .1 to .12 is that indicator for one demographic group (GROUPS below). The adapter splits the
suffix into a `group` column and keeps the publisher's full code in `indicator_code`. A numeric suffix only counts as
a group when the base code exists as its own series (so `fin13_1a` is not misread).
Values are percentages (0-100) of the population named in the indicator name. Empty cells become null and are
skipped (one row per economy x series x survey year that has a value).
"""

from __future__ import annotations

import csv
import io
import re
import time
import zipfile

from .. import http
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

URL = "https://databank.worldbank.org/data/download/FINDEX_CSV.zip"
GROUPS = {
    "all": "all adults in the indicator's population",
    "women": "women", "men": "men", "young": "ages 15-24", "older": "age 25+",
    "primary_or_less": "primary education or less", "secondary_or_more": "secondary education or more",
    "poorest_40": "poorest 40% of households", "richest_60": "richest 60% of households",
    "rural": "rural", "urban": "urban",
    "out_of_labor_force": "out of the labor force", "in_labor_force": "in the labor force",
}
_SUFFIX = {str(i): g for i, g in enumerate(list(GROUPS)[1:], start=1)}
# Words the publisher's indicator name ends with for each suffix; checked so a renumbering fails loudly.
_SUFFIX_WORD = {"1": "women", "2": "men", "3": "young", "4": "older", "5": "primary education or less",
                "6": "secondary education or more", "7": "poorest 40%", "8": "richest 60%", "9": "rural",
                "10": "urban", "11": "out of laborforce", "12": "in laborforce"}
COLUMNS = ["country_code", "country_name", "region", "income_group", "indicator_code", "indicator_name",
           "base_indicator", "group", "year", "value"]
MIN_SERIES, MIN_ROWS = 1000, 200_000   # sanity floors (the 2025 file has 3,313 series and ~381,000 values)
_memo: dict[bool, tuple[float, list[dict]]] = {}


def split_code(code: str, all_codes: set[str]) -> tuple[str, str]:
    """Publisher series code -> (base indicator code, group)."""
    m = re.fullmatch(r"(.+)\.(\d{1,2})", code)
    if m and m.group(2) in _SUFFIX and m.group(1) in all_codes:
        return m.group(1), _SUFFIX[m.group(2)]
    return code, "all"


def _all_rows(cache_allowed: bool) -> list[dict]:
    hit = _memo.get(cache_allowed)
    if hit and time.monotonic() - hit[0] < 3600:
        return hit[1]
    rows: list[dict] = []
    with http.download(URL, cache_allowed=cache_allowed, max_age_s=7 * 86400) as path:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            require({"FINDEXCSV.csv", "FINDEXCountry.csv", "FINDEXSeries.csv"} <= names,
                    f"{URL}: expected FINDEXCSV.csv, FINDEXCountry.csv and FINDEXSeries.csv, got {sorted(names)}")
            with z.open("FINDEXCountry.csv") as fh:
                meta = {r["Country Code"]: r for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))}
            with z.open("FINDEXSeries.csv") as fh:
                series = {r["Series Code"].strip(): " ".join(r["Indicator Name"].split())
                          for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))}
            codes = set(series)
            require(len(codes) > MIN_SERIES and "mobileaccount.t.d" in codes and "account.t.d" in codes,
                    f"{URL}: FINDEXSeries.csv has {len(codes)} series and lacks the headline codes")
            for code, name in series.items():
                base, group = split_code(code, codes)
                if group != "all":
                    word = _SUFFIX_WORD[code.rsplit(".", 1)[1]]
                    require(word in name.lower(), f"{URL}: series {code!r} ({name!r}) is not the '{word}' breakdown; "
                            "the demographic suffix numbering changed (update _SUFFIX)")
            with z.open("FINDEXCSV.csv") as fh:
                reader = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig"))
                header = next(reader)
                require(header[:4] == ["Country Name", "Country Code", "Indicator Name", "Indicator Code"],
                        f"{URL}: unexpected FINDEXCSV.csv header {header[:6]}")
                years = [(i, int(h)) for i, h in enumerate(header) if re.fullmatch(r"20\d\d", h.strip())]
                require(len(years) >= 5 and years[0][1] == 2011, f"{URL}: unexpected year columns {header[4:]}")
                for rec in reader:
                    if len(rec) < 4 or not rec[3].strip():
                        continue
                    code = rec[3].strip()
                    base, group = split_code(code, codes)
                    cc = rec[1].strip()
                    cm = meta.get(cc, {})
                    for i, y in years:
                        v = (rec[i] if i < len(rec) else "").strip()
                        if v in ("", "..", "#N/A"):
                            continue
                        try:
                            val = float(v)
                        except ValueError:
                            raise http.SourceError(f"{URL}: non-numeric value {v!r} for {cc} {code} {y}", kind="parse") from None
                        rows.append({
                            "country_code": cc, "country_name": rec[0].strip(),
                            "region": (cm.get("Region") or "").strip() or None,
                            "income_group": (cm.get("Income Group") or "").strip() or None,
                            "indicator_code": code, "indicator_name": series.get(code) or " ".join(rec[2].split()),
                            "base_indicator": base, "group": group, "year": y, "value": val})
    require(len(rows) > MIN_ROWS, f"{URL}: only {len(rows)} economy-series-year values parsed")
    _memo[cache_allowed] = (time.monotonic(), rows)
    return rows


class WorldbankGlobalFindex(SourceAdapter):
    source_id = "worldbank-global-findex"
    version = "1.0.0"
    usage = ("One row per economy x indicator x survey year (2011, 2014, 2017, 2021, 2022, 2024), value in percent of "
             "the population named in indicator_name. Filter by country_code (World Bank ISO3, or aggregates such as "
             "WLD, SSA, LIC) and indicator_code; headline codes: mobileaccount.t.d (has a mobile money account), "
             "account.t.d (any account), fiaccount.t.d (bank or similar institution). Find other codes with "
             "indicator_name (substring; on the hosted server use {\"indicator_name\": {\"contains\": \"mobile money\"}}). "
             "`group` defaults to 'all' (all adults); pass group=women, rural, poorest_40, ... for a demographic "
             "breakdown. Survey estimates: small differences between economies or years are within sampling error.")
    filters = [
        FilterSpec("country_code", "string_list", "World Bank ISO3 codes (e.g. 'KEN'), aggregate codes (WLD world, "
                   "SSA/EAP/ECA/LAC/MNA/SAS regions, LIC/LMC/UMC/HIC/LMY income groups) or names.",
                   example=["KEN", "SSA"]),
        FilterSpec("indicator_code", "string_list", "Publisher series codes, exact (e.g. 'mobileaccount.t.d', "
                   "'fin17b'). With group other than 'all', give the base code (without the .1-.12 suffix).",
                   example=["mobileaccount.t.d"]),
        FilterSpec("indicator_name", "string", "Case-insensitive substring of the indicator name, e.g. 'mobile money'.",
                   example="mobile money"),
        FilterSpec("group", "string_list", "Demographic group(s): " + ", ".join(GROUPS) + ".",
                   enum=list(GROUPS), default=["all"], example=["women", "men"]),
        FilterSpec("year", "integer", "Survey round: 2011, 2014, 2017, 2021, 2022 or 2024.", example=2024),
        FilterSpec("start_year", "integer", "First year to return."),
        FilterSpec("end_year", "integer", "Last year to return."),
    ]
    contract = [
        ContractCase(
            name="kenya_mobile_money_account_series",
            filters={"country_code": ["KEN"], "indicator_code": ["mobileaccount.t.d"]},
            min_rows=4, max_rows=6,
            required_columns=COLUMNS,
            checks=[Check("value", numeric=True, min=0, max=100), Check("country_code", one_of=["KEN"]),
                    Check("group", one_of=["all"]), Check("year", numeric=True, min=2011, max=2030)],
            limit=20,
            custom=lambda rows: _check_kenya(rows),
        ),
        ContractCase(
            name="ssa_mobile_money_by_gender_2021",
            filters={"country_code": ["SSA"], "indicator_code": ["mobileaccount.t.d"], "group": ["women", "men"],
                     "year": 2021},
            min_rows=2, max_rows=2,
            required_columns=["indicator_code", "base_indicator", "group", "value"],
            checks=[Check("value", numeric=True, min=10, max=60), Check("group", one_of=["women", "men"]),
                    Check("indicator_code", one_of=["mobileaccount.t.d.1", "mobileaccount.t.d.2"])],
            limit=10,
            custom=lambda rows: _check_gender_gap(rows),
        ),
    ]

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        y0, y1 = f.get("start_year"), f.get("end_year")
        if "year" in f:
            if y0 is not None or y1 is not None:
                raise FilterError("use either year or start_year/end_year, not both")
            y0 = y1 = f["year"]
        countries = {c.strip().lower() for c in f.get("country_code") or []}
        codes = {c.strip().lower() for c in f.get("indicator_code") or []}
        groups = set(f.get("group") or ["all"])
        text = " ".join((f.get("indicator_name") or "").lower().split())
        rows = [r for r in _all_rows(cache_allowed)
                if r["group"] in groups
                and (not countries or r["country_code"].lower() in countries or r["country_name"].lower() in countries)
                and (not codes or r["indicator_code"].lower() in codes or r["base_indicator"].lower() in codes)
                and (not text or text in r["indicator_name"].lower())
                and (y0 is None or r["year"] >= y0) and (y1 is None or r["year"] <= y1)]
        if not rows and (countries or codes):
            raise FilterError(
                "no Global Findex rows for these filters. country_code takes World Bank ISO3 codes ('KEN') or "
                "aggregates ('WLD', 'SSA'); indicator_code takes publisher series codes ('mobileaccount.t.d'); find "
                "codes with indicator_name='mobile money'. Not every indicator is asked in every round or economy.")
        notes = ["Reshaped from the World Bank's wide FINDEXCSV.csv (one column per survey year) to one row per economy, "
                 "series and year; empty cells are omitted. `group` and `base_indicator` are split from the publisher's "
                 "series code (suffix .1-.12); values are unchanged.",
                 "Values are survey estimates in percent of the population named in indicator_name (usually adults age "
                 "15+, but some series use a narrower base such as '% with a phone' or '% without an account')."]
        return FetchResult(rows[:limit], [URL], notes, total_available=len(rows), metadata={"groups": GROUPS})

    # Mirror: ~380,000 rows, a few MB compressed. One partition per demographic group; a query that does not filter on
    # group reads only 'all' (mirror_defaults), which matches the adapter's own default.
    mirror_partition_keys = ["group"]
    mirror_semantics = {"year": "year"}
    mirror_defaults = {"group": "all"}

    def mirror_plan(self):
        from ..mirror import MirrorUnit
        for g in GROUPS:
            yield MirrorUnit(partition={"group": g}, filters={"group": [g]})


def _check_kenya(rows: list[dict]) -> None:
    by = {r["year"]: r["value"] for r in rows}
    assert {2014, 2017, 2021} <= set(by), sorted(by)
    assert 55 < by[2014] < 62 and 70 < by[2017] < 76, by   # 58.4% and 72.9% as published


def _check_gender_gap(rows: list[dict]) -> None:
    by = {r["group"]: r["value"] for r in rows}
    assert by["men"] > by["women"], by


ADAPTER = WorldbankGlobalFindex()
