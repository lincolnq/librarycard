"""Offline tests for nhtsa-fars: row parsing (member names, encodings, dropped columns, types), the librarycard-derived
fatality counts against a hand-summed sample, ARF/final detection and the mirror plan."""
import contextlib
import zipfile

import pytest

from odc.adapters import nhtsa_fars as F
from odc.adapters.base import FilterError
from odc.http import SourceError

PERSON = (
    "STATE,STATENAME,ST_CASE,VEH_NO,PER_NO,AGE,PER_TYP,PER_TYPNAME,INJ_SEV,INJ_SEVNAME,CERT_NO\r\n"
    "6,California,60001,0,1,34,5,Pedestrian,4,Fatal Injury (K),\r\n"
    "6,California,60001,1,1,51,1,Driver of a Motor Vehicle In-Transport,0,No Apparent Injury (O),\r\n"
    "6,California,60002,0,1,999,5,Pedestrian,4,Fatal Injury (K),\r\n"
    "6,California,60003,0,1,22,6,Bicyclist,4,Fatal Injury (K),\r\n"
    "6,California,60003,1,1,40,1,Driver of a Motor Vehicle In-Transport,3,Suspected Serious Injury (A),\r\n"
    "48,Texas,480001,1,1,19,1,Driver of a Motor Vehicle In-Transport,4,Fatal Injury (K),\r\n"
    "48,Texas,480001,1,2,17,2,Passenger of a Motor Vehicle In-Transport,4,Fatal Injury (K),\r\n"
    "48,Texas,480002,0,1,70,5,Pedestrian,4,Fatal Injury (K),\r\n"
    "48,Texas,480002,1,1,30,1,Driver of a Motor Vehicle In-Transport,6,Died Prior to Crash*,\r\n"
)
# Hand-summed fatalities (INJ_SEV 4) in PERSON: CA pedestrian 2, CA bicyclist 1, TX driver 1, TX passenger 1,
# TX pedestrian 1. CA has no driver/passenger deaths and TX no bicyclist deaths (zero rows expected).
EXPECTED = {("CA", 5): 2, ("CA", 6): 1, ("CA", 1): 0, ("CA", 2): 0,
            ("TX", 1): 1, ("TX", 2): 1, ("TX", 5): 1, ("TX", 6): 0}

VEHICLE = (
    "STATE,ST_CASE,VEH_NO,VIN,VIN_1,MCARR_ID,DR_ZIP,TRAV_SP,MAK_MOD\n"
    "6,60001,1,1G2ZG57BX941,1,00000000000,90210,055,49040\n"
)
# 2010-style: upper-case path inside a folder, no *NAME columns, cp1252 byte in a free-text field.
ACCIDENT_2010 = (
    b"STATE,ST_CASE,FATALS,LATITUDE,LONGITUD,TWAY_ID,RAIL\r\n"
    b"1,10001,1,32.64106389,-85.354691670,CALLE PE\xd1A,0000000\r\n"
    b"11,110001,2,77.7777,777.7777,I-95,\r\n"
)


@pytest.fixture
def fars_zip(tmp_path):
    def make(members: dict) -> str:
        p = tmp_path / "fars.zip"
        with zipfile.ZipFile(p, "w") as zf:
            for name, data in members.items():
                zf.writestr(name, data)
        return str(p)
    return make


def test_person_rows_types_and_dropped_columns(fars_zip):
    path = fars_zip({"FARS2022NationalCSV/person.csv": "﻿" + PERSON, "FARS2022NationalCSV/MIPER.CSV": "x"})
    rows = list(F.records(path, "person", 2022, "u"))
    assert len(rows) == 9
    r = rows[0]
    assert list(r)[:3] == ["table", "year", "state"]
    assert r["table"] == "person" and r["year"] == 2022 and r["state"] == "CA" and r["STATE"] == 6
    assert r["AGE"] == 34 and r["PER_TYP"] == 5 and r["PER_TYPNAME"] == "Pedestrian" and r["INJ_SEV"] == 4
    assert "CERT_NO" not in r
    assert rows[2]["AGE"] == 999  # "unknown" codes are kept, not nulled


