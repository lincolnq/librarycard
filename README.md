# Open Data Catalog + MCP service

A find-and-fetch layer over high-quality public datasets for **US domestic policy research** (elections and politics,
demographics and Census, economy and labor, health, education, housing, public finance, disasters) and **global
health & development** (disease burden, maternal and child health, population, foreign aid), exposed as an
[MCP](https://modelcontextprotocol.io) server.

Agents use it to **discover** which sources can answer a question, **understand** coverage and caveats, and
**fetch** data on demand from the original publisher, with provenance attached. They do the analysis themselves.

- It does not answer questions or ship precomputed "answers".
- It mirrors data only where the license allows redistribution, and serves it with full provenance. Other sources are
  listed with instructions to fetch them from the publisher.
- It does not handle data needing sign-up, keys or data-use agreements. Those sources get catalog-only `restricted`
  entries so agents know they exist (e.g. the Census Data API, Google Data Commons).

The repo is maintained mostly by autonomous agents. **Start with [CLAUDE.md](CLAUDE.md).**

## Using the MCP server

**Hosted:** add `https://mcp.librarycard.net/mcp` to your MCP client as a Streamable HTTP server. No key is needed.
Redistributable sources are served from a mirror that is refreshed when publishers release new data
(see [docs/MIRROR.md](docs/MIRROR.md)).

**Local** (fetches directly from publishers, including `link_only` sources):

```bash
uv venv && . .venv/bin/activate && uv pip install -e .
odc-server                 # stdio transport
odc-server --http          # streamable HTTP at http://127.0.0.1:8765/mcp
```

Example MCP client config (stdio):

```json
{"mcpServers": {"open-data-catalog": {"command": "/path/to/repo/.venv/bin/odc-server"}}}
```

MCP clients launch stdio servers with a minimal environment. If you are behind a TLS-intercepting proxy, pass
`HTTPS_PROXY` and `SSL_CERT_FILE` (or `REQUESTS_CA_BUNDLE`) in the server's `env` config. Optional settings:
`ODC_CACHE_DIR` (default `~/.cache/open-data-catalog`), `ODC_CACHE=0` to disable caching, `ODC_HTTP_TIMEOUT`.

Tools:

| Tool | Returns |
|---|---|
| `search_catalog(query, domain?, geography?, time_range?, limit?)` | Ranked source summaries, including status and whether each is fetchable |
| `describe_source(source_id)` | Full entry: coverage, key variables, **caveats**, license, status, and `fetch_parameters` |
| `fetch(source_id, filters, limit?)` | `rows` + `provenance` (publisher, request URLs, retrieval time, license, citation) + caveats + warnings. Refuses quarantined, retired and restricted sources; warns on degraded ones |
| `request_data(data, use_case, ...)` | A prefilled GitHub issue link for the user to submit when the catalog lacks something. Requests are triaged weekly ([docs/REQUESTS.md](docs/REQUESTS.md)) |
| `catalog_status()` | Counts by status, recent status changes, catalog-only entries, entries not re-verified in 90 days |

## How it stays healthy

- `monitor.yml` runs daily with no LLM. `monitor/detect_changes.py` polls each source's change signal. `monitor/run_contracts.py`
  runs live contract tests on a rotating sample. `monitor/file_issues.py` opens deduplicated GitHub issues:
  `source-changed`, `needs-repair`, and `needs-human` for systemic failures.
- Scheduled agents act on those issues following [docs/RUNBOOKS.md](docs/RUNBOOKS.md) and [docs/POLICY.md](docs/POLICY.md).

## Docs

- [CLAUDE.md](CLAUDE.md): orientation for agents
- [docs/POLICY.md](docs/POLICY.md): scope, licensing, status transitions, network, escalation (binding)
- [docs/ADDING_A_SOURCE.md](docs/ADDING_A_SOURCE.md): onboarding checklist
- [docs/RUNBOOKS.md](docs/RUNBOOKS.md): handling monitor issues
- [docs/SCHEMA.md](docs/SCHEMA.md): catalog fields, change detection, schema evolution
