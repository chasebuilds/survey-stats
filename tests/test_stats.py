import math
import random

import pytest
from scipy import stats as ss

from survey_stats import stats


@pytest.mark.parametrize("df", [1, 2, 3, 4, 7, 12, 30, 100])
@pytest.mark.parametrize("x", [0.01, 0.5, 1.0, 3.84, 7.0, 15.5, 40.0, 150.0])
def test_chi2_sf_matches_scipy(x, df):
    assert stats.chi2_sf(x, df) == pytest.approx(ss.chi2.sf(x, df), rel=1e-9, abs=1e-15)


@pytest.mark.parametrize("z", [-3.2, -1.96, -0.4, 0.0, 0.7, 1.645, 2.58, 5.0])
def test_normal_tails_match_scipy(z):
    assert stats.norm_sf(z) == pytest.approx(ss.norm.sf(z), rel=1e-12)
    assert stats.two_sided_p(z) == pytest.approx(2 * ss.norm.sf(abs(z)), rel=1e-12)


def test_pearson_chi2_matches_scipy_on_random_tables():
    rng = random.Random(3)
    for _ in range(40):
        r, c = rng.randint(2, 5), rng.randint(2, 5)
        table = [[rng.randint(1, 60) for _ in range(c)] for _ in range(r)]
        ours = stats.pearson_chi2(table)
        stat, p, dof, _ = ss.chi2_contingency(table, correction=False)
        assert ours["stat"] == pytest.approx(stat, rel=1e-10)
        assert ours["p"] == pytest.approx(p, rel=1e-8, abs=1e-14)
        assert ours["df"] == dof


def test_pearson_chi2_drops_empty_rows_and_columns():
    table = [[10, 0, 20], [0, 0, 0], [15, 0, 5]]
    ours = stats.pearson_chi2(table)
    stat, p, dof, _ = ss.chi2_contingency([[10, 20], [15, 5]], correction=False)
    assert ours["df"] == dof == 1
    assert ours["stat"] == pytest.approx(stat)
    assert stats.pearson_chi2([[5, 0], [0, 0]])["stat"] is None


def test_two_prop_z_hand_calculation():
    # p = (0.5*100 + 0.4*100) / 200 = 0.45; se = sqrt(0.45 * 0.55 * 0.02)
    z, p = stats.two_prop_z(0.5, 100, 0.4, 100)
    assert z == pytest.approx(0.1 / math.sqrt(0.45 * 0.55 * 0.02))
    assert z == pytest.approx(1.4213381, rel=1e-6)
    assert p == pytest.approx(2 * ss.norm.sf(z))


def test_two_prop_z_squared_equals_uncorrected_2x2_chi_square():
    rng = random.Random(5)
    for _ in range(25):
        n1, n2 = rng.randint(30, 400), rng.randint(30, 400)
        x1, x2 = rng.randint(1, n1 - 1), rng.randint(1, n2 - 1)
        z, p = stats.two_prop_z(x1 / n1, n1, x2 / n2, n2)
        stat, pc, _, _ = ss.chi2_contingency([[x1, n1 - x1], [x2, n2 - x2]], correction=False)
        assert z * z == pytest.approx(stat, rel=1e-9)
        assert p == pytest.approx(pc, rel=1e-7)


def test_two_prop_z_degenerate():
    assert stats.two_prop_z(0.0, 50, 0.0, 50) == (0.0, 1.0)
    assert stats.two_prop_z(0.3, 0, 0.2, 10) == (0.0, 1.0)


def test_weighted_mean_se_unit_weights_matches_scipy_sem():
    rng = random.Random(9)
    x = [rng.gauss(10, 3) for _ in range(57)]
    m, se = stats.weighted_mean_se(x, [1.0] * len(x))
    assert m == pytest.approx(sum(x) / len(x))
    assert se == pytest.approx(ss.sem(x), rel=1e-12)


def test_weighted_mean_se_hand_formula():
    x = [1.0, 2.0, 4.0, 5.0]
    w = [1.0, 2.0, 1.0, 0.5]
    W = sum(w)
    m = sum(a * b for a, b in zip(w, x, strict=True)) / W
    neff = W * W / sum(a * a for a in w)
    var = sum(a * (b - m) ** 2 for a, b in zip(w, x, strict=True)) / W
    se = math.sqrt(var * neff / (neff - 1) / neff)
    assert stats.weighted_mean_se(x, w) == pytest.approx((m, se))


def test_mean_diff_z():
    z, p = stats.mean_diff_z(3.5, 0.1, 3.2, 0.1)
    assert z == pytest.approx(0.3 / math.sqrt(0.02))
    assert p == pytest.approx(2 * ss.norm.sf(z))


def test_pearson_r_matches_scipy():
    rng = random.Random(2)
    x = [rng.random() for _ in range(40)]
    y = [a * 2 + rng.gauss(0, 0.5) for a in x]
    assert stats.pearson_r(x, y) == pytest.approx(ss.pearsonr(x, y)[0], rel=1e-12)
    assert stats.pearson_r([1, 1, 1], [1, 2, 3]) is None


def test_effective_n_and_median():
    assert stats.effective_n([1, 1, 1, 1]) == pytest.approx(4)
    # (1 + 3)^2 / (1 + 9) = 1.6
    assert stats.effective_n([1, 3]) == pytest.approx(1.6)
    assert stats.median([3, 1, 2]) == 2
    assert stats.median([4, 1, 2, 3]) == 2.5
    assert stats.median([]) is None
