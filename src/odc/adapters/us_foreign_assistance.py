"""ForeignAssistance.gov complete dataset (US foreign assistance transactions). Catalog: catalog/us-foreign-assistance.yaml

Publisher: U.S. Department of State, Office of Foreign Assistance Oversight (ForeignAssistance.gov). One CSV of every
reported obligation and disbursement (plus older budget-type transactions) by recipient country/region, managing
agency, implementing partner, sector, activity and fiscal year. 56 columns, ~3.75 GB, ~4.9M rows, no quoted newlines
seen, "NULL" as the missing-value marker.

Which file (operator decision 2026-11-30, evidence/licenses/us-foreign-assistance/NOTES.md):
* OFFICIAL_URL (foreignassistance.gov/static/...) is the publisher's file but sits behind a Cloudflare bot challenge
  (HTTP 403, cf-mitigated: challenge). We never try to pass it.
* S3_URL is the copy in the S3 bucket of DevTech Systems, the contractor that runs the site. It is keyless, supports
  Range requests, and is labelled by its Last-Modified date (2026-09-02 = "September 2026 release").
* `source()` makes ONE plain HEAD of OFFICIAL_URL per process (changes.probe_csv). If that returns HTTP 200 with a CSV
  content type, the official file is used; otherwise the S3 copy. A challenge page is never parsed: the probe needs
  200 + CSV, every read checks the HTTP status, and every row must have exactly the 56 expected fields. The challenge
  was intermittent on 2026-11-30, so if a later request in the same fetch or mirror plan is challenged (403), that
  operation switches to the S3 copy once (`source(demote=...)`); the official host is never retried. A challenge
  in the middle of a mirror unit fails the ingest loudly. The catalog's change_detection records the same probe in
  its detail (http_headers + preferred_url) but does not hash it.

File layout facts this adapter relies on (checked 2026-11-30, enforced at read time):
* Rows are sorted by `Country ID` (ISO 3166 numeric for countries; 1000+ for Kosovo and regional/worldwide
  "countries", e.g. 1002 WLD World, 1033 SSN Sub-Saharan Africa Region). A row that goes backwards raises.
* So a country's rows are one contiguous byte range. `_lower_bound()` binary-searches the file with small Range reads
  (`_row_at()` reads 128 KB at an offset and syncs to the next line that parses as a 56-field row).

Local fetch: requires `Country Code`; maps it to `Country ID` (COUNTRY_IDS, built from the 2026-09-02 file), seeks to
that country's block and streams only it.

Mirror (docs/MIRROR.md): partitions `Country Code` / `Fiscal Year`. Units are byte ranges of ~UNIT_BYTES, with every
cut moved back to the first row of the country it falls in, so no country (and hence no partition) spans two units.
Each unit streams its range once (generator; flat memory) and is checkpointed by `odc mirror --resume`. Rows of the six
former states with no Country Code (NO_CODE_IDS) go to one extra unit (partitions Country Code "" / Fiscal Year).
Regional and worldwide programmes (Country ID 1000+, codes like WLD, SSN) are ordinary partitions under their codes.

Summary tables (adapter 1.1.0): the publisher's own aggregate files, dated like the complete file and read the same way
(official file if a plain HEAD says it is served as CSV, else the S3 copy; `table_source()`). Each is a few MB, read
whole. A `table` column/partition key selects them; it defaults to "transactions" (here and, via the manifest's
`partition_defaults`, in the Worker), so queries written before 1.1.0 return exactly what they did. Summary partitions
are keyed by `table` only (`mirror_sparse_keys`: they carry no Country Code / Fiscal Year key, and the Worker filters
their rows on those columns), so "one agency, all countries, all years" is one small read.

Operator-supplied copy (operator decision 2026-12-17, NOTES.md): the operator downloaded the official 2026-10-30
complete CSV in a browser and supplied it. With ODC_FA_OPERATOR_COPY=<local path> set (and the file's size equal to
OPERATOR_COPY["size"]), `source()` reads that file instead (via "operator_copy"; recorded URL = OFFICIAL_URL, reads
go to the local file through `_LOCAL`). The summary files were not supplied, so they stay on the S3 copy. Because the
S3 copy is older than the operator copy, a mirror plan WITHOUT the operator copy raises kind "keep_current" while
the only upstream is older than OPERATOR_COPY["last_modified"]: `odc mirror` then keeps the current mirror (skip,
not failure) instead of replacing October data with September data.

Personal data (POLICY §Scope 3): see `redact_partner()`. The summary and budget files have no partner names.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import os
import re
from typing import Iterator

from .. import http
from ..changes import probe_csv
from ..http import SourceError
from .base import Check, ContractCase, FetchResult, FilterError, FilterSpec, SourceAdapter

S3_BASE = "https://s3.amazonaws.com/files.explorer.devtechlab.com/"
OFFICIAL_BASE = "https://foreignassistance.gov/static/"
S3_URL = S3_BASE + "us_foreign_aid_complete.csv"
OFFICIAL_URL = OFFICIAL_BASE + "us_foreign_aid_complete.csv"
OPERATOR_COPY_ENV = "ODC_FA_OPERATOR_COPY"
OPERATOR_COPY = {"last_modified": "2026-10-30", "size": 3_775_113_209, "supplied": "2026-12-17",
                 "zip_sha256": "a6a73b0fcf7e32b5fb4899fe5f3dfc7f8dc9a0bafe64f1fe06fad05983e8b0a7"}
_LOCAL: dict[str, str] = {}  # url -> local file holding exactly that file (the operator copy)
DICTIONARY_URL = "https://s3.amazonaws.com/files.explorer.devtechlab.com/DataDictionary_ForeignAssistancegov.pdf"
OFFICIAL_DICTIONARY_URL = "https://foreignassistance.gov/static/DataDictionary_ForeignAssistancegov.pdf"
UNIT_BYTES = 250_000_000      # mirror unit target size (a few minutes of parsing each)
PROBE_BYTES = 128 * 1024      # bytes read per binary-search step
SCAN_WINDOW = 2_000_000       # stop bisecting when the window is this small, then stream through it

HEADER = [
    "Country ID", "Country Code", "Country Name", "Region ID", "Region Name", "Income Group ID", "Income Group Name",
    "Income Group Acronym", "Managing Agency ID", "Managing Agency Acronym", "Managing Agency Name",
    "Managing Sub-agency or Bureau ID", "Managing Sub-agency or Bureau Acronym", "Managing Sub-agency or Bureau Name",
    "Implementing Partner Category ID", "Implementing Partner Category Name", "Implementing Partner Sub-category ID",
    "Implementing Partner Sub-category Name", "Implementing Partner ID", "Implementing Partner Name",
    "International Category ID", "International Category Name", "International Sector Code",
    "International Sector Name", "International Purpose Code", "International Purpose Name", "US Category ID",
    "US Category Name", "US Sector ID", "US Sector Name", "Funding Account ID", "Funding Account Name",
    "Funding Agency ID", "Funding Agency Name", "Funding Agency Acronym", "Foreign Assistance Objective ID",
    "Foreign Assistance Objective Name", "Aid Type Group ID", "Aid Type Group Name", "Activity ID", "Submission ID",
    "Activity Name", "Activity Description", "Activity Project Number", "Activity Start Date", "Activity End Date",
    "Transaction Type ID", "Transaction Type Name", "Fiscal Year", "Transaction Date", "Current Dollar Amount",
    "Constant Dollar Amount", "aid_type_id", "aid_type_name", "activity_budget_amount", "submission_activity_id",
]
NCOL = len(HEADER)
COL = {c: i for i, c in enumerate(HEADER)}
I_CID, I_CODE, I_FY = COL["Country ID"], COL["Country Code"], COL["Fiscal Year"]
INT_COLS = {c for c in HEADER if c.endswith(" ID") and c != "Funding Account ID"} | {"aid_type_id",
                                                                                      "submission_activity_id"}
NUM_COLS = {"Current Dollar Amount", "Constant Dollar Amount", "activity_budget_amount"}
ISO_DATE_COLS = {"Activity Start Date", "Activity End Date"}
TXN_DATE = "Transaction Date"
MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV",
                                       "DEC"], 1)}
DDMONYYYY = re.compile(r"(\d{2})([A-Z]{3})(\d{4})")
ROW_START = re.compile(rb"\n\d{1,5},")

# ------------------------------------------------------------------ tables

TRANSACTIONS = "transactions"
_TXN_AMOUNTS = ["Transaction Type ID", "Transaction Type Name", "Fiscal Year", "current_amount", "constant_amount"]
# table -> the publisher's file, its label on the site's Data page, the exact header (checked on every read) and grain.
# All are dated 2026-09-02 in the S3 bucket, the same release as the complete file.
SUMMARY_TABLES: dict[str, dict] = {
    "summary_managing_agency": {
        "file": "us_foreign_aid_implementing.csv", "label": "Managing Agency Summary",
        "header": ["Managing Agency ID", "Managing Agency Acronym", "Managing Agency Name", "Country Code",
                   "Country Name", *_TXN_AMOUNTS],
        "grain": "Managing Agency x Country x Transaction Type x Fiscal Year, FY2001+"},
    "summary_funding_agency": {
        "file": "us_foreign_aid_funding.csv", "label": "Funding Agency Summary",
        "header": ["Funding Agency ID", "Funding Agency Acronym", "Funding Agency Name", "Funding Account ID",
                   "Funding Account Name", "Country Code", "Country Name", *_TXN_AMOUNTS],
        "grain": "Funding Agency x Funding Account x Country x Transaction Type x Fiscal Year, FY2001+"},
    "summary_country": {
        "file": "us_foreign_aid_country.csv", "label": "Country Summary",
        "header": ["Country Code", "Country Name", "Region ID", "Region Name", "Income Group Acronym",
                   "Income Group Name", *_TXN_AMOUNTS],
        "grain": "Country x Transaction Type x Fiscal Year, all agencies; obligations FY1946+, the rest FY2001+"},
    "summary_dac_sector": {
        "file": "us_foreign_aid_dac_sector.csv", "label": "OECD/DAC Sector Summary",
        "header": ["International Category ID", "International Category Name", "International Sector Code",
                   "International Sector Name", *_TXN_AMOUNTS],
        "grain": "OECD/DAC sector x Transaction Type x Fiscal Year, all countries and agencies, FY2001+"},
    "summary_usg_sector": {
        "file": "us_foreign_aid_usg_sector.csv", "label": "USG Sector Summary",
        "header": ["US Category ID", "US Category Name", "US Sector ID", "US Sector Name", "Country Code",
                   "Country Name", *_TXN_AMOUNTS],
        "grain": "USG sector x Country x Transaction Type x Fiscal Year, FY2001+"},
    "budget": {
        "file": "us_foreign_budget_complete.csv", "label": "Complete budget dataset",
        "header": ["Country ID", "Country Code", "Country Name", "Region ID", "Region Name", "Income Group ID",
                   "Income Group Name", "Income Group Acronym", "Managing Sub-agency or Bureau ID",
                   "Managing Sub-agency or Bureau Acronym", "Managing Sub-agency or Bureau Name", "Operating Unit",
                   "International Category ID", "International Category Name", "International Sector Code",
                   "International Sector Name", "International Purpose Code", "International Purpose Name",
                   "US Category ID", "US Category Name", "US Sector ID", "US Sector Name", "Funding Account ID",
                   "Funding Account Name", "Funding Agency ID", "Funding Agency Name", "Funding Agency Acronym",
                   "OCO Flag", "Activity ID", "Activity Name", "Activity Description", *_TXN_AMOUNTS],
        "grain": "budget line (President's Budget Requests and Appropriated and Planned only) x Country x sector x "
                 "funding account x Fiscal Year, FY2004+"},
}
TABLES = [TRANSACTIONS, *SUMMARY_TABLES]
SUMMARY_AMOUNTS = {"current_amount", "constant_amount"}
SUMMARY_MIN_BYTES = 100_000   # smallest plausible summary file (the DAC sector file is ~220 KB)
TABLE_NOTE = (
    "Tables (filter `table`; it defaults to 'transactions'): 'transactions' = one row per transaction from the complete "
    "file (Current/Constant Dollar Amount). The publisher's own pre-aggregated files (amounts in current_amount and "
    "constant_amount, USD): " + "; ".join(f"'{t}' = {v['label']} ({v['grain']})" for t, v in SUMMARY_TABLES.items())
    + ". For 'how much did agency X disburse per year' use table 'summary_managing_agency', filter `Managing Agency "
    "Acronym` and `Transaction Type Name`='Disbursements', and sum current_amount by Fiscal Year over all Country Code "
    "rows (these include the regional and 'World' rows). Never add different Transaction Type Names together.")

# ------------------------------------------------------------------ personal data (POLICY §Scope 3)

INDIVIDUAL_LABEL = "Individual (redacted)"
# Implementing partners reviewed on 2026-11-30 (full scan of the 2026-09-02 file, 14,591 distinct partner names) and
# judged to be private individuals (mostly sole-proprietor contractors in the "Enterprises" categories). Stored as
# sha16(normalised name) so the names themselves are not published in this repository.
INDIVIDUAL_NAME_SHA16 = frozenset({
    "009e0f2e06a35528", "027e278387939868", "04c186e8741d0633", "08f89af6cbd6cd9d", "099156304da7dd2a",
    "0ab7c7c77c0421ca", "0f9b5f334707bc4a", "1014bfd7ecf83534", "117290eead14afcb", "15f78e7fb7a69581",
    "16dfb50d3b44a3cc", "174e844c475fffb0", "186c882cd90d7ca2", "1c0a4ccaf3b5605e", "2046640800cb6a00",
    "236f8def029a9ce5", "24ed471fc1570a10", "25cbc325af6f1d63", "273105336032637c", "276c017c71a9e2e6",
    "2c536f243013a294", "2d8c5528792b66dd", "2fea8573ffdec27b", "31d29c6479d08b50", "33ebf7c38c4114f2",
    "33f089ff9a78bad2", "346a12c0d62acf14", "361ce6331260d6bd", "3804ee3ba9e243a1", "38740ccf154bf61b",
    "3b0d34999b949c59", "3b10cca7f7c08c61", "3b7e6388a4479733", "3e0c43dfcd2ba52e", "4020bd44897ce5fa",
    "4068d0bf0b12d1ea", "40e286bb84c95737", "422526926be80e8f", "42804e81db89262a", "4925a011a673438d",
    "4f9d82ec9bc02f3f", "57fb9cff05e15246", "589998023146f4b2", "58cb2720ee64a27d", "6343d524694f4cd7",
    "63e5d3abe0fb2aee", "644c6e1ea40165e9", "66c6e27f40901830", "678766b154fb83f6", "6a5c024edfc32521",
    "6ac57e49e0d3484e", "6cdc53c52aae200f", "6d4d3463af649226", "6e447795400d36e6", "6ef308c233423b17",
    "7be556882618b29a", "7db986e8bf37bdf3", "7dd0fae09cda3f82", "7f64621c7e16d7be", "81a03893a0b5eae1",
    "824e4926341e2b8a", "82b50ef99d0d0ce5", "847c666a63262049", "86b364ecc005a96a", "872aff60fd393d25",
    "8cea0b72ed9cf2b1", "8d27f2794b906194", "94849e589384b416", "950f750f9aaefef4", "97d389e42ad26925",
    "9b8ee584b1697ba1", "a013248d6fe210f1", "a030368165f87015", "a105296ebf9d335b", "a28e69a4368e28ce",
    "a41ab69815e437dd", "a54ed7b28444cb3a", "a923239ca353974f", "aa30ad5532742f07", "b320b5be0cd67fad",
    "b4888fa4651bb120", "b6bc5720124e0ba3", "b8a2436e3faabae3", "b8cbcd804db48aac", "bd34f7887644706e",
    "bf5185309a9ae5ef", "c03a5a983364de3f", "c26ca13cf5de5828", "c40fb070f97aedf4", "c4a3ecc673fb4b92",
    "c4c5331de11feb25", "c4fcc5e88a876dd9", "c53e4e417682bca9", "c54fdbfc84ef06ee", "c5aad7cbdd0f0e6c",
    "c9b32f65ce1b1666", "ca2f8d508def9a20", "d4873a4352c2a45a", "d48d66277ae2c806", "d578cb30eebcf0e1",
    "d5b4db660d9fbea7", "d964eb11b58d5199", "daa750c4494f973e", "dd59b64178823c1f", "df6d1b2ed8c7edc1",
    "e04dbb56dc17799b", "e548d40a5ceda08d", "e581956e5ac5e165", "e60d0330444f62ae", "e7167b7050fdc59e",
    "e862cb19ef5112ce", "eab78dcafc93a12a", "ed577b5418f418a5", "ee5632ce4375fa71", "efc3d40c3e460efb",
    "f14cd357d854cb8b", "f1b80ec871dd56fc", "f2affd89d8fd951f", "f43553c5c4ba9257", "f57c983e77e2e493",
    "f9885f32a0cfe928", "fab608c0542fdfcd",
})
# Rules for names that appear in later releases (reviewed list above takes precedence; all rules skip names with an
# organisation word or a digit):
#  1. "Surname, Given [Given] [Initial]"   2. a ", FOP" suffix (Ukrainian sole proprietor)
#  3. Enterprises/NGO partners of 2-5 plain words whose first or last word is a common given name (GIVEN_NAMES).
ORG_WORDS = re.compile(
    r"(?i)\b(inc|incorporated|llc|llp|lp|pllc|ltd|limited|corp|corporation|company|co|comp|group|associates|asociados|"
    r"international|institute|university|college|foundation|association|society|council|services?|consult\w*|"
    r"partners|agency|government|ministry|bank|fund|trust|org\w*|network|center|centre|program\w*|project\w*|"
    r"committee|commission|alliance|federation|church|ministries|mission|school|hospital|clinic|enterprises?|"
    r"entreprises?|vendors?|redacted|other|unspecified|systems|solutions|technolog\w*|research|development|global|plc|"
    r"gmbh|sa|sarl|sarlu|ag|bv|pvt|pty|nv|srl|ltda|lda|apc|pc|cia|union|board|office|department|authority|coop\w*|"
    r"trading|industries|industry|construction|contract\w*|engineering|media|communications?|management|holdings|"
    r"ventures|world|national|health|medical|pharma\w*|labs?|laborator\w*|hotels?|travel|security|logistics|"
    r"transport|energy|power|water|food|farm\w*|agri\w*|press|publish\w*|studio|productions?|design|marketing|tech|"
    r"software|academy|education\w*|training|the|of|and|for|de|du|la|el|des|y|et|fundaci\w*|funda\w*|asociaci\w*|"
    r"associa\w*|instituto|comit\w*|centro|universidad|universit\w*|ong|ngo|cbo|club|youth|women|community|"
    r"initiative|forum|movement|action|aid|relief|care|hope|life|children|friends|support|bureau|workshop|motors?|"
    r"electric\w*|garments?|insurance|supplies|supply|printing|investments?|capital|resources|digital|fashion|"
    r"distribution|brands?|zoo|house|charities|convent|conference|brothers|arquitectos|advisors|photography|shop|"
    r"store|events|copy|internet|resturant|restaurant|est|jv|sc|sl|sas|ab|as|oy|kft|ooo|too|pt|cv|sprl|ets|"
    r"etablissement|groupe|groupement|grupo|consortium|social)\b")
GIVEN_NAMES = frozenset("""
    aaron abdou abdoulaye abdul abdullah abdullahi abena abraham achieng adam adama ade adebayo adel adrian ahmad
    ahmed aisha ajay akinyi akua alain alan albert alberto alejandra alejandro alex alexander alexandra alexis alfred
    ali alice alicia allan alma ama amadou amanda amani amina amir amy ana andre andrea andrei andres andrew angel
    angela angelica anil ann anna anne annie anthony antoine antonio arthur ashley aziz baraka barbara bashir ben
    benjamin bernard beth betty bill blessing bob bongani boris brandon brenda brian bruce carl carla carlos carmen
    carol caroline catherine cecilia charles charlotte cheikh chen chris christian christina christine christopher
    chukwuemeka claire claudia colin craig cristina cynthia dan daniel daniela danielle darius david deborah denis
    dennis diana diego dimitri dina donald donna doris dorothy douglas edgar eduardo edward efua elena elizabeth
    ellen emily emma emmanuel eric erica erik ernesto esther eugene eva evelyn fatima fatou felipe felix fernando
    florence francis francisco frank fred frederick gabriel gary george gerald gilbert gloria grace greg gregory
    guillermo halima hamid hana hannah harold harry hassan hector helen henry hussein ian ibrahim ibrahima irene
    isaac isabel ivan jabulani jack jacob jacqueline jamal james jan jane janet jason javier jean jeff jeffrey
    jennifer jeremy jessica jesus jim joan joanna joe john johnny jonathan jorge jose josef joseph josephine joshua
    juan judith julia julian julie juma justin kamal kamau karen karim kate katherine kathleen kelly kenneth kevin
    khalid kim kimani kofi kristen kristin kwabena kwame larry laura lauren lawrence leila leon leonard lerato linda
    lisa lucas lucia luis luz lynn mahmoud mamadou mandla manuel marc marcela marco margaret maria mariam marie
    marina mario mark martha martin mary matthew maurice mehmet melissa michael michel michelle miguel mike mohamed
    mohammad mohammed monica moses moussa muhammad musa musyoka mutua mwangi nadia nancy natalia nathalie neema ngozi
    nicholas nicole nina njeri nkosana noah nomvula norma nyambura ochieng odhiambo olga oluwaseun omar oscar otieno
    pablo pamela patricia patrick paul paula pedro peter philip pierre rachel rafael ralph ramon raul raymond rebecca
    rehema ricardo richard robert roberto rodrigo roger ronald rosa ruth ryan said salim samuel sandra sara sarah
    scott sean sergei sergio sharon simon sipho sofia stephen steven susan tamara tatenda tendai teresa thabo themba
    thomas timothy tom tony valentina vanessa victor victoria vincent virginia walter wanjiku wanjiru wayne william
    wisam yasmin yaw yusuf zainab
