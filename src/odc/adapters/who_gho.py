"""WHO Global Health Observatory (GHO) OData API. Catalog: catalog/who-gho.yaml

Endpoint: https://ghoapi.azureedge.net/api/ (documented at https://www.who.int/data/gho/info/gho-odata-api).
- ``/api/Indicator`` lists ~3,100 indicators ({IndicatorCode, IndicatorName, Language}); ``$filter=contains(IndicatorName,'x')``
  searches names (case-sensitive on the server, so we also try a capitalised variant).
- ``/api/<IndicatorCode>`` returns every observation of one indicator in one unpaged JSON response (``value``), e.g.
  WHOSIS_000001 (life expectancy) has ~14k rows. OData ``$filter`` (``SpatialDim in ('KEN','UGA')``, ``TimeDim ge 2015``),
  ``$top`` and ``$count=true`` work, so we push filters and the row limit to the server.
- An unknown indicator code answers HTTP 404.

Row grain: one observation = indicator x spatial unit (SpatialDimType COUNTRY / REGION / WORLDBANKINCOMEGROUP / GLOBAL,
and for a few indicators sub-national types such as DHSMICSGEOREGION) x time (TimeDim, usually a year) x up to three
disaggregation dimensions (Dim1-3 with their *Type, e.g. Dim1Type SEX / Dim1 SEX_BTSX). ``Value`` is the display string
(often "60.3 [58-62.7]"); ``NumericValue``/``Low``/``High`` are the numbers. Columns are kept as published.

License: link_only (WHO data-policy terms restrict use to public-health purposes, forbid modification without
authorisation and let WHO demand deletion; see evidence/licenses/who-gho/NOTES.md). Never cached or mirrored.
"""

from __future__ import annotations

import re

from .. import http
from ..http import SourceError
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter, require

BASE = "https://ghoapi.azureedge.net/api"
_CODE_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
_TEXT_RE = re.compile(r"^[A-Za-z0-9 ,.\-()%/+]{2,80}$")


def _q(v: str) -> str:
    return "'" + v.replace("'", "''") + "'"


def _check_kenya_le(rows: list[dict]) -> None:
    both = [r for r in rows if r["Dim1"] == "SEX_BTSX" and r["TimeDim"] == 2019]
    assert both, "no both-sexes 2019 row for Kenya"
    assert 55 < both[0]["NumericValue"] < 75, both[0]["NumericValue"]