def test_vehicle_drops_quasi_identifiers_and_keeps_string_codes(fars_zip):
    rows = list(F.records(fars_zip({"Vehicle.CSV": VEHICLE}), "vehicle", 2019, "u"))
    r = rows[0]
    assert not {"VIN", "VIN_1", "DR_ZIP"} & set(r)
    assert r["MCARR_ID"] == "00000000000" and r["MAK_MOD"] == "49040"
    assert r["TRAV_SP"] == "055"  # leading zero: not silently turned into 55


def test_old_layout_cp1252_and_floats(fars_zip):
    path = fars_zip({"FARS2010NationalCSV/ACCIDENT.CSV": ACCIDENT_2010})
    rows = list(F.records(path, "accident", 2010, "u"))
    assert rows[0]["TWAY_ID"] == "CALLE PEÑA" and rows[0]["RAIL"] == "0000000"
    assert rows[0]["LATITUDE"] == pytest.approx(32.64106389) and rows[0]["state"] == "AL"
    assert rows[1]["state"] == "DC" and rows[1]["RAIL"] is None and rows[1]["LATITUDE"] == 77.7777


def test_bad_rows_fail_loudly(fars_zip):
    with pytest.raises(SourceError):
        list(F.records(fars_zip({"accident.csv": "STATE,ST_CASE,FATALS\n6,60001\n"}), "accident", 2022, "u"))
    with pytest.raises(SourceError):
        list(F.records(fars_zip({"accident.csv": "STATE,ST_CASE\n6,60001\n"}), "accident", 2022, "u"))
    with pytest.raises(SourceError):
        list(F.records(fars_zip({"accident.csv": "STATE,ST_CASE,FATALS\n43,60001,1\n"}), "accident", 2022, "u"))
    with pytest.raises(SourceError):
        list(F.records(fars_zip({"a/person.csv": PERSON, "b/Person.CSV": PERSON}), "person", 2022, "u"))


def test_derived_counts_match_hand_sum(fars_zip):
    rows = F.derive_counts(F.records(fars_zip({"person.csv": PERSON}), "person", 2022, "u"), 2022, "final")
    got = {(r["state"], r["PER_TYP"]): r["fatalities"] for r in rows}
    for k, n in EXPECTED.items():
        assert got[k] == n, k
    # every state (50 + DC) x every PER_TYP with a death nationally (1, 2, 5, 6); Puerto Rico excluded
    assert len(rows) == 51 * 4 and not any(r["state"] == "PR" for r in rows)
    assert sum(r["fatalities"] for r in rows) == 6  # the INJ_SEV 6 "died prior to crash" row is not counted
    r = next(r for r in rows if r["state"] == "TX" and r["PER_TYP"] == 5)
    assert r == {"table": F.DERIVED, "year": 2022, "state": "TX", "STATE": 48, "PER_TYP": 5,
                 "PER_TYPNAME": "Pedestrian", "fatalities": 1, "file_status": "final"}


def test_derived_labels_filled_for_years_without_name_columns(fars_zip):
    person = "STATE,ST_CASE,VEH_NO,PER_NO,PER_TYP,INJ_SEV\n6,60001,0,1,6,4\n6,60002,0,1,19,4\n"
    rows = F.derive_counts(F.records(fars_zip({"PERSON.CSV": person}), "person", 2012, "u"), 2012, "final")
    labels = {r["PER_TYP"]: r["PER_TYPNAME"] for r in rows}
    assert labels == {6: "Bicyclist", 19: "Unknown Type of Non-Motorist"}


