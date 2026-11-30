import { test } from "node:test";
import assert from "node:assert/strict";
import { clearCache, fetchParameters, query, type Manifest, type Store } from "../src/mirror.ts";
import { Tools } from "../src/tools.ts";
import { handleApi, handleMcp, handleRpc } from "../src/index.ts";

async function gz(text: string): Promise<Uint8Array> {
  const s = new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"));
  return new Uint8Array(await new Response(s).arrayBuffer());
}

// Build a tiny mirror for a fake entry, in the exact format src/odc/mirror.py writes.
async function fixture(metadata: Record<string, any> = {}) {
  const rowsByState: Record<string, any[]> = {
    GA: [{ year: 2020, state_po: "GA", state_fips: "13", candidate: "BIDEN, JOSEPH R. JR", candidatevotes: 2473633 },
         { year: 2020, state_po: "GA", state_fips: "13", candidate: "TRUMP, DONALD J.", candidatevotes: 2461854 },
         { year: 2016, state_po: "GA", state_fips: "13", candidate: "TRUMP, DONALD J.", candidatevotes: 2089104 }],
    WY: [{ year: 2020, state_po: "WY", state_fips: "56", candidate: "TRUMP, DONALD J.", candidatevotes: 193559 }],
  };
  const chunks: Uint8Array[] = [];
  const partitions: any[] = [];
  let off = 0;
  for (const [st, rows] of Object.entries(rowsByState)) {
    const blob = await gz(rows.map((r) => JSON.stringify(r)).join("\n") + "\n");
    partitions.push({ k: { state_po: st }, c: 0, p: 0, o: off, n: blob.length, r: rows.length, u: [st === "GA" ? 1 : 0] });
    chunks.push(blob);
    off += blob.length;
  }
  const pack = new Uint8Array(off);
  let o = 0;
  for (const c of chunks) { pack.set(c, o); o += c.length; }
  const manifest: Manifest = {
    format: 1, source_id: "fake-src", release: "R1", ingested_at: "2026-11-25T00:00:00+00:00", adapter_version: "1.0.0",
    row_count: 4, packs: ["pack-0.bin"], partitions, partition_keys: ["state_po"], required_filters: [],
    semantics: { state_po: "state_postal", state_fips: "state_fips" },
    columns: { year: { type: "integer", nulls: 0, min: 2016, max: 2020 }, state_po: { type: "string", nulls: 0 },
               state_fips: { type: "string", nulls: 0 }, candidate: { type: "string", nulls: 0 }, candidatevotes: { type: "integer", nulls: 0 } },
    notes: ["note"], metadata, upstream: { urls: ["https://example.gov/data.csv", "https://example.gov/ga.csv"], fingerprint: "x", detail: "v1" },
    license: {},
  };
  const objects: Record<string, Uint8Array | string> = {
    "mirror/fake-src/current.json": JSON.stringify({ release: "R1", manifest: "mirror/fake-src/R1/manifest.json" }),
    "mirror/fake-src/R1/manifest.json": JSON.stringify(manifest),
    "mirror/fake-src/R1/pack-0.bin": pack,
  };
  const reads: string[] = [];
  const store: Store = {
    async get(key, opts) {
      const v = objects[key];
      if (v === undefined) return null;
      reads.push(key + (opts?.range ? `@${opts.range.offset}+${opts.range.length}` : ""));
      const bytes = typeof v === "string" ? new TextEncoder().encode(v) : v;
      const slice = opts?.range ? bytes.slice(opts.range.offset, opts.range.offset + opts.range.length) : bytes;
      return { arrayBuffer: async () => slice.buffer.slice(slice.byteOffset, slice.byteOffset + slice.byteLength), text: async () => new TextDecoder().decode(slice) };
    },
  };
  const entry = {
    id: "fake-src", name: "Fake", publisher: { name: "Pub" }, homepage: "https://example.gov", description: "d",
    domains: ["elections"], tags: [], coverage: { geography: "US", countries: ["US"], geographic_granularity: ["state"], time_range: { start: "2016", end: "2020" }, unit_of_observation: "x" },
    access: { method: "bulk_download", endpoints: [] }, license: { name: "CC0", url: "u", redistribution: "allowed", commercial_use: "yes", attribution: "Pub, Fake." },
    key_variables: [{ name: "candidatevotes", definition: "votes", unit: "votes" }], caveats: ["a caveat that matters"], status: "healthy",
    status_reason: "ok", status_since: "2026-11-24", last_verified: "2026-11-24", adapter: "fake", adapter_version: "1.0.0", _mirrored: true,
  };
  const restricted = { ...entry, id: "locked", _mirrored: false, access: { method: "restricted", restricted_reason: "needs key", endpoints: [] } };
  clearCache();
  return { tools: new Tools([entry, restricted], store), reads };
}

