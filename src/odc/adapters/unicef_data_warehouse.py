"""UNICEF Data Warehouse (SDMX REST API). Catalog: catalog/unicef-data-warehouse.yaml

API: https://sdmx.data.unicef.org/ws/public/sdmxapi/rest (Fusion Registry, SDMX 2.1 REST).
- Data: ``/data/UNICEF,<DATAFLOW>,1.0/<key>?format=csv&labels=both&startPeriod=Y&endPeriod=Y``. ``<key>`` has one
  dot-separated slot per dimension of the dataflow's DSD (order from ``/dataflow/UNICEF/<DF>/1.0?references=datastructure``);
  several codes in a slot are joined with ``+``; an empty slot is a wildcard. No matching data -> HTTP 404 (XML error).
- Areas present in a dataflow: ``/availableconstraint/UNICEF,<DF>,1.0/all/all/REF_AREA?format=sdmx-json``
  (REF_AREA_PARENT for the sub-national dataflows, which have that dimension).
- ``labels=both`` puts a label column after each coded column (header "Geographic area" after "REF_AREA").
  We rename each label column to ``<CODE COLUMN>_label`` (REF_AREA_label, INDICATOR_label, SEX_label, ...).

Row grain: one observation = dataflow x REF_AREA x INDICATOR x the dataflow's disaggregation dimensions (SEX, AGE,
WEALTH_QUINTILE, RESIDENCE, ...) x TIME_PERIOD. Columns differ by dataflow; publisher names are kept. Added columns:
``dataflow`` and ``country`` (REF_AREA for national dataflows, where it is an ISO3 code or a regional aggregate such
as UNICEF_ESA; REF_AREA_PARENT, the ISO3 country, for the sub-national dataflows, whose REF_AREA codes look like
'KEN-1-3_1' or 'KEN001_2014_DHS').
OBS_VALUE / LOWER_BOUND / UPPER_BOUND are numbers; non-numeric OBS_VALUE strings such as '<100' (HIV estimates)
become null with the original in OBS_VALUE_TEXT.

Scope: DATAFLOWS below — UNICEF's own and UNICEF-led inter-agency indicator groups, which UNICEF publishes under
CC BY 3.0 IGO. Relays of other agencies' databases (WHO GHE cause of death, UIS education SDG, UN WPP demography,
migration, economic) are excluded; see evidence/licenses/unicef-data-warehouse/NOTES.md.
Mirror: one unit per dataflow x batch of countries (DATAFLOWS gives the batch size), split by ``country`` ->
partitions dataflow x country.
"""

from __future__ import annotations

import csv
import functools
import re

import httpx

from .. import http
from ..http import SourceError
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

BASE = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest"
AGENCY = "UNICEF"
VERSION = "1.0"

# dataflow id -> (description, areas per mirror unit)
DATAFLOWS: dict[str, tuple[str, int]] = {
    "CME": ("Child mortality (UN IGME estimates: under-five, infant, neonatal mortality, stillbirths)", 25),
    "CME_SUBNATIONAL": ("Child mortality, sub-national (admin1/admin2) estimates", 10),
    "IMMUNISATION": ("Immunisation coverage (WHO/UNICEF estimates of national immunization coverage, WUENIC)", 60),
    "NUTRITION": ("Nutrition: stunting, wasting, overweight, low birthweight, breastfeeding, anaemia, micronutrients", 8),
    "MNCH": ("Maternal, newborn and child health: antenatal care, skilled birth attendance, care-seeking, diarrhoea/ARI treatment", 15),
    "HIV_AIDS": ("HIV/AIDS among children, adolescents and women (UNAIDS-based estimates, survey indicators)", 15),
    "WASH_HOUSEHOLDS": ("Water, sanitation and hygiene in households (WHO/UNICEF JMP)", 25),
    "WASH_HOUSEHOLD_SUBNAT": ("WASH in households, sub-national (JMP)", 10),
    "WASH_SCHOOLS": ("WASH in schools (JMP)", 40),
    "WASH_HEALTHCARE_FACILITY": ("WASH in health-care facilities (JMP)", 40),
    "EDUCATION": ("Education access and completion from household surveys (attendance, completion, out-of-school)", 40),
    "ECD": ("Early childhood development (ECDI, early learning, care practices)", 60),
    "PT": ("Child protection: birth registration, violent discipline, child labour, violence", 40),
    "PT_CM": ("Child marriage", 40),
    "PT_FGM": ("Female genital mutilation", 80),
    "CHLD_PVTY": ("Child poverty (monetary and multidimensional)", 40),
    "SOC_PROTECTION": ("Social protection coverage for children", 300),
    "GENDER": ("Gender-related indicators for women and girls", 60),
    "FUNCTIONAL_DIFF": ("Children with functional difficulties (disability)", 300),
    "WT": ("Transition to work (adolescents and youth)", 300),
}
SUBNATIONAL = {"CME_SUBNATIONAL", "WASH_HOUSEHOLD_SUBNAT"}
NUMERIC = ("OBS_VALUE", "LOWER_BOUND", "UPPER_BOUND")
_CODE_RE = re.compile(r"^[A-Za-z0-9_\-]{1,60}$")
_ID_HEADER = re.compile(r"^[A-Z0-9_]+$")


