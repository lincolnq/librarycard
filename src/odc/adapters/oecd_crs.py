"""OECD Creditor Reporting System (CRS), project-level records. Catalog: catalog/oecd-crs.yaml

Source: the OECD Data API (SDMX REST, keyless), dataflow OECD.DCD.FSD,DSD_CRS@DF_CRS,1.8. The dataflow holds both
aggregates (MD_DIM=_T) and the CRS microdata (MD_DIM=DD, "Project/programme"): one observation per CRS activity record
per flow type (C commitments, D disbursements) per price base (V current USD, Q constant USD of BASE_PER). Each
observation carries the CRS record attributes (OECD_ID, DONOR_AGENCY, DONOR_PROJECT_ID, titles, descriptions, policy
markers, channel of delivery, finance type, ...). This adapter always asks for MD_DIM=DD, so it never returns
aggregates.

Key order (11 dimensions): DONOR.RECIPIENT.SECTOR.MEASURE.CHANNEL.MODALITY.FLOW_TYPE.PRICE_BASE.MD_DIM.MD_ID.UNIT_MEASURE
Request: <BASE>/<key>?startPeriod=YYYY&endPeriod=YYYY&format=csvfilewithlabels. That SDMX-CSV variant puts every
component in a (code, label) column pair; the label of a dimension is kept as <DIM>_NAME. "NoRecordsFound" comes back
as HTTP 404 text/plain and means zero rows (not an error).

Codes: DONOR/RECIPIENT use codelist CL_AREA_ORG (countries are ISO3, e.g. KEN; multilateral/private donors have
codes like 1UN026 or 9PRIV1601; regional/"unspecified" recipients end in _X, e.g. F_X Africa unspecified, DPGC_X developing countries unspecified). SECTOR is the 5-digit CRS purpose code
(CL_DAC_SECTOR; health is 121xx/122xx/123xx, population and reproductive health 130xx). The SDMX key only accepts
exact codes, so the `sector_prefix` filter is applied client-side.

Why not the bulk files: the yearly "CRS <yyyy> data.zip" and CRS.parquet files on webfs-dcd.oecd.org (listed in the
dataflow's EXT_RESOURCE annotations) answer scripts with a Cloudflare challenge (cf-mitigated: challenge) as of
2026-11-30; only the readme is served. Per docs/POLICY.md we use the official API instead.

Mirror (license allowed since 2026-11-30; see evidence/licenses/oecd-crs/NOTES.md): one unit per year
(MIRROR_START_YEAR .. last full year), each a single keyless API request for every DD record of that year in current
USD (".......V.DD..", ~80 s and ~93 MB gzip on the wire for 2023). The response goes through http.download (the
license-gated cache) so an interrupted `--resume` run does not request it again, is parsed from disk as a generator,
and is evicted once the unit is done. Rows are partitioned TIME_PERIOD x RECIPIENT, so "health aid to Kenya, 2022"
reads one ~1 MB partition. Constant prices (PRICE_BASE Q) are not mirrored: they double the size and ingest time,
and OECD rebases them every release; the local odc-server still serves them from the API.
"""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import re
import time

import httpx

from .. import http
from ..http import SourceError
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter

# OECD publishes a release under a new dataflow version now and then and FREEZES the old one: 1.7 stopped at the
# October 2026 release (v20261006) and still answers, while the December 2026 release (v20261218, full 2025 year) is
# only in 1.8. So a stale pin fails silently. When change detection fires, compare this with the version served at
# .../dataflow/OECD.DCD.FSD/DSD_CRS@DF_CRS/latest (the catalog's change_detection fingerprints it too).
DATAFLOW_VERSION = "1.8"
DATAFLOW = f"OECD.DCD.FSD,DSD_CRS@DF_CRS,{DATAFLOW_VERSION}"
BASE = f"https://sdmx.oecd.org/dcd-public/rest/data/{DATAFLOW}"
STRUCTURE_URL = f"https://sdmx.oecd.org/dcd-public/rest/dataflow/OECD.DCD.FSD/DSD_CRS@DF_CRS/{DATAFLOW_VERSION}?references=all"
CODELIST_URL = "https://sdmx.oecd.org/dcd-public/rest/codelist/OECD.DCD.FSD/{}"
DIMS = ["DONOR", "RECIPIENT", "SECTOR", "MEASURE", "CHANNEL", "MODALITY", "FLOW_TYPE", "PRICE_BASE", "MD_DIM",
        "MD_ID", "UNIT_MEASURE"]
