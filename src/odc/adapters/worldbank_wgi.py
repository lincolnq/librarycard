"""World Bank Worldwide Governance Indicators (WGI). Catalog: catalog/worldbank-wgi.yaml

File used (DataBank bulk download for source 3 "Worldwide Governance Indicators", checked 2026-12-02):
  https://databank.worldbank.org/data/download/WGI_CSV.zip   (~3.3 MB; 301 -> databankfiles.worldbank.org)
    WGICSV.csv      wide: Country Name, Country Code, Indicator Name, Indicator Code, 1996, 1998, 2000, 2002, ... 2025
    WGICountry.csv  one row per economy: Country Code, Table Name, Region, Income Group, ... (216 economies, no aggregates)
    WGISeries.csv   36 series with definitions and 'License Type' (CC BY-4.0)
Indicator codes are GOV_WGI_<DIM>.<MEASURE>, DIM in VA PV GE RQ RL CC and MEASURE in
  EST (estimate, approx -2.5..2.5), SE (its standard error), SC (0-100 score), SC_LB / SC_UB (90% interval of the score),
  SR (number of sources). Before the 2025 revision the measures were EST, SE, PER.RNK (percentile rank),
  PER.RNK.LOWER/UPPER and NO.SRC; the adapter fails loudly if the measure set changes again.
Empty cells (no estimate for that economy-year) become null; economy-year-dimension triples with no value at all are
skipped. The years 1997, 1999 and 2001 were never published.

We deliberately do NOT read wgidataset_with_sourcedata-2026.xlsx: it also carries source-level rescaled values from
five proprietary providers that the World Bank's Usage Advisory says may not be redistributed.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile

from .. import http
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

URL = "https://databank.worldbank.org/data/download/WGI_CSV.zip"
DIMENSIONS = {
    "va": "Voice and Accountability",
    "pv": "Political Stability and Absence of Violence/Terrorism",
    "ge": "Government Effectiveness",
    "rq": "Regulatory Quality",
    "rl": "Rule of Law",
    "cc": "Control of Corruption",
}
MEASURES = {"EST": "estimate", "SE": "std_error", "SC": "score", "SC_LB": "score_lower", "SC_UB": "score_upper",
            "SR": "n_sources"}
COLUMNS = ["country_code", "country_name", "region", "income_group", "year", "dimension", "dimension_name",
           *MEASURES.values()]


def _num(v: str):
    v = (v or "").strip()
    if v in ("", "..", "#N/A"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _all_rows(cache_allowed: bool) -> list[dict]:
    with http.download(URL, cache_allowed=cache_allowed, max_age_s=7 * 86400) as path:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            require({"WGICSV.csv", "WGICountry.csv"} <= names, f"{URL}: expected WGICSV.csv and WGICountry.csv, got {sorted(names)}")
            with z.open("WGICountry.csv") as fh:
                meta = {r["Country Code"]: r for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))}
            with z.open("WGICSV.csv") as fh:
                reader = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig"))
                header = next(reader)
                require(header[:4] == ["Country Name", "Country Code", "Indicator Name", "Indicator Code"],
                        f"{URL}: unexpected WGICSV.csv header {header[:6]}")
                years = [(i, int(h)) for i, h in enumerate(header) if re.fullmatch(r"(19|20)\d\d", h.strip())]
                require(len(years) >= 20 and years[0][1] == 1996, f"{URL}: unexpected year columns {header[4:]}")
                cells: dict[tuple, dict] = {}
                seen_measures: set[str] = set()
                for rec in reader:
                    if len(rec) < 4 or not rec[3].strip():
                        continue
                    m = re.fullmatch(r"GOV_WGI_([A-Z]{2})\.([A-Z_]+)", rec[3].strip())
                    require(m is not None, f"{URL}: unexpected indicator code {rec[3]!r}")
                    dim, meas = m.group(1).lower(), m.group(2)
                    require(dim in DIMENSIONS, f"{URL}: unknown governance dimension {dim!r} in {rec[3]!r}")
                    seen_measures.add(meas)
                    if meas not in MEASURES:
                        continue
                    code = rec[1].strip()
                    for i, y in years:
                        v = _num(rec[i] if i < len(rec) else "")
                        if v is None:
                            continue
                        row = cells.get((code, y, dim))
                        if row is None:
                            cm = meta.get(code, {})
                            row = cells[(code, y, dim)] = {
                                "country_code": code, "country_name": rec[0].strip(),
                                "region": (cm.get("Region") or "").strip() or None,
                                "income_group": (cm.get("Income Group") or "").strip() or None,
                                "year": y, "dimension": dim, "dimension_name": DIMENSIONS[dim],
                                **{c: None for c in MEASURES.values()}}
                        row[MEASURES[meas]] = int(round(v)) if meas == "SR" else v
                require(seen_measures == set(MEASURES),
                        f"{URL}: measure codes changed: have {sorted(seen_measures)}, expected {sorted(MEASURES)} "
                        "(methodology revision? update MEASURES, the catalog key_variables and caveats)")
    rows = list(cells.values())
    require(len(rows) > 20_000, f"{URL}: only {len(rows)} economy-year-dimension rows parsed")
    rows.sort(key=lambda r: (r["country_code"], r["year"], list(DIMENSIONS).index(r["dimension"])))
    return rows


class WorldbankWgi(SourceAdapter):
    source_id = "worldbank-wgi"
    version = "1.0.0"
    usage = ("One row per economy x year x governance dimension (va voice & accountability, pv political stability, "
             "ge government effectiveness, rq regulatory quality, rl rule of law, cc control of corruption), "
             "1996-2025 (1997/1999/2001 not published). Columns: estimate (approx -2.5..2.5, standard-normal units), "
             "std_error, score (0-100 absolute scale since the 2025 revision) with its 90% interval score_lower/"
             "score_upper, and n_sources. Filter by country (ISO3 like 'USA' or the World Bank name), dimension and "
             "year/start_year/end_year. Overlapping intervals mean differences are not statistically meaningful.")
    filters = [
        FilterSpec("country", "string_list", "ISO3 codes (World Bank codes, e.g. 'USA', 'XKX' Kosovo) or names.",
                   example=["USA", "KEN"]),
        FilterSpec("dimension", "string_list", "Governance dimension codes: " + ", ".join(f"{k}={v}" for k, v in DIMENSIONS.items()),
                   enum=list(DIMENSIONS), example=["rl"]),
        FilterSpec("year", "integer", "Single year (1996, 1998, 2000, 2002-2025).", example=2025),
        FilterSpec("start_year", "integer", "First year to return."),
        FilterSpec("end_year", "integer", "Last year to return."),
        FilterSpec("region", "string", "World Bank region, e.g. 'Sub-Saharan Africa' (case-insensitive)."),
        FilterSpec("income_group", "string", "World Bank income group, e.g. 'Low income' (case-insensitive)."),
    ]
    contract = [
        ContractCase(
            name="usa_rule_of_law_series",
            filters={"country": ["USA"], "dimension": ["rl"], "start_year": 1996, "end_year": 2025},
            min_rows=27, max_rows=27,
            required_columns=COLUMNS,
            checks=[Check("estimate", numeric=True, min=-2.5, max=2.5), Check("std_error", numeric=True, min=0, max=1),
                    Check("score", numeric=True, min=0, max=100), Check("score_lower", numeric=True, min=0, max=100),
                    Check("score_upper", numeric=True, min=0, max=100), Check("n_sources", numeric=True, min=1, max=40),
                    Check("country_code", one_of=["USA"]), Check("dimension", one_of=["rl"])],
            limit=100,
            custom=lambda rows: _check_usa(rows),
        ),
        ContractCase(
            name="all_economies_2020_control_of_corruption",
            filters={"dimension": ["cc"], "year": 2020},
            min_rows=190,
            required_columns=["country_code", "estimate", "score", "n_sources"],
            checks=[Check("country_code", regex=r"[A-Z]{3}"), Check("score", numeric=True, min=0, max=100)],
            limit=500,
            custom=lambda rows: _check_ranking(rows),
        ),
    ]

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        y0, y1 = f.get("start_year"), f.get("end_year")
        if "year" in f:
            if y0 is not None or y1 is not None:
                raise FilterError("use either year or start_year/end_year, not both")
            y0 = y1 = f["year"]
        wanted = {c.strip().lower() for c in f.get("country") or []}
        dims = set(f.get("dimension") or [])
        region = (f.get("region") or "").strip().lower()
        income = (f.get("income_group") or "").strip().lower()
        rows = [r for r in _all_rows(cache_allowed)
                if (not wanted or r["country_code"].lower() in wanted or r["country_name"].lower() in wanted)
                and (not dims or r["dimension"] in dims)
                and (y0 is None or r["year"] >= y0) and (y1 is None or r["year"] <= y1)
                and (not region or (r["region"] or "").lower() == region)
                and (not income or (r["income_group"] or "").lower() == income)]
        if wanted and not rows:
            raise FilterError(f"no WGI rows for country {sorted(wanted)}; use World Bank ISO3 codes (e.g. 'USA', "
                              "'XKX' for Kosovo, 'PSE' for West Bank and Gaza) or names as the World Bank spells them")
        notes = ["Reshaped from the World Bank's wide WGICSV.csv (one column per year) to one row per economy, year "
                 "and dimension; empty cells are null and economy-years with no estimate are omitted.",
                 "WGI 2026 update (2025 methodology revision): the whole 1996-2025 series was recalculated; values "
                 "differ from earlier WGI releases, and the 0-100 score replaced the old percentile rank."]
        return FetchResult(rows[:limit], [URL], notes, total_available=len(rows),
                           metadata={"dimensions": DIMENSIONS})

    # Mirror: ~34,000 rows (~1 MB compressed). One partition per dimension, so a cross-country query on one
    # dimension reads one partition and a single-country query reads six small ones.
    mirror_partition_keys = ["dimension"]
    mirror_semantics = {"year": "year"}

    def mirror_plan(self):
        from ..mirror import MirrorUnit
        for d in DIMENSIONS:
            yield MirrorUnit(partition={"dimension": d}, filters={"dimension": [d]})


def _check_usa(rows: list[dict]) -> None:
    by = {r["year"]: r for r in rows}
    assert 1997 not in by and 2001 not in by and {1996, 1998, 2000, 2002, 2025} <= set(by), sorted(by)
    for r in rows:
        if r["score_lower"] is not None and r["score_upper"] is not None:
            assert r["score_lower"] <= r["score"] <= r["score_upper"], r


def _check_ranking(rows: list[dict]) -> None:
    by = {r["country_code"]: r["estimate"] for r in rows}
    assert by["DNK"] > by["USA"] > by["SOM"], {k: by.get(k) for k in ("DNK", "USA", "SOM")}


ADAPTER = WorldbankWgi()
