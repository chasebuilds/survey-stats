"""Self-contained HTML report in the frosted-glass style. No external requests: no fonts, scripts or images
are fetched; charts are inline SVG rendered here in Python."""

from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path

CSS = r"""
:root {
  --wall: #cdb9a3; --wall-2: #e9ddcf; --wood: #6b4a33; --wood-2: #8a6447; --floor: #b89a80; --glow: #fff6e6; --leaf: #6f7f52; --sofa-1: #4a3a30; --sofa-2: #2c221c; --paper: #fbf6ee;
  --ink: #2a2019; --ink-2: rgba(42, 32, 25, .66); --ink-3: rgba(42, 32, 25, .40);
  --glass: rgba(255, 250, 244, .20); --glass-edge: rgba(255, 255, 255, .55); --card: rgba(255, 252, 248, .52); --card-hi: rgba(255, 255, 255, .78); --solidcard: rgba(255, 252, 248, .86);
  --shadow: rgba(70, 40, 20, .22);
  --me: #e2583a; --me-2: #b8633f; --good: #1f9a72; --good-bg: rgba(31, 154, 114, .14); --bad: #c8452c; --bad-bg: rgba(226, 88, 58, .14); --warn: #a8670f; --warn-bg: rgba(200, 130, 20, .15);
  --solid: #2a2019; --solid-fg: #fbf5ee; --orb-hi: #fff; --orb-lo: #3f6532;
  --f-ui: "Onest", "Segoe UI", system-ui, -apple-system, sans-serif; --f-num: "Geist Mono", ui-monospace, "Cascadia Mono", "SFMono-Regular", Consolas, monospace;
  --r-lg: 28px; --r-md: 18px; --r-pill: 999px;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --wall: #2a1f19; --wall-2: #3b2c22; --wood: #1d140e; --wood-2: #33241a; --floor: #241a14; --glow: #ffb867; --leaf: #2f3a24; --paper: #4a3a2e;
  --ink: #f6ece2; --ink-2: rgba(246, 236, 226, .70); --ink-3: rgba(246, 236, 226, .42);
  --glass: rgba(34, 24, 18, .32); --glass-edge: rgba(255, 255, 255, .14); --card: rgba(48, 36, 28, .55); --card-hi: rgba(70, 54, 42, .75); --solidcard: rgba(40, 30, 23, .90);
  --shadow: rgba(0, 0, 0, .45); --me: #ff7a55; --me-2: #e0a070; --good: #4fd1a1; --good-bg: rgba(79, 209, 161, .14); --bad: #ff8a6a; --bad-bg: rgba(255, 122, 85, .16); --warn: #f0b45a; --warn-bg: rgba(240, 180, 90, .15);
  --solid: #f6ece2; --solid-fg: #2a2019; color-scheme: dark } }
:root[data-theme="dark"] {
  --wall: #2a1f19; --wall-2: #3b2c22; --wood: #1d140e; --wood-2: #33241a; --floor: #241a14; --glow: #ffb867; --leaf: #2f3a24; --paper: #4a3a2e;
  --ink: #f6ece2; --ink-2: rgba(246, 236, 226, .70); --ink-3: rgba(246, 236, 226, .42);
  --glass: rgba(34, 24, 18, .32); --glass-edge: rgba(255, 255, 255, .14); --card: rgba(48, 36, 28, .55); --card-hi: rgba(70, 54, 42, .75); --solidcard: rgba(40, 30, 23, .90);
  --shadow: rgba(0, 0, 0, .45); --me: #ff7a55; --me-2: #e0a070; --good: #4fd1a1; --good-bg: rgba(79, 209, 161, .14); --bad: #ff8a6a; --bad-bg: rgba(255, 122, 85, .16); --warn: #f0b45a; --warn-bg: rgba(240, 180, 90, .15);
  --solid: #f6ece2; --solid-fg: #2a2019; color-scheme: dark }

* { box-sizing: border-box }
html, body { min-height: 100%; margin: 0 }
body { background: var(--wall); color: var(--ink); font-family: var(--f-ui); font-size: 14px; line-height: 1.5; -webkit-font-smoothing: antialiased }
.num { font-family: var(--f-num); font-variant-numeric: tabular-nums; letter-spacing: -.02em }

.room { position: fixed; inset: 0; z-index: 0; overflow: hidden;
  background: radial-gradient(60% 50% at 78% 18%, var(--glow), transparent 70%), linear-gradient(180deg, var(--wall-2) 0%, var(--wall) 62%, var(--floor) 62.2%, var(--floor) 100%) }
.room i { position: absolute; display: block }
.room .panel { left: 0; top: 0; width: 13%; height: 70%; background: repeating-linear-gradient(90deg, var(--wood) 0 18px, var(--wood-2) 18px 22px) }
.room .shelf { right: 6%; top: 8%; width: 30%; height: 46%; border-radius: 6px; background: linear-gradient(180deg, var(--wood-2), var(--wood)); box-shadow: inset 0 -14px 0 rgba(0,0,0,.18) }
.room .window { right: 9%; top: 11%; width: 24%; height: 34%; border-radius: 4px; background: linear-gradient(160deg, var(--glow), var(--wall-2)); opacity: .9 }
.room .sofa { left: -4%; bottom: 8%; width: 34%; height: 22%; border-radius: 40px 40px 12px 12px; background: linear-gradient(180deg, var(--sofa-1), var(--sofa-2)) }
.room .lamp { left: 26%; top: 18%; width: 160px; height: 160px; border-radius: 50%; background: radial-gradient(circle, var(--glow) 0%, transparent 65%) }
.room .plant { right: 2%; bottom: 14%; width: 120px; height: 240px; border-radius: 60px 60px 20px 20px; background: radial-gradient(ellipse at 50% 30%, var(--leaf), transparent 70%) }
.room .table { left: 40%; bottom: 4%; width: 26%; height: 9%; border-radius: 50%; background: radial-gradient(ellipse, var(--wood-2), var(--wood) 70%, transparent 72%) }
/* Subject object: a clipboard with a tick-box questionnaire pinned to the wall */
.room .form { left: 16%; top: 10%; width: 150px; height: 200px; border-radius: 6px; border: 9px solid var(--wood-2); transform: rotate(-4deg);
  background: radial-gradient(circle at 18px 34px, var(--me) 0 5px, transparent 6px), radial-gradient(circle at 18px 74px, var(--wood) 0 5px, transparent 6px),
    radial-gradient(circle at 18px 114px, var(--me) 0 5px, transparent 6px), radial-gradient(circle at 18px 154px, var(--wood) 0 5px, transparent 6px),
    repeating-linear-gradient(180deg, transparent 0 30px, rgba(0,0,0,.16) 30px 32px, transparent 32px 40px), var(--paper);
  background-size: auto, auto, auto, auto, 100% 100%, auto; box-shadow: 0 10px 24px -10px var(--shadow) }

.glass { background: var(--glass); -webkit-backdrop-filter: blur(26px) saturate(150%); backdrop-filter: blur(26px) saturate(150%);
  border: 1px solid var(--glass-edge); box-shadow: inset 0 1px 0 var(--glass-edge), 0 24px 60px -20px var(--shadow) }
.card { background: var(--card); border: 1px solid var(--glass-edge); border-radius: var(--r-md); box-shadow: inset 0 1px 0 var(--glass-edge);
  transition: transform .25s cubic-bezier(.2,.8,.2,1), background .25s }
.card.lift:hover { transform: translateY(-4px); background: var(--card-hi) }
.card.solid-read { background: var(--solidcard) }

.app { position: relative; z-index: 1; max-width: 1240px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px;
  padding-block: 18px 110px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)) }
.bar { display: flex; align-items: center; gap: 12px; padding: 7px 8px; border-radius: var(--r-pill) }
.who { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 13px; white-space: nowrap }
.who b { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: var(--solid); color: var(--solid-fg); font-size: 11px; letter-spacing: .04em }
.mid { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; max-width: 460px; margin: 0 auto; padding: 7px 14px; border-radius: var(--r-pill); background: var(--card); font-size: 13px; color: var(--ink-2); overflow: hidden; white-space: nowrap; text-overflow: ellipsis }
.mid .orb { flex: none; width: 14px; height: 14px; border-radius: 50%; background: radial-gradient(circle at 35% 35%, var(--orb-hi), var(--me) 55%, var(--orb-lo)) }
.chip { font-size: 12px; padding: 6px 12px; border-radius: var(--r-pill); background: var(--card); white-space: nowrap; color: var(--ink-2); border: 0; font-family: inherit }
button.chip { cursor: pointer; color: var(--ink) }
a.chip { text-decoration: none; color: var(--ink) }
a.chip:hover { background: var(--card-hi) }
.stage { border-radius: var(--r-lg); padding: clamp(18px, 3vw, 30px); min-height: 60vh }
.head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; margin-bottom: 20px }
h1 { margin: 0; font-size: clamp(24px, 3.4vw, 32px); font-weight: 600; letter-spacing: -.025em; text-wrap: balance }
.sub { margin: 4px 0 0; color: var(--ink-2); max-width: 70ch }
.tag { font-family: var(--f-num); font-size: 11px; padding: 7px 12px; border-radius: var(--r-pill); background: var(--solid); color: var(--solid-fg); white-space: nowrap }
.view { display: none; flex-direction: column; gap: 14px }
.view.on { display: flex; animation: unfrost .45s cubic-bezier(.2,.8,.2,1) both }
.nojs .view { display: flex; margin-bottom: 40px }
@keyframes unfrost { from { filter: blur(14px); opacity: .25; transform: scale(.985) } to { filter: none; opacity: 1; transform: none } }
.tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px }
.tile { padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; min-width: 0 }
.tile .lbl { font-size: 12px; color: var(--ink-2); display: flex; align-items: center; gap: 6px }
.tile .big { font-size: 30px; font-weight: 500 }
.tile .big small { font-size: 16px; opacity: .55 }
.tile.solid { background: var(--solid); color: var(--solid-fg); border-color: transparent }
.tile.solid .lbl, .tile.solid .note { color: inherit; opacity: .78 }
.note { font-size: 12px; color: var(--ink-2) }
.pill { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: var(--r-pill); width: fit-content; white-space: nowrap }
.pill.good { background: var(--good-bg); color: var(--good) }
.pill.bad { background: var(--bad-bg); color: var(--bad) }
.pill.warn { background: var(--warn-bg); color: var(--warn) }
.pill.flat { background: var(--card); color: var(--ink-2) }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 14px }
.panel-card { padding: 18px 20px; min-width: 0 }
.panel-card h2 { margin: 0 0 8px; font-size: 15px; font-weight: 600; display: flex; align-items: center; gap: 6px; flex-wrap: wrap }
.panel-card h3 { margin: 14px 0 6px; font-size: 13px; font-weight: 600 }
.panel-card p { margin: 0 0 10px; max-width: 78ch }
.panel-card p:last-child { margin-bottom: 0 }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--ink-2); flex-wrap: wrap; margin: 4px 0 8px }
.legend span { display: inline-flex; align-items: center; gap: 6px }
.legend .sw { width: 14px; height: 8px; border-radius: 3px; background: var(--c) }
.legend .tk { width: 3px; height: 12px; border-radius: 1px; background: var(--ink) }
table { width: 100%; border-collapse: collapse; font-size: 13px }
th { text-align: left; font-weight: 500; color: var(--ink-2); font-size: 12px; padding: 4px 8px 8px; white-space: nowrap; vertical-align: bottom }
td { padding: 7px 8px; border-top: 1px solid var(--glass-edge); vertical-align: top }
tbody tr:hover td { background: var(--card) }
td.n, th.n { text-align: right; white-space: nowrap }
th.grp { text-align: center; border-bottom: 2px solid var(--ink-3) }
th.lt { text-align: right; font-family: var(--f-num); color: var(--me) }
tr.base td { color: var(--ink-2); font-size: 12px }
tr.net td { font-weight: 600 }
td.low, th.low { background: var(--warn-bg) }
sup.sig { font-family: var(--f-num); font-size: 10.5px; font-weight: 700; color: var(--me); margin-left: 3px; vertical-align: 1px }
.se { display: block; font-size: 11px; color: var(--ink-3) }
.scroll { overflow-x: auto }
.scroll table { min-width: 520px }
.chips { display: flex; flex-wrap: wrap; gap: 6px }
.steps { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 8px; max-width: 80ch }
pre { margin: 0; font: 12px/1.55 var(--f-num); overflow-x: auto; white-space: pre; background: var(--card); padding: 12px 14px; border-radius: 12px }
code { font-family: var(--f-num); font-size: 12.5px }
.hint { font-size: 11.5px; color: var(--ink-3); margin-top: 10px }
blockquote { margin: 6px 0; padding: 6px 12px; border-left: 3px solid var(--me); background: var(--card); border-radius: 0 10px 10px 0; font-size: 13px }
svg.chart { width: 100%; height: auto; display: block; overflow: visible }
svg .sl { fill: var(--ink); font: 14px var(--f-ui) }
svg .sv { fill: var(--ink-2); font: 13px var(--f-num) }
svg .ax { fill: var(--ink-2); font: 12px var(--f-num) }
.panel-card a { color: var(--ink); text-decoration-color: var(--ink-3); text-underline-offset: 3px }
.panel-card a:hover { color: var(--me) }
svg .grid { stroke: var(--ink-3); stroke-opacity: .35; stroke-width: 1 }
svg .track { fill: var(--ink-3); fill-opacity: .15 }
svg .b-me { fill: var(--me) } svg .b-good { fill: var(--good) } svg .b-warn { fill: var(--warn) } svg .b-ink { fill: var(--ink) } svg .b-me2 { fill: var(--me-2) }
svg .tick { fill: var(--ink) }
svg .hollow { fill: none; stroke: var(--ink-2); stroke-width: 2 }
svg rect.hit:hover, svg g.row:hover rect.bar { filter: brightness(1.12) }
[data-tip] { cursor: help }
.i { flex: none; display: inline-grid; place-items: center; width: 15px; height: 15px; border-radius: 50%; font-size: 10px; font-weight: 700; line-height: 1;
  border: 1px solid currentColor; opacity: .7; font-family: var(--f-ui) }
.i:hover, .i:focus-visible { opacity: 1 }
.tip { position: fixed; z-index: 30; left: 0; top: 0; max-width: min(320px, calc(100vw - 24px)); padding: 11px 13px; border-radius: 14px;
  background: var(--solid); color: var(--solid-fg); font-size: 12.5px; line-height: 1.5; box-shadow: 0 14px 34px -10px var(--shadow);
  pointer-events: none; opacity: 0; transform: translateY(4px); transition: opacity .15s, transform .15s }
.tip.on { opacity: 1; transform: none }
.tip .t { display: block; font-weight: 600; margin-bottom: 3px }
.dock { position: fixed; z-index: 5; left: 50%; transform: translateX(-50%); bottom: calc(16px + env(safe-area-inset-bottom, 0px));
  display: flex; gap: 4px; padding: 6px; border-radius: var(--r-pill); max-width: calc(100vw - 24px); overflow-x: auto }
.dock a { font-size: 13px; font-weight: 500; color: var(--ink-2); text-decoration: none; padding: 9px 15px; border-radius: var(--r-pill); transition: background .2s, color .2s; white-space: nowrap }
.dock a:hover { color: var(--ink) }
.dock a[aria-current="page"] { background: var(--card-hi); color: var(--ink); box-shadow: 0 4px 14px -6px var(--shadow) }
a:focus-visible, button:focus-visible, [tabindex]:focus-visible { outline: 2px solid var(--me); outline-offset: 2px }
@media (prefers-reduced-motion: reduce) { .view.on { animation: none } .card, .tip { transition: none } }
@media (max-width: 860px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)) } .bar .chip.src { display: none } .room .form { display: none } }
@media (max-width: 520px) { .who span { display: none } .tile .big { font-size: 24px } .dock a { padding: 9px 10px; font-size: 12.5px } }
"""

