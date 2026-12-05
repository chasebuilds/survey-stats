import csv
import json
import re

import pytest

from survey_stats.cli import main
from survey_stats.dataio import guard, read_table, write_csv


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    base = tmp_path_factory.mktemp("cli")
    syn, out = base / "syn", base / "out"
    assert main(["generate", "--out", str(syn), "--n", "600", "--seed", "4"]) == 0
    assert main(["run", "--data", str(syn / "responses.csv"), "--codebook", str(syn / "codebook.toml"),
                 "--themes", str(syn / "themes.toml"), "--out", str(out)]) == 0
    return base, syn, out


def test_all_outputs_written(run_dir):
    _, _, out = run_dir
    names = {p.name for p in out.iterdir()}
    assert {"report.html", "banner_book.xlsx", "results.json", "banner_tables.csv", "cleaning_log.csv",
            "respondents.csv", "weighting_margins.csv", "scales.csv", "text_themes.csv", "chi_square.csv"} <= names


def test_no_absolute_paths_in_outputs(run_dir):
    base, _, out = run_dir
    needles = {str(base), str(base).replace("\\", "/"), base.as_posix()}
    for p in out.iterdir():
        if p.suffix in (".html", ".json", ".csv"):
            text = p.read_text(encoding="utf-8")
            for n in needles:
                assert n not in text, p.name
    meta = json.loads((out / "results.json").read_text(encoding="utf-8"))["meta"]
    assert meta["sources"] == {"data": "responses.csv", "codebook": "codebook.toml", "themes": "themes.toml"}


def test_html_is_self_contained_with_both_themes(run_dir):
    html = (run_dir[2] / "report.html").read_text(encoding="utf-8")
    assert not re.search(r"https?://", html)
    assert "<link" not in html and "@import" not in html
    assert not re.search(r"\ssrc=", html)
    assert "prefers-color-scheme: dark" in html and ':root[data-theme="dark"]' in html
    assert "backdrop-filter" in html and "<svg" in html
    for view in ("overview", "cleaning", "weighting", "tables", "scales", "text", "method"):
        assert f'id="v-{view}"' in html
    assert "by chance" in html


def test_results_json_is_strict_and_complete(run_dir):
    res = json.loads((run_dir[2] / "results.json").read_text(encoding="utf-8"))
    assert res["weighting"]["converged"]
    assert len(res["respondents"]) == res["cleaning"]["summary"]["rows"]
    assert {t["name"] for t in res["tables"]} >= {"q1", "q_brand", "channels", "spend", "sat_index"}


def test_banner_csv_long_format(run_dir):
    with (run_dir[2] / "banner_tables.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    brand_total = [r for r in rows if r["stub"] == "q_brand" and r["banner"] == "Total"]
    assert abs(sum(float(r["pct"]) for r in brand_total) - 1.0) < 1e-6
    assert any(r["sig_higher_than"] for r in rows)


def test_xlsx_banner_book(run_dir):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(run_dir[2] / "banner_book.xlsx")
    names = wb.sheetnames
    assert names[:3] == ["Summary", "Cleaning", "Weighting"]
    for stub in ("q1", "q_brand", "channels", "spend", "sat_index"):
        assert stub in names
    ws = wb["q_brand"]
    assert ws["B4"].value == "Total"
    assert ws["C5"].value == "A"
    assert ws["A6"].value == "Base (unweighted)"
    assert ws["B9"].number_format == "0%"
    assert "Text comment" in names


def test_formula_guard():
    assert guard("=SUM(A1)") == "'=SUM(A1)"
    assert guard("+1 for fast delivery") == "'+1 for fast delivery"
    assert guard("@cmd") == "'@cmd"
    assert guard("-12.5") == "-12.5"
    assert guard("+3") == "+3"
    assert guard("plain") == "plain"
    assert guard(5) == 5


def test_csv_outputs_are_guarded(run_dir, tmp_path):
    p = tmp_path / "x.csv"
    write_csv(p, ["a"], [["=HYPERLINK(1)"], [-3], ["-2"]])
    assert p.read_text(encoding="utf-8").splitlines() == ["a", "'=HYPERLINK(1)", "-3", "-2"]
    text = (run_dir[2] / "text_themes.csv").read_text(encoding="utf-8")
    for line in csv.reader(text.splitlines()):
        assert not any(cell.startswith(("=", "+", "@")) for cell in line)


def test_xlsx_input_roundtrip(run_dir, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    header, rows = read_table(run_dir[1] / "responses.csv")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows[:50]:
        ws.append([int(r[h]) if r[h].isdigit() else r[h] for h in header])
    wb.save(tmp_path / "resp.xlsx")
    h2, rows2 = read_table(tmp_path / "resp.xlsx")
    assert h2 == header
    assert rows2[0]["resp_id"] == rows[0]["resp_id"] and rows2[0]["q1"] == rows[0]["q1"]


def test_cli_errors_cleanly(tmp_path, capsys):
    (tmp_path / "cb.toml").write_text('[banner]\ncolumns = ["nope"]\n', encoding="utf-8")
    (tmp_path / "d.csv").write_text("a\n1\n", encoding="utf-8")
    code = main(["run", "--data", str(tmp_path / "d.csv"), "--codebook", str(tmp_path / "cb.toml"),
                 "--out", str(tmp_path / "o")])
    assert code == 1
    assert "not defined" in capsys.readouterr().err


def test_cli_no_weight_and_banner_override(run_dir, tmp_path):
    _, syn, _ = run_dir
    out = tmp_path / "o"
    assert main(["run", "--data", str(syn / "responses.csv"), "--codebook", str(syn / "codebook.toml"),
                 "--out", str(out), "--formats", "json", "--no-weight", "--banner", "region"]) == 0
    res = json.loads((out / "results.json").read_text(encoding="utf-8"))
    assert res["weighting"] is None
    assert [b["name"] for b in res["meta"]["banner"]] == ["region"]
    assert {p.name for p in out.iterdir()} == {"results.json"}
