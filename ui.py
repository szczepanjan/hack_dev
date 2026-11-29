"""Shared look for every page, built on the Operator design system (tokens.json + components/bundle.css).

Discipline: monochrome grounds, one blue for actions and selection, type does the work. Category and status
colours appear only where they carry meaning, at small sizes (a 6px square plus a word), never as fills or
decoration. No icons, gradients, pills-as-decoration, accent bars or shadows on static surfaces; only floating
elements (menus, dialogs, popovers) keep `elevation-3`. Corners are square or 2px.

Object types (category colour, shown as a small square with a mono label):
  gold   documents and cases   -> the buyer's notice, its requirements, submission documents
  blue   datasets and models   -> compliance rules built into the model
  violet people and accounts   -> the buyer and the supplier

Only fixed strings from this codebase go into HTML here, except values passed through html.escape (st.html) or
inserted with textContent (the findings view). Notice and submission text is never rendered as Markdown.
"""

from __future__ import annotations

from html import escape

import streamlit as st

PRODUCT = "Bid Readiness"
TAGLINE = "Procurement compliance / on-device"

# Operator tokens.json (light and dark), plus product tokens added for this UI (marked NEW).
_SHARED = {
    "font-sans": '"Geist", "Helvetica Neue", Helvetica, Arial, sans-serif',
    "font-mono": '"Geist Mono", "SFMono-Regular", Menlo, Consolas, monospace',
    "space-1": "4px", "space-2": "8px", "space-3": "12px", "space-4": "16px", "space-6": "24px",
    "space-8": "32px", "space-12": "48px", "space-20": "80px",
    "radius-0": "0", "radius-sm": "3px", "radius-md": "6px", "radius-pill": "999px",
    "control-sm": "24px", "control-md": "30px", "control-lg": "40px", "row-h": "32px",
    # NEW product tokens
    "radius-control": "2px",          # buttons, inputs: nearly square
    "radius-surface": "0",            # panels, tables, documents: square
    "state-mark": "6px",              # status / category marker square
    "tracking-label": "0.06em",       # mono uppercase labels, IDs, numbers
    "tracking-display": "-0.025em",   # large regular-weight headings
    "title-size": "40px", "title-line": "44px",
    "page-max": "1240px",
}
LIGHT = {
    "bg": "#ffffff", "surface": "#f4f6f9", "surface-raised": "#ffffff", "surface-sunken": "#edeff2",
    "ink": "#1e2124", "ink-muted": "#5f6b7c", "ink-subtle": "#66717e", "on-ink": "#ffffff",
    "line": "#d3d8de", "line-strong": "#1e2124",
    "accent": "#2d72d2", "accent-hover": "#215db0", "accent-text": "#215db0", "on-accent": "#ffffff", "accent-soft": "#d6e4f7",
    "success": "#1c6e42", "success-soft": "#dcf2e5", "warning": "#935610", "warning-soft": "#fcefd9",
    "danger": "#ac2f33", "danger-soft": "#fbe1e1", "focus": "#2d72d2",
    "inverse-bg": "#0d0e10", "inverse-ink": "#efefef",
    "cat-teal": "#006e65", "cat-violet": "#634dbf", "cat-gold": "#8a6100", "cat-rose": "#b0245a", "cat-blue": "#215db0",
    "ink-on-selection": "#3d4756",   # NEW: secondary text on accent-soft (selected rows); 4.5:1 or more
    "elevation-3": "0 0 0 1px rgba(17,20,24,0.10), 0 4px 8px rgba(17,20,24,0.20), 0 18px 46px 6px rgba(17,20,24,0.20)",
}
DARK = {
    "bg": "#111418", "surface": "#1c2127", "surface-raised": "#252a31", "surface-sunken": "#0d0f12",
    "ink": "#eef0f2", "ink-muted": "#abb3bf", "ink-subtle": "#8f99a8", "on-ink": "#111418",
    "line": "#383e47", "line-strong": "#eef0f2",
    "accent": "#4c90f0", "accent-hover": "#6ba4f5", "accent-text": "#8abbff", "on-accent": "#111418", "accent-soft": "#1f3352",
    "success": "#72ca9b", "success-soft": "#16301f", "warning": "#fbb360", "warning-soft": "#3a2a14",
    "danger": "#fa999c", "danger-soft": "#3b1c1e", "focus": "#8abbff",
    "inverse-bg": "#000000", "inverse-ink": "#efefef",
    "cat-teal": "#2ec4b6", "cat-violet": "#bdadff", "cat-gold": "#f5c041", "cat-rose": "#f5869f", "cat-blue": "#8abbff",
    "ink-on-selection": "#c5ccd6",   # NEW
    "elevation-3": "0 0 0 1px rgba(255,255,255,0.10), 0 4px 8px rgba(0,0,0,0.40), 0 18px 46px 6px rgba(0,0,0,0.40)",
}