JS = r"""
document.documentElement.classList.remove("nojs");
const tip = document.getElementById("tip");
const TIPS = JSON.parse(document.getElementById("tips").textContent);
const VIEWS = [...document.querySelectorAll(".view")].map(v => v.id.replace("v-", ""));
function show(name) {
  if (!VIEWS.includes(name)) name = VIEWS[0];
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("on", v.id === "v-" + name));
  document.querySelectorAll(".dock a").forEach(a => a.getAttribute("href") === "#" + name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  hideTip();
}
function route() {
  const h = location.hash.slice(1);
  const target = h && document.getElementById(h);
  if (target && !target.classList.contains("view")) { show(target.closest(".view").id.slice(2)); target.scrollIntoView(); }
  else { show(h); scrollTo({top: 0}); }
}
addEventListener("hashchange", route);
try { const t = new URLSearchParams(location.search).get("theme"); if (t === "dark" || t === "light") document.documentElement.dataset.theme = t } catch (_) {}
document.getElementById("theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = dark ? "light" : "dark";
});
let tipFor = null;
function showTip(el) {
  const html = TIPS[el.dataset.tip];
  if (!html) return hideTip();
  tipFor = el; tip.innerHTML = html; tip.classList.add("on");
  const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect(), pad = 12;
  let left = Math.max(pad, Math.min(r.left + r.width / 2 - t.width / 2, innerWidth - t.width - pad));
  let top = r.top - t.height - 10;
  if (top < pad) top = Math.min(r.bottom + 10, innerHeight - t.height - pad);
  tip.style.left = left + "px"; tip.style.top = Math.max(pad, top) + "px";
}
function hideTip() { tipFor = null; tip.classList.remove("on") }
document.addEventListener("pointerover", e => { if (e.pointerType !== "mouse") return; const el = e.target.closest("[data-tip]"); if (el && el !== tipFor) showTip(el); else if (!el && tipFor) hideTip(); });
document.addEventListener("click", e => { const el = e.target.closest("[data-tip]"); if (el) { el === tipFor && e.pointerType !== "mouse" ? hideTip() : showTip(el) } else hideTip(); });
document.addEventListener("focusin", e => { const el = e.target.closest("[data-tip]"); if (el && e.target === el) showTip(el) });
document.addEventListener("focusout", hideTip);
document.addEventListener("keydown", e => { if (e.key === "Escape") hideTip() });
addEventListener("scroll", hideTip, {passive: true});
route();
"""

