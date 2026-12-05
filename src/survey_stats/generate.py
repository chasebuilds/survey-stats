"""Synthetic customer survey with known margins, planted bad respondents and planted group differences.

Everything here is invented. The generator and the analysis tool were written by
the same author, so passing the evaluation shows internal consistency, not
performance on real fieldwork data.
"""

from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

POPULATION = {
    "gender": {1: 0.49, 2: 0.51},
    "age_group": {1: 0.30, 2: 0.34, 3: 0.36},
    "region": {1: 0.22, 2: 0.28, 3: 0.26, 4: 0.24},
}
# The achieved sample is skewed on purpose so raking has work to do.
SAMPLE = {
    "gender": {1: 0.40, 2: 0.60},
    "age_group": {1: 0.18, 2: 0.34, 3: 0.48},
    "region": {1: 0.30, 2: 0.30, 3: 0.22, 4: 0.18},
}
AGE_RANGE = {1: (18, 34), 2: (35, 54), 3: (55, 80)}
GENDER_LABELS = {1: "Man", 2: "Woman"}
AGE_LABELS = {1: "18-34", 2: "35-54", 3: "55+"}
REGION_LABELS = {1: "North", 2: "South", 3: "East", 4: "West"}

# Planted effects. Brand choice depends on gender only, overall satisfaction on age only,
# channels on region only, spend on gender only. Features depend on nothing.
BRAND_LABELS = {1: "Brand A", 2: "Brand B", 3: "Brand C", 4: "Brand D"}
BRAND = {1: [0.40, 0.25, 0.20, 0.15], 2: [0.25, 0.35, 0.20, 0.20]}
Q1_LABELS = {1: "Very dissatisfied", 2: "Dissatisfied", 3: "Neutral", 4: "Satisfied", 5: "Very satisfied"}
Q1 = {1: [0.05, 0.10, 0.20, 0.35, 0.30], 2: [0.08, 0.12, 0.25, 0.33, 0.22], 3: [0.10, 0.15, 0.25, 0.30, 0.20]}
CHANNEL_LABELS = ["Email", "Text message", "Mobile app", "Phone", "Store visit"]
CHANNELS = {
    1: [0.60, 0.40, 0.20, 0.25, 0.15],
    2: [0.35, 0.40, 0.20, 0.25, 0.15],
    3: [0.35, 0.40, 0.20, 0.25, 0.15],
    4: [0.35, 0.40, 0.30, 0.25, 0.15],
}
FEATURE_LABELS = {1: "Price alerts", 2: "Loyalty points", 3: "Free returns", 4: "Gift wrap"}
FEATURE_P = 0.30
SPEND_MEAN = {1: 120.0, 2: 100.0}
SPEND_SD = 40.0

RATES = {"speeder": 0.05, "straightline": 0.04, "attention": 0.03, "duplicate": 0.02}
MEDIAN_SECONDS = 600.0

COMMENTS = {
    "price": ["Too expensive for what you get", "The price went up again this year",
              "Costs more than the other brands", "Cheaper options exist nearby"],
    "service": ["The staff were really helpful", "Customer service solved my issue fast",
                "Support never answered my email"],
    "delivery": ["Delivery was late twice", "Shipping took far too long", "+1 for fast delivery last month"],
    "quality": ["Quality is great", "It broke after a week", "Very durable, still works"],
    "app": ["The app keeps logging me out", "Website is confusing to navigate", "Login is a pain on the app"],
}
OFF_TOPIC = ["No comment", "n/a", "Nothing to add", "ok"]
THEMES = {
    "Price": ["price", "expensive", "cost*", "cheap*"],
    "Service": ["service", "staff", "support", "helpful"],
    "Delivery": ["deliver*", "shipping", "late"],
    "Quality": ["quality", "broke*", "durable"],
    "Digital": ["app", "website", "login", "logging"],
}


