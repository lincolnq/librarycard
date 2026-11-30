"""UN World Population Prospects (WPP) 2024: indicators and population by age and sex, with projection variants.
Catalog: catalog/un-world-population-prospects.yaml

Publisher: UN DESA Population Division. The WPP site (https://population.un.org/wpp/) is an Angular app; the download
page is rendered from https://population.un.org/wpp/assets/downloads.json, which lists every file. The CSV files are
gzip-compressed and live under
  https://population.un.org/wpp/assets/Excel Files/1_Indicator (Standard)/CSV_FILES/<name>.csv.gz
(space and parentheses in the path; we percent-encode spaces). Files used (WPP2024, released 11 July 2024, files dated
13 Dec 2024):

  table                  files
  indicators             WPP2024_Demographic_Indicators_Medium.csv.gz (16.6 MB gz, 84k rows, 1950-2101)
                         WPP2024_Demographic_Indicators_OtherVariants.csv.gz (75 MB, 663k rows, 2024-2101)
  population_single_age  WPP2024_PopulationBySingleAgeSex_Medium_1950-2023.csv.gz (62 MB, 4.1M rows)
                         WPP2024_PopulationBySingleAgeSex_Medium_2024-2100.csv.gz (67 MB, 4.3M rows)
  population_age5        WPP2024_PopulationByAge5GroupSex_Medium.csv.gz (30 MB, 1.8M rows)
                         WPP2024_PopulationByAge5GroupSex_OtherVariants.csv.gz (231 MB, 13.4M rows)

Layout: UTF-8 with BOM, comma separated. Identifier columns SortOrder, LocID, Notes, ISO3_code, ISO2_code, SDMX_code,
LocTypeID, LocTypeName, ParentID, Location, VarID, Variant, Time (+ MidPeriod, AgeGrp, AgeGrpStart, AgeGrpSpan for the
age files), then values. 555 locations: 237 countries/areas plus World, SDG/geographic regions, income groups and
many special aggregates (which have empty ISO3_code and LocTypeName). Each file is ordered so that every location's
rows are contiguous, which lets a local fetch stop reading once it has passed the requested locations.
Empty cells are missing values (e.g. Pop1Jan-only rows for 2101, rates for tiny areas); we return null.
Variant names are not spelled the same in every file (VarID 19 is "Accelerated ABR decline with rec" in the
indicators file and "Accelarated ABR decline w/rec." in the age files); filter on VarID to be safe.

Interim update (released 19 Jan 2026): WPP2024_CSV_files_update.zip in the same folder holds corrected Medium-variant
rows for Togo only (LocID 768). We substitute them for the original Togo rows (matched on LocID, VarID, Time, AgeGrp)
and set InterimUpdate=true on those rows. Aggregates containing Togo and Togo's other variants were not revised.

The next revision has been postponed to 11 July 2027 (per the download page). File names carry the revision year, so
a new revision means updating REVISION and the file names below.
"""

from __future__ import annotations

import csv
import gzip
import io
import zipfile
from typing import Iterator
from urllib.parse import quote

from .. import http
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

REVISION = "WPP2024"
BASE = "https://population.un.org/wpp/assets/Excel Files/1_Indicator (Standard)/"
DOWNLOADS_JSON = "https://population.un.org/wpp/assets/downloads.json"
TOGO = 768


def file_url(name: str) -> str:
    return quote(BASE + name, safe=":/()")


UPDATE_ZIP = file_url(f"{REVISION}_CSV_files_update.zip")