""".split())
COMMA_NAME = re.compile(r"^[A-Z][a-z'\-]+( [A-Z][a-z'\-]+){0,2}, [A-Z][a-z'\-]{2,}( [A-Z][a-z'\-]+)*( [A-Z]\.?)?$")
# Organisations that the rules would flag (reviewed 2026-11-30); organisation names are not personal data.
NOT_INDIVIDUALS = frozenset(_n.lower() for _n in [
    "Operation Blessing", "Leonard Cheshire Disability", "Raise Your Voice Saint Lucia", "Scott Wilson Nepal",
    "Knight Frank", "Obshchee Delo, Oo", "Finca Triunfo Verde, Sociedad Civil", "Gulf Region Division, Coe",
    "Continental Business Invest, Societatea CU Raspundere Limita", "Task Force Olympia, Mnd-N"])


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def is_individual(name: str | None, category: str | None) -> bool:
    if not name:
        return False
    if hashlib.sha256(_norm(name).encode()).hexdigest()[:16] in INDIVIDUAL_NAME_SHA16:
        return True
    if re.search(r",\s*FOP\s*$", name):
        return True
    if _norm(name) in NOT_INDIVIDUALS:
        return False
    if ORG_WORDS.search(name) or re.search(r"\d", name):
        return False
    if COMMA_NAME.match(name.strip()):
        return True
    words = re.findall(r"[^\s,]+", name)
    if (category or "").startswith(("Enterprises", "NGO")) and 2 <= len(words) <= 5 and all(
            re.fullmatch(r"[A-Za-z][A-Za-z'\-.]*", w) for w in words):
        return words[0].lower() in GIVEN_NAMES or words[-1].lower() in GIVEN_NAMES
    return False


def redact_partner(row: dict) -> dict:
    """Replace a private individual's name with INDIVIDUAL_LABEL (category, sub-category and the publisher's numeric
    partner id are kept); the same name is also removed from the activity name/description/number if it appears."""
    name = row.get("Implementing Partner Name")
    if is_individual(name, row.get("Implementing Partner Category Name")):
        row["Implementing Partner Name"] = INDIVIDUAL_LABEL
        pat = re.compile(re.escape(name.strip()), re.I)
        for c in ("Activity Name", "Activity Description", "Activity Project Number"):
            if row.get(c) and pat.search(row[c]):
                row[c] = pat.sub(INDIVIDUAL_LABEL, row[c])
    return row


# ------------------------------------------------------------------ source selection

_SOURCE: dict | None = None
_TABLE_SOURCES: dict[str, dict] = {}


def source(demote: str | None = None) -> dict:
    """Which complete file to read, decided once per process: the official file if one plain HEAD says it is served
    as CSV, else the contractor's S3 copy. Returns {url, size, last_modified, etag, via, probe}.

    The official host's challenge was intermittent on 2026-11-30 (some HEADs got 200 text/csv, most 403). So if a
    later request to the official file is challenged, callers switch the whole operation to the S3 copy once
    (`source(demote=reason)`); nothing retries the official host."""
    global _SOURCE
    if demote is not None:
        _SOURCE = None
    if _SOURCE is None:
        _SOURCE = _operator_copy() or _resolve(OFFICIAL_URL, S3_URL, demote, 1_000_000)
    return _SOURCE


def _operator_copy() -> dict | None:
    path = os.environ.get(OPERATOR_COPY_ENV)
    if not path:
        return None
    size = os.path.getsize(path)
    if size != OPERATOR_COPY["size"]:
        raise SourceError(f"{OPERATOR_COPY_ENV}: {size} bytes, expected {OPERATOR_COPY['size']} (the 2026-10-30 "
                          "official file)", kind="schema")
    _LOCAL[OFFICIAL_URL] = path
    return {"url": OFFICIAL_URL, "size": size, "last_modified": OPERATOR_COPY["last_modified"],
            "etag": f"zip-sha256:{OPERATOR_COPY['zip_sha256'][:16]}", "via": "operator_copy",
            "probe": f"{OFFICIAL_URL}: not probed (operator-supplied copy, supplied {OPERATOR_COPY['supplied']})"}


def _iter_bytes(url: str, start: int = 0, end: int | None = None) -> Iterator[bytes]:
    """http.iter_bytes, or the operator's local copy of `url` (end inclusive, as in http.iter_bytes)."""
    path = _LOCAL.get(url)
    if path is None:
        yield from http.iter_bytes(url, start=start, end=end)
        return
    with open(path, "rb") as fh:
        fh.seek(start)
        left = None if end is None else end - start + 1
        while left is None or left > 0:
            b = fh.read(1 << 20 if left is None else min(1 << 20, left))
            if not b:
                return
            if left is not None:
                left -= len(b)
            yield b