def _vars(values: dict) -> str:
    return " ".join(f"--{k}: {v};" for k, v in values.items())


TOKENS = (
    f":root {{ {_vars(_SHARED)} {_vars(LIGHT)} }}\n"
    f"@media (prefers-color-scheme: dark) {{ :root {{ {_vars(DARK)} }} }}\n"
    "@media (prefers-reduced-motion: reduce) { * { transition: none !important; scroll-behavior: auto !important; } }\n"
)

# Operator op- components, restated with the product's restraint rules (square corners, no fills for status,
# no shadows on static surfaces). Class names and token names are the design system's.
COMPONENTS = """
:where(.op-btn, .op-tab, .op-link, a, button):focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
.op-eyebrow, .op-label { font-family: var(--font-mono); font-size: 11px; line-height: 16px; font-weight: 500;
  letter-spacing: var(--tracking-label); text-transform: uppercase; color: var(--ink-subtle); }
.op-data { font-family: var(--font-mono); font-size: 13px; font-variant-numeric: tabular-nums; }
.op-link { color: var(--accent-text); text-decoration: none; } .op-link:hover { text-decoration: underline; }
.op-btn { font: inherit; font-size: 13px; font-weight: 500; display: inline-flex; align-items: center; height: var(--control-md);
  padding: 0 var(--space-3); border: 1px solid transparent; border-radius: var(--radius-control); cursor: pointer;
  transition: background-color .1s ease, border-color .1s ease, color .1s ease; white-space: nowrap; }
.op-btn--accent { background: var(--accent); color: var(--on-accent); }
.op-btn--accent:hover { background: var(--accent-hover); }
.op-btn--outline { background: transparent; color: var(--ink); border-color: var(--line); }
.op-btn--outline:hover { border-color: var(--accent); color: var(--accent-text); }
.op-btn[disabled] { opacity: .45; cursor: not-allowed; }
/* Status: a 6px square and an uppercase mono word in the status colour. No fill, no pill shape. */
.op-pill { display: inline-flex; align-items: center; gap: 6px; font-family: var(--font-mono); font-size: 11px; line-height: 16px;
  font-weight: 500; letter-spacing: var(--tracking-label); text-transform: uppercase; white-space: nowrap; }
.op-pill::before { content: ""; width: var(--state-mark); height: var(--state-mark); background: currentColor; flex: none; }
.op-pill--ok { color: var(--success); } .op-pill--warn { color: var(--warning); } .op-pill--fail { color: var(--danger); }
.op-pill--info { color: var(--accent-text); } .op-pill--idle { color: var(--ink-subtle); }
/* Object type: small category square and a mono label. */
.op-type { display: inline-flex; align-items: center; gap: 6px; font-family: var(--font-mono); font-size: 11px; line-height: 16px;
  letter-spacing: var(--tracking-label); text-transform: uppercase; color: var(--ink-muted); white-space: nowrap; }
.op-type::before { content: ""; width: var(--state-mark); height: var(--state-mark); flex: none; background: var(--ink-subtle); }
.op-type.gold::before { background: var(--cat-gold); } .op-type.blue::before { background: var(--cat-blue); }
.op-type.violet::before { background: var(--cat-violet); }
.op-badge { font-family: var(--font-mono); font-size: 11px; color: var(--ink-subtle); font-variant-numeric: tabular-nums; }
.op-panel { background: var(--surface-raised); border: 1px solid var(--line); border-radius: var(--radius-surface); min-width: 0; }
.op-panel__head { display: flex; align-items: flex-end; gap: var(--space-4); padding: var(--space-3) var(--space-4); border-bottom: 1px solid var(--line); }
.op-panel__head > div { min-width: 0; flex: 1; }
.op-panel__title { font-size: 16px; line-height: 22px; font-weight: 500; margin: 2px 0 0; }
.op-panel__body { padding: var(--space-4); display: grid; gap: var(--space-4); }
.op-kv { display: grid; grid-template-columns: 140px 1fr; gap: 6px var(--space-4); margin: 0; padding: 0; }
.op-kv dt, .op-kv dd { margin: 0; padding: 0; }
dl.op-kv, dl.meta { padding: 0 !important; margin: 0 !important; }  /* Streamlit indents dl by 28px */
.op-kv dt { font-family: var(--font-mono); font-size: 11px; line-height: 20px; letter-spacing: var(--tracking-label); text-transform: uppercase; color: var(--ink-subtle); }
.op-kv dd { margin: 0; min-width: 0; line-height: 20px; }
.op-table { border-collapse: collapse; width: 100%; font-size: 13px; }
.op-table th { text-align: left; font-family: var(--font-mono); font-size: 11px; font-weight: 500; letter-spacing: var(--tracking-label);
  text-transform: uppercase; color: var(--ink-subtle); height: var(--row-h); padding: 0 var(--space-3); border-bottom: 1px solid var(--line);
  white-space: nowrap; background: var(--surface); }
.op-table td { padding: 8px var(--space-3); border-bottom: 1px solid var(--line); vertical-align: top; line-height: 18px; }
.op-table tr:last-child td { border-bottom: 0; }
.op-table .num, .op-table th.num { text-align: right; font-family: var(--font-mono); font-variant-numeric: tabular-nums; white-space: nowrap; }
.op-table .id { font-family: var(--font-mono); font-size: 12px; color: var(--ink-subtle); white-space: nowrap; }
.op-table .muted { color: var(--ink-muted); }
.op-tabs { display: flex; gap: var(--space-4); border-bottom: 1px solid var(--line); overflow-x: auto; }
.op-tab { font: inherit; font-size: 13px; font-weight: 500; display: inline-flex; align-items: baseline; gap: 6px; background: none; border: 0;
  padding: 0 0 var(--space-2); margin-bottom: -1px; color: var(--ink-muted); border-bottom: 2px solid transparent; cursor: pointer; white-space: nowrap; }
.op-tab:hover { color: var(--ink); }
.op-tab[aria-selected="true"] { color: var(--accent-text); border-bottom-color: var(--accent); }
/* Callout: a bordered note. The state word carries the colour; the ground stays neutral. */
.op-callout { display: grid; gap: 4px; padding: var(--space-3) var(--space-4); border: 1px solid var(--line); border-radius: var(--radius-surface);
  background: var(--surface-raised); color: var(--ink); }
.op-callout__title { font-weight: 500; margin: 0; }
.op-callout__text { margin: 0; color: var(--ink-muted); }
.op-nav { display: flex; align-items: center; gap: var(--space-4); height: 48px; padding: 0 var(--space-4); background: var(--surface-raised);
  border-bottom: 1px solid var(--line); }
.op-nav__brand { display: flex; align-items: center; gap: var(--space-2); font-weight: 600; font-size: 14px; letter-spacing: -0.01em; }
.op-nav__brand i { width: 14px; height: 14px; background: var(--ink); display: inline-block; }
.op-nav__crumbs { display: flex; gap: var(--space-2); color: var(--ink-muted); font-size: 13px; min-width: 0; overflow: hidden; white-space: nowrap; }
.op-nav__crumbs b { color: var(--ink); font-weight: 500; }
.op-nav__spacer { flex: 1; }
.sw { width: var(--state-mark); height: var(--state-mark); flex: none; display: inline-block; }
.sw.gold { background: var(--cat-gold); } .sw.blue { background: var(--cat-blue); } .sw.violet { background: var(--cat-violet); }
"""

