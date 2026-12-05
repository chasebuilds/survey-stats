import random

import numpy as np
import pytest

from survey_stats.stats import effective_n
from survey_stats.weighting import rake


def _sample(seed=1, n=600):
    rng = random.Random(seed)
    a = [1 if rng.random() < 0.65 else 2 for _ in range(n)]
    b = [rng.choice([1, 1, 2, 3]) for _ in range(n)]
    return a, b


def _ipf_table(counts, row_t, col_t, iters=500):
    """Classic IPF on a contingency table, independent of the per-respondent implementation."""
    fit = np.array(counts, dtype=float)
    for _ in range(iters):
        fit *= (np.array(row_t) / fit.sum(axis=1))[:, None]
        fit *= (np.array(col_t) / fit.sum(axis=0))[None, :]
    return fit


def test_rake_hits_margins_and_matches_table_ipf():
    a, b = _sample()
    n = len(a)
    targets = {"a": {1: 0.5, 2: 0.5}, "b": {1: 0.3, 2: 0.3, 3: 0.4}}
    res = rake({"a": a, "b": b}, targets, tol=1e-10, max_iter=1000)
    w = res["weights"]
    assert res["converged"]
    for m in res["margins"]:
        assert m["weighted"] == pytest.approx(m["target"], abs=1e-9)
    counts = [[sum(1 for x, y in zip(a, b, strict=True) if x == i and y == j) for j in (1, 2, 3)] for i in (1, 2)]
    fit = _ipf_table(counts, [0.5 * n, 0.5 * n], [0.3 * n, 0.3 * n, 0.4 * n])
    for k in range(n):
        i, j = a[k] - 1, b[k] - 1
        assert w[k] == pytest.approx(fit[i][j] / counts[i][j], rel=1e-7)
    assert sum(w) == pytest.approx(n)


def test_single_margin_is_closed_form():
    a = [1] * 30 + [2] * 70
    res = rake({"a": a}, {"a": {1: 0.5, 2: 0.5}})
    assert res["weights"][0] == pytest.approx(0.5 / 0.3)
    assert res["weights"][-1] == pytest.approx(0.5 / 0.7)
    assert res["iterations"] == 1


def test_targets_are_normalized():
    a = [1] * 30 + [2] * 70
    res = rake({"a": a}, {"a": {1: 49, 2: 51}})
    assert res["margins"][0]["target"] == pytest.approx(0.49)


def test_kish_design_effect():
    a = [1] * 20 + [2] * 80
    res = rake({"a": a}, {"a": {1: 0.5, 2: 0.5}})
    w = res["weights"]
    assert res["n_eff"] == pytest.approx(sum(w) ** 2 / sum(x * x for x in w))
    assert res["deff"] == pytest.approx(len(w) / effective_n(w))
    # weights 2.5 (x20) and 0.625 (x80): n_eff = 100^2 / (20*6.25 + 80*0.390625) = 64
    assert res["n_eff"] == pytest.approx(64.0)
    assert res["deff"] == pytest.approx(100 / 64)


def test_trimming_caps_weights_and_keeps_margins():
    rng = random.Random(3)
    a = [1 if rng.random() < 0.05 else 2 for _ in range(1000)]
    b = [rng.choice([1, 2]) for _ in range(1000)]
    targets = {"a": {1: 0.4, 2: 0.6}, "b": {1: 0.5, 2: 0.5}}
    untrimmed = rake({"a": a, "b": b}, targets)
    trimmed = rake({"a": a, "b": b}, targets, trim=(0.3, 4.0), trim_rounds=50)
    assert untrimmed["max"] > 6
    assert trimmed["trim_rounds"] >= 1
    assert trimmed["deff"] < untrimmed["deff"]
    for m in trimmed["margins"]:
        assert m["weighted"] == pytest.approx(m["target"], abs=1e-5)


def _trim_case(cap):
    rng = random.Random(8)
    a = [1 if rng.random() < 0.3 else 2 for _ in range(500)]
    b = [rng.choice([1, 2, 3]) for _ in range(500)]
    targets = {"a": {1: 0.5, 2: 0.5}, "b": {1: 0.2, 2: 0.3, 3: 0.5}}
    return rake({"a": a, "b": b}, targets, trim=(0.3, cap), trim_rounds=200, tol=1e-6)


def test_trimming_meets_feasible_caps():
    untrimmed_max = _trim_case(100.0)["max"]
    res = _trim_case(2.2)
    assert untrimmed_max > 2.4
    assert res["caps_met"] and res["converged"]
    assert res["max"] <= 2.2 * 1.001


def test_trimming_reports_caps_it_cannot_meet():
    # Rake-then-clip cannot hold a 1.6 cap here; the margins win and the report says so.
    res = _trim_case(1.6)
    assert res["converged"]
    assert not res["caps_met"]
    assert res["max"] > 1.6


def test_missing_values_keep_their_weight():
    a = [1, 1, 2, None, 2, 2]
    res = rake({"a": a}, {"a": {1: 0.5, 2: 0.5}})
    assert res["margins"][0]["untargeted_respondents"] == 1
    assert res["margins"][0]["weighted"] == pytest.approx(0.5)


def test_empty_target_category_raises():
    with pytest.raises(ValueError, match="no respondents"):
        rake({"a": [1, 1, 1]}, {"a": {1: 0.5, 2: 0.5}})


def test_synthetic_raking_recovers_population(synthetic):
    w = synthetic["results"]["weighting"]
    assert w["converged"]
    pop = synthetic["truth"]["population"]
    for m in w["margins"]:
        assert m["weighted"] == pytest.approx(pop[m["variable"]][str(m["code"])], abs=1e-6)
    assert 1.0 < w["deff"] < 1.6