def _read_range(url: str, start: int, length: int) -> bytes:
    path = _LOCAL.get(url)
    if path is None:
        return http.read_range(url, start, length)
    with open(path, "rb") as fh:
        fh.seek(start)
        return fh.read(length)


def table_source(table: str, demote: str | None = None) -> dict:
    """`source()` for one summary/budget file. It follows the complete file so that all tables come from the same
    release where possible: if the complete file is read from the S3 copy, so is this file (and the official host is
    not contacted again); if the official complete file is served, this file's official copy gets the same one plain
    HEAD, falling back to its S3 copy. The release of each table is in its notes and metadata."""
    if demote is not None:
        _TABLE_SOURCES.pop(table, None)
    if table not in _TABLE_SOURCES:
        f = SUMMARY_TABLES[table]["file"]
        if demote is None and source()["via"] == "operator_copy":
            demote = ("the operator supplied only the complete file (October 2026); this summary file is read from "
                      "the S3 copy (September 2026 release)")
        elif demote is None and source()["via"] != "official":
            demote = "the complete file is read from the S3 copy, so this table is too (same release)"
        _TABLE_SOURCES[table] = _resolve(OFFICIAL_BASE + f, S3_BASE + f, demote, SUMMARY_MIN_BYTES,
                                         length_optional=True)
    return _TABLE_SOURCES[table]


