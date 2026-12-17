"""Offline tests for us-foreign-assistance: row parsing, redaction of individuals, row-boundary sync, and the
official-file preference (one plain HEAD; a Cloudflare challenge is never used)."""
import csv
import io

import httpx
import pytest

from odc import changes
from odc.adapters import us_foreign_assistance as fa
from odc.http import SourceError


def rec(**over):
    r = ["404", "KEN", "Kenya", "5", "Sub-Saharan Africa", "NULL", "NULL", "NULL", "1", "USAID",
         "U.S. Agency for International Development", "19", "AFR", "Bureau for Africa", "4", "Enterprises", "5",
         "Enterprises - United States", "1234567", "Acme Consulting, LLC", "2", "Health and Population", "122",
         "Basic Health", "12220", "Basic health care", "3", "Health", "11", "HIV/AIDS", "19x1031",
         "Department of State, Global Health Programs", "2", "Department of State", "STATE", "1", "Economic", "3",
         "Project-Type", "201236", "76", "Activity", "Description", "AID-615", "2022-10-01", "NULL", "3",
         "Disbursements", "2023", "01MAR2023", "715", "752.5", "8", "Project-type", "", "56093"]
    for k, v in over.items():
        r[fa.COL[k.replace("_", " ")]] = v
    return r


def test_to_row_types_and_nulls():
    row = fa.to_row(rec())
    assert row["Country ID"] == 404 and row["Country Code"] == "KEN"
    assert row["Income Group ID"] is None and row["Activity End Date"] is None and row["activity_budget_amount"] is None
    assert row["Fiscal Year"] == "2023" and row["Transaction Date"] == "2023-03-01"
    assert row["Current Dollar Amount"] == 715 and row["Constant Dollar Amount"] == 752.5
    assert row["International Purpose Code"] == "12220" and row["Funding Account ID"] == "19x1031"
    assert row["table"] == "transactions" and len(row) == fa.NCOL + 1


def test_to_row_rejects_wrong_width():
    with pytest.raises(SourceError):
        fa.to_row(rec()[:-1])


@pytest.mark.parametrize("name,cat,expected", [
    ("Acme Consulting, LLC", "Enterprises", False),
    ("Personal Services Contractors - USAID", "Enterprises", False),
    ("Enterprise - United States Redacted", "Enterprises", False),
    ("Smith, John", "Enterprises", True),                      # rule: Surname, Given
    ("Doe, Jane Q", "NGO", True),
    ("Ivanenko Olena Petrivna, FOP", "Enterprises", True),     # rule: sole proprietor
    ("Maria Gonzalez Perez", "Enterprises", True),             # rule: given name, plain words
    ("Maria Gonzalez General Contracting", "Enterprises", False),
    ("Knight Frank", "Enterprises", False),                    # reviewed organisation
    ("Operation Blessing", "NGO", False),
    ("Prison Fellowship Malawi, PFM", "NGO", False),
    ("Teddy Thomas", "Enterprises", True),                     # reviewed list (hashed)
])
def test_is_individual(name, cat, expected):
    assert fa.is_individual(name, cat) is expected


def test_redaction_keeps_category_and_scrubs_activity_text():
    row = fa.to_row(rec(Implementing_Partner_Name="Smith, John", Activity_Name="Advisory services by Smith, John"))
    assert row["Implementing Partner Name"] == fa.INDIVIDUAL_LABEL
    assert row["Implementing Partner Category Name"] == "Enterprises" and row["Implementing Partner ID"] == 1234567
    assert "Smith" not in row["Activity Name"]


def test_row_at_syncs_to_a_full_row(monkeypatch):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(rec())
    line = buf.getvalue().encode()
    body = b"partial tail of a row\n" + line * 5
    monkeypatch.setattr(fa.http, "read_range", lambda url, start, n: (b"x" + body)[:n])
    pos, cid = fa._row_at("u", 1, 10**6)
    assert cid == 404 and pos == 1 + len(b"partial tail of a row\n")


class _Resp:
    def __init__(self, status, ctype, extra=None):
        self.status_code = status
        self.headers = httpx.Headers({"content-type": ctype, **(extra or {})})


class _Client:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def head(self, url):
        self.calls.append(url)
        return self.resp


def test_probe_csv_refuses_challenge(monkeypatch):
    c = _Client(_Resp(403, "text/html; charset=UTF-8", {"cf-mitigated": "challenge"}))
    monkeypatch.setattr(changes.http, "client", lambda t=None: c)
    ok, why = changes.probe_csv(fa.OFFICIAL_URL)
    assert not ok and "403" in why and "challenge" in why and c.calls == [fa.OFFICIAL_URL]