# Per table: list of (file, variants it holds ("medium" | "other"), first year, last year, update member or None).
FILES: dict[str, list[tuple[str, str, int, int, str | None]]] = {
    "indicators": [
        (f"CSV_FILES/{REVISION}_Demographic_Indicators_Medium.csv.gz", "medium", 1950, 2101,
         f"{REVISION}_Demographic_Indicators_Medium_Update.csv"),
        (f"CSV_FILES/{REVISION}_Demographic_Indicators_OtherVariants.csv.gz", "other", 2024, 2101, None),
    ],
    "population_single_age": [
        (f"CSV_FILES/{REVISION}_PopulationBySingleAgeSex_Medium_1950-2023.csv.gz", "medium", 1950, 2023,
         f"{REVISION}_PopulationBySingleAgeSex_Medium_Update.csv"),
        (f"CSV_FILES/{REVISION}_PopulationBySingleAgeSex_Medium_2024-2100.csv.gz", "medium", 2024, 2100,
         f"{REVISION}_PopulationBySingleAgeSex_Medium_Update.csv"),
    ],
    "population_age5": [
        (f"CSV_FILES/{REVISION}_PopulationByAge5GroupSex_Medium.csv.gz", "medium", 1950, 2100,
         f"{REVISION}_PopulationByAge5GroupSex_Medium_Update.csv"),
        (f"CSV_FILES/{REVISION}_PopulationByAge5GroupSex_OtherVariants.csv.gz", "other", 2024, 2100, None),
    ],
}
TABLES = list(FILES)

ID_COLS = ["SortOrder", "LocID", "Notes", "ISO3_code", "ISO2_code", "SDMX_code", "LocTypeID", "LocTypeName",
           "ParentID", "Location", "VarID", "Variant", "Time"]
INT_COLS = {"SortOrder", "LocID", "LocTypeID", "ParentID", "VarID", "Time", "AgeGrpStart", "AgeGrpSpan"}
STR_COLS = {"Notes", "ISO3_code", "ISO2_code", "SDMX_code", "LocTypeName", "Location", "Variant", "AgeGrp"}
REQUIRED_COLS = {
    "indicators": ["TPopulation1July", "TFR", "LEx", "Q5", "IMR", "NetMigrations"],
    "population_single_age": ["AgeGrp", "AgeGrpStart", "PopMale", "PopFemale", "PopTotal"],
    "population_age5": ["AgeGrp", "AgeGrpStart", "PopMale", "PopFemale", "PopTotal"],
}

