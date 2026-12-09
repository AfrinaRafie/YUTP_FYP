"""
styles.py - YUTP Donor Intelligence design system.

Palette
  NAVY  #0E2A3F  sidebar, header band, headings
  TEAL  #1D6F73  primary actions, main chart colour
  GOLD  #C9A227  accent line under page headers (used sparingly)
  PAPER #F4F6F7  app background
  INK   #18232E  body text
Font: Plus Jakarta Sans (one family, tabular figures for numbers)
"""

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

NAVY, TEAL, GOLD, PAPER, INK, MUTED, LINE = "#0E2A3F", "#1D6F73", "#C9A227", "#F4F6F7", "#18232E", "#5B6B79", "#E1E7EB"

# Chart colour order - used by every chart in the dashboard
BRAND = [TEAL, NAVY, GOLD, "#7FA88B", "#8C9BAA", "#B5651D", "#4E9BA0", "#D8C27A"]
BAND_COLORS = {"High Potential": "#2E7D4F", "Moderate Potential": "#D99A1E", "Low Potential": "#B3412E"}
SEGMENT_COLORS = {"Loyal Champions": NAVY, "Regular Supporters": TEAL, "New & Growing": "#7FA88B", "Lapsed": GOLD}


def _register_plotly_template():
    t = go.layout.Template()
    t.layout = go.Layout(
        font=dict(family="Plus Jakarta Sans, Segoe UI, sans-serif", size=13, color=INK),
        colorway=BRAND,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=30, b=10),
        xaxis=dict(showgrid=False, gridcolor=LINE, linecolor=LINE, zerolinecolor=LINE, tickfont=dict(color=MUTED)),
        yaxis=dict(gridcolor=LINE, linecolor=LINE, zerolinecolor=LINE, tickfont=dict(color=MUTED)),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED), title=dict(text="")),
        hoverlabel=dict(bgcolor="white", bordercolor=LINE, font=dict(color=INK)),
        title=dict(font=dict(size=15, color=NAVY), x=0, xanchor="left"),
    )
    pio.templates["yutp"] = t
    pio.templates.default = "plotly_white+yutp"


_register_plotly_template()

# Use OUR chart template everywhere (Streamlit's default chart theme would override it)
if not getattr(st.plotly_chart, "_yutp", False):
    _orig_plotly_chart = st.plotly_chart

    def _plotly_chart(fig, *args, **kwargs):
        kwargs.setdefault("theme", None)
        kwargs.setdefault("config", {"displayModeBar": False})
        return _orig_plotly_chart(fig, *args, **kwargs)

    _plotly_chart._yutp = True
    st.plotly_chart = _plotly_chart


_panel_count = {"n": 0}


def panel(**kwargs):
    """White bordered panel. Use like st.container(border=True)."""
    _panel_count["n"] += 1
    return st.container(border=True, key=f"yp{_panel_count['n']}", **kwargs)


def page_header(title, subtitle=""):
    """Navy header band with a gold baseline - the same on every page."""
    sub = f"<div class='yh-sub'>{subtitle}</div>" if subtitle else ""
    st.markdown(f"<div class='yh'><div class='yh-title'>{title}</div>{sub}</div>", unsafe_allow_html=True)


def kpi_strip(items):
    """One panel split into figures. items = [(label, value, note), ...]"""
    cells = "".join(
        f"<div class='ks-cell'><div class='ks-label'>{label}</div><div class='ks-value'>{value}</div>"
        f"<div class='ks-note'>{note}</div></div>" for label, value, note in items)
    st.markdown(f"<div class='ks'>{cells}</div>", unsafe_allow_html=True)


def section(title, note=""):
    n = f"<span class='sec-note'>{note}</span>" if note else ""
    st.markdown(f"<div class='sec'><span class='sec-title'>{title}</span>{n}</div>", unsafe_allow_html=True)


def load_css():
    _panel_count["n"] = 0  # same keys on every rerun
    css = f"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
/* ---------- base ---------- */
html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea, select {{
    font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif !important;
}}
.stApp {{ background: {PAPER}; color: {INK}; }}
.block-container {{ padding-top: 1.4rem !important; padding-bottom: 3rem !important; max-width: 1400px; }}
.main, section.main {{ overflow: auto !important; }}
[data-testid="stHeader"] {{ background: transparent; }}
h1, h2, h3, h4 {{ color: {NAVY} !important; font-weight: 700 !important; letter-spacing: -0.01em; }}
h3 {{ font-size: 1.05rem !important; margin: 0 0 .4rem 0 !important; padding: 0 !important; }}

/* ---------- header band (signature element) ---------- */
.yh, [data-testid="stMarkdownContainer"] .page-title {{
    background: {NAVY}; color: #fff !important; border-radius: 12px;
    padding: 22px 28px 20px 28px; margin: 0 0 18px 0; border-left: none !important;
    box-shadow: inset 0 -4px 0 {GOLD};
}}
[data-testid="stMarkdownContainer"] .page-title {{ font-size: 26px !important; font-weight: 700 !important; }}
.yh-title {{ font-size: 26px; font-weight: 700; letter-spacing: -0.015em; line-height: 1.2; }}
.yh-sub {{ font-size: 14px; color: #B9C7D3; margin-top: 6px; font-weight: 500; }}

/* ---------- KPI strip (one panel, figures divided by hairlines) ---------- */
.ks {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); background: #fff;
       border: 1px solid {LINE}; border-radius: 12px; margin-bottom: 18px; overflow: hidden; }}