def test_probe_csv_accepts_csv(monkeypatch):
    monkeypatch.setattr(changes.http, "client", lambda t=None: _Client(_Resp(200, "text/csv")))
    assert changes.probe_csv(fa.OFFICIAL_URL)[0] is True


def test_fingerprint_records_official_probe_without_hashing_it(monkeypatch):
    seen = []

    class H:
        headers = {"etag": "e", "last-modified": "x"}

    monkeypatch.setattr(changes.http, "head", lambda url, params=None: seen.append(url) or H())
    cd = {"method": "http_headers", "url": fa.S3_URL, "preferred_url": fa.OFFICIAL_URL, "poll_interval_days": 7}
    monkeypatch.setattr(changes, "probe_csv", lambda u: (False, "HTTP 403 text/html cf-mitigated=challenge"))
    fp1, d1 = changes.fingerprint(cd)
    monkeypatch.setattr(changes, "probe_csv", lambda u: (True, "HTTP 200 text/csv"))
    fp2, d2 = changes.fingerprint(cd)
    assert seen == [fa.S3_URL, fa.S3_URL] and fp1 == fp2
    assert "not served (HTTP 403" in d1 and "preferred_url served" in d2


def test_fetch_switches_to_s3_once_when_official_is_challenged(monkeypatch):
    calls = []
    official = {"url": fa.OFFICIAL_URL, "size": 1, "last_modified": None, "etag": None, "via": "official", "probe": ""}
    s3 = dict(official, url=fa.S3_URL, via="contractor_s3_copy")
    monkeypatch.setattr(fa, "source", lambda demote=None: s3 if demote else official)

    def fake(self, src, *a):
        calls.append(src["url"])
        if src["url"] == fa.OFFICIAL_URL:
            raise SourceError("HTTP 403", kind="http", url=fa.OFFICIAL_URL, status=403)
        return "ok"

    monkeypatch.setattr(fa.UsForeignAssistance, "_fetch_from", fake)
    a = fa.ADAPTER
    assert a._fetch(a.validate_filters({"Country Code": ["KEN"]}), 5, True) == "ok"
    assert calls == [fa.OFFICIAL_URL, fa.S3_URL]


def test_source_falls_back_to_s3(monkeypatch):
    monkeypatch.setattr(fa, "_SOURCE", None)
    monkeypatch.setattr(fa, "probe_csv", lambda u: (False, "HTTP 403 text/html cf-mitigated=challenge"))

    class H:
        headers = {"content-length": "3753448682", "last-modified": "Wed, 02 Sep 2026 17:40:59 GMT", "etag": '"e"'}

    monkeypatch.setattr(fa.http, "head", lambda url: H())
    src = fa.source()
    assert src["url"] == fa.S3_URL and src["last_modified"] == "2026-09-02"
    assert fa.release_label(src).startswith("September 2026 release: the site contractor's")
    monkeypatch.setattr(fa, "_SOURCE", None)


SUMMARY_CSV = (
    '"Managing Agency ID","Managing Agency Acronym","Managing Agency Name","Country Code","Country Name",'
    '"Transaction Type ID","Transaction Type Name","Fiscal Year","current_amount","constant_amount"\n'
    "1,USAID,U.S. Agency for International Development,KEN,Kenya,3,Disbursements,2023,1000,1050.5\n"
    "1,USAID,U.S. Agency for International Development,WLD,World,3,Disbursements,2023,500,525\n"
    "1,USAID,U.S. Agency for International Development,KEN,Kenya,2,Obligations,2023,2000,2100\n"
    "2,STATE,Department of State,NULL,Czechoslovakia (former),3,Disbursements,2023,-7,-7\n"
)


@pytest.fixture()
def summary_file(monkeypatch, tmp_path):
    import contextlib
    path = tmp_path / "s.csv"
    path.write_text(SUMMARY_CSV)
    monkeypatch.setattr(fa.http, "download", lambda url, **kw: contextlib.nullcontext(path))
    src = {"url": fa.S3_BASE + "us_foreign_aid_implementing.csv", "size": 1, "last_modified": "2026-09-02",
           "etag": '"e"', "via": "contractor_s3_copy", "probe": "x"}
    monkeypatch.setattr(fa, "table_source", lambda table, demote=None: src)
    return path