test("fetch reads only matching partitions, with provenance", async () => {
  const { tools, reads } = await fixture();
  const out: any = await tools.fetch("fake-src", { state_po: "13", year: 2020 }, undefined, 10); // FIPS accepted for postal column
  assert.equal(out.row_count, 2);
  assert.deepEqual(out.rows.map((r: any) => r.candidatevotes), [2473633, 2461854]);
  assert.equal(reads.filter((r) => r.includes("pack-0.bin")).length, 1, "only the GA partition is read");
  assert.equal(out.provenance.mirrored_at, "2026-11-25T00:00:00+00:00");
  assert.deepEqual(out.provenance.original_urls, ["https://example.gov/ga.csv"], "cites only the files behind the rows read");
  assert.ok(out.provenance.citation.includes("https://example.gov/ga.csv"));
  assert.deepEqual(out.caveats, ["a caveat that matters"]);
});

test("ranges, contains, columns, limit/truncation", async () => {
  const { tools } = await fixture();
  let out: any = await tools.fetch("fake-src", { candidatevotes: { gte: 2000000 }, candidate: { contains: "trump" } }, ["state_po", "year"], 10);
  assert.deepEqual(out.rows, [{ state_po: "GA", year: 2020 }, { state_po: "GA", year: 2016 }]);
  out = await tools.fetch("fake-src", {}, undefined, 2);
  assert.equal(out.row_count, 2);
  assert.equal(out.truncated, true);
});

test("fetch returns variable_labels only for the result's columns", async () => {
  const { tools } = await fixture({ variable_labels: { candidatevotes: "votes", other_col: "x" }, tables: { t: "T" } });
  const out: any = await tools.fetch("fake-src", { state_po: "WY" }, ["state_po", "candidatevotes"], 10);
  assert.deepEqual(out.metadata, { variable_labels: { candidatevotes: "votes" }, tables: { t: "T" } });
});

test("errors are helpful", async () => {
  const { tools } = await fixture();
  let out: any = await tools.fetch("fake-src", { nope: 1 });
  assert.match(out.error, /unknown filter column/);
  out = await tools.fetch("locked", {});
  assert.match(out.error, /cannot be fetched/);
  assert.ok(out.how_to_access);
  out = await tools.fetch("no-such", {});
  assert.match(out.error, /Unknown source_id/);
  const d: any = await tools.describe("fake-src");
  assert.deepEqual(d.fetch_parameters.partition_keys[0].values, ["GA", "WY"]);
  assert.equal(d.fetch_parameters.columns.find((c: any) => c.name === "candidatevotes").definition, "votes");
});

