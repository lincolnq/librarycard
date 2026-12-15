"""Upstream change fingerprints (shared by monitor/detect_changes.py and the mirror ingest).

See docs/SCHEMA.md#change_detection for the methods.
"""

from __future__ import annotations

import hashlib
import json
import re

from . import http
from .http import SourceError


def extract_json_path(data, path: str):
    """Tiny path language: a.b[0].c, a[key=value].b, a[*].b (list of values)."""
    tokens = re.findall(r"[^.\[\]]+|\[[^\]]*\]", path)
    cur = [data]
    for tok in tokens:
        nxt = []
        for node in cur:
            if tok.startswith("["):
                inner = tok[1:-1]
                if not isinstance(node, list):
                    continue
                if inner == "*":
                    nxt.extend(node)
                elif "=" in inner:
                    k, v = inner.split("=", 1)
                    nxt.extend(x for x in node if isinstance(x, dict) and str(x.get(k)) == v)
                else:
                    i = int(inner)
                    if -len(node) <= i < len(node):
                        nxt.append(node[i])
            else:
                if isinstance(node, dict) and tok in node:
                    nxt.append(node[tok])
        cur = nxt
    if not cur:
        raise SourceError(f"json_path {path!r} matched nothing", kind="schema")
    return cur[0] if len(cur) == 1 else cur


def probe_csv(url: str) -> tuple[bool, str]:
    """One plain HEAD of ``url`` (no retries, no GET fallback, nothing that could pass a bot challenge).

    True only for HTTP 200 with a CSV content type. Anything else (e.g. a Cloudflare 403 challenge page) is reported
    in the detail string and must never be treated as data. Used by ``http_headers.preferred_url``."""
    try:
        with http.client(30) as c:
            r = c.head(url)
    except Exception as exc:  # noqa: BLE001 - any failure just means "not usable"
        return False, f"{type(exc).__name__}"
    ctype = r.headers.get("content-type", "")
    ok = r.status_code == 200 and "csv" in ctype.lower()
    extra = " cf-mitigated=" + r.headers["cf-mitigated"] if r.headers.get("cf-mitigated") else ""
    return ok, f"HTTP {r.status_code} {ctype.split(';')[0]}{extra}".strip()


MAX_ITEMS = 5000


def fingerprint(cd: dict) -> tuple[str, str]:
    """Return (fingerprint, human-readable detail)."""
    return fingerprint_with_items(cd)[:2]


def diff_items(previous: list[str] | None, current: list[str] | None) -> tuple[list[str], list[str]] | None:
    """(added, removed) between two item lists, or None when either side is unknown."""
    if previous is None or current is None:
        return None
    a, b = set(previous), set(current)
    return sorted(b - a), sorted(a - b)


def fingerprint_with_items(cd: dict) -> tuple[str, str, list[str] | None]:
    """Return (fingerprint, human-readable detail, items).

    ``items`` is the full list behind a list-valued signal (regex matches, or a json_field path that yields a list of
    scalars), so the monitor can say what was added or removed: the detail string is truncated and two long lists
    usually look identical in it. None for other signals or lists longer than MAX_ITEMS."""
    method = cd["method"]
    url = cd["url"]
    params = cd.get("params")
    if method == "http_headers":
        r = http.head(url, params=params)
        wanted = cd.get("headers") or ["etag", "last-modified"]
        vals = {h: r.headers.get(h) for h in wanted}
        if not any(vals.values()):
            raise SourceError(f"none of headers {wanted} present on {url}; pick another method", kind="schema", url=url)
        detail = ", ".join(f"{k}={v}" for k, v in vals.items() if v)
        if cd.get("preferred_url"):
            # Recorded, not hashed: the official host's challenge is intermittent, and hashing its state would turn
            # every flip into a "change" (and a re-ingest).
            ok, why = probe_csv(cd["preferred_url"])
            detail += f"; preferred_url {'served' if ok else 'not served'} ({why})"
        return hashlib.sha256(json.dumps(vals, sort_keys=True).encode()).hexdigest()[:16], detail, None
    r = http.request("GET", url, params=params, retries=2)
    if method == "content_hash":
        h = hashlib.sha256(r.content).hexdigest()
        return h[:16], f"sha256={h[:16]} bytes={len(r.content)}", None
    if method == "json_field":
        try:
            data = r.json()
        except ValueError:
            raise SourceError(f"{url} did not return JSON", kind="parse", url=url) from None
        paths = cd["json_path"] if isinstance(cd["json_path"], list) else [cd["json_path"]]
        vals = {p: extract_json_path(data, p) for p in paths}
        s = json.dumps(vals, sort_keys=True, default=str)
        items = None
        if len(paths) == 1:
            v = vals[paths[0]]
            if isinstance(v, list) and len(v) <= MAX_ITEMS and all(isinstance(x, (str, int, float)) for x in v):
                items = sorted({str(x) for x in v})
        return hashlib.sha256(s.encode()).hexdigest()[:16], s[:400], items
    if method == "regex":
        rx = re.compile(cd["pattern"])
        found = [m.group(1) if m.groups() else m.group(0) for m in rx.finditer(r.text)]
        if not found:
            raise SourceError(f"pattern {cd['pattern']!r} matched nothing at {url}", kind="schema", url=url)
        uniq = sorted(set(found))
        s = json.dumps(uniq)
        return hashlib.sha256(s.encode()).hexdigest()[:16], f"matches={s[:300]}", uniq if len(uniq) <= MAX_ITEMS else None
    raise ValueError(f"unknown change_detection method {method}")
