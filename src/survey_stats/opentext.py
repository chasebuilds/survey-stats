"""Open-ended answers: normalization and dictionary theme counts (no machine learning).

A theme is a list of keywords. A keyword matches a whole word; a trailing ``*``
matches any word that starts with it (``deliver*`` catches delivery, delivered);
a keyword with spaces matches that exact phrase. A respondent counts once per
theme however many keywords hit.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

STOPWORDS = frozenset(
    "a an and are as at be but by for from had has have i i'm im is it its it's me my no not of on or so that the "
    "their them they this to too was we were what when with you your very just really been would could will can "
    "do did does dont don't there here than then also all any our us".split()
)
_WORD = re.compile(r"[a-z0-9']+")


def normalize(text: str) -> str:
    """NFKC, casefold, curly quotes to straight, punctuation to spaces, collapse whitespace."""
    t = unicodedata.normalize("NFKC", text).casefold()
    t = t.replace("’", "'").replace("‘", "'")
    t = re.sub(r"[^\w\s']", " ", t)
    return " ".join(t.split())


def _matcher(keyword: str):
    k = normalize(keyword.rstrip("*"))
    if keyword.endswith("*"):
        pat = re.compile(r"\b" + re.escape(k) + r"\w*")
    else:
        pat = re.compile(r"\b" + re.escape(k) + r"\b")
    return pat


def code_themes(texts: list[str | None], weights: list[float], themes: dict[str, list[str]],
                max_quotes: int = 3, quote_len: int = 160) -> dict:
    matchers = {name: [_matcher(k) for k in kws] for name, kws in themes.items()}
    answered = [(t, w) for t, w in zip(texts, weights, strict=True) if t and normalize(t)]
    base_u = len(answered)
    base_w = sum(w for _, w in answered)
    counts = {name: {"u": 0, "w": 0.0, "quotes": []} for name in themes}
    uncoded_u, uncoded_w = 0, 0.0
    words: Counter = Counter()
    for text, w in answered:
        norm = normalize(text)
        words.update(x for x in _WORD.findall(norm) if x not in STOPWORDS and len(x) > 2)
        hit_any = False
        for name, pats in matchers.items():
            if any(p.search(norm) for p in pats):
                hit_any = True
                c = counts[name]
                c["u"] += 1
                c["w"] += w
                q = " ".join(text.split())
                q = q if len(q) <= quote_len else q[: quote_len - 3].rstrip() + "..."
                if len(c["quotes"]) < max_quotes and q.casefold() not in {x.casefold() for x in c["quotes"]}:
                    c["quotes"].append(q)
        if not hit_any:
            uncoded_u += 1
            uncoded_w += w
    out = [{"theme": name, "count_u": c["u"], "count_w": c["w"], "pct": c["w"] / base_w if base_w else None,
            "keywords": themes[name], "quotes": c["quotes"]} for name, c in counts.items()]
    out.sort(key=lambda r: -(r["pct"] or 0))
    return {
        "base_u": base_u,
        "base_w": base_w,
        "themes": out,
        "uncoded_u": uncoded_u,
        "uncoded_pct": uncoded_w / base_w if base_w else None,
        "top_words": words.most_common(15),
    }