# How Streamlit's own widgets and the page shell map onto the system.
SHELL = """
.block-container { padding-top: 0; padding-bottom: var(--space-20); max-width: var(--page-max); }
header[data-testid="stHeader"] { background: transparent; height: 0; }
#MainMenu, [data-testid="stAppDeployButton"], footer { visibility: hidden; }
[data-testid="stMainBlockContainer"] .op-nav { margin: 0 calc(-1 * var(--space-4)) 0; }

/* Sidebar: rail on surface, 32px items, current page tinted with the selection blue */
section[data-testid="stSidebar"] { border-right: 1px solid var(--line); }
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: var(--space-3); }
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] { height: 32px; padding: 0 var(--space-2); border-radius: var(--radius-control); }
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p { color: var(--ink-muted); font-weight: 500; font-size: 13px; }
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover { background: var(--surface-sunken); }
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover p { color: var(--ink); }
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] { background: var(--accent-soft); }
section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] p { color: var(--accent-text); }
.side { padding: 0 var(--space-2); display: grid; gap: var(--space-2); }
.side .op-eyebrow { padding-top: var(--space-4); }
.side .op-kv { grid-template-columns: 72px 1fr; font-size: 12px; }
.side .op-kv dd { line-height: 20px; overflow-wrap: anywhere; }
.side-key { display: grid; gap: 6px; font-size: 12px; color: var(--ink-muted); }
.side-key span { display: flex; align-items: center; gap: var(--space-2); }

/* Buttons: primary = op-btn--accent, secondary = op-btn--outline. No icons. */
.stButton > button, .stDownloadButton > button, .stLinkButton > a, [data-testid="stPopover"] > div > button {
  min-height: var(--control-md); height: var(--control-md); padding: 0 var(--space-3); border-radius: var(--radius-control);
  box-shadow: none; transition: background-color .1s ease, border-color .1s ease, color .1s ease; }
.stButton > button p, .stDownloadButton > button p, .stLinkButton > a p, [data-testid="stPopover"] button p { font-weight: 500; font-size: 13px; }
.stButton > button[kind="secondary"], .stDownloadButton > button[kind="secondary"], [data-testid="stPopover"] > div > button {
  background: transparent; border: 1px solid var(--line); color: var(--ink); }
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button[kind="secondary"]:hover, [data-testid="stPopover"] > div > button:hover {
  border-color: var(--accent); color: var(--accent-text); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] { background: var(--accent); border-color: var(--accent); }
.stButton > button[kind="primary"] p, .stDownloadButton > button[kind="primary"] p { color: var(--on-accent); }
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover { background: var(--accent-hover); border-color: var(--accent-hover); }
.stButton > button:disabled { opacity: .45; }
button:focus-visible, a:focus-visible { outline: 2px solid var(--focus) !important; outline-offset: 2px; }
[data-testid="stPopoverBody"] { box-shadow: var(--elevation-3); border-radius: var(--radius-control); }

/* Inputs: plain 13px label; focus turns the border blue */
[data-testid="stWidgetLabel"] p { font-size: 13px; line-height: 16px; font-weight: 500; color: var(--ink); }
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div { border-radius: var(--radius-control) !important; }
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within { border-color: var(--accent) !important; }
[data-testid="stCaptionContainer"] { color: var(--ink-muted); font-size: 12px; }
[data-testid="stFileUploaderDropzone"] { background: var(--surface-raised); border: 1px solid var(--line); border-radius: var(--radius-surface); }
[data-testid="stFileUploaderDropzone"] [data-testid="stIconMaterial"], [data-testid="stFileUploaderDropzoneInstructions"] svg { display: none; }

/* Tabs = op-tabs */
[data-baseweb="tab-list"] { gap: var(--space-4); border-bottom: 1px solid var(--line); }
[data-baseweb="tab"] { padding: 0 0 var(--space-2); background: none; }
[data-baseweb="tab"] p { font-weight: 500; font-size: 13px; color: var(--ink-muted); }
[data-baseweb="tab"]:hover p { color: var(--ink); }
[data-baseweb="tab"][aria-selected="true"] p { color: var(--accent-text); }
[data-baseweb="tab-highlight"] { background: var(--accent); height: 2px; }
[data-baseweb="tab-border"] { display: none; }

/* Panels: keyed containers become square op-panels with a hairline border, no shadow */
[class*="st-key-card"] { background: var(--surface-raised); border: 1px solid var(--line); border-radius: var(--radius-surface); padding: var(--space-4); gap: var(--space-3); }
[data-testid="stExpander"] details { border-radius: var(--radius-surface); border-color: var(--line); background: var(--surface-raised); }
[data-testid="stExpander"] summary p { font-weight: 500; font-size: 13px; }
[data-testid="stCode"] pre { border-radius: var(--radius-surface); background: var(--surface-sunken); }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: var(--radius-surface); }
[data-testid="stAlert"] { border-radius: var(--radius-surface); }

/* Page header: asymmetric grid, large regular-weight title, short lede, one hairline below */
.page-head { display: grid; grid-template-columns: repeat(12, 1fr); column-gap: var(--space-6); row-gap: var(--space-4);
  padding: var(--space-12) 0 var(--space-6); border-bottom: 1px solid var(--line); margin-bottom: var(--space-2); }
.page-head .op-eyebrow { grid-column: 1 / -1; }
.page-head h1 { grid-column: 1 / 8; margin: 0; padding: 0; font-family: var(--font-sans); font-size: var(--title-size);
  line-height: var(--title-line); font-weight: 400; letter-spacing: var(--tracking-display); color: var(--ink); }
.page-head p { grid-column: 9 / 13; margin: 0; color: var(--ink-muted); font-size: 14px; line-height: 20px; align-self: end; }
.page-head .meta { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-8); margin: 0; padding: 0; }
.page-head .meta dt { margin: 0; padding: 0; }
.page-head .meta div { display: flex; gap: var(--space-2); align-items: baseline; }
.page-head .meta dd { margin: 0; font-family: var(--font-mono); font-size: 12px; color: var(--ink); }
@media (max-width: 900px) { .page-head h1, .page-head p { grid-column: 1 / -1; } }

/* Evidence list: st.radio rendered as a plain list; selected row takes the selection blue */
.st-key-evidence_list [role="radiogroup"] { gap: 0; border-top: 1px solid var(--line); }
.st-key-evidence_list label[data-baseweb="radio"] { width: 100%; margin: 0; padding: 8px 10px; border-bottom: 1px solid var(--line); cursor: pointer; }
.st-key-evidence_list label[data-baseweb="radio"]:hover { background: var(--surface-sunken); }
.st-key-evidence_list label[data-baseweb="radio"]:has(input:checked) { background: var(--accent-soft); }
.st-key-evidence_list label[data-baseweb="radio"] > div:first-of-type { display: none; }
.st-key-evidence_list label[data-baseweb="radio"] p { font-size: 13px; line-height: 18px; }
.st-key-evidence_page img { border: 1px solid var(--line); }

/* Section starts: mono index, regular-weight heading, hint on the right */
.step { display: flex; align-items: baseline; gap: var(--space-3); margin: var(--space-12) 0 var(--space-4); }
.step .op-label { min-width: 2.5em; }
.step .t { font-size: 20px; line-height: 26px; font-weight: 400; letter-spacing: -0.01em; color: var(--ink); }
.step .s { margin-left: auto; font-size: 12px; color: var(--ink-muted); }
"""


