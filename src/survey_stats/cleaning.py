"""Parse raw rows against the codebook and flag suspect respondents.

Nothing is dropped silently: every row stays in the output with its flags and
reasons, and only the checks listed in ``cleaning.exclude`` remove a row from
the analysis base. Out-of-range values are set to missing and logged.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from survey_stats.codebook import Codebook, Variable, code
from survey_stats.stats import median


@dataclass
class Flag:
    row: int
    respondent: str
    check: str
    reason: str


@dataclass
class CleanResult:
    records: list[dict]
    ids: list[str]
    flags: list[Flag]
    out_of_range: list[Flag]
    include: list[bool]
    row_checks: list[set] = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def _parse_variable(var: Variable, row: dict, events: list[str]) -> object:
    if var.type == "multi" and var.columns:
        answered = False
        chosen = set()
        for i, col in enumerate(var.columns):
            c = code(row.get(col))
            if c is None or c in var.missing:
                continue
            answered = True
            if c in var.selected:
                chosen.add(list(var.values)[i])
            elif c != 0:
                events.append(f"{col}={row.get(col)!s} is not 0 or a selected code; treated as not selected")
        return frozenset(chosen) if answered else None
    raw = row.get(var.column)
    if var.type == "text":
        text = (raw or "").strip()
        return text or None
    c = code(raw)
    if c is None or c in var.missing:
        return None
    if var.type == "multi":
        parts = [code(p) for p in str(raw).split(var.delimiter)]
        parts = [p for p in parts if p is not None and p not in var.missing]
        if not parts:
            return None
        bad = [p for p in parts if var.values and p not in var.values]
        if bad:
            events.append(f"{var.column}: codes {bad} not in value labels; dropped")
        return frozenset(p for p in parts if p not in bad)
    if var.type == "numeric":
        if not isinstance(c, int | float):
            events.append(f"{var.column}={raw!s} is not a number; set to missing")
            return None
        if (var.min is not None and c < var.min) or (var.max is not None and c > var.max):
            events.append(f"{var.column}={c} outside [{var.min}, {var.max}]; set to missing")
            return None
        return c
    if var.values and c not in var.values:
        events.append(f"{var.column}={raw!s} is not a defined code; set to missing")
        return None
    return c


def parse_rows(rows: list[dict], cb: Codebook) -> tuple[list[dict], list[list[str]]]:
    """Turn raw text rows into typed records (multi-select values become frozensets of codes)."""
    records, events = [], []
    for row in rows:
        ev: list[str] = []
        rec = {name: _parse_variable(var, row, ev) for name, var in cb.variables.items()}
        for r in cb.recodes:
            rec[r.name] = r.apply(rec.get(r.source))
        records.append(rec)
        events.append(ev)
    return records, events


def _grids(cb: Codebook) -> dict[str, list[str]]:
    grids: dict[str, list[str]] = {}
    for v in cb.variables.values():
        if v.grid and v.type in ("likert", "single", "numeric"):
            grids.setdefault(v.grid, []).append(v.name)
    return grids


def clean(rows: list[dict], cb: Codebook) -> CleanResult:
    records, events = parse_rows(rows, cb)
    n = len(rows)
    ids = [str(r.get(cb.id_column, "")).strip() if cb.id_column else "" for r in rows]
    ids = [rid or f"row{i + 1}" for i, rid in enumerate(ids)]
    flags: list[Flag] = []
    oor = [Flag(i + 1, ids[i], "out_of_range", e) for i, ev in enumerate(events) for e in ev]
    cfg = cb.cleaning

    if cb.duration_column:
        durations = [code(r.get(cb.duration_column)) for r in rows]
        valid = [d for d in durations if isinstance(d, int | float) and d > 0]
        med = median(valid)
        if med:
            cut = cfg.speeder_ratio * med
            for i, d in enumerate(durations):
                if isinstance(d, int | float) and d < cut:
                    flags.append(Flag(i + 1, ids[i], "speeder",
                                      f"completed in {d:g}s, {d / med:.2f}x the median of {med:g}s "
                                      f"(threshold {cfg.speeder_ratio:.2f}x)"))

    for grid, items in _grids(cb).items():
        for i, rec in enumerate(records):
            answers = [rec[it] for it in items if rec[it] is not None]
            if len(answers) >= max(cfg.straightline_min_items, 2) and len(set(answers)) == 1:
                flags.append(Flag(i + 1, ids[i], "straightline",
                                  f"gave {answers[0]} to all {len(answers)} answered items in grid '{grid}'"))

    if cfg.check_duplicates:
        skip = {cb.id_column, cb.duration_column}
        cols = [c for v in cb.variables.values() for c in v.source_columns if c not in skip]
        seen_key: dict[tuple, int] = {}
        seen_id: dict[str, int] = {}
        for i, row in enumerate(rows):
            if cb.id_column and str(row.get(cb.id_column, "")).strip():
                rid = ids[i]
                if rid in seen_id:
                    flags.append(Flag(i + 1, rid, "duplicate", f"respondent id repeats row {seen_id[rid] + 1}"))
                    continue
                seen_id[rid] = i
            key = tuple((row.get(c) or "").strip() for c in cols)
            if not any(key):
                continue
            if key in seen_key:
                j = seen_key[key]
                flags.append(Flag(i + 1, ids[i], "duplicate",
                                  f"identical answers to row {j + 1} (id {ids[j]}) on all {len(cols)} columns"))
            else:
                seen_key[key] = i

    for a in cb.attention:
        for i, rec in enumerate(records):
            v = rec[a.variable]
            if v is None:
                if a.missing_fails:
                    flags.append(Flag(i + 1, ids[i], "attention", f"{a.variable} left blank"))
            elif v not in a.passing:
                exp = ", ".join(map(str, a.passing))
                flags.append(Flag(i + 1, ids[i], "attention", f"{a.variable} answered {v}, expected {exp}"))

    flags.sort(key=lambda f: (f.row, f.check))
    row_checks = [set() for _ in range(n)]
    for f in flags:
        row_checks[f.row - 1].add(f.check)
    include = [not (checks & set(cfg.exclude)) for checks in row_checks]
    by_check = Counter(f.check for f in flags)
    summary = {
        "rows": n,
        "included": sum(include),
        "excluded": n - sum(include),
        "flagged_rows": sum(1 for c in row_checks if c),
        "flags_by_check": {c: by_check.get(c, 0) for c in ("speeder", "straightline", "duplicate", "attention")},
        "out_of_range_values": len(oor),
        "exclude_rule": list(cfg.exclude),
        "speeder_ratio": cfg.speeder_ratio,
        "straightline_min_items": cfg.straightline_min_items,
    }
    return CleanResult(records, ids, flags, oor, include, row_checks, summary)