def _resolve(official: str, s3: str, demote: str | None, min_size: int, length_optional: bool = False) -> dict:
    """length_optional: a file read whole (not by byte ranges) may come without a content-length from the official
    host (compressed responses); its header and field counts are still checked on read."""
    ok, probe = (False, f"not used: {demote}") if demote is not None else probe_csv(official)
    url = official if ok else s3
    try:
        r = http.head(url)
    except SourceError:
        if not ok:
            raise
        ok, probe, url = False, probe + ", then challenged on the next request", s3  # intermittent block
        r = http.head(url)
    size = int(r.headers.get("content-length") or 0)
    if ok and size < min_size and not (length_optional and size == 0):
        # Seen 2026-11-30: the probe got 200 text/csv, the next HEAD a response without a usable length (the official
        # host's intermittent challenge). The complete file is read by byte ranges and needs its size: use S3.
        ok, probe, url = False, probe + f", then no usable content-length ({size}) on the next request", s3
        r = http.head(url)
        size = int(r.headers.get("content-length") or 0)
    if size < min_size and not (length_optional and ok and size == 0):
        raise SourceError(f"{url}: implausible content-length {size}", kind="http", url=url)
    lm = r.headers.get("last-modified")
    try:
        lm_iso = dt.datetime.strptime(lm, "%a, %d %b %Y %H:%M:%S GMT").date().isoformat() if lm else None
    except ValueError:
        lm_iso = None
    return {"url": url, "size": size, "last_modified": lm_iso, "etag": r.headers.get("etag"),
            "via": "official" if ok else "contractor_s3_copy", "probe": f"{official}: {probe}"}


