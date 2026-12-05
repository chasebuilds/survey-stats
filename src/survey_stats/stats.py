"""Small statistics toolkit written against the standard library only.

Every routine here is checked against scipy in the test suite (scipy is a dev
dependency only, never imported at runtime).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

_TINY = 1e-300
_EPS = 1e-15


def norm_sf(z: float) -> float:
    """Upper tail of the standard normal, P(Z > z)."""
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def two_sided_p(z: float) -> float:
    """Two-sided p-value for a standard normal test statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) by its power series."""
    term = total = 1.0 / a
    ap = a
    for _ in range(10_000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cont_frac(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) by a modified Lentz continued fraction."""
    b = x + 1.0 - a
    c = 1.0 / _TINY
    d = 1.0 / b
    h = d
    for i in range(1, 10_000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _TINY:
            d = _TINY
        c = b + an / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return _gamma_cont_frac(a, x)


def chi2_sf(stat: float, df: int) -> float:
    """Survival function of the chi-square distribution."""
    if df <= 0:
        raise ValueError("df must be positive")
    return gammaincc(df / 2.0, stat / 2.0)


def pearson_chi2(table: Sequence[Sequence[float]]) -> dict:
    """Pearson chi-square test of independence on a (possibly weighted) count table.

    Rows or columns whose total is zero are dropped before the test. Returns the
    statistic, degrees of freedom, p-value, the smallest expected count and the
    share of cells with an expected count below 5.
    """
    rows = [list(map(float, r)) for r in table if sum(r) > 0]
    if not rows:
        return {"stat": None, "df": 0, "p": None, "min_expected": None, "share_expected_lt5": None}
    keep = [j for j in range(len(rows[0])) if sum(r[j] for r in rows) > 0]
    rows = [[r[j] for j in keep] for r in rows]
    n_r, n_c = len(rows), len(keep)
    df = (n_r - 1) * (n_c - 1)
    if df < 1:
        return {"stat": None, "df": 0, "p": None, "min_expected": None, "share_expected_lt5": None}
    total = sum(map(sum, rows))
    row_t = [sum(r) for r in rows]
    col_t = [sum(r[j] for r in rows) for j in range(n_c)]
    stat = 0.0
    expected = []
    for i in range(n_r):
        for j in range(n_c):
            e = row_t[i] * col_t[j] / total
            expected.append(e)
            stat += (rows[i][j] - e) ** 2 / e
    return {
        "stat": stat,
        "df": df,
        "p": chi2_sf(stat, df),
        "min_expected": min(expected),
        "share_expected_lt5": sum(e < 5 for e in expected) / len(expected),
    }


def effective_n(weights: Sequence[float]) -> float:
    """Kish effective sample size, (sum w)^2 / sum w^2."""
    s2 = sum(w * w for w in weights)
    return (sum(weights) ** 2 / s2) if s2 > 0 else 0.0


def weighted_mean_se(values: Sequence[float], weights: Sequence[float]) -> tuple[float | None, float | None]:
    """Weighted mean and its standard error using the Kish effective base.

    s^2 = [sum w (x - m)^2 / sum w] * n_eff / (n_eff - 1),  se = s / sqrt(n_eff).
    With unit weights this is the ordinary sample standard error.
    """
    w_total = sum(weights)
    if not values or w_total <= 0:
        return None, None
    mean = sum(w * x for w, x in zip(weights, values, strict=True)) / w_total
    n_eff = effective_n(weights)
    if n_eff <= 1:
        return mean, None
    var = sum(w * (x - mean) ** 2 for w, x in zip(weights, values, strict=True)) / w_total
    s2 = var * n_eff / (n_eff - 1)
    return mean, math.sqrt(s2 / n_eff)


def two_prop_z(p1: float, n1: float, p2: float, n2: float) -> tuple[float, float]:
    """Pooled two-proportion z test; n1 and n2 are (effective) base sizes.

    p = (p1 n1 + p2 n2) / (n1 + n2),  z = (p1 - p2) / sqrt(p (1 - p) (1/n1 + 1/n2)).
    Returns (z, two-sided p). A degenerate pooled proportion of 0 or 1 gives z = 0.
    """
    if n1 <= 0 or n2 <= 0:
        return 0.0, 1.0
    pooled = (p1 * n1 + p2 * n2) / (n1 + n2)
    var = pooled * (1.0 - pooled) * (1.0 / n1 + 1.0 / n2)
    if var <= 0:
        return 0.0, 1.0
    z = (p1 - p2) / math.sqrt(var)
    return z, two_sided_p(z)


def mean_diff_z(m1: float, se1: float, m2: float, se2: float) -> tuple[float, float]:
    """Large-sample z test for two independent means, z = (m1 - m2) / sqrt(se1^2 + se2^2)."""
    var = se1 * se1 + se2 * se2
    if var <= 0:
        return 0.0, 1.0
    z = (m1 - m2) / math.sqrt(var)
    return z, two_sided_p(z)


def pearson_r(x: Sequence[float], y: Sequence[float]) -> float | None:
    n = len(x)
    if n < 2:
        return None
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0 or syy <= 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def sample_var(x: Sequence[float]) -> float:
    n = len(x)
    if n < 2:
        return 0.0
    m = sum(x) / n
    return sum((v - m) ** 2 for v in x) / (n - 1)


def median(x: Sequence[float]) -> float | None:
    s = sorted(x)
    n = len(s)
    if not n:
        return None
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2.0