def _num(v: str):
    try:
        return float(v)
    except ValueError:
        return None


def area_dim(df: str) -> str:
    """The dimension that identifies the country: REF_AREA_PARENT for sub-national dataflows, else REF_AREA."""
    return "REF_AREA_PARENT" if df in SUBNATIONAL else "REF_AREA"


@functools.lru_cache(maxsize=64)
def dimensions(df: str) -> tuple[str, ...]:
    url = f"{BASE}/dataflow/{AGENCY}/{df}/{VERSION}"
    data = http.get_json(url, params={"references": "datastructure", "format": "sdmx-json"})
    try:
        dims = data["data"]["dataStructures"][0]["dataStructureComponents"]["dimensionList"]["dimensions"]
    except (KeyError, IndexError, TypeError):
        raise SourceError(f"{url}: no DSD dimension list in structure response", kind="schema", url=url) from None
    ids = tuple(d["id"] for d in dims)
    require(area_dim(df) in ids and "INDICATOR" in ids, f"{df}: DSD lacks {area_dim(df)}/INDICATOR; got {ids}")
    return ids


@functools.lru_cache(maxsize=64)
def areas(df: str) -> tuple[str, ...]:
    """Country/area codes (area_dim) that have data in a dataflow (actual content constraint)."""
    dim = area_dim(df)
    url = f"{BASE}/availableconstraint/{AGENCY},{df},{VERSION}/all/all/{dim}"
    data = http.get_json(url, params={"format": "sdmx-json"})
    try:
        kv = data["data"]["contentConstraints"][0]["cubeRegions"][0]["keyValues"]
        vals = next(k["values"] for k in kv if k["id"] == dim)
    except (KeyError, IndexError, TypeError, StopIteration):
        raise SourceError(f"{url}: no {dim} values in availableconstraint response", kind="schema", url=url) from None
    return tuple(sorted(vals))


def _check_kenya_u5mr(rows: list[dict]) -> None:
    tot = [r for r in rows if r.get("SEX") == "_T" and r.get("WEALTH_QUINTILE") == "_T"
           and r["TIME_PERIOD"] == "2015" and r.get("DATA_SOURCE") == "UN_IGME"]
    assert tot, "no UN IGME total row for Kenya 2015"
    assert 35 < tot[0]["OBS_VALUE"] < 70, tot[0]["OBS_VALUE"]


