"""The Nirmaan One look (after reference.html): CSS plus small HTML building blocks.

Every value that goes into HTML passes through esc().
"""
from __future__ import annotations

import html
from typing import Iterable

import streamlit as st

NAVY, SLATE, TEAL, MINT = "#131B2B", "#2F4A63", "#5B91A3", "#CFEAE0"

CSS = """
<style>
:root{--navy:#131B2B;--slate:#2F4A63;--teal:#5B91A3;--mint:#CFEAE0;--green:#2F4A63;--green-2:#5B91A3;--dark:#131B2B;
      --light:#f4f7f8;--border:#e1e8ec;--muted:#6b7a86;--ink:#1c2638;--amber:#a45c12;--red:#b42318}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes pop{0%{opacity:0;transform:scale(.85)}70%{transform:scale(1.04)}100%{opacity:1;transform:none}}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(91,145,163,.6)}70%{box-shadow:0 0 0 8px rgba(91,145,163,0)}100%{box-shadow:0 0 0 0 rgba(91,145,163,0)}}
@keyframes grow{from{width:0}}
@keyframes sheen{from{background-position:-200% 0}to{background-position:200% 0}}

/* page */
.block-container{padding-top:1.6rem;padding-bottom:3rem;max-width:1320px}
h1,h2,h3{letter-spacing:-.01em}
[class*="st-key-panel_"]{background:#fff!important;border:1px solid var(--border)!important;border-radius:12px!important;
  padding:16px 18px!important;box-shadow:0 1px 2px rgba(19,27,43,.04);transition:box-shadow .2s, transform .2s;
  animation:rise .45s ease both}
[class*="st-key-panel_"]:hover{box-shadow:0 10px 28px rgba(19,27,43,.08)}

/* sidebar: dark green, brand block, nav sections like the reference */
[data-testid="stSidebarHeader"]{padding-top:1.2rem}
[data-testid="stSidebarHeader"] img[data-testid="stSidebarLogo"],[data-testid="stLogo"]{height:44px!important;max-height:44px!important}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#131B2B 0%,#172238 60%,#1b2a40 100%)}
[data-testid="stSidebarNav"] [data-testid="stNavSectionHeader"]{font-size:10px;letter-spacing:1.5px;color:#8fb0bf!important;
  text-transform:uppercase;margin-top:12px}
[data-testid="stSidebarNavLink"]{border-radius:8px;margin:1px 0;transition:background .15s}
[data-testid="stSidebarNavLink"]:hover{background:#22324a}
[data-testid="stSidebarNavLink"][aria-current="page"]{background:#2F4A63;box-shadow:inset 3px 0 0 #CFEAE0}
[data-testid="stSidebarNavLink"] span{color:#cfdbe3!important}
[data-testid="stSidebarNavLink"][aria-current="page"] span{color:#fff!important;font-weight:600}
.n1-brand{display:flex;gap:12px;align-items:center;margin:4px 0 6px}
.n1-logo{width:42px;height:42px;border-radius:12px;background:linear-gradient(135deg,#CFEAE0,#9fd0cf);color:var(--navy);display:grid;place-items:center;
  font-size:24px;font-weight:900;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.n1-brand strong{font-size:19px;letter-spacing:1px;color:#fff}
.n1-brand small{display:block;font-size:9px;letter-spacing:2px;color:#9fc4cf;margin-top:3px}
.n1-user{padding-top:4px;margin-top:0;font-size:12px;color:#e6f1ea}
.n1-user span{color:#9fc4cf;font-size:10px}

/* header */
.n1-top{display:flex;align-items:flex-end;justify-content:space-between;gap:15px;margin:0 0 18px;animation:rise .35s ease both}
.n1-crumb{font-size:12px;color:var(--muted)}
.n1-top h1{font-size:26px;margin:6px 0 2px;padding:0;color:var(--ink)}
.n1-top p.n1-sub,.n1-sub{font-size:14px!important;color:var(--muted);margin:0;max-width:760px;line-height:1.45}
.n1-status{display:flex;gap:8px;align-items:center;font-size:11px;color:var(--muted);white-space:nowrap}
.n1-dot{width:8px;height:8px;border-radius:50%;background:var(--green-2);display:inline-block;animation:pulse 2s infinite}
.n1-chip{border:1px solid #d8e2e7;background:#fff;border-radius:20px;padding:4px 10px}

/* metric cards */
.n1-metrics{display:grid;grid-template-columns:repeat(var(--cols,4),1fr);gap:13px;margin:0 0 16px}
.n1-card{background:#fff;border:1px solid var(--border);border-radius:12px;padding:16px 17px;position:relative;overflow:hidden;
  animation:rise .45s ease both;transition:transform .2s, box-shadow .2s}
.n1-card:hover{transform:translateY(-3px);box-shadow:0 10px 26px rgba(19,27,43,.10)}
.n1-card:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--accent,var(--teal))}
.n1-card .lab{font-size:12px;color:var(--muted);display:flex;justify-content:space-between;gap:6px}
.n1-card .val{font-size:29px;font-weight:750;margin:9px 0 4px;color:var(--ink);animation:pop .6s cubic-bezier(.2,.8,.2,1) both}
.n1-card .note{font-size:12px;color:var(--muted)}
.n1-card .note.up{color:#2f7d6b} .n1-card .note.warn{color:var(--amber)}
.n1-card .ico{font-size:16px;opacity:.7}

/* hero banner */
.n1-hero{border-radius:14px;padding:20px 24px;margin:0 0 16px;color:#fff;position:relative;overflow:hidden;
  background:linear-gradient(120deg,#131B2B 0%,#2F4A63 55%,#5B91A3 100%);animation:rise .4s ease both}
.n1-hero:after{content:"";position:absolute;inset:0;background:linear-gradient(110deg,transparent 30%,rgba(255,255,255,.12) 50%,transparent 70%);
  background-size:200% 100%;animation:sheen 6s linear infinite}
.n1-hero b{font-size:18px} .n1-hero p{margin:6px 0 0;font-size:13px;color:#CFEAE0;max-width:900px}

/* bars, pills, panels */
.n1-barrow{margin:14px 0}
.n1-barhead{display:flex;justify-content:space-between;font-size:12.5px}
.n1-bar{height:9px;background:#e8eff2;border-radius:9px;overflow:hidden;margin-top:7px}
.n1-bar span{display:block;height:100%;border-radius:9px;animation:grow 1s cubic-bezier(.2,.8,.2,1) both}
.n1-pill{display:inline-block;padding:3px 9px;border-radius:20px;font-size:12px;font-weight:700;white-space:nowrap}
.n1-pill.active{background:#CFEAE0;color:#1f4a3f}.n1-pill.review{background:#fff1df;color:#a45c12}
.n1-pill.done{background:#edf1f4;color:#5d6b77}.n1-pill.bad{background:#fdecea;color:#b42318}
.n1-pill.info{background:#e3eef3;color:#2F4A63}
.n1-chipp{display:inline-block;padding:3px 10px;margin:0 6px 4px 0;border-radius:999px;font-size:12.5px;font-weight:600}
.n1-h3{font-size:14.5px;font-weight:700;margin:0 0 2px;color:var(--ink)}
.n1-small{font-size:12.5px;color:var(--muted);line-height:1.45}
.n1-list p{font-size:12.5px;margin:10px 0}
.n1-list b{color:var(--ink)}

/* stage stepper + timeline */
.n1-steps{display:grid;grid-template-columns:repeat(var(--n,4),1fr);gap:8px;margin:14px 0 6px;text-align:center;position:relative}
.n1-step .c{margin:auto;width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-weight:700;
  background:#e8eff2;color:#7d8a95;position:relative;z-index:1;transition:transform .2s}
.n1-step.on .c{background:var(--slate);color:#fff;box-shadow:0 0 0 4px #CFEAE0}
.n1-step b{display:block;font-size:12.5px;margin-top:6px;color:var(--ink)}
.n1-step span{font-size:12px;color:var(--muted)}
.n1-steps:before{content:"";position:absolute;top:19px;left:12.5%;right:12.5%;height:3px;border-radius:3px;background:linear-gradient(90deg,var(--line-from,#CFEAE0),var(--line-to,#e8eff2));z-index:0}
.n1-step.on .c{background:var(--pc,var(--slate))}
.n1-step.now .c{background:#fff;color:var(--pc,var(--slate));border:3px solid var(--pc,var(--slate));
  box-shadow:0 0 0 5px #CFEAE0;font-size:15px}
.n1-tl{border-left:2px solid #CFEAE0;margin:12px 0 0 9px;padding-left:22px}
.n1-ev{position:relative;padding-bottom:16px;animation:rise .4s ease both}
.n1-ev:before{content:"";position:absolute;left:-29px;top:3px;width:12px;height:12px;border-radius:50%;
  background:var(--c,#5B91A3);border:2px solid #fff;box-shadow:0 0 0 1px var(--c,#5B91A3)}
.n1-ev b{font-size:12.5px;color:var(--ink)} .n1-ev .d{font-size:11px;color:var(--muted);margin-left:6px}
.n1-ev p{margin:2px 0 0;font-size:12px;color:#4a5866}

/* info tiles (360 profile) */
.n1-tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0}
.n1-tile{background:var(--light);padding:11px 12px;border-radius:9px}
.n1-tile div{font-size:11px;color:var(--muted)} .n1-tile b{font-size:13px;color:var(--ink)}
.n1-kicker{font-size:11px;color:var(--teal);font-weight:700;letter-spacing:.8px}

/* tables and widgets */
[data-testid="stDataFrame"]{border-radius:10px;overflow:hidden}
.stButton button[kind="primary"],.stDownloadButton button[kind="primary"],.stFormSubmitButton button[kind="primary"]{
  font-weight:700;box-shadow:0 2px 8px rgba(47,74,99,.28);transition:transform .15s}
.stButton button:hover{transform:translateY(-1px)}
[data-testid="stExpander"] details{background:#fff;border-radius:10px}
@media(max-width:900px){.n1-metrics{grid-template-columns:repeat(2,1fr)}.n1-tiles{grid-template-columns:repeat(2,1fr)}}
/* headings inside the page stay below the page title */
.block-container [data-testid="stHeadingWithActionElements"] h2,
.block-container [data-testid="stHeadingWithActionElements"] h3,
.block-container [data-testid="stHeadingWithActionElements"] h4{font-size:16.5px!important;font-weight:700!important;
  padding:2px 0 4px!important;color:var(--ink)}
[data-testid="stCaptionContainer"]{font-size:12.5px!important}
.n1-name{font-size:24px;font-weight:750;color:var(--ink);margin:4px 0 6px;letter-spacing:-.01em}
/* equal-height panels in a row */
[data-testid="stHorizontalBlock"]{align-items:stretch}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]{height:100%}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-panel_"]){flex:1 1 auto}
[data-testid="stColumn"] [data-testid="stLayoutWrapper"] > [class*="st-key-panel_"]{height:100%}
/* alerts in the brand palette */
[data-testid="stAlertContainer"]{border-radius:10px!important;border-left:4px solid var(--slate)!important}
[data-testid="stAlertContentInfo"]{color:#1c2638!important}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]){background:#e3eef3!important;border-left-color:#2F4A63!important}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]){background:#e6f4ee!important;border-left-color:#2f7d6b!important}
[data-testid="stAlertContentSuccess"]{color:#1f4a3f!important}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]){background:#fff1df!important;border-left-color:#a45c12!important}
[data-testid="stAlertContentWarning"]{color:#7a430d!important}
/* next-step card */
.n1-next{display:flex;gap:14px;align-items:flex-start;background:linear-gradient(90deg,#eef6f8,#fff);border:1px solid var(--border);
  border-left:4px solid var(--teal);border-radius:12px;padding:14px 16px;margin:0 0 14px;animation:rise .4s ease both}
.n1-next .k{font-size:11px;font-weight:700;letter-spacing:1px;color:var(--teal)}
.n1-next b{font-size:15px;color:var(--ink)} .n1-next p{margin:4px 0 6px;font-size:13px;color:#3d4b58}
/* success tiles */
.n1-ok{background:#e6f4ee;border-radius:10px;padding:12px 14px;font-size:13px;color:#1f4a3f;font-weight:600}
.n1-bad{background:#fff1df;border-radius:10px;padding:12px 14px;font-size:13px;color:#7a430d;font-weight:600}
</style>
"""


