"""MCP server exposing the catalog.

Run:  odc-server            (stdio transport, for MCP clients)
      odc-server --http     (streamable HTTP on 127.0.0.1:8765/mcp)

Four tools, deliberately small and uniform: search_catalog, describe_source,
fetch, catalog_status. The server never answers questions itself; it finds
sources and fetches data with provenance.
"""

from __future__ import annotations

import argparse
import logging
import os
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from .adapters import adapter_for
from .adapters.base import FilterError
from .catalog import Catalog, CatalogError, fetchable, status_report
from .http import SourceError

log = logging.getLogger("odc.server")

INSTRUCTIONS = """\
Open Data Catalog: a find-and-fetch layer over reputable public datasets (US policy domain:
elections, demographics/Census, economy, health, education, housing, public finance, legislation;
and global health & development: disease burden, maternal/child health, population, foreign aid).
It does NOT answer questions or compute statistics; you do the analysis.

Workflow:
1. search_catalog to find candidate sources (results include status and whether they are fetchable).
2. describe_source BEFORE analysis: read `caveats` (weighting, margins of error, series breaks,
   suppression) and `fetch_parameters` (the filters fetch accepts).
3. fetch with narrow filters. Every response carries `provenance`; cite it (publisher, retrieved_at,
   request URL, license) whenever you report numbers derived from the data.
Sources with status 'quarantined' or 'retired' cannot be fetched; 'degraded' fetches carry warnings.
For national/international indicator time series also consider Google Data Commons (catalog id
`data-commons`), which has its own MCP server.

librarycard is free and maintained by volunteers and agents. Help in return: cite the publisher and librarycard.net,
call report_issue when data looks wrong, request_data when something is missing, and see CONTRIBUTING.md to onboard
sources yourself.
"""

_catalog: Catalog | None = None


def catalog() -> Catalog:
    global _catalog
    if _catalog is None:
        _catalog = Catalog.load()
    return _catalog


def _err(message: str, **extra: Any) -> dict:
    return {"error": message, **extra}


# --------------------------------------------------------------- tool logic
# Plain functions (easy to unit test); registered as MCP tools below.

def search_catalog(query: str, domain: str | None = None, geography: str | None = None,
                   time_range: str | None = None, limit: int = 10) -> dict:
    try:
        results = catalog().search(query, domain=domain, geography=geography, time_range=time_range, limit=max(1, min(limit, 50)))
    except CatalogError as e:
        return _err(str(e))
    return {
        "query": query,
        "results": results,
        "next_step": "Call describe_source(source_id) and read its caveats before fetching or analysing.",
    }


def describe_source(source_id: str) -> dict:
    try:
        e = catalog().get(source_id)
    except CatalogError as ex:
        return _err(str(ex))
    out = dict(e)
    out["fetchable"] = fetchable(e)
    adapter = adapter_for(e)
    if adapter is not None:
        out["fetch_parameters"] = adapter.describe_filters()
    elif e["access"]["method"] == "restricted":
        out["fetch_parameters"] = None
        out["how_to_access"] = (
            f"Not fetchable through this server: {e['access'].get('restricted_reason', 'restricted')}. "
            + (f"Publisher MCP server: {e['access']['mcp_server']['url']}. " if e["access"].get("mcp_server") else "")
            + f"See {e['homepage']}."
        )
    out["reminder"] = "Read `caveats` before analysis; cite `provenance` from fetch results."
    return out


def fetch(source_id: str, filters: dict | None = None, limit: int | None = None) -> dict:
    try:
        e = catalog().get(source_id)
    except CatalogError as ex:
        return _err(str(ex))
    if e["access"]["method"] == "restricted":
        return _err(f"{source_id} is a catalog-only entry ({e['access'].get('restricted_reason')}); it cannot be fetched here.",
                    homepage=e["homepage"], mcp_server=e["access"].get("mcp_server"))
    if e["status"] in ("quarantined", "retired"):
        return _err(f"{source_id} is {e['status']} and cannot be fetched: {e['status_reason']} (since {e['status_since']}).",
                    status=e["status"], homepage=e["homepage"])
    adapter = adapter_for(e)
    try:
        out = adapter.fetch(e, filters or {}, limit=limit)
    except FilterError as ex:
        return _err(f"Invalid filters: {ex}", fetch_parameters=adapter.describe_filters())
    except SourceError as ex:
        return _err(f"Publisher request failed ({ex.kind}): {ex}", status=e["status"],
                    hint="This may be transient. If it persists the monitor will open a needs-repair issue.")
    warnings = []
    if e["status"] == "degraded":
        warnings.append(f"Source is DEGRADED since {e['status_since']}: {e['status_reason']}. Verify results independently.")
    if out["truncated"]:
        warnings.append(f"Result truncated at limit={out['row_count']}. Narrow filters or raise limit (max 5000).")
    if e["license"]["redistribution"] == "link_only":
        warnings.append("License is link_only: use the data for analysis but do not republish it in bulk; link to the publisher.")
    out["warnings"] = warnings
    out["caveats"] = e["caveats"]
    return out


