"""Offline tests for monitor/detect_changes.py and monitor/file_issues.py."""
import datetime as dt
import importlib.util
import sys
from pathlib import Path

import pytest

from odc.http import SourceError

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "monitor" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


dc = load("detect_changes")
fi = load("file_issues")
rc = load("run_contracts")


def test_json_path():
    data = {"a": [{"k": "x", "v": 1}, {"k": "y", "v": 2}], "b": {"c": [5, 6]}}
    assert dc.extract_json_path(data, "a[k=y].v") == 2
    assert dc.extract_json_path(data, "b.c[1]") == 6
    assert dc.extract_json_path(data, "a[*].v") == [1, 2]
    with pytest.raises(SourceError):
        dc.extract_json_path(data, "a[k=z].v")


def test_detect_lifecycle(cat, monkeypatch):
    sid = "noaa-nclimgrid-daily"
    fps = iter([("aaa", "d1", None), ("aaa", "d1", None), ("bbb", "d2", None)])
    monkeypatch.setattr(dc, "fingerprint_with_items", lambda cd: next(fps))
    state = {}
    r1 = dc.run(cat, state, force_all=True, only={sid})
    assert r1["changed"] == [] and state[sid]["fingerprint"] == "aaa"  # baseline, no report
    r2 = dc.run(cat, state, force_all=True, only={sid})
    assert r2["changed"] == []
    r3 = dc.run(cat, state, force_all=True, only={sid})
    assert r3["changed"][0]["previous_detail"] == "d1" and r3["changed"][0]["new_detail"] == "d2"


def test_detect_reports_added_and_removed_items(cat, monkeypatch):
    """List-valued signals: the truncated detail usually looks identical, so the report names what moved."""
    sid = "unicef-data-warehouse"
    fps = iter([("aaa", "m", ["A(1.0)", "B(1.0)"]), ("bbb", "m", ["A(1.0)", "B(1.1)", "C(1.0)"]), ("ccc", "h", None)])
    monkeypatch.setattr(dc, "fingerprint_with_items", lambda cd: next(fps))
    state = {}
    dc.run(cat, state, force_all=True, only={sid})
    assert state[sid]["items"] == ["A(1.0)", "B(1.0)"]
    ch = dc.run(cat, state, force_all=True, only={sid})["changed"][0]
    assert ch["added"] == ["B(1.1)", "C(1.0)"] and ch["removed"] == ["B(1.0)"]
    _, body = fi.changed_body(ch, cat.get(sid) if hasattr(cat, "get") else None)
    assert "| Added | `B(1.1)`, `C(1.0)` |" in body and "| Removed | `B(1.0)` |" in body
    ch = dc.run(cat, state, force_all=True, only={sid})["changed"][0]  # no item list now: no diff claimed
    assert "added" not in ch and "items" not in state[sid]


def test_fingerprint_items(monkeypatch):
    from odc import changes

    class R:
        text = "Dataflow=UNICEF:CME(1.0) Dataflow=UNICEF:PT(1.0) Dataflow=UNICEF:CME(1.0)"

        def json(self):
            return {"value": [{"Code": "SEX"}, {"Code": "AGEGROUP"}]}
    monkeypatch.setattr(changes.http, "request", lambda *a, **k: R())
    fp, detail, items = changes.fingerprint_with_items({"method": "regex", "url": "https://x", "pattern": r"UNICEF:([A-Z]+\([0-9.]+\))"})
    assert items == ["CME(1.0)", "PT(1.0)"] and changes.fingerprint({"method": "regex", "url": "https://x", "pattern": r"UNICEF:([A-Z]+\([0-9.]+\))"}) == (fp, detail)
    assert changes.fingerprint_with_items({"method": "json_field", "url": "https://x", "json_path": "value[*].Code"})[2] == ["AGEGROUP", "SEX"]
    assert changes.fingerprint_with_items({"method": "json_field", "url": "https://x", "json_path": "value"})[2] is None
    assert changes.diff_items(None, ["a"]) is None and changes.diff_items(["a", "b"], ["b", "c"]) == (["c"], ["a"])


def test_detect_errors_need_two_strikes(cat, monkeypatch):
    sid = "noaa-nclimgrid-daily"

    def boom(cd):
        raise SourceError("down", kind="network")
    monkeypatch.setattr(dc, "fingerprint_with_items", boom)
    state = {}
    r1 = dc.run(cat, state, force_all=True, only={sid})
    assert r1["unreachable"] == [] and len(r1["errors_below_threshold"]) == 1
    r2 = dc.run(cat, state, force_all=True, only={sid})
    assert r2["unreachable"][0]["consecutive_errors"] == 2


def test_not_due(cat):
    sid = "noaa-nclimgrid-daily"
    e = cat.get(sid)
    t = dc.now()
    assert not dc.is_due(e, {"last_checked": t.isoformat()}, t)
    assert dc.is_due(e, {"last_checked": (t - dt.timedelta(days=8)).isoformat()}, t)


