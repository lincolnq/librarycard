"""Offline tests for worldbank-global-findex (reshape, demographic suffixes, filters, mirror plan) and
imf-financial-access-survey (SDMX-CSV parsing, query key, filter rules)."""
import contextlib
import types
import zipfile

import pytest

from odc.adapters import imf_financial_access_survey as I
from odc.adapters import worldbank_global_findex as F
from odc.adapters.base import FilterError
from odc.http import SourceError

SERIES = {
    "mobileaccount.t.d": "Mobile money account  (% age 15+)",
    "mobileaccount.t.d.1": "Mobile money account, women (% age 15+)",
    "mobileaccount.t.d.2": "Mobile money account, men (% age 15+)",
    "mobileaccount.t.d.9": "Mobile money account, rural (% age 15+)",
    "account.t.d": "Account  (% age 15+)",
    "fin13_1a": "Mobile money account meets financial needs (%, age 15+) (% age 15+)",
    "fin14d.s": "Reason for not having a mobile money account: not enough money (% without an account, age 15+)",
    "fin2.t.d.29": "Sent or received domestic remittances: using an account  (% age 15+)",
}


def _findex_zip(path, series=SERIES):
    head = "Country Name,Country Code,Indicator Name,Indicator Code,2011,2014,2017,2021,2022,2024\n"
    lines = []
    for name, code in (("Kenya", "KEN"), ("Sub-Saharan Africa (excluding high income)", "SSA")):
        for i, (sc, sn) in enumerate(series.items()):
            cells = ["", "58.4", "72.9", "68.7", "", str(80 + i)] if sc == "mobileaccount.t.d" else ["", "", "", "", "", str(10 + i)]
            lines.append(f'"{name}","{code}","{sn}","{sc}",' + ",".join(f'"{c}"' if c else "" for c in cells))
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("FINDEXCSV.csv", "﻿" + head + "\n".join(lines) + "\n")
        zf.writestr("FINDEXCountry.csv", "﻿Country Code,Region,Income Group\n"
                    '"KEN","Sub-Saharan Africa (FY24)","Lower middle income (FY24)"\n"SSA","",""\n')
        zf.writestr("FINDEXSeries.csv", "﻿Series Code,Indicator Name,License Type\n"
                    + "".join(f'"{c}","{n}","CC BY-4.0"\n' for c, n in series.items()))


@pytest.fixture
def findex(tmp_path, monkeypatch):
    def install(series=SERIES):
        p = tmp_path / "findex.zip"
        _findex_zip(p, series)

        @contextlib.contextmanager
        def dl(url, **kw):
            assert url == F.URL
            yield p
        monkeypatch.setattr("odc.http.download", dl)
        monkeypatch.setattr(F, "MIN_SERIES", 3)
        monkeypatch.setattr(F, "MIN_ROWS", 5)
        F._memo.clear()
    yield install
    F._memo.clear()


def test_findex_split_code():
    codes = set(SERIES)
    assert F.split_code("mobileaccount.t.d.1", codes) == ("mobileaccount.t.d", "women")
    assert F.split_code("mobileaccount.t.d.9", codes) == ("mobileaccount.t.d", "rural")
    assert F.split_code("mobileaccount.t.d", codes) == ("mobileaccount.t.d", "all")
    assert F.split_code("fin14d.s", codes) == ("fin14d.s", "all")
    assert F.split_code("fin2.t.d.29", codes) == ("fin2.t.d.29", "all")      # suffix outside 1-12
    assert F.split_code("fin99.1", codes) == ("fin99.1", "all")              # base series does not exist


def test_findex_reshape_and_filters(findex):
    findex()
    a = F.ADAPTER
    res = a._fetch(a.validate_filters({"country_code": ["ken"], "indicator_code": ["mobileaccount.t.d"]}), 50, True)
    assert [(r["year"], r["value"]) for r in res.rows] == [(2014, 58.4), (2017, 72.9), (2021, 68.7), (2024, 80.0)]
    r = res.rows[0]
    assert r["group"] == "all" and r["region"] == "Sub-Saharan Africa (FY24)" and r["indicator_name"] == "Mobile money account (% age 15+)"
    assert res.total_available == 4 and res.request_urls == [F.URL]

    # group defaults to 'all'; breakdowns are selected by base code + group and keep the publisher's full code
    res = a._fetch(a.validate_filters({"country_code": ["SSA"], "indicator_code": ["mobileaccount.t.d"], "group": ["women", "men"]}), 50, True)
    assert {(r["indicator_code"], r["group"], r["base_indicator"]) for r in res.rows} == {
        ("mobileaccount.t.d.1", "women", "mobileaccount.t.d"), ("mobileaccount.t.d.2", "men", "mobileaccount.t.d")}
    assert all(r["region"] is None for r in res.rows)                       # aggregates have no region

    res = a._fetch(a.validate_filters({"indicator_name": "Mobile  Money", "year": 2024}), 50, True)
    assert {r["indicator_code"] for r in res.rows} == {"mobileaccount.t.d", "fin13_1a", "fin14d.s"}
    assert {r["country_code"] for r in res.rows} == {"KEN", "SSA"}

    with pytest.raises(FilterError):
        a._fetch(a.validate_filters({"country_code": ["ZZZ"]}), 10, True)
    with pytest.raises(FilterError):
        a._fetch(a.validate_filters({"year": 2021, "end_year": 2024}), 10, True)
    with pytest.raises(FilterError):
        a.validate_filters({"group": ["everyone"]})


