"""Offline tests for worldbank-wgi (reshaping the DataBank CSV, measure-set check, filters, mirror plan),
wjp-rule-of-law-index (historical sheet parsing, edition fallback, filters) and the stdlib xlsx reader."""
import contextlib
import zipfile

import pytest

from odc.adapters import _common
from odc.adapters import wjp_rule_of_law_index as J
from odc.adapters import worldbank_wgi as W
from odc.adapters.base import FilterError
from odc.http import SourceError

YEARS = ["1996", "1998", "2000"] + [str(y) for y in range(2002, 2026)]


def _wgi_zip(path, measures=("EST", "SE", "SC", "SC_LB", "SC_UB", "SR"), n_extra=0):
    head = "Country Name,Country Code,Indicator Name,Indicator Code," + ",".join(YEARS) + "\n"
    lines = []
    vals = {"EST": "0.5", "SE": "0.2", "SC": "60.0", "SC_LB": "55.0", "SC_UB": "65.0", "SR": "12"}
    econs = [("United States", "USA"), ("Kosovo", "XKX")] + [(f"E{i}", f"E{i:02d}") for i in range(n_extra)]
    for name, code in econs:
        for dim in W.DIMENSIONS:
            for m in measures:
                cells = [vals.get(m, "1")] * len(YEARS)
                if code == "XKX":
                    cells[:4] = [""] * 4          # no estimates before 2003
                if m == "EST" and code == "USA":
                    cells[-1] = "9.58E-05"        # scientific notation as in the real file
                lines.append(f'{name},{code},"Some label, {m}",GOV_WGI_{dim.upper()}.{m},' + ",".join(cells))
    country = ("Country Code,Table Name,Region,Income Group\n"
               "USA,United States,North America,High income\nXKX,Kosovo,Europe & Central Asia,Upper middle income\n")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("WGICSV.csv", "﻿" + head + "\n".join(lines) + "\n")
        zf.writestr("WGICountry.csv", "﻿" + country)
        zf.writestr("WGISeries.csv", "Series Code,License Type\n")


@pytest.fixture
def fake_download(monkeypatch):
    def install(paths: dict):
        @contextlib.contextmanager
        def dl(url, **kw):
            p = paths.get(url)
            if p is None:
                raise SourceError(f"HTTP 404 downloading {url}", kind="http", url=url, status=404)
            if isinstance(p, Exception):
                raise p
            yield p
        monkeypatch.setattr("odc.http.download", dl)
    return install


def test_wgi_reshape(tmp_path, fake_download, monkeypatch):
    p = tmp_path / "wgi.zip"
    _wgi_zip(p, n_extra=600)   # enough economies to pass the >20,000 rows sanity check
    fake_download({W.URL: p})
    rows = W._all_rows(False)
    usa = [r for r in rows if r["country_code"] == "USA" and r["dimension"] == "rl"]
    assert [r["year"] for r in usa] == [int(y) for y in YEARS]
    r = usa[-1]
    assert r["estimate"] == pytest.approx(9.58e-05) and r["std_error"] == 0.2 and r["score"] == 60.0
    assert r["score_lower"] == 55.0 and r["score_upper"] == 65.0 and r["n_sources"] == 12
    assert r["region"] == "North America" and r["income_group"] == "High income" and r["dimension_name"] == "Rule of Law"
    xkx = [r for r in rows if r["country_code"] == "XKX" and r["dimension"] == "va"]
    assert xkx[0]["year"] == 2003 and len(xkx) == len(YEARS) - 4
    assert all(r["region"] is None for r in rows if r["country_code"].startswith("E"))

    res = W.ADAPTER._fetch(W.ADAPTER.validate_filters({"country": ["kosovo"], "dimension": ["cc", "ge"], "start_year": 2024}), 100, False)
    assert {(r["year"], r["dimension"]) for r in res.rows} == {(2024, "ge"), (2025, "ge"), (2024, "cc"), (2025, "cc")}
    with pytest.raises(FilterError):
        W.ADAPTER._fetch(W.ADAPTER.validate_filters({"country": ["ZZZ"]}), 10, False)
    with pytest.raises(FilterError):
        W.ADAPTER._fetch(W.ADAPTER.validate_filters({"year": 2020, "start_year": 2019}), 10, False)


def test_wgi_measure_change_fails_loudly(tmp_path, fake_download):
    p = tmp_path / "wgi.zip"
    _wgi_zip(p, measures=("EST", "SE", "PER.RNK", "NO.SRC"))   # the pre-2025 layout
    fake_download({W.URL: p})
    with pytest.raises(SourceError):
        W._all_rows(False)


def test_wgi_mirror_plan_covers_dimensions():
    units = list(W.ADAPTER.mirror_plan())
    assert [u.partition["dimension"] for u in units] == list(W.DIMENSIONS)
    assert all(u.filters == {"dimension": [u.partition["dimension"]]} for u in units)


# ---------------------------------------------------------------- xlsx / WJP