def esc(v) -> str:
    return html.escape("" if v is None else str(v))


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def brand() -> str:
    return ('<div class="n1-brand"><div class="n1-logo">N</div><div><strong>NIRMAAN</strong>'
            '<small>ONE PLATFORM</small></div></div>')


def header(title: str, subtitle: str = "", as_of: str | None = None) -> None:
    right = '<span class="n1-dot"></span>&nbsp;System online'
    if as_of:
        right += f'<span class="n1-chip">Data as of {esc(as_of)}</span><span class="n1-chip">Synthetic data</span>'
    st.markdown(
        f'<div class="n1-top"><div><div class="n1-crumb">Nirmaan Organization / {esc(title)}</div>'
        f'<h1>{esc(title)}</h1><p class="n1-sub">{esc(subtitle)}</p></div>'
        f'<div class="n1-status">{right}</div></div>', unsafe_allow_html=True)


def hero(title: str, text: str) -> None:
    st.markdown(f'<div class="n1-hero"><b>{esc(title)}</b><p>{esc(text)}</p></div>', unsafe_allow_html=True)


def metric_cards(cards: Iterable[dict], cols: int | None = None) -> None:
    """cards: dicts with label, value, and optional note, tone ('up'|'warn'), accent colour, icon, help."""
    cards = list(cards)
    out = []
    for i, c in enumerate(cards):
        accent = f"--accent:{c['accent']};" if c.get("accent") else ""
        tip = f' title="{esc(c["help"])}"' if c.get("help") else ""
        icon = f'<span class="ico">{esc(c["icon"])}</span>' if c.get("icon") else ""
        note = f'<div class="note {esc(c.get("tone", ""))}">{esc(c["note"])}</div>' if c.get("note") else ""
        out.append(f'<div class="n1-card" style="{accent}animation-delay:{i * 60}ms"{tip}>'
                   f'<div class="lab"><span>{esc(c["label"])}</span>{icon}</div>'
                   f'<div class="val" style="animation-delay:{120 + i * 60}ms">{esc(c["value"])}</div>{note}</div>')
    st.markdown(f'<div class="n1-metrics" style="--cols:{cols or len(cards)}">{"".join(out)}</div>',
                unsafe_allow_html=True)


