"""NHTSA Fatality Analysis Reporting System (FARS). Catalog: catalog/nhtsa-fars.yaml

Publisher: National Highway Traffic Safety Administration (NHTSA), National Center for Statistics and Analysis. FARS
is a census of fatal motor-vehicle crashes on US public roads (50 states, DC; Puerto Rico is a separate file we do not
read): every crash in which someone died within 30 days. NHTSA publishes one zip of CSVs per data year:

    https://static.nhtsa.gov/nhtsa/downloads/FARS/<year>/National/FARS<year>NationalCSV.zip

(an S3 bucket, `production.static.nhtsa.dot.gov`, behind static.nhtsa.gov; keyless, Range-capable, and the bucket
listing `https://static.nhtsa.gov/?prefix=nhtsa/downloads/FARS/20` is public). We read three members:

* accident.csv - one row per crash (ST_CASE), with FATALS, location, time, road and weather;
* person.csv   - one row per person involved (occupants and non-motorists), with PER_TYP (5 pedestrian,
                 6 bicyclist, ...), INJ_SEV (4 = fatal), AGE, SEX, ...;
* vehicle.csv  - one row per motor vehicle in transport (VEH_NO), with body type, speeding, driver fields.

Layout quirks a repair agent needs to know:
* Member paths and case vary by year ("FARS2010NationalCSV/ACCIDENT.CSV", "accident.CSV", "Person.CSV"): we match the
  basename case-insensitively (`member_for`).
* Encodings vary: most files are ASCII/UTF-8 (2021-2022 accident.csv has a UTF-8 BOM), but some 2015-2020 files have
  stray Windows-1252 bytes. Each line is decoded as UTF-8 and, if that fails, as cp1252 (`_lines`).
* The *NAME label columns (STATENAME, PER_TYPNAME, ...) exist from data year 2015 on; 2010-2014 have codes only.
  Columns come and go between years (e.g. WEATHER1/2 and CF1-3 dropped from accident in 2020/2021); rows carry
  whatever columns that year's file has.
* Values: "" -> null. LATITUDE/LONGITUD -> float. *NAME columns and STRING_COLUMNS (codes with leading zeros or
  letters) stay strings; every other all-digit value becomes an int. FARS "unknown/not reported/not applicable"
  codes (e.g. AGE 998/999, HOUR 99, LATITUDE 77.7777/88.8888/99.9999) are kept as published: they are codes, not
  missing values.
* Dropped columns (POLICY §Scope 3, quasi-identifiers we do not need): vehicle VIN, VINNAME, VIN_1..VIN_12,
  TRLR1VIN..TRLR3VIN (+NAME), DR_ZIP (+NAME); person CERT_NO (already masked). See DROP_COLUMNS.

Final vs Annual Report File (ARF): each spring NHTSA publishes the ARF for the latest data year and replaces the
previous year's ARF with its final file, at the same URL. `file_status()` marks the newest year in the bucket as
'annual_report_file' unless its release notes say a final file was released; older years are 'final'.

Mirror: tables accident/person/vehicle partitioned by table x year x state (postal), MIRROR_START_YEAR to the newest
year in the bucket, plus `derived_fatalities_state_year_ptype` (librarycard-computed counts of persons with
INJ_SEV = 4, by year, state and PER_TYP; one partition keyed by table only).
"""

from __future__ import annotations

import csv
import re
import zipfile
from typing import Iterable, Iterator

from .. import http
from ..http import SourceError
from ._common import FIPS_STATE, state_fips
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

BUCKET = "https://static.nhtsa.gov"
LISTING_URL = BUCKET + "/?prefix=nhtsa/downloads/FARS/20"
ZIP_URL = BUCKET + "/nhtsa/downloads/FARS/{year}/National/FARS{year}NationalCSV.zip"
MANUAL_URL = "https://crashstats.nhtsa.dot.gov/Api/Public/ViewPublication/813794"
MIRROR_START_YEAR = 2010   # widen by lowering this (pre-2010 files have other layouts; check them first)

DETAIL_TABLES = ("accident", "person", "vehicle")
DERIVED = "derived_fatalities_state_year_ptype"
TABLES = (*DETAIL_TABLES, DERIVED)