NAMED_DIMS = ["DONOR", "RECIPIENT", "SECTOR", "MEASURE", "CHANNEL", "MODALITY", "FLOW_TYPE"]
DROP = {"STRUCTURE", "STRUCTURE_ID", "STRUCTURE_NAME", "ACTION", "MD_DIM", "UNIT_MEASURE", "OBS_STATUS", "DECIMALS"}
NUMERIC = {"OBS_VALUE", "AMOUNT_TIED", "AMOUNT_UNTIED", "AMOUNT_PARTIALLY_UNTIED"}
INTEGER = {"TIME_PERIOD", "UNIT_MULT", "BIMULTI_CODE", "CATEGORY_CODE", "FINANCETYPE_CODE", "GENDER_EQUALITY",
           "ENVIRONMENT", "GOVERNANCE", "RMNCH", "DRR", "NUTRITION", "DISABILITY", "BIODIVERSITY",
           "CLIMATE_MITIGATION", "CLIMATE_ADAPTATION", "DESERTIFICATION", "NATURE_OF_SUBMISSION", "PSIFLAG_CODE"}
REQUIRED_HEADER = ["DONOR", "RECIPIENT", "SECTOR", "FLOW_TYPE", "PRICE_BASE", "MD_ID", "TIME_PERIOD", "OBS_VALUE",
                   "OECD_ID", "DONOR_AGENCY", "PROJECT_TITLE", "UNIT_MULT"]
FIRST_YEAR = 1973
MIRROR_START_YEAR = 2014   # widen by lowering this (earlier years are smaller; see the catalog caveats)
MIRROR_PRICE_BASE = "V"   # current USD only; Q (constant prices) would double the mirror
MAX_YEARS = 10
CODE_RE = re.compile(r"[A-Z0-9_]{1,12}")


def _codes(f: dict, name: str, upper: bool = True) -> list[str]:
    v = f.get(name)
    if v is None or v == "" or v == []:
        return []
    vals = v if isinstance(v, list) else [v]
    out = []
    for x in vals:
        s = str(x).strip()
        s = s.upper() if upper else s
        if not CODE_RE.fullmatch(s):
            raise FilterError(f"{name}: {x!r} is not an SDMX code (letters/digits, e.g. KEN, USA, 12262)")
        out.append(s)
    return out


def _num(v: str):
    if v == "":
        return None
    try:
        x = float(v)
    except ValueError:
        raise SourceError(f"non-numeric value {v!r} in CRS data", kind="parse") from None
    return x


def _int(v: str):
    if v == "":
        return None
    try:
        return int(v)
    except ValueError:
        return v


def layout(header: list[str]) -> list[tuple[str, int, int]]:
    """SDMX-CSV with labels: 4 leading columns (STRUCTURE, STRUCTURE_ID, STRUCTURE_NAME, ACTION), then one
    (code column, label column) pair per component. Returns [(component, code index, label index)]."""
    if header[:4] != ["STRUCTURE", "STRUCTURE_ID", "STRUCTURE_NAME", "ACTION"] or (len(header) - 4) % 2:
        raise SourceError(f"unexpected SDMX-CSV header layout: {header[:8]}...", kind="schema")
    return [(header[i], i, i + 1) for i in range(4, len(header), 2)]


def to_row(lay: list[tuple[str, int, int]], rec: list[str]) -> dict:
    row: dict = {}
    for col, ci, li in lay:
        if col in DROP:
            continue
        v = rec[ci] if ci < len(rec) else ""
        if col in NUMERIC:
            row[col] = _num(v)
        elif col in INTEGER:
            row[col] = _int(v)
        else:
            row[col] = v if v != "" else None
        if col in NAMED_DIMS:
            row[col + "_NAME"] = (rec[li] if li < len(rec) else "") or None
    return row


CODELISTS = {"area": CODELIST_URL.format("CL_AREA_ORG"), "purpose": CODELIST_URL.format("CL_DAC_SECTOR"),
             "measure": CODELIST_URL.format("CL_CRS_MEASURE")}
NOTES = [
    "Blank attributes -> null. *_NAME columns are OECD's English labels for the dimension codes. MD_ID is an "
    "observation id, not a project id: use OECD_ID (CRS record id) or DONOR_PROJECT_ID to group.",
    "BIMULTI_CODE: 1 bilateral, 3 bilateral core contributions to NGOs/PPPs, 4 multilateral outflows, 6 private "
    "development finance, 7 bilateral ex-post reporting on NGO activities, 8 triangular co-operation. Choose "
    "codes deliberately when summing (e.g. donor-country aid = 1, 3, 7, 8).",
]


