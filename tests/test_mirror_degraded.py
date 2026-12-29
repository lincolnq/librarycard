"""A degraded source's ingest failure is reported but does not fail `odc mirror` (its exit code)."""
import json

from odc import mirror
from odc.http import SourceError


def _run(monkeypatch, tmp_path, status):
    cat = mirror.Catalog.load()
    sid = "us-foreign-assistance"
    entry = dict(cat.get(sid), status=status)
    monkeypatch.setattr(cat, "get", lambda s: entry)
    monkeypatch.setattr(mirror.Catalog, "load", classmethod(lambda cls: cat))

    def ingest(e, out, log, resume=False):
        raise SourceError("HTTP 403", kind="http", status=403)

    monkeypatch.setattr(mirror, "ingest", ingest)
    report = tmp_path / "r.json"
    rc = mirror.run([sid], only_due=False, dry_run=True, log=lambda *a: None, report_path=report)
    return rc, json.loads(report.read_text())


def test_degraded_failure_is_reported_but_not_fatal(monkeypatch, tmp_path):
    rc, d = _run(monkeypatch, tmp_path, "degraded")
    assert rc == 0 and d["failed"][0]["degraded"] is True


def test_healthy_failure_fails_the_run(monkeypatch, tmp_path):
    rc, d = _run(monkeypatch, tmp_path, "healthy")
    assert rc == 1 and d["failed"][0]["degraded"] is False