def release_label(src: dict, what: str = "complete CSV") -> str:
    d = src.get("last_modified")
    month = dt.date.fromisoformat(d).strftime("%B %Y") if d else "undated"
    if src["via"] == "operator_copy":
        return (f"{month} release: the official {what} from foreignassistance.gov (Last-Modified {d}, "
                f"{src['size']:,} bytes), downloaded in a browser by the librarycard operator and supplied on "
                f"{OPERATOR_COPY['supplied']}, because the official host blocks automated clients")
    where = ("the official file on foreignassistance.gov" if src["via"] == "official" else
             f"the site contractor's (DevTech Systems) S3 copy of the official {what}")
    return f"{month} release: {where}, Last-Modified {d or 'unknown'}"


# ------------------------------------------------------------------ parsing

def _iso_txn(v: str):
    m = DDMONYYYY.fullmatch(v)
    if not m or m.group(2) not in MONTHS:
        return v
    try:
        return dt.date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1))).isoformat()
    except ValueError:
        return v


def _num(v: str):
    try:
        x = float(v)
    except ValueError:
        raise SourceError(f"non-numeric amount {v!r}", kind="parse") from None
    return int(x) if x.is_integer() and abs(x) < 2**53 else x


def to_row(rec: list[str]) -> dict:
    if len(rec) != NCOL:
        raise SourceError(f"row has {len(rec)} fields, expected {NCOL}: {rec[:4]}", kind="schema")
    row: dict = {"table": TRANSACTIONS}
    for c, v in zip(HEADER, rec):
        if v == "" or v == "NULL" or (v == "." and c == "activity_budget_amount"):
            # "." is a missing-value marker in activity_budget_amount (3.16M rows in the 2026-10-30 file); any other
            # non-numeric amount still fails loudly in _num().
            row[c] = None
        elif c in INT_COLS:
            row[c] = int(v) if v.lstrip("-").isdigit() else v
        elif c in NUM_COLS:
            row[c] = _num(v)
        elif c == TXN_DATE:
            row[c] = _iso_txn(v)
        else:
            row[c] = v
    return redact_partner(row)


def summary_row(table: str, rec: list[str]) -> dict:
    """One row of a summary/budget file: 'NULL'/blank -> null, `* ID` columns (except Funding Account ID) -> int,
    amounts -> number; Fiscal Year and codes stay strings, as in the transactions table."""
    header = SUMMARY_TABLES[table]["header"]
    if len(rec) != len(header):
        raise SourceError(f"{table}: row has {len(rec)} fields, expected {len(header)}: {rec[:4]}", kind="schema")
    row: dict = {"table": table}
    for c, v in zip(header, rec):
        if v == "" or v == "NULL":
            row[c] = None
        elif c in SUMMARY_AMOUNTS:
            row[c] = _num(v)
        elif c.endswith(" ID") and c != "Funding Account ID":
            row[c] = int(v) if v.lstrip("-").isdigit() else v
        else:
            row[c] = v
    return row


def summary_records(table: str, url: str, cache_allowed: bool = True) -> Iterator[dict]:
    """All rows of one summary/budget file (a few MB, downloaded whole). The header must match exactly, so an HTML
    or challenge page, or a changed layout, fails loudly."""
    with http.download(url, cache_allowed=cache_allowed, max_age_s=86400) as path:
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header != SUMMARY_TABLES[table]["header"]:
                raise SourceError(f"{url}: header differs from the expected {table} columns (publisher changed the "
                                  f"layout, or this is not the CSV): {(header or [])[:6]}...", kind="schema", url=url)
            for rec in reader:
                if rec:
                    yield summary_row(table, rec)


class _IterRaw(io.RawIOBase):
    """File-like view of a bytes iterator (so csv runs on io.TextIOWrapper, at C speed)."""

    def __init__(self, it: Iterator[bytes]):
        self.it, self.buf = it, b""

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not self.buf:
            try:
                self.buf = next(self.it)
            except StopIteration:
                return 0
        n = min(len(b), len(self.buf))
        b[:n] = self.buf[:n]
        self.buf = self.buf[n:]
        return n


def records(url: str, start: int, end: int | None = None) -> Iterator[list[str]]:
    """CSV records of the byte range start..end (exclusive); `start` must be a row start (or 0: the header is
    checked and skipped)."""
    it = _iter_bytes(url, start=start, end=None if end is None else end - 1)
    text = io.TextIOWrapper(io.BufferedReader(_IterRaw(it), 1 << 20), encoding="utf-8", errors="replace", newline="")
    reader = csv.reader(text)
    if start == 0:
        check_header(next(reader, None), url)
    for rec in reader:
        if rec:
            if len(rec) != NCOL or not rec[I_CID].isdigit():
                raise SourceError(f"{url} @{start}: malformed row ({len(rec)} fields): {rec[:3]}... (an HTML or "
                                  "challenge page, or a changed layout)", kind="schema", url=url)
            yield rec


def check_header(header: list[str] | None, url: str) -> None:
    if header != HEADER:
        raise SourceError(f"{url}: header differs from the expected 56 columns (publisher changed the layout, or "
                          f"this is not the CSV): {(header or [])[:6]}...", kind="schema", url=url)


def header_end(url: str) -> int:
    b = _read_range(url, 0, 16384)
    nl = b.find(b"\n")
    if nl < 0:
        raise SourceError(f"{url}: no header line in the first 16 KB", kind="schema", url=url)
    check_header(next(csv.reader([b[:nl].decode("utf-8-sig").rstrip("\r")])), url)
    return nl + 1


def _row_at(url: str, offset: int, size: int) -> tuple[int, int]:
    """(byte offset, Country ID) of the first row that starts at or after `offset`; (size, 10**9) past the end."""
    pos = offset
    while pos < size:
        b = _read_range(url, pos - 1, min(PROBE_BYTES, size - pos + 1))  # one byte back: is pos a line start?
        for m in ROW_START.finditer(b):
            line_start = pos - 1 + m.start() + 1
            tail = b[m.start() + 1:]
            lines = tail.split(b"\n")[:4]
            if len(lines) < 4:
                break  # not enough of the following rows in this read
            try:
                recs = list(csv.reader([ln.decode("utf-8", "replace").rstrip("\r") for ln in lines[:3]]))
            except csv.Error:
                continue
            if all(len(r) == NCOL and r[I_CID].isdigit() and r[I_FY][:4].isdigit() for r in recs):
                return line_start, int(recs[0][I_CID])
        pos += PROBE_BYTES // 2
    return size, 10**9


def lower_bound(url: str, size: int, data_start: int, cid: int) -> int:
    """A row-start offset at or before the first row with Country ID >= cid (within SCAN_WINDOW of it)."""
    lo, hi = data_start, size
    while hi - lo > SCAN_WINDOW:
        mid = (lo + hi) // 2
        pos, c = _row_at(url, mid, size)
        if c >= cid:
            hi = mid  # the first row >= cid starts before mid, or at pos (no row starts in mid..pos)
        else:
            lo = pos
    return lo


def block_start(url: str, size: int, data_start: int, cid: int) -> int:
    """Exact offset of the first row with Country ID >= cid."""
    lo = lower_bound(url, size, data_start, cid)
    pos = lo
    for line, n in _raw_lines(url, lo, size):
        head = line.split(b",", 1)[0]
        if not head.isdigit():
            raise SourceError(f"{url} @{pos}: expected a row starting with Country ID, got {line[:40]!r}",
                              kind="schema", url=url)
        if int(head) >= cid:
            return pos
        pos += n
    if pos < size:
        raise SourceError(f"{url}: no Country ID >= {cid} within {SCAN_WINDOW * 2} bytes of {lo}", kind="schema",
                          url=url)
    return size