def setup(title: str, icon_name: str = ":material/verified:") -> None:
    st.set_page_config(
        page_title=f"{title} · {PRODUCT}", page_icon=icon_name, layout="wide", initial_sidebar_state="expanded",
    )
    st.html(f"<style>{TOKENS}{COMPONENTS}{SHELL}</style>")


def pill(word: str, kind: str | None = None) -> str:
    """A status: square mark plus the word. kind is ok, warn, fail, info or idle."""
    kind = kind or {"Existing": "ok", "Missing": "warn", "Ready": "ok", "Offline": "warn"}.get(word, "idle")
    return f'<span class="op-pill op-pill--{kind}">{escape(word)}</span>'


status = pill


def type_mark(kind: str) -> str:
    colour, label = {"Requirement": ("gold", "Requirement"), "Compliance": ("blue", "Rule"),
                     "Document": ("gold", "Document"), "Buyer": ("violet", "Buyer")}[kind]
    return f'<span class="op-type {colour}">{label}</span>'


def navbar(crumbs: list[str], ok: bool, model: str) -> None:
    """The 48px workspace bar: brand, breadcrumbs (last one current), model and engine state."""
    trail = " / ".join(escape(c) for c in crumbs[:-1])
    current = f"<b>{escape(crumbs[-1])}</b>" if crumbs else ""
    st.html(
        f'<nav class="op-nav" aria-label="Workspace"><span class="op-nav__brand"><i></i>{PRODUCT}</span>'
        f'<span class="op-nav__crumbs">{trail}{" / " if trail else ""}{current}</span><span class="op-nav__spacer"></span>'
        f'<span class="op-label">Model</span><span class="op-data">{escape(model)}</span>'
        f'{pill("Ready" if ok else "Offline")}</nav>'
    )


