"""Evaluate cleaning flags and significance letters against what the generator planted."""

from __future__ import annotations

import tomllib

from survey_stats.codebook import codebook_from_toml_text
from survey_stats.generate import codebook_toml, generate, themes_toml
from survey_stats.pipeline import analyze

CHECKS = ("speeder", "straightline", "duplicate", "attention")
NULL = "null (true diff 0)"
ORDER = [NULL, "small (0 to 0.05]", "medium (0.05 to 0.10]", "large (over 0.10)", "non-zero"]


def bucket(call: dict) -> str:
    d = abs(call["diff"])
    if d == 0:
        return NULL
    if call["kind"] == "mean":
        return "non-zero"
    return ORDER[1] if d <= 0.05 + 1e-9 else ORDER[2] if d <= 0.10 + 1e-9 else ORDER[3]


def _prf(truth: set, flagged: set) -> dict:
    tp, fp, fn = len(truth & flagged), len(flagged - truth), len(truth - flagged)
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None}


def eval_seed(seed: int, n: int = 1500) -> dict:
    _, rows, truth = generate(n, seed)
    cb = codebook_from_toml_text(codebook_toml())
    res = analyze(rows, cb, tomllib.loads(themes_toml())["themes"])
    planted = truth["planted"]
    flagged: dict[str, set] = {c: set() for c in CHECKS}
    for f in res["cleaning"]["flags"]:
        flagged[f["check"]].add(f["respondent"])
    cleaning = {c: _prf({k for k, v in planted.items() if v == c}, flagged[c]) for c in CHECKS}
    excluded = {r["id"] for r in res["respondents"] if not r["include"]}
    cleaning["any (excluded)"] = _prf(set(planted), excluded)

    tables = {t["name"]: t for t in res["tables"]}
    calls = []
    for e in truth["effects"]:
        t = tables[e["stub"]]
        cols = {(c["banner"], c["code"]): j for j, c in enumerate(t["columns"])}
        ja, jb = cols[(e["banner"], e["a"])], cols[(e["banner"], e["b"])]
        row = next(r for r in t["rows"] if r["label"] == e["row"])
        a_hi = t["columns"][jb]["letter"] in row["cells"][ja]["sig"]
        b_hi = t["columns"][ja]["letter"] in row["cells"][jb]["sig"]
        calls.append({**e, "called": a_hi or b_hi,
                      "right_direction": (a_hi and e["diff"] > 0) or (b_hi and e["diff"] < 0)})
    return {"seed": seed, "n": n, "rows": len(rows), "cleaning": cleaning, "calls": calls,
            "deff": res["weighting"]["deff"], "alpha": res["scales"][0]["alpha"]}


def summarize_calls(calls: list[dict]) -> list[dict]:
    out = []
    for kind in ("pct", "mean"):
        for name in ORDER:
            sel = [c for c in calls if c["kind"] == kind and bucket(c) == name]
            if not sel:
                continue
            called = sum(c["called"] for c in sel)
            right = sum(c["right_direction"] for c in sel)
            out.append({"kind": "column %" if kind == "pct" else "mean", "bucket": name, "tests": len(sel),
                        "letters": called, "rate": called / len(sel),
                        "right_direction": right if name != NULL else None,
                        "wrong_direction": called - right if name != NULL else None})
    return out


def run_eval(seeds: list[int], n: int = 1500) -> dict:
    per_seed = [eval_seed(s, n) for s in seeds]
    calls = [c for r in per_seed for c in r["calls"]]
    return {"seeds": seeds, "n": n, "per_seed": per_seed, "sig_summary": summarize_calls(calls),
            "sig_by_seed": {r["seed"]: summarize_calls(r["calls"]) for r in per_seed}}


def _f(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def to_markdown(ev: dict) -> str:
    lines = [f"Seeds {', '.join(map(str, ev['seeds']))}; {ev['n']} unique respondents per seed before duplicates.", "",
             "Cleaning flags vs planted respondents", "",
             "| seed | check | TP | FP | FN | precision | recall |", "|---|---|---|---|---|---|---|"]
    for r in ev["per_seed"]:
        for check, m in r["cleaning"].items():
            lines.append(f"| {r['seed']} | {check} | {m['tp']} | {m['fp']} | {m['fn']} | {_f(m['precision'])} | "
                         f"{_f(m['recall'])} |")
    lines += ["", "Significance letters vs planted differences (all seeds pooled)", "",
              "| row type | true difference | tests | letters | letter rate | right direction | wrong direction |",
              "|---|---|---|---|---|---|---|"]
    for s in ev["sig_summary"]:
        lines.append(f"| {s['kind']} | {s['bucket']} | {s['tests']} | {s['letters']} | {s['rate']:.3f} | "
                     f"{'-' if s['right_direction'] is None else s['right_direction']} | "
                     f"{'-' if s['wrong_direction'] is None else s['wrong_direction']} |")
    lines += ["", "| seed | design effect | Cronbach alpha |", "|---|---|---|"]
    for r in ev["per_seed"]:
        lines.append(f"| {r['seed']} | {r['deff']:.3f} | {r['alpha']:.3f} |")
    return "\n".join(lines) + "\n"