def _raw_lines(url: str, start: int, size: int) -> Iterator[tuple[bytes, int]]:
    """(line, length incl. newline) from a row start; only used over short windows (no quoted newlines assumed;
    `records()` re-validates every row it parses)."""
    buf = b""
    for chunk in _iter_bytes(url, start=start, end=min(size, start + SCAN_WINDOW * 2) - 1):
        buf += chunk
        *lines, buf = buf.split(b"\n")
        for ln in lines:
            yield ln, len(ln) + 1
    if buf:
        yield buf, len(buf)


# ------------------------------------------------------------------ adapter

def _norm_list(v) -> list[str]:
    return [str(x).strip().lower() for x in (v if isinstance(v, list) else [v])]


class UsForeignAssistance(SourceAdapter):
    source_id = "us-foreign-assistance"
    version = "1.2.0"
    usage = ("`table` selects the data (default 'transactions'). 'transactions': one row per transaction "
             "(obligation, disbursement, or older budget-type rows) of a US foreign assistance activity, with recipient "
             "country, managing/funding agency, implementing partner, sector and amounts in current and constant USD; "
             "it needs `Country Code` (ISO3 like 'KEN'; regions/worldwide use codes like 'WLD', 'SSN'). Summary tables "
             "('summary_managing_agency', 'summary_funding_agency', 'summary_country', 'summary_dac_sector', "
             "'summary_usg_sector') are the publisher's own totals by agency/country/sector and fiscal year (columns "
             "current_amount, constant_amount); 'budget' holds budget requests and appropriations. Use the summaries for "
             "multi-year or all-country totals. Always pick ONE `Transaction Type Name` ('Obligations' or "
             "'Disbursements'): never add types together. Health aid: `US Category Name` 'Health' or `International "
             "Sector Code` 121/122/123/130.")
    filters = [
        FilterSpec("table", "string", "Which table: 'transactions' (default; the complete transaction file) or one of "
                   "the publisher's summary files " + str(list(SUMMARY_TABLES)) + ".", enum=TABLES,
                   default=TRANSACTIONS, example="summary_managing_agency"),
        FilterSpec("Country Code", "string_list", "Recipient code(s): ISO alpha-3 for countries (e.g. ['KEN']); "
                   "non-ISO codes for Kosovo (CS-KM) and regional/worldwide programmes (WLD World, SSN Sub-Saharan "
                   "Africa Region, ...). Required for table 'transactions'.", example=["KEN"]),
        FilterSpec("Fiscal Year", "string_list", "US fiscal year(s) (Oct-Sep, named by the year it ends), e.g. "
                   "['2023'].", example=["2023"]),
        FilterSpec("Transaction Type Name", "string", "Obligations or Disbursements (older years and the summary "
                   "tables also have budget types: 'Appropriated and Planned', \"President's Budget Requests\"). Never "
                   "sum different types.", example="Disbursements"),
        FilterSpec("US Category Name", "string", "USG sector framework category, e.g. 'Health', 'Peace and "
                   "Security'.", example="Health"),
        FilterSpec("International Sector Code", "string_list", "OECD/DAC 3-digit sector code(s), e.g. ['121', "
                   "'122'] health.", example=["122"]),
        FilterSpec("Managing Agency Acronym", "string", "Managing agency, e.g. USAID, STATE, HHS, DOD, MCC.",
                   example="USAID"),
        FilterSpec("Funding Agency Acronym", "string", "Funding agency (where the money was appropriated), e.g. "
                   "STATE, USAID, 'State/USAID', DOD.", example="USAID"),
    ]
    contract = [
        ContractCase(
            name="kenya_health_fy2023_disbursements",
            filters={"Country Code": ["KEN"], "Fiscal Year": ["2023"], "Transaction Type Name": "Disbursements",
                     "US Category Name": "Health"},
            min_rows=50, limit=300,
            required_columns=["table", "Country ID", "Country Code", "Country Name", "Managing Agency Acronym",
                              "Implementing Partner Name", "US Sector Name", "Activity ID", "Activity Name",
                              "Fiscal Year", "Current Dollar Amount", "Constant Dollar Amount"],
            checks=[Check("table", one_of=[TRANSACTIONS]),
                    Check("Country Code", one_of=["KEN"]), Check("Country ID", one_of=[404]),
                    Check("Fiscal Year", one_of=["2023"]), Check("Transaction Type Name", one_of=["Disbursements"]),
                    Check("US Category Name", one_of=["Health"]),
                    Check("Current Dollar Amount", numeric=True, min=-5e9, max=5e9),
                    Check("Transaction Date", non_null=False, regex=r"\d{4}-\d{2}-\d{2}")],
        ),
        ContractCase(
            name="usaid_disbursements_by_fiscal_year_summary",
            filters={"table": "summary_managing_agency", "Managing Agency Acronym": "USAID",
                     "Transaction Type Name": "Disbursements", "Fiscal Year": [str(y) for y in range(2011, 2026)]},
            min_rows=1500, max_rows=4999, limit=5000,
            required_columns=["table", "Managing Agency Acronym", "Country Code", "Country Name",
                              "Transaction Type Name", "Fiscal Year", "current_amount", "constant_amount"],
            checks=[Check("table", one_of=["summary_managing_agency"]),
                    Check("Managing Agency Acronym", one_of=["USAID"]),
                    Check("Transaction Type Name", one_of=["Disbursements"]),
                    Check("Fiscal Year", one_of=[str(y) for y in range(2011, 2026)]),
                    Check("current_amount", numeric=True, min=-5e9, max=1e11)],
            custom=lambda rows: _check_usaid_by_year(rows),
        ),
    ]

    def _fetch(self, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        table = f.get("table") or TRANSACTIONS
        if table != TRANSACTIONS:
            return self._fetch_table(table, f, limit, cache_allowed)
        if not f.get("Country Code"):
            raise FilterError("table 'transactions' needs `Country Code` (e.g. ['KEN']). For totals across all "
                              "countries use a summary table, e.g. table='summary_managing_agency'.")
        codes = [c.strip().upper() for c in f["Country Code"]]
        unknown = [c for c in codes if c not in COUNTRY_IDS]
        if unknown:
            raise FilterError(f"unknown Country Code {unknown}; known codes: {sorted(COUNTRY_IDS)}")
        fys = set(_norm_list(f["Fiscal Year"])) if f.get("Fiscal Year") else None
        conds = {k: set(_norm_list(f[k])) for k in ("Transaction Type Name", "US Category Name",
                                                    "International Sector Code", "Managing Agency Acronym",
                                                    "Funding Agency Acronym")
                 if f.get(k)}
        src = source()
        try:
            return self._fetch_from(src, codes, fys, conds, limit)
        except SourceError as e:
            if src["via"] != "official" or e.status != 403:
                raise
            return self._fetch_from(source(demote=f"challenged during fetch ({e})"), codes, fys, conds, limit)

    def _fetch_table(self, table: str, f: dict, limit: int, cache_allowed: bool) -> FetchResult:
        cols = set(SUMMARY_TABLES[table]["header"])
        conds = {k: set(_norm_list(v)) for k, v in f.items() if k != "table" and v not in (None, "", [])}
        missing = sorted(k for k in conds if k not in cols)
        if missing:
            raise FilterError(f"table '{table}' has no column(s) {missing}; its columns: "
                              f"{SUMMARY_TABLES[table]['header']}")
        src = table_source(table)
        try:
            return self._table_from(table, src, conds, limit, cache_allowed)
        except SourceError as e:
            if src["via"] != "official" or e.status != 403:
                raise
            return self._table_from(table, table_source(table, demote=f"challenged during fetch ({e})"), conds,
                                    limit, cache_allowed)

    def _table_from(self, table: str, src: dict, conds: dict, limit: int, cache_allowed: bool) -> FetchResult:
        rows: list[dict] = []
        matched = 0
        for row in summary_records(table, src["url"], cache_allowed):
            if all(str(row[k] if row[k] is not None else "").strip().lower() in v for k, v in conds.items()):
                matched += 1
                if len(rows) < limit:
                    rows.append(row)
        notes = self._table_notes(table, src)
        if matched > len(rows):
            notes.append(f"Stopped after {limit} rows; {matched} match. Narrow the filters or raise `limit`.")
        return FetchResult(rows, [src["url"]], notes, total_available=matched, metadata=self._table_meta(table, src))

    def _fetch_from(self, src: dict, codes: list[str], fys, conds: dict, limit: int) -> FetchResult:
        url, size = src["url"], src["size"]
        data_start = header_end(url)
        rows: list[dict] = []
        matched, complete = 0, True
        for cid in sorted({COUNTRY_IDS[c] for c in codes}):
            start = block_start(url, size, data_start, cid)
            for rec in records(url, start):
                rc = int(rec[I_CID])
                if rc < cid:
                    raise SourceError(f"{url}: rows not sorted by Country ID ({rc} after {cid})", kind="schema",
                                      url=url)
                if rc > cid:
                    break
                if rec[I_CODE].upper() not in codes:
                    raise SourceError(f"Country ID {cid} now has code {rec[I_CODE]!r}; refresh COUNTRY_IDS",
                                      kind="schema", url=url)
                if fys is not None and rec[I_FY].lower() not in fys:
                    continue
                if any(rec[COL[k]].strip().lower() not in v for k, v in conds.items()):
                    continue
                matched += 1
                if len(rows) < limit:
                    rows.append(to_row(rec))
                else:
                    complete = False
                    break
            if not complete:
                break
        notes = self._notes(src)
        if not complete:
            notes.append(f"Stopped after {limit} rows; more match. Narrow the filters or raise `limit`.")
        return FetchResult(rows, [url], notes, total_available=matched if complete else None,
                           metadata=self._meta(src))

    @staticmethod
    def _notes(src: dict) -> list[str]:
        return [
            TABLE_NOTE,
            f"Data: {release_label(src)}. The official file on foreignassistance.gov may be newer. Cite "
            "ForeignAssistance.gov (U.S. Department of State) as the source.",
            "'NULL' and blank fields -> null. Transaction Date converted from DDMONYYYY to YYYY-MM-DD. Amounts are "
            "USD (Current Dollar Amount: nominal; Constant Dollar Amount: inflation-adjusted constant USD). Never "
            "add Obligations and Disbursements together.",
            f"Implementing partners that are private individuals are shown as '{INDIVIDUAL_LABEL}' (POLICY: no "
            "personal data about private individuals); their category and sub-category are kept.",
        ]

    @staticmethod
    def _table_notes(table: str, src: dict) -> list[str]:
        t = SUMMARY_TABLES[table]
        return [
            TABLE_NOTE,
            f"Table '{table}' ({t['label']}, {t['file']}): {release_label(src, t['file'])}. Cite ForeignAssistance.gov "
            "(U.S. Department of State) as the source.",
            "Summary and budget tables: 'NULL' and blank fields -> null; current_amount is nominal USD, "
            "constant_amount inflation-adjusted (FY2025 dollars in the 2026-09-02 files). The latest fiscal years are "
            "partial (FY2026 barely started, FY2025 still filling in).",
        ]

    @staticmethod
    def _meta(src: dict) -> dict:
        return {"upstream_file": src["url"], "upstream_last_modified": src["last_modified"],
                "upstream_etag": src["etag"], "release_label": release_label(src),
                "official_file": OFFICIAL_URL, "official_file_probe": src["probe"],
                "data_dictionary": DICTIONARY_URL, "official_data_dictionary": OFFICIAL_DICTIONARY_URL}

    @staticmethod
    def _table_meta(table: str, src: dict) -> dict:
        f = SUMMARY_TABLES[table]["file"]
        return {"tables": {table: {"label": SUMMARY_TABLES[table]["label"], "upstream_file": src["url"],
                                   "upstream_last_modified": src["last_modified"], "official_file": OFFICIAL_BASE + f,
                                   "official_file_probe": src["probe"]}},
                "data_dictionary": DICTIONARY_URL, "official_data_dictionary": OFFICIAL_DICTIONARY_URL}

    # ------------------------------------------------------------------ mirror

    mirror_partition_keys = ["table", "Country Code", "Fiscal Year"]
    mirror_semantics = {"Fiscal Year": "year"}
    # Queries without `table` get the transactions table, exactly as before 1.1.0.
    mirror_defaults = {"table": TRANSACTIONS}
    # Summary/budget partitions are keyed by table only; the Worker filters their rows on these keys.
    mirror_sparse_keys = ["Country Code", "Fiscal Year"]

    def mirror_plan(self):
        src = source()
        if src["via"] != "operator_copy" and (src["last_modified"] or "") < OPERATOR_COPY["last_modified"]:
            raise SourceError(f"upstream offers only the {src['last_modified']} file ({src['via']}), older than the "
                              f"operator-supplied {OPERATOR_COPY['last_modified']} release the mirror holds; keeping "
                              f"the current mirror (re-ingest with {OPERATOR_COPY_ENV}=<path to that file>, or wait "
                              "for a newer upstream file)", kind="keep_current", url=src["url"])
        try:
            units = list(self._plan(src))
        except SourceError as e:
            if src["via"] != "official" or e.status != 403:
                raise
            units = list(self._plan(source(demote=f"challenged while planning ({e})")))
        return units + list(self._table_plan())

    def _table_plan(self):
        from ..mirror import MirrorUnit
        for table in SUMMARY_TABLES:
            src = table_source(table)
            yield MirrorUnit(partition={"table": table}, filters={"table": table, "url": src["url"],
                                                                  "etag": src["etag"]})

    def _plan(self, src: dict):
        from ..mirror import MirrorUnit
        url, size = src["url"], src["size"]
        data_start = header_end(url)
        cuts = {data_start}
        for off in range(data_start + UNIT_BYTES, size, UNIT_BYTES):
            _, cid = _row_at(url, off, size)
            if cid < 10**9:
                cuts.add(block_start(url, size, data_start, cid))
        bounds = sorted(cuts) + [size]
        base = {"url": url, "etag": src["etag"]}
        part = {"table": TRANSACTIONS}
        for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
            if b > a:
                yield MirrorUnit(partition=part, filters={**base, "ranges": [[a, b]], "unit": i},
                                 split_by=["Country Code", "Fiscal Year"])
        # Former states without a Country Code are scattered through the file; their rows would all land in partitions
        # with Country Code "" from several units, so they are skipped above and read here, in one unit.
        ranges = []
        for cid in sorted(NO_CODE_IDS):
            a = block_start(url, size, data_start, cid)
            b = block_start(url, size, data_start, cid + 1)
            if b > a:
                ranges.append([a, b])
        yield MirrorUnit(partition={**part, "Country Code": ""}, filters={**base, "ranges": ranges, "no_code": True},
                         split_by=["Fiscal Year"])

    def mirror_rows(self, unit):
        table = unit.filters.get("table")
        if table:
            src = table_source(table)
            if unit.filters["url"] != src["url"] or unit.filters["etag"] != src["etag"]:
                raise SourceError(f"{table}: upstream file changed since the plan ({unit.filters['etag']} -> "
                                  f"{src['etag']}); restart the ingest", kind="schema", url=src["url"])
            # cache_allowed=False: read the file as it is now (a cached copy could predate the planned ETag).
            return (summary_records(table, src["url"], cache_allowed=False), [src["url"]],
                    self._table_notes(table, src), self._table_meta(table, src))
        src = source()
        url = unit.filters["url"]
        if url != src["url"] or unit.filters["etag"] != src["etag"]:
            raise SourceError(f"upstream file changed since the plan ({unit.filters['etag']} -> {src['etag']}); "
                              "restart the ingest", kind="schema", url=url)
        no_code = bool(unit.filters.get("no_code"))

        def gen():
            last = -1
            for a, b in unit.filters["ranges"]:
                for rec in records(url, a, b):
                    cid = int(rec[I_CID])
                    if cid < last:
                        raise SourceError(f"{url}: rows not sorted by Country ID ({cid} after {last})",
                                          kind="schema", url=url)
                    last = cid
                    blank = rec[I_CODE] in ("", "NULL")
                    if blank and cid not in NO_CODE_IDS:
                        raise SourceError(f"Country ID {cid} has no Country Code and is not in NO_CODE_IDS; add it",
                                          kind="schema", url=url)
                    if blank != no_code:
                        continue
                    yield to_row(rec)

        return gen(), [url], self._notes(src), self._meta(src)


def _check_usaid_by_year(rows: list[dict]) -> None:
    """USAID disbursed $10-60 billion a year (current USD) in FY2011-FY2024; FY2025 is still filling in."""
    by_fy: dict[str, float] = {}
    for r in rows:
        by_fy[r["Fiscal Year"]] = by_fy.get(r["Fiscal Year"], 0.0) + (r["current_amount"] or 0)
    for y in range(2011, 2025):
        total = by_fy.get(str(y), 0.0)
        assert 10e9 <= total <= 60e9, f"USAID disbursements FY{y} = {total:,.0f}, outside $10-60 billion"
    assert any(r["Country Code"] == "WLD" for r in rows), "no 'World' (WLD) rows; regional/worldwide rows missing?"


# Country IDs whose rows have no Country Code ("NULL") in the 2026-09-02 file: Czechoslovakia (former), Germany (former
# East), Berlin West, Vietnam (former South), Yemen (former P.D.R.), Soviet Union (former). 266 rows; mirror partition "".
NO_CODE_IDS = frozenset({200, 278, 284, 714, 720, 810})

# Country Code -> Country ID in the 2026-09-02 file (local fetch only; the mirror does not need it).
COUNTRY_IDS: dict[str, int] = {
    "AFG": 4, "ALB": 8, "DZA": 12, "AGO": 24, "ATG": 28, "AZE": 31, "ARG": 32, "AUS": 36, "AUT": 40, "BHS": 44,
    "BHR": 48, "BGD": 50, "ARM": 51, "BRB": 52, "BEL": 56, "BMU": 60, "BTN": 64, "BOL": 68, "BIH": 70, "BWA": 72,
    "BRA": 76, "BLZ": 84, "IOT": 86, "SLB": 90, "VGB": 92, "BRN": 96, "BGR": 100, "MMR": 104, "BDI": 108, "BLR": 112,
    "KHM": 116, "CMR": 120, "CAN": 124, "CPV": 132, "CYM": 136, "CAF": 140, "LKA": 144, "TCD": 148, "CHL": 152,
    "CHN": 156, "TWN": 158, "COL": 170, "COM": 174, "COG": 178, "COD": 180, "COK": 184, "CRI": 188, "HRV": 191,
    "CUB": 192, "CYP": 196, "CZE": 203, "BEN": 204, "DNK": 208, "DMA": 212, "DOM": 214, "ECU": 218, "SLV": 222,
    "GNQ": 226, "ETH": 231, "ERI": 232, "EST": 233, "FJI": 242, "FIN": 246, "FRA": 250, "GUF": 254, "PYF": 258,
    "DJI": 262, "GAB": 266, "GEO": 268, "GMB": 270, "PSE": 275, "DEU": 276, "GHA": 288, "KIR": 296, "GRC": 300,
    "GRL": 304, "GRD": 308, "GTM": 320, "GIN": 324, "GUY": 328, "HTI": 332, "HND": 340, "HKG": 344, "HUN": 348,
    "ISL": 352, "IND": 356, "IDN": 360, "IRN": 364, "IRQ": 368, "IRL": 372, "ISR": 376, "ITA": 380, "CIV": 384,
    "JAM": 388, "JPN": 392, "KAZ": 398, "JOR": 400, "KEN": 404, "PRK": 408, "KOR": 410, "KWT": 414, "KGZ": 417,
    "LAO": 418, "LBN": 422, "LSO": 426, "LVA": 428, "LBR": 430, "LBY": 434, "LTU": 440, "LUX": 442, "MAC": 446,
    "MDG": 450, "MWI": 454, "MYS": 458, "MDV": 462, "MLI": 466, "MLT": 470, "MTQ": 474, "MRT": 478, "MUS": 480,
    "MEX": 484, "MNG": 496, "MDA": 498, "MNE": 499, "MSR": 500, "MAR": 504, "MOZ": 508, "OMN": 512, "NAM": 516,
    "NRU": 520, "NPL": 524, "NLD": 528, "CUW": 531, "ABW": 533, "NCL": 540, "VUT": 548, "NZL": 554, "NIC": 558,
    "NER": 562, "NGA": 566, "NOR": 578, "FSM": 583, "MHL": 584, "PLW": 585, "PAK": 586, "PAN": 591, "PNG": 598,
    "PRY": 600, "PER": 604, "PHL": 608, "POL": 616, "PRT": 620, "GNB": 624, "TLS": 626, "QAT": 634, "ROU": 642,
    "RUS": 643, "RWA": 646, "KNA": 659, "AIA": 660, "LCA": 662, "VCT": 670, "STP": 678, "SAU": 682, "SEN": 686,
    "SRB": 688, "SYC": 690, "SLE": 694, "SGP": 702, "SVK": 703, "VNM": 704, "SVN": 705, "SOM": 706, "ZAF": 710,
    "ZWE": 716, "ESP": 724, "SSD": 728, "SDN": 729, "SDF": 736, "SUR": 740, "SWZ": 748, "SWE": 752, "CHE": 756,
    "SYR": 760, "TJK": 762, "THA": 764, "TGO": 768, "TON": 776, "TTO": 780, "ARE": 784, "TUN": 788, "TUR": 792,
    "TKM": 795, "TCA": 796, "TUV": 798, "UGA": 800, "UKR": 804, "MKD": 807, "EGY": 818, "GBR": 826, "TZA": 834,
    "BFA": 854, "URY": 858, "UZB": 860, "VEN": 862, "WSM": 882, "YEM": 887, "YUF": 890, "SCG": 891, "ZMB": 894,
    "WLD": 1002, "ANS": 1005, "ASN": 1006, "CNA": 1007, "CCN": 1008, "EEE": 1009, "CRN": 1010, "EAG": 1011,
    "EAQ": 1012, "ECN": 1013, "EEN": 1014, "EES": 1015, "ENS": 1016, "ESN": 1017, "EUN": 1018, "EUS": 1019,
    "LAN": 1020, "LCN": 1021, "MEN": 1022, "MNS": 1023, "NAN": 1024, "NCN": 1025, "MNA": 1026, "OCN": 1027,
    "SAG": 1028, "SAN": 1029, "SCN": 1030, "SEA": 1031, "SMN": 1032, "SSN": 1033, "WAN": 1034, "WHN": 1035,
    "WEC": 1036, "PIT": 1060, "TIB": 1063, "CS-KM": 1071, "ANT": 1072,
}

ADAPTER = UsForeignAssistance()
