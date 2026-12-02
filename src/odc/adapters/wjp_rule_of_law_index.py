"""World Justice Project (WJP) Rule of Law Index, Current & Historical Data. Catalog: catalog/wjp-rule-of-law-index.yaml

File used (linked as "Dataset" from the Download menu of https://worldjusticeproject.org/rule-of-law-index/, i.e. the
site's JavaScript bundle; checked 2026-12-02):
  https://worldjusticeproject.org/rule-of-law-index/downloads/<EDITION>_wjp_rule_of_law_index_HISTORICAL_DATA_FILE.xlsx
  (~2.2 MB). EDITION is the latest report year (2026). The directory /rule-of-law-index/downloads/ itself answers 403
  with the web app; the file answers 200. The adapter tries the newest edition first (current year + 1 down to
  FIRST_EDITION) and uses the first file that exists.
Sheet "Historical Data": row 1 = short codes (rol_score, f_1, f_1_1 ... f_8_7) over the score columns, row 2 = labels
  (Country, Year, Country_year, Country Code, Region, 'WJP Rule of Law Index: Overall Score', 'Factor 1: ...',
  '1.1 ...'), then one row per country x edition. Year is the edition label: '2012-2013', '2014', ..., '2017-2018',
  '2019', ... Scores are 0..1 (1 = strongest adherence). Blank cells (a few sub-factors in early editions) -> null.
  The per-edition sheets ("WJP ROL Index <year> Scores") also hold ranks and use each edition's own factor numbering;
  we serve the harmonised "Historical Data" sheet only.
Licence: terms for the data are silent (report: "All Rights Reserved") -> link_only: never cached or mirrored.
"""

from __future__ import annotations

import datetime as dt
import re

from .. import http
from ..http import SourceError
from ._common import xlsx_rows
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

BASE = "https://worldjusticeproject.org/rule-of-law-index/downloads"
FIRST_EDITION = 2026
SHEET = "Historical Data"
ID_COLUMNS = ["country", "country_code", "region", "year", "year_end"]
FACTORS = {
    "f_1": "Constraints on Government Powers", "f_2": "Absence of Corruption", "f_3": "Open Government",
    "f_4": "Fundamental Rights", "f_5": "Order and Security", "f_6": "Regulatory Enforcement",
    "f_7": "Civil Justice", "f_8": "Criminal Justice",
}


def file_url(edition: int) -> str:
    return f"{BASE}/{edition}_wjp_rule_of_law_index_HISTORICAL_DATA_FILE.xlsx"


