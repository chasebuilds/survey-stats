"""Banner tables: weighted percentages, bases, column significance letters, means and chi-square.

Significance letters. Columns inside one banner variable are disjoint groups. For
a row and two columns i and j with weighted proportions p_i, p_j and Kish
effective bases n_i, n_j (n = (sum w)^2 / sum w^2 within the column base), the
pooled two-proportion z test is

    p = (p_i n_i + p_j n_j) / (n_i + n_j)
    z = (p_i - p_j) / sqrt(p (1 - p) (1 / n_i + 1 / n_j))

and when the two-sided p-value is below alpha the letter of the lower column is
written into the cell of the higher one. Means use z = (m_i - m_j) / sqrt(se_i^2 +
se_j^2). Columns whose unweighted base is below ``low_base`` are flagged and left
out of testing. Every pair is tested at alpha with no multiplicity correction.
"""

from __future__ import annotations

from survey_stats.codebook import Variable
from survey_stats.stats import effective_n, mean_diff_z, pearson_chi2, two_prop_z, weighted_mean_se


def letter(i: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    out = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        out = chr(65 + r) + out
    return out


def make_columns(records: list[dict], variables: dict[str, Variable], banner: list[str]) -> list[dict]:
    cols = [{"label": "Total", "banner": None, "banner_label": "", "code": None, "letter": "",
             "members": list(range(len(records)))}]
    k = 0
    for b in banner:
        var = variables[b]
        for c, lab in var.values.items():
            if c in var.missing:
                continue
            cols.append({"label": lab, "banner": b, "banner_label": var.label, "code": c, "letter": letter(k),
                         "members": [i for i, r in enumerate(records) if r.get(b) == c]})
            k += 1
    return cols


def _indicator(var: Variable, codes: tuple):
    if var.type == "multi":
        return lambda v: bool(v & set(codes))
    return lambda v: v in codes


def build_table(name: str, var: Variable, records: list[dict], weights: list[float], columns: list[dict],
                alpha: float = 0.05, low_base: int = 30) -> dict:
    valid = [records[i].get(name) is not None for i in range(len(records))]
    col_out, bases = [], []
    for col in columns:
        idx = [i for i in col["members"] if valid[i]]
        ws = [weights[i] for i in idx]
        base = {"idx": idx, "u": len(idx), "w": sum(ws), "eff": effective_n(ws) if ws else 0.0}
        base["low"] = base["u"] < low_base
        bases.append(base)
        col_out.append({k: col[k] for k in ("label", "banner", "banner_label", "code", "letter")}
                       | {"base_u": base["u"], "base_w": base["w"], "base_eff": base["eff"], "low_base": base["low"]})

    groups: dict[str, list[int]] = {}
    for j, col in enumerate(columns):
        if col["banner"] is not None and not bases[j]["low"] and bases[j]["eff"] > 0:
            groups.setdefault(col["banner"], []).append(j)

    rows = []
    if var.is_categorical:
        specs = [(lab, "category", (c,)) for c, lab in var.values.items() if c not in var.missing]
        specs += [(n.label, "net", n.codes) for n in var.nets]
        for lab, kind, codes in specs:
            hit = _indicator(var, codes)
            cells = []
            for b in bases:
                cu = sum(1 for i in b["idx"] if hit(records[i][name]))
                cw = sum(weights[i] for i in b["idx"] if hit(records[i][name]))
                cells.append({"count_u": cu, "count_w": cw, "pct": cw / b["w"] if b["w"] else None, "sig": ""})
            for members in groups.values():
                for a in members:
                    for c in members:
                        if a == c or cells[a]["pct"] is None or cells[c]["pct"] is None:
                            continue
                        z, p = two_prop_z(cells[a]["pct"], bases[a]["eff"], cells[c]["pct"], bases[c]["eff"])
                        if p < alpha and z > 0:
                            cells[a]["sig"] += columns[c]["letter"]
            rows.append({"label": lab, "kind": kind, "codes": list(codes), "cells": cells})

    if var.type in ("likert", "numeric"):
        cells = []
        for b in bases:
            vals = [records[i][name] for i in b["idx"] if isinstance(records[i][name], int | float)]
            ws = [weights[i] for i in b["idx"] if isinstance(records[i][name], int | float)]
            m, se = weighted_mean_se(vals, ws)
            cells.append({"mean": m, "se": se, "n": len(vals), "sig": ""})
        for members in groups.values():
            for a in members:
                for c in members:
                    if a == c or cells[a]["se"] is None or cells[c]["se"] is None:
                        continue
                    z, p = mean_diff_z(cells[a]["mean"], cells[a]["se"], cells[c]["mean"], cells[c]["se"])
                    if p < alpha and z > 0:
                        cells[a]["sig"] += columns[c]["letter"]
        rows.append({"label": "Mean", "kind": "mean", "codes": [], "cells": cells})

    chi2 = []
    if var.type in ("single", "likert"):
        codes = [c for c in var.values if c not in var.missing]
        for banner, members in _all_groups(columns).items():
            table = [[0.0] * len(members) for _ in codes]
            ws_all = []
            for jj, j in enumerate(members):
                for i in bases[j]["idx"]:
                    v = records[i][name]
                    if v in codes:
                        table[codes.index(v)][jj] += weights[i]
                        ws_all.append(weights[i])
            n_eff = effective_n(ws_all) if ws_all else 0.0
            total = sum(ws_all)
            scaled = [[x * n_eff / total for x in r] for r in table] if total else table
            res = pearson_chi2(scaled)
            note = ""
            if res["share_expected_lt5"] and res["share_expected_lt5"] > 0.2:
                note = "over 20% of expected counts are below 5; treat the p-value as rough"
            chi2.append({"banner": banner, "n_eff": n_eff} | res | {"note": note})
    elif var.type == "multi":
        chi2 = [{"banner": b, "stat": None, "df": 0, "p": None, "n_eff": None,
                 "note": "not computed: multi-select rows overlap, so the table is not a contingency table"}
                for b in _all_groups(columns)]

    warnings = [f"low base: {c['label']} ({c['banner_label'] or 'Total'}) n={c['base_u']} < {low_base}; "
                "not sig tested" for c in col_out if c["low_base"]]
    return {"name": name, "label": var.label, "type": var.type, "columns": col_out, "rows": rows,
            "chi2": chi2, "warnings": warnings, "alpha": alpha, "low_base": low_base}


def _all_groups(columns: list[dict]) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {}
    for j, col in enumerate(columns):
        if col["banner"] is not None:
            groups.setdefault(col["banner"], []).append(j)
    return groups