def _xlsx(path, sheets: dict[str, list[list]]):
    """Minimal workbook: shared strings for text, numbers inline, one blank cell gap where a value is None."""
    shared: list[str] = []

    def cell(ref, v):
        if v is None:
            return ""
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        if v not in shared:
            shared.append(v)
        return f'<c r="{ref}" t="s"><v>{shared.index(v)}</v></c>'

    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s

    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as zf:
        sheet_xml, rels = [], []
        for n, (name, rows) in enumerate(sheets.items(), 1):
            body = "".join(f'<row r="{i + 1}">' + "".join(cell(f"{col(j)}{i + 1}", v) for j, v in enumerate(r)) + "</row>"
                           for i, r in enumerate(rows))
            zf.writestr(f"xl/worksheets/sheet{n}.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")
            sheet_xml.append(f'<sheet name="{name}" sheetId="{n}" r:id="rId{n}"/>')
            rels.append(f'<Relationship Id="rId{n}" Type="x" Target="worksheets/sheet{n}.xml"/>')
        zf.writestr("xl/workbook.xml", f"<workbook {ns} {rns}><sheets>{''.join(sheet_xml)}</sheets></workbook>")
        zf.writestr("xl/_rels/workbook.xml.rels",
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    + "".join(rels) + "</Relationships>")
        sst = "".join(f"<si><t>{s}</t></si>" for s in shared)
        zf.writestr("xl/sharedStrings.xml", f"<sst {ns}>{sst}</sst>")


def test_xlsx_rows_fills_gaps(tmp_path):
    p = tmp_path / "t.xlsx"
    _xlsx(p, {"Intro": [["x"]], "Data": [["a", None, "c"], [1, 2.5, None, "z"]]})
    assert list(_common.xlsx_sheet_names(p)) == ["Intro", "Data"]
    assert list(_common.xlsx_rows(p, "Data")) == [["a", "", "c"], ["1", "2.5", "", "z"]]
    with pytest.raises(SourceError):
        list(_common.xlsx_rows(p, "Missing"))


def _wjp_book(path, n=1100):
    codes = ["", "", "", "", "", "rol_score"] + [f"f_{i}" for i in range(1, 9)] + ["f_8_7"]
    labels = ["Country", "Year", "Country_year", "Country Code", "Region", "WJP Rule of Law Index: Overall Score"] + \
             [f"Factor {i}: {J.FACTORS[f'f_{i}']}" for i in range(1, 9)] + ["8.7. Due process of the law"]
    rows = [codes, labels,
            ["United States", "2017-2018", "United States_2017-2018", "USA", "EU, EFTA, and North America", 0.73]
            + [0.7] * 8 + [None],
            ["United States", "2026", "United States_2026", "USA", "EU, EFTA, and North America", 0.67] + [0.6] * 9]
    rows += [[f"C{i}", "2026", f"C{i}_2026", f"C{i:02d}", "South Asia", 0.5] + [0.5] * 9 for i in range(n)]
    _xlsx(path, {"Introduction": [["The World Justice Project"]], J.SHEET: rows})


def test_wjp_parse_and_edition_fallback(tmp_path, fake_download, monkeypatch):
    p = tmp_path / "wjp.xlsx"
    _wjp_book(p)
    html = SourceError("x returned an HTML page instead of a data file", kind="parse")
    this_year = J.dt.date.today().year
    paths = {J.file_url(this_year + 1): html, J.file_url(J.FIRST_EDITION): p}
    fake_download(paths)
    res = J.ADAPTER._fetch(J.ADAPTER.validate_filters({"country": ["usa"]}), 100, False)
    assert res.request_urls == [J.file_url(J.FIRST_EDITION)]
    assert [(r["year"], r["year_end"]) for r in res.rows] == [("2017-2018", 2018), ("2026", 2026)]
    assert res.rows[0]["f_8_7"] is None and res.rows[1]["rol_score"] == 0.67
    assert res.metadata["variable_labels"]["f_2"] == "Factor 2: Absence of Corruption"

    res = J.ADAPTER._fetch(J.ADAPTER.validate_filters({"country": ["USA"], "score_columns": ["f_2"], "end_year": 2020}), 10, False)
    assert res.rows == [{"country": "United States", "country_code": "USA", "region": "EU, EFTA, and North America",
                         "year": "2017-2018", "year_end": 2018, "f_2": 0.7}]
    with pytest.raises(FilterError):
        J.ADAPTER._fetch(J.ADAPTER.validate_filters({"score_columns": ["f_9"]}), 10, False)
    with pytest.raises(FilterError):
        J.ADAPTER._fetch(J.ADAPTER.validate_filters({"year": ["2011"]}), 10, False)


def test_wjp_other_errors_propagate(fake_download):
    fake_download({J.file_url(J.dt.date.today().year + 1): SourceError("boom", kind="network")})
    with pytest.raises(SourceError, match="boom"):
        J._read(False)


def test_wjp_not_mirrored():
    from odc.catalog import catalog_files, load_entry
    from odc.mirror import mirrorable
    entry = load_entry([p for p in catalog_files() if p.stem == "wjp-rule-of-law-index"][0])
    assert entry["license"]["redistribution"] == "link_only" and not mirrorable(entry)