.ks-cell {{ padding: 18px 22px; border-right: 1px solid {LINE}; }}
.ks-cell:last-child {{ border-right: none; }}
.ks-label {{ font-size: 13px; color: {MUTED}; font-weight: 600; }}
.ks-value {{ font-size: 30px; font-weight: 800; color: {NAVY}; font-variant-numeric: tabular-nums;
             letter-spacing: -0.02em; margin: 4px 0 2px 0; line-height: 1.15; }}
.ks-note {{ font-size: 12px; color: {MUTED}; }}

/* ---------- legacy KPI cards (Executive / Donor portal) restyled to match ---------- */
[data-testid="stMarkdownContainer"] .kpi-card {{
    background: #fff !important; border: 1px solid {LINE} !important; border-radius: 12px !important;
    box-shadow: none !important; transform: none !important; height: auto !important; min-height: 112px;
    align-items: flex-start !important; text-align: left !important; padding: 18px 22px !important;
    border-top: 3px solid {TEAL} !important;
}}
[data-testid="stMarkdownContainer"] .kpi-icon, [data-testid="stMarkdownContainer"] .kpi-bar {{ display: none !important; }}
[data-testid="stMarkdownContainer"] .kpi-title {{
    text-transform: none !important; letter-spacing: 0 !important; color: {MUTED} !important;
    font-size: 13px !important; font-weight: 600 !important; opacity: 1 !important;
}}
[data-testid="stMarkdownContainer"] .kpi-value {{
    color: {NAVY} !important; font-size: 28px !important; font-weight: 800 !important; text-align: left !important;
    font-variant-numeric: tabular-nums; letter-spacing: -0.02em !important;
}}

/* ---------- section titles ---------- */
.sec {{ display: flex; align-items: baseline; gap: 10px; margin: 2px 0 8px 0; }}
.sec-title {{ font-size: 16px; font-weight: 700; color: {NAVY}; }}
.sec-note {{ font-size: 13px; color: {MUTED}; }}

/* ---------- panels (st.container(border=True)) ---------- */
[data-testid="stVerticalBlockBorderWrapper"], [class*="st-key-yp"] {{
    background: #fff !important; border: 1px solid {LINE} !important; border-radius: 12px !important;
}}
[class*="st-key-yp"] {{ padding: 16px 18px !important; }}
.modebar-container {{ display: none !important; }}
section[data-testid="stSidebar"] input::placeholder {{ color: {MUTED} !important; }}

/* ---------- tabs ---------- */
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {LINE}; }}
.stTabs [data-baseweb="tab"] {{ color: {MUTED}; padding: 10px 18px 12px 18px; }}
.stTabs [data-baseweb="tab"] p {{ font-size: 15px !important; font-weight: 600 !important; }}
.stTabs [aria-selected="true"] {{ color: {NAVY} !important; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {TEAL} !important; height: 3px; }}
.stTabs [data-baseweb="tab-panel"] {{ padding-top: 18px; }}

/* ---------- buttons & inputs ---------- */
.stButton > button, .stDownloadButton > button {{ border-radius: 8px; font-weight: 600; border: 1px solid {LINE}; }}
.stButton > button[kind="primary"] {{ background: {TEAL}; border-color: {TEAL}; color: #fff; }}
.stButton > button[kind="primary"]:hover {{ background: {NAVY}; border-color: {NAVY}; }}
:focus-visible {{ outline: 2px solid {GOLD} !important; outline-offset: 2px; }}
[data-testid="stMetricValue"] {{ color: {NAVY}; font-weight: 800; font-variant-numeric: tabular-nums; }}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {{ background: {NAVY} !important; }}
section[data-testid="stSidebar"] * {{ color: #E6EDF2; }}
section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3 {{
    color: #fff !important; font-size: 13px !important; font-weight: 700 !important; letter-spacing: .02em;
    margin-top: 6px !important; opacity: .75;
}}
section[data-testid="stSidebar"] label p {{ color: #C9D5DE !important; font-weight: 600 !important; font-size: 13px !important; }}
section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label {{
    padding: 8px 10px; border-radius: 8px; width: 100% !important; max-width: 100% !important;
}}
section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:hover {{ background: rgba(255,255,255,.07); }}
section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:has(input:checked) {{
    background: rgba(201,162,39,.16); box-shadow: inset 3px 0 0 {GOLD};
}}
section[data-testid="stSidebar"] .stRadio p {{ font-size: 15px !important; color: #fff !important; font-weight: 600 !important; }}
section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] [data-baseweb="input"] > div,
section[data-testid="stSidebar"] [data-baseweb="base-input"] {{ background: #fff !important; border-color: #fff !important; }}
section[data-testid="stSidebar"] [data-baseweb="select"] *,
section[data-testid="stSidebar"] input {{ color: {INK} !important; background: transparent; }}
section[data-testid="stSidebar"] [data-baseweb="tag"] * {{ color: #fff !important; }}
section[data-testid="stSidebar"] [data-baseweb="tag"] {{ background: {TEAL} !important; }}
section[data-testid="stSidebar"] .stButton > button {{ background: transparent; border: 1px solid #3A6482; color: #fff; }}
section[data-testid="stSidebar"] hr {{ border-color: #24506F; }}

/* ---------- data tables ---------- */
[data-testid="stDataFrame"] {{ border: 1px solid {LINE}; border-radius: 10px; }}

/* ---------- chat ---------- */
[data-testid="stChatMessage"] {{ background: #fff; border: 1px solid {LINE}; border-radius: 12px; }}

@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
</style>
"""
    # Blank lines would end Streamlit's HTML block and print the CSS as text - remove them
    st.markdown("\n".join(line for line in css.splitlines() if line.strip()), unsafe_allow_html=True)