LABELS = {
    "table": "librarycard table name: indicators, population_single_age or population_age5",
    "LocID": "UN M49 numeric location code (equals ISO 3166-1 numeric for countries)",
    "Location": "Location name as published by the UN Population Division",
    "VarID": "Projection variant id (2 = Medium; 3 High; 4 Low; 5 Constant fertility; 6 Instant replacement; "
             "7 Zero migration; 8 Constant mortality; 9 No change; 10 Momentum; 16 Instant replacement zero migration; "
             "17 No fertility below age 18; 18 Accelerated ABR decline; 19 Accelerated ABR decline with recovery; "
             "202 Median PI; 203 Upper 80 PI; 204 Lower 80 PI; 206 Upper 95 PI; 207 Lower 95 PI; 208 Mean)",
    "Time": "Year (estimates 1950-2023, projections 2024-2100; 2101 rows carry only TPopulation1Jan)",
    "MidPeriod": "Mid-point of the period (Time + 0.5)",
    "AgeGrp": "Age group label (single years 0..99 and '100+', or 5-year groups '0-4'..'95-99' and '100+')",
    "PopMale": "Male population, as of 1 July (thousands)",
    "PopFemale": "Female population, as of 1 July (thousands)",
    "PopTotal": "Total population, as of 1 July (thousands)",
    "InterimUpdate": "true if the row comes from the January 2026 interim update (Togo, Medium variant)",
    "TPopulation1Jan": "Total Population, as of 1 January (thousands)",
    "TPopulation1July": "Total Population, as of 1 July (thousands)",
    "TPopulationMale1July": "Male Population, as of 1 July (thousands)",
    "TPopulationFemale1July": "Female Population, as of 1 July (thousands)",
    "PopDensity": "Population Density, as of 1 July (persons per square km)",
    "PopSexRatio": "Population Sex Ratio, as of 1 July (males per 100 females)",
    "MedianAgePop": "Median Age, as of 1 July (years)",
    "NatChange": "Natural Change, Births minus Deaths (thousands)",
    "NatChangeRT": "Rate of Natural Change (per 1,000 population)",
    "PopChange": "Population Change (thousands)",
    "PopGrowthRate": "Population Growth Rate (percentage)",
    "DoublingTime": "Population Annual Doubling Time (years)",
    "Births": "Births (thousands)",
    "Births1519": "Births by women aged 15 to 19 (thousands)",
    "CBR": "Crude Birth Rate (births per 1,000 population)",
    "TFR": "Total Fertility Rate (live births per woman)",
    "NRR": "Net Reproduction Rate (surviving daughters per woman)",
    "MAC": "Mean Age Childbearing (years)",
    "SRB": "Sex Ratio at Birth (males per 100 female births)",
    "Deaths": "Total Deaths (thousands)",
    "DeathsMale": "Male Deaths (thousands)",
    "DeathsFemale": "Female Deaths (thousands)",
    "CDR": "Crude Death Rate (deaths per 1,000 population)",
    "LEx": "Life Expectancy at Birth, both sexes (years)",
    "LExMale": "Male Life Expectancy at Birth (years)",
    "LExFemale": "Female Life Expectancy at Birth (years)",
    "LE15": "Life Expectancy at Age 15, both sexes (years)",
    "LE15Male": "Male Life Expectancy at Age 15 (years)",
    "LE15Female": "Female Life Expectancy at Age 15 (years)",
    "LE65": "Life Expectancy at Age 65, both sexes (years)",
    "LE65Male": "Male Life Expectancy at Age 65 (years)",
    "LE65Female": "Female Life Expectancy at Age 65 (years)",
    "LE80": "Life Expectancy at Age 80, both sexes (years)",
    "LE80Male": "Male Life Expectancy at Age 80 (years)",
    "LE80Female": "Female Life Expectancy at Age 80 (years)",
    "InfantDeaths": "Infant Deaths, under age 1 (thousands)",
    "IMR": "Infant Mortality Rate (infant deaths per 1,000 live births)",
    "LBsurvivingAge1": "Live births Surviving to Age 1 (thousands)",
    "Under5Deaths": "Deaths under age 5 (thousands)",
    "Q5": "Under-five Mortality Rate (deaths under age 5 per 1,000 live births)",
    "Q0040": "Mortality before Age 40, both sexes (deaths under age 40 per 1,000 live births)",
    "Q0040Male": "Male mortality before Age 40 (deaths under age 40 per 1,000 male live births)",
    "Q0040Female": "Female mortality before Age 40 (deaths under age 40 per 1,000 female live births)",
    "Q0060": "Mortality before Age 60, both sexes (deaths under age 60 per 1,000 live births)",
    "Q0060Male": "Male mortality before Age 60 (deaths under age 60 per 1,000 male live births)",
    "Q0060Female": "Female mortality before Age 60 (deaths under age 60 per 1,000 female live births)",
    "Q1550": "Mortality between Age 15 and 50, both sexes (deaths under age 50 per 1,000 alive at age 15)",
    "Q1550Male": "Male mortality between Age 15 and 50 (deaths under age 50 per 1,000 males alive at age 15)",
    "Q1550Female": "Female mortality between Age 15 and 50 (deaths under age 50 per 1,000 females alive at age 15)",
    "Q1560": "Mortality between Age 15 and 60, both sexes (deaths under age 60 per 1,000 alive at age 15)",
    "Q1560Male": "Male mortality between Age 15 and 60 (deaths under age 60 per 1,000 males alive at age 15)",
    "Q1560Female": "Female mortality between Age 15 and 60 (deaths under age 60 per 1,000 females alive at age 15)",
    "NetMigrations": "Net Number of Migrants (thousands)",
    "CNMR": "Net Migration Rate (per 1,000 population)",
}

METADATA = {
    "revision": REVISION,
    "variable_labels": LABELS,
    "definitions": "https://population.un.org/wpp/definition-of-projection-scenarios",
    "methodology": "https://population.un.org/wpp/assets/Files/WPP2024_Methodology.pdf",
}


def _typed(header: list[str], rec: list[str]) -> dict:
    out = {}
    for k, v in zip(header, rec):
        if v == "":
            out[k] = None
        elif k in STR_COLS:
            out[k] = v
        elif k in INT_COLS:
            try:
                out[k] = int(v)
            except ValueError:
                out[k] = int(float(v))
        else:
            try:
                out[k] = float(v)
            except ValueError:
                out[k] = v
    return out


