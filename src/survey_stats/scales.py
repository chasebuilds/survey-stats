"""Likert scale scoring and reliability (Cronbach's alpha)."""

from __future__ import annotations

from collections.abc import Sequence

from survey_stats.codebook import Codebook, Scale
from survey_stats.stats import pearson_r, sample_var


def reverse_value(x: float, lo: float, hi: float) -> float:
    """Reverse-code a scale value: x' = lo + hi - x (so 1..5 maps 1 to 5)."""
    return lo + hi - x


def cronbach_alpha(matrix: Sequence[Sequence[float]]) -> float | None:
    """alpha = k / (k - 1) * (1 - sum(item variances) / variance(total)); rows are respondents."""
    if not matrix:
        return None
    k = len(matrix[0])
    if k < 2 or len(matrix) < 2:
        return None
    item_vars = [sample_var([row[j] for row in matrix]) for j in range(k)]
    total_var = sample_var([sum(row) for row in matrix])
    if total_var <= 0:
        return None
    return k / (k - 1) * (1 - sum(item_vars) / total_var)


def item_analysis(matrix: Sequence[Sequence[float]], names: Sequence[str]) -> list[dict]:
    """Per item: mean, sd, corrected item-total correlation (item vs the sum of the other items), alpha if deleted."""
    out = []
    k = len(names)
    for j, name in enumerate(names):
        col = [row[j] for row in matrix]
        rest = [sum(row) - row[j] for row in matrix]
        others = [[v for i, v in enumerate(row) if i != j] for row in matrix]
        out.append({
            "item": name,
            "mean": sum(col) / len(col) if col else None,
            "sd": sample_var(col) ** 0.5 if col else None,
            "item_total_r": pearson_r(col, rest),
            "alpha_if_deleted": cronbach_alpha(others) if k > 2 else None,
        })
    return out


def score_scale(scale: Scale, cb: Codebook, records: list[dict], include: list[bool]) -> dict:
    """Score a scale (mean of items after reverse coding) into each record and report reliability.

    Reliability uses complete cases among included rows. The score needs at least
    ``min_items`` answered items (default: all of them).
    """
    items = [cb.variables[i] for i in scale.items]
    need = scale.min_items or len(items)

    def oriented(rec: dict) -> list[float | None]:
        vals = []
        for v in items:
            x = rec.get(v.name)
            if x is not None and v.reverse:
                x = reverse_value(x, v.min, v.max)
            vals.append(x)
        return vals

    complete, raw_complete = [], []
    for rec, inc in zip(records, include, strict=True):
        vals = oriented(rec)
        answered = [x for x in vals if x is not None]
        rec[scale.name] = sum(answered) / len(answered) if len(answered) >= need else None
        if inc and len(answered) == len(items):
            complete.append(vals)
            raw_complete.append([rec[v.name] for v in items])
    names = [v.name for v in items]
    return {
        "name": scale.name,
        "label": scale.label or scale.name,
        "items": names,
        "reversed": [v.name for v in items if v.reverse],
        "n_complete": len(complete),
        "alpha": cronbach_alpha(complete),
        "alpha_without_reversal": cronbach_alpha(raw_complete) if any(v.reverse for v in items) else None,
        "item_stats": item_analysis(complete, names) if complete else [],
    }