def sidebar(ok: bool, model: str) -> None:
    brand()
    engine(ok, model)


def brand() -> None:
    with st.sidebar:
        st.html(
            f'<div class="side"><div class="op-nav__brand"><i></i>{PRODUCT}</div>'
            f'<div class="op-label">{TAGLINE}</div><div class="op-eyebrow">Workspace</div></div>'
        )
        for path, label in (
            ("pages/2_Bid_Readiness.py", "Bid readiness"),
            ("pages/1_Supplier_Tender.py", "Tender review"),
            ("app.py", "Notice review"),
        ):
            try:
                st.page_link(path, label=label)
            except Exception:  # page registry is unavailable in single-page test runs
                pass


def engine(ok: bool, model: str) -> None:
    with st.sidebar:
        st.html(
            '<div class="side"><div class="op-eyebrow">Engine</div><dl class="op-kv">'
            f'<dt>State</dt><dd>{pill("Ready" if ok else "Offline")}</dd>'
            f'<dt>Model</dt><dd class="op-data">{escape(model)}</dd>'
            f"{'<dt>Rules</dt><dd>22 built in</dd>' if model.startswith('bidready') else ''}"
            '<dt>Runs on</dt><dd>This machine</dd><dt>Data</dt><dd>Bid text is not sent anywhere</dd></dl>'
            '<div class="op-eyebrow">Object types</div><div class="side-key">'
            '<span><i class="sw gold"></i>Documents and requirements</span>'
            '<span><i class="sw blue"></i>Compliance rules</span>'
            '<span><i class="sw violet"></i>Buyers and suppliers</span></div></div>'
        )


