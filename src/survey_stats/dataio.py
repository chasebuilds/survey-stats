"""Reading response exports and writing guarded CSV."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path

from survey_stats.codebook import code

_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")


def read_table(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read a wide export (one row per respondent) from CSV or xlsx. All cells come back as text."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".csv", ".txt", ".tsv"):
        with p.open(newline="", encoding="utf-8-sig") as fh:
            sample = fh.read(8192)
            fh.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.reader(fh, dialect)
            header = [h.strip() for h in next(reader, [])]
            rows = [dict(zip(header, (c for c in r), strict=False)) for r in reader if any(c.strip() for c in r)]
        return header, [{h: r.get(h, "") or "" for h in header} for r in rows]
    if suffix in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise SystemExit("Reading xlsx needs openpyxl: pip install 'survey-stats[xlsx]'") from exc
        wb = load_workbook(p, read_only=True, data_only=True)
        try:
            it = wb.worksheets[0].iter_rows(values_only=True)
            header = [str(h).strip() if h is not None else "" for h in next(it, ())]
            rows = []
            for r in it:
                cells = ["" if v is None else _xl_text(v) for v in r]
                if any(c.strip() for c in cells):
                    rows.append({h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header)})
        finally:
            wb.close()
        return header, rows
    raise ValueError(f"unsupported data file type: {p.name} (use .csv or .xlsx)")


def _xl_text(v: object) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def guard(value: object) -> object:
    """Neutralize spreadsheet formula injection: prefix text that starts like a formula with a quote.

    Real numbers (including negatives) are left alone so they stay numeric.
    """
    if isinstance(value, str) and value.startswith(_FORMULA_LEAD):
        if isinstance(code(value), int | float) and value.strip() == value:
            return value
        return "'" + value
    return value


def write_csv(path: str | Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([guard(h) for h in header])
        for r in rows:
            w.writerow(["" if v is None else guard(v) for v in r])