class UnicefDataWarehouse(SourceAdapter):
    source_id = "unicef-data-warehouse"
    version = "1.0.0"
    usage = ("One row per observation: dataflow (indicator group) x REF_AREA x INDICATOR x the group's disaggregations "
             "(SEX, AGE, WEALTH_QUINTILE, RESIDENCE, ...; '_T' = total) x TIME_PERIOD, with OBS_VALUE and, where published, "
             "LOWER_BOUND/UPPER_BOUND, DATA_SOURCE and footnotes. Each coded column has a *_label column (INDICATOR_label, "
             "REF_AREA_label). Always filter `dataflow` (e.g. CME = child mortality, IMMUNISATION, NUTRITION, WASH_HOUSEHOLDS, "
             "EDUCATION, PT = child protection) and `country` (ISO3, e.g. KEN; regional aggregates such as UNICEF_ESA also work); "
             "add `indicator` codes (e.g. CME_MRY0T4 = under-five mortality rate) or search INDICATOR_label. Several rows "
             "per year are normal: CME and NUTRITION include source-level survey points next to the modelled estimate "
             "(check DATA_SOURCE / OBS_STATUS). Sub-national dataflows (CME_SUBNATIONAL, WASH_HOUSEHOLD_SUBNAT) use their own "
             "indicator codes (e.g. MRY0T4) and, for CME, TIME_PERIOD as YYYY-MM.")
    filters = [
        FilterSpec("dataflow", "string", "Indicator group (SDMX dataflow id).", required=True,
                   enum=sorted(DATAFLOWS), example="CME"),
        FilterSpec("country", "string_list", "ISO3 country codes (or UNICEF/SDG region codes); for sub-national "
                   "dataflows, the country whose admin areas you want.", example=["KEN"]),
        FilterSpec("indicator", "string_list", "INDICATOR codes, e.g. CME_MRY0T4 (under-five mortality), IM_DTP3, "
                   "NT_ANT_HAZ_NE2 (stunting), WS_PPL_W-SM (safely managed drinking water).", example=["CME_MRY0T4"]),
        FilterSpec("year_from", "integer", "First year (SDMX startPeriod).", example=2010),
        FilterSpec("year_to", "integer", "Last year (SDMX endPeriod).", example=2023),
    ]
    contract = [
        ContractCase(
            name="kenya_under5_mortality_2015",
            filters={"dataflow": "CME", "country": ["KEN"], "indicator": ["CME_MRY0T4"], "year_from": 2015, "year_to": 2015},
            min_rows=1,
            required_columns=["dataflow", "country", "REF_AREA", "REF_AREA_label", "INDICATOR", "INDICATOR_label",
                              "SEX", "TIME_PERIOD", "OBS_VALUE", "LOWER_BOUND", "UPPER_BOUND"],
            checks=[Check("REF_AREA", one_of=["KEN"]), Check("OBS_VALUE", numeric=True, min=10, max=150),
                    Check("INDICATOR", one_of=["CME_MRY0T4"])],
            custom=_check_kenya_u5mr,
            limit=200,
        ),
        ContractCase(
            name="kenya_dtp3_2019",
            filters={"dataflow": "IMMUNISATION", "country": ["KEN"], "indicator": ["IM_DTP3"], "year_from": 2019, "year_to": 2019},
            min_rows=1, max_rows=5,
            required_columns=["REF_AREA", "INDICATOR", "TIME_PERIOD", "OBS_VALUE", "DATA_SOURCE"],
            checks=[Check("OBS_VALUE", numeric=True, min=60, max=100), Check("TIME_PERIOD", one_of=["2019"])],
            limit=20,
        ),
        ContractCase(
            name="kenya_subnational_child_mortality",
            filters={"dataflow": "CME_SUBNATIONAL", "country": ["KEN"], "indicator": ["MRY0T4"], "year_from": 2010, "year_to": 2010},
            min_rows=5,
            required_columns=["country", "REF_AREA", "REF_AREA_label", "ADMIN_LEVEL", "OBS_VALUE"],
            checks=[Check("country", one_of=["KEN"]), Check("REF_AREA", regex=r"KEN.*"), Check("ADMIN_LEVEL", one_of=["1", "2"]),
                    Check("OBS_VALUE", numeric=True, min=0, max=400)],
            limit=500,
        ),
    ]

    # ------------------------------------------------------------------ fetch
    def _key(self, df: str, countries: list[str], indicators: list[str]) -> str:
        dims = dimensions(df)
        slots = [""] * len(dims)
        slots[dims.index(area_dim(df))] = "+".join(countries)
        slots[dims.index("INDICATOR")] = "+".join(indicators)
        key = ".".join(slots)
        return key if key.strip(".") else "all"

    def _rows(self, df: str, f: dict, cache_allowed: bool, limit: int | None):
        countries = [c.strip().upper() for c in f.get("country") or []]
        indicators = [i.strip() for i in f.get("indicator") or []]
        bad = [x for x in countries + indicators if not _CODE_RE.match(x)]
        if bad:
            raise FilterError(f"country/indicator must be codes like 'KEN' / 'CME_MRY0T4'; got {bad}")
        url = f"{BASE}/data/{AGENCY},{df},{VERSION}/{self._key(df, countries, indicators)}"
        params = {"format": "csv", "labels": "both"}
        if "year_from" in f:
            params["startPeriod"] = str(f["year_from"])
        if "year_to" in f:
            params["endPeriod"] = str(f["year_to"])
        full = str(httpx.URL(url, params=params))
        rows: list[dict] = []
        matched = 0
        cdim = area_dim(df)
        try:
            with http.download(url, params=params, cache_allowed=cache_allowed, max_age_s=2 * 86400) as path:
                with http.open_text(path, encoding="utf-8-sig") as fh:
                    reader = csv.reader(fh)
                    header = next(reader, None)
                    require(bool(header) and "REF_AREA" in header and "OBS_VALUE" in header and "TIME_PERIOD" in header,
                            f"{full}: CSV header lacks REF_AREA/OBS_VALUE/TIME_PERIOD; got {(header or [])[:8]}")
                    names: list[str] = []
                    for i, h in enumerate(header):
                        if _ID_HEADER.match(h) or i == 0:
                            names.append(h)
                        else:
                            prev = next(n for n in reversed(names) if not n.endswith("_label"))
                            names.append(f"{prev}_label")
                    for raw in reader:
                        if not raw:
                            continue
                        matched += 1
                        if limit is not None and len(rows) >= limit:
                            continue
                        r: dict = {"dataflow": df, "country": None}
                        for n, v in zip(names, raw):
                            v = v.strip()
                            if n in NUMERIC:
                                num = _num(v) if v else None
                                if n == "OBS_VALUE" and v and num is None:
                                    r["OBS_VALUE_TEXT"] = v
                                r[n] = num
                            else:
                                r[n] = v or None
                        r["country"] = r.get(cdim)
                        rows.append(r)
        except SourceError as e:
            if e.status == 404:  # SDMX "No data for data query"
                return [], [full], 0
            raise
        return rows, [full], matched

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        df = f["dataflow"]
        rows, urls, matched = self._rows(df, f, cache_allowed, limit)
        notes = [f"UNICEF Data Warehouse dataflow {df}: {DATAFLOWS[df][0]}.",
                 "Codes are SDMX ids ('_T' = total); *_label columns hold UNICEF's English labels. Non-numeric OBS_VALUE "
                 "strings (e.g. '<100') are null with the original in OBS_VALUE_TEXT."]
        if not rows:
            notes.append("No observations matched (UNICEF's API answers 404 'No data' for empty queries).")
        return FetchResult(rows, urls, notes, total_available=matched,
                           metadata={"dataflow": df, "dataflow_name": DATAFLOWS[df][0],
                                     "codelists": f"{BASE}/dataflow/{AGENCY}/{df}/{VERSION}?references=all",
                                     "data_explorer": "https://data.unicef.org/resources/data_explorer/unicef_f/"})

    # ------------------------------------------------------------------ mirror (docs/MIRROR.md)
    mirror_partition_keys = ["dataflow", "country"]

    def mirror_plan(self):
        from ..mirror import MirrorUnit
        for df, (_, batch) in DATAFLOWS.items():
            codes = list(areas(df))
            for i in range(0, len(codes), batch):
                cs = codes[i:i + batch]
                yield MirrorUnit(partition={"dataflow": df}, filters={"dataflow": df, "country": cs},
                                 split_by=["country"])

    def mirror_rows(self, unit):
        clean = self.validate_filters(unit.filters)
        rows, urls, _ = self._rows(clean["dataflow"], clean, True, None)
        for u in urls:  # the cached CSV only served resumability; drop it once the unit is read
            http.evict(u)
        notes = ["Mirror scope: UNICEF Data Warehouse dataflows " + ", ".join(DATAFLOWS) + "; all areas and years. "
                 "Partitioned by dataflow and country (ISO3; regional aggregates have their own code). Always filter "
                 "dataflow and country.",
                 "Non-numeric OBS_VALUE strings (e.g. '<100') are null with the original in OBS_VALUE_TEXT."]
        return rows, urls, notes, {"dataflows": {k: v[0] for k, v in DATAFLOWS.items()}}


ADAPTER = UnicefDataWarehouse()