TIPS = {
    "base": "<span class='t'>Bases</span>Unweighted: people who answered. Weighted: sum of their weights. "
            "Effective: (sum w)<sup>2</sup> / sum w<sup>2</sup>, the sample size the weighted estimate is worth. "
            "Tests use the effective base.",
    "sig": "<span class='t'>Significance letters</span>A letter in a cell means this column is higher than the "
           "lettered column in the same banner group, by a two-sided z test at the stated alpha. Many tests are run "
           "per table, so some letters will be chance hits.",
    "deff": "<span class='t'>Design effect (Kish)</span>n / effective n. 1.20 means weighting costs about 20% of "
            "the sample's precision.",
    "alpha": "<span class='t'>Cronbach's alpha</span>How consistently the items of a scale move together. Above "
             "0.8 is good for a short attitude scale. Computed after reverse coding.",
    "chi": "<span class='t'>Chi-square test</span>Tests whether the whole answer distribution differs across the "
           "banner columns. Weighted counts are rescaled to the effective sample size before the test.",
    "excl": "<span class='t'>Excluded rows</span>Rows with a flag listed in the exclude rule. They stay in "
            "respondents.csv with their reasons; they are only left out of the tables.",
    "low": "<span class='t'>Low base</span>Columns with fewer respondents than the low-base threshold are shaded "
           "and not tested.",
    "margins": "<span class='t'>Margins</span>Hollow ring: raw sample share. Dark tick: population target. "
               "Bar: weighted share after raking.",
    "ess": "<span class='t'>Effective sample size</span>The number of unweighted interviews that would give the "
           "same precision as this weighted sample.",
    "itr": "<span class='t'>Corrected item-total correlation</span>Each item against the sum of the other items. "
           "Low or negative values point to an item that measures something else, or one that needs reversing.",
}


