import math

import pytest
from scipy import stats as ss

from survey_stats.codebook import Net, Variable
from survey_stats.crosstab import build_table, letter, make_columns
from survey_stats.stats import effective_n

GRP = Variable("grp", "single", "Group", values={1: "One", 2: "Two"})


def _cols(records):
    return make_columns(records, {"grp": GRP}, ["grp"])


def test_letters():
    assert [letter(i) for i in (0, 1, 25, 26, 27, 51, 52)] == ["A", "B", "Z", "AA", "AB", "AZ", "BA"]


def test_multi_select_is_percent_of_respondents_not_mentions():
    var = Variable("ch", "multi", "Channels", columns=["c1", "c2", "c3"], values={1: "a", 2: "b", 3: "c"})
    recs = [{"grp": 1, "ch": frozenset({1, 2})}, {"grp": 1, "ch": frozenset({1})},
            {"grp": 2, "ch": frozenset()}, {"grp": 2, "ch": None}]
    t = build_table("ch", var, recs, [1.0] * 4, _cols(recs), low_base=1)
    total = [r["cells"][0]["pct"] for r in t["rows"]]
    # base = 3 respondents who answered (the None row is not answered); 2 of 3 chose a, 1 of 3 chose b
    assert t["columns"][0]["base_u"] == 3
    assert total == pytest.approx([2 / 3, 1 / 3, 0.0])
    assert sum(total) > 0.99  # percents of respondents can sum past 100% in general
    assert t["chi2"][0]["stat"] is None and "overlap" in t["chi2"][0]["note"]


def test_multi_select_net_counts_respondent_once():
    var = Variable("ch", "multi", "Channels", columns=["c1", "c2"], values={1: "a", 2: "b"},
                   nets=[Net("any", (1, 2))])
    recs = [{"grp": 1, "ch": frozenset({1, 2})}, {"grp": 1, "ch": frozenset()}]
    t = build_table("ch", var, recs, [1.0, 1.0], _cols(recs), low_base=1)
    net = next(r for r in t["rows"] if r["kind"] == "net")
    assert net["cells"][0]["pct"] == pytest.approx(0.5)


def _two_group(n1, x1, n2, x2):
    recs = ([{"grp": 1, "q": 1}] * x1 + [{"grp": 1, "q": 2}] * (n1 - x1)
            + [{"grp": 2, "q": 1}] * x2 + [{"grp": 2, "q": 2}] * (n2 - x2))
    return [dict(r) for r in recs]


Q = Variable("q", "single", "Q", values={1: "Yes", 2: "No"})


def test_sig_letter_matches_hand_z_unweighted():
    recs = _two_group(100, 60, 100, 45)
    t = build_table("q", Q, recs, [1.0] * len(recs), _cols(recs))
    yes = t["rows"][0]
    p = (0.60 + 0.45) / 2
    z = 0.15 / math.sqrt(p * (1 - p) * (2 / 100))
    assert 2 * ss.norm.sf(z) < 0.05
    assert yes["cells"][1]["sig"] == "B"
    assert yes["cells"][2]["sig"] == ""
    no = t["rows"][1]
    assert no["cells"][2]["sig"] == "A"


def test_no_letter_when_not_significant():
    recs = _two_group(100, 55, 100, 48)
    t = build_table("q", Q, recs, [1.0] * len(recs), _cols(recs))
    assert all(c["sig"] == "" for r in t["rows"] for c in r["cells"])


def test_weighted_test_uses_effective_base():
    # Same proportions; group 1 has highly variable weights, which shrinks its effective base and kills the letter.
    recs = _two_group(100, 60, 100, 45)
    flat = [1.0] * len(recs)
    t_flat = build_table("q", Q, recs, flat, _cols(recs))
    assert t_flat["rows"][0]["cells"][1]["sig"] == "B"
    # keep the weighted proportion in group 1 at 0.6 by giving yes and no rows the same weight pattern
    yes_w = [5.0 if i % 10 == 0 else 0.2 for i in range(60)]
    no_w = [5.0 if i % 10 == 0 else 0.2 for i in range(40)]
    wild = yes_w + no_w + [1.0] * 100
    t = build_table("q", Q, recs, wild, _cols(recs))
    c1 = t["columns"][1]
    assert c1["base_eff"] == pytest.approx(effective_n(wild[:100]))
    p1 = t["rows"][0]["cells"][1]["pct"]
    z_eff = (p1 - 0.45) / math.sqrt(((p1 * c1["base_eff"] + 0.45 * 100) / (c1["base_eff"] + 100))
                                    * (1 - (p1 * c1["base_eff"] + 0.45 * 100) / (c1["base_eff"] + 100))
                                    * (1 / c1["base_eff"] + 1 / 100))
    assert 2 * ss.norm.sf(abs(z_eff)) > 0.05
    assert t["rows"][0]["cells"][1]["sig"] == ""