def header(eyebrow: str, title: str, lede: str, meta: list[tuple[str, str]] = ()) -> None:
    """Page header: eyebrow, large regular-weight title (columns 1-7), lede (9-12), labelled metadata."""
    items = "".join(f'<div><dt class="op-label">{escape(k)}</dt><dd>{escape(v)}</dd></div>' for k, v in meta)
    st.html(
        f'<header class="page-head"><div class="op-eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
        f'<p>{escape(lede)}</p>{f"<dl class=meta>{items}</dl>" if items else ""}</header>'
    )


def step(n: int, title: str, hint: str = "") -> None:
    st.html(
        f'<div class="step"><span class="op-label">{n:02d}</span><span class="t">{escape(title)}</span>'
        f'<span class="s">{escape(hint)}</span></div>'
    )


def callout(kind: str, title: str, text: str = "") -> None:
    """A bordered note. kind (info, success, warning, danger) sets only the state word's colour."""
    word, mod = {"info": ("Note", "info"), "success": ("Complete", "ok"), "warning": ("Attention", "warn"),
                 "danger": ("Error", "fail")}[kind]
    st.html(
        f'<div class="op-callout" role="{"alert" if kind == "danger" else "status"}">{pill(word, mod)}'
        f'<p class="op-callout__title">{escape(title)}</p>{f"<p class=op-callout__text>{escape(text)}</p>" if text else ""}</div>'
    )


def notice_panel(eyebrow: str, title: str, fields: list[tuple[str, str]], url: str = "") -> None:
    """Head of the buyer's notice panel: eyebrow, title and labelled fields. All values escaped."""
    rows = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in fields)
    link = (f'<dt>Source</dt><dd><a class="op-link" href="{escape(url)}" target="_blank" rel="noopener noreferrer">'
            f"{escape(url)} →</a></dd>") if url.startswith("https://") else ""
    st.html(
        f'<div style="display:grid;gap:var(--space-3)"><div><div class="op-eyebrow">{escape(eyebrow)}</div>'
        f'<p class="op-panel__title" style="font-size:20px;line-height:26px;font-weight:400">{escape(title)}</p></div>'
        f'<dl class="op-kv">{rows}{link}</dl></div>'
    )