def _e(x: object) -> str:
    return escape("" if x is None else str(x), quote=True)


def _pct(x: float | None, nd: int = 0) -> str:
    return "" if x is None else f"{x * 100:.{nd}f}%"


_REV = ' <span class="pill warn">reversed</span>'


def _verdict(p: float, alpha: float) -> str:
    return '<span class="pill good">differs</span>' if p < alpha else '<span class="pill flat">no evidence</span>'


def _f3(x: float | None) -> str:
    return "" if x is None else f"{x:.3f}"


def _info(key: str) -> str:
    return f'<span class="i" data-tip="{key}" tabindex="0" aria-label="What does this mean?">?</span>'


def nice_max(v: float) -> float:
    """Round up to 1, 2, 2.5 or 5 times a power of ten so axis ticks land on round numbers."""
    if v <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * mag + 1e-12:
            return m * mag
    return 10 * mag


def hbar(items: list[tuple[str, float, str]], vmax: float | None = None, cls: str = "b-me",
         fmt=_pct, label_w: int = 200, ticks: list[float] | None = None) -> str:
    """Horizontal bar chart as inline SVG. items: (label, value, tooltip)."""
    if not items:
        return ""
    vmax = vmax or nice_max(max((v for _, v, _ in items), default=1.0))
    width, row = 640, 30
    plot = width - label_w - 70
    h = row * len(items) + 22
    if ticks is None:
        lead = round(vmax / 10 ** math.floor(math.log10(vmax)), 6)
        steps = 5 if lead in (2.5, 5) else 4
        ticks = [vmax * k / steps for k in range(steps + 1)]
    parts = [f'<svg class="chart" viewBox="0 0 {width} {h}" role="img">']
    for t in ticks:
        x = label_w + plot * t / vmax
        parts.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{h - 18}"/>'
                     f'<text class="ax" x="{x:.1f}" y="{h - 4}" text-anchor="middle">{_e(fmt(t))}</text>')
    for i, (lab, val, tipt) in enumerate(items):
        y = i * row
        w = max(0.0, plot * (val or 0) / vmax)
        short = lab if len(lab) <= 30 else lab[:28] + "..."
        parts.append(
            f'<g class="row"><title>{_e(tipt)}</title>'
            f'<text class="sl" x="{label_w - 8}" y="{y + 18}" text-anchor="end">{_e(short)}</text>'
            f'<rect class="track" x="{label_w}" y="{y + 9}" width="{plot}" height="10" rx="5"/>'
            f'<rect class="bar {cls}" x="{label_w}" y="{y + 7}" width="{w:.1f}" height="14" rx="4"/>'
            f'<text class="sv" x="{label_w + w + 6:.1f}" y="{y + 18}">{_e(fmt(val))}</text></g>')
    parts.append("</svg>")
    return "".join(parts)