PILL_TONE = {"Active": "active", "Enrolled": "active", "In progress": "info", "Placed": "active",
             "Completed": "done", "New": "review", "In review": "review", "Contacted": "info",
             "Not reachable": "bad", "Not interested": "done", "Dropped": "bad", "Overdue": "bad",
             "Due soon": "review", "Retained": "active"}


def pill(text: str, tone: str | None = None) -> str:
    return f'<span class="n1-pill {esc(tone or PILL_TONE.get(text, "done"))}">{esc(text)}</span>'


def bars(rows: Iterable[tuple[str, int, str, str]], max_value: int | None = None) -> str:
    """rows: (label, value, right-hand text, colour) -> animated progress bars."""
    rows = list(rows)
    top = max_value or max([r[1] for r in rows] + [1])
    out = []
    for i, (label, value, right, color) in enumerate(rows):
        w = 0 if not top else max(2, round(100 * value / top))
        out.append(f'<div class="n1-barrow"><div class="n1-barhead"><b>{esc(label)}</b><span>{esc(right)}</span></div>'
                   f'<div class="n1-bar"><span style="width:{w}%;background:{esc(color)};animation-delay:{i * 120}ms">'
                   f'</span></div></div>')
    return "".join(out)


def stepper(stages: list[tuple[str, str, str]], reached: set[int], current: int | None = None) -> str:
    """stages: (name, caption, colour). reached: indexes done or in progress; the current one is a ring."""
    out = []
    for i, (name, cap, color) in enumerate(stages):
        cls = "n1-step" + (" on" if i in reached else "") + (" now" if i == current else "")
        mark = "✓" if i in reached and i != current else ("●" if i == current else str(i + 1))
        out.append(f'<div class="{cls}" style="--pc:{esc(color)}"><div class="c">{mark}</div><b>{esc(name)}</b>'
                   f'<span>{esc(cap)}</span></div>')
    return f'<div class="n1-steps" style="--n:{len(stages)}">{"".join(out)}</div>'