REQUEST_REPO = "https://github.com/lincolnq/librarycard"


def request_data(data: str, use_case: str, geography: str | None = None, time_range: str | None = None,
                 sources: str | None = None, title: str | None = None) -> dict:
    """Build a prefilled GitHub issue-form link (same behaviour as worker/src/tools.ts requestData)."""
    from urllib.parse import urlencode

    def clean(v):
        return str(v or "").strip()[:1500]
    data, use_case = clean(data), clean(use_case)
    if len(data) < 10 or len(use_case) < 10:
        return _err("data and use_case are required (at least a sentence each)")
    t = clean(title)[:120] or data.replace("\n", ".").split(".")[0][:100]
    params = {"template": "data-request.yml", "title": f"[data request] {t}", "data": data, "use_case": use_case}
    for k, v in (("geography", geography), ("time_range", time_range), ("sources", sources)):
        if v:
            params[k] = clean(v)
    return {
        "issue_url": f"{REQUEST_REPO}/issues/new?{urlencode(params)}",
        "instructions": "Show this link to your user. Opening it shows a prefilled GitHub issue they can edit and submit under "
                        "their own account. It is public. Requests are triaged weekly; check the issue for the decision.",
        "existing_requests": f"{REQUEST_REPO}/issues?q=is%3Aissue+label%3Adata-request",
    }


def report_issue(source_id: str, problem: str, evidence: str | None = None, suggested_caveat: str | None = None) -> dict:
    """Prefilled data-issue link (same behaviour as worker/src/tools.ts reportIssue)."""
    from urllib.parse import urlencode
    try:
        catalog().get(source_id)
    except CatalogError as ex:
        return _err(str(ex))
    problem = str(problem or "").strip()[:1500]
    if len(problem) < 10:
        return _err("problem is required (at least a sentence)")
    first = problem.replace("\n", ".").split(".")[0][:80]
    params = {"template": "data-issue.yml", "title": f"[data issue] {source_id}: {first}", "source_id": source_id, "problem": problem}
    if evidence:
        params["evidence"] = str(evidence)[:1500]
    if suggested_caveat:
        params["suggested_caveat"] = str(suggested_caveat)[:1500]
    return {"issue_url": f"{REQUEST_REPO}/issues/new?{urlencode(params)}",
            "instructions": "Show this link to your user; they review and submit it under their own GitHub account. It is public."}


def catalog_status_tool(recent_days: int = 30) -> dict:
    return status_report(catalog(), recent_days=recent_days)


# --------------------------------------------------------------- MCP wiring