def test_summary_rows_parse_and_filter(summary_file):
    a = fa.ADAPTER
    res = a._fetch(a.validate_filters({"table": "summary_managing_agency", "Managing Agency Acronym": "usaid",
                                       "Transaction Type Name": "Disbursements", "Fiscal Year": ["2023"]}), 10, True)
    assert [r["Country Code"] for r in res.rows] == ["KEN", "WLD"] and res.total_available == 2
    r = res.rows[0]
    assert r["table"] == "summary_managing_agency" and r["Managing Agency ID"] == 1 and r["Fiscal Year"] == "2023"
    assert r["current_amount"] == 1000 and r["constant_amount"] == 1050.5
    assert res.request_urls == [fa.S3_BASE + "us_foreign_aid_implementing.csv"]
    assert "September 2026 release" in res.notes[1]
    nulls = a._fetch(a.validate_filters({"table": "summary_managing_agency", "Managing Agency Acronym": "STATE"}),
                     10, True)
    assert nulls.rows[0]["Country Code"] is None and nulls.rows[0]["current_amount"] == -7


def test_summary_rejects_columns_the_table_lacks(summary_file):
    a = fa.ADAPTER
    with pytest.raises(fa.FilterError, match="has no column"):
        a._fetch(a.validate_filters({"table": "summary_managing_agency", "US Category Name": "Health"}), 10, True)


def test_summary_header_mismatch_fails(summary_file):
    summary_file.write_text("<!doctype html><html>Just a moment...</html>\n")
    a = fa.ADAPTER
    with pytest.raises(SourceError, match="header differs"):
        a._fetch(a.validate_filters({"table": "summary_managing_agency"}), 10, True)


def test_table_defaults_to_transactions_and_needs_country():
    a = fa.ADAPTER
    assert a.validate_filters({"Country Code": ["KEN"]})["table"] == "transactions"
    with pytest.raises(fa.FilterError, match="needs `Country Code`"):
        a._fetch(a.validate_filters({"Fiscal Year": ["2023"]}), 10, True)
    with pytest.raises(fa.FilterError):
        a.validate_filters({"table": "nope"})


def test_summary_headers_cover_every_table():
    assert fa.TABLES[0] == "transactions" and set(fa.TABLES[1:]) == set(fa.SUMMARY_TABLES)
    for t, spec in fa.SUMMARY_TABLES.items():
        assert spec["header"][-2:] == ["current_amount", "constant_amount"] and "Fiscal Year" in spec["header"], t
    assert fa.ADAPTER.mirror_defaults == {"table": "transactions"}
    assert set(fa.ADAPTER.mirror_sparse_keys) | {"table"} == set(fa.ADAPTER.mirror_partition_keys)


def test_mirror_plan_adds_one_unit_per_summary_table(monkeypatch):
    src = {"url": fa.S3_URL, "size": 1, "last_modified": "2026-11-01", "etag": '"e"', "via": "contractor_s3_copy", "probe": ""}
    monkeypatch.setattr(fa, "source", lambda demote=None: src)
    monkeypatch.setattr(fa.UsForeignAssistance, "_plan", lambda self, s: iter([]))
    monkeypatch.setattr(fa, "table_source", lambda t, demote=None: dict(src, url=fa.S3_BASE + fa.SUMMARY_TABLES[t]["file"]))
    units = fa.ADAPTER.mirror_plan()
    assert [u.partition for u in units] == [{"table": t} for t in fa.SUMMARY_TABLES]
    assert all(u.split_by == [] and u.filters["url"].startswith(fa.S3_BASE) for u in units)


def test_table_source_follows_the_complete_file(monkeypatch):
    probes = []
    monkeypatch.setattr(fa, "_TABLE_SOURCES", {})
    monkeypatch.setattr(fa, "probe_csv", lambda u: probes.append(u) or (True, "HTTP 200 text/csv"))

    class H:
        headers = {"content-length": "5376998", "last-modified": "Wed, 02 Sep 2026 17:38:45 GMT", "etag": '"e"'}

    monkeypatch.setattr(fa.http, "head", lambda url: H())
    monkeypatch.setattr(fa, "source", lambda demote=None: {"via": "contractor_s3_copy"})
    src = fa.table_source("summary_managing_agency")
    assert src["url"] == fa.S3_BASE + "us_foreign_aid_implementing.csv" and probes == [], "no request to the official host"
    assert "September 2026 release" in fa.release_label(src, "x")
    monkeypatch.setattr(fa, "_TABLE_SOURCES", {})
    monkeypatch.setattr(fa, "source", lambda demote=None: {"via": "official"})
    H.headers = {"last-modified": "Fri, 30 Oct 2026 10:00:00 GMT"}  # compressed official response: no length
    src = fa.table_source("summary_country")
    assert src["url"] == fa.OFFICIAL_BASE + "us_foreign_aid_country.csv" and src["via"] == "official"
    assert probes == [fa.OFFICIAL_BASE + "us_foreign_aid_country.csv"]