def _pick(rng: random.Random, probs: dict | list) -> int:
    items = list(probs.items()) if isinstance(probs, dict) else list(enumerate(probs, start=1))
    u, acc = rng.random(), 0.0
    for k, p in items:
        acc += p
        if u < acc:
            return k
    return items[-1][0]


def _clip(x: float, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(round(x))))


def _honest(rng: random.Random, rid: str) -> dict:
    g, a, r = (_pick(rng, SAMPLE[k]) for k in ("gender", "age_group", "region"))
    lat = rng.gauss(0, 1)
    sat = [_clip(3 + 0.9 * lat + rng.gauss(0, 0.7), 1, 5) for _ in range(5)]
    sat[3] = _clip(3 - 0.9 * lat + rng.gauss(0, 0.7), 1, 5)
    row = {
        "resp_id": rid,
        "duration_sec": str(int(MEDIAN_SECONDS * math.exp(rng.gauss(0, 0.35)))),
        "gender": str(g),
        "age": str(rng.randint(*AGE_RANGE[a])),
        "region": str(r),
        "q1": str(_pick(rng, Q1[a])),
    }
    row |= {f"sat_{i + 1}": str(v) for i, v in enumerate(sat)}
    row["attn"] = "4"
    row["q_brand"] = str(_pick(rng, BRAND[g]))
    row |= {f"ch_{i + 1}": str(int(rng.random() < p)) for i, p in enumerate(CHANNELS[r])}
    feats = [str(k) for k in FEATURE_LABELS if rng.random() < FEATURE_P]
    row["features"] = ";".join(feats)
    row["spend"] = str(max(0, int(round(rng.gauss(SPEND_MEAN[g], SPEND_SD)))))
    u = rng.random()
    if u < 0.47:
        picks = rng.sample(sorted(COMMENTS), 2 if rng.random() < 0.2 else 1)
        row["comment"] = ". ".join(rng.choice(COMMENTS[t]) for t in picks)
    elif u < 0.55:
        row["comment"] = rng.choice(OFF_TOPIC)
    else:
        row["comment"] = ""
    u = rng.random()
    if u < 0.03:
        row["q1"] = "99"
    elif u < 0.04:
        row["q1"] = "7"
    return row


def _random_answers(rng: random.Random, row: dict) -> None:
    row["q1"] = str(rng.randint(1, 5))
    for i in range(1, 6):
        row[f"sat_{i}"] = str(rng.randint(1, 5))
    row["attn"] = str(rng.randint(1, 5))
    row["q_brand"] = str(rng.randint(1, 4))
    for i in range(1, 6):
        row[f"ch_{i}"] = str(rng.randint(0, 1))
    row["features"] = ";".join(str(k) for k in FEATURE_LABELS if rng.random() < 0.5)
    row["spend"] = str(rng.randint(0, 300))
    row["comment"] = "" if rng.random() < 0.9 else "ok"


def generate(n: int = 1500, seed: int = 1) -> tuple[list[str], list[dict], dict]:
    """Return (header, rows, truth). ``n`` counts unique respondents before duplicates are added."""
    rng = random.Random(seed)
    rows = []
    for k in range(n):
        row = _honest(rng, f"R{k + 1:05d}")
        u = rng.random()
        kind = None
        if u < RATES["speeder"]:
            kind = "speeder"
            row["duration_sec"] = str(int(MEDIAN_SECONDS * rng.uniform(0.15, 0.5)))
            _random_answers(rng, row)
        elif u < RATES["speeder"] + RATES["straightline"]:
            kind = "straightline"
            v = str(rng.randint(1, 5))
            for i in range(1, 6):
                row[f"sat_{i}"] = v
        elif u < RATES["speeder"] + RATES["straightline"] + RATES["attention"]:
            kind = "attention"
            row["attn"] = str(rng.choice([1, 2, 3, 5]))
        row["_planted"] = kind
        rows.append(row)

    honest = [r for r in rows if r["_planted"] is None]
    next_id = n + 1
    for _ in range(int(round(RATES["duplicate"] * n))):
        orig = rng.choice(honest)
        dup = dict(orig)
        dup["resp_id"] = f"R{next_id:05d}"
        next_id += 1
        dup["duration_sec"] = str(int(int(orig["duration_sec"]) * rng.uniform(0.9, 1.1)))
        dup["_planted"] = "duplicate"
        pos = rows.index(orig)
        rows.insert(rng.randint(pos + 1, len(rows)), dup)

    planted = {r["resp_id"]: r.pop("_planted") for r in rows}
    header = list(rows[0])
    truth = {
        "seed": seed,
        "n_unique": n,
        "planted": {k: v for k, v in planted.items() if v},
        "population": {k: {str(c): s for c, s in v.items()} for k, v in POPULATION.items()},
        "effects": planted_effects(),
    }
    return header, rows, truth


