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
    assert len(row) == fa.NCOL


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
