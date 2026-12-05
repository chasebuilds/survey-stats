"""Repository hygiene: no em dashes, no local user paths, no real-looking emails."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = {".py", ".md", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".html", ".csv", ".json"}
SKIP = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist", "out"}


def _files():
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in TEXT and not (set(p.relative_to(ROOT).parts) & SKIP):
            yield p


def test_no_em_dash():
    dash = chr(0x2014)
    bad = [p.name for p in _files() if dash in p.read_text(encoding="utf-8", errors="ignore")]
    assert not bad


def test_no_local_user_paths():
    pat = re.compile(r"[A-Za-z]:\\?Users\\?|/home/[a-z]|/Users/[A-Za-z]")
    bad = [p.name for p in _files() if pat.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert not bad


def test_only_example_emails():
    pat = re.compile(r"[\w.+-]+@([\w-]+\.)+[a-z]{2,}", re.I)
    for p in _files():
        for m in pat.finditer(p.read_text(encoding="utf-8", errors="ignore")):
            assert m.group(0).lower().endswith("example.com"), (p.name, m.group(0))