def _contract_report(failing: list[str], passing: list[str] = ()):
    res = []
    for s in failing:
        res.append({"source_id": s, "status": "healthy", "status_since": "2026-01-01", "passed": False,
                    "cases": [{"case": "c1", "passed": False, "kind": "schema", "message": "missing columns ['x']", "seconds": 1, "rows": 0}]})
    for s in passing:
        res.append({"source_id": s, "status": "healthy", "status_since": "2026-01-01", "passed": True, "cases": []})
    return {"results": res, "quarantine_overdue": []}


def test_issue_create_then_dedup(cat):
    sid = "census-acs-summary-file"
    gh = fi.DryRun()
    fi.plan_and_file(gh, cat, {"changed": [], "unreachable": [], "checked": []}, _contract_report([sid]))
    assert len(gh.actions) == 1 and gh.actions[0]["action"] == "create"
    created = gh.actions[0]
    assert created["title"].startswith(f"[{sid}]") and created["labels"] == ["needs-repair"]
    assert "odc contract" in created["body"] and "missing columns" in created["body"]

    # Second run with the same failure and an existing open issue -> no new action.
    existing = {"needs-repair": [{"number": 7, "title": created["title"], "body": created["body"]}]}
    gh2 = fi.DryRun(existing)
    fi.plan_and_file(gh2, cat, {"changed": []}, _contract_report([sid]))
    assert gh2.actions == []

    # Different failure -> comment on the existing issue, not a new issue.
    rep = _contract_report([sid])
    rep["results"][0]["cases"][0]["message"] = "HTTP 404"
    gh3 = fi.DryRun(existing)
    fi.plan_and_file(gh3, cat, {"changed": []}, rep)
    assert [a["action"] for a in gh3.actions] == ["comment"] and gh3.actions[0]["number"] == 7


def test_source_changed_issue(cat):
    gh = fi.DryRun()
    ch = {"changed": [{"source_id": "noaa-nclimgrid-daily", "method": "http_headers", "url": "https://x", "previous_detail": "etag=1",
                       "new_detail": "etag=2", "new_fingerprint": "f2", "previous_fingerprint": "f1", "previous_checked": "t"}]}
    fi.plan_and_file(gh, cat, ch, {"results": []})
    a = gh.actions[0]
    assert a["labels"] == ["source-changed"] and "Re-check the license" in a["body"] and "etag=2" in a["body"]


def test_systemic_escalation(cat):
    failing = [f"src-{i}" for i in range(5)]
    gh = fi.DryRun()
    fi.plan_and_file(gh, cat, {"checked": failing + ["ok-1"]}, _contract_report(failing, ["ok-1"]))
    assert len(gh.actions) == 1 and gh.actions[0]["labels"] == ["needs-human"]


def test_quarantine_backoff():
    assert [d for d in range(0, 35) if rc.quarantine_retry_due(d)] == [1, 2, 4, 8, 16, 30, 31, 32, 33, 34]


def test_mirror_failure_becomes_repair_issue(cat):
    rep = {"failed": [{"source_id": "census-pep", "kind": "http", "error": "HTTP 404 from https://www2.census.gov/x"}]}
    gh = fi.DryRun()
    fi.plan_and_file(gh, cat, {"changed": []}, fi.merge_mirror_failures({"results": []}, rep))
    assert len(gh.actions) == 1 and gh.actions[0]["labels"] == ["needs-repair"]
    assert "mirror_ingest" in gh.actions[0]["body"] and "odc mirror census-pep" in gh.actions[0]["body"]


def test_alternating_failures_comment_once_each(cat):
    """Monitor and mirror report different output for one source; neither may re-comment once it has been posted."""
    sid = "census-acs-summary-file"
    a, b = _contract_report([sid]), _contract_report([sid])
    b["results"][0]["cases"][0]["message"] = "HTTP 403"
    gh = fi.DryRun()
    fi.plan_and_file(gh, cat, {"changed": []}, a)
    created = gh.actions[0]
    issue = {"number": 7, "title": created["title"], "body": created["body"]}
    gh2 = fi.DryRun({"needs-repair": [issue]})
    fi.plan_and_file(gh2, cat, {"changed": []}, b)
    assert [x["action"] for x in gh2.actions] == ["comment"]
    gh3 = fi.DryRun({"needs-repair": [issue]})
    gh3.comments = lambda n: [{"body": gh2.actions[0]["body"]}]
    for rep in (a, b):
        fi.plan_and_file(gh3, cat, {"changed": []}, rep)
    assert gh3.actions == []


def test_degraded_source_gets_no_followups(cat):
    sid = "census-acs-summary-file"
    entry = dict(cat.get(sid), status="degraded")

    class C:
        entries = {**cat.entries, sid: entry}

    rep = _contract_report([sid])
    gh = fi.DryRun({"needs-repair": [{"number": 7, "title": f"[{sid}] needs repair: x", "body": "old"}]})
    fi.plan_and_file(gh, C, {"changed": []}, rep)
    assert gh.actions == []
    gh2 = fi.DryRun()  # no open issue yet: still created
    fi.plan_and_file(gh2, C, {"changed": []}, rep)
    assert [x["action"] for x in gh2.actions] == ["create"]