def margin_chart(margins: list[dict]) -> str:
    width, row, label_w = 640, 28, 210
    plot = width - label_w - 30
    vmax = nice_max(max(max(m["target"], m["sample"], m["weighted"]) for m in margins))
    h = row * len(margins) + 22
    parts = [f'<svg class="chart" viewBox="0 0 {width} {h}" role="img">']
    lead = round(vmax / 10 ** math.floor(math.log10(vmax)), 6)
    steps = 5 if lead in (2.5, 5) else 4
    for k in range(steps + 1):
        t = vmax * k / steps
        x = label_w + plot * t / vmax
        parts.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{h - 18}"/>'
                     f'<text class="ax" x="{x:.1f}" y="{h - 4}" text-anchor="middle">{_pct(t)}</text>')
    for i, m in enumerate(margins):
        y = i * row
        bw = plot * m["weighted"] / vmax
        tx = label_w + plot * m["target"] / vmax
        sx = label_w + plot * m["sample"] / vmax
        tipt = (f"{m['variable']} = {m['label']}: sample {_pct(m['sample'], 1)}, target {_pct(m['target'], 1)}, "
                f"weighted {_pct(m['weighted'], 1)}")
        parts.append(
            f'<g class="row"><title>{_e(tipt)}</title>'
            f'<text class="sl" x="{label_w - 8}" y="{y + 17}" text-anchor="end">{_e(m["variable"])}: {_e(m["label"])}</text>'
            f'<rect class="bar b-me2" x="{label_w}" y="{y + 8}" width="{bw:.1f}" height="11" rx="4" opacity=".85"/>'
            f'<rect class="tick" x="{tx - 1.5:.1f}" y="{y + 3}" width="3" height="21" rx="1"/>'
            f'<circle class="hollow" cx="{sx:.1f}" cy="{y + 13.5}" r="5"/></g>')
    parts.append("</svg>")
    return "".join(parts)