def next_step(rule: str, reason: str, status: str, due: str, owner: str) -> str:
    return (f'<div class="n1-next"><div style="flex:1"><div class="k">NEXT STEP</div><b>{esc(rule)}</b>'
            f'<p>{esc(reason)}</p>{pill(status)} {pill("Due " + due, "info") if due else ""} '
            f'<span class="n1-small">&nbsp;Owner: {esc(owner)}</span></div></div>')


def timeline(items: Iterable[dict]) -> str:
    """items: dicts with title, date, text, colour."""
    out = []
    for i, it in enumerate(items):
        out.append(f'<div class="n1-ev" style="--c:{esc(it.get("color", "#5B91A3"))};animation-delay:{min(i, 12) * 40}ms">'
                   f'<b>{esc(it["title"])}</b><span class="d">{esc(it.get("date", ""))}</span>'
                   + (f'<p>{esc(it["text"])}</p>' if it.get("text") else "") + "</div>")
    return f'<div class="n1-tl">{"".join(out)}</div>'


def tiles(pairs: Iterable[tuple[str, str]], cols: int = 4) -> str:
    return (f'<div class="n1-tiles" style="grid-template-columns:repeat({cols},1fr)">' + "".join(
        f'<div class="n1-tile"><div>{esc(k)}</div><b>{esc(v)}</b></div>' for k, v in pairs) + "</div>")


def ok_tile(text: str, good: bool = True) -> str:
    return f'<div class="{"n1-ok" if good else "n1-bad"}">{"✓" if good else "!"} &nbsp;{esc(text)}</div>'


def h3(title: str, sub: str = "") -> None:
    st.markdown(f'<div class="n1-h3">{esc(title)}</div>' + (f'<div class="n1-small">{esc(sub)}</div>' if sub else ""),
                unsafe_allow_html=True)


def panel(where, key: str):
    """A white rounded card (a keyed bordered container, styled by the CSS above)."""
    return where.container(border=True, key=f"panel_{key}")


def small(text: str) -> None:
    st.markdown(f'<div class="n1-small">{esc(text)}</div>', unsafe_allow_html=True)


def html_block(s: str) -> None:
    st.markdown(s, unsafe_allow_html=True)