STRING_COLUMNS = frozenset({
    "RAIL", "TWAY_ID", "TWAY_ID2", "MCARR_ID", "MCARR_I1", "MCARR_I2", "MAK_MOD", "DISPLACE", "MCYCL_WT", "TIRE_SZE",
    "TRKWTVAR", "TRK_WT", "VINA_MOD", "CARBUR", "CYLINDER", "FUELCODE", "SER_TR", "TON_RAT", "VINMAKE", "VINTYPE",
    "VIN_BT", "VIN_REST", "ROUTE_NAME",
})
FLOAT_COLUMNS = frozenset({"LATITUDE", "LONGITUD"})
DROP_COLUMNS = frozenset({
    "VIN", "VINNAME", *(f"VIN_{i}" for i in range(1, 13)), "TRLR1VIN", "TRLR1VINNAME", "TRLR2VIN", "TRLR2VINNAME",
    "TRLR3VIN", "TRLR3VINNAME", "DR_ZIP", "DR_ZIPNAME", "CERT_NO",
})
REQUIRED = {"accident": ("STATE", "ST_CASE", "FATALS"), "person": ("STATE", "ST_CASE", "VEH_NO", "PER_NO", "PER_TYP",
                                                                  "INJ_SEV"),
            "vehicle": ("STATE", "ST_CASE", "VEH_NO")}

# PER_TYP labels for the derived table when a year's file has no PER_TYPNAME column (2010-2014). Taken from the
# 2015 file's PER_TYPNAME (codes 1-10 and 19 are unchanged since 1982; 11-13 exist only in 2020-2021).
PER_TYP_LABELS = {
    1: "Driver of a Motor Vehicle In-Transport", 2: "Passenger of a Motor Vehicle In-Transport",
    3: "Occupant of a Motor Vehicle Not In- Transport", 4: "Occupant of a Non-Motor Vehicle Transport Device",
    5: "Pedestrian", 6: "Bicyclist", 7: "Other Cyclist", 8: "Persons on Personal Conveyances",
    9: "Unknown Occupant Type in a Motor Vehicle In- Transport", 10: "Persons In/On Buildings",
    19: "Unknown Type of Non-Motorist",
}
COND_TABLES = {"accident": {"ST_CASE"}, "vehicle": {"ST_CASE"}, "person": {"ST_CASE", "PER_TYP", "INJ_SEV"},
               DERIVED: {"PER_TYP"}}
FATAL = 4  # INJ_SEV code "Fatal Injury (K)", all years

_INT = re.compile(r"-?(0|[1-9]\d{0,14})$")
_FLOAT = re.compile(r"-?\d*\.\d+$|-?\d+$")


# ------------------------------------------------------------------ upstream files

_listing_cache: dict[str, str] = {}


def listing() -> str:
    """The public S3 listing of FARS 2000-2099 keys (one request, < 1000 keys, cached per process)."""
    if "x" not in _listing_cache:
        text = http.get_text(LISTING_URL)
        require("<ListBucketResult" in text, f"{LISTING_URL}: not an S3 listing")
        require("<IsTruncated>false</IsTruncated>" in text, f"{LISTING_URL}: listing truncated; page it")
        _listing_cache["x"] = text
    return _listing_cache["x"]


def available_years() -> list[int]:
    ys = sorted({int(y) for y in re.findall(r"<Key>nhtsa/downloads/FARS/(\d{4})/National/FARS\1NationalCSV\.zip</Key>",
                                            listing())})
    require(bool(ys), f"{LISTING_URL}: no FARS<year>NationalCSV.zip keys")
    return ys


def mirror_years() -> list[int]:
    return [y for y in available_years() if y >= MIRROR_START_YEAR]


def file_status(year: int) -> str:
    """'final' or 'annual_report_file' (ARF: first, preliminary-final release of the newest data year)."""
    ys = available_years()
    if year < ys[-1]:
        return "final"
    m = re.search(rf"<Key>(nhtsa/downloads/FARS/{year}/[^<>/]*Release Notes?\.txt)</Key>", listing())
    if not m:
        return "annual_report_file"
    notes = http.get_text(BUCKET + "/" + m.group(1).replace(" ", "%20"))
    return "final" if re.search(rf"{year} FARS final file", notes, re.I) else "annual_report_file"


def zip_url(year: int) -> str:
    return ZIP_URL.format(year=year)


def member_for(names: Iterable[str], table: str) -> str:
    hits = [n for n in names if re.search(rf"(^|/){table}\.csv$", n, re.I)]
    require(len(hits) == 1, f"expected one {table}.csv member, found {hits}")
    return hits[0]


def _lines(fh) -> Iterator[str]:
    first = True
    for raw in fh:
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            s = raw.decode("cp1252", errors="replace")
        if first:
            s = s.lstrip("﻿")
            first = False
        yield s


def convert(name: str, v: str):
    if v == "":
        return None
    if name.endswith("NAME") or name in STRING_COLUMNS:
        return v
    if name in FLOAT_COLUMNS:
        return float(v) if _FLOAT.match(v) else v
    return int(v) if _INT.match(v) else v