def histogram(hist: dict) -> str:
    counts, edges = hist["counts"], hist["edges"]
    width, height, pad = 640, 180, 28
    n = len(counts)
    top = max(counts) or 1
    bw = (width - 2 * pad) / n
    parts = [f'<svg class="chart" viewBox="0 0 {width} {height + 24}" role="img">']
    for i, c in enumerate(counts):
        h = (height - 10) * c / top
        x = pad + i * bw
        tipt = f"weights {edges[i]:.2f} to {edges[i + 1]:.2f}: {c} respondents"
        parts.append(f'<g class="row"><title>{_e(tipt)}</title><rect class="bar b-me" x="{x + 2:.1f}" '
                     f'y="{height - h:.1f}" width="{bw - 4:.1f}" height="{h:.1f}" rx="3"/></g>')
    for i in range(0, n + 1, 2):
        x = pad + i * bw
        parts.append(f'<text class="ax" x="{x:.1f}" y="{height + 16}" text-anchor="middle">{edges[i]:.2f}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _tile(label: str, big: str, note: str = "", tip: str = "", solid: bool = False, pill: str = "") -> str:
    info = _info(tip) if tip else ""
    return (f'<div class="card lift tile{" solid" if solid else ""}"><span class="lbl">{_e(label)} {info}</span>'
            f'<span class="big num">{big}</span>{pill}{f"<span class=note>{_e(note)}</span>" if note else ""}</div>')


def _banner_table(t: dict) -> str:
    cols = t["columns"]
    groups: list[tuple[str, int]] = []
    for c in cols[1:]:
        if groups and groups[-1][0] == c["banner_label"]:
            groups[-1] = (groups[-1][0], groups[-1][1] + 1)
        else:
            groups.append((c["banner_label"], 1))
    low = ["low" if c["low_base"] else "" for c in cols]
    h1 = '<tr><th></th><th></th>' + "".join(f'<th class="grp" colspan="{n}">{_e(g)}</th>' for g, n in groups) + "</tr>"
    h2 = "<tr><th></th>" + "".join(f'<th class="n {lw}">{_e(c["label"])}</th>' for c, lw in zip(cols, low, strict=True)) + "</tr>"
    h3 = "<tr><th></th>" + "".join(f'<th class="lt">{_e(c["letter"])}</th>' for c in cols) + "</tr>"
    body = []
    for key, lab, fmt in (("base_u", "Base (unweighted)", "{:.0f}"), ("base_w", "Base (weighted)", "{:.1f}"),
                          ("base_eff", "Base (effective)", "{:.1f}")):
        body.append(f'<tr class="base"><td>{lab}</td>' + "".join(
            f'<td class="n num {lw}">{fmt.format(c[key])}{"*" if c["low_base"] and key == "base_u" else ""}</td>'
            for c, lw in zip(cols, low, strict=True)) + "</tr>")
    for r in t["rows"]:
        tds = []
        for cell, lw in zip(r["cells"], low, strict=True):
            sig = f'<sup class="sig">{_e(cell["sig"])}</sup>' if cell["sig"] else ""
            if r["kind"] == "mean":
                val = "" if cell["mean"] is None else f'{cell["mean"]:.2f}'
                se = "" if cell["se"] is None else f'<span class="se">se {cell["se"]:.3f}</span>'
                tds.append(f'<td class="n num {lw}">{val}{sig}{se}</td>')
            else:
                tds.append(f'<td class="n num {lw}">{_pct(cell["pct"])}{sig}</td>')
        cls = "net" if r["kind"] in ("net", "mean") else ""
        body.append(f'<tr class="{cls}"><td>{_e(r["label"])}</td>{"".join(tds)}</tr>')
    return (f'<div class="scroll"><table><thead>{h1}{h2}{h3}</thead><tbody>{"".join(body)}</tbody></table></div>')


def _stub_chart(t: dict) -> str:
    total = 0
    cat = [r for r in t["rows"] if r["kind"] in ("category", "net")]
    if cat:
        items = [(r["label"], r["cells"][total]["pct"] or 0,
                  f'{r["label"]}: {_pct(r["cells"][total]["pct"], 1)} of {t["columns"][total]["base_u"]} answering')
                 for r in cat]
        return hbar(items, vmax=1.0, ticks=[0, .25, .5, .75, 1.0])
    mean_row = next((r for r in t["rows"] if r["kind"] == "mean"), None)
    if not mean_row:
        return ""
    items = [(f'{c["label"]}' + (f' ({c["letter"]})' if c["letter"] else ""), cell["mean"] or 0,
              f'{c["label"]}: mean {cell["mean"]:.2f}' + (f', se {cell["se"]:.3f}' if cell["se"] else ""))
             for c, cell in zip(t["columns"], mean_row["cells"], strict=True) if cell["mean"] is not None]
    return hbar(items, vmax=max(v for _, v, _ in items) * 1.15, cls="b-me2", fmt=lambda v: f"{v:,.1f}")


def build_html(results: dict) -> str:
    meta = results["meta"]
    cs = results["cleaning"]["summary"]
    w = results["weighting"]
    tables = results["tables"]
    views: list[tuple[str, str, str]] = []

    # Overview
    sig_tests = [(t, c) for t in tables for c in t["chi2"] if c["p"] is not None]
    sig_tests.sort(key=lambda tc: tc[1]["p"])
    chi_rows = "".join(
        f'<tr><td><a href="#t-{_e(t["name"])}">{_e(t["label"])}</a></td><td>{_e(c["banner"])}</td>'
        f'<td class="n num">{c["stat"]:.1f}</td><td class="n num">{c["df"]}</td><td class="n num">{c["p"]:.4f}</td>'
        f'<td>{_verdict(c["p"], meta["alpha"])}</td></tr>'
        for t, c in sig_tests)
    alpha_tile = ""
    if results["scales"] and results["scales"][0]["alpha"] is not None:
        s = results["scales"][0]
        good = s["alpha"] >= 0.8
        alpha_tile = _tile("Scale reliability", f'{s["alpha"]:.2f}', s["label"], "alpha",
                           pill=f'<span class="pill {"good" if good else "warn"}">Cronbach alpha</span>')
    ess_tile = _tile("Effective sample", f'{meta["n_eff"]:,.0f}', "", "ess",
                     pill=(f'<span class="pill flat">design effect {w["deff"]:.2f}</span>' if w else
                           '<span class="pill flat">unweighted</span>'))
    weight_step = f"Raked weights to population margins (design effect {w['deff']:.2f})." if w else "Left the data unweighted."
    steps = "".join(f"<li>{x}</li>" for x in (
        f"Parsed {cs['rows']:,} rows against the codebook; {cs['out_of_range_values']} values outside it were set to missing.",
        f"Flagged speeders, straightliners, duplicates and attention failures; excluded {cs['excluded']:,} rows and kept every one in respondents.csv.",
        weight_step,
        f"Built {len(tables)} banner tables with column letters at alpha {meta['alpha']} and a chi-square test per banner."))
    flag_items = [(k, v, f"{v} rows flagged as {k}") for k, v in cs["flags_by_check"].items()]
    overview = f"""<div class="head"><div><h1>{_e(meta["title"])}</h1>
<p class="sub">{cs["rows"]:,} rows read, {cs["excluded"]:,} excluded by cleaning rules, {cs["included"]:,} analysed{", raked to population margins" if w else ""}. Banner: {_e(", ".join(b["label"] for b in meta["banner"]))}.</p></div><span class="tag">{_e(meta["generated"])}</span></div>
<div class="tiles">
{_tile("Rows analysed", f'{cs["included"]:,}<small>/{cs["rows"]:,}</small>', "kept after cleaning", "excl", solid=True)}
{_tile("Rows excluded", f'{cs["excluded"]:,}', f'{cs["out_of_range_values"]} out-of-range values set to missing', "excl", pill='<span class="pill warn">never deleted</span>')}
{ess_tile}
{alpha_tile or _tile("Tables", str(len(tables)), "stub questions", "")}
</div>
<div class="grid2">
<section class="card panel-card"><h2>Flags by check {_info("excl")}</h2>{hbar(flag_items, fmt=lambda v: f"{v:.0f}", cls="b-warn", label_w=120)}<p class="hint">A row can carry several flags. Details in the Cleaning view.</p></section>
<section class="card panel-card"><h2>What this run did</h2><ol class="steps">{steps}</ol></section>
</div>
<section class="card panel-card solid-read"><h2>Which tables differ across the banner? {_info("chi")}</h2><div class="scroll"><table><thead><tr><th>Question</th><th>Banner</th><th class="n">Chi-square</th><th class="n">df</th><th class="n">p</th><th></th></tr></thead><tbody>{chi_rows}</tbody></table></div><p class="hint">Sorted by p-value. With this many tests a few small p-values are expected by chance; see Method.</p></section>"""
    views.append(("overview", "Overview", overview))

    # Cleaning
    log = sorted(results["cleaning"]["flags"] + results["cleaning"]["out_of_range"], key=lambda f: (f["row"], f["check"]))
    shown = log[:250]
    log_rows = "".join(f'<tr><td class="n num">{f["row"]}</td><td class="num">{_e(f["respondent"])}</td>'
                       f'<td><span class="pill {"flat" if f["check"] == "out_of_range" else "warn"}">{_e(f["check"])}</span></td>'
                       f'<td>{_e(f["reason"])}</td></tr>' for f in shown)
    more = f'<p class="hint">Showing {len(shown)} of {len(log)} entries. The full log is in cleaning_log.csv.</p>' if len(log) > len(shown) else ""
    funnel = [("Rows in file", cs["rows"], ""), ("Flagged (any check)", cs["flagged_rows"], ""),
              ("Excluded", cs["excluded"], ""), ("Analysed", cs["included"], "")]
    cleaning = f"""<div class="head"><div><h1>Cleaning</h1><p class="sub">Every check writes a flag with a reason. Rows are never deleted: excluded rows stay in respondents.csv, and only the checks in the exclude rule ({_e(", ".join(cs["exclude_rule"]))}) remove a row from the tables.</p></div></div>
<div class="tiles">
{"".join(_tile(k.capitalize(), str(v), {"speeder": f"under {cs['speeder_ratio']:.2f}x the median time", "straightline": f"same answer on a grid of {cs['straightline_min_items']}+ items", "duplicate": "repeated id or identical answers", "attention": "failed an attention item"}[k]) for k, v in cs["flags_by_check"].items())}
</div>
<div class="grid2">
<section class="card panel-card"><h2>From file to analysis base</h2>{hbar([(a, b, f"{a}: {b}") for a, b, _ in funnel], fmt=lambda v: f"{v:,.0f}", cls="b-me2", label_w=150)}</section>
<section class="card panel-card"><h2>Rules used</h2><ol class="steps"><li><b>Speeder</b>: completion time below {cs["speeder_ratio"]:.2f} times the median.</li><li><b>Straightliner</b>: one identical answer across every answered item of a grid, with at least {cs["straightline_min_items"]} answered.</li><li><b>Duplicate</b>: a respondent id seen earlier, or answers identical to an earlier row on every column except id and time. The first copy is kept.</li><li><b>Attention</b>: an attention item answered with anything but the instructed code.</li><li><b>Out of range</b>: a value outside the codebook is set to missing and logged; the row stays.</li></ol></section>
</div>
<section class="card panel-card solid-read"><h2>Cleaning log</h2><div class="scroll"><table><thead><tr><th class="n">Row</th><th>Respondent</th><th>Check</th><th>Reason</th></tr></thead><tbody>{log_rows}</tbody></table></div>{more}</section>"""
    views.append(("cleaning", "Cleaning", cleaning))

    # Weighting
    if w:
        conv = '<span class="pill good">converged</span>' if w["converged"] else '<span class="pill bad">did not converge</span>'
        if not w["trim"]:
            trim = "no trimming"
        elif not w["caps_met"]:
            trim = (f'trim caps [{w["trim"][0]}, {w["trim"][1]}] x mean could not all be met after {w["trim_rounds"]} '
                    f'rounds (margins take priority; max weight {w["max"]:.2f})')
        elif w["trim_rounds"]:
            trim = f'trimmed to [{w["trim"][0]}, {w["trim"][1]}] x mean, re-raked in {w["trim_rounds"]} rounds'
        else:
            trim = f'trim caps [{w["trim"][0]}, {w["trim"][1]}] x mean were never reached'
        weighting = f"""<div class="head"><div><h1>Weighting</h1><p class="sub">Raking (iterative proportional fitting) to population margins on {_e(", ".join(dict.fromkeys(m["variable"] for m in w["margins"])))}; {trim}. Weights are scaled to a mean of 1.</p></div><span class="tag">max error {w["max_abs_error"]:.1e}</span></div>
<div class="tiles">
{_tile("Raking", str(w["iterations"]), "iterations", pill=conv, solid=True)}
{_tile("Design effect", f'{w["deff"]:.3f}', "Kish: n / effective n", "deff")}
{_tile("Effective sample", f'{w["n_eff"]:,.0f}<small>/{w["n"]:,}</small>', f'efficiency {_pct(w["efficiency"])}', "ess")}
{_tile("Weight range", f'{w["min"]:.2f}<small> to </small>{w["max"]:.2f}', f'5th to 95th percentile {w["p05"]:.2f} to {w["p95"]:.2f}')}
</div>
<div class="grid2">
<section class="card panel-card"><h2>Sample vs target vs weighted {_info("margins")}</h2><div class="legend"><span><i class="sw" style="--c:var(--me-2)"></i>Weighted</span><span><i class="tk"></i>Target</span><span>&#9675; Sample</span></div>{margin_chart(w["margins"])}</section>
<section class="card panel-card"><h2>Weight distribution</h2>{histogram(w["histogram"])}<p class="hint">Long right tails mean a few respondents stand in for many people; trimming caps them.</p></section>
</div>"""
        views.append(("weighting", "Weighting", weighting))

    # Tables
    jump = "".join(f'<a class="chip" href="#t-{_e(t["name"])}">{_e(t["name"])}</a>' for t in tables)
    cards = []
    for t in tables:
        chi = []
        for c in t["chi2"]:
            if c["stat"] is None:
                chi.append(f'<li>{_e(c["banner"])}: {_e(c["note"])}</li>')
            else:
                verdict = _verdict(c["p"], t["alpha"])
                note = f' <span class="note">({_e(c["note"])})</span>' if c["note"] else ""
                chi.append(f'<li>{_e(c["banner"])}: chi-square {c["stat"]:.2f}, df {c["df"]}, p <span class="num">{c["p"]:.4f}</span> {verdict}{note}</li>')
        warn = "".join(f'<li>{_e(x)}</li>' for x in t["warnings"])
        multi = '<p class="note">Multi-select: percentages are of respondents who answered, so they can add to more than 100%.</p>' if t["type"] == "multi" else ""
        cards.append(f"""<section class="card panel-card solid-read" id="t-{_e(t["name"])}"><h2>{_e(t["label"])} <span class="pill flat">{_e(t["name"])}, {_e(t["type"])}</span> {_info("sig")}</h2>{multi}
<div class="grid2"><div>{_stub_chart(t)}</div><div><h3>Chi-square by banner {_info("chi")}</h3><ul class="steps">{"".join(chi)}</ul>{f'<h3>Warnings {_info("low")}</h3><ul class="steps">{warn}</ul>' if warn else ""}</div></div>
{_banner_table(t)}</section>""")
    tables_view = f"""<div class="head"><div><h1>Banner tables</h1><p class="sub">Columns are banner groups, rows are answers. Percentages are weighted column percentages. A letter marks a column significantly higher than the lettered column in the same group (alpha {meta["alpha"]}, effective bases). {_info("base")}</p></div></div>
<div class="chips">{jump}</div>{"".join(cards)}"""
    views.append(("tables", "Tables", tables_view))

    # Scales
    if results["scales"]:
        blocks = []
        for s in results["scales"]:
            rows = "".join(
                f'<tr><td>{_e(i["item"])}{_REV if i["item"] in s["reversed"] else ""}</td>'
                f'<td class="n num">{i["mean"]:.2f}</td><td class="n num">{i["sd"]:.2f}</td>'
                f'<td class="n num">{_f3(i["item_total_r"])}</td><td class="n num">{_f3(i["alpha_if_deleted"])}</td></tr>'
                for i in s["item_stats"])
            rev = ""
            if s["alpha_without_reversal"] is not None:
                rev = (f'<p>Without reverse coding {_e(", ".join(s["reversed"]))}, alpha would be '
                       f'<b class="num">{s["alpha_without_reversal"]:.3f}</b>. Reverse coding uses x\' = min + max - x.</p>')
            bars = hbar([(i["item"], max(i["item_total_r"] or 0, 0), f'{i["item"]}: r = {_f3(i["item_total_r"])}')
                         for i in s["item_stats"]], vmax=1.0, cls="b-good", fmt=lambda v: f"{v:.2f}", label_w=90,
                        ticks=[0, .25, .5, .75, 1.0])
            alpha_txt = "n/a" if s["alpha"] is None else f'{s["alpha"]:.3f}'
            blocks.append(f"""<div class="tiles">{_tile("Cronbach alpha", alpha_txt, s["label"], "alpha", solid=True)}{_tile("Complete cases", f'{s["n_complete"]:,}', "used for reliability")}{_tile("Items", str(len(s["items"])), f'{len(s["reversed"])} reverse coded')}</div>
<div class="grid2"><section class="card panel-card"><h2>Corrected item-total correlation {_info("itr")}</h2>{bars}</section>
<section class="card panel-card solid-read"><h2>Item statistics</h2>{rev}<div class="scroll"><table><thead><tr><th>Item</th><th class="n">Mean</th><th class="n">SD</th><th class="n">Item-total r</th><th class="n">Alpha if deleted</th></tr></thead><tbody>{rows}</tbody></table></div></section></div>""")
        views.append(("scales", "Scales", '<div class="head"><div><h1>Scales and reliability</h1><p class="sub">Scale scores are the mean of the items after reverse coding. Reliability uses complete cases among analysed rows (unweighted).</p></div></div>' + "".join(blocks)))

    # Open text
    if results["text"]:
        blocks = []
        for tx in results["text"]:
            items = [(th["theme"], th["pct"] or 0, f'{th["theme"]}: {th["count_u"]} respondents, {_pct(th["pct"], 1)}')
                     for th in tx["themes"]] + [("(no theme)", tx["uncoded_pct"] or 0, "answers no keyword matched")]
            quotes = "".join(
                f'<h3>{_e(th["theme"])} <span class="note">keywords: {_e(", ".join(th["keywords"]))}</span></h3>'
                + "".join(f"<blockquote>{_e(q)}</blockquote>" for q in th["quotes"]) for th in tx["themes"] if th["quotes"])
            words = ", ".join(f"{_e(wd)} ({c})" for wd, c in tx["top_words"])
            blocks.append(f"""<section class="card panel-card"><h2>{_e(tx["label"])} <span class="pill flat">{tx["base_u"]:,} answered</span></h2>
<div class="grid2"><div>{hbar(items, cls="b-me")}<p class="hint">Weighted percent of respondents who wrote an answer. One answer can hit several themes.</p><p class="note">Most frequent words: {words}</p></div>
<div class="card panel-card solid-read">{quotes}</div></div></section>""")
        views.append(("text", "Open text", '<div class="head"><div><h1>Open-ended answers</h1><p class="sub">Answers are normalized (case, punctuation, Unicode) and matched against a keyword dictionary. No model is involved; read the quotes before trusting a theme count.</p></div></div>' + "".join(blocks)))

    # Method
    method = """<div class="head"><div><h1>Method and limits</h1><p class="sub">Formulas used in this report.</p></div></div>
<div class="grid2">
<section class="card panel-card solid-read"><h2>Formulas</h2>
<pre>Effective base       n_eff = (sum w)^2 / sum w^2
Design effect        deff  = n / n_eff
Column % test        p = (p1 n1 + p2 n2) / (n1 + n2)
                     z = (p1 - p2) / sqrt(p (1 - p) (1/n1 + 1/n2))
                     n1, n2 = effective bases of the two columns
Mean                 m = sum w x / sum w
                     s^2 = [sum w (x - m)^2 / sum w] n_eff / (n_eff - 1)
                     se = s / sqrt(n_eff)
Mean test            z = (m1 - m2) / sqrt(se1^2 + se2^2)
Chi-square           Pearson on weighted counts rescaled to n_eff
Cronbach alpha       k/(k-1) (1 - sum var_i / var_total)
Reverse coding       x' = min + max - x</pre></section>
<section class="card panel-card"><h2>Read the letters with care</h2><ol class="steps">
<li>Every pair of columns in every row is tested at the same alpha with no correction. A table with 10 rows and 4 region columns runs 60 tests, so about 3 letters can appear by chance even when nothing differs.</li>
<li>Treat a letter as a lead, not a finding. Look for letters that repeat across related rows and agree with the chi-square test for the table.</li>
<li>The z tests treat weights as fixed and use the Kish effective base, a first-order design adjustment. They ignore clustering and stratification.</li>
<li>Chi-square rescaling by n_eff is a simple design correction; it is not a full Rao-Scott test.</li>
<li>Low-base columns are shaded and excluded from testing.</li>
</ol></section></div>"""
    views.append(("method", "Method", method))

    src = ", ".join(f"{k}: {v}" for k, v in meta["sources"].items()) or "in-memory data"
    dock = "".join(f'<a href="#{k}">{_e(label)}</a>' for k, label, _ in views)
    stage = "".join(f'<div class="view" id="v-{k}">{body}</div>' for k, _, body in views)
    tips = json.dumps(TIPS).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en" class="nojs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Survey Banner Report</title><style>{CSS}</style></head>
<body>
<div class="room" aria-hidden="true"><i class="panel"></i><i class="shelf"></i><i class="window"></i><i class="lamp"></i><i class="form"></i><i class="sofa"></i><i class="plant"></i><i class="table"></i></div>
<div class="app">
<header class="bar glass"><div class="who"><b>SS</b><span>survey-stats {_e(meta["version"])}</span></div>
<div class="mid"><span class="orb" aria-hidden="true"></span>{_e(meta["title"])}: cleaning, weighting, banner tables</div>
<span class="chip src">{_e(src)}</span><button class="chip" id="theme" type="button" aria-label="Switch light or dark">Theme</button></header>
<main class="stage glass">{stage}</main></div>
<nav class="dock glass" aria-label="Views">{dock}</nav>
<div class="tip" id="tip" role="tooltip"></div>
<script type="application/json" id="tips">{tips}</script>
<script>{JS}</script>
</body></html>
"""


def write_html(results: dict, path: Path) -> None:
    path.write_text(build_html(results), encoding="utf-8")