def test_source_uses_s3_when_official_head_has_no_length(monkeypatch):
    monkeypatch.setattr(fa, "_SOURCE", None)
    monkeypatch.setattr(fa, "probe_csv", lambda u: (True, "HTTP 200 text/csv"))

    class Official:
        headers = {}

    class S3:
        headers = {"content-length": "3753448682", "last-modified": "Wed, 02 Sep 2026 17:40:59 GMT", "etag": '"e"'}

    monkeypatch.setattr(fa.http, "head", lambda url: Official() if url == fa.OFFICIAL_URL else S3())
    src = fa.source()
    assert src["url"] == fa.S3_URL and src["via"] == "contractor_s3_copy" and "no usable content-length" in src["probe"]
    monkeypatch.setattr(fa, "_SOURCE", None)


def test_operator_copy_is_read_locally_and_labelled(monkeypatch, tmp_path):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(fa.HEADER)
    w.writerows(rec(Fiscal_Year=str(y)) for y in (2023, 2024, 2025))
    body = buf.getvalue()
    path = tmp_path / "us_foreign_aid_complete.csv"
    path.write_text(body)
    monkeypatch.setattr(fa, "_SOURCE", None)
    monkeypatch.setattr(fa, "_LOCAL", {})
    monkeypatch.setattr(fa, "OPERATOR_COPY", dict(fa.OPERATOR_COPY, size=len(body.encode())))
    monkeypatch.setenv(fa.OPERATOR_COPY_ENV, str(path))
    monkeypatch.setattr(fa, "probe_csv", lambda u: pytest.fail("operator copy must not probe the official host"))
    monkeypatch.setattr(fa.http, "iter_bytes", lambda *a, **k: pytest.fail("operator copy must not hit the network"))
    monkeypatch.setattr(fa.http, "read_range", lambda *a, **k: pytest.fail("operator copy must not hit the network"))
    src = fa.source()
    assert src["via"] == "operator_copy" and src["url"] == fa.OFFICIAL_URL and src["last_modified"] == "2026-10-30"
    label = fa.release_label(src)
    assert label.startswith("October 2026 release: the official complete CSV") and "operator" in label
    start = fa.header_end(src["url"])
    assert [r[fa.I_FY] for r in fa.records(src["url"], start)] == ["2023", "2024", "2025"]
    assert [r[fa.I_FY] for r in fa.records(src["url"], 0)] == ["2023", "2024", "2025"]
    # Summary files were not supplied: they follow the S3 copy, without probing the official host.
    monkeypatch.setattr(fa, "_TABLE_SOURCES", {})

    class H:
        headers = {"content-length": "5376998", "last-modified": "Wed, 02 Sep 2026 17:40:59 GMT", "etag": '"s"'}

    monkeypatch.setattr(fa.http, "head", lambda url: H())
    t = fa.table_source("summary_managing_agency")
    assert t["via"] == "contractor_s3_copy" and "operator supplied only the complete file" in t["probe"]
    monkeypatch.setattr(fa, "_SOURCE", None)
    monkeypatch.setattr(fa, "_TABLE_SOURCES", {})


def test_operator_copy_size_must_match(monkeypatch, tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("short")
    monkeypatch.setattr(fa, "_SOURCE", None)
    monkeypatch.setenv(fa.OPERATOR_COPY_ENV, str(path))
    with pytest.raises(SourceError, match="expected"):
        fa.source()
    monkeypatch.setattr(fa, "_SOURCE", None)


def test_mirror_plan_keeps_current_when_upstream_is_older(monkeypatch):
    src = {"url": fa.S3_URL, "size": 1, "last_modified": "2026-09-02", "etag": '"e"', "via": "contractor_s3_copy",
           "probe": ""}
    monkeypatch.setattr(fa, "source", lambda demote=None: src)
    monkeypatch.setattr(fa.UsForeignAssistance, "_plan", lambda self, s: pytest.fail("must not plan"))
    with pytest.raises(SourceError) as ei:
        fa.ADAPTER.mirror_plan()
    assert ei.value.kind == "keep_current" and "2026-10-30" in str(ei.value)


def test_mirror_run_skips_keep_current(monkeypatch, tmp_path):
    from odc import mirror

    def ingest(e, out, log, resume=False):
        raise SourceError("upstream older", kind="keep_current")

    monkeypatch.setattr(mirror, "ingest", ingest)
    report = tmp_path / "r.json"
    rc = mirror.run(["us-foreign-assistance"], only_due=False, dry_run=True, log=lambda *a: None, report_path=report)
    import json
    d = json.loads(report.read_text())
    assert rc == 0 and d["failed"] == [] and d["skipped"][0]["source_id"] == "us-foreign-assistance"


def test_dot_is_null_only_in_activity_budget_amount():
    r = rec()
    r[fa.COL["activity_budget_amount"]] = "."
    assert fa.to_row(r)["activity_budget_amount"] is None
    with pytest.raises(SourceError):
        fa.to_row(rec(Current_Dollar_Amount="."))
