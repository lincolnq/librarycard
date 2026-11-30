"""Offline tests for the OECD CRS adapter: SDMX-CSV (with labels) parsing, key building and filters."""
import csv
import io

import pytest

from odc.adapters import oecd_crs
from odc.adapters.base import FilterError

HEADER = ("STRUCTURE,STRUCTURE_ID,STRUCTURE_NAME,ACTION,DONOR,Donor,RECIPIENT,Recipient,SECTOR,Sector,MEASURE,Measure,"
          "CHANNEL,Channel,MODALITY,Modality,FLOW_TYPE,Flow type,PRICE_BASE,Price base,MD_DIM,Drilldown dimension,"
          "MD_ID,Microdata ID,UNIT_MEASURE,Unit of measure,TIME_PERIOD,Time period,OBS_VALUE,Observation value,"
          "UNIT_MULT,Unit multiplier,DONOR_AGENCY,Donor agency,OECD_ID,OECD ID,PROJECT_TITLE,Project title,"
          "BIMULTI_CODE,BiMulti code,RMNCH,RMNCH")
ROWS = [
    'DATAFLOW,X,CRS,I,USA,United States,KEN,Kenya,12262,Malaria control,11,ODA Grants,40000,Multilateral,B03,Contrib,'
    'D,Disbursements,V,Current prices,DD,Project/programme,12741495,,USD,US dollar,2022,,0.00109,,6,Millions,'
    'Agency for International Development,,2022038930,,"WHO grant, consolidated",,1,,2,',
    'DATAFLOW,X,CRS,I,USA,United States,KEN,Kenya,15110,Public sector policy,11,ODA Grants,_T,All,C01,Project,'
    'D,Disbursements,V,Current prices,DD,Project/programme,1,,USD,US dollar,2022,,,,6,Millions,,,1,,,,1,,,',
]


def _parsed():
    rows = list(csv.reader(io.StringIO("\n".join([HEADER] + ROWS) + "\n")))
    return rows[0], rows[1:]


def test_to_row_pairs_codes_and_labels():
    header, recs = _parsed()
    lay = oecd_crs.layout(header)
    r = oecd_crs.to_row(lay, recs[0])
    assert r["DONOR"] == "USA" and r["DONOR_NAME"] == "United States"
    assert r["SECTOR_NAME"] == "Malaria control" and r["FLOW_TYPE_NAME"] == "Disbursements"
    assert r["OBS_VALUE"] == pytest.approx(0.00109) and r["TIME_PERIOD"] == 2022 and r["UNIT_MULT"] == 6
    assert r["PROJECT_TITLE"] == "WHO grant, consolidated"
    assert r["RMNCH"] == 2   # duplicate code/label header names must not clobber the code value
    assert "MD_DIM" not in r and "STRUCTURE" not in r and "Donor" not in r
    blank = oecd_crs.to_row(lay, recs[1])
    assert blank["OBS_VALUE"] is None and blank["DONOR_AGENCY"] is None and blank["RMNCH"] is None


def test_fetch_builds_key_and_applies_sector_prefix(monkeypatch):
    header, recs = _parsed()
    seen = {}

    def fake_stream(url):
        seen["url"] = url
        for rec in recs:
            yield header, rec

    monkeypatch.setattr(oecd_crs, "_stream_csv", fake_stream)
    a = oecd_crs.ADAPTER
    res = a._fetch(a.validate_filters({"recipient": ["ken"], "donor": ["USA"], "year": 2022, "sector_prefix": "12",
                                       "flow_type": "D"}), 10, False)
    assert "/USA.KEN.....D.V.DD..?" in seen["url"] and "startPeriod=2022" in seen["url"]
    assert [r["SECTOR"] for r in res.rows] == ["12262"] and res.total_available == 1


@pytest.mark.parametrize("bad", [
    {"year": 2022},                                            # no recipient/donor
    {"recipient": ["KEN"]},                                    # no year
    {"recipient": ["KEN"], "year_from": 2000, "year_to": 2020},  # range too long
    {"recipient": ["KE N"], "year": 2022},                     # not a code
    {"recipient": ["KEN"], "year": 2022, "year_from": 2021},
])
def test_bad_filters(bad):
    a = oecd_crs.ADAPTER
    with pytest.raises(FilterError):
        a._fetch(a.validate_filters(bad), 5, False)


def test_mirror_plan_years_and_partitions():
    units = list(oecd_crs.ADAPTER.mirror_plan())
    years = [u.filters["year"] for u in units]
    assert years[0] == oecd_crs.MIRROR_START_YEAR and years == list(range(years[0], years[-1] + 1))
    assert all(u.partition == {"TIME_PERIOD": str(u.filters["year"])} and u.split_by == ["RECIPIENT"] for u in units)
    assert all(u.filters["price_base"] == "V" for u in units)
    assert oecd_crs.ADAPTER.mirror_partition_keys == ["TIME_PERIOD", "RECIPIENT"]


def test_mirror_rows_reads_cached_year_and_evicts(monkeypatch, tmp_path):
    import contextlib
    from odc import http
    from odc.mirror import MirrorUnit
    f = tmp_path / "year.csv"
    f.write_text("\n".join([HEADER] + ROWS) + "\n", encoding="utf-8")
    seen, evicted = [], []

    @contextlib.contextmanager
    def fake_download(url, **kw):
        seen.append((url, kw["cache_allowed"]))
        yield f

    monkeypatch.setattr(http, "download", fake_download)
    monkeypatch.setattr(http, "evict", lambda url, params=None: evicted.append(url))
    rows, urls, notes, meta = oecd_crs.ADAPTER.mirror_rows(
        MirrorUnit({"TIME_PERIOD": "2022"}, {"year": 2022, "price_base": "V"}, ["RECIPIENT"]))
    rows = list(rows)
    assert [r["SECTOR"] for r in rows] == ["12262", "15110"] and rows[0]["RECIPIENT"] == "KEN"
    assert urls == [seen[0][0]] and seen[0][1] is True and evicted == urls
    assert "/.......V.DD..?" in urls[0] and "startPeriod=2022&endPeriod=2022" in urls[0]
    assert meta["dataflow"] == oecd_crs.DATAFLOW


def test_mirror_rows_404_only_tolerated_for_newest_year(monkeypatch):
    import contextlib
    import datetime as dt
    from odc import http
    from odc.http import SourceError
    from odc.mirror import MirrorUnit

    @contextlib.contextmanager
    def not_found(url, **kw):
        raise SourceError("HTTP 404", kind="http", url=url, status=404)
        yield

    monkeypatch.setattr(http, "download", not_found)
    monkeypatch.setattr(http, "evict", lambda url, params=None: None)
    newest = dt.date.today().year - 1
    rows, *_ = oecd_crs.ADAPTER.mirror_rows(MirrorUnit({"TIME_PERIOD": str(newest)}, {"year": newest, "price_base": "V"}))
    assert list(rows) == []
    rows, *_ = oecd_crs.ADAPTER.mirror_rows(MirrorUnit({"TIME_PERIOD": "2015"}, {"year": 2015, "price_base": "V"}))
    with pytest.raises(SourceError):
        list(rows)