def _price_note(price: str) -> str:
    return ("Project-level CRS records (MD_DIM=DD) from the OECD Data API. OBS_VALUE is USD millions (UNIT_MULT 6) in "
            f"{'current' if price == 'V' else 'constant'} prices; FLOW_TYPE D = gross disbursements, C = commitments.")


def data_url(parts: dict[str, list[str]], y0: int, y1: int) -> str:
    key = ".".join("+".join(parts.get(d, [])) for d in DIMS)
    params = {"startPeriod": str(y0), "endPeriod": str(y1), "format": "csvfilewithlabels"}
    return str(httpx.URL(f"{BASE}/{key}", params=params))


def _records(reader, url: str):
    """Check the SDMX-CSV header, then yield (header, layout, record) per data row."""
    header = next(reader, None)
    if not header:
        raise SourceError(f"{url}: empty CSV", kind="empty", url=url)
    missing = [c for c in REQUIRED_HEADER if c not in header[4::2]]
    if missing:
        raise SourceError(f"{url}: CSV lacks columns {missing}; OECD changed DSD_CRS (header: "
                          f"{header[:12]}...)", kind="schema", url=url)
    lay = layout(header)
    for rec in reader:
        if rec:
            yield header, lay, rec


class OecdCrs(SourceAdapter):
    source_id = "oecd-crs"
    version = "1.1.1"
    usage = ("One row per CRS activity record x flow type (C commitments / D gross disbursements) x price base, "
             "from the OECD Data API. Give `recipient` (ISO3 like 'KEN', or a regional code) and/or `donor` (e.g. "
             "'USA', '9PRIV1601' Gates Foundation), plus `year` or year_from/year_to. Narrow by `sector` (exact 5-digit "
             "purpose codes, e.g. 12262 malaria) or `sector_prefix` ('12' = all health purpose codes). OBS_VALUE is in "
             "USD millions (UNIT_MULT 6); default price_base 'V' = current USD, 'Q' = constant USD of BASE_PER. Rows "
             "with BIMULTI_CODE 4 are multilateral institutions' outflows (bilateral = 1): filter on it to avoid double "
             "counting, and never add commitments and disbursements together.")
    filters = [
        FilterSpec("recipient", "string_list", "Recipient codes (CL_AREA_ORG): ISO3 for countries (e.g. ['KEN']), "
                   "or regional codes ending in _X (F_X Africa unspecified, DPGC_X developing countries unspecified).",
                   example=["KEN"]),
        FilterSpec("donor", "string_list", "Donor/provider codes (CL_AREA_ORG): ISO3 for DAC countries (e.g. 'USA'), "
                   "codes like '1UN026' (WHO) or '9PRIV1601' (Gates Foundation) for others.", example=["USA"]),
        FilterSpec("year", "integer", "Single reporting year (TIME_PERIOD), e.g. 2022.", example=2022),
        FilterSpec("year_from", "integer", "First year of a range (use with year_to; at most 10 years).", example=2020),
        FilterSpec("year_to", "integer", "Last year of a range.", example=2022),
        FilterSpec("sector", "string_list", "Exact 5-digit CRS purpose codes (SECTOR), e.g. ['12262'] malaria control, "
                   "['12220'] basic health care.", example=["12262"]),
        FilterSpec("sector_prefix", "string", "Keep purpose codes starting with this (client-side): '12' health, "
                   "'122' basic health, '130' population/reproductive health, '72' emergency response.", example="12"),
        FilterSpec("flow_type", "string", "D = gross disbursements, C = commitments. Default: both.",
                   enum=["C", "D"], example="D"),
        FilterSpec("price_base", "string", "V = current USD (default), Q = constant USD (prices of BASE_PER).",
                   enum=["V", "Q"], default="V", example="V"),
        FilterSpec("measure", "string_list", "MEASURE codes, e.g. ['11'] ODA grants, ['13'] ODA loans, ['14'] other "
                   "official flows, ['30'] private development finance.", example=["11"]),
    ]
    contract = [
        ContractCase(
            name="kenya_malaria_2022_disbursements",
            filters={"recipient": ["KEN"], "year": 2022, "sector": ["12262"], "flow_type": "D"},
            min_rows=20, max_rows=200,
            required_columns=["DONOR", "DONOR_NAME", "RECIPIENT", "SECTOR", "SECTOR_NAME", "FLOW_TYPE", "OBS_VALUE",
                              "OECD_ID", "PROJECT_TITLE", "DONOR_AGENCY", "TIME_PERIOD", "MD_ID", "BIMULTI_CODE"],
            checks=[Check("RECIPIENT", one_of=["KEN"]), Check("SECTOR", one_of=["12262"]),
                    Check("FLOW_TYPE", one_of=["D"]), Check("PRICE_BASE", one_of=["V"]),
                    Check("TIME_PERIOD", one_of=[2022]), Check("OBS_VALUE", numeric=True, min=-1000, max=1000),
                    Check("UNIT_MULT", one_of=[6]), Check("MD_ID", regex=r"\d+")],
            limit=200,
            custom=lambda rows: _assert_usaid(rows),
        ),
        ContractCase(
            name="usa_to_kenya_health_2022",
            filters={"recipient": ["KEN"], "donor": ["USA"], "year": 2022, "sector_prefix": "12", "flow_type": "D"},
            min_rows=30,
            required_columns=["SECTOR", "OBS_VALUE", "CHANNEL", "MODALITY"],
            checks=[Check("DONOR", one_of=["USA"]), Check("SECTOR", regex=r"12\d{3}"),
                    Check("OBS_VALUE", numeric=True, min=-1000, max=2000)],
            limit=30,
        ),
    ]

    mirror_partition_keys = ["TIME_PERIOD", "RECIPIENT"]
    mirror_semantics = {"TIME_PERIOD": "year"}

    def mirror_plan(self):
        from ..mirror import MirrorUnit
        for y in range(MIRROR_START_YEAR, dt.date.today().year):
            yield MirrorUnit(partition={"TIME_PERIOD": str(y)}, filters={"year": y, "price_base": MIRROR_PRICE_BASE},
                             split_by=["RECIPIENT"])

    def mirror_rows(self, unit):
        """Every DD record of one year (all donors and recipients, one price base), streamed from a cached file."""
        y, price = unit.filters["year"], unit.filters["price_base"]
        url = data_url({"PRICE_BASE": [price], "MD_DIM": ["DD"]}, y, y)
        last_year = y == dt.date.today().year - 1
        notes = [_price_note(price), *NOTES,
                 "The mirror holds current-USD rows (PRICE_BASE V) from %d onward; for constant prices (Q) or earlier "
                 "years query the OECD Data API (or the local odc-server)." % MIRROR_START_YEAR]

        def gen():
            with contextlib.ExitStack() as stack:
                path = _open_year(stack, url)
                if path is None:
                    # The newest year may not be published yet: zero rows. Any other year must have records.
                    if not last_year:
                        raise SourceError(f"{url}: no CRS records for {y}", kind="empty", url=url)
                    return
                with open(path, encoding="utf-8", newline="") as fh:
                    for _header, lay, rec in _records(csv.reader(fh), url):
                        yield to_row(lay, rec)
            http.evict(url)

        return gen(), [url], notes, {"dataflow": DATAFLOW, "structure": STRUCTURE_URL, "codelists": CODELISTS}

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        recipients, donors = _codes(f, "recipient"), _codes(f, "donor")
        sectors, measures = _codes(f, "sector"), _codes(f, "measure")
        if not (recipients or donors):
            raise FilterError("give `recipient` (e.g. ['KEN']) and/or `donor` (e.g. ['USA']); a whole year of CRS "
                              "records for every recipient is ~1M rows")
        this_year = dt.date.today().year
        if f.get("year") is not None:
            if f.get("year_from") is not None or f.get("year_to") is not None:
                raise FilterError("use either `year` or `year_from`/`year_to`, not both")
            y0 = y1 = f["year"]
        elif f.get("year_from") is not None or f.get("year_to") is not None:
            y0 = f.get("year_from") or f.get("year_to")
            y1 = f.get("year_to") or f.get("year_from")
        else:
            raise FilterError("give `year` (e.g. 2022) or `year_from`/`year_to`")
        if not (FIRST_YEAR <= y0 <= y1 <= this_year):
            raise FilterError(f"years must satisfy {FIRST_YEAR} <= year_from <= year_to <= {this_year}")
        if y1 - y0 + 1 > MAX_YEARS:
            raise FilterError(f"at most {MAX_YEARS} years per request; split the range")
        prefix = (f.get("sector_prefix") or "").strip()
        if prefix and not prefix.isdigit():
            raise FilterError(f"sector_prefix must be digits, e.g. '12', got {prefix!r}")
        if prefix and sectors and not all(s.startswith(prefix) for s in sectors):
            raise FilterError("sector codes don't match sector_prefix; give one or the other")
        flow = f.get("flow_type") or ""
        price = f.get("price_base") or "V"
        parts = {"DONOR": donors, "RECIPIENT": recipients, "SECTOR": sectors, "MEASURE": measures,
                 "FLOW_TYPE": [flow] if flow else [], "PRICE_BASE": [price], "MD_DIM": ["DD"]}
        url = data_url(parts, y0, y1)

        rows: list[dict] = []
        matched = 0
        complete = True
        lay = None
        for header, rec in _stream_csv(url):
            if lay is None:
                lay = layout(header)
                i_sec = header.index("SECTOR")
            if prefix and not rec[i_sec].startswith(prefix):
                continue
            matched += 1
            if len(rows) < limit:
                rows.append(to_row(lay, rec))
            elif matched > limit:
                complete = False
                break
        notes = [_price_note(price), *NOTES]
        if not complete:
            notes.append(f"Stopped after {limit} rows; more match. Narrow the filters or raise `limit`.")
        return FetchResult(rows, [url], notes, total_available=matched if complete else None,
                           metadata={"dataflow": DATAFLOW, "structure": STRUCTURE_URL, "codelists": CODELISTS})


