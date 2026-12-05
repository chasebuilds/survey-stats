"""xlsx banner book: a summary sheet, a cleaning sheet, a weighting sheet and one sheet per stub."""

from __future__ import annotations

import re
from pathlib import Path

from survey_stats.dataio import guard

_BAD_SHEET = re.compile(r"[\[\]:*?/\\]")


def _sheet_name(name: str, used: set) -> str:
    base = _BAD_SHEET.sub("_", name)[:31] or "Sheet"
    cand, k = base, 2
    while cand.lower() in used:
        suffix = f"~{k}"
        cand = base[: 31 - len(suffix)] + suffix
        k += 1
    used.add(cand.lower())
    return cand


def _t(v: object) -> object:
    """Text cells get the same formula guard as CSV."""
    return guard(v) if isinstance(v, str) else v


def write_xlsx(results: dict, path: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise SystemExit("xlsx output needs openpyxl: pip install 'survey-stats[xlsx]'") from exc

    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="2A2019")
    head_font = Font(bold=True, color="FBF5EE")
    sig_font = Font(bold=True, color="C8452C", size=9)
    low_fill = PatternFill("solid", fgColor="F7E3C4")
    muted = Font(italic=True, color="7A6A5D", size=9)
    wb = Workbook()
    used: set = set()

    ws = wb.active
    ws.title = _sheet_name("Summary", used)
    meta = results["meta"]
    c = results["cleaning"]["summary"]
    lines = [
        ("Title", meta["title"]), ("Generated", meta["generated"]), ("Tool", f"survey-stats {meta['version']}"),
        ("Sources", ", ".join(f"{k}: {v}" for k, v in meta["sources"].items())),
        ("Rows in file", c["rows"]), ("Rows analysed", c["included"]), ("Rows excluded", c["excluded"]),
        ("Weighted", "yes" if meta["weighted"] else "no"), ("Effective sample size", round(meta["n_eff"], 1)),
        ("Significance", f"two-sided z tests at alpha {meta['alpha']}, effective bases, no multiplicity correction"),
        ("Low base", f"columns with fewer than {meta['low_base']} unweighted respondents are shaded and not tested"),
    ]
    if results["weighting"]:
        w = results["weighting"]
        lines += [("Design effect (Kish)", round(w["deff"], 3)), ("Raking converged", str(w["converged"])),
                  ("Raking iterations", w["iterations"])]
    for s in results["scales"]:
        lines.append((f"Cronbach alpha: {s['label']}", round(s["alpha"], 3) if s["alpha"] is not None else "n/a"))
    for k, v in lines:
        ws.append([_t(k), _t(v)])
        ws.cell(ws.max_row, 1).font = bold
    ws.append([])
    ws.append(["Stub sheets"])
    ws.cell(ws.max_row, 1).font = bold
    stub_sheets = {t["name"]: _sheet_name(t["name"], used) for t in results["tables"]}
    for t in results["tables"]:
        ws.append([_t(stub_sheets[t["name"]]), _t(t["label"])])
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 90

    cl = wb.create_sheet(_sheet_name("Cleaning", used))
    cl.append(["Row", "Respondent", "Check", "Reason"])
    for cell in cl[1]:
        cell.font, cell.fill = head_font, head_fill
    log = sorted(results["cleaning"]["flags"] + results["cleaning"]["out_of_range"],
                 key=lambda f: (f["row"], f["check"]))
    for f in log:
        cl.append([f["row"], _t(f["respondent"]), f["check"], _t(f["reason"])])
    for col, wdt in zip("ABCD", (8, 14, 14, 90), strict=True):
        cl.column_dimensions[col].width = wdt
    cl.freeze_panes = "A2"

    if results["weighting"]:
        wt = wb.create_sheet(_sheet_name("Weighting", used))
        wt.append(["Variable", "Code", "Label", "Target", "Sample (unweighted)", "Weighted"])
        for cell in wt[1]:
            cell.font, cell.fill = head_font, head_fill
        for m in results["weighting"]["margins"]:
            wt.append([m["variable"], m["code"], _t(m["label"]), m["target"], m["sample"], m["weighted"]])
            for col in (4, 5, 6):
                wt.cell(wt.max_row, col).number_format = "0.0%"
        for col, wdt in zip("ABCDEF", (14, 8, 18, 10, 20, 10), strict=True):
            wt.column_dimensions[col].width = wdt

    for t in results["tables"]:
        sh = wb.create_sheet(stub_sheets[t["name"]])
        sh.append([_t(t["label"])])
        sh.cell(1, 1).font = Font(bold=True, size=13)
        sh.append([_t(f"Variable {t['name']} ({t['type']}). Letters mark a column significantly higher than the "
                      f"lettered column in the same banner group (alpha {t['alpha']}).")])
        sh.cell(2, 1).font = muted
        cols = t["columns"]
        sh.append(["", *[_t(c["banner_label"] or "") for c in cols]])
        sh.append(["", *[_t(c["label"]) for c in cols]])
        sh.append(["", *[c["letter"] for c in cols]])
        for r in (3, 4, 5):
            for j in range(1, len(cols) + 2):
                cell = sh.cell(r, j)
                cell.font, cell.fill = head_font, head_fill
                cell.alignment = Alignment(horizontal="center", wrap_text=True)
        sh.append(["Base (unweighted)", *[c["base_u"] for c in cols]])
        sh.append(["Base (weighted)", *[round(c["base_w"], 1) for c in cols]])
        sh.append(["Base (effective)", *[round(c["base_eff"], 1) for c in cols]])
        for r in range(6, 9):
            sh.cell(r, 1).font = bold
            for j, c in enumerate(cols, start=2):
                if c["low_base"]:
                    sh.cell(r, j).fill = low_fill
        for row in t["rows"]:
            if row["kind"] == "mean":
                sh.append([_t(row["label"]), *[cell["mean"] for cell in row["cells"]]])
                for j in range(2, len(cols) + 2):
                    sh.cell(sh.max_row, j).number_format = "0.00"
                sh.append(["  std. error", *[cell["se"] for cell in row["cells"]]])
                for j in range(2, len(cols) + 2):
                    sh.cell(sh.max_row, j).number_format = "0.000"
                    sh.cell(sh.max_row, j).font = muted
                sh.cell(sh.max_row, 1).font = muted
            else:
                sh.append([_t(row["label"]), *[cell["pct"] for cell in row["cells"]]])
                for j in range(2, len(cols) + 2):
                    sh.cell(sh.max_row, j).number_format = "0%"
                if row["kind"] == "net":
                    for j in range(1, len(cols) + 2):
                        sh.cell(sh.max_row, j).font = bold
            sh.append(["", *[cell["sig"] for cell in row["cells"]]])
            for j in range(2, len(cols) + 2):
                sh.cell(sh.max_row, j).font = sig_font
                sh.cell(sh.max_row, j).alignment = Alignment(horizontal="center")
        sh.append([])
        for ch in t["chi2"]:
            if ch["stat"] is None:
                sh.append([_t(f"Chi-square by {ch['banner']}: {ch['note']}")])
            else:
                note = f"; {ch['note']}" if ch["note"] else ""
                sh.append([_t(f"Chi-square by {ch['banner']}: {ch['stat']:.2f}, df {ch['df']}, p {ch['p']:.4f} "
                              f"(scaled to effective n {ch['n_eff']:.0f}){note}")])
            sh.cell(sh.max_row, 1).font = muted
        for wmsg in t["warnings"]:
            sh.append([_t(wmsg)])
            sh.cell(sh.max_row, 1).font = muted
        sh.column_dimensions["A"].width = 30
        for j in range(2, len(cols) + 2):
            sh.column_dimensions[get_column_letter(j)].width = 11
        sh.freeze_panes = "B6"

    for tx in results["text"]:
        sh = wb.create_sheet(_sheet_name(f"Text {tx['name']}", used))
        sh.append([_t(tx["label"])])
        sh.cell(1, 1).font = Font(bold=True, size=13)
        sh.append([_t(f"Answered: {tx['base_u']}. Percent of respondents who answered; one answer can hit "
                      "several themes.")])
        sh.append(["Theme", "Respondents", "Percent", "Example quotes"])
        for cell in sh[3]:
            cell.font, cell.fill = head_font, head_fill
        for th in tx["themes"]:
            sh.append([_t(th["theme"]), th["count_u"], th["pct"], _t(" | ".join(th["quotes"]))])
            sh.cell(sh.max_row, 3).number_format = "0%"
        sh.append(["(no theme matched)", tx["uncoded_u"], tx["uncoded_pct"], ""])
        sh.cell(sh.max_row, 3).number_format = "0%"
        for col, wdt in zip("ABCD", (22, 12, 10, 100), strict=True):
            sh.column_dimensions[col].width = wdt
    wb.save(path)