def test_chi_square_unit_weights_matches_scipy():
    var = Variable("q", "single", "Q", values={1: "a", 2: "b", 3: "c"})
    counts = {(1, 1): 30, (1, 2): 20, (1, 3): 10, (2, 1): 15, (2, 2): 25, (2, 3): 30}
    recs = [{"grp": g, "q": q} for (g, q), k in counts.items() for _ in range(k)]
    t = build_table("q", var, recs, [1.0] * len(recs), _cols(recs))
    table = [[counts[(g, q)] for g in (1, 2)] for q in (1, 2, 3)]
    stat, p, dof, _ = ss.chi2_contingency(table, correction=False)
    ch = t["chi2"][0]
    assert ch["stat"] == pytest.approx(stat)
    assert ch["p"] == pytest.approx(p)
    assert ch["df"] == dof


def test_chi_square_weighted_is_rescaled_to_effective_n():
    var = Variable("q", "single", "Q", values={1: "a", 2: "b"})
    recs = _two_group(80, 50, 80, 30)
    w = [2.0 if i % 2 else 0.5 for i in range(len(recs))]
    t = build_table("q", var, recs, w, _cols(recs))
    ch = t["chi2"][0]
    wt = [[0.0, 0.0], [0.0, 0.0]]
    for r, x in zip(recs, w, strict=True):
        wt[r["q"] - 1][r["grp"] - 1] += x
    neff = effective_n(w)
    scaled = [[v * neff / sum(w) for v in row] for row in wt]
    stat, p, _, _ = ss.chi2_contingency(scaled, correction=False)
    assert ch["n_eff"] == pytest.approx(neff)
    assert ch["stat"] == pytest.approx(stat)


def test_means_and_se_match_scipy_and_letters():
    var = Variable("s", "numeric", "Spend")
    vals1 = [10, 12, 14, 9, 11, 13, 15, 10, 12, 14] * 4
    vals2 = [8, 9, 7, 10, 9, 8, 6, 9, 8, 7] * 4
    recs = [{"grp": 1, "s": v} for v in vals1] + [{"grp": 2, "s": v} for v in vals2]
    t = build_table("s", var, recs, [1.0] * len(recs), _cols(recs))
    mean = t["rows"][0]
    assert mean["kind"] == "mean"
    assert mean["cells"][1]["mean"] == pytest.approx(sum(vals1) / len(vals1))
    assert mean["cells"][1]["se"] == pytest.approx(ss.sem(vals1))
    assert mean["cells"][1]["sig"] == "B"


def test_likert_has_categories_nets_and_mean_and_skips_missing_code():
    var = Variable("l", "likert", "L", values={1: "1", 2: "2", 3: "3", 9: "DK"}, missing={9},
                   nets=[Net("Top", (3,))])
    recs = [{"grp": 1, "l": v} for v in (1, 2, 3, 3)] + [{"grp": 2, "l": v} for v in (1, 1, 2, None)]
    t = build_table("l", var, recs, [1.0] * len(recs), _cols(recs), low_base=1)
    assert [r["label"] for r in t["rows"]] == ["1", "2", "3", "Top", "Mean"]
    assert t["rows"][-1]["cells"][0]["mean"] == pytest.approx(13 / 7)
    assert t["columns"][2]["base_u"] == 3


def test_low_base_columns_are_flagged_and_not_tested():
    recs = _two_group(100, 90, 10, 1)
    t = build_table("q", Q, recs, [1.0] * len(recs), _cols(recs), low_base=30)
    assert t["columns"][2]["low_base"]
    assert any("low base" in w for w in t["warnings"])
    assert all(c["sig"] == "" for r in t["rows"] for c in r["cells"])


def test_respondents_missing_banner_only_in_total():
    recs = [{"grp": 1, "q": 1}, {"grp": None, "q": 2}, {"grp": 2, "q": 1}]
    t = build_table("q", Q, recs, [1.0] * 3, _cols(recs), low_base=1)
    assert [c["base_u"] for c in t["columns"]] == [3, 1, 1]


def test_synthetic_planted_large_effects_get_letters(synthetic):
    tables = {t["name"]: t for t in synthetic["results"]["tables"]}
    brand = tables["q_brand"]
    a = next(r for r in brand["rows"] if r["label"] == "Brand A")
    man = next(j for j, c in enumerate(brand["columns"]) if c["banner"] == "gender" and c["code"] == 1)
    woman = brand["columns"][man + 1]["letter"]
    assert woman in a["cells"][man]["sig"]
    chi = next(c for c in brand["chi2"] if c["banner"] == "gender")
    assert chi["p"] < 0.01