class _StreamReader(io.RawIOBase):
    """File-like view over an iterator of byte chunks (for gzip.GzipFile)."""

    def __init__(self, chunks: Iterator[bytes]):
        self.chunks, self.buf = chunks, b""

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not self.buf:
            try:
                self.buf = next(self.chunks)
            except StopIteration:
                return 0
        n = min(len(b), len(self.buf))
        b[:n] = self.buf[:n]
        self.buf = self.buf[n:]
        return n

    def close(self) -> None:
        close = getattr(self.chunks, "close", None)
        if close:
            close()
        super().close()


def _stream_csv(url: str) -> Iterator[tuple[list[str], list[str]]]:
    """Yield (header, record) from a remote .csv.gz without storing it."""
    raw = _StreamReader(http.iter_bytes(url))
    try:
        with gzip.GzipFile(fileobj=io.BufferedReader(raw, 1 << 20)) as gz:
            text = io.TextIOWrapper(gz, encoding="utf-8-sig", newline="")
            reader = csv.reader(text)
            header = next(reader, None)
            require(header is not None and "LocID" in header and "Time" in header,
                    f"{url}: expected a WPP CSV header with LocID and Time, got {header and header[:10]}")
            for rec in reader:
                if rec:
                    yield header, rec
    except (OSError, EOFError, gzip.BadGzipFile) as e:
        raise http.SourceError(f"{url}: could not read gzip CSV ({e})", kind="parse", url=url) from e
    finally:
        raw.close()


_update_cache: dict[str, dict] = {}


def _update_rows(member: str, cache_allowed: bool) -> dict:
    """Interim-update rows for one file, keyed by (LocID, VarID, Time, AgeGrp)."""
    if member in _update_cache:
        return _update_cache[member]
    out: dict = {}
    with http.download(UPDATE_ZIP, cache_allowed=cache_allowed, max_age_s=30 * 86400) as p:
        with zipfile.ZipFile(p) as zf:
            names = zf.namelist()
            require(member in names, f"{UPDATE_ZIP}: member {member} missing; members: {names}")
            with zf.open(member) as fh:
                reader = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline=""))
                header = next(reader)
                for rec in reader:
                    if not rec:
                        continue
                    row = _typed(header, rec)
                    out[(row["LocID"], row["VarID"], row["Time"], row.get("AgeGrp"))] = row
    require(bool(out), f"{UPDATE_ZIP}: {member} is empty")
    _update_cache[member] = out
    return out


def _variant_sets(variants: list[str] | None) -> tuple[bool, bool]:
    """Which files (medium, other) a variant filter needs."""
    if not variants:
        return True, True
    med = any(v.lower() in ("medium", "2") for v in variants)
    oth = any(v.lower() not in ("medium", "2") for v in variants)
    return med, oth