def _num(v: str):
    v = (v or "").strip()
    if v in ("", "-", "..", "N/A", "#N/A"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _year_end(label: str) -> int:
    m = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", label.strip())
    require(m is not None, f"unexpected WJP edition label {label!r}")
    return int(m.group(2) or m.group(1))


def _read(cache_allowed: bool) -> tuple[str, list[dict], dict]:
    last_err: Exception | None = None
    for edition in range(dt.date.today().year + 1, FIRST_EDITION - 1, -1):
        url = file_url(edition)
        try:
            with http.download(url, cache_allowed=cache_allowed) as path:
                it = xlsx_rows(path, SHEET)
                codes, labels = next(it), next(it)
                require(labels[:5] == ["Country", "Year", "Country_year", "Country Code", "Region"]
                        and codes[5] == "rol_score" and "f_8_7" in codes,
                        f"{url}: unexpected '{SHEET}' header {labels[:6]} / {codes[5:8]}")
                score_cols = [(i, c.strip()) for i, c in enumerate(codes) if i >= 5 and c.strip()]
                var_labels = {c: re.sub(r"\s+", " ", labels[i]).strip() for i, c in score_cols}
                rows = []
                for rec in it:
                    if len(rec) < 6 or not rec[0].strip():
                        continue
                    row = {"country": rec[0].strip(), "country_code": rec[3].strip(), "region": rec[4].strip() or None,
                           "year": rec[1].strip(), "year_end": _year_end(rec[1])}
                    for i, c in score_cols:
                        row[c] = _num(rec[i] if i < len(rec) else "")
                    rows.append(row)
            require(len(rows) > 1000, f"{url}: only {len(rows)} country-edition rows in '{SHEET}'")
            return url, rows, var_labels
        except SourceError as e:
            # A missing edition answers 404/403, or 200 with the web app's HTML (http.download rejects that).
            if (e.kind == "http" and e.status in (403, 404)) or (e.kind == "parse" and "HTML page" in str(e)):
                last_err = e
                continue
            raise
    raise SourceError(f"no WJP historical data file found from edition {dt.date.today().year + 1} down to "
                      f"{FIRST_EDITION} ({last_err}); check the Download menu on {BASE.rsplit('/', 1)[0]}/",
                      kind="http")


class WjpRuleOfLawIndex(SourceAdapter):
    source_id = "wjp-rule-of-law-index"
    version = "1.0.0"
    usage = ("One row per country x Index edition (2012-2013, 2014, 2015, 2016, 2017-2018, 2019-2026; ~140 countries "
             "recently) from WJP's harmonised 'Historical Data' sheet: rol_score (overall), the 8 factor scores f_1..f_8 "
             "and 44 sub-factor scores f_1_1..f_8_7, all 0-1 (1 = strongest rule of law). `year` is the edition label; "
             "`year_end` is its last year for numeric filtering. Labels for each code are in metadata.variable_labels. "
             "Filter by country (ISO3 or name), year (edition label) or start_year/end_year (on year_end); pick "
             "score columns with `score_columns`. Ranks are not included. Not mirrored (terms silent): fetched from WJP each time.")
    filters = [
        FilterSpec("country", "string_list", "ISO3 codes (e.g. 'USA') or country names as WJP spells them.",
                   example=["USA", "MEX"]),
        FilterSpec("year", "string_list", "Edition labels, e.g. '2026', '2017-2018', '2012-2013'.", example=["2026"]),
        FilterSpec("start_year", "integer", "Keep editions whose year_end >= this."),
        FilterSpec("end_year", "integer", "Keep editions whose year_end <= this."),
        FilterSpec("region", "string", "WJP region, e.g. 'Sub-Saharan Africa', 'EU, EFTA, and North America'."),
        FilterSpec("score_columns", "string_list", "Score columns to return besides the id columns, e.g. ['rol_score','f_2'].",
                   example=["rol_score", "f_2"]),
    ]
    contract = [
        ContractCase(
            name="usa_overall_history",
            filters={"country": ["USA"], "score_columns": ["rol_score", "f_1", "f_8"]},
            min_rows=13,
            required_columns=[*ID_COLUMNS, "rol_score", "f_1", "f_8"],
            checks=[Check("rol_score", numeric=True, min=0.5, max=0.9), Check("f_1", numeric=True, min=0, max=1),
                    Check("country_code", one_of=["USA"]), Check("year_end", numeric=True, min=2013, max=2100)],
            limit=50,
            custom=lambda rows: _check_usa(rows),
        ),
        ContractCase(
            name="edition_2020_all_countries",
            filters={"year": ["2020"]},
            min_rows=128, max_rows=128,
            required_columns=[*ID_COLUMNS, "rol_score", *FACTORS, "f_8_7"],
            checks=[Check("rol_score", numeric=True, min=0, max=1), Check("f_4_8", numeric=True, min=0, max=1),
                    Check("country_code", regex=r"[A-Z]{3}")],
            limit=500,
            custom=lambda rows: _check_2020(rows),
        ),
    ]

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        url, rows, labels = _read(cache_allowed)
        wanted = {c.strip().lower() for c in f.get("country") or []}
        years = {y.strip() for y in f.get("year") or []}
        y0, y1 = f.get("start_year"), f.get("end_year")
        region = (f.get("region") or "").strip().lower()
        cols = f.get("score_columns")
        if cols:
            bad = [c for c in cols if c not in labels]
            if bad:
                raise FilterError(f"unknown score columns {bad}; valid: {', '.join(labels)}")
        out = [r for r in rows
               if (not wanted or r["country_code"].lower() in wanted or r["country"].lower() in wanted)
               and (not years or r["year"] in years)
               and (y0 is None or r["year_end"] >= y0) and (y1 is None or r["year_end"] <= y1)
               and (not region or (r["region"] or "").lower() == region)]
        if years and not out and not wanted:
            have = sorted({r["year"] for r in rows})
            raise FilterError(f"no edition {sorted(years)}; editions are {have}")
        if cols:
            out = [{k: r[k] for k in [*ID_COLUMNS, *cols]} for r in out]
        out.sort(key=lambda r: (r["country"], r["year_end"]))
        notes = ["From the 'Historical Data' sheet of WJP's Current & Historical Data workbook (harmonised to the "
                 "current factor numbering). Scores before 2015 are not strictly comparable with later editions.",
                 "Fetched directly from WJP on each request: the data's terms are silent, so librarycard does not "
                 "cache or mirror it."]
        meta = {"variable_labels": {k: v for k, v in labels.items() if not cols or k in cols},
                "edition_file": url}
        return FetchResult(out[:limit], [url], notes, total_available=len(out), metadata=meta)


def _check_usa(rows: list[dict]) -> None:
    by = {r["year"]: r["rol_score"] for r in rows}
    assert {"2012-2013", "2014", "2015", "2016", "2017-2018", "2019", "2020", "2026"} <= set(by), sorted(by)
    # The US overall score fell from 0.74 (2016) to below 0.71 by 2023 (WJP reports).
    assert by["2016"] > 0.73 and by["2023"] < 0.71, by


def _check_2020(rows: list[dict]) -> None:
    by = {r["country_code"]: r["rol_score"] for r in rows}
    assert by["DNK"] > 0.85 and by["VEN"] < 0.35 and by["DNK"] > by["USA"] > by["VEN"], \
        {k: by.get(k) for k in ("DNK", "USA", "VEN")}


ADAPTER = WjpRuleOfLawIndex()
