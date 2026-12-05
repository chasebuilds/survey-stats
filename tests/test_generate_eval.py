from survey_stats.evaluate import bucket, run_eval, to_markdown
from survey_stats.generate import POPULATION, generate, planted_effects


def test_generator_is_deterministic_and_plants_everything():
    h1, r1, t1 = generate(500, seed=2)
    h2, r2, t2 = generate(500, seed=2)
    assert r1 == r2 and t1 == t2
    kinds = set(t1["planted"].values())
    assert kinds == {"speeder", "straightline", "attention", "duplicate"}
    assert len(r1) == 500 + sum(v == "duplicate" for v in t1["planted"].values())
    assert generate(500, seed=3)[1] != r1
    assert t1["population"]["gender"] == {"1": 0.49, "2": 0.51}
    assert abs(sum(POPULATION["region"].values()) - 1) < 1e-12


def test_planted_effects_cover_nulls_and_real_differences():
    eff = planted_effects()
    nonzero = [e for e in eff if e["diff"] != 0]
    assert {(e["stub"], e["banner"]) for e in nonzero} == {
        ("q_brand", "gender"), ("q1", "age_group"), ("channels", "region"), ("spend", "gender")}
    brand_a = next(e for e in eff if e["stub"] == "q_brand" and e["row"] == "Brand A" and e["banner"] == "gender")
    assert abs(brand_a["diff"] - 0.15) < 1e-9
    assert bucket({"diff": 0.0, "kind": "pct"}).startswith("null")
    assert bucket({"diff": -0.15, "kind": "pct"}).startswith("large")
    assert bucket({"diff": 20.0, "kind": "mean"}) == "non-zero"


def test_eval_three_seeds():
    ev = run_eval([1, 2, 3], n=1500)
    for r in ev["per_seed"]:
        c = r["cleaning"]
        assert c["duplicate"]["precision"] == 1.0 and c["duplicate"]["recall"] == 1.0
        assert c["straightline"]["recall"] == 1.0
        assert c["attention"]["recall"] == 1.0
        assert c["speeder"]["precision"] > 0.8
        assert c["any (excluded)"]["recall"] > 0.95
    s = {(x["kind"], x["bucket"]): x for x in ev["sig_summary"]}
    null = s[("column %", "null (true diff 0)")]
    assert null["rate"] < 0.08  # near the nominal 5% per test
    assert s[("column %", "large (over 0.10)")]["rate"] == 1.0
    assert s[("column %", "medium (0.05 to 0.10]")]["rate"] > 0.8
    assert all(x["wrong_direction"] in (None, 0) for x in ev["sig_summary"])
    md = to_markdown(ev)
    assert "| 1 | duplicate | 30 | 0 | 0 | 1.000 | 1.000 |" in md