def records(path, table: str, year: int, url: str) -> Iterator[dict]:
    """Rows of one table from a downloaded FARS zip: table/year/state first, then the publisher's columns."""
    with zipfile.ZipFile(path) as zf:
        member = member_for(zf.namelist(), table)
        with zf.open(member) as fh:
            reader = csv.reader(_lines(fh))
            header = [h.strip() for h in next(reader)]
            missing = [c for c in REQUIRED[table] if c not in header]
            if missing:
                raise SourceError(f"{url}!{member}: columns {missing} missing from header {header[:20]}",
                                  kind="schema", url=url)
            keep = [(i, h) for i, h in enumerate(header) if h not in DROP_COLUMNS]
            i_state = header.index("STATE")
            for rec in reader:
                if not rec:
                    continue
                if len(rec) != len(header):
                    raise SourceError(f"{url}!{member}: row with {len(rec)} fields, header has {len(header)}",
                                      kind="parse", url=url)
                st = FIPS_STATE.get(rec[i_state].zfill(2))
                if st is None:
                    raise SourceError(f"{url}!{member}: unknown STATE code {rec[i_state]!r}", kind="schema", url=url)
                row = {"table": table, "year": year, "state": st}
                for i, h in keep:
                    row[h] = convert(h, rec[i])
                yield row


def derive_counts(person_rows: Iterable[dict], year: int, status: str) -> list[dict]:
    """librarycard's offline summary: persons with INJ_SEV == 4 (fatal), counted by state and PER_TYP.

    Every state (FIPS_STATE minus PR, i.e. 50 states + DC) gets a row for every PER_TYP code that occurs among that
    year's fatalities nationally, with 0 where there were none, so a missing row never has to be read as zero."""
    counts: dict[tuple, int] = {}
    names: dict[int, str | None] = {}
    for r in person_rows:
        if r["INJ_SEV"] != FATAL:
            continue
        k = (r["state"], r["PER_TYP"])
        counts[k] = counts.get(k, 0) + 1
        if names.get(r["PER_TYP"]) is None:
            names[r["PER_TYP"]] = r.get("PER_TYPNAME")
    out = []
    for fips, st in sorted(FIPS_STATE.items()):
        if st == "PR":
            continue
        for pt in sorted(names, key=lambda x: (not isinstance(x, int), x if isinstance(x, int) else 0, str(x))):
            label = names[pt] if names[pt] is not None else PER_TYP_LABELS.get(pt)
            out.append({"table": DERIVED, "year": year, "state": st, "STATE": int(fips), "PER_TYP": pt,
                        "PER_TYPNAME": label, "fatalities": counts.get((st, pt), 0), "file_status": status})
    unknown = sorted({k[0] for k in counts} - {r["state"] for r in out})
    require(not unknown, f"FARS {year}: fatalities in unexpected states {unknown}")
    return out


# ------------------------------------------------------------------ adapter

