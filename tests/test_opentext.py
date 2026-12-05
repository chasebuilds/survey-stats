import pytest

from survey_stats.opentext import code_themes, normalize


def test_normalize():
    assert normalize("  Too EXPENSIVE!!  Really’s ") == "too expensive really's"
    assert normalize("Ａpp") == "app"  # full-width A folds to ASCII under NFKC


def test_wildcards_phrases_and_whole_words():
    themes = {"price": ["cost*", "too much"], "app": ["app"]}
    texts = ["Costly and it costs too much", "I love the apple", "The APP crashed", None, "  "]
    res = code_themes(texts, [1.0] * len(texts), themes)
    by = {t["theme"]: t for t in res["themes"]}
    assert res["base_u"] == 3
    assert by["price"]["count_u"] == 1  # counted once though several keywords hit
    assert by["app"]["count_u"] == 1  # "apple" is not "app"
    assert res["uncoded_u"] == 1
    assert by["price"]["pct"] == pytest.approx(1 / 3)


def test_weighted_percent_and_distinct_quotes():
    themes = {"late": ["late"]}
    texts = ["late", "Late", "late again", "fine"]
    res = code_themes(texts, [1.0, 1.0, 2.0, 4.0], themes)
    t = res["themes"][0]
    assert t["pct"] == pytest.approx(4 / 8)
    assert t["quotes"] == ["late", "late again"]


def test_quotes_are_truncated():
    res = code_themes(["late " * 100], [1.0], {"late": ["late"]}, quote_len=40)
    q = res["themes"][0]["quotes"][0]
    assert len(q) <= 40 and q.endswith("...")