class WhoGho(SourceAdapter):
    source_id = "who-gho"
    version = "1.0.0"
    usage = ("One row per observation of ONE GHO indicator: SpatialDim (ISO3 country, WHO region code, etc., with "
             "SpatialDimType), TimeDim (year), Dim1-Dim3 disaggregations (e.g. Dim1Type SEX, Dim1 SEX_BTSX/SEX_MLE/SEX_FMLE), "
             "NumericValue with Low/High uncertainty bounds, and Value (display text). `indicator` (an IndicatorCode such as "
             "WHOSIS_000001 = life expectancy at birth) is required for data; to find codes, call with only "
             "`indicator_search` (e.g. 'stunting'), which returns {IndicatorCode, IndicatorName} rows instead. Filter by "
             "`country` (ISO3) and `year_from`/`year_to`. Live from WHO (not mirrored: non-redistributable terms).")
    filters = [
        FilterSpec("indicator", "string", "GHO IndicatorCode, e.g. WHOSIS_000001 (life expectancy), MDG_0000000007 "
                   "(under-five mortality rate). Required unless indicator_search is given.", example="WHOSIS_000001"),
        FilterSpec("indicator_search", "string", "Text to find in indicator names (returns the indicator list, not data).",
                   example="stunting"),
        FilterSpec("country", "string_list", "SpatialDim codes: ISO3 country codes (KEN), or WHO region codes (AFR, EUR...).",
                   example=["KEN", "UGA"]),
        FilterSpec("spatial_type", "string", "SpatialDimType, e.g. COUNTRY, REGION, WORLDBANKINCOMEGROUP, GLOBAL.",
                   example="COUNTRY"),
        FilterSpec("year_from", "integer", "First TimeDim (year), inclusive.", example=2015),
        FilterSpec("year_to", "integer", "Last TimeDim (year), inclusive.", example=2021),
        FilterSpec("dim1", "string_list", "Dim1 values, e.g. ['SEX_BTSX'] (both sexes); see Dim1Type for its meaning.",
                   example=["SEX_BTSX"]),
    ]
    contract = [
        ContractCase(
            name="kenya_life_expectancy_2019",
            filters={"indicator": "WHOSIS_000001", "country": ["KEN"], "year_from": 2019, "year_to": 2019},
            min_rows=3, max_rows=3,
            required_columns=["IndicatorCode", "SpatialDimType", "SpatialDim", "TimeDim", "Dim1", "NumericValue", "Low", "High"],
            checks=[Check("SpatialDim", one_of=["KEN"]), Check("NumericValue", numeric=True, min=50, max=80),
                    Check("Dim1", one_of=["SEX_BTSX", "SEX_MLE", "SEX_FMLE"])],
            custom=_check_kenya_le,
            limit=20,
        ),
        ContractCase(
            name="indicator_search_stunting",
            filters={"indicator_search": "Stunting"},
            min_rows=2,
            required_columns=["IndicatorCode", "IndicatorName"],
            checks=[Check("IndicatorCode", regex=r"[A-Za-z0-9_.\-]+")],
            limit=50,
        ),
    ]

    def _search(self, text: str, limit: int) -> FetchResult:
        if not _TEXT_RE.match(text):
            raise FilterError("indicator_search must be 2-80 letters, digits, spaces or simple punctuation")
        variants = []
        for t in (text, text.lower(), text[:1].upper() + text[1:]):
            if t not in variants:
                variants.append(t)
        flt = " or ".join(f"contains(IndicatorName,{_q(t)})" for t in variants)
        url = f"{BASE}/Indicator"
        r = http.request("GET", url, params={"$filter": flt})
        data = r.json()
        require(isinstance(data, dict) and isinstance(data.get("value"), list), f"{r.request.url}: no 'value' list")
        rows = [{"IndicatorCode": x.get("IndicatorCode"), "IndicatorName": x.get("IndicatorName")} for x in data["value"]]
        return FetchResult(rows[:limit], [str(r.request.url)],
                           ["Indicator list (not data). Pass one IndicatorCode as `indicator` to fetch observations."],
                           total_available=len(rows))

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        ind = f.get("indicator")
        if not ind:
            if f.get("indicator_search"):
                return self._search(f["indicator_search"], limit)
            raise FilterError("pass `indicator` (e.g. 'WHOSIS_000001') or `indicator_search` (e.g. 'stunting') to find codes")
        if not _CODE_RE.match(ind):
            raise FilterError(f"indicator must be a GHO IndicatorCode like 'WHOSIS_000001'; got {ind!r}")
        clauses = []
        countries = [c.strip().upper() for c in f.get("country") or []]
        if countries:
            bad = [c for c in countries if not _CODE_RE.match(c)]
            if bad:
                raise FilterError(f"country codes must be ISO3 / GHO SpatialDim codes; got {bad}")
            clauses.append("SpatialDim in (" + ",".join(_q(c) for c in countries) + ")")
        if f.get("spatial_type"):
            st = f["spatial_type"].strip().upper()
            if not _CODE_RE.match(st):
                raise FilterError("spatial_type must be a code like COUNTRY or REGION")
            clauses.append(f"SpatialDimType eq {_q(st)}")
        if "year_from" in f:
            clauses.append(f"TimeDim ge {int(f['year_from'])}")
        if "year_to" in f:
            clauses.append(f"TimeDim le {int(f['year_to'])}")
        dim1 = [d.strip().upper() for d in f.get("dim1") or []]
        if dim1:
            if any(not _CODE_RE.match(d) for d in dim1):
                raise FilterError("dim1 values must be codes like SEX_BTSX")
            clauses.append("Dim1 in (" + ",".join(_q(d) for d in dim1) + ")")
        params = {"$top": str(limit), "$count": "true"}
        if clauses:
            params["$filter"] = " and ".join(clauses)
        url = f"{BASE}/{ind}"
        try:
            r = http.request("GET", url, params=params)
        except SourceError as e:
            if e.status == 404:
                raise FilterError(f"unknown GHO indicator {ind!r}; find codes with indicator_search") from None
            raise
        data = r.json()
        require(isinstance(data, dict) and isinstance(data.get("value"), list), f"{r.request.url}: no 'value' list")
        rows = data["value"]
        if rows:
            require("SpatialDim" in rows[0] and "NumericValue" in rows[0],
                    f"{r.request.url}: rows lack SpatialDim/NumericValue; got {sorted(rows[0])[:12]}")
        notes = ["Live from the WHO GHO OData API. Value is WHO's display text; NumericValue/Low/High are numbers "
                 "(Low/High = uncertainty interval where published). Dim1-3 meanings are given by Dim1Type-Dim3Type."]
        return FetchResult(rows, [str(r.request.url)], notes, total_available=data.get("@odata.count"),
                           metadata={"indicator": ind,
                                     "indicator_metadata": "https://www.who.int/data/gho/indicator-metadata-registry"})


ADAPTER = WhoGho()
