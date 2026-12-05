import random

import numpy as np
import pytest
from scipy import stats as ss

from survey_stats.scales import cronbach_alpha, item_analysis, reverse_value


def _matrix(seed=4, n=200, k=5):
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        lat = rng.gauss(0, 1)
        rows.append([float(max(1, min(5, round(3 + lat + rng.gauss(0, 0.8))))) for _ in range(k)])
    return rows


def _alpha_numpy(m):
    a = np.asarray(m, dtype=float)
    cov = np.cov(a, rowvar=False)
    k = a.shape[1]
    return k / (k - 1) * (1 - np.trace(cov) / cov.sum())


def test_alpha_matches_covariance_form():
    for seed in range(5):
        m = _matrix(seed)
        assert cronbach_alpha(m) == pytest.approx(_alpha_numpy(m), rel=1e-12)


def test_alpha_hand_example():
    # Item variances 2/3, 11/12, 11/12 (sum 2.5); totals 4, 6, 10, 8 have variance 20/3.
    # alpha = 3/2 * (1 - 2.5 / (20/3)) = 0.9375
    m = [[1, 1, 2], [2, 2, 2], [3, 3, 4], [2, 3, 3]]
    item_vars = [np.var([r[j] for r in m], ddof=1) for j in range(3)]
    total_var = np.var([sum(r) for r in m], ddof=1)
    expected = 3 / 2 * (1 - sum(item_vars) / total_var)
    assert cronbach_alpha(m) == pytest.approx(expected)
    assert cronbach_alpha(m) == pytest.approx(0.9375)


def test_item_total_and_alpha_if_deleted():
    m = _matrix(7)
    out = item_analysis(m, [f"i{j}" for j in range(5)])
    for j, item in enumerate(out):
        col = [r[j] for r in m]
        rest = [sum(r) - r[j] for r in m]
        assert item["item_total_r"] == pytest.approx(ss.pearsonr(col, rest)[0], rel=1e-10)
        reduced = [[v for i, v in enumerate(r) if i != j] for r in m]
        assert item["alpha_if_deleted"] == pytest.approx(_alpha_numpy(reduced), rel=1e-10)
        assert item["sd"] == pytest.approx(np.std(col, ddof=1))


def test_reverse_value():
    assert [reverse_value(x, 1, 5) for x in (1, 2, 3, 4, 5)] == [5, 4, 3, 2, 1]
    assert reverse_value(0, 0, 10) == 10


def test_alpha_none_for_degenerate():
    assert cronbach_alpha([]) is None
    assert cronbach_alpha([[1, 2]]) is None
    assert cronbach_alpha([[3, 3], [3, 3]]) is None


def test_reverse_coding_raises_alpha_on_synthetic(synthetic):
    s = synthetic["results"]["scales"][0]
    assert s["reversed"] == ["sat_4"]
    assert s["alpha"] > 0.8
    assert s["alpha_without_reversal"] < s["alpha"] - 0.3
    # every corrected item-total correlation is positive once sat_4 is reversed
    assert all(i["item_total_r"] > 0.5 for i in s["item_stats"])