def _pairs(codes: list[int]) -> list[tuple[int, int]]:
    return [(a, b) for i, a in enumerate(codes) for b in codes[i + 1:]]


def planted_effects() -> list[dict]:
    """True population differences (column a minus column b) for every tested row and banner pair."""
    banners = {"gender": [1, 2], "age_group": [1, 2, 3], "region": [1, 2, 3, 4]}
    out = []

    def add(stub: str, row: str, kind: str, banner: str, value) -> None:
        for a, b in _pairs(banners[banner]):
            out.append({"stub": stub, "row": row, "kind": kind, "banner": banner, "a": a, "b": b,
                        "diff": round(value(a) - value(b), 10)})

    for banner in banners:
        for k, lab in BRAND_LABELS.items():
            add("q_brand", lab, "pct", banner,
                lambda c, k=k, banner=banner: BRAND[c][k - 1] if banner == "gender" else 0.0)
        q1_rows = [(lab, (k,)) for k, lab in Q1_LABELS.items()] + [("Top 2 box", (4, 5)), ("Bottom 2 box", (1, 2))]
        for lab, codes in q1_rows:
            add("q1", lab, "pct", banner,
                lambda c, codes=codes, banner=banner: sum(Q1[c][k - 1] for k in codes) if banner == "age_group"
                else 0.0)
        add("q1", "Mean", "mean", banner,
            lambda c, banner=banner: sum((k + 1) * p for k, p in enumerate(Q1[c])) if banner == "age_group" else 0.0)
        for j, lab in enumerate(CHANNEL_LABELS):
            add("channels", lab, "pct", banner,
                lambda c, j=j, banner=banner: CHANNELS[c][j] if banner == "region" else 0.0)
        for lab in FEATURE_LABELS.values():
            add("features", lab, "pct", banner, lambda c: 0.0)
        add("spend", "Mean", "mean", banner,
            lambda c, banner=banner: SPEND_MEAN[c] if banner == "gender" else 0.0)
    return out


def _labels(d: dict) -> str:
    return "{ " + ", ".join(f'"{k}" = "{v}"' for k, v in d.items()) + " }"