LISTING = (
    "<ListBucketResult><IsTruncated>false</IsTruncated>"
    + "".join(f"<Contents><Key>nhtsa/downloads/FARS/{y}/National/FARS{y}NationalCSV.zip</Key>"
              f"<LastModified>2026-04-01T19:46:5{y % 10}.000Z</LastModified></Contents>" for y in range(2008, 2025))
    + "<Contents><Key>nhtsa/downloads/FARS/2024/National/FARS2024NationalAuxiliaryCSV.zip</Key></Contents>"
    + "<Contents><Key>nhtsa/downloads/FARS/2024/FARS2024 Release Notes.txt</Key></Contents>"
    + "</ListBucketResult>"
)


@pytest.fixture
def bucket(monkeypatch):
    notes = {"text": "04/01/2026: This is the first release of the 2024 FARS annual file."}
    calls = []

    def get_text(url, **kw):
        calls.append(url)
        if url == F.LISTING_URL:
            return LISTING
        assert url.endswith("FARS2024%20Release%20Notes.txt"), url
        return notes["text"]

    F._listing_cache.clear()
    monkeypatch.setattr(F.http, "get_text", get_text)
    yield notes, calls
    F._listing_cache.clear()


def test_years_and_file_status(bucket):
    notes, _ = bucket
    assert F.available_years() == list(range(2008, 2025))
    assert F.mirror_years() == list(range(2010, 2025))
    assert F.file_status(2023) == "final"
    assert F.file_status(2024) == "annual_report_file"
    notes["text"] += "\n04/01/2027: This is the first release of the 2024 FARS final file."
    assert F.file_status(2024) == "final"


def test_mirror_plan(bucket):
    units = list(F.ADAPTER.mirror_plan())
    assert len(units) == 3 * 15 + 1
    u = units[0]
    assert u.partition == {"table": "accident", "year": "2010"} and u.split_by == ["state"]
    assert u.filters == {"table": "accident", "year": ["2010"]}
    d = units[-1]
    assert d.partition == {"table": F.DERIVED} and d.split_by == []
    assert d.filters["year"] == [str(y) for y in range(2010, 2025)]
    assert set(F.ADAPTER.mirror_sparse_keys) == {"year", "state"}
    for x in units:  # validates against the filter specs
        F.ADAPTER.validate_filters(x.filters)


def test_fetch_derived_and_filters(bucket, fars_zip, monkeypatch):
    path = fars_zip({"person.csv": PERSON})

    @contextlib.contextmanager
    def download(url, cache_allowed, **kw):
        assert url == F.zip_url(2024)
        yield path

    monkeypatch.setattr(F.http, "download", download)
    res = F.ADAPTER._fetch(F.ADAPTER.validate_filters({"table": F.DERIVED, "year": ["2024"], "state": ["Tx"],
                                                       "PER_TYP": ["5", "6"]}), 100, True)
    assert [(r["state"], r["PER_TYP"], r["fatalities"]) for r in res.rows] == [("TX", 5, 1), ("TX", 6, 0)]
    assert res.rows[0]["file_status"] == "annual_report_file"
    assert any("not an official NHTSA statistic" in n for n in res.notes)
    assert res.metadata["file_status"] == {"2024": "annual_report_file"}
    res = F.ADAPTER._fetch(F.ADAPTER.validate_filters({"table": "person", "year": ["2024"], "state": ["CA"],
                                                       "INJ_SEV": ["4"]}), 1, True)
    assert len(res.rows) == 1 and res.total_available == 3


def test_fetch_filter_errors(bucket):
    a = F.ADAPTER
    with pytest.raises(FilterError):
        a._fetch(a.validate_filters({"table": "person"}), 10, True)            # detail tables need a year
    with pytest.raises(FilterError):
        a._fetch(a.validate_filters({"table": "accident", "year": ["2022"], "PER_TYP": ["5"]}), 10, True)
    with pytest.raises(FilterError):
        a._fetch(a.validate_filters({"table": "person", "year": ["1999"]}), 10, True)
    with pytest.raises(FilterError):
        a.validate_filters({"table": "crashes"})
