import pytest

from survey_stats.cleaning import parse_rows
from survey_stats.codebook import code, codebook_from_toml_text, load_codebook


def test_code_parser():
    assert code(" 3 ") == 3
    assert code("3.0") == 3
    assert code("2.5") == 2.5
    assert code("") is None
    assert code("abc") == "abc"
    assert code(4.0) == 4
    assert code("nan") == "nan"


def test_toml_codebook_loads_generated(synthetic):
    cb = synthetic["cb"]
    assert cb.id_column == "resp_id"
    assert cb.banner == ["gender", "age_group", "region"]
    assert cb.variables["sat_4"].reverse
    assert cb.variables["channels"].values[1] == "Email"
    assert cb.variables["q1"].missing == {99}
    assert cb.variables["q1"].max == 5
    allv = cb.all_variables()
    assert allv["age_group"].values[3] == "55+"
    assert allv["sat_index"].type == "numeric"


def test_csv_codebook_with_settings(tmp_path):
    (tmp_path / "cb.csv").write_text(
        "name,label,type,columns,options,delimiter,values,missing,min,max,reverse,grid,nets\n"
        "sex,Sex,single,,,,1=M|2=F,9,,,,,\n"
        "q,Rating,likert,,,,1=Bad|2=Ok|3=Good,,,,true,,Top=3\n"
        "ch,Channels,multi,c1|c2,Email|Phone,,,,,,,,\n"
        "f,Feat,multi,,,;,1=x|2=y,,,,,,\n"
        "n,Number,numeric,,,,,,0,10,,,\n", encoding="utf-8")
    (tmp_path / "s.toml").write_text('[banner]\ncolumns = ["sex"]\n[survey]\nid = "rid"\n', encoding="utf-8")
    cb = load_codebook(tmp_path / "cb.csv", tmp_path / "s.toml")
    assert cb.banner == ["sex"] and cb.id_column == "rid"
    assert cb.variables["sex"].missing == {9}
    assert cb.variables["q"].reverse and cb.variables["q"].nets[0].codes == (3,)
    assert cb.variables["ch"].values == {1: "Email", 2: "Phone"}
    recs, events = parse_rows([{"sex": "9", "q": "2", "c1": "1", "c2": "0", "f": "1;2;7", "n": "11"}], cb)
    r = recs[0]
    assert r["sex"] is None
    assert r["ch"] == frozenset({1})
    assert r["f"] == frozenset({1, 2})
    assert r["n"] is None
    assert len(events[0]) == 2


def test_multi_unanswered_vs_answered_none():
    cb = codebook_from_toml_text("""
[[variables]]
name = "ch"
type = "multi"
columns = ["a", "b"]
options = ["A", "B"]
""")
    recs, _ = parse_rows([{"a": "", "b": ""}, {"a": "0", "b": "0"}, {"a": "1", "b": ""}], cb)
    assert [r["ch"] for r in recs] == [None, frozenset(), frozenset({1})]


def test_recode_map_and_bins():
    cb = codebook_from_toml_text("""
[[variables]]
name = "age"
type = "numeric"
[[variables]]
name = "r"
type = "single"
values = { "1" = "a", "2" = "b", "3" = "c" }
[[recodes]]
name = "ag"
source = "age"
bins = [[18, 29, 1], [30, 99, 2]]
[[recodes]]
name = "r2"
source = "r"
map = { "1" = 1, "2" = 1, "3" = 2 }
values = { "1" = "a or b", "2" = "c" }
""")
    recs, _ = parse_rows([{"age": "25", "r": "2"}, {"age": "45", "r": "3"}, {"age": "", "r": ""}], cb)
    assert [(r["ag"], r["r2"]) for r in recs] == [(1, 1), (2, 2), (None, None)]
    assert cb.all_variables()["r2"].values == {1: "a or b", 2: "c"}


@pytest.mark.parametrize("text, msg", [
    ('[[variables]]\nname = "x"\ntype = "weird"\n', "unknown type"),
    ('[banner]\ncolumns = ["nope"]\n', "not defined"),
    ('[[variables]]\nname = "m"\ntype = "multi"\n', "needs 'columns' or 'delimiter'"),
    ('[[variables]]\nname = "l"\ntype = "likert"\n', "needs 'values'"),
    ('[[variables]]\nname = "x"\ntype = "single"\ncolour = 1\n', "unknown keys"),
    ('[cleaning]\nexclude = ["bogus"]\n', "unknown cleaning checks"),
])
def test_codebook_validation_errors(text, msg):
    with pytest.raises(ValueError, match=msg):
        codebook_from_toml_text(text)