def codebook_toml() -> str:
    targets = "\n".join(
        f"[weighting.targets.{var}]\n" + "\n".join(f'"{k}" = {v}' for k, v in shares.items()) + "\n"
        for var, shares in POPULATION.items()
    )
    sat_labels = _labels({1: "Strongly disagree", 2: "Disagree", 3: "Neutral", 4: "Agree", 5: "Strongly agree"})
    sat_items = [
        ("sat_1", "Products meet my needs", False),
        ("sat_2", "Good value for money", False),
        ("sat_3", "I would recommend them", False),
        ("sat_4", "I often regret buying from them", True),
        ("sat_5", "I trust this company", False),
    ]
    sat_vars = "\n".join(
        f'[[variables]]\nname = "{n}"\nlabel = "{lab}"\ntype = "likert"\ngrid = "sat"\n'
        f"reverse = {str(rev).lower()}\nvalues = {sat_labels}\nnets = [{{ label = \"Agree (4-5)\", codes = [4, 5] }}]\n"
        for n, lab, rev in sat_items
    )
    return f'''# Codebook for the synthetic survey written by `survey-stats generate`. All data is invented.

[survey]
title = "Synthetic customer survey"
id = "resp_id"
duration = "duration_sec"

[cleaning]
speeder_ratio = 0.4
straightline_min_items = 5
exclude = ["speeder", "straightline", "duplicate", "attention"]

[[attention_checks]]
variable = "attn"
pass = [4]

[weighting]
max_iter = 200
tol = 1e-7
trim = [0.3, 3.0]

{targets}
[banner]
columns = ["gender", "age_group", "region"]
stubs = ["q1", "q_brand", "channels", "features", "spend", "sat_index",
         "sat_1", "sat_2", "sat_3", "sat_4", "sat_5"]
alpha = 0.05
low_base = 30

[[recodes]]
name = "age_group"
label = "Age group"
source = "age"
bins = [[18, 34, 1], [35, 54, 2], [55, 120, 3]]
values = {_labels(AGE_LABELS)}

[[scales]]
name = "sat_index"
label = "Satisfaction index (mean of 5 items, sat_4 reversed)"
items = ["sat_1", "sat_2", "sat_3", "sat_4", "sat_5"]

[[variables]]
name = "duration_sec"
label = "Completion time (seconds)"
type = "numeric"
min = 0

[[variables]]
name = "gender"
label = "Gender"
type = "single"
values = {_labels(GENDER_LABELS)}

[[variables]]
name = "age"
label = "Age"
type = "numeric"
min = 18
max = 99

[[variables]]
name = "region"
label = "Region"
type = "single"
values = {_labels(REGION_LABELS)}

[[variables]]
name = "q1"
label = "Overall, how satisfied are you with us?"
type = "likert"
values = {_labels(Q1_LABELS | {99: "Don't know"})}
missing = [99]
nets = [{{ label = "Top 2 box", codes = [4, 5] }}, {{ label = "Bottom 2 box", codes = [1, 2] }}]

{sat_vars}
[[variables]]
name = "attn"
label = "To show you are reading, please select Agree"
type = "likert"
values = {sat_labels}

[[variables]]
name = "q_brand"
label = "Which brand do you buy most often?"
type = "single"
values = {_labels(BRAND_LABELS)}

[[variables]]
name = "channels"
label = "How have you contacted us in the past year? (select all)"
type = "multi"
columns = ["ch_1", "ch_2", "ch_3", "ch_4", "ch_5"]
options = [{", ".join(f'"{c}"' for c in CHANNEL_LABELS)}]

[[variables]]
name = "features"
label = "Which features would you use? (select all)"
type = "multi"
column = "features"
delimiter = ";"
values = {_labels(FEATURE_LABELS)}

[[variables]]
name = "spend"
label = "Spend last month (USD)"
type = "numeric"
min = 0
max = 5000

[[variables]]
name = "comment"
label = "Anything else you would like to tell us?"
type = "text"
'''


def themes_toml() -> str:
    lines = ["# Theme dictionary for the open-ended comment. A trailing * matches word starts.", "", "[themes]"]
    for name, kws in THEMES.items():
        lines.append(f'{name} = [{", ".join(chr(34) + k + chr(34) for k in kws)}]')
    return "\n".join(lines) + "\n"


def write_synthetic(out_dir: str | Path, n: int = 1500, seed: int = 1) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    header, rows, truth = generate(n, seed)
    paths = {
        "responses": out / "responses.csv",
        "codebook": out / "codebook.toml",
        "themes": out / "themes.toml",
        "truth": out / "truth.json",
    }
    # The raw export is written as-is (no formula guard): it plays the part of a survey platform download.
    with paths["responses"].open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows([r[h] for h in header] for r in rows)
    paths["codebook"].write_text(codebook_toml(), encoding="utf-8")
    paths["themes"].write_text(themes_toml(), encoding="utf-8")
    paths["truth"].write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return paths
