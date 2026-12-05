"""Codebook loading (TOML or CSV) and the value parser shared by every module."""

from __future__ import annotations

import csv
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

VAR_TYPES = ("single", "multi", "likert", "numeric", "text")
CLEANING_CHECKS = ("speeder", "straightline", "duplicate", "attention")


def code(value: object) -> int | float | str | None:
    """Parse a raw cell into a code: int when integral, float when numeric, else stripped text."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        f = float(text)
    except ValueError:
        return text
    if f != f or f in (float("inf"), float("-inf")):
        return text
    return int(f) if f.is_integer() else f


@dataclass
class Net:
    label: str
    codes: tuple


@dataclass
class Variable:
    name: str
    type: str
    label: str = ""
    column: str | None = None
    columns: list[str] = field(default_factory=list)
    delimiter: str | None = None
    values: dict = field(default_factory=dict)
    missing: set = field(default_factory=set)
    min: float | None = None
    max: float | None = None
    reverse: bool = False
    grid: str | None = None
    nets: list[Net] = field(default_factory=list)
    selected: tuple = (1,)
    derived: bool = False

    def __post_init__(self) -> None:
        if self.type not in VAR_TYPES:
            raise ValueError(f"variable {self.name!r}: unknown type {self.type!r}, expected one of {VAR_TYPES}")
        self.label = self.label or self.name
        if self.type == "multi":
            if self.columns:
                if not self.values:
                    self.values = {i + 1: c for i, c in enumerate(self.columns)}
                if len(self.values) != len(self.columns):
                    raise ValueError(f"variable {self.name!r}: options must match columns one to one")
            elif not self.delimiter:
                raise ValueError(f"multi variable {self.name!r} needs 'columns' or 'delimiter'")
        if self.type == "likert":
            if not self.values and (self.min is None or self.max is None):
                raise ValueError(f"likert variable {self.name!r} needs 'values' or 'min' and 'max'")
            if not self.values:
                self.values = {i: str(i) for i in range(int(self.min), int(self.max) + 1)}
            numeric = [c for c in self.values if isinstance(c, int | float) and c not in self.missing]
            if self.min is None:
                self.min = min(numeric)
            if self.max is None:
                self.max = max(numeric)
        if self.column is None and not self.columns:
            self.column = self.name

    @property
    def source_columns(self) -> list[str]:
        return list(self.columns) if self.columns else [self.column]

    @property
    def is_categorical(self) -> bool:
        return self.type in ("single", "likert", "multi")


@dataclass
class AttentionCheck:
    variable: str
    passing: tuple
    missing_fails: bool = True


@dataclass
class CleaningConfig:
    speeder_ratio: float = 0.4
    straightline_min_items: int = 4
    exclude: tuple = CLEANING_CHECKS
    check_duplicates: bool = True


@dataclass
class WeightConfig:
    targets: dict
    max_iter: int = 200
    tol: float = 1e-6
    trim: tuple | None = None
    trim_rounds: int = 25


@dataclass
class Scale:
    name: str
    items: list[str]
    label: str = ""
    min_items: int | None = None


@dataclass
class Recode:
    name: str
    source: str
    label: str = ""
    bins: list = field(default_factory=list)
    mapping: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)

    def apply(self, value: object) -> object:
        if value is None:
            return None
        if self.mapping:
            return self.mapping.get(value)
        if isinstance(value, int | float):
            for lo, hi, out in self.bins:
                if lo <= value <= hi:
                    return out
        return None


@dataclass
class Codebook:
    variables: dict[str, Variable]
    title: str = "Survey"
    id_column: str | None = None
    duration_column: str | None = None
    attention: list[AttentionCheck] = field(default_factory=list)
    cleaning: CleaningConfig = field(default_factory=CleaningConfig)
    weighting: WeightConfig | None = None
    banner: list[str] = field(default_factory=list)
    stubs: list[str] | None = None
    scales: list[Scale] = field(default_factory=list)
    recodes: list[Recode] = field(default_factory=list)
    themes: dict[str, list[str]] = field(default_factory=dict)
    alpha: float = 0.05
    low_base: int = 30

    def all_variables(self) -> dict[str, Variable]:
        """Source variables plus derived ones (recodes as single choice, scales as numeric scores)."""
        out = dict(self.variables)
        for r in self.recodes:
            outs = [m for m in r.mapping.values()] or [b[2] for b in r.bins]
            values = r.values or {o: str(o) for o in dict.fromkeys(outs)}
            out[r.name] = Variable(r.name, "single", r.label, values=values, derived=True)
        for s in self.scales:
            out[s.name] = Variable(s.name, "numeric", s.label or s.name, derived=True)
        return out

    def validate(self) -> None:
        names = set(self.variables) | {r.name for r in self.recodes} | {s.name for s in self.scales}
        for r in self.recodes:
            if r.source not in self.variables:
                raise ValueError(f"recode {r.name!r}: source {r.source!r} is not a variable")
        for s in self.scales:
            for item in s.items:
                v = self.variables.get(item)
                if v is None or v.type not in ("likert", "numeric"):
                    raise ValueError(f"scale {s.name!r}: item {item!r} must be a likert or numeric variable")
        for b in self.banner:
            if b not in names:
                raise ValueError(f"banner variable {b!r} is not defined")
            if b in self.variables and self.variables[b].type not in ("single", "likert"):
                raise ValueError(f"banner variable {b!r} must be single choice or likert")
        for a in self.attention:
            if a.variable not in self.variables:
                raise ValueError(f"attention check {a.variable!r} is not a variable")
        for s in self.stubs or []:
            if s not in names:
                raise ValueError(f"stub {s!r} is not defined")
        if self.weighting:
            for v in self.weighting.targets:
                if v not in names:
                    raise ValueError(f"weighting target {v!r} is not defined")
        bad = set(self.cleaning.exclude) - set(CLEANING_CHECKS)
        if bad:
            raise ValueError(f"unknown cleaning checks in exclude: {sorted(bad)}")


def _values(raw: object) -> dict:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return {code(k): str(v) for k, v in raw.items()}
    raise ValueError(f"value labels must be a table, got {type(raw).__name__}")


def _nets(raw: list | None) -> list[Net]:
    return [Net(str(n["label"]), tuple(code(c) for c in n["codes"])) for n in raw or []]


def _variable(d: dict) -> Variable:
    known = {"name", "label", "type", "column", "columns", "options", "delimiter", "values", "missing",
             "min", "max", "reverse", "grid", "nets", "selected"}
    unknown = set(d) - known
    if unknown:
        raise ValueError(f"variable {d.get('name')!r}: unknown keys {sorted(unknown)}")
    columns = list(d.get("columns", []))
    values = _values(d.get("values"))
    if d.get("options"):
        values = {i + 1: str(o) for i, o in enumerate(d["options"])}
    return Variable(
        name=str(d["name"]),
        type=str(d.get("type", "single")),
        label=str(d.get("label", "")),
        column=d.get("column"),
        columns=columns,
        delimiter=d.get("delimiter"),
        values=values,
        missing={code(m) for m in d.get("missing", [])},
        min=d.get("min"),
        max=d.get("max"),
        reverse=bool(d.get("reverse", False)),
        grid=d.get("grid"),
        nets=_nets(d.get("nets")),
        selected=tuple(code(s) for s in d.get("selected", [1])),
    )


def _apply_settings(cb: Codebook, data: dict) -> None:
    survey = data.get("survey", {})
    cb.title = str(survey.get("title", cb.title))
    cb.id_column = survey.get("id", cb.id_column)
    cb.duration_column = survey.get("duration", cb.duration_column)
    if "cleaning" in data:
        c = data["cleaning"]
        cb.cleaning = CleaningConfig(
            speeder_ratio=float(c.get("speeder_ratio", 0.4)),
            straightline_min_items=int(c.get("straightline_min_items", 4)),
            exclude=tuple(c.get("exclude", CLEANING_CHECKS)),
            check_duplicates=bool(c.get("check_duplicates", True)),
        )
    for a in data.get("attention_checks", []):
        cb.attention.append(AttentionCheck(a["variable"], tuple(code(p) for p in a["pass"]),
                                           bool(a.get("missing_fails", True))))
    if "weighting" in data:
        w = data["weighting"]
        targets = {var: {code(k): float(v) for k, v in shares.items()} for var, shares in w.get("targets", {}).items()}
        trim = tuple(float(x) for x in w["trim"]) if w.get("trim") else None
        cb.weighting = WeightConfig(targets, int(w.get("max_iter", 200)), float(w.get("tol", 1e-6)), trim,
                                    int(w.get("trim_rounds", 25)))
    if "banner" in data:
        b = data["banner"]
        cb.banner = list(b.get("columns", []))
        cb.stubs = list(b["stubs"]) if "stubs" in b else None
        cb.alpha = float(b.get("alpha", 0.05))
        cb.low_base = int(b.get("low_base", 30))
    for s in data.get("scales", []):
        cb.scales.append(Scale(s["name"], list(s["items"]), s.get("label", ""), s.get("min_items")))
    for r in data.get("recodes", []):
        mapping = {code(k): code(v) for k, v in r.get("map", {}).items()}
        bins = [(float(lo), float(hi), code(out)) for lo, hi, out in r.get("bins", [])]
        if not mapping and not bins:
            raise ValueError(f"recode {r['name']!r} needs 'map' or 'bins'")
        cb.recodes.append(Recode(r["name"], r["source"], r.get("label", ""), bins, mapping, _values(r.get("values"))))
    for name, spec in data.get("themes", {}).items():
        cb.themes[name] = list(spec["keywords"] if isinstance(spec, dict) else spec)


def _split(cell: str, sep: str = "|") -> list[str]:
    return [p.strip() for p in (cell or "").split(sep) if p.strip()]


def _csv_variable(row: dict) -> Variable:
    def num(key: str) -> float | None:
        v = code(row.get(key))
        return float(v) if isinstance(v, int | float) else None

    values = {}
    for pair in _split(row.get("values", "")):
        k, _, v = pair.partition("=")
        values[code(k)] = v.strip()
    nets = []
    for part in _split(row.get("nets", ""), ";"):
        label, _, codes = part.partition("=")
        nets.append(Net(label.strip(), tuple(code(c) for c in codes.split(",") if c.strip())))
    options = _split(row.get("options", ""))
    columns = _split(row.get("columns", ""))
    if options:
        values = {i + 1: o for i, o in enumerate(options)}
    return Variable(
        name=row["name"].strip(),
        type=(row.get("type") or "single").strip(),
        label=(row.get("label") or "").strip(),
        column=(row.get("column") or "").strip() or None,
        columns=columns,
        delimiter=(row.get("delimiter") or None),
        values=values,
        missing={code(m) for m in _split(row.get("missing", ""))},
        min=num("min"),
        max=num("max"),
        reverse=(row.get("reverse") or "").strip().lower() in ("1", "true", "yes", "y"),
        grid=(row.get("grid") or "").strip() or None,
        nets=nets,
    )


def load_codebook(path: str | Path, settings: str | Path | None = None) -> Codebook:
    """Load a codebook from TOML (full spec) or CSV (variables only, plus an optional settings TOML)."""
    p = Path(path)
    if p.suffix.lower() == ".toml":
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        cb = Codebook({v.name: v for v in map(_variable, data.get("variables", []))})
        _apply_settings(cb, data)
    elif p.suffix.lower() == ".csv":
        with p.open(newline="", encoding="utf-8-sig") as fh:
            cb = Codebook({v.name: v for v in map(_csv_variable, csv.DictReader(fh))})
    else:
        raise ValueError(f"codebook must be .toml or .csv, got {p.name}")
    if settings:
        _apply_settings(cb, tomllib.loads(Path(settings).read_text(encoding="utf-8")))
    cb.validate()
    return cb


def codebook_from_toml_text(text: str) -> Codebook:
    data = tomllib.loads(text)
    cb = Codebook({v.name: v for v in map(_variable, data.get("variables", []))})
    _apply_settings(cb, data)
    cb.validate()
    return cb


def load_themes(path: str | Path) -> dict[str, list[str]]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    themes = data.get("themes", data)
    return {name: list(spec["keywords"] if isinstance(spec, dict) else spec) for name, spec in themes.items()}
