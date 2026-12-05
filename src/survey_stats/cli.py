"""Command line: generate, run, eval."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from survey_stats import __version__

FORMATS = ("html", "xlsx", "csv", "json")


def _cmd_generate(a: argparse.Namespace) -> int:
    from survey_stats.generate import write_synthetic

    paths = write_synthetic(a.out, n=a.n, seed=a.seed)
    for k, p in paths.items():
        print(f"{k:10s} {p.name}")
    print(f"Synthetic survey written to {Path(a.out).name}/ (seed {a.seed}). All data is invented.")
    return 0


def _cmd_run(a: argparse.Namespace) -> int:
    from survey_stats.codebook import load_codebook, load_themes
    from survey_stats.dataio import read_table
    from survey_stats.export import write_csvs, write_json
    from survey_stats.pipeline import analyze

    cb = load_codebook(a.codebook, a.settings)
    if a.banner:
        cb.banner = [b.strip() for b in a.banner.split(",") if b.strip()]
        cb.validate()
    themes = load_themes(a.themes) if a.themes else None
    _, rows = read_table(a.data)
    sources = {"data": Path(a.data).name, "codebook": Path(a.codebook).name}
    if a.themes:
        sources["themes"] = Path(a.themes).name
    results = analyze(rows, cb, themes, weight=not a.no_weight, sources=sources)
    formats = [f.strip() for f in a.formats.split(",") if f.strip()]
    unknown = set(formats) - set(FORMATS)
    if unknown:
        raise SystemExit(f"unknown formats: {sorted(unknown)}; choose from {FORMATS}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    if "csv" in formats:
        written += write_csvs(results, out)
    if "json" in formats:
        write_json(results, out / "results.json")
        written.append(out / "results.json")
    if "xlsx" in formats:
        from survey_stats.report_xlsx import write_xlsx

        write_xlsx(results, out / "banner_book.xlsx")
        written.append(out / "banner_book.xlsx")
    if "html" in formats:
        from survey_stats.report_html import write_html

        write_html(results, out / "report.html")
        written.append(out / "report.html")
    cs = results["cleaning"]["summary"]
    print(f"rows {cs['rows']}, analysed {cs['included']}, excluded {cs['excluded']} "
          f"({', '.join(f'{k} {v}' for k, v in cs['flags_by_check'].items())})")
    if results["weighting"]:
        w = results["weighting"]
        print(f"raking {'converged' if w['converged'] else 'DID NOT CONVERGE'} in {w['iterations']} iterations; "
              f"deff {w['deff']:.3f}, effective n {w['n_eff']:.0f}")
        if not w["caps_met"]:
            print(f"warning: trim caps {w['trim']} not met; max weight {w['max']:.2f}")
    for s in results["scales"]:
        if s["alpha"] is not None:
            print(f"alpha {s['name']} = {s['alpha']:.3f}")
    print(f"{len(results['tables'])} tables written to {out.name}/: " + ", ".join(p.name for p in written))
    return 0 if not results["weighting"] or results["weighting"]["converged"] else 2


def _cmd_eval(a: argparse.Namespace) -> int:
    from survey_stats.evaluate import run_eval, to_markdown

    ev = run_eval(a.seeds, a.n)
    sys.stdout.write(to_markdown(ev))
    if a.json:
        slim = {k: v for k, v in ev.items() if k != "per_seed"}
        slim["per_seed"] = [{k: v for k, v in r.items() if k != "calls"} for r in ev["per_seed"]]
        Path(a.json).write_text(json.dumps(slim, indent=2), encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="survey-stats", description="Survey cleaning, weighting and banner tables.")
    p.add_argument("--version", action="version", version=f"survey-stats {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="write a synthetic survey with planted problems and known effects")
    g.add_argument("--out", default="synthetic", help="output folder (default: synthetic)")
    g.add_argument("--n", type=int, default=1500, help="unique respondents before duplicates (default 1500)")
    g.add_argument("--seed", type=int, default=1)
    g.set_defaults(func=_cmd_generate)

    r = sub.add_parser("run", help="clean, weight and tabulate a survey export")
    r.add_argument("--data", required=True, help="responses export (.csv or .xlsx), one row per respondent")
    r.add_argument("--codebook", required=True, help="codebook (.toml, or .csv with --settings)")
    r.add_argument("--settings", help="TOML with survey/cleaning/weighting/banner sections (for a CSV codebook)")
    r.add_argument("--themes", help="TOML theme dictionary for open-ended answers")
    r.add_argument("--banner", help="comma-separated banner variables (overrides the codebook)")
    r.add_argument("--out", default="out", help="output folder (default: out)")
    r.add_argument("--formats", default="html,xlsx,csv,json", help="any of html,xlsx,csv,json")
    r.add_argument("--no-weight", action="store_true", help="skip raking even if targets are defined")
    r.set_defaults(func=_cmd_run)

    e = sub.add_parser("eval", help="score cleaning flags and sig letters against planted truth")
    e.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    e.add_argument("--n", type=int, default=1500)
    e.add_argument("--json", help="also write the summary as JSON to this path")
    e.set_defaults(func=_cmd_eval)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
