"""Raking (iterative proportional fitting) to known margins, with trimming and Kish diagnostics."""

from __future__ import annotations

from collections.abc import Sequence

from survey_stats.stats import effective_n


def _margins(values: Sequence, weights: Sequence[float], target: dict) -> dict:
    sums = dict.fromkeys(target, 0.0)
    for v, w in zip(values, weights, strict=True):
        if v in sums:
            sums[v] += w
    total = sum(sums.values())
    return {k: (s / total if total else 0.0) for k, s in sums.items()}


def _rake_once(data: dict, targets: dict, weights: list[float], max_iter: int, tol: float) -> tuple[int, float]:
    """Cycle through the margins until every weighted share is within tol of its target."""
    err = float("inf")
    for it in range(1, max_iter + 1):
        for var, target in targets.items():
            values = data[var]
            sums = dict.fromkeys(target, 0.0)
            for v, w in zip(values, weights, strict=True):
                if v in sums:
                    sums[v] += w
            total = sum(sums.values())
            factor = {k: target[k] * total / s for k, s in sums.items()}
            for i, v in enumerate(values):
                if v in factor:
                    weights[i] *= factor[v]
        err = max(abs(_margins(data[v], weights, t)[k] - t[k]) for v, t in targets.items() for k in t)
        if err < tol:
            return it, err
    return max_iter, err


def rake(
    data: dict[str, Sequence],
    targets: dict[str, dict],
    base: Sequence[float] | None = None,
    max_iter: int = 200,
    tol: float = 1e-6,
    trim: tuple[float, float] | None = None,
    trim_rounds: int = 25,
    labels: dict[str, dict] | None = None,
) -> dict:
    """Rake weights so each variable's weighted distribution matches its target shares.

    ``data`` maps variable -> one value per respondent; ``targets`` maps variable ->
    {code: share}. Shares are normalized to sum to 1. Respondents with a missing or
    untargeted value on a variable keep their weight for that margin, and the margin
    is fitted among the respondents who have a targeted value. Final weights are
    scaled to mean 1. With ``trim=(lo, hi)`` weights are capped at lo and hi times the
    mean and re-raked, repeated until the caps hold or ``trim_rounds`` run out; the
    last step is always a rake, so margins stay exact and the report shows how close
    the weights ended to the caps.
    """
    n = len(next(iter(data.values()))) if data else 0
    if n == 0:
        raise ValueError("no respondents to weight")
    targets = {v: {k: s / sum(t.values()) for k, s in t.items()} for v, t in targets.items()}
    problems = []
    for var, target in targets.items():
        present = set(data[var])
        empty = [k for k in target if k not in present]
        if empty:
            problems.append(f"{var}: no respondents in target categories {empty}")
    if problems:
        raise ValueError("cannot rake: " + "; ".join(problems))

    weights = list(base) if base is not None else [1.0] * n
    iterations, err = _rake_once(data, targets, weights, max_iter, tol)
    rounds = 0
    if trim:
        lo, hi = trim
        while rounds < trim_rounds:
            mean = sum(weights) / n
            if all(lo * mean * (1 - 1e-6) <= w <= hi * mean * (1 + 1e-6) for w in weights):
                break
            weights = [min(max(w, lo * mean), hi * mean) for w in weights]
            more, err = _rake_once(data, targets, weights, max_iter, tol)
            iterations += more
            rounds += 1
    mean = sum(weights) / n
    weights = [w / mean for w in weights]
    caps_met = not trim or all(trim[0] * (1 - 1e-3) <= w <= trim[1] * (1 + 1e-3) for w in weights)

    margins = []
    for var, target in targets.items():
        achieved = _margins(data[var], weights, target)
        unweighted = _margins(data[var], [1.0] * n, target)
        missing = sum(1 for v in data[var] if v not in target)
        for k, t in target.items():
            margins.append({
                "variable": var,
                "code": k,
                "label": (labels or {}).get(var, {}).get(k, str(k)),
                "target": t,
                "sample": unweighted[k],
                "weighted": achieved[k],
                "untargeted_respondents": missing,
            })
    n_eff = effective_n(weights)
    s = sorted(weights)
    return {
        "weights": weights,
        "converged": err < tol,
        "iterations": iterations,
        "max_abs_error": err,
        "tolerance": tol,
        "trim": list(trim) if trim else None,
        "trim_rounds": rounds,
        "caps_met": caps_met,
        "near_upper_cap": sum(1 for w in weights if trim and w >= trim[1] * 0.995),
        "margins": margins,
        "n": n,
        "n_eff": n_eff,
        "deff": n / n_eff if n_eff else None,
        "efficiency": n_eff / n if n else None,
        "min": s[0],
        "max": s[-1],
        "p05": s[int(0.05 * (n - 1))],
        "p95": s[int(0.95 * (n - 1))],
    }
