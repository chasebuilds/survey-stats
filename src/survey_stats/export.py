"""CSV and JSON writers. Every CSV goes through the formula-injection guard in dataio."""

from __future__ import annotations

import json
import math
from pathlib import Path

from survey_stats.dataio import write_csv


def _clean(obj: object) -> object:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple | set | frozenset):
        items = sorted(obj, key=str) if isinstance(obj, set | frozenset) else obj
        return [_clean(v) for v in items]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def write_json(results: dict, path: Path) -> None:
    path.write_text(json.dumps(_clean(results), indent=2, allow_nan=False), encoding="utf-8")


def _r(x: float | None, nd: int = 6) -> float | None:
    return None if x is None else round(x, nd)


def table_rows(results: dict) -> list[list]:
    out = []
    for t in results["tables"]:
        for row in t["rows"]:
            for col, cell in zip(t["columns"], row["cells"], strict=True):
                out.append([
                    t["name"], t["label"], row["label"], row["kind"], col["banner"] or "Total", col["label"],
                    col["letter"], col["base_u"], _r(col["base_w"], 3), _r(col["base_eff"], 3), col["low_base"],
                    cell.get("count_u"), _r(cell.get("count_w"), 3), _r(cell.get("pct")), _r(cell.get("mean")),
                    _r(cell.get("se")), cell["sig"],
                ])
    return out


TABLE_HEADER = ["stub", "stub_label", "row", "row_kind", "banner", "column", "letter", "base_unweighted",
                "base_weighted", "base_effective", "low_base", "count_unweighted", "count_weighted", "pct", "mean",
                "se", "sig_higher_than"]


def write_csvs(results: dict, out: Path) -> list[Path]:
    paths = []

    p = out / "banner_tables.csv"
    write_csv(p, TABLE_HEADER, table_rows(results))
    paths.append(p)

    p = out / "chi_square.csv"
    write_csv(p, ["stub", "banner", "chi2", "df", "p", "n_eff", "note"],
              [[t["name"], c["banner"], _r(c["stat"]), c["df"], _r(c["p"], 8), _r(c.get("n_eff"), 3), c["note"]]
               for t in results["tables"] for c in t["chi2"]])
    paths.append(p)

    p = out / "cleaning_log.csv"
    log = results["cleaning"]["flags"] + results["cleaning"]["out_of_range"]
    log.sort(key=lambda f: (f["row"], f["check"]))
    write_csv(p, ["row", "respondent", "check", "reason"], [[f["row"], f["respondent"], f["check"], f["reason"]]
                                                           for f in log])
    paths.append(p)

    p = out / "respondents.csv"
    score_names = [s["name"] for s in results["scales"]]
    write_csv(p, ["row", "respondent", "include", "flags", "reasons", "weight", *score_names],
              [[r["row"], r["id"], r["include"], ";".join(r["flags"]), " | ".join(r["reasons"]), _r(r["weight"]),
                *[_r(r["scores"].get(s)) for s in score_names]] for r in results["respondents"]])
    paths.append(p)

    if results["weighting"]:
        p = out / "weighting_margins.csv"
        write_csv(p, ["variable", "code", "label", "target", "sample", "weighted"],
                  [[m["variable"], m["code"], m["label"], _r(m["target"]), _r(m["sample"]), _r(m["weighted"])]
                   for m in results["weighting"]["margins"]])
        paths.append(p)

    if results["scales"]:
        p = out / "scales.csv"
        write_csv(p, ["scale", "item", "mean", "sd", "item_total_r", "alpha_if_deleted", "scale_alpha"],
                  [[s["name"], i["item"], _r(i["mean"]), _r(i["sd"]), _r(i["item_total_r"]),
                    _r(i["alpha_if_deleted"]), _r(s["alpha"])] for s in results["scales"] for i in s["item_stats"]])
        paths.append(p)

    if results["text"]:
        p = out / "text_themes.csv"
        write_csv(p, ["variable", "theme", "count_unweighted", "count_weighted", "pct", "example_quotes"],
                  [[t["name"], th["theme"], th["count_u"], _r(th["count_w"], 3), _r(th["pct"]),
                    " | ".join(th["quotes"])] for t in results["text"] for th in t["themes"]])
        paths.append(p)
    return paths
