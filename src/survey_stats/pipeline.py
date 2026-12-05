"""End-to-end run: parse, clean, score scales, weight, tabulate, code open text."""

from __future__ import annotations

import datetime as _dt

from survey_stats import __version__
from survey_stats.cleaning import clean
from survey_stats.codebook import Codebook
from survey_stats.crosstab import build_table, make_columns
from survey_stats.opentext import code_themes
from survey_stats.scales import score_scale
from survey_stats.stats import effective_n
from survey_stats.weighting import rake


def default_stubs(cb: Codebook) -> list[str]:
    skip = set(cb.banner) | {a.variable for a in cb.attention} | {cb.id_column, cb.duration_column}
    names = [n for n, v in cb.all_variables().items() if v.type != "text" and n not in skip]
    return names


def analyze(rows: list[dict], cb: Codebook, themes: dict | None = None, weight: bool = True,
            sources: dict | None = None) -> dict:
    """Run the whole pipeline on raw text rows. Returns a JSON-ready results dict plus per-row output."""
    cr = clean(rows, cb)
    variables = cb.all_variables()
    scales = [score_scale(s, cb, cr.records, cr.include) for s in cb.scales]
    idx = [i for i, inc in enumerate(cr.include) if inc]
    records = [cr.records[i] for i in idx]

    weighting = None
    weights = [1.0] * len(records)
    if weight and cb.weighting and records:
        w = cb.weighting
        labels = {v: dict(variables[v].values) for v in w.targets}
        weighting = rake({v: [r.get(v) for r in records] for v in w.targets}, w.targets, max_iter=w.max_iter,
                         tol=w.tol, trim=w.trim, trim_rounds=w.trim_rounds, labels=labels)
        weights = weighting.pop("weights")
        hist = [0] * 12
        top = max(weights)
        for x in weights:
            hist[min(int(x / top * 12), 11)] += 1
        weighting["histogram"] = {"edges": [top * k / 12 for k in range(13)], "counts": hist}

    columns = make_columns(records, variables, cb.banner)
    stubs = cb.stubs if cb.stubs is not None else default_stubs(cb)
    tables = [build_table(s, variables[s], records, weights, columns, cb.alpha, cb.low_base) for s in stubs]

    theme_dict = themes if themes is not None else cb.themes
    text = []
    if theme_dict:
        for name, var in cb.variables.items():
            if var.type == "text":
                res = code_themes([r.get(name) for r in records], weights, theme_dict)
                text.append({"name": name, "label": var.label} | res)

    full_w = [None] * len(rows)
    for k, i in enumerate(idx):
        full_w[i] = weights[k]
    reasons: dict[int, list[str]] = {}
    for f in cr.flags:
        reasons.setdefault(f.row - 1, []).append(f"{f.check}: {f.reason}")
    respondents = [{
        "row": i + 1,
        "id": cr.ids[i],
        "include": cr.include[i],
        "flags": sorted(cr.row_checks[i]),
        "reasons": reasons.get(i, []),
        "weight": full_w[i],
        "scores": {s["name"]: cr.records[i].get(s["name"]) for s in scales},
    } for i in range(len(rows))]

    return {
        "meta": {
            "tool": "survey-stats",
            "version": __version__,
            "title": cb.title,
            "generated": _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%d %H:%M UTC"),
            "sources": sources or {},
            "weighted": weighting is not None,
            "banner": [{"name": b, "label": variables[b].label} for b in cb.banner],
            "alpha": cb.alpha,
            "low_base": cb.low_base,
            "n_analysis": len(records),
            "n_eff": effective_n(weights) if records else 0.0,
        },
        "cleaning": {
            "summary": cr.summary,
            "flags": [vars(f) for f in cr.flags],
            "out_of_range": [vars(f) for f in cr.out_of_range],
        },
        "weighting": weighting,
        "scales": scales,
        "tables": tables,
        "text": text,
        "respondents": respondents,
    }