def summary_table(groups: list[dict]) -> None:
    """Result summary as a table: one row per object type, counts with units, and why items are missing.
    A count of rows, not a likelihood of winning."""
    def n(value):
        return "—" if value is None else f"{value} item{'' if value == 1 else 's'}"
    body = "".join(
        f'<tr><td>{type_mark(g["kind"])}</td><td>{escape(g["label"])}<div class="muted">{escape(g["source"])}</div></td>'
        f'<td class="num">{n(g["checked"])}</td><td class="num">{n(g["existing"])}</td><td class="num">{n(g["missing"])}</td>'
        f'<td class="num">{n(g.get("not_relevant"))}</td><td class="muted">{escape(g["reasons"]) or "—"}</td></tr>'
        for g in groups
    )
    st.html(
        '<div class="op-panel"><table class="op-table"><thead><tr><th>Type</th><th>Scope</th><th class="num">Checked</th>'
        '<th class="num">Existing</th><th class="num">Missing</th><th class="num">Not relevant</th><th>Missing, by reason</th>'
        f"</tr></thead><tbody>{body}</tbody></table></div>"
    )


def checklist_panel(applies: list[tuple[str, str, str, str, str]], skipped: list[tuple[str, str, str]]) -> None:
    """The compliance rules that apply to this case (with reason and published source) and those left out.
    Every string comes from checklist.LIBRARY."""
    def source(title, url):
        return (f'<a class="op-link" href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(title)} →</a>'
                if url.startswith("https://") else escape(title))
    on = "".join(f'<tr><td class="id">{escape(k)}</td><td>{escape(t)}</td><td class="muted">{escape(r)}</td><td>{source(s, u)}</td></tr>'
                 for k, t, r, s, u in applies)
    st.html(
        '<div class="op-panel"><div class="op-panel__head"><div><div class="op-eyebrow">Compliance rules / built into the model</div>'
        f'<p class="op-panel__title">{len(applies)} of {len(applies) + len(skipped)} rules apply</p></div>{pill("To check", "info")}</div>'
        '<table class="op-table"><thead><tr><th>ID</th><th>Rule</th><th>Applies because</th><th>Published source</th></tr></thead>'
        f"<tbody>{on}</tbody></table></div>"
    )


def skipped_table(skipped: list[tuple[str, str, str]]) -> None:
    """The compliance rules left out for this case, with the reason. Strings from checklist.LIBRARY."""
    rows = "".join(f'<tr><td class="id">{escape(k)}</td><td>{escape(t)}</td><td class="muted">{escape(r)}</td></tr>'
                   for k, t, r in skipped)
    st.html(f'<div class="op-panel"><table class="op-table"><thead><tr><th>ID</th><th>Rule</th><th>Reason</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>")


def documents_table(docs: list[dict]) -> None:
    """The submission PDFs that were read: file, pages and passages. Names are escaped."""
    def count(n, unit):
        return f"{n} {unit}{'' if n == 1 else 's'}"
    rows = "".join(
        f'<tr><td>{type_mark("Document")}</td><td>{escape(d["file"])}</td><td class="num">{count(d["pages"], "page")}</td>'
        f'<td class="num">{count(sum(1 for b in d["text"].split(chr(10) * 2) if b and not b.startswith("#")), "passage")}</td></tr>'
        for d in docs
    )
    st.html('<div class="op-panel"><table class="op-table"><thead><tr><th>Type</th><th>File</th><th class="num">Pages</th>'
            f'<th class="num">Read</th></tr></thead><tbody>{rows}</tbody></table></div>')


def evidence_header(eyebrow: str, title: str, label: str, note: str) -> None:
    st.html(
        f'<div style="display:grid;gap:6px"><div class="op-eyebrow">{escape(eyebrow)}</div>'
        f'<p class="op-panel__title" style="font-size:20px;line-height:26px;font-weight:400">{escape(title)}</p>'
        f'<div style="display:flex;gap:12px;align-items:center">{pill(label)}<span style="color:var(--ink-muted)">{escape(note)}</span></div></div>'
    )


def fields(pairs: list[tuple[str, str]], link: tuple[str, str] | None = None) -> None:
    """Labelled fields (op-kv). Values escaped; an optional (label, https URL) link row."""
    rows = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in pairs if v)
    if link and link[1].startswith("https://"):
        rows += (f'<dt>Source</dt><dd><a class="op-link" href="{escape(link[1])}" target="_blank" rel="noopener noreferrer">'
                 f"{escape(link[0])} →</a></dd>")
    st.html(f'<dl class="op-kv">{rows}</dl>')