class UnWorldPopulationProspects(SourceAdapter):
    source_id = "un-world-population-prospects"
    version = "1.0.0"
    usage = ("Pick a `table`: indicators (one row per location x variant x year: population, growth, fertility, "
             "life expectancy, infant/child/adult mortality, migration), population_single_age (Medium variant, "
             "one row per location x year x single age 0..100+, male/female/total in thousands) or population_age5 "
             "(5-year age groups, all projection variants). Filter `location` by ISO3 code, M49 LocID or exact name "
             "(aggregates such as 'World' or 'Sub-Saharan Africa' have no ISO3 code). Population counts are in "
             "thousands. Years 2024+ are projections; Medium (VarID 2) is the main projection, other variants exist "
             "only for 2024+.")
    filters = [
        FilterSpec("table", "string", "Which table to read.", required=True, enum=TABLES, example="indicators"),
        FilterSpec("location", "string_list",
                   "Locations: ISO3 code (NGA), ISO2 code, UN M49 LocID (566) or exact name ('World', "
                   "'Sub-Saharan Africa'). Strongly recommended: without it a local fetch reads whole files.",
                   example=["NGA"]),
        FilterSpec("variant", "string_list",
                   "Projection variants by name or VarID, e.g. ['Medium'] or ['2','3','4']. Default: all in the table.",
                   example=["Medium"]),
        FilterSpec("year_from", "integer", "First year (Time), 1950-2101.", example=2020),
        FilterSpec("year_to", "integer", "Last year (Time), 1950-2101.", example=2030),
        FilterSpec("age", "string_list", "Age groups (AgeGrp) for the population tables, e.g. ['0','1'] or ['15-19'].",
                   example=["15-19"]),
    ]
    contract = [
        ContractCase(
            name="world_tfr_2100_by_variant",
            filters={"table": "indicators", "location": ["World"], "variant": ["Medium", "High", "Low"],
                     "year_from": 2100, "year_to": 2100},
            min_rows=3, max_rows=3,
            required_columns=["LocID", "Location", "VarID", "Variant", "Time", "TPopulation1July", "TFR", "LEx"],
            checks=[Check("LocID", one_of=[900]), Check("TFR", numeric=True, min=1.0, max=3.0),
                    Check("TPopulation1July", numeric=True, min=5_000_000, max=16_000_000),
                    Check("LEx", numeric=True, min=70, max=90)],
            limit=10,
            custom=lambda rows: _check_variant_order(rows),
        ),
        ContractCase(
            name="burundi_single_age_2000",
            filters={"table": "population_single_age", "location": ["BDI"], "year_from": 2000, "year_to": 2000},
            min_rows=101, max_rows=101,
            required_columns=["ISO3_code", "Time", "AgeGrp", "AgeGrpStart", "PopMale", "PopFemale", "PopTotal"],
            checks=[Check("ISO3_code", one_of=["BDI"]), Check("PopTotal", numeric=True, min=0, max=500),
                    Check("AgeGrpStart", numeric=True, min=0, max=100)],
            limit=200,
            custom=lambda rows: _check_total(rows, 5_500, 7_500),
        ),
        ContractCase(
            name="togo_age5_2022_interim_update",
            filters={"table": "population_age5", "location": ["TGO"], "variant": ["Medium"],
                     "year_from": 2022, "year_to": 2022},
            min_rows=21, max_rows=21,
            required_columns=["LocID", "AgeGrp", "PopTotal", "InterimUpdate"],
            checks=[Check("LocID", one_of=[768]), Check("InterimUpdate", one_of=[True])],
            limit=50,
            # The update cut Togo's 2022 population from ~9.1 million to the census-consistent ~8.2-8.6 million.
            custom=lambda rows: _check_total(rows, 7_800, 8_900),
        ),
    ]

    def _files(self, f: dict) -> list[tuple[str, str, int, int, str | None]]:
        want_med, want_oth = _variant_sets(f.get("variant"))
        y0, y1 = f.get("year_from", 0), f.get("year_to", 9999)
        if y0 > y1:
            raise FilterError("year_from must be <= year_to")
        out = []
        for spec in FILES[f["table"]]:
            name, kind, a, b, _ = spec
            if (kind == "medium" and not want_med) or (kind == "other" and not want_oth):
                continue
            if b < y0 or a > y1:
                continue
            out.append(spec)
        return out

    def _rows(self, f: dict, cache_allowed: bool, limit: int | None, urls: list[str], notes: list[str]) -> Iterator[dict]:
        table = f["table"]
        if f.get("age") and table == "indicators":
            raise FilterError("the age filter applies only to population_single_age and population_age5")
        locs = {s.strip().upper() for s in f.get("location") or [] if s.strip()}
        variants = {s.strip().lower() for s in f.get("variant") or []}
        ages = {s.strip() for s in f.get("age") or []}
        y0, y1 = f.get("year_from"), f.get("year_to")
        n = 0
        for name, _kind, first, last, member in self._files(f):
            url = file_url(name)
            urls.append(url)
            upd = _update_rows(member, cache_allowed) if member else {}
            if upd and UPDATE_ZIP not in urls:
                urls.append(UPDATE_ZIP)
            used: set = set()
            matched_locs: set[int] = set()
            matched_tokens: set[str] = set()
            current = None
            header_checked = False
            for header, rec in _stream_csv(url):
                if not header_checked:
                    missing = [c for c in ID_COLS + REQUIRED_COLS[table] if c not in header]
                    require(not missing, f"{url}: missing expected columns {missing}")
                    iL, i3, i2, iN = (header.index(c) for c in ("LocID", "ISO3_code", "ISO2_code", "Location"))
                    header_checked = True
                loc = rec[iL]
                if loc != current:
                    # Rows of one location are contiguous: stop once every requested location has been read.
                    if locs and current is not None and matched_tokens >= locs and int(current) in matched_locs:
                        break
                    current = loc
                if locs:
                    hit = {t for t in (rec[i3].upper(), rec[i2].upper(), loc, rec[iN].upper()) if t in locs}
                    if not hit:
                        continue
                    matched_tokens |= hit
                    matched_locs.add(int(loc))
                row = _typed(header, rec)
                if variants and str(row["VarID"]) not in variants and (row["Variant"] or "").lower() not in variants:
                    continue
                if (y0 is not None and row["Time"] < y0) or (y1 is not None and row["Time"] > y1):
                    continue
                if ages and row.get("AgeGrp") not in ages:
                    continue
                if upd and row["LocID"] == TOGO:
                    key = (row["LocID"], row["VarID"], row["Time"], row.get("AgeGrp"))
                    if key in upd:
                        used.add(key)
                        row = dict(upd[key])
                        row["InterimUpdate"] = True
                out = {"table": table, **row}
                out.setdefault("InterimUpdate", False)
                yield out
                n += 1
                if limit is not None and n >= limit:
                    return
            if upd and not locs and not variants and y0 is None and y1 is None and not ages:
                # Whole-file read (mirror): every update row inside this file's year range must have replaced one.
                left = [k for k in upd if k not in used and first <= k[2] <= last]
                require(not left, f"{len(left)} interim-update rows for {name} matched no original row, e.g. {left[:3]}")

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        urls: list[str] = []
        notes: list[str] = []
        if not f.get("location"):
            notes.append("No location filter: rows are returned in file order (aggregates first) until the limit.")
        rows = list(self._rows(f, cache_allowed, limit, urls, notes))
        if f.get("location") and not rows:
            notes.append("No rows matched: location must be an ISO3/ISO2 code, a UN M49 LocID or the exact WPP name "
                         "(e.g. 'United Republic of Tanzania', 'Türkiye', 'Viet Nam').")
        notes.append(f"{REVISION} (UN DESA Population Division). Population and counts in thousands. Years 2024+ "
                     "are projections.")
        if any(r.get("InterimUpdate") for r in rows):
            notes.append("Togo Medium-variant rows come from the 19 January 2026 interim update (InterimUpdate=true).")
        return FetchResult(rows, urls, notes, metadata=METADATA)

    # ------------------------------------------------------------------ mirror
    mirror_partition_keys = ["table", "LocID", "ISO3_code", "Location"]
    mirror_required = ["table"]

    def mirror_plan(self):
        from ..mirror import MirrorUnit
        for t in TABLES:
            yield MirrorUnit(partition={"table": t}, filters={"table": t}, split_by=["LocID", "ISO3_code", "Location"])

    def mirror_rows(self, unit):
        f = self.validate_filters(unit.filters)
        urls: list[str] = [file_url(spec[0]) for spec in self._files(f)] + [UPDATE_ZIP]
        notes = [f"{REVISION} (UN DESA Population Division). Population and counts in thousands. Years 2024+ are "
                 "projections. Togo Medium-variant rows come from the 19 January 2026 interim update "
                 "(InterimUpdate=true)."]
        return self._rows(f, True, None, [], []), urls, notes, METADATA


def _check_total(rows: list[dict], lo: float, hi: float) -> None:
    total = sum(r["PopTotal"] or 0 for r in rows)
    assert lo <= total <= hi, f"sum of PopTotal {total:.0f} thousand outside [{lo}, {hi}]"


def _check_variant_order(rows: list[dict]) -> None:
    tfr = {r["VarID"]: r["TFR"] for r in rows}
    assert set(tfr) == {2, 3, 4}, f"expected VarIDs 2,3,4, got {sorted(tfr)}"
    assert tfr[4] < tfr[2] < tfr[3], f"expected Low < Medium < High TFR in 2100, got {tfr}"


ADAPTER = UnWorldPopulationProspects()
