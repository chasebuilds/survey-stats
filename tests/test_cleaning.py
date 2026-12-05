from survey_stats.cleaning import clean
from survey_stats.pipeline import analyze


def _row(i, secs=600, grp=1, g=(1, 2, 3), attn=2):
    return {"id": f"P{i}", "secs": str(secs), "grp": str(grp), "g1": str(g[0]), "g2": str(g[1]),
            "g3": str(g[2]), "attn": str(attn)}


def _checks(res, check):
    return [f.row for f in res.flags if f.check == check]


def test_speeder_flag_uses_median_ratio(small_cb):
    rows = [_row(i, secs=s) for i, s in enumerate([600, 620, 580, 100, 290, 310])]
    res = clean(rows, small_cb)
    # median 445; threshold 0.5 * 445 = 222.5 -> only the 100s row is a speeder
    assert _checks(res, "speeder") == [4]
    assert "0.22x the median of 445s" in next(f.reason for f in res.flags if f.check == "speeder")


def test_straightline_flag(small_cb):
    rows = [_row(1, g=(3, 3, 3)), _row(2, g=(1, 2, 3)), _row(3, g=(5, 5, ""))]
    res = clean(rows, small_cb)
    # row 3 answered only 2 grid items, below straightline_min_items = 3
    assert _checks(res, "straightline") == [1]


def test_duplicates_by_id_and_by_answers(small_cb):
    a = _row(1)
    same_answers = dict(a, id="P9", secs="640")
    same_id = _row(1, g=(5, 4, 3))
    rows = [a, _row(2, g=(2, 2, 1)), same_answers, same_id]
    res = clean(rows, small_cb)
    reasons = {f.row: f.reason for f in res.flags if f.check == "duplicate"}
    assert set(reasons) == {3, 4}
    assert "identical answers to row 1" in reasons[3]
    assert "id repeats row 1" in reasons[4]


def test_attention_failures_and_blank(small_cb):
    rows = [_row(1, attn=2), _row(2, attn=1), _row(3, attn="")]
    res = clean(rows, small_cb)
    assert _checks(res, "attention") == [2, 3]


def test_out_of_range_set_missing_and_logged_not_dropped(small_cb):
    rows = [_row(1, g=(7, 2, 3)), _row(2, grp=5)]
    res = clean(rows, small_cb)
    assert res.records[0]["g1"] is None
    assert res.records[1]["grp"] is None
    assert len(res.out_of_range) == 2
    assert all(res.include)


def test_rows_are_never_dropped_and_exclude_rule_is_configurable(small_cb):
    rows = [_row(1, g=(3, 3, 3)), _row(2), _row(3, attn=1)]
    res = analyze(rows, small_cb)
    assert len(res["respondents"]) == 3
    assert [r["include"] for r in res["respondents"]] == [False, True, False]
    assert res["respondents"][0]["reasons"][0].startswith("straightline:")
    small_cb.cleaning.exclude = ("attention",)
    res2 = analyze(rows, small_cb)
    assert [r["include"] for r in res2["respondents"]] == [True, True, False]
    assert res2["respondents"][0]["flags"] == ["straightline"]


def test_synthetic_duplicates_are_exact(synthetic):
    planted = {k for k, v in synthetic["truth"]["planted"].items() if v == "duplicate"}
    flagged = {f["respondent"] for f in synthetic["results"]["cleaning"]["flags"] if f["check"] == "duplicate"}
    assert planted == flagged