class NhtsaFars(SourceAdapter):
    source_id = "nhtsa-fars"
    version = "1.0.0"
    usage = ("`table` is required: 'accident' (one row per fatal crash, ST_CASE; FATALS = deaths), 'person' (one row "
             "per person involved, killed or not; PER_TYP 5 = pedestrian, 6 = bicyclist; INJ_SEV 4 = killed), "
             "'vehicle' (one row per motor vehicle), or 'derived_fatalities_state_year_ptype' (librarycard-computed "
             "counts of persons killed by year, state and PER_TYP; use it for 'pedestrian/cyclist deaths by state by "
             "year'). Filter `year` and `state` (postal code) on the detail tables: each table-year-state is one small "
             "slice. Join tables on year + ST_CASE (+ VEH_NO). Codes are NHTSA's; *NAME label columns exist from 2015.")
    filters = [
        FilterSpec("table", "string", "Which table: accident, person, vehicle, or "
                   "derived_fatalities_state_year_ptype (librarycard-computed fatality counts).", required=True,
                   enum=list(TABLES), example="person"),
        FilterSpec("year", "string_list", "FARS data year(s), e.g. ['2022']. Required for the detail tables when "
                   "fetching from the publisher (each year is a ~15-35 MB zip).", example=["2022"]),
        FilterSpec("state", "string_list", "State(s), postal code or FIPS, e.g. ['CA'].", example=["CA"]),
        FilterSpec("ST_CASE", "string_list", "Crash id(s) (unique within a year), to join accident/person/vehicle.",
                   example=["60001"]),
        FilterSpec("PER_TYP", "string_list", "Person type code(s) (person and derived tables): 1 driver, 2 passenger, "
                   "5 pedestrian, 6 bicyclist, 7 other cyclist, 8 personal conveyance (11-13 in 2020-2021).",
                   example=["5", "6"]),
        FilterSpec("INJ_SEV", "string_list", "Injury severity code(s) (person table): 4 = fatal injury (K).",
                   example=["4"]),
    ]
    contract = [
        ContractCase(
            name="california_pedestrians_killed_2014",
            filters={"table": "person", "year": ["2014"], "state": ["CA"], "PER_TYP": ["5"], "INJ_SEV": ["4"]},
            min_rows=650, max_rows=800, limit=1000,
            required_columns=["table", "year", "state", "STATE", "ST_CASE", "VEH_NO", "PER_NO", "PER_TYP", "INJ_SEV",
                              "AGE", "SEX"],
            checks=[Check("table", one_of=["person"]), Check("state", one_of=["CA"]), Check("STATE", one_of=[6]),
                    Check("PER_TYP", one_of=[5]), Check("INJ_SEV", one_of=[4]), Check("year", one_of=[2014]),
                    Check("AGE", numeric=True, min=0, max=999)],
        ),
        ContractCase(
            name="texas_crashes_2022_with_labels",
            filters={"table": "accident", "year": ["2022"], "state": ["TX"]},
            min_rows=3000, max_rows=4999, limit=5000,
            required_columns=["table", "year", "state", "STATE", "STATENAME", "ST_CASE", "FATALS", "COUNTY",
                              "LATITUDE", "LONGITUD", "MONTH", "HARM_EV", "HARM_EVNAME"],
            checks=[Check("STATENAME", one_of=["Texas"]), Check("FATALS", numeric=True, min=1, max=30),
                    Check("ST_CASE", numeric=True, min=480001, max=489999), Check("YEAR", one_of=[2022]),
                    Check("LATITUDE", numeric=True, min=25, max=100)],
            custom=lambda rows: _check_tx_2022(rows),
        ),
        ContractCase(
            name="pedestrian_cyclist_deaths_by_state_year_derived",
            filters={"table": DERIVED, "year": ["2013", "2014"], "PER_TYP": ["5", "6"]},
            min_rows=204, max_rows=204, limit=500,
            required_columns=["table", "year", "state", "STATE", "PER_TYP", "PER_TYPNAME", "fatalities", "file_status"],
            checks=[Check("table", one_of=[DERIVED]), Check("PER_TYP", one_of=[5, 6]),
                    Check("PER_TYPNAME", one_of=["Pedestrian", "Bicyclist"]), Check("file_status", one_of=["final"]),
                    Check("fatalities", numeric=True, min=0, max=1000)],
            custom=lambda rows: _check_derived_2013_2014(rows),
        ),
    ]

    # ------------------------------------------------------------------ local fetch (odc-server)

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        table = f["table"]
        avail = available_years()
        years = sorted({self._year(y, avail) for y in f.get("year", [])})
        if not years:
            if table != DERIVED:
                raise FilterError(f"table '{table}' needs `year` (one of {avail[0]}-{avail[-1]}), e.g. ['2022']")
            years = [y for y in avail if y >= MIRROR_START_YEAR]
        states = {FIPS_STATE[state_fips(s)] for s in f.get("state", [])}
        try:
            conds = {k: {int(v) for v in f[k]} for k in ("ST_CASE", "PER_TYP", "INJ_SEV") if f.get(k)}
        except ValueError:
            raise FilterError("ST_CASE, PER_TYP and INJ_SEV take numeric codes, e.g. PER_TYP ['5']") from None
        bad = [k for k in conds if k not in COND_TABLES[table]]
        if bad:
            raise FilterError(f"table '{table}' has no {bad} column; PER_TYP is in person and the derived table, "
                              "INJ_SEV in person, ST_CASE in the detail tables")
        rows: list[dict] = []
        matched = 0
        urls: list[str] = []
        status = {}
        for y in years:
            url = zip_url(y)
            urls.append(url)
            status[str(y)] = file_status(y)
            with http.download(url, cache_allowed=cache_allowed) as path:
                if table == DERIVED:
                    src: Iterable[dict] = derive_counts(records(path, "person", y, url), y, status[str(y)])
                else:
                    src = records(path, table, y, url)
                for r in src:
                    if states and r["state"] not in states:
                        continue
                    if any(r.get(k) not in v for k, v in conds.items()):
                        continue
                    matched += 1
                    if len(rows) < limit:
                        rows.append(r)
        notes = self._notes(table, status)
        if matched > len(rows):
            notes.append(f"Stopped after {limit} rows; {matched} match. Narrow the filters or raise `limit`.")
        return FetchResult(rows, urls, notes, total_available=matched, metadata=self._meta(status))

    @staticmethod
    def _year(v: str, avail: list[int]) -> int:
        try:
            y = int(v)
        except ValueError:
            raise FilterError(f"year must be a 4-digit year, got {v!r}") from None
        if y not in avail:
            raise FilterError(f"FARS has no national file for {y}; available: {avail[0]}-{avail[-1]}")
        return y

    @staticmethod
    def _notes(table: str, status: dict) -> list[str]:
        arf = sorted(y for y, s in status.items() if s == "annual_report_file")
        notes = [
            "Codes are NHTSA's FARS codes (see the FARS Analytical User's Manual, " + MANUAL_URL + "). "
            "*NAME columns are NHTSA's labels (data years 2015+). Empty fields -> null; FARS 'unknown'/'not "
            "reported' codes (e.g. AGE 998/999, LATITUDE 77.7777/88.8888/99.9999) are kept as published.",
            "librarycard drops VIN, trailer VIN and driver ZIP code columns (quasi-identifiers) and the masked "
            "CERT_NO; everything else is as NHTSA publishes it.",
        ]
        if arf:
            notes.append(f"Data year(s) {', '.join(arf)}: NHTSA's Annual Report File (first release); NHTSA replaces it "
                         "with a final file about a year later, with revisions (national death counts change by up "
                         "to a few hundred).")
        if table == DERIVED:
            notes.append("Table derived_fatalities_state_year_ptype is computed by librarycard from NHTSA's FARS "
                         "person file (count of persons with INJ_SEV = 4, by year, state and PER_TYP); it is not an "
                         "official NHTSA statistic. Cite NHTSA FARS as the data source and librarycard for the counts.")
        return notes

    @staticmethod
    def _meta(status: dict) -> dict:
        return {"file_status": status, "analytical_users_manual": MANUAL_URL,
                "bucket_listing": LISTING_URL}

    # ------------------------------------------------------------------ mirror

    mirror_partition_keys = ["table", "year", "state"]
    mirror_required = ["table"]
    mirror_semantics = {"state": "state_postal", "STATE": "state_fips", "year": "year"}
    # The derived table is one partition keyed by table alone; the Worker filters its rows on year and state.
    mirror_sparse_keys = ["year", "state"]

    def mirror_plan(self):
        from ..mirror import MirrorUnit
        years = mirror_years()
        for table in DETAIL_TABLES:
            for y in years:
                yield MirrorUnit(partition={"table": table, "year": str(y)}, filters={"table": table, "year": [str(y)]},
                                 split_by=["state"])
        yield MirrorUnit(partition={"table": DERIVED}, filters={"table": DERIVED,
                                                                "year": [str(y) for y in years]})

    def mirror_rows(self, unit):
        table = unit.filters["table"]
        years = [int(y) for y in unit.filters["year"]]
        status = {str(y): file_status(y) for y in years}
        urls = [zip_url(y) for y in years]

        def gen():
            for y, url in zip(years, urls):
                with http.download(url, cache_allowed=True) as path:
                    if table == DERIVED:
                        yield from derive_counts(records(path, "person", y, url), y, status[str(y)])
                    else:
                        yield from records(path, table, y, url)

        return gen(), urls, self._notes(table, status), self._meta(status)


def _check_tx_2022(rows: list[dict]) -> None:
    deaths = sum(r["FATALS"] for r in rows)
    # Texas 2022: 3,966 fatal crashes, 4,408 deaths in the final file (as of the 2026-04-01 re-release).
    assert 4200 <= deaths <= 4700, f"Texas 2022 FATALS sum {deaths} outside 4,200-4,700"
    assert all(r["state"] == "TX" and r["STATE"] == 48 for r in rows)


def _check_derived_2013_2014(rows: list[dict]) -> None:
    by = {}
    for r in rows:
        by[(r["year"], r["PER_TYP"])] = by.get((r["year"], r["PER_TYP"]), 0) + r["fatalities"]
    # National pedestrian deaths: 4,779 (2013), 4,910 (2014); bicyclists 747 / 723 (FARS final files).
    assert by[(2013, 5)] == 4779 and by[(2014, 5)] == 4910, by
    assert by[(2013, 6)] == 747 and by[(2014, 6)] == 723, by
    ca = {r["year"]: r["fatalities"] for r in rows if r["state"] == "CA" and r["PER_TYP"] == 5}
    assert ca == {2013: 734, 2014: 709}, ca


ADAPTER = NhtsaFars()