test("MCP JSON-RPC: initialize, tools/list, tools/call, notifications", async () => {
  const { tools } = await fixture();
  const init: any = await handleRpc({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18" } }, tools);
  assert.equal(init.result.protocolVersion, "2025-06-18");
  const future: any = await handleRpc({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2099-01-01" } }, tools);
  assert.equal(future.result.protocolVersion, "2025-11-25");
  assert.equal(await handleRpc({ jsonrpc: "2.0", method: "notifications/initialized" }, tools), null);
  const list: any = await handleRpc({ jsonrpc: "2.0", id: 2, method: "tools/list" }, tools);
  assert.deepEqual(list.result.tools.map((t: any) => t.name).sort(), ["catalog_status", "describe_source", "fetch", "report_issue", "request_data", "search_catalog"]);
  const call: any = await handleRpc({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "fetch", arguments: { source_id: "fake-src", filters: { state_po: "WY" } } } }, tools);
  assert.equal(call.result.structuredContent.row_count, 1);
  assert.equal(call.result.isError, false);
  const bad: any = await handleRpc({ jsonrpc: "2.0", id: 4, method: "nope" }, tools);
  assert.equal(bad.error.code, -32601);
});

test("request_data builds a prefilled issue link and stores nothing", async () => {
  const { tools, reads } = await fixture();
  const before = reads.length;
  const out: any = await tools.call("request_data", { data: "Precinct-level 2024 general election results for Wisconsin", use_case: "Which precincts swung most between 2020 and 2024?", geography: "Wisconsin precincts" });
  const u = new URL(out.issue_url);
  assert.equal(u.origin + u.pathname, "https://github.com/lincolnq/librarycard/issues/new");
  assert.equal(u.searchParams.get("template"), "data-request.yml");
  assert.equal(u.searchParams.get("geography"), "Wisconsin precincts");
  assert.match(u.searchParams.get("title")!, /^\[data request\] Precinct-level/);
  assert.equal(reads.length, before);
  assert.match((await tools.call("request_data", { data: "x", use_case: "y" }) as any).error, /required/);
});

test("report_issue builds a prefilled data-issue link for known sources only", async () => {
  const { tools } = await fixture();
  const out: any = await tools.call("report_issue", { source_id: "fake-src", problem: "Georgia 2020 totals don't match the state's certified results.", evidence: "state_po=GA year=2020" });
  const u = new URL(out.issue_url);
  assert.equal(u.searchParams.get("template"), "data-issue.yml");
  assert.equal(u.searchParams.get("source_id"), "fake-src");
  assert.match((await tools.call("report_issue", { source_id: "nope", problem: "something is wrong here" }) as any).error, /Unknown source_id/);
});

test("prefix filter", async () => {
  const { tools } = await fixture();
  const out: any = await tools.fetch("fake-src", { candidate: { prefix: "trump" } }, ["state_po", "year"], 10);
  assert.equal(out.row_count, 3);
});

test("prefix on a code column is not zero-padded; state names are accepted", async () => {
  const { tools } = await fixture();
  // state_fips has semantic state_fips: a partial code "1" must stay "1" (padding made it "01" and matched nothing).
  const p: any = await tools.fetch("fake-src", { state_fips: { prefix: "1" } }, ["state_po"], 10);
  assert.deepEqual([...new Set(p.rows.map((r: any) => r.state_po))], ["GA"]);
  const byName: any = await tools.fetch("fake-src", { state_po: "Georgia", state_fips: "wyoming" }, undefined, 10);
  assert.equal(byName.row_count, 0);
  const ga: any = await tools.fetch("fake-src", { state_po: "georgia", state_fips: "Georgia" }, undefined, 10);
  assert.equal(ga.row_count, 3);
});

test("malformed JSON-RPC and API input get errors, not exceptions", async () => {
  const { tools } = await fixture();
  const post = (body: string) => new Request("https://x/mcp", { method: "POST", body, headers: { "content-type": "application/json" } });
  const nul = await handleMcp(post("null"), tools);
  assert.equal(((await nul.json()) as any).error.code, -32600);
  const batchNull: any = await (await handleMcp(post("[null, 5]"), tools)).json();
  assert.deepEqual(batchNull.map((r: any) => r.error.code), [-32600, -32600]);
  const big = JSON.stringify(Array.from({ length: 11 }, (_, i) => ({ jsonrpc: "2.0", id: i, method: "ping" })));
  assert.equal((await handleMcp(post(big), tools)).status, 400, "oversized batch refused");
  const api = (body: string) => handleApi(new Request("https://x/api/fetch", { method: "POST", body }), new URL("https://x/api/fetch"), tools);
  assert.equal((await api("null")).status, 400);
  const badCols: any = await (await api(JSON.stringify({ source_id: "fake-src", filters: {}, columns: "year" }))).json();
  assert.match(badCols.error, /columns must be a list/);
});

// A source with a `table` partition key added later: the old table is the default, and small new tables are keyed by
// table alone (sparse Country Code / Fiscal Year), as us-foreign-assistance does.
async function tablesFixture() {
  const parts: [Record<string, string>, any[]][] = [
    [{ table: "transactions", "Country Code": "KEN", "Fiscal Year": "2023" },
     [{ table: "transactions", "Country Code": "KEN", "Fiscal Year": "2023", amt: 1 }, { table: "transactions", "Country Code": "KEN", "Fiscal Year": "2023", amt: 2 }]],
    [{ table: "transactions", "Country Code": "KEN", "Fiscal Year": "2022" }, [{ table: "transactions", "Country Code": "KEN", "Fiscal Year": "2022", amt: 3 }]],
    [{ table: "summary_agency" },
     [{ table: "summary_agency", Agency: "USAID", "Country Code": "KEN", "Fiscal Year": "2023", current_amount: 100 },
      { table: "summary_agency", Agency: "USAID", "Country Code": "WLD", "Fiscal Year": "2023", current_amount: 50 },
      { table: "summary_agency", Agency: "USAID", "Country Code": "KEN", "Fiscal Year": "2022", current_amount: 70 },
      { table: "summary_agency", Agency: "STATE", "Country Code": "KEN", "Fiscal Year": "2023", current_amount: 9 }]],
  ];
  const chunks: Uint8Array[] = [];
  const partitions: any[] = [];
  let off = 0;
  for (const [k, rows] of parts) {
    const blob = await gz(rows.map((r) => JSON.stringify(r)).join("\n") + "\n");
    partitions.push({ k, c: 0, p: 0, o: off, n: blob.length, r: rows.length });
    chunks.push(blob);
    off += blob.length;
  }
  const pack = new Uint8Array(off);
  let o = 0;
  for (const c of chunks) { pack.set(c, o); o += c.length; }
  const m: Manifest = {
    format: 1, source_id: "tables-src", release: "R1", ingested_at: "2026-11-30T00:00:00+00:00", adapter_version: "1.1.0",
    row_count: 7, packs: ["pack-0.bin"], partitions, partition_keys: ["table", "Country Code", "Fiscal Year"], required_filters: [],
    partition_defaults: { table: "transactions" }, sparse_keys: ["Country Code", "Fiscal Year"], semantics: { "Fiscal Year": "year" },
    columns: { table: { type: "string", nulls: 0 }, "Country Code": { type: "string", nulls: 0 }, "Fiscal Year": { type: "string", nulls: 0 },
               amt: { type: "integer", nulls: 0 }, Agency: { type: "string", nulls: 0 }, current_amount: { type: "integer", nulls: 0 } },
    notes: [], metadata: {}, upstream: { urls: [], fingerprint: null, detail: null }, license: {},
  };
  const store: Store = {
    async get(_key, opts) {
      const slice = opts?.range ? pack.slice(opts.range.offset, opts.range.offset + opts.range.length) : pack;
      return { arrayBuffer: async () => slice.buffer.slice(slice.byteOffset, slice.byteOffset + slice.byteLength), text: async () => "" };
    },
  };
  return { m, store };
}

test("partition_defaults keep old queries on the default table", async () => {
  const { m, store } = await tablesFixture();
  const r = await query(store, m, { "Country Code": "KEN", "Fiscal Year": "2023" }, undefined, 100);
  assert.deepEqual(r.rows.map((x) => x.amt), [1, 2], "summary rows with the same Country Code/Fiscal Year are not mixed in");
  assert.equal(r.partitions_read, 1);
  assert.deepEqual(r.defaults_applied, { table: "transactions" });
  const all = await query(store, m, {}, undefined, 100);
  assert.deepEqual(all.rows.map((x) => x.table), ["transactions", "transactions", "transactions"]);
  const amt = await query(store, m, { amt: { gte: 2 } }, undefined, 100);
  assert.deepEqual(amt.rows.map((x) => x.amt), [2, 3]);
});

test("sparse partitions are read and their rows filtered on the missing keys", async () => {
  const { m, store } = await tablesFixture();
  const r = await query(store, m, { table: "summary_agency", Agency: "USAID", "Fiscal Year": { gte: 2023 } }, ["Country Code", "current_amount"], 100);
  assert.deepEqual(r.rows, [{ "Country Code": "KEN", current_amount: 100 }, { "Country Code": "WLD", current_amount: 50 }]);
  assert.equal(r.partitions_read, 1);
  assert.deepEqual(r.defaults_applied, {});
  const ken = await query(store, m, { table: "summary_agency", "Country Code": "KEN" }, undefined, 100);
  assert.deepEqual(ken.rows.map((x) => x.current_amount), [100, 70, 9]);
  const both = await query(store, m, { table: ["transactions", "summary_agency"], "Country Code": "KEN", "Fiscal Year": "2022" }, undefined, 100);
  assert.deepEqual(both.rows.map((x) => x.amt ?? x.current_amount), [3, 70]);
  const fp = fetchParameters(m, [{ name: "table", definition: "which table" }]);
  const tableKey = fp.partition_keys.find((k: any) => k.name === "table");
  assert.equal(tableKey.default, "transactions");
  assert.equal(tableKey.definition, "which table");
  assert.deepEqual(tableKey.values, ["summary_agency", "transactions"]);
  assert.deepEqual(fp.partition_keys.find((k: any) => k.name === "Fiscal Year").values, ["2022", "2023"], "no undefined value from sparse partitions");
});