def test_findex_suffix_renumbering_fails_loudly(findex):
    findex({**SERIES, "mobileaccount.t.d.1": "Mobile money account, men (% age 15+)"})
    with pytest.raises(SourceError):
        F._all_rows(True)


def test_findex_mirror_plan_matches_default():
    units = list(F.ADAPTER.mirror_plan())
    assert [u.partition["group"] for u in units] == list(F.GROUPS)
    assert all(u.filters == {"group": [u.partition["group"]]} for u in units)
    assert F.ADAPTER.mirror_defaults == {"group": "all"}


# ---------------------------------------------------------------- IMF FAS

FAS_CSV = (
    "DATAFLOW,COUNTRY,INDICATOR,SECTOR,COUNTERPARTY_SECTOR,SEX,TYPE_OF_TRANSFORMATION,FREQUENCY,TIME_PERIOD,OBS_VALUE,SCALE,UNIT,STATUS,SERIES_NAME\n"
    'IMF.STA:FAS(9.0.0),,FA67,_Z,_Z,_T,NUM,,,,,,,"Registered mobile money accounts, Not applicable, Not applicable, Total, Number"\n'
    'IMF.STA:FAS(9.0.0),KEN,FA67,_Z,_Z,_T,NUM,A,2008,5082470,0,NUM,,"Registered mobile money accounts, Not applicable, Not applicable, Total, Number"\n'
    'IMF.STA:FAS(9.0.0),KEN,FA67,_Z,_Z,_T,NUM,A,2007,1345270,0,NUM,,"Registered mobile money accounts, Not applicable, Not applicable, Total, Number"\n'
    'IMF.STA:FAS(9.0.0),KEN,FA67,_Z,_Z,_T,NUM,A,2006,,0,NUM,NA,"Registered mobile money accounts, Not applicable, Not applicable, Total, Number"\n'
    'IMF.STA:FAS(9.0.0),KEN,FA65,_Z,_Z,_T,XDC,A,2022,7908830000000,6,XDC,,"Value of mobile money transactions (during the reference year), Not applicable, Not applicable, Total, Domestic currency"\n'
    'IMF.STA:FAS(9.0.0),KEN,FA57,_Z,_Z,_T,NUM,A,2020,282929,0,NUM,,"Geographical Outreach, Not applicable, Not applicable, Total, Number"\n'
    'IMF.STA:FAS(9.0.0),KEN,FA18,_Z,_Z,_T,PHTADLT_NUM,A,2020,7.25,0,NUM,,"Automated teller machines (ATMs), Not applicable, Not applicable, Total, Per 100,000 adults"\n'
)


def test_fas_parse_csv():
    rows = I.parse_csv(FAS_CSV, "u")
    assert [(r["indicator"], r["year"]) for r in rows] == [("FA18", 2020), ("FA57", 2020), ("FA65", 2022), ("FA67", 2007), ("FA67", 2008)]
    by = {(r["indicator"], r["year"]): r for r in rows}
    assert by[("FA67", 2007)]["value"] == 1345270 and isinstance(by[("FA67", 2007)]["value"], int)
    assert by[("FA65", 2022)]["value"] == 7908830000000 and by[("FA65", 2022)]["display_scale"] == 6   # full units, not millions
    assert by[("FA57", 2020)]["indicator_name"] == "Registered mobile money agent outlets"              # not "Geographical Outreach"
    assert by[("FA18", 2020)]["indicator_name"] == "Automated teller machines (ATMs)" and by[("FA18", 2020)]["value"] == 7.25
    assert set(rows[0]) == set(I.COLUMNS)
    with pytest.raises(SourceError):
        I.parse_csv("A,B\n1,2\n", "u")


def test_fas_request_and_filter_rules(monkeypatch):
    calls = []

    def request(method, url, params=None, headers=None, **kw):
        calls.append((url, params, headers))
        body = FAS_CSV if "KEN" in url or url.startswith(f"{I.BASE}/.") else FAS_CSV.split("\n")[0] + "\n"
        return types.SimpleNamespace(text=body, headers={"content-type": "application/vnd.sdmx.data+csv;version=1.0.0"},
                                     request=types.SimpleNamespace(url=url + "?x"))
    monkeypatch.setattr("odc.http.request", request)
    a = I.ADAPTER
    res = a._fetch(a.validate_filters({"country": ["uga", "KEN"], "topic": "mobile_money", "transformation": ["NUM"], "year": 2020}), 2, False)
    url, params, headers = calls[-1]
    assert url == f"{I.BASE}/KEN+UGA.FA1+FA5+FA57+FA63+FA64+FA65+FA66+FA67....NUM."
    assert params == {"startPeriod": "2020", "endPeriod": "2020"} and headers == {"Accept": I.ACCEPT}
    assert len(res.rows) == 2 and res.total_available == 5 and res.request_urls == [url + "?x"]

    a._fetch(a.validate_filters({"indicator": ["fa67"]}), 5, False)           # indicator alone is allowed
    assert calls[-1][0] == f"{I.BASE}/.FA67....." and calls[-1][1] == {}

    n = len(calls)
    for bad in ({}, {"transformation": ["NUM"]}, {"country": ["KEN;DROP"]}, {"country": [f"A{i:02d}" for i in range(31)]},
                {"country": ["KEN"], "year": 2020, "start_year": 2019}, {"country": ["KEN"], "start_year": 2021, "end_year": 2020}):
        with pytest.raises(FilterError):
            a._fetch(a.validate_filters(bad), 5, False)
    assert len(calls) == n                                                    # rejected before any request
    with pytest.raises(FilterError):                                          # unknown code: header-only answer
        a._fetch(a.validate_filters({"country": ["ZZZ"]}), 5, False)
