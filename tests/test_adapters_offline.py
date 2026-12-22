"""Offline adapter checks: filter specs are well-formed and contract cases use valid filters."""
import pytest

from odc.adapters import adapter_for
from odc.adapters.base import FilterError, SourceAdapter
from odc.catalog import Catalog

CAT = Catalog.load()
ADAPTED = sorted(sid for sid, e in CAT.entries.items() if e["adapter"])


@pytest.mark.parametrize("sid", ADAPTED)
def test_contract_filters_validate(sid):
    a: SourceAdapter = adapter_for(CAT.get(sid))
    assert a.contract, "every adapter needs >= 1 contract case"
    for case in a.contract:
        a.validate_filters(case.filters)  # raises FilterError if the contract is out of sync with the spec


@pytest.mark.parametrize("sid", ADAPTED)
def test_unknown_filter_rejected(sid):
    a = adapter_for(CAT.get(sid))
    with pytest.raises(FilterError):
        a.validate_filters({"definitely_not_a_filter": 1})


@pytest.mark.parametrize("sid", ADAPTED)
def test_filter_specs_documented(sid):
    a = adapter_for(CAT.get(sid))
    assert a.usage, "set `usage` — it is shown to agents in describe_source"
    for f in a.filters:
        assert f.type in {"string", "integer", "number", "boolean", "string_list"}
        assert len(f.description) >= 10, f.name
    required = [f for f in a.filters if f.required]
    if required:
        with pytest.raises(FilterError):
            a.validate_filters({})


def test_census_cbp_upper_case_headers():
    """cbp15us.txt ships upper-case headers; rows are normalised so filters and shaping still work."""
    from odc.adapters.census_cbp import ADAPTER
    f = ADAPTER.validate_filters({"level": "us", "year": 2015, "naics": ["total"]})
    _, keep, shape, _, _ = ADAPTER._prepare(f)
    r = {"USCODE": "0", "NAICS": "------", "LFO": "-", "EMPFLAG": "", "EMP": "100", "EST": "5"}
    assert keep(r)
    out = shape(r)
    assert out["naics"] == "------" and out["emp"] == 100 and out["est"] == 5


def test_census_pep_latest_vintage_is_per_geography(monkeypatch):
    """December-March: the newest vintage directory has the state file but no counties/ directory yet (issue #40)."""
    from odc import http
    from odc.adapters import census_pep as pep
    from odc.adapters.base import FilterError

    root = pep.ROOT
    pages = {
        root: '<a href="2020-2025/">x</a><a href="2020-2026/">x</a>',
        root + "2020-2026/state/totals/": '<a href="NST-EST2026-ALLDATA.csv">x</a>',
        root + "2020-2025/state/totals/": '<a href="NST-EST2025-ALLDATA.csv">x</a>',
        root + "2020-2025/counties/totals/": '<a href="co-est2025-alldata.csv">x</a>',
    }

    def listing(url):
        if url not in pages:
            raise http.SourceError(f"HTTP 404 from {url}", kind="http", url=url, status=404)
        return pages[url]

    monkeypatch.setattr(pep, "_listing", listing)
    monkeypatch.setattr(pep, "_latest", {})
    monkeypatch.setattr(pep, "_files", {})
    assert pep.latest_vintage("state") == 2026 and pep.latest_vintage("county") == 2025
    seen = []

    def scan(url, **kw):
        seen.append(url)
        v = url.split("/datasets/2020-")[1][:4]
        lev = "050" if "co-est" in url else "040"
        return [{"SUMLEV": lev, "REGION": "3", "DIVISION": "5", "STATE": "10", "COUNTY": "001", "STNAME": "Delaware",
                 "CTYNAME": "Kent County", "NAME": "Delaware", f"POPESTIMATE{v}": "5", f"NPOPCHG_{v}": "1"}], 1

    monkeypatch.setattr(pep, "scan_csv", scan)
    a = pep.ADAPTER
    res = a._fetch({"geography": "county"}, 10, False)
    assert res.metadata["vintage"] == 2025 and seen[-1].endswith("2020-2025/counties/totals/co-est2025-alldata.csv")
    assert any("differs by geography" in n for n in res.notes)
    res = a._fetch({"geography": "state"}, 10, False)
    assert res.metadata["vintage"] == 2026 and res.rows[0]["NPOPCHG2026"] == 1
    with pytest.raises(FilterError, match="no county totals yet"):
        a._fetch({"geography": "county", "vintage": 2026}, 10, False)
    # the mirror takes each geography at its own latest vintage and labels the rows
    units = {u.partition["geography"]: u for u in a.mirror_plan()}
    rows, _, _, meta = a.mirror_rows(units["county"])
    assert rows[0]["VINTAGE"] == 2025 and meta == {"vintage_by_geography": {"county": 2025}}
    rows, _, _, meta = a.mirror_rows(units["nation"])
    assert meta == {"vintage_by_geography": {"nation": 2026}}