def _stream_csv(url: str):
    """Yield (header, record) for each data row; nothing is stored. 404 'NoRecordsFound' -> no rows.
    Retries (with backoff, honouring Retry-After) only before the first row, so a retry never duplicates rows."""
    started = False
    for attempt in range(3):
        try:
            with http.client(300) as c, c.stream("GET", url) as r:
                if r.status_code == 404:
                    body = r.read().decode("utf-8", "replace")
                    if "NoRecordsFound" in body or "No Results" in body:
                        return
                    raise SourceError(f"HTTP 404 from {url}: {body[:200]}", kind="http", url=url, status=404)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    r.read()
                    time.sleep(_backoff(r.headers.get("Retry-After"), attempt))
                    continue
                if r.status_code != 200:
                    body = r.read().decode("utf-8", "replace")
                    raise SourceError(f"HTTP {r.status_code} from {url}: {body[:300]}", kind="http", url=url,
                                      status=r.status_code)
                ctype = r.headers.get("content-type", "")
                if "csv" not in ctype:
                    raise SourceError(f"{url}: expected SDMX-CSV, got {ctype!r}", kind="parse", url=url)
                for header, _lay, rec in _records(csv.reader(_lines(r.iter_text())), url):
                    started = True
                    yield header, rec
                return
        except httpx.HTTPError as exc:
            if attempt == 2 or started:
                raise SourceError(f"{type(exc).__name__} fetching {url}: {exc}", kind="network", url=url) from exc
            time.sleep(_backoff(None, attempt))