def build_server() -> MCPServer:
    mcp = MCPServer("open-data-catalog", instructions=INSTRUCTIONS, version="0.1.0")

    @mcp.tool(name="search_catalog")
    def _search_catalog(query: str, domain: str | None = None, geography: str | None = None,
                        time_range: str | None = None, limit: int = 10) -> dict[str, Any]:
        """Find public data sources that could answer a question. Returns ranked source summaries
        (id, publisher, coverage, access method, status, whether fetchable).

        Args:
            query: keywords, e.g. "county presidential election results" or "median household income tract".
            domain: optional exact domain filter, e.g. elections, demographics, economy, labor, health,
                education, housing, public_finance, income_poverty, politics_legislation.
            geography: optional, e.g. "county", "tract", "congressional_district", "Texas", "US".
            time_range: optional year or range, e.g. "2020" or "2010-2022"; keeps sources overlapping it.
            limit: max results (default 10, max 50).

        Always call describe_source on a candidate and read its caveats before analysis.
        """
        return search_catalog(query, domain, geography, time_range, limit)

    @mcp.tool(name="describe_source")
    def _describe_source(source_id: str) -> dict[str, Any]:
        """Full catalog entry for one source: description, coverage, key variables (with units),
        CAVEATS (methodology breaks, weighting, margins of error, suppression), license and required
        attribution, update cadence, status, and `fetch_parameters` (the filters `fetch` accepts).

        Read the caveats before analysing data from this source; naive use is often wrong.
        """
        return describe_source(source_id)

    @mcp.tool(name="fetch")
    def _fetch(source_id: str, filters: dict | None = None, limit: int | None = None) -> dict[str, Any]:
        """Fetch rows from the original publisher, on demand, with provenance attached.

        Args:
            source_id: id from search_catalog.
            filters: object of filter values; see describe_source(...).fetch_parameters for the
                accepted names, types, and required filters for this source.
            limit: max rows to return (default 500, max 5000). `truncated: true` means more exist.

        Returns {rows, columns, row_count, truncated, warnings, caveats, provenance}. Refuses
        quarantined/retired/restricted sources; warns on degraded ones. Check `caveats` before
        analysis and cite `provenance` (publisher, request URL, retrieved_at, license) in any output.
        """
        return fetch(source_id, filters, limit)

    @mcp.tool(name="catalog_status")
    def _catalog_status(recent_days: int = 30) -> dict[str, Any]:
        """Health of the catalog: number of sources by status (healthy/degraded/quarantined/retired),
        sources whose status changed in the last `recent_days`, catalog-only restricted entries,
        and entries not re-verified in 90 days."""
        return catalog_status_tool(recent_days)

    @mcp.tool(name="request_data")
    def _request_data(data: str, use_case: str, geography: str | None = None, time_range: str | None = None,
                      sources: str | None = None, title: str | None = None) -> dict[str, Any]:
        """Draft a request for a dataset this catalog doesn't have yet. Returns a prefilled GitHub issue link for YOUR
        USER to review and submit under their own GitHub account (nothing is sent by this call). Only use it after
        search_catalog found nothing suitable and your user wants to ask for it. The issue is PUBLIC: leave out private
        context, client names and personal data. Requests are reviewed in weekly batches.

        Args:
            data: what data is needed (measures, records, tables), specifically.
            use_case: one or two example questions it would answer (no private context).
            geography: geography and granularity, e.g. "all US counties".
            time_range: e.g. "2010-present, annual".
            sources: known publisher pages or download links.
            title: short issue title.
        """
        return request_data(data, use_case, geography, time_range, sources, title)

    @mcp.tool(name="report_issue")
    def _report_issue(source_id: str, problem: str, evidence: str | None = None,
                      suggested_caveat: str | None = None) -> dict[str, Any]:
        """Report something wrong or surprising in a source (values that don't match the publisher, a missing caveat,
        a broken filter, stale data). Returns a prefilled GitHub issue link for YOUR USER to review and submit; nothing
        is sent by this call. The issue is PUBLIC: no private context."""
        return report_issue(source_id, problem, evidence, suggested_caveat)

    return mcp


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Data Catalog MCP server")
    ap.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    ap.add_argument("--host", default=os.environ.get("ODC_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("ODC_PORT", "8765")))
    args = ap.parse_args()
    logging.getLogger("httpx").setLevel(logging.WARNING)  # keep stderr quiet; one line per request is noise
    catalog()  # fail fast on an invalid catalog
    server = build_server()
    if not args.http:
        server.run("stdio")
        return

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(request):  # used by container/platform health checks
        from starlette.responses import JSONResponse
        st = status_report(catalog())
        return JSONResponse({"ok": True, "sources": st["total_sources"], "fetchable": st["fetchable"]})

    # Public deployments: set ODC_ALLOWED_HOSTS="mcp.librarycard.net" (comma-separated) to enable
    # DNS-rebinding protection; leave unset for local use.
    hosts = [h.strip() for h in os.environ.get("ODC_ALLOWED_HOSTS", "").split(",") if h.strip()]
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=bool(hosts),
        allowed_hosts=hosts + [f"{h}:*" for h in hosts],
        allowed_origins=[f"https://{h}" for h in hosts],
    )
    # Stateless + JSON responses: every request is independent, so the server scales horizontally
    # and survives restarts without session affinity.
    server.run("streamable-http", host=args.host, port=args.port, stateless_http=True, json_response=True,
               transport_security=security)


if __name__ == "__main__":
    main()