def _backoff(retry_after: str | None, attempt: int) -> float:
    try:
        wait = float(retry_after or 0)
    except ValueError:
        wait = 0
    return min(wait or 5 * 2 ** attempt, 120)


def _open_year(stack: contextlib.ExitStack, url: str):
    """http.download (cached: the license allows it) with polite retries, since the OECD API answers bursts with 429
    and occasionally 5xx. Returns the local path, or None for 404 NoRecordsFound."""
    for attempt in range(4):
        try:
            return stack.enter_context(http.download(url, cache_allowed=True, max_age_s=2 * 86400))
        except SourceError as e:
            if e.status == 404:
                return None
            if e.status not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
            time.sleep(30 * 2 ** attempt)


def _lines(chunks):
    """Text chunks -> lines with their newlines (csv handles quoted multi-line fields)."""
    buf = ""
    for ch in chunks:
        buf += ch
        *lines, buf = buf.split("\n")
        for ln in lines:
            yield ln + "\n"
    if buf:
        yield buf


def _assert_usaid(rows: list[dict]) -> None:
    us = [r for r in rows if r["DONOR"] == "USA"]
    assert us, "expected USA (USAID) malaria disbursements to Kenya in 2022"
    assert any("Agency for International Development" in (r.get("DONOR_AGENCY") or "") for r in us), us[:2]
    assert all(r["DONOR_NAME"] for r in rows)


ADAPTER = OecdCrs()
