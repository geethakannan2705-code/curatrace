import re
# ================================================================
#  CuraTrace DASHBOARD - opens in your web browser
#  Start it from the CuraTrace menu (option 8), or in Command Prompt:
#      cd C:\CuraTrace
#      py -m streamlit run curatrace_dashboard.py
#  Needs:  pip install streamlit plotly
#  It only READS what curatrace.py has saved. Run curatrace.py option 5 first.
# ================================================================

import os
import sqlite3
import time
from html import escape as html_escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy import stats

from statsmodels.stats.multitest import multipletests

import curatrace as o

# Link to the "Ask the CuraTrace team" form (Microsoft Forms or Google Forms). "" = no form yet.
REQUEST_FORM_URL = ("https://forms.cloud.microsoft/Pages/ResponsePage.aspx?"
                    "id=DQSIkWdsW0yxEjajBLZtrQAAAAAAAAAAAAN__k9MKoRUN1ZWU0lENzVMVlY1TEc2NVczQ0QzMDFXSC4u")

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#c2c2c2"     # districts, Tamil Nadu, faded
GOOD, BAD = "#0aac23", "#dc3c3d"                          # validated, failed (always with a label)
SERIES = {"A": "#257de0", "D": "#f47230", "B": "#00b894", "C": "#f2a600"}  # race lines, fixed order
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"

st.set_page_config(page_title=f"{o.NAME} - public health discovery", page_icon="🩺", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Montserrat:wght@500;600&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, select, textarea
  { font-family: 'Inter', 'Segoe UI', sans-serif; }
.block-container { padding-top: 1.4rem; max-width: 1350px; }
.hero { background: linear-gradient(120deg, #0b2f6b 0%, #1b64be 55%, #0e8f7a 100%);
        border-radius: 18px; padding: 26px 32px; color: white; margin-bottom: 18px;
        box-shadow: 0 6px 24px rgba(11,47,107,.18); }
.hero h1 { color: white; font-size: 2.3rem; font-weight: 800; margin: 0; letter-spacing: -.5px; }
.hero p { color: #dce9fb; margin: 6px 0 14px; font-size: 1.02rem; }
.chip { display: inline-block; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.28);
        border-radius: 999px; padding: 4px 13px; margin: 0 6px 6px 0; font-size: .86rem; color: white; }
.chip b { font-weight: 700; }
.page-head { margin: 4px 0 14px; }
.page-head h2 { font-size: 1.55rem; font-weight: 750; margin: 0; color: #13233f; }
.page-head p { color: #5b6577; margin: 4px 0 0; font-size: 1rem; }
[data-testid="stMetric"] { background: white; border: 1px solid #e6eaf0; border-radius: 14px;
        padding: 14px 18px; box-shadow: 0 1px 3px rgba(16,24,40,.06); }
[data-testid="stMetricLabel"] p { color: #5b6577; font-weight: 600; font-size: .9rem; }
[data-testid="stMetricValue"] { color: #13233f; font-weight: 750; }
[data-testid="stPlotlyChart"] { background: white; border: 1px solid #e6eaf0; border-radius: 14px;
        padding: 6px 8px; box-shadow: 0 1px 3px rgba(16,24,40,.05); }
[data-testid="stSidebar"] { background: #f4f7fb; }
[data-testid="stSidebarNav"] span { font-weight: 500; }
/* colourful accents on number cards, a different colour per column */
[data-testid="stColumn"]:nth-child(6n+1) [data-testid="stMetric"] { border-top: 5px solid #257de0; }
[data-testid="stColumn"]:nth-child(6n+2) [data-testid="stMetric"] { border-top: 5px solid #f47230; }
[data-testid="stColumn"]:nth-child(6n+3) [data-testid="stMetric"] { border-top: 5px solid #00b894; }
[data-testid="stColumn"]:nth-child(6n+4) [data-testid="stMetric"] { border-top: 5px solid #f2a600; }
[data-testid="stColumn"]:nth-child(6n+5) [data-testid="stMetric"] { border-top: 5px solid #e24d8b; }
[data-testid="stColumn"]:nth-child(6n+6) [data-testid="stMetric"] { border-top: 5px solid #008a17; }
.banner { border-radius: 16px; padding: 18px 22px; margin: 2px 0 14px; border-left: 7px solid var(--c);
          background: linear-gradient(100deg, var(--bg) 0%, #ffffff 85%); }
.banner .sec { text-transform: uppercase; letter-spacing: 1.2px; font-size: .74rem; font-weight: 700; color: var(--c); }
.banner h2 { font-size: 1.65rem; font-weight: 800; margin: 2px 0 4px; color: #13233f; }
.banner p { color: #3d4859; margin: 0; font-size: 1.02rem; }
.howto { background: #fffaf0; border: 1px dashed #f2a600; border-radius: 12px; padding: 10px 16px;
         margin: 0 0 14px; color: #3d3320; font-size: .95rem; }
.howto b { color: #9a6500; }
.takeaway { background: linear-gradient(100deg, #e9fbf5 0%, #ffffff 90%); border-left: 6px solid #00b894;
            border-radius: 12px; padding: 12px 18px; margin: 8px 0 14px; font-size: 1.05rem; color: #10342b; }
.kpi { border-radius: 16px; padding: 16px 18px; color: white; height: 100%;
       box-shadow: 0 4px 14px rgba(16,24,40,.12); }
.kpi .ic { font-size: 1.5rem; }
.kpi .v { font-size: 2.1rem; font-weight: 800; line-height: 1.1; margin-top: 4px; }
.kpi .l { font-weight: 700; font-size: .95rem; margin-top: 2px; }
.kpi .s { font-size: .82rem; opacity: .9; margin-top: 4px; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; margin: 6px 0 16px; }
.kpi { margin-bottom: 10px; }
.step { flex: 1 1 130px; background: white; border: 1px solid #e6eaf0; border-radius: 14px; padding: 12px;
        text-align: center; box-shadow: 0 1px 3px rgba(16,24,40,.06); }
.step .n { width: 34px; height: 34px; border-radius: 50%; color: white; font-weight: 800; display: inline-flex;
           align-items: center; justify-content: center; margin-bottom: 6px; }
.step .t { font-weight: 700; color: #13233f; font-size: .92rem; }
.step .d { color: #5b6577; font-size: .8rem; margin-top: 2px; }
.sentence { font-size: 1.12rem; font-weight: 600; color: #13233f; background: #f4f7fb; border-radius: 12px;
            padding: 12px 16px; margin-bottom: 10px; }
.meter { height: 12px; border-radius: 999px; background: #e9edf3; overflow: hidden; margin: 4px 0 2px; }
.meter > div { height: 100%; border-radius: 999px; }
.note { background: #eef5ff; border-left: 4px solid #257de0; border-radius: 8px; padding: 10px 14px;
        color: #13233f; font-size: .95rem; margin: 6px 0 12px; }
.home-hero { background: linear-gradient(120deg, #0b2f6b 0%, #1b64be 55%, #0e8f7a 100%); border-radius: 22px;
        padding: 34px 34px 30px; color: white; margin: 0 0 18px; box-shadow: 0 8px 28px rgba(11,47,107,.20); }
.home-hero h1 { color: white; font-size: 2.8rem; font-weight: 800; margin: 0; letter-spacing: -.6px; }
.home-hero .tag { color: #dce9fb; font-size: 1.2rem; margin: 8px 0 0; max-width: 760px; line-height: 1.5; }
.big3 { display: flex; gap: 12px; flex-wrap: wrap; margin: 0 0 22px; }
.big3 > div { flex: 1 1 180px; background: white; border: 1px solid #e6eaf0; border-radius: 16px; padding: 16px 18px;
        box-shadow: 0 2px 8px rgba(16,24,40,.06); border-top: 5px solid var(--c); }
.big3 .v { font-size: 2.2rem; font-weight: 800; color: #13233f; line-height: 1.1; }
.big3 .l { color: #5b6577; font-size: .95rem; margin-top: 4px; }
.home-h { font-size: 1.35rem; font-weight: 800; color: #13233f; margin: 6px 0 10px; }
.tile-top { display: flex; align-items: center; gap: 12px; }
.tile-ic { width: 46px; height: 46px; border-radius: 14px; display: inline-flex; align-items: center;
        justify-content: center; font-size: 1.45rem; background: var(--bg); flex-shrink: 0; }
.tile-t { font-weight: 800; font-size: 1.08rem; color: #13233f; }
.tile-d { color: #5b6577; font-size: .92rem; margin: 8px 0 2px; min-height: 2.6em; }
.flow { display: flex; gap: 10px; flex-wrap: wrap; margin: 0 0 14px; }
.flow > div { flex: 1 1 200px; background: #f6f8fc; border-radius: 14px; padding: 14px 16px; }
.flow .n { font-weight: 800; color: var(--c); font-size: .8rem; letter-spacing: 1px; }
.flow .t { font-weight: 800; color: #13233f; font-size: 1.1rem; }
.flow .d { color: #5b6577; font-size: .92rem; }

.logo-hero { display: flex; align-items: center; justify-content: center; gap: 18px; flex-wrap: wrap;
        background: #ffffff; border: 1px solid #e6eaf0; border-radius: 22px; padding: 26px 28px;
        margin: 0 0 18px; box-shadow: 0 6px 24px rgba(16,24,40,.07); }
.lh-text { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.lh-word { font-family: Montserrat, Inter, sans-serif; font-weight: 600; font-size: 3.6rem; line-height: 1;
        letter-spacing: -1px; }
.lh-cura { color: #1c2a45; }
.lh-trace { background: linear-gradient(90deg, #138fa8, #00c4d4); -webkit-background-clip: text;
        background-clip: text; color: transparent; }
.lh-tag { display: flex; align-items: center; gap: 12px; }
.lh-tag span { flex: 1; height: 1.5px; background: #d3dce6; }
.lh-tag b { font-family: Montserrat, Inter, sans-serif; font-weight: 500; font-size: .85rem; letter-spacing: 4px;
        color: #3e5f82; white-space: nowrap; }
.lh-desc { color: #5b6577; font-size: 1rem; max-width: 560px; line-height: 1.5; }
.side-logo { display: flex; align-items: center; gap: 8px; margin: 0 0 4px; }
.side-logo b { font-family: Montserrat, Inter, sans-serif; font-weight: 600; font-size: 1.35rem; color: #1c2a45; }
.side-logo i { font-style: normal; font-family: Montserrat, Inter, sans-serif; font-weight: 600; font-size: 1.35rem;
        background: linear-gradient(90deg, #138fa8, #00c4d4); -webkit-background-clip: text; background-clip: text;
        color: transparent; }

/* ---------- phones and small tablets ---------- */
@media (max-width: 640px) {
  .logo-hero { padding: 18px 14px; gap: 10px; border-radius: 16px; flex-direction: column; text-align: center; }
  .lh-text { align-items: center; }
  .logo-hero svg { width: 84px; height: 84px; }
  .lh-word { font-size: 2.3rem; }
  .lh-tag b { font-size: .62rem; letter-spacing: 2.5px; }
  .lh-desc { font-size: .92rem; }
  .block-container { padding: .9rem .75rem 3rem !important; }
  .home-hero { padding: 22px 18px; border-radius: 16px; }
  .home-hero h1 { font-size: 2rem; }
  .home-hero .tag { font-size: 1rem; }
  .hero { padding: 18px 16px; border-radius: 14px; }
  .hero h1 { font-size: 1.7rem; }
  .hero p { font-size: .95rem; }
  .chip { font-size: .78rem; padding: 3px 10px; }
  .banner { padding: 14px 14px; border-left-width: 5px; }
  .banner h2 { font-size: 1.3rem; }
  .banner p, .howto, .note { font-size: .9rem; }
  .takeaway { font-size: .96rem; padding: 10px 12px; }
  .kpi { padding: 12px 14px; }
  .kpi .v { font-size: 1.6rem; }
  .step { flex: 1 1 42%; }
  .sentence { font-size: 1rem; }
  .tile-d { min-height: 0; }
  [data-testid="stPlotlyChart"] { padding: 2px; border-radius: 10px; }
  .modebar-container { display: none !important; }
  .big3 > div { flex: 1 1 30%; padding: 10px 10px; }
  .big3 .v { font-size: 1.35rem; }
  .big3 .l { font-size: .74rem; }
}
</style>
""", unsafe_allow_html=True)


# ---------------- loading (cached, so the page stays fast) ----------------
@st.cache_data
def load():
    data, indicators, topic = o.load_all()
    con = sqlite3.connect(o.DB)
    mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ?", con, params=(o.DATASET,))
    try:
        dev = pd.read_sql("SELECT * FROM development_check", con)
        notes = pd.read_sql("SELECT * FROM failure_notes", con)
    except Exception:
        dev, notes = pd.DataFrame(), pd.DataFrame(columns=["id", "note"])
    con.close()
    abc = pd.read_csv(o.ABC_CSV) if os.path.exists(o.ABC_CSV) else pd.DataFrame()
    return data, indicators, topic, mem, dev, notes, abc


def short(name, n=60):
    return name if len(name) <= n else name[: n - 1] + "…"


@st.cache_data
def pair_stats():
    """Every testable pair: correlation in the discovery states and the hidden
    states (same 70/30 split as the research sessions). Worked out once."""
    data, indicators, topic = o.load_all()
    disc, hold = o.split_states(data, [0.7, 0.3])
    rows = []
    for x, y in o.combinations(indicators, 2):
        if o.is_obvious(x, y, topic):
            continue
        a = disc[[x, y]].dropna()
        if len(a) < 100:
            continue
        b = hold[[x, y]].dropna()
        rd, pd_ = stats.spearmanr(a[x], a[y])
        rh, ph = stats.spearmanr(b[x], b[y]) if len(b) >= 3 else (0.0, 1.0)
        rows.append((x, y, float(rd), float(pd_), len(a), float(rh), float(ph), len(b)))
    return pd.DataFrame(rows, columns=["x", "y", "rho_d", "p_d", "n_d", "rho_h", "p_h", "n_h"])


@st.cache_resource
def race_setup():
    return o.experiment_setup()


def card_id(i):
    return f"{o.PREFIX}-{int(i):04d}"


def is_phone():
    """True when the visitor uses a phone (from the browser's User-Agent)."""
    try:
        ua = st.context.headers.get("User-Agent", "")
    except Exception:
        return False
    return any(k in ua for k in ("Mobi", "Android", "iPhone"))


def _wrap(text, width):
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return "<br>".join(lines)


def _phone_label(text, width=24):
    parts = str(text).split("<br>")
    return "<br>".join(p_ if len(p_) <= width else p_[: width - 1] + "…" for p_ in parts)


def phone_fit(fig):
    """Make a chart readable on a narrow phone screen: shorter labels, wrapped title, smaller text."""
    fig.update_layout(font=dict(size=11), title_font=dict(size=13),
                      margin=dict(l=4, r=30), legend=dict(font=dict(size=10)))
    t = fig.layout.title.text
    if t:
        fig.update_layout(title_text=_wrap(t, 38))
    for axis, key in (("yaxis", "y"), ("xaxis", "x")):
        cats = []
        for tr in fig.data:
            vals = getattr(tr, key, None)
            if vals is not None and len(vals) and all(isinstance(v, str) for v in vals):
                cats += [v for v in vals if v not in cats]
        if cats and max(len(c) for c in cats) > 24:
            getattr(fig.layout, axis).update(tickmode="array", tickvals=cats,
                                             ticktext=[_phone_label(c) for c in cats], tickfont=dict(size=10))
    return fig


def style(fig, height=420):
    fig.update_layout(height=height, plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(color=INK, size=13, family="Inter, Segoe UI, sans-serif"),
                      title_font=dict(size=16, color="#13233f"),
                      margin=dict(l=10, r=45, t=50, b=10), bargap=0.25,
                      hoverlabel=dict(bgcolor="white", font_color=INK, bordercolor=GRID))
    fig.update_traces(selector=dict(type="bar"), marker_cornerradius=4)
    leg = fig.layout.legend
    if fig.layout.showlegend is not False and (leg.y is None or leg.y >= 0):
        fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                                      bgcolor="rgba(0,0,0,0)"),
                          title=dict(y=0.985, yanchor="top"), margin=dict(t=88))
    fig.update_xaxes(gridcolor=GRID, linecolor=GREY, zeroline=False, title_font_color=INK2)
    fig.update_yaxes(gridcolor=GRID, linecolor=GREY, zeroline=False, title_font_color=INK2)
    if is_phone():
        phone_fit(fig)
    return fig


def scatter(data, x, y, highlight=None):
    """One dot per district; Tamil Nadu in orange; one chosen district ringed."""
    t = data[["State", "District", x, y]].dropna()
    fig = go.Figure()
    for is_tn, colour, label in [(False, BLUE, "Other districts"), (True, ORANGE, "Tamil Nadu")]:
        g = t[(t["State"] == "Tamil Nadu") == is_tn]
        fig.add_trace(go.Scatter(
            x=g[x], y=g[y], mode="markers", name=f"{label} ({len(g)})",
            marker=dict(color=colour, size=9 if is_tn else 7, opacity=0.95 if is_tn else 0.55,
                        line=dict(color="white", width=1)),
            customdata=g[["District", "State"]],
            hovertemplate="<b>%{customdata[0]}</b>, %{customdata[1]}<br>"
                          "x: %{x}<br>y: %{y}<extra></extra>"))
    if highlight:
        state, district = highlight
        h = t[(t["State"] == state) & (t["District"] == district)]
        if len(h):
            fig.add_trace(go.Scatter(
                x=h[x], y=h[y], mode="markers+text", name=district, text=[district],
                textposition="top center", textfont=dict(color=INK, size=13),
                marker=dict(color="rgba(0,0,0,0)", size=18, line=dict(color=INK, width=2.5)),
                hovertemplate=f"<b>{district}</b>, {state}<br>x: %{{x}}<br>y: %{{y}}<extra></extra>"))
    fig.update_layout(xaxis_title=short(x, 80), yaxis_title=short(y, 50),
                      legend=dict(orientation="h", y=1.08, x=0))
    return style(fig, 460)


if not os.path.exists(o.DB):
    st.error("No memory found yet. Run curatrace.py and choose option 5 first.")
    st.stop()

data, indicators, topic, mem, dev, notes, abc = load()
for _c in ("topic_x", "topic_y"):            # a few indicators have no topic in the source file
    mem[_c] = mem[_c].fillna("Other").replace("", "Other")
tested = mem[mem["p_disc"].notna()]
validated = mem[mem["label"] == "Validated"]
failed = mem[mem["reason"].str.startswith("failed", na=False)]
n_survive = int((dev["verdict"] == "Survives development check").sum()) if not dev.empty else None

def logo_mark(size=120, dark=False):
    """CuraTrace mark (vector): open C, two plus signs, pulse line, wave."""
    k = "d" if dark else "l"
    wave = "#2a9fc0" if dark else f"url(#ct-w{k})"
    mesh = "#5d8fc0" if dark else "#a7d8ee"
    pulse = "#ffffff" if dark else f"url(#ct-pu{k})"
    gap = "#0f2a4f" if dark else "#ffffff"
    return f"""<svg width="{size}" height="{size}" viewBox="0 0 200 200" role="img" aria-label="CuraTrace logo">
<defs>
<linearGradient id="ct-c{k}" x1="0.75" y1="0" x2="0.35" y2="1"><stop offset="0" stop-color="#0bb5c6"/><stop offset="0.5" stop-color="#0b6f9c"/><stop offset="1" stop-color="#10b4c8"/></linearGradient>
<linearGradient id="ct-p1{k}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#14b0c8"/><stop offset="1" stop-color="#0b86b8"/></linearGradient>
<linearGradient id="ct-p2{k}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0d78ad"/><stop offset="1" stop-color="#0a5d93"/></linearGradient>
<linearGradient id="ct-pu{k}" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#0d9fbf"/><stop offset="0.5" stop-color="#1172c4"/><stop offset="1" stop-color="#17c2cf"/></linearGradient>
<linearGradient id="ct-w{k}" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#0ea9c4"/><stop offset="1" stop-color="#5fe3d8"/></linearGradient>
<mask id="ct-m{k}"><rect width="200" height="200" fill="#fff"/><circle cx="108" cy="102" r="66" fill="#000"/><polygon points="112,102 249,-163 400,-163 400,400 255,400" fill="#000"/></mask>
</defs>
<circle cx="100" cy="104" r="84" fill="url(#ct-c{k})" mask="url(#ct-m{k})"/>
<path d="M60 176 C 100 196, 162 178, 198 126 C 196 162, 150 200, 94 197 C 80 195, 68 188, 60 176 Z" fill="{wave}"/>
<g fill="none" stroke="{mesh}" stroke-width="1.6" stroke-linecap="round"><path d="M92 182 C 128 182, 166 166, 196 128"/><path d="M98 172 C 132 172, 166 156, 194 124"/><path d="M104 162 C 136 162, 166 148, 192 121"/><path d="M110 152 C 140 152, 166 140, 190 119"/><path d="M126 186 C 136 170, 140 156, 140 146"/><path d="M146 182 C 154 168, 158 154, 158 140"/><path d="M166 170 C 172 158, 174 146, 174 132"/></g>
<path d="M8 92 C 12 106, 32 114, 60 110" fill="none" stroke="#12b2c6" stroke-width="7" stroke-linecap="round"/>
<polyline points="60,110 72,110 78,100 85,116 92,110 102,110 110,54 119,140 127,100 133,110 160,108 194,104" fill="none" stroke="{pulse}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="116" y="30" width="40" height="14" rx="2.5" fill="url(#ct-p1{k})"/><rect x="129" y="17" width="14" height="40" rx="2.5" fill="url(#ct-p1{k})"/>
<g stroke="{gap}" stroke-width="3" paint-order="stroke"><rect x="136" y="48" width="40" height="14" rx="2.5" fill="url(#ct-p2{k})"/><rect x="149" y="35" width="14" height="40" rx="2.5" fill="url(#ct-p2{k})"/></g>
<path d="M162 70 L165 79 L174 82 L165 85 L162 94 L159 85 L150 82 L159 79 Z" fill="#14b8c9"/>
<path d="M178 60 L179.6 64.4 L184 66 L179.6 67.6 L178 72 L176.4 67.6 L172 66 L176.4 64.4 Z" fill="#1aa3cf"/>
<circle cx="150" cy="96" r="2" fill="#1aa3cf"/>
</svg>"""


def hero():
    st.markdown(f"""
<div class="hero">
  <h1>{o.NAME}</h1>
  <p>An autonomous engine that asks its own questions about India's health data, tests them
  honestly, checks them on states it has never seen, and remembers its mistakes.</p>
  <span class="chip"><b>{len(mem):,}</b> links tested</span>
  <span class="chip"><b>{len(validated):,}</b> validated</span>
  <span class="chip"><b>{n_survive if n_survive is not None else "-"}</b> survive the wealth check</span>
  <span class="chip"><b>{len(failed)}</b> failures explained</span>
  <span class="chip">NFHS-5 · 707 districts · 2019-21</span>
  <span class="chip">🆕 Re-tested on NFHS-6 (2023-24)</span>
  <span class="chip">Associations, never causes</span>
</div>""", unsafe_allow_html=True)


SECTIONS = {  # page title -> (section, colour, light background)
    "Discoveries": ("#1b64be", "#e8f1fd"), "Live lab": ("#d6457f", "#fde9f1"),
    "Health atlas": ("#00a888", "#e3f8f3"), "Memory and proof": ("#e76624", "#fdeee6"),
    "Time machine": ("#7a5af8", "#f0ecfe"), "About": ("#5b4bdb", "#eeebfd")}
PAGE_SECTION = {"Discoveries overview": "Discoveries", "Overview": "Discoveries", "Explore a finding": "Discoveries", "Real surprises": "Discoveries",
                "Failures explained": "Discoveries", "Test any pair": "Live lab", "What if?": "Live lab",
                "Health issues": "Health atlas", "Women and men": "Health atlas", "Age groups": "Health atlas",
                "Tamil Nadu explorer": "Health atlas", "What memory learned": "Memory and proof",
                "Does memory help?": "Memory and proof", "Trends 2015": "Time machine",
                "Changing together": "Time machine", "Ask CuraTrace": "Live lab",
                "Send us a question": "Live lab", "NFHS-6 retest": "Time machine",
                "About and method": "About"}
HOW_TO_READ = {
    "Discoveries overview": "Each bar is one stage of checking. CuraTrace starts with every possible pair of health "
                "numbers and keeps only the links that pass every test.",
    "Overview": "Each bar is one stage of checking. CuraTrace starts with every possible pair of health "
                "numbers and keeps only the links that pass every test.",
    "Explore a finding": "Each dot is one district. If the dots slope <b>up</b>, both numbers rise together; "
                         "if they slope <b>down</b>, one rises as the other falls. Orange dots = Tamil Nadu.",
    "Real surprises": "<b>Grey dot</b> = how strong the link was. <b>Blue dot</b> = how strong it still is after "
                      "removing the effect of wealth and schooling. A blue dot far to the right = a real surprise.",
    "Failures explained": "<b>Green bars</b> = states where the link went the same way. <b>Red bars</b> = states "
                          "where it reversed. Many red bars mean the link was only true in some regions.",
    "Test any pair": "Pick two numbers and press <b>Run the test</b>. Watch each check happen. "
                     "The verdict uses exactly the same rules as CuraTrace's research sessions.",
    "Ask CuraTrace": "Type an everyday word such as <b>stunting</b>, <b>diabetes</b> or <b>toilet</b>. "
                  "CuraTrace finds the matching health numbers and answers from its memory of 3,655 tested links. "
                  "<b>Green</b> = held on hidden states, 💡 = still there after removing wealth, "
                  "🔁 = came back in NFHS-6.",
    "Send us a question": "Fill in the form below. Your question goes to the student team, not to a computer. "
                          "Please do not write any personal health details.",
    "What if?": "Move a slider. If the share that held up stays high, our findings do not depend on one "
                "lucky setting.",
    "Health issues": "<b>Blue dot</b> = India's typical district. <b>Orange diamond</b> = the state you chose. "
                     "The bar chart below ranks every state; your state is orange.",
    "Women and men": "<b>Orange</b> = women, <b>blue</b> = men. The longer the grey line between them, "
                     "the bigger the gap.",
    "Age groups": "Compare the <b>blue</b> (India) and <b>orange</b> (your state) bars at each age. "
                  "In the cards below, <b>green</b> means better than India and <b>red</b> means worse.",
    "Tamil Nadu explorer": "Each bar shows how far the district is from districts that are similar to it in "
                           "development. Orange = above them, blue = below them.",
    "What memory learned": "Longer bar = that kind of idea held up more often. This is what CuraTrace "
                           "learns and uses to choose its next ideas.",
    "Trends 2015": "Each point is one survey: <b>NFHS-4 (2015–16)</b>, <b>NFHS-5 (2019–21)</b> and "
                   "<b>NFHS-6 (2023–24, provisional)</b>. <b>Blue</b> = India's typical district, "
                   "<b>orange</b> = the state you chose.",
    "Changing together": "Each dot is one district. Across: how much the first number <b>changed</b> from "
                         "2015–16 to 2019–21. Up: how much the second number changed. A slope means districts "
                         "that improved in one also changed in the other.",
    "NFHS-6 retest": "<b>Green</b> = the NFHS-5 finding showed up again in brand-new NFHS-6 data. "
                     "<b>Red</b> = it did not. Dots near the diagonal line = same strength both times.",
    "Does memory help?": "Taller bars on the left chart are better. Shorter bars on the right chart are better. "
                         "Press <b>Start the race</b> to watch the versions compete live.",
}


def head(title, text):
    name = title.split(" ", 1)[1] if " " in title else title
    key = next((k for k in PAGE_SECTION if name.startswith(k)), None)
    sec = PAGE_SECTION.get(key, "Discoveries")
    colour, light = SECTIONS[sec]
    if key != "Overview":                     # the home page already has the big banner
        st.markdown(f'<div class="banner" style="--c:{colour};--bg:{light}"><div class="sec">{sec}</div>'
                    f'<h2>{title}</h2><p>{text}</p></div>', unsafe_allow_html=True)
    if key in HOW_TO_READ:
        st.markdown(f'<div class="howto">💡 <b>How to read this:</b> {HOW_TO_READ[key]}</div>',
                    unsafe_allow_html=True)


def takeaway(text):
    st.markdown(f'<div class="takeaway">✨ <b>Key takeaway:</b> {text}</div>', unsafe_allow_html=True)


def strength_word(rho):
    a = abs(rho)
    return "very strong" if a >= 0.7 else "strong" if a >= 0.5 else "moderate" if a >= 0.3 else "weak"


def plain(x, y, rho):
    """A finding as an everyday sentence."""
    way = "also have more" if rho > 0 else "tend to have less"
    x, y = (v.replace(" (%)", "").replace("(%)", "") for v in (x, y))
    return (f"Districts with more <i>{short(x, 70).lower()}</i> {way} "
            f"<i>{short(y, 70).lower()}</i> — a <b>{strength_word(rho)}</b> link.")


def meter(rho, colour):
    return (f'<div class="meter"><div style="width:{min(abs(rho), 1) * 100:.0f}%;background:{colour}"></div></div>'
            f'<div style="font-size:.8rem;color:#5b6577">Link strength {abs(rho):.2f} of 1 '
            f'({strength_word(rho)})</div>')


def kpi_row(items):
    cols = st.columns(len(items))
    for col_, (icon, value, label, sub, colour) in zip(cols, items):
        col_.markdown(f'<div class="kpi" style="background:linear-gradient(135deg,{colour} 0%,{colour}cc 100%)">'
                      f'<div class="ic">{icon}</div><div class="v">{value}</div><div class="l">{label}</div>'
                      f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)


district_names = sorted(f"{d} ({s_})" for s_, d in zip(data["State"], data["District"]))


def pick_district(label, key):
    chosen = st.selectbox(label, ["(none)"] + district_names, key=key)
    if chosen == "(none)":
        return None
    district, state = chosen[:-1].rsplit(" (", 1)
    return state, district

# ---------------- HOME (light landing page) ----------------
def page_home():
    try:
        _, rt = time_tables()
        nv = int((rt["label_nfhs5"] == "Validated").sum())
        held = int((rt["verdict"] == "Held again in NFHS-6").sum())
        six = f"{held / nv:.0%}" if nv else "-"
    except Exception:
        six = "-"
    st.markdown(f"""
<div class="logo-hero">
  {logo_mark(132)}
  <div class="lh-text">
    <div class="lh-word"><span class="lh-cura">Cura</span><span class="lh-trace">Trace</span></div>
    <div class="lh-tag"><span></span><b>VERIFIED HEALTH INSIGHTS</b><span></span></div>
    <div class="lh-desc">A computer program that asks its own questions about India's health data,
    checks every answer honestly, and remembers what it learns.</div>
  </div>
</div>
<div class="big3">
  <div style="--c:#257de0"><div class="v">{len(mem):,}</div><div class="l">health links tested</div></div>
  <div style="--c:#00a888"><div class="v">{len(validated):,}</div><div class="l">passed every check</div></div>
  <div style="--c:#7a5af8"><div class="v">{six}</div><div class="l">came back in new 2023–24 data</div></div>
</div>
<div class="home-h">What would you like to do?</div>
""", unsafe_allow_html=True)
    tiles = [
        (P_ASK, "💬", "#fde9f1", "Ask CuraTrace", "Ask a question in simple words, like “stunting” or “toilet”."),
        (P_OVERVIEW, "🔎", "#e8f1fd", "See the discoveries", "What CuraTrace found, and how it checked each finding."),
        (P_ISSUES, "🩺", "#e3f8f3", "Health of my state", "Compare any state with India on any health issue."),
        (P_TRENDS, "📈", "#f0ecfe", "Change over time", "How districts changed from 2015 to 2024."),
        (P_ABOUT, "⚙️", "#fff4dc", "How CuraTrace works", "The method, the data, and what it cannot do."),
        (P_REQUEST, "✉️", "#fdeee6", "Send us a question", "Tell the student team what you want to know."),
    ]
    for row in (tiles[:3], tiles[3:]):
        cols = st.columns(3)
        for col_, (pg_, ic, bg, t, d) in zip(cols, row):
            with col_.container(border=True):
                st.markdown(f'<div class="tile-top"><span class="tile-ic" style="--bg:{bg}">{ic}</span>'
                            f'<span class="tile-t">{t}</span></div><div class="tile-d">{d}</div>',
                            unsafe_allow_html=True)
                st.page_link(pg_, label="Open  →")
    st.markdown("""
<div class="home-h" style="margin-top:18px">How it works, in three steps</div>
<div class="flow">
  <div style="--c:#257de0"><div class="n">STEP 1</div><div class="t">Ask</div>
    <div class="d">CuraTrace picks two health numbers and asks: do they rise and fall together across districts?</div></div>
  <div style="--c:#00a888"><div class="n">STEP 2</div><div class="t">Test</div>
    <div class="d">It checks for luck, re-tests on states it never saw, and asks whether wealth explains it.</div></div>
  <div style="--c:#7a5af8"><div class="n">STEP 3</div><div class="t">Remember</div>
    <div class="d">Every result, even every failure, is saved, so CuraTrace learns which ideas are worth testing.</div></div>
</div>
<div class="note">CuraTrace finds <b>links, never causes</b>, and works only with public, combined district
figures from the National Family Health Survey. No personal records.</div>
""", unsafe_allow_html=True)


# ---------------- 1. OVERVIEW ----------------
def page_overview():
    head('📊 Discoveries overview', 'How thousands of possible links narrow down to a few trustworthy findings.')
    hero()
    kpi_row([("🔍", f"{len(mem):,}", "Links tested", "every possible pair of health numbers", "#1b64be"),
             ("🎯", f"{(mem['label'].isin(['Supported', 'Validated'])).sum():,}", "Passed first checks",
              "not luck, and strong enough", "#7a5af8"),
             ("✅", f"{len(validated):,}", "Validated", "held on states CuraTrace never saw", "#00a888"),
             ("💡", "-" if n_survive is None else f"{n_survive:,}", "Real surprises",
              "still there after removing wealth", "#e76624"),
             ("🕵️", f"{len(failed):,}", "Failures explained", "kept on record, never hidden", "#d6457f")])
    st.markdown("#### ⚙️ How CuraTrace works")
    steps_html = "".join(
        f'<div class="step"><div class="n" style="background:{c_}">{i}</div><div class="t">{t}</div>'
        f'<div class="d">{d}</div></div>'
        for i, (t, d, c_) in enumerate([
            ("Clean the data", "fix errors, drop fake zeros", "#1b64be"),
            ("Ask a question", "pick two health numbers", "#7a5af8"),
            ("Test it", "how strongly do they move together?", "#d6457f"),
            ("Luck check", "remove chance findings", "#e76624"),
            ("Surprise test", "re-check on hidden states", "#f2a600"),
            ("Wealth check", "is it just richer districts?", "#00a888"),
            ("Remember", "learn what works, try again", "#008a17")], 1))
    st.markdown(f'<div class="steps">{steps_html}</div>', unsafe_allow_html=True)

    steps = [("All possible pairs", len(mem)),
             ("Not obvious, enough data", len(tested)),
             ("Passed the luck check", int((tested["p_disc_adj"] < 0.05).sum())),
             ("…and moderate or stronger", int(mem["label"].isin(["Supported", "Validated"]).sum())),
             ("…and held on hidden states", len(validated))]
    if n_survive is not None:
        steps.append(("…and survive wealth check*", n_survive))
    ramp = ["#b5d5f8", "#84b9f3", "#5aa1ef", "#338ced", "#1b64be", "#0f4a94"][-len(steps):]
    fig = go.Figure(go.Bar(x=[s[1] for s in steps], y=[s[0] for s in steps], orientation="h",
                           marker_color=ramp, text=[f"{s[1]:,}" for s in steps],
                           textposition=["inside" if s[1] > len(mem) * 0.4 else "outside" for s in steps],
                           insidetextanchor="end", cliponaxis=False,
                           hovertemplate="%{y}: %{x:,}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(range=[0, len(mem) * 1.1])
    fig.update_layout(title="From thousands of ideas to a few trustworthy findings", showlegend=False)
    st.plotly_chart(style(fig, 360), width="stretch")
    st.caption("*The development check skips links that involve the four development "
               "indicators themselves (clean fuel, sanitation, electricity, women's schooling).")
    if n_survive:
        takeaway(f"Out of <b>{len(mem):,}</b> possible links, only <b>{len(validated)}</b> passed every test, "
                 f"and <b>{n_survive}</b> remain even after removing the effect of wealth. "
                 f"CuraTrace throws away far more ideas than it keeps, which is why its findings can be trusted.")
    st.markdown("#### 🚀 Explore")
    tiles = st.columns(4)
    for col_, (pg_, txt) in zip(tiles, [(P_TEST, "Test any two health numbers live"),
                                        (P_GENDER, "Compare women and men"),
                                        (P_AGE, "See health across age groups"),
                                        (P_MEMORY, "Watch memory learn in a live race")]):
        with col_.container(border=True):
            st.page_link(pg_, label=pg_.title, icon=pg_.icon)
            st.caption(txt)

# ---------------- 2. EXPLORE A FINDING ----------------
def page_explore():
    head('🔬 Explore a finding', "Every validated link, with its full evidence. Tamil Nadu's 32 districts are orange.")
    show = validated.copy()
    if not dev.empty:
        show = show.merge(dev[["id", "rho_partial", "rho_partial_hold", "verdict"]], on="id", how="left")
    show["verdict"] = show.get("verdict", pd.Series(dtype=str)).fillna("Not checked")
    choice_filter = st.radio("Show", ["All validated", "Only real surprises (survive development check)"],
                             horizontal=True)
    if choice_filter.startswith("Only"):
        show = show[show["verdict"] == "Survives development check"]
    show = show.assign(strength=show["rho_hold"].abs()).sort_values("strength", ascending=False)
    q = st.text_input("🔎 Search findings", placeholder="Type a word, e.g. anaemia, diabetes, tobacco, vaccination")
    if q.strip():
        text = q.strip().lower()
        # understand everyday words too: "diabetes" -> "blood sugar", "toilet" -> "sanitation"
        groups = [[text, SYNONYMS[text]]] if text in SYNONYMS else \
                 [[w] + ([SYNONYMS[w]] if w in SYNONYMS else []) for w in text.split()]
        hay = (show["x"] + " " + show["y"] + " " + show["topic_x"] + " " + show["topic_y"]).str.lower()
        show = show[hay.apply(lambda h: all(any(w in h for w in g) for g in groups))]
        st.caption(f"{len(show)} findings mention “{q.strip()}”.")
    if show.empty:
        note = no_match_note(q) if q.strip() else None
        qq = re.escape(q.strip().lower())
        place = bool(qq) and len(qq) > 2 and any(re.search(r"\b" + qq, str(x).lower()) for x in
                                                  pd.concat([data["State"], data["District"]]).dropna().unique())
        if place:
            st.info("This search looks for **health topics**, not places. To see a state or district, use "
                    "**Highlight a district** on any finding (Tamil Nadu's districts are always orange), or open "
                    "the **Tamil Nadu explorer** and **Health atlas** pages.")
        elif note:
            st.info(note)
        elif q.strip() and not find_indicators(q):
            st.warning("This topic is not among the health numbers in the NFHS district data, so CuraTrace could "
                       "not test it. Try another word, such as 'anaemia' or 'child'.")
        else:
            st.warning("CuraTrace tested this topic, but none of its links passed every check. That is also an "
                       "answer: nothing strong and reliable goes with it in this data.")
        return
    table = show.assign(ID=show["id"].map(card_id))[["ID", "x", "y", "rho_disc", "rho_hold", "verdict"]].rename(
        columns={"x": "Indicator 1", "y": "Indicator 2", "rho_disc": "Strength (learned states)",
                 "rho_hold": "Strength (hidden states)", "verdict": "Wealth check"}).round(2)
    st.download_button(f"⬇️ Download these {len(show)} findings (CSV, opens in Excel)",
                       table.to_csv(index=False).encode("utf-8"), file_name="curatrace_findings.csv",
                       mime="text/csv")
    labels = {f"{card_id(r.id)}  ·  {short(r.x, 55)}  ↔  {short(r.y, 55)}": r.id for r in show.itertuples()}
    c1, c2 = st.columns([3, 1])
    pick = c1.selectbox(f"Choose one of {len(labels)} findings", list(labels))
    with c2:
        mark = pick_district("Highlight a district", "explore_district")
    if pick:
        r = show[show["id"] == labels[pick]].iloc[0]
        left, right = st.columns([3, 2])
        left.plotly_chart(scatter(data, r["x"], r["y"], mark), width="stretch")
        tn = data[data["State"] == "Tamil Nadu"][[r["x"], r["y"]]].dropna()
        tn_rho = stats.spearmanr(tn[r["x"]], tn[r["y"]])[0] if len(tn) >= 10 else None
        with right:
            st.markdown(f"### {card_id(r['id'])}  :green-badge[VALIDATED]")
            st.markdown(f'<div class="sentence">{plain(r["x"], r["y"], r["rho_disc"])}</div>',
                        unsafe_allow_html=True)
            st.markdown("**On states CuraTrace learned from**" + meter(r["rho_disc"], BLUE), unsafe_allow_html=True)
            st.markdown("**On hidden states it never saw**" + meter(r["rho_hold"], "#00a888"),
                        unsafe_allow_html=True)
            if pd.notna(r.get("rho_partial")):
                st.markdown("**After removing wealth and schooling**" + meter(r["rho_partial"], "#e76624"),
                            unsafe_allow_html=True)
            with st.expander("Full statistics"):
                st.markdown(f"**Hypothesis:** across districts, *{r['x']}* is associated with *{r['y']}*.")
                st.markdown(f"**Topics:** {r['topic_x']} × {r['topic_y']}")
                st.markdown(f"**Discovery states:** rho = {r['rho_disc']:+.2f} "
                            f"(n = {int(r['n_disc'])}), corrected p = {r['p_disc_adj']:.1e}")
                st.markdown(f"**Hidden states:** rho = {r['rho_hold']:+.2f} (n = {int(r['n_hold'])}), "
                            f"p = {r['p_hold']:.1e}")
                if pd.notna(r.get("rho_partial")):
                    st.markdown(f"**Development check:** {r['verdict']} — rho {r['rho_disc']:+.2f} → "
                                f"{r['rho_partial']:+.2f} with wealth and schooling held steady")
            if tn_rho is not None:
                st.markdown(f"**In Tamil Nadu alone:** a {strength_word(tn_rho)} link "
                            f"({'same' if (tn_rho > 0) == (r['rho_disc'] > 0) else 'opposite'} direction, "
                            f"rho {tn_rho:+.2f})")
            st.info("Association, not cause. District averages do not describe individuals.")
            st.download_button("⬇️ Download this Evidence Card", evidence_text(r, tn_rho, len(tn)),
                               file_name=f"{card_id(r['id'])}_evidence_card.txt", mime="text/plain")


def evidence_text(r, tn_rho, tn_n):
    """The full Evidence Card as plain text, ready to save or print."""
    lines = [f"{o.NAME} - EVIDENCE CARD", "=" * 60,
             f"Discovery ID            : {card_id(r['id'])}",
             "Evidence level          : VALIDATED",
             f"In plain words          : {plain(r['x'], r['y'], r['rho_disc']).replace('<i>', '').replace('</i>', '').replace('<b>', '').replace('</b>', '')}",
             f"Hypothesis              : Across districts, '{r['x']}' is associated with '{r['y']}'",
             f"Topics                  : {r['topic_x']} x {r['topic_y']}",
             f"Data                    : {o.DATASET} ({o.PERIOD}), district level",
             "Method                  : Spearman rank correlation; Benjamini-Hochberg luck check across all "
             "pairs tested; re-test on 30% of states held out",
             f"Discovery result        : rho = {r['rho_disc']:+.2f}, corrected p = {r['p_disc_adj']:.1e}, "
             f"n = {int(r['n_disc'])} districts",
             f"Independent validation  : PASSED. Hidden states: rho = {r['rho_hold']:+.2f}, "
             f"p = {r['p_hold']:.1e}, n = {int(r['n_hold'])} districts"]
    if pd.notna(r.get("rho_partial")):
        lines.append(f"Development check       : {r['verdict']}: rho {r['rho_disc']:+.2f} -> {r['rho_partial']:+.2f} "
                     "with wealth and schooling held steady")
    if tn_rho is not None:
        lines.append(f"Tamil Nadu case study   : rho = {tn_rho:+.2f}, n = {tn_n} districts")
    lines += ["Alternative explanations: Both may be driven by a third factor such as wealth, urbanisation "
              "or education (confounding).",
              "Limitations             : Association, NOT cause. District averages do not apply to individuals. "
              "Cross-sectional data from 2019-21 (partly COVID period).",
              f"Reproduce               : memory row id {int(r['id'])}, seed {o.SEED}", "=" * 60]
    return "\n".join(lines)

# ---------------- 3. REAL SURPRISES ----------------
def page_surprises():
    head('💡 Real surprises', 'Links that are still there after holding wealth and schooling steady.')
    if dev.empty:
        st.warning("Run curatrace.py option 7 (deeper checks) to see this page.")
    else:
        st.markdown("Many links are simply **richer, better-educated districts doing better on "
                    "everything**. Here CuraTrace holds development steady (clean fuel, sanitation, "
                    "electricity, women's schooling) and asks which links are **still there**.")
        d = dev.merge(mem[["id", "x", "y"]], on="id")
        surv = d[d["verdict"] == "Survives development check"].copy()
        surv["kept"] = surv["rho_partial"].abs()
        top = surv.sort_values("kept", ascending=False).head(15).iloc[::-1]
        names = [f"{card_id(i)} · {short(a, 36)}<br>↔ {short(b, 36)}"
                 for i, a, b in zip(top["id"], top["x"], top["y"])]
        fig = go.Figure()
        for _, (nm, a, b) in enumerate(zip(names, top["rho_disc"].abs(), top["rho_partial"].abs())):
            fig.add_trace(go.Scatter(x=[a, b], y=[nm, nm], mode="lines",
                                     line=dict(color=GREY, width=2), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=top["rho_disc"].abs(), y=names, mode="markers", name="Before",
                                 marker=dict(color=GREY, size=10),
                                 hovertemplate="Before: %{x:.2f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=top["rho_partial"].abs(), y=names, mode="markers",
                                 name="After holding development steady",
                                 marker=dict(color=BLUE, size=10, line=dict(color="white", width=1)),
                                 hovertemplate="After: %{x:.2f}<extra></extra>"))
        fig.update_layout(title="Strongest links that survive the development check",
                          xaxis_title="Strength of link (|rho|)", legend=dict(orientation="h", y=1.08),
                          xaxis_range=[0, top["rho_disc"].abs().max() + 0.05])
        fig.update_yaxes(tickfont=dict(size=11))
        st.plotly_chart(style(fig, 760), width="stretch")
        c1, c2 = st.columns(2)
        c1.metric("Survive", f"{len(surv)} of {len(d)}")
        c2.metric("Explained by development", f"{len(d) - len(surv)} of {len(d)}")
        with st.expander("See every link and its verdict"):
            st.dataframe(d.assign(ID=d["id"].map(card_id))[["ID", "x", "y", "rho_disc", "rho_partial",
                                                             "rho_partial_hold", "verdict"]].round(2),
                         width="stretch", hide_index=True)

# ---------------- 4. FAILURES EXPLAINED ----------------
def page_failures():
    head('🕵️ Failures explained', "Links that failed the surprise test, and CuraTrace's own explanation of why.")
    st.markdown("These links looked real in the discovery states but **failed the surprise test** "
                "on hidden states. CuraTrace keeps every failure and explains it.")
    f = failed.merge(notes, on="id", how="left")
    f["note"] = f["note"].fillna("Run option 7 for an explanation.")
    labels = {f"{card_id(r.id)}  ·  {short(r.x, 50)}  ↔  {short(r.y, 50)}": r.id for r in f.itertuples()}
    water = [i for i, r in enumerate(f.itertuples()) if "drinkingwater" in r.x + r.y]
    default = water[0] if water else 0
    pick = st.selectbox(f"Choose one of {len(labels)} failures", list(labels), index=default)
    if pick:
        r = f[f["id"] == labels[pick]].iloc[0]
        st.markdown(f"### {card_id(r['id'])}  :red-badge[FAILED VALIDATION]")
        st.markdown(f"**Discovery states:** rho = {r['rho_disc']:+.2f} → **hidden states:** "
                    f"rho = {r['rho_hold']:+.2f} ({r['reason']})")
        st.markdown(f"**Why, according to CuraTrace:** {r['note']}")
        _, holdout = o.split_states(data, [0.7, 0.3])
        rows = o.state_breakdown(holdout, r["x"], r["y"])
        if rows:
            sb = pd.DataFrame(rows, columns=["State", "rho", "p", "n"]).sort_values("rho")
            same = (sb["rho"] > 0) == (r["rho_disc"] > 0)
            fig = go.Figure(go.Bar(
                x=sb["rho"], y=sb["State"], orientation="h",
                marker_color=[GOOD if s else BAD for s in same],
                text=[f"{v:+.2f}  ({'same way' if s else 'opposite'})" for v, s in zip(sb["rho"], same)],
                textposition="outside", cliponaxis=False, customdata=sb["n"],
                hovertemplate="%{y}: rho %{x:+.2f}, %{customdata} districts<extra></extra>"))
            fig.add_vline(x=0, line_color=GREY)
            fig.update_xaxes(range=[-1.15, 1.15])
            fig.update_layout(title="Inside each hidden state (states with 10+ districts)",
                              xaxis_title="rho inside the state", showlegend=False)
            st.plotly_chart(style(fig, 380), width="stretch")

# ---------------- 5. WHAT MEMORY LEARNED ----------------
def page_learned():
    head('🧠 What memory learned', 'Which kinds of ideas tend to hold up, learned from 3,655 experiments.')
    st.markdown("Memory counts how often each **pair of topics** produced a validated link. "
                "Version B of the experiment uses exactly this to choose better ideas.")
    u = mem[mem["reason"] != "obvious: same topic"].copy()
    u["topics"] = [" + ".join(sorted([a, b])) for a, b in zip(u["topic_x"], u["topic_y"])]
    g = u.groupby("topics")["label"].agg(tried="size", validated=lambda s: (s == "Validated").sum())
    g = g[g["tried"] >= 10]
    g["rate"] = g["validated"] / g["tried"]
    g = g.sort_values("rate")
    pick = pd.concat([g.head(8), g.tail(8)])
    fig = go.Figure(go.Bar(x=pick["rate"], y=pick.index, orientation="h", marker_color=BLUE,
                           customdata=pick[["validated", "tried"]],
                           text=[f"{v:.0%}" for v in pick["rate"]], textposition="outside",
                           hovertemplate="%{y}<br>%{customdata[0]} of %{customdata[1]} validated"
                                         "<extra></extra>"))
    fig.update_layout(title="Best and worst topic pairs (tried at least 10 times)",
                      xaxis_title="Share of tests that were validated", xaxis_tickformat=".0%")
    st.plotly_chart(style(fig, 620), width="stretch")

# ---------------- 6. DOES MEMORY HELP? ----------------
def page_memory():
    head('🏁 Does memory help?', 'The A/B/C/D proof, plus a live race you can run yourself.')
    if abc.empty:
        st.warning("Run curatrace.py option 4 to see this page.")
    else:
        names = o.VERSIONS
        s = abc.groupby("version").agg(pass_exam=("pass_exam", "mean"), sd=("pass_exam", "std"),
                                       reported=("reported", "mean"),
                                       false_alarms=("false_alarms", "mean")).loc[list(names)]
        s["rate"] = s["false_alarms"] / s["reported"]
        st.markdown("Every version gets **600 tests**. They are judged on **exam states none of them "
                    f"ever saw**. Average of {abc['seed'].nunique()} runs.")
        c1, c2 = st.columns(2)
        ticks = {"A": "A<br>no<br>memory", "D": "D<br>no<br>repeats", "B": "B<br>learns", "C": "C<br>learns<br>+ checks"}
        fig = go.Figure(go.Bar(x=[ticks[v] for v in s.index], y=s["pass_exam"], marker_color=BLUE,
                               error_y=dict(type="data", array=s["sd"], color=INK2, thickness=1.5),
                               text=[f"{v:.1f}" for v in s["pass_exam"]], textposition="inside",
                               insidetextanchor="start", textfont_color="white",
                               hovertemplate="%{x}: %{y:.1f} findings<extra></extra>"))
        fig.update_layout(title="Real findings (higher = better)")
        fig.update_xaxes(tickangle=0)
        fig.update_traces(textangle=0)
        c1.plotly_chart(style(fig, 420), width="stretch")
        fig = go.Figure(go.Bar(x=[ticks[v] for v in s.index], y=s["rate"], marker_color=BLUE,
                               text=[f"{v:.1%}" for v in s["rate"]], textposition="inside",
                               insidetextanchor="start", textfont_color="white",
                               hovertemplate="%{x}: %{y:.1%}<extra></extra>"))
        fig.update_layout(title="False alarms (lower = better)", yaxis_tickformat=".0%")
        fig.update_xaxes(tickangle=0)
        fig.update_traces(textangle=0)
        c2.plotly_chart(style(fig, 420), width="stretch")
        st.caption("The thin black lines show how much each version varied across the runs.")
        a, d, b = s.loc["A", "pass_exam"], s.loc["D", "pass_exam"], s.loc["B", "pass_exam"]
        st.success(f"Memory finds **{b / a - 1:+.0%}** more real findings than no memory. "
                   f"Only **{d / a - 1:+.0%}** comes from not repeating tests; "
                   f"**{b / d - 1:+.0%}** comes from **learning** which ideas work.")

    # ---- live race (inside "Does memory help?") ----
    st.divider()
    st.subheader("🏁 Watch memory learn — a live race")
    st.markdown("CuraTrace now runs all four versions **live on this server**. Each dot on a line is "
                "one round of 50 tests. The line shows how many findings would pass the final exam "
                "so far. Change the settings and race again.")
    c1, c2, c3 = st.columns([2, 1, 1])
    budget = c1.slider("Tests each version may use", 200, 1500, 600, 100)
    seed = c2.number_input("Random start (seed)", 0, 999, 7, 1)
    go_race = c3.button("Start the race", type="primary", width="stretch")
    if go_race:
        with st.spinner("Getting every pair's numbers ready (only slow the first time)..."):
            S = race_setup()
        curves, finals = {}, {}
        for v in o.VERSIONS:
            finals[v], curves[v] = o.run_version(S, v, int(seed), budget, 50, curve=True)
        spot = st.empty()
        rounds = max(len(c) for c in curves.values())
        top = max(max(n for _, n in c) for c in curves.values()) * 1.15 + 1
        for k in range(2, rounds + 1):
            fig = go.Figure()
            for v, name in o.VERSIONS.items():
                pts = curves[v][:k]
                fig.add_trace(go.Scatter(
                    x=[a for a, _ in pts], y=[b for _, b in pts], mode="lines+markers", name=name,
                    line=dict(color=SERIES[v], width=2.5), marker=dict(size=7, color=SERIES[v],
                                                                      line=dict(color="white", width=1)),
                    hovertemplate=f"{name}<br>%{{x}} tests: %{{y}} real findings<extra></extra>"))
                fig.add_annotation(x=pts[-1][0], y=pts[-1][1], text=f" {v}: {pts[-1][1]}",
                                   showarrow=False, xanchor="left", font=dict(color=INK, size=13))
            fig.update_layout(title="Findings that pass the final exam, as the tests are used",
                              xaxis_title="Tests used", yaxis_title="Real findings so far",
                              xaxis_range=[0, budget * 1.1], yaxis_range=[0, top],
                              legend=dict(orientation="h", y=-0.22, x=0))
            spot.plotly_chart(style(fig, 500), width="stretch", key=f"race_{k}")
            time.sleep(0.12)
        a, d, b = finals["A"]["pass_exam"], finals["D"]["pass_exam"], finals["B"]["pass_exam"]
        winner = max(finals, key=lambda v: finals[v]["pass_exam"])
        st.success(f"Winner this run: **{o.VERSIONS[winner]}**. B found **{b}** real findings, "
                   f"D found **{d}**, A found **{a}**. "
                   + (f"Learning added **{b - d:+d}** over simply not repeating." if d else ""))
        st.caption("One run can be lucky. The bars above average 10 runs, which is the fair comparison.")

# ---------------- TEST ANY PAIR (LIVE) ----------------
def page_test():
    head('🧪 Test any pair (live)', 'Choose any two indicators and watch CuraTrace test them on the spot.')
    st.markdown("Pick **any two health indicators**. CuraTrace runs its full test **live**, the same "
                "rules as a research session: luck check, strength, the surprise test on hidden "
                "states, and the development check.")
    names = sorted(indicators)

    def default(word):
        return next((i for i, n in enumerate(names) if word.lower() in n.lower()), 0)

    def topic_label(n):
        return f"{n}   [{topic.get(n, '?')}]"

    c1, c2 = st.columns(2)
    x = c1.selectbox("First indicator", names, index=default("clean fuel"), format_func=topic_label)
    y = c2.selectbox("Second indicator", names, index=default("All women age 15-49 years who are anaemic"),
                     format_func=topic_label)
    mark = pick_district("Highlight a district (optional)", "test_district")
    if x == y:
        st.warning("Please choose two different indicators.")
    elif st.button("Run the test", type="primary"):
        disc, hold = o.split_states(data, [0.7, 0.3])
        with st.status("CuraTrace is testing...", expanded=True) as status:
            obvious = o.is_obvious(x, y, topic)
            st.write(("⚠️ Same topic (" + str(topic.get(x)) + "): CuraTrace would normally skip this "
                      "as obvious. Testing anyway so you can see.") if obvious else
                     f"✅ Different topics: {topic.get(x)} × {topic.get(y)}")
            a = disc[[x, y]].dropna()
            if len(a) < 30:
                status.update(label="Not enough districts have both numbers.", state="error")
                st.stop()
            rho_d, p_d = map(float, stats.spearmanr(a[x], a[y]))
            st.write(f"1️⃣ Discovery states: rho = {rho_d:+.2f}, raw p = {p_d:.1e}, n = {len(a)}")
            row = mem[((mem["x"] == x) & (mem["y"] == y)) | ((mem["x"] == y) & (mem["y"] == x))]
            if len(row) and pd.notna(row.iloc[0]["p_disc_adj"]):
                p_adj = float(row.iloc[0]["p_disc_adj"])
                st.write(f"2️⃣ Luck check: memory already holds this pair "
                         f"({card_id(row.iloc[0]['id'])}); corrected p = {p_adj:.1e}")
            else:
                family = list(tested["p_disc"]) + [p_d]
                p_adj = float(multipletests(family, method="fdr_bh")[1][-1])
                st.write(f"2️⃣ Luck check against all {len(family):,} tests in memory: "
                         f"corrected p = {p_adj:.1e}")
            b = hold[[x, y]].dropna()
            rho_h, p_h = map(float, stats.spearmanr(b[x], b[y])) if len(b) >= 3 else (0.0, 1.0)
            st.write(f"3️⃣ Hidden states (never used above): rho = {rho_h:+.2f}, p = {p_h:.1e}, n = {len(b)}")
            label, reason = o.judge(p_adj, rho_d, len(b), rho_h, p_h)
            dev_line = None
            if label == "Validated" and x not in o.DEVELOPMENT and y not in o.DEVELOPMENT:
                rp, pp, _ = o.partial_spearman(disc, x, y)
                rph, pph, _ = o.partial_spearman(hold, x, y)
                ok = abs(rp) >= o.MIN_PARTIAL and pp < 0.05 and (rp > 0) == (rph > 0) and pph < 0.05
                dev_line = (f"{'Survives' if ok else 'Explained by'} the development check: rho "
                            f"{rho_d:+.2f} → {rp:+.2f} with wealth and schooling held steady "
                            f"(hidden states {rph:+.2f})")
                st.write("4️⃣ " + dev_line)
            status.update(label="Test complete", state="complete")
        badge = {"Validated": ":green-badge[VALIDATED]", "Pattern": ":orange-badge[PATTERN: TOO WEAK]",
                 "Rejected": ":red-badge[REJECTED]"}.get(label, ":red-badge[FAILED VALIDATION]")
        left, right = st.columns([3, 2])
        left.plotly_chart(scatter(data, x, y, mark), width="stretch")
        with right:
            st.markdown(f"### Verdict {badge}")
            meaning = {
                "Validated": "This link is real in the data: it passed the luck check, it is strong enough, "
                             "and it held on states CuraTrace never saw.",
                "Pattern": "The link is real but too weak to matter much.",
                "Rejected": "This could easily be luck, so CuraTrace does not trust it.",
            }.get(label, "It looked real at first, but it did NOT hold on the hidden states, so it was "
                         "probably true only in some regions.")
            st.markdown(f'<div class="sentence">{meaning}</div>', unsafe_allow_html=True)
            st.markdown(plain(x, y, rho_d), unsafe_allow_html=True)
            st.markdown(f"**Reason:** {reason}")
            if dev_line:
                st.markdown(f"**Development check:** {dev_line}")
            tn = data[data["State"] == "Tamil Nadu"][[x, y]].dropna()
            if len(tn) >= 10:
                st.markdown(f"**Tamil Nadu ({len(tn)} districts):** rho = "
                            f"{stats.spearmanr(tn[x], tn[y])[0]:+.2f}")
            st.info("Association, not cause. District averages do not describe individuals.")

# ---------------- WHAT IF? ----------------
def page_whatif():
    head('🎚️ What if?', 'Do the results depend on lucky settings? Move the sliders and see.')
    st.markdown("Every rule in CuraTrace has a setting. A fair question is: **do the results only "
                "appear because of the settings we chose?** Move the sliders and see.")
    P = pair_stats()
    c1, c2, c3 = st.columns(3)
    min_rho = c1.slider("Strength cut-off (|rho| at least)", 0.10, 0.60, o.MIN_RHO, 0.05)
    alpha = c2.select_slider("Luck check strictness (false discovery rate)",
                             [0.01, 0.05, 0.10], value=0.05)
    factor = c3.slider("Hidden states must keep at least this share of the cut-off",
                       0.25, 1.0, 0.5, 0.25)

    def count(m_rho, a_):
        adj = multipletests(P["p_d"], method="fdr_bh")[1]
        sup = (adj < a_) & (P["rho_d"].abs() >= m_rho)
        val = sup & (P["n_h"] >= o.MIN_HOLD) & (np.sign(P["rho_h"]) == np.sign(P["rho_d"])) & \
            (P["p_h"] < 0.05) & (P["rho_h"].abs() >= m_rho * factor)
        return int(sup.sum()), int(val.sum())


    sup_n, val_n = count(min_rho, alpha)
    c = st.columns(3)
    c[0].metric("Pass luck check + strength", f"{sup_n:,}")
    c[1].metric("Validated on hidden states", f"{val_n:,}")
    c[2].metric("Share that held up", f"{val_n / sup_n:.0%}" if sup_n else "-")
    grid = np.round(np.arange(0.10, 0.61, 0.05), 2)
    rates = []
    for g in grid:
        s_, v_ = count(g, alpha)
        rates.append(v_ / s_ if s_ else np.nan)
    fig = go.Figure(go.Scatter(x=grid, y=rates, mode="lines+markers", line=dict(color=BLUE, width=2.5),
                               marker=dict(size=8, color=BLUE, line=dict(color="white", width=1)),
                               hovertemplate="cut-off %{x:.2f}: %{y:.0%} held up<extra></extra>"))
    fig.add_vline(x=min_rho, line_color=GREY, line_dash="dot")
    fig.update_layout(title="Share of supported links that held on hidden states, at each cut-off",
                      xaxis_title="Strength cut-off", yaxis_title="Held up", yaxis_tickformat=".0%",
                      yaxis_range=[0, 1.05])
    st.plotly_chart(style(fig, 380), width="stretch")
    st.caption("If the share stays high across cut-offs, the findings do not depend on one lucky "
               "setting. Our chosen settings are 0.30, 0.05 and 0.5.")

# ---------------- TAMIL NADU EXPLORER ----------------
def page_tn():
    head('📍 Tamil Nadu explorer', 'Each district compared with the 50 most similar districts in India.')

    st.markdown("Pick a **Tamil Nadu district**. CuraTrace compares it with the **50 districts in India "
                "most like it in development** (clean fuel, sanitation, electricity, women's "
                "schooling), so the comparison is fair.")
    tn_names = sorted(data.loc[data["State"] == "Tamil Nadu", "District"])
    d_name = st.selectbox("District", tn_names, index=tn_names.index("Chennai") if "Chennai" in tn_names else 0)
    dev_all = o.development_score(data)
    me = data.index[(data["State"] == "Tamil Nadu") & (data["District"] == d_name)][0]
    similar = (dev_all - dev_all[me]).abs().drop(me).nsmallest(50).index
    rows = []
    for ind in indicators:
        v = data.at[me, ind]
        col = data[ind]
        if pd.isna(v) or col.std() == 0:
            continue
        med = col[similar].median()
        rows.append((ind, v, med, col.median(), (v - med) / col.std(),
                     int(col.rank(ascending=False)[me]), int(col.notna().sum())))
    T = pd.DataFrame(rows, columns=["Indicator", "District", "Similar districts (median)",
                                    "India (median)", "gap", "Rank (1 = highest)", "of"])
    c = st.columns(3)
    c[0].metric("Development score", f"{dev_all[me]:.0%}", help="0% = least developed district in India, 100% = most")
    c[1].metric("Indicators compared", f"{len(T)}")
    c[2].metric("Similar districts used", "50")
    show = pd.concat([T.nlargest(7, "gap"), T.nsmallest(7, "gap")]).sort_values("gap")
    fig = go.Figure(go.Bar(
        x=show["gap"], y=[short(i, 55) for i in show["Indicator"]], orientation="h",
        marker_color=[ORANGE if g > 0 else BLUE for g in show["gap"]],
        text=[f"{v:.1f} vs {m:.1f} ({'above' if g > 0 else 'below'})"
              for v, m, g in zip(show["District"], show["Similar districts (median)"], show["gap"])],
        textposition="outside", cliponaxis=False,
        hovertemplate="%{y}<br>%{text}<extra></extra>"))
    fig.add_vline(x=0, line_color=GREY)
    lim = show["gap"].abs().max() * 1.6
    fig.update_xaxes(range=[-lim, lim])
    fig.update_layout(title=f"Where {d_name} is furthest above and below similar districts",
                      xaxis_title="Difference from similar districts (in spreads of all India)")
    st.plotly_chart(style(fig, 560), width="stretch")
    st.caption("Above or below is not automatically good or bad: more anaemia is worse, more "
               "vaccination is better. Read each label.")
    with st.expander(f"Every indicator for {d_name}"):
        st.dataframe(T.drop(columns="gap").round(1), width="stretch", hide_index=True)
    st.download_button(f"🖨️ Download {d_name} report card (open it, then print or save as PDF)",
                       report_card_html(d_name, dev_all[me], T), file_name=f"{d_name}_report_card.html",
                       mime="text/html")


def report_card_html(d_name, score, T):
    """A one-page report card a district health officer could print."""
    def rows(df):
        return "".join(f"<tr><td>{html_escape(r['Indicator'])}</td><td>{r['District']:.1f}</td>"
                       f"<td>{r['Similar districts (median)']:.1f}</td><td>{r['India (median)']:.1f}</td></tr>"
                       for _, r in df.iterrows())
    above, below = T.nlargest(7, "gap"), T.nsmallest(7, "gap")
    head_ = "<tr><th>Indicator</th><th>District</th><th>Similar districts</th><th>India</th></tr>"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{d_name} report card</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:28px;color:#13233f}}
h1{{margin:0;color:#1b64be}} .sub{{color:#5b6577;margin:4px 0 18px}}
h2{{font-size:16px;margin:22px 0 6px;padding:6px 10px;border-radius:6px}}
.up{{background:#fdeee6;color:#a8461b}} .down{{background:#e8f1fd;color:#1b64be}}
table{{border-collapse:collapse;width:100%;font-size:12.5px}} th,td{{border:1px solid #dfe4ec;padding:5px 8px;text-align:left}}
th{{background:#f4f7fb}} .note{{font-size:11.5px;color:#5b6577;margin-top:18px}}
@media print{{body{{margin:12mm}}}}</style></head><body>
<h1>{d_name}, Tamil Nadu: district health report card</h1>
<div class="sub">Made by {o.NAME} from NFHS-5 district factsheets (2019-21). Development score: {score:.0%}
(0% = least developed district in India, 100% = most). Compared with the 50 districts in India most like it in development.</div>
<h2 class="up">Furthest ABOVE similar districts</h2><table>{head_}{rows(above)}</table>
<h2 class="down">Furthest BELOW similar districts</h2><table>{head_}{rows(below)}</table>
<div class="note">Above or below is not automatically good or bad: more anaemia is worse, more vaccination is better.
Values are percentages unless the indicator says otherwise. District figures describe districts, not individuals.
Use this to decide what to look at more closely, not as proof of a cause.</div></body></html>"""


# ================================================================
#  HEALTH ATLAS: issue-wise, gender-wise and age-wise comparisons
#  Values are for districts. "Median district" = the middle district,
#  so a few extreme districts cannot pull the number.
# ================================================================
STATES = sorted(data["State"].unique())

GENDER = [  # (short name, women's indicator, men's indicator)
    ("Blood sugar high, or on medicine",
     "Female Blood sugar level high or very high (>140 mg/dl) or taking medicine to control blood sugar level (%)",
     "Male Blood sugar level high or very high (>140 mg/dl) or taking medicine to control blood sugar level (%)"),
    ("Blood sugar very high (>160 mg/dl)",
     "Female Blood sugar level very high (>160 mg/dl) (%)", "Male Blood sugar level very high (>160 mg/dl) (%)"),
    ("High blood pressure, or on medicine",
     "Female Elevated blood pressure or taking medicine to control blood pressure (%)",
     "Male Elevated blood pressure or taking medicine to control blood pressure (%)"),
    ("Moderately or severely high blood pressure",
     "Female Moderately or severely elevated blood pressure (%)", "Male Moderately or severely elevated blood pressure (%)"),
    ("Use any kind of tobacco (15+)",
     "Women age 15 years and above who use any kind of tobacco (%)",
     "Men age 15 years and above who use any kind of tobacco (%)"),
    ("Drink alcohol (15+)",
     "Women age 15 years and above who consume alcohol (%)", "Men age 15 years and above who consume alcohol (%)"),
]
GENDER = [g for g in GENDER if g[1] in data.columns and g[2] in data.columns]
MEN, WOMEN = BLUE, ORANGE

ANAEMIA_BY_AGE = [("Children<br>6–59 months", "Children age 6-59 months who are anaemic"),
                  ("Girls<br>15–19", "All women age 15-19 years who are anaemic (%)"),
                  ("Women<br>15–49", "All women age 15-49 years who are anaemic (%)"),
                  ("Non-pregnant<br>women 15–49", "Nonpregnant women age 15-49 years who are anaemic")]

LIFE_STAGES = [  # (stage, [(label, indicator, lower_is_better)])
    ("👶 Children under 5", [
        ("Stunted", "Children under 5 years who are stunted (height for age) (%)", True),
        ("Underweight", "Children under 5 years who are underweight (weight for age) (%)", True),
        ("Wasted", "Children under 5 years who are wasted (weight for height) (%)", True),
        ("Overweight", "Children under 5 years who are overweight (weight fo rheight)20 (%)", True),
        ("Anaemic", "Children age 6-59 months who are anaemic", True)]),
    ("🧒 Teenage girls 15–19", [
        ("Anaemic", "All women age 15-19 years who are anaemic (%)", True),
        ("Mothers / pregnant", "Women age 15-19 years who were already mothers or pregnant at the time of the survey (%)", True)]),
    ("👩 Young women", [
        ("Married before 18", "Women age 2024 years married before age 18 years (%)", True),
        ("Hygienic period care", "Women age 15-24 years who use hygienic methods of protection during their menstrual period (%)", False)]),
    ("👩‍🦱 Women 15–49", [
        ("Anaemic", "All women age 15-49 years who are anaemic (%)", True),
        ("Underweight", "Women whose Body Mass Index (BMI) is below normal (BMI <18)", True),
        ("Overweight / obese", "Women who are overweight or obese", True),
        ("Risky waist-to-hip", "Women who have high risk waisttohip ratio", True)]),
    ("🧑‍🦳 Adults 15+ (women and men)", [
        ("Women: blood sugar", GENDER[0][1], True), ("Men: blood sugar", GENDER[0][2], True),
        ("Women: blood pressure", GENDER[2][1], True), ("Men: blood pressure", GENDER[2][2], True)]),
]


def is_pct(name):
    return "(Rs)" not in name and "per 1,000" not in name


def med(table, col):
    v = table[col].median()
    return float(v) if pd.notna(v) else None


def state_pick(key):
    return st.selectbox("Compare India with a state", STATES,
                        index=STATES.index("Tamil Nadu") if "Tamil Nadu" in STATES else 0, key=key)


def state_ranking(col, chosen, title, height=None):
    """Bar per state (median district), the chosen state in orange."""
    r = data.groupby("State")[col].median().dropna().sort_values()
    fig = go.Figure(go.Bar(
        x=r.values, y=r.index, orientation="h",
        marker_color=[ORANGE if s_ == chosen else "#84b9f3" for s_ in r.index],
        text=[f"{v:.1f}" for v in r.values], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{x:.1f}<extra></extra>"))
    fig.add_vline(x=float(data[col].median()), line_color=INK2, line_dash="dot",
                  annotation_text="India", annotation_position="top")
    fig.update_layout(title=title, showlegend=False, yaxis=dict(tickfont=dict(size=11)))
    return style(fig, height or max(420, 22 * len(r) + 80))


def page_issues():
    head("🩺 Health issues", "Pick a health issue and compare India with any state, indicator by indicator.")
    groups = {}
    for ind in indicators:
        groups.setdefault(topic.get(ind, "Other"), []).append(ind)
    c1, c2 = st.columns([2, 1])
    issue = c1.selectbox("Health issue", sorted(groups), format_func=lambda g: f"{g}  ({len(groups[g])} indicators)",
                         index=sorted(groups).index("Anaemia") if "Anaemia" in groups else 0)
    with c2:
        chosen = state_pick("issue_state")
    sub = data[data["State"] == chosen]
    inds = groups[issue]
    pct = [i for i in inds if is_pct(i)]
    other = [i for i in inds if not is_pct(i)]
    if other:
        cols = st.columns(len(other))
        for col_, i in zip(cols, other):
            iv, sv = med(data, i), med(sub, i)
            col_.metric(short(i, 60), f"{sv:,.0f}" if sv is not None else "-",
                        delta=f"{sv - iv:+,.0f} vs India" if sv is not None and iv is not None else None,
                        delta_color="off", help=i)
    if pct:
        rows = [(short(i, 58), med(data, i), med(sub, i), i) for i in pct]
        rows = [r for r in rows if r[1] is not None and r[2] is not None]
        rows.sort(key=lambda r: r[1])
        fig = go.Figure()
        for lab, a, b, _ in rows:
            fig.add_trace(go.Scatter(x=[a, b], y=[lab, lab], mode="lines", showlegend=False,
                                     line=dict(color=GRID, width=3), hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=[r[1] for r in rows], y=[r[0] for r in rows], mode="markers",
                                 name="India (median district)", customdata=[r[3] for r in rows],
                                 marker=dict(color=BLUE, size=11, line=dict(color="white", width=1.5)),
                                 hovertemplate="%{customdata}<br>India: %{x:.1f}%<extra></extra>"))
        fig.add_trace(go.Scatter(x=[r[2] for r in rows], y=[r[0] for r in rows], mode="markers",
                                 name=f"{chosen} (median district)", customdata=[r[3] for r in rows],
                                 marker=dict(color=ORANGE, size=11, symbol="diamond",
                                             line=dict(color="white", width=1.5)),
                                 hovertemplate="%{customdata}<br>" + chosen + ": %{x:.1f}%<extra></extra>"))
        fig.update_layout(title=f"{issue}: India vs {chosen}", xaxis_title="Percent",
                          legend=dict(orientation="h", y=1.1, x=0), xaxis_rangemode="tozero")
        st.plotly_chart(style(fig, max(300, 44 * len(rows) + 120)), width="stretch")
        above = sum(1 for r_ in rows if r_[2] > r_[1])
        biggest = max(rows, key=lambda r_: abs(r_[2] - r_[1]))
        takeaway(f"{chosen} is above India's typical district on <b>{above} of {len(rows)}</b> {issue.lower()} "
                 f"indicators. The biggest difference is <b>{biggest[0]}</b>: {biggest[2]:.1f}% vs "
                 f"{biggest[1]:.1f}% for India.")
    pick = st.selectbox("Rank all states on one indicator", inds, format_func=lambda i: short(i, 110))
    st.plotly_chart(state_ranking(pick, chosen, f"States ranked: {short(pick, 80)}"), width="stretch")
    st.markdown('<div class="note">Each state is shown by its <b>median district</b>. This is a fair '
                'comparison of districts, not a population-weighted state figure.</div>',
                unsafe_allow_html=True)


def page_gender():
    head("⚧️ Women and men", "The same health measure for women and for men, side by side.")
    chosen = state_pick("gender_state")
    sub = data[data["State"] == chosen]

    sr = [("Sex ratio, whole population", "Sex ratio of the total population (females per 1,000 males)"),
          ("Sex ratio at birth (last 5 years)", "Sex ratio at birth for children born in the last five years (females per 1,000 males)")]
    blocks = st.columns(len(sr))
    for blk, (lab, col) in zip(blocks, sr):
        if col in data.columns:
            with blk:
                st.markdown(f"**{lab}** · females per 1,000 males")
                a, b = st.columns(2)
                a.metric("India", f"{med(data, col):,.0f}")
                b.metric(short(chosen, 22), f"{med(sub, col):,.0f}",
                         delta=f"{med(sub, col) - med(data, col):+,.0f} vs India")

    top_all = max(med(t_, c_) or 0 for t_ in (data, sub) for g_ in GENDER for c_ in g_[1:]) * 1.15

    def dumbbell(table, where):
        labs = [g[0] for g in GENDER]
        w = [med(table, g[1]) for g in GENDER]
        m = [med(table, g[2]) for g in GENDER]
        fig = go.Figure()
        for lab, a, b in zip(labs, w, m):
            fig.add_trace(go.Scatter(x=[a, b], y=[lab, lab], mode="lines", showlegend=False,
                                     line=dict(color=GRID, width=3), hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=w, y=labs, mode="markers+text", name="Women", text=[f"{v:.1f}" for v in w],
                                 textposition="top center", marker=dict(color=WOMEN, size=12, line=dict(color="white", width=1.5)),
                                 hovertemplate="Women: %{x:.1f}%<extra></extra>"))
        fig.add_trace(go.Scatter(x=m, y=labs, mode="markers+text", name="Men", text=[f"{v:.1f}" for v in m],
                                 textposition="bottom center", marker=dict(color=MEN, size=12, line=dict(color="white", width=1.5)),
                                 hovertemplate="Men: %{x:.1f}%<extra></extra>"))
        fig.update_traces(cliponaxis=False)
        fig.update_layout(title=where, xaxis_title="Percent (median district)", xaxis_range=[-1, top_all],
                          legend=dict(orientation="h", y=1.12, x=0), yaxis=dict(autorange="reversed"))
        return style(fig, 430)

    st.plotly_chart(dumbbell(data, "India (median district)"), width="stretch")
    st.plotly_chart(dumbbell(sub, f"{chosen} (median district)"), width="stretch")

    st.markdown("#### Look closer at one measure")
    name = st.selectbox("Measure", [g[0] for g in GENDER])
    g = next(g for g in GENDER if g[0] == name)
    t = data[["State", "District", g[1], g[2]]].dropna()
    left, right = st.columns([3, 2])
    fig = go.Figure()
    for is_s, colour, label in [(False, "#84b9f3", "Other districts"), (True, ORANGE, chosen)]:
        part = t[(t["State"] == chosen) == is_s]
        fig.add_trace(go.Scatter(x=part[g[1]], y=part[g[2]], mode="markers", name=f"{label} ({len(part)})",
                                 marker=dict(color=colour, size=9 if is_s else 7, opacity=.95 if is_s else .6,
                                             line=dict(color="white", width=1)),
                                 customdata=part[["District", "State"]],
                                 hovertemplate="<b>%{customdata[0]}</b>, %{customdata[1]}<br>Women: %{x}%<br>"
                                               "Men: %{y}%<extra></extra>"))
    hi = float(max(t[g[1]].max(), t[g[2]].max())) * 1.05
    fig.add_trace(go.Scatter(x=[0, hi], y=[0, hi], mode="lines", name="Equal for women and men",
                             line=dict(color=INK2, dash="dot", width=1.5), hoverinfo="skip"))
    fig.update_layout(title=f"{name}: every district", xaxis_title="Women (%)", yaxis_title="Men (%)",
                      xaxis_range=[0, hi], yaxis_range=[0, hi])
    left.plotly_chart(style(fig, 470), width="stretch")
    mi, wi, ms, ws = med(data, g[2]), med(data, g[1]), med(sub, g[2]), med(sub, g[1])

    def compare(a, b):
        if not b:
            return "much more likely than women"
        r_ = a / b
        if 0.9 <= r_ <= 1.1:
            return "about as likely as women"
        return f"<b>{r_:.1f}×</b> as likely as women" if r_ > 1 else f"<b>{1 / r_:.1f}×</b> less likely than women"
    takeaway(f"<b>{name}</b>: in India's typical district, men are {compare(mi, wi)} "
             f"({mi:.1f}% vs {wi:.1f}%). In {chosen}, men are {compare(ms, ws)} ({ms:.1f}% vs {ws:.1f}%).")
    men_higher = float((t[g[2]] > t[g[1]]).mean())
    with right:
        st.metric("Districts where men are higher", f"{men_higher:.0%}")
        st.metric("Districts where women are higher", f"{1 - men_higher:.0%}")
        gap = (t[g[2]] - t[g[1]])
        st.metric("Typical gap (men − women)", f"{gap.median():+.1f} points")
        st.caption("Dots above the dotted line: men higher. Below it: women higher.")
    data_gap = data.assign(_gap=data[g[2]] - data[g[1]])
    r = data_gap.groupby("State")["_gap"].median().dropna().sort_values()
    fig = go.Figure(go.Bar(x=r.values, y=r.index, orientation="h",
                           marker_color=[ORANGE if s_ == chosen else "#84b9f3" for s_ in r.index],
                           text=[f"{v:+.1f}" for v in r.values], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: men %{x:+.1f} points vs women<extra></extra>"))
    fig.add_vline(x=0, line_color=INK2)
    fig.update_layout(title=f"Gender gap by state: {name} (men minus women)", xaxis_title="Percentage points",
                      showlegend=False, yaxis=dict(tickfont=dict(size=11)))
    st.plotly_chart(style(fig, max(420, 22 * len(r) + 80)), width="stretch")


def page_age():
    head("👨‍👩‍👧 Age groups and life stages", "How health changes from early childhood to adulthood.")
    chosen = state_pick("age_state")
    sub = data[data["State"] == chosen]
    groups = [(lab, col) for lab, col in ANAEMIA_BY_AGE if col in data.columns]
    c1, c2 = st.columns(2)
    fig = go.Figure()
    for where, table, colour in [("India", data, BLUE), (chosen, sub, ORANGE)]:
        vals = [med(table, col) for _, col in groups]
        fig.add_trace(go.Bar(x=[lab for lab, _ in groups], y=vals, name=where, marker_color=colour,
                             text=[f"{v:.1f}%" for v in vals], textposition="outside", cliponaxis=False,
                             hovertemplate=where + ": %{y:.1f}%<extra></extra>"))
    fig.update_layout(title="Anaemia at each age (median district)", yaxis_title="Anaemic (%)",
                      barmode="group", legend=dict(orientation="h", y=1.12, x=0), yaxis_rangemode="tozero")
    c1.plotly_chart(style(fig, 440), width="stretch")
    fig = go.Figure()
    for lab, col in groups:
        fig.add_trace(go.Box(y=data[col], name=lab, marker_color=BLUE, line=dict(width=1.5),
                             fillcolor="rgba(37,125,224,.18)", boxpoints=False, showlegend=False,
                             hovertemplate=lab.replace("<br>", " ") + ": %{y:.1f}%<extra></extra>"))
        sm = med(sub, col)
        if sm is not None:
            fig.add_trace(go.Scatter(x=[lab], y=[sm], mode="markers", showlegend=lab == groups[0][0],
                                     name=f"{chosen} (median)", marker=dict(color=ORANGE, size=13, symbol="diamond",
                                                                           line=dict(color="white", width=1.5)),
                                     hovertemplate=chosen + ": %{y:.1f}%<extra></extra>"))
    fig.update_layout(title="How much districts differ, at each age", yaxis_title="Anaemic (%)",
                      legend=dict(orientation="h", y=1.12, x=0))
    c2.plotly_chart(style(fig, 440), width="stretch")
    st.caption("Box = the middle half of India's districts; whiskers = the usual range. "
               "Orange diamond = the chosen state.")
    vals = [(lab.replace("<br>", " "), med(sub, col)) for lab, col in groups if med(sub, col) is not None]
    if vals:
        hi_lab, hi_v = max(vals, key=lambda v: v[1])
        takeaway(f"In {chosen}, anaemia is highest among <b>{hi_lab.lower()}</b> ({hi_v:.1f}% in the typical "
                 f"district). Anaemia is common at every age, so it is a problem for the whole family, "
                 f"not one group.")

    st.markdown(f"#### Life stages: {chosen} compared with India")
    st.caption("Big number = the state's median district. Small number = difference from India's median "
               "district. Green = better than India, red = worse.")
    for stage, items in LIFE_STAGES:
        items = [it for it in items if it[1] in data.columns]
        if not items:
            continue
        st.markdown(f"**{stage}**")
        cols = st.columns(len(items))
        for col_, (lab, ind, lower_better) in zip(cols, items):
            sv, iv = med(sub, ind), med(data, ind)
            if sv is None or iv is None:
                col_.metric(lab, "-")
                continue
            col_.metric(lab, f"{sv:.1f}%", delta=f"{sv - iv:+.1f} vs India",
                        delta_color="inverse" if lower_better else "normal", help=ind)


# ---------------- TIME MACHINE (NFHS-4 -> NFHS-5 -> NFHS-6) ----------------
PROVISIONAL = ('<div class="note">⚠️ <b>NFHS-6 (2023–24) numbers are provisional.</b> They come from the '
               'official IIPS district fact sheets, read into a table by an independent researcher. '
               'A few indicators (for example anaemia, clean fuel and sanitation) are not in it yet.</div>')


@st.cache_data
def time_tables():
    """Change-over-time results from memory; worked out once if they are missing."""
    def read():
        con = sqlite3.connect(o.DB)
        try:
            return (pd.read_sql("SELECT * FROM change_links", con),
                    pd.read_sql("SELECT * FROM nfhs6_retest", con))
        finally:
            con.close()
    try:
        return read()
    except Exception:
        o.time_checks()
        return read()


@st.cache_data
def three_rounds():
    """Long table: State, District, indicator, round, value (NFHS-4, NFHS-5, NFHS-6)."""
    n4 = o.load_nfhs4()
    n6, _ = o.load_nfhs6(indicators)
    parts = []
    for name, t in (("NFHS-4\n2015–16", n4), ("NFHS-5\n2019–21", data), ("NFHS-6\n2023–24", n6)):
        cols = [c for c in indicators if c in t.columns]
        lg = t[["State", "District"] + cols].melt(["State", "District"], var_name="indicator", value_name="value")
        lg["round"] = name.replace("\n", " ")
        parts.append(lg.dropna(subset=["value"]))
    return pd.concat(parts, ignore_index=True)


@st.cache_data
def change_table():
    n4 = o.load_nfhs4()
    both = data.merge(n4, on=["State", "District"], suffixes=("", "__4"))
    out = both[["State", "District"]].copy()
    for ind in indicators:
        if ind + "__4" in both.columns:
            out[ind] = both[ind] - both[ind + "__4"]
    return out


ROUNDS = ["NFHS-4 2015–16", "NFHS-5 2019–21", "NFHS-6 2023–24"]


def page_trends():
    head("📈 Trends 2015 → 2024", "Three surveys, about four years apart: how have India's districts changed?")
    st.markdown(PROVISIONAL, unsafe_allow_html=True)
    lg = three_rounds()
    have = lg.groupby("indicator")["round"].nunique()
    full = [i for i in indicators if have.get(i, 0) == 3]
    groups = {}
    for ind in full:
        groups.setdefault(topic.get(ind, "Other"), []).append(ind)
    c1, c2 = st.columns([2, 1])
    default = next((i for i in full if "stunted" in i.lower()), full[0])
    pick = c1.selectbox(f"Health number ({len(full)} are in all three surveys)", full,
                        index=full.index(default), format_func=lambda i: short(i, 110))
    with c2:
        chosen = state_pick("trend_state")
    t = lg[lg["indicator"] == pick]
    india = t.groupby("round")["value"].median().reindex(ROUNDS)
    st_ = t[t["State"] == chosen].groupby("round")["value"].median().reindex(ROUNDS)
    fig = go.Figure()
    for nm, ser, col, sym in (("India (median district)", india, BLUE, "circle"),
                              (f"{chosen} (median district)", st_, ORANGE, "diamond")):
        fig.add_trace(go.Scatter(x=[r.replace(" ", "<br>") for r in ROUNDS], y=ser.values, name=nm,
                                 mode="lines+markers+text", line=dict(color=col, width=2),
                                 marker=dict(size=12, symbol=sym, color=col, line=dict(color="white", width=2)),
                                 text=[f"{v:.1f}" if pd.notna(v) else "" for v in ser.values],
                                 textposition="top center", hovertemplate="%{x}: %{y:.1f}<extra>" + nm + "</extra>"))
    fig.update_layout(title=short(pick, 90), yaxis_title="Value", yaxis_rangemode="tozero",
                      legend=dict(orientation="h", y=1.12, x=0))
    st.plotly_chart(style(fig, 440), width="stretch")
    if india.notna().all():
        d1, d2 = india.iloc[1] - india.iloc[0], india.iloc[2] - india.iloc[1]
        way = lambda d: "rose" if d > 0 else "fell"
        msg = (f"For India's typical district this number {way(d1)} by <b>{abs(d1):.1f}</b> from 2015–16 to "
               f"2019–21, then {way(d2)} by <b>{abs(d2):.1f}</b> by 2023–24.")
        if st_.notna().all():
            msg += f" In {chosen} it went {st_.iloc[0]:.1f} → {st_.iloc[1]:.1f} → {st_.iloc[2]:.1f}."
        takeaway(msg)
    st.markdown("#### 🏃 Which numbers moved the most? (India's typical district, 2015–16 → 2023–24)")
    med_ = lg[lg["indicator"].isin(full) & lg["indicator"].map(is_pct)].groupby(["indicator", "round"])[
        "value"].median().unstack()[ROUNDS]
    med_["change"] = med_[ROUNDS[2]] - med_[ROUNDS[0]]
    top = pd.concat([med_.nsmallest(8, "change"), med_.nlargest(8, "change")]).drop_duplicates()
    top = top.sort_values("change")
    fig = go.Figure(go.Bar(x=top["change"], y=[short(i, 60) for i in top.index], orientation="h",
                           marker_color=[BLUE if v > 0 else ORANGE for v in top["change"]],
                           text=[f"{v:+.1f}" for v in top["change"]], textposition="outside", cliponaxis=False,
                           customdata=top.index, hovertemplate="%{customdata}<br>%{x:+.1f} points<extra></extra>"))
    fig.add_vline(x=0, line_color=INK2)
    fig.update_layout(title="Biggest rises (blue) and falls (orange), in percentage points", showlegend=False,
                      yaxis=dict(tickfont=dict(size=11)))
    st.plotly_chart(style(fig, 620), width="stretch")
    st.markdown('<div class="note">A rise is not always good news: for example, a rise in overweight or high '
                'blood sugar is a warning. Read each indicator\'s name.</div>', unsafe_allow_html=True)


def page_change():
    head("🔗 Changing together", "Between 2015–16 and 2019–21, did districts that improved in one thing also change in another?")
    ch, _ = time_tables()
    good = ch[ch["verdict"] == "Validated change link"].copy()
    kpi_row([("🔁", f"{len(ch):,}", "Pairs of changes tested", "NFHS-4 → NFHS-5, same districts", "#7a5af8"),
             ("🎯", f"{(ch['verdict'] != 'Not a change link').sum():,}", "Passed luck + strength",
              f"|rho| ≥ {o.MIN_CHANGE}", "#1b64be"),
             ("✅", f"{len(good):,}", "Validated", "held on hidden states", "#00a888")])
    st.markdown("A link between **levels** can be an old pattern. A link between **changes** is closer to a "
                "story: *where one thing got better, did another one move too?* It is still not proof of cause.")
    good["s"] = good["rho_disc"].abs()
    good = good.sort_values("s", ascending=False)
    labels = {f"{k}. {short(r.x, 48)}  ↔  {short(r.y, 48)}   (rho {r.rho_disc:+.2f})": i
              for k, (i, r) in enumerate(zip(good.index, good.itertuples()), 1)}
    pick = st.selectbox(f"Choose one of {len(labels)} validated change links", list(labels))
    r = good.loc[labels[pick]]
    c = change_table()[["State", "District", r["x"], r["y"]]].dropna()
    tn = c["State"] == "Tamil Nadu"
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=c.loc[~tn, r["x"]], y=c.loc[~tn, r["y"]], mode="markers", name="Other districts",
                             marker=dict(color=BLUE, size=7, opacity=.55),
                             text=c.loc[~tn, "District"] + ", " + c.loc[~tn, "State"],
                             hovertemplate="%{text}<br>change: %{x:+.1f}, %{y:+.1f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=c.loc[tn, r["x"]], y=c.loc[tn, r["y"]], mode="markers", name="Tamil Nadu",
                             marker=dict(color=ORANGE, size=9, line=dict(color="white", width=1)),
                             text=c.loc[tn, "District"],
                             hovertemplate="%{text}<br>change: %{x:+.1f}, %{y:+.1f}<extra></extra>"))
    fig.add_hline(y=0, line_color=GREY); fig.add_vline(x=0, line_color=GREY)
    fig.update_layout(xaxis_title="Change in " + short(r["x"], 60), yaxis_title="Change in " + short(r["y"], 45),
                      title="Change from 2015–16 to 2019–21, one dot per district",
                      legend=dict(orientation="h", y=1.1, x=0))
    st.plotly_chart(style(fig, 500), width="stretch")
    way = "also tended to rise" if r["rho_disc"] > 0 else "tended to fall"
    takeaway(f"Where <i>{short(r['x'], 70).lower()}</i> rose most, <i>{short(r['y'], 70).lower()}</i> {way} "
             f"(rho {r['rho_disc']:+.2f} in discovery states, {r['rho_hold']:+.2f} in hidden states).")
    with st.expander("See every validated change link"):
        st.dataframe(good[["x", "y", "rho_disc", "rho_hold", "n_disc", "n_hold"]].round(2),
                     width="stretch", hide_index=True)


def page_retest():
    head("🔁 NFHS-6 retest", "The real test of a discovery: does it show up again in a brand-new survey?")
    st.markdown(PROVISIONAL, unsafe_allow_html=True)
    _, rt = time_tables()
    if rt.empty:
        st.warning("No findings could be retested.")
        return
    rt = rt.merge(mem[["id", "x", "y"]], on="id")
    v = rt["verdict"].value_counts()
    nv = int((rt["label_nfhs5"] == "Validated").sum())
    held = int(v.get("Held again in NFHS-6", 0))
    sc = int(v.get("Second chance: holds in NFHS-6", 0))
    kpi_row([("🔁", f"{nv}", "Validated findings retested", "both numbers are in NFHS-6", "#7a5af8"),
             ("✅", f"{held}", "Held again", f"{held / max(nv, 1):.0%} of them, on 2023–24 data", "#00a888"),
             ("❌", f"{nv - held}", "Did not hold", "kept on record, never hidden", "#d6457f"),
             ("🌱", f"{sc} of {len(rt) - nv}", "Second chances", "failed in NFHS-5, hold in NFHS-6", "#e76624")])
    st.markdown(f"{o.NAME} made its discoveries on **NFHS-5 (2019–21)**. NFHS-6 was collected **later, by "
                "different survey teams, from different households**. If a finding shows up again, it was not "
                "a fluke of one survey.")
    colour = rt["verdict"].map({"Held again in NFHS-6": GOOD, "Did not hold in NFHS-6": BAD,
                                "Second chance: holds in NFHS-6": ORANGE, "Still fails in NFHS-6": GREY})
    fig = go.Figure()
    for verdict, col in (("Held again in NFHS-6", GOOD), ("Did not hold in NFHS-6", BAD),
                         ("Second chance: holds in NFHS-6", ORANGE), ("Still fails in NFHS-6", GREY)):
        t = rt[rt["verdict"] == verdict]
        if t.empty:
            continue
        fig.add_trace(go.Scatter(x=t["rho_nfhs5"], y=t["rho6"], mode="markers", name=f"{verdict} ({len(t)})",
                                 marker=dict(color=col, size=9, line=dict(color="white", width=1)),
                                 text=[f"{card_id(i)}: {short(a, 40)} ↔ {short(b, 40)}"
                                       for i, a, b in zip(t["id"], t["x"], t["y"])],
                                 hovertemplate="%{text}<br>NFHS-5 %{x:+.2f} → NFHS-6 %{y:+.2f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[-1, 1], y=[-1, 1], mode="lines", line=dict(color=GREY, dash="dot"),
                             showlegend=False, hoverinfo="skip"))
    fig.update_layout(title="Link strength in NFHS-5 (across) vs NFHS-6 (up)", xaxis_title="rho in NFHS-5",
                      yaxis_title="rho in NFHS-6", xaxis_range=[-1, 1], yaxis_range=[-1, 1],
                      legend=dict(orientation="h", y=1.14, x=0))
    st.plotly_chart(style(fig, 560), width="stretch")
    takeaway(f"<b>{held} of {nv}</b> validated findings came back in a survey carried out years later. "
             f"And <b>{sc}</b> ideas that failed before now hold — so {o.NAME} keeps failures and re-tests them, "
             "instead of throwing them away.")
    pick = st.selectbox("Look up one finding", rt["id"].map(card_id) + "  ·  " + rt["x"].map(lambda a: short(a, 45))
                        + "  ↔  " + rt["y"].map(lambda b: short(b, 45)))
    r = rt.iloc[list(rt["id"].map(card_id) + "  ·  " + rt["x"].map(lambda a: short(a, 45)) + "  ↔  "
                     + rt["y"].map(lambda b: short(b, 45))).index(pick)]
    st.markdown(f"**{r['verdict']}** — NFHS-5 rho {r['rho_nfhs5']:+.2f} ({r['label_nfhs5']}), "
                f"NFHS-6 rho {r['rho6']:+.2f} across {int(r['n6'])} districts.")
    with st.expander("See every retested finding"):
        st.dataframe(rt.assign(ID=rt["id"].map(card_id))[["ID", "x", "y", "label_nfhs5", "rho_nfhs5", "rho6",
                                                          "n6", "verdict"]].round(2),
                     width="stretch", hide_index=True)


# ---------------- ASK CuraTrace ----------------
SYNONYMS = {   # everyday word -> words used in NFHS indicator names
    "stunting": "stunted", "stunted": "stunted", "wasting": "wasted", "underweight": "underweight",
    "diabetes": "blood sugar", "sugar": "blood sugar", "bp": "blood pressure", "hypertension": "blood pressure",
    "obesity": "overweight", "obese": "overweight", "fat": "overweight", "thin": "bmi",
    "toilet": "sanitation", "sanitation": "sanitation", "gas": "clean fuel", "lpg": "clean fuel",
    "cooking": "fuel", "water": "drinking water", "power": "electricity", "current": "electricity",
    "school": "schooling", "education": "schooling", "literacy": "literate", "reading": "literate",
    "vaccine": "vaccin", "vaccination": "vaccin", "immunisation": "vaccin", "immunization": "vaccin",
    "marriage": "married", "child marriage": "married before", "teen": "15-19", "pregnancy": "pregnan",
    "delivery": "birth", "hospital": "institutional", "anemia": "anaemi", "anaemia": "anaemi", "blood": "anaemi",
    "alcohol": "alcohol", "drinking": "alcohol", "smoking": "tobacco", "tobacco": "tobacco",
    "insurance": "insurance", "phone": "mobile", "mobile": "mobile", "bank": "bank",
    "breastfeeding": "breastfed", "diarrhoea": "diarrhoea", "diarrhea": "diarrhoea", "family planning": "family planning",
    "contraception": "method", "cancer": "cancer", "screening": "screen",
    "malnutrition": "underweight", "nutrition": "underweight", "malnourished": "underweight",
    "c-section": "caesarean", "csection": "caesarean", "c section": "caesarean", "cesarean": "caesarean",
    "iodised": "iodized", "iodine": "iodized",
}


def find_indicators(text):
    """Everyday words -> matching indicators, best matches first."""
    q = text.strip().lower()
    if not q:
        return []
    keys = [SYNONYMS.get(q, q)] + [SYNONYMS[w] for w in q.split() if w in SYNONYMS] + q.split()
    hits = []
    for ind in indicators:
        name = ind.lower()
        score = sum(2 if k == keys[0] else 1 for k in dict.fromkeys(keys) if len(k) > 2 and k in name)
        if score:
            hits.append((score, ind))
    return [i for _, i in sorted(hits, key=lambda t: (-t[0], t[1]))]


@st.cache_data
def set_aside():
    """Survey numbers CuraTrace did not test, because too many districts show 0 (often 'not published')."""
    try:
        p = pd.read_csv(o.PROFILE)
        return p.loc[~p["usable"], ["Indicator", "zero_share"]].values.tolist()
    except Exception:
        return []


def no_match_note(text):
    """Explain honestly why a search found nothing."""
    q = text.strip().lower()
    keys = [SYNONYMS.get(q, q)] + [SYNONYMS[w] for w in q.split() if w in SYNONYMS] + q.split()
    keys = [k for k in dict.fromkeys(keys) if len(k) > 2]
    hits = [(i, z) for i, z in set_aside() if any(k in i.lower() for k in keys)]
    if hits:
        worst = max(z for _, z in hits)
        names = "; ".join(short(i, 70) for i, _ in hits[:3])
        return (f"**“{text.strip()}” is in the survey, but CuraTrace set it aside.** Up to {worst:.0%} of districts "
                f"have no figure for it (shown as 0), so any link found would not be trustworthy. CuraTrace only "
                f"tests numbers it can trust. Set aside: {names}.")
    return None


def pick_by_words(label, key, example):
    words = st.text_input(label, placeholder=f"for example: {example}", key=key + "_w")
    found = find_indicators(words) if words else []
    if words and not found:
        note = no_match_note(words)
        st.caption(note if note else "This topic is not among the health numbers in the NFHS district data. "
                   "Try another word, or pick from the full list.")
    choices = found or sorted(indicators)
    return st.selectbox((f"{len(found)} matching health number" + ("s" if len(found) > 1 else "")) if found else "Or pick from the full list",
                        choices, key=key + "_s", format_func=lambda i: short(i, 100))


@st.cache_data
def memory_facts():
    """One row per tested pair with every verdict CuraTrace has for it."""
    f = mem[mem["p_disc"].notna()][["id", "x", "y", "rho_disc", "rho_hold", "label", "reason"]].copy()
    if not dev.empty:
        f = f.merge(dev[["id", "verdict"]].rename(columns={"verdict": "dev"}), on="id", how="left")
    else:
        f["dev"] = None
    try:
        _, rt = time_tables()
        f = f.merge(rt[["id", "verdict", "rho6"]].rename(columns={"verdict": "six"}), on="id", how="left")
    except Exception:
        f["six"], f["rho6"] = None, np.nan
    return f


def badges(r):
    out = []
    if r["label"] == "Validated":
        out.append(":green-badge[held on hidden states]")
    elif str(r["reason"]).startswith("failed"):
        out.append(":red-badge[failed on hidden states]")
    if r.get("dev") == "Survives development check":
        out.append(":blue-badge[💡 not just wealth]")
    elif r.get("dev") == "Explained by development":
        out.append(":gray-badge[mostly wealth]")
    six = r.get("six")
    if isinstance(six, str):
        out.append(":green-badge[🔁 came back in NFHS-6]" if "holds" in six or "Held" in six
                   else ":orange-badge[not seen in NFHS-6]")
    return " ".join(out)


def page_ask():
    head("💬 Ask CuraTrace", "Ask a question in everyday words. CuraTrace answers from everything it has tested.")
    facts = memory_facts()
    mode = st.radio("What do you want to know?", ["What is linked to something?", "Are two things linked?"],
                    horizontal=True)
    if mode == "What is linked to something?":
        x = pick_by_words("Type a health topic", "ask1", "stunting, diabetes, toilet, child marriage")
        rows = facts[(facts["x"] == x) | (facts["y"] == x)].copy()
        rows["other"] = np.where(rows["x"] == x, rows["y"], rows["x"])
        good = rows[rows["label"] == "Validated"].copy()
        good["s"] = good["rho_disc"].abs()
        good = good.sort_values("s", ascending=False)
        if good.empty:
            st.info(f"CuraTrace tested **{len(rows)}** links with this number and none of them passed every "
                    "check. That is also an answer: nothing strong and reliable goes with it in this data.")
        else:
            takeaway(f"CuraTrace tested <b>{len(rows)}</b> links with <i>{short(x, 80).lower()}</i>. "
                     f"<b>{len(good)}</b> passed every check. The strongest are below.")
            for _, r in good.head(8).iterrows():
                with st.container(border=True):
                    st.markdown(plain(x, r["other"], r["rho_disc"]), unsafe_allow_html=True)
                    st.markdown(f"{card_id(r['id'])} · strength {abs(r['rho_disc']):.2f} · " + badges(r))
            if len(good) > 8:
                with st.expander(f"See all {len(good)} links"):
                    st.dataframe(good.assign(ID=good["id"].map(card_id))[
                        ["ID", "other", "rho_disc", "rho_hold", "dev", "six"]].round(2),
                        width="stretch", hide_index=True)
    else:
        c1, c2 = st.columns(2)
        with c1:
            x = pick_by_words("First thing", "ask2a", "clean fuel")
        with c2:
            y = pick_by_words("Second thing", "ask2b", "anaemia")
        if x == y:
            st.warning("Please choose two different things.")
            return
        r = facts[((facts["x"] == x) & (facts["y"] == y)) | ((facts["x"] == y) & (facts["y"] == x))]
        if r.empty:
            st.info("CuraTrace did not test this pair in its research, usually because both numbers are about "
                    "the same topic (an obvious link). You can still test it yourself on the "
                    "**Test any pair** page.")
            st.page_link(P_TEST, label="Open Test any pair", icon="🧪")
        else:
            r = r.iloc[0]
            verdict = {"Validated": "Yes, and it is reliable.",
                       "Supported": "It looked real, but it did not hold on hidden states."}.get(
                r["label"], "Too weak or possibly luck: CuraTrace does not trust it." if r["label"] in
                ("Pattern", "Rejected") else "It looked real at first, but it failed on hidden states.")
            st.markdown(f"### {verdict}")
            st.markdown(plain(x, y, r["rho_disc"]) if r["label"] == "Validated" else
                        f"Link strength in the discovery states: **{r['rho_disc']:+.2f}**"
                        + (f", in hidden states: **{r['rho_hold']:+.2f}**." if pd.notna(r["rho_hold"]) else
                           ". It did not pass the first checks, so CuraTrace did not test it on hidden states."),
                        unsafe_allow_html=True)
            st.markdown(f"{card_id(r['id'])} · " + badges(r))
            st.plotly_chart(scatter(data, x, y), width="stretch")
            st.page_link(P_TEST, label="Watch CuraTrace test this live", icon="🧪")
    st.info("Associations, never causes. District averages do not describe any one person.")
    st.markdown("**Could not find your answer?** Send your question to the team.")
    st.page_link(P_REQUEST, label="Send us a question", icon="✉️")


def page_request():
    head("✉️ Send us a question", "Teachers, health workers, NGOs, officials: tell us what you want CuraTrace to look into.")
    st.markdown("Use this to **suggest a question**, report something that looks wrong, or tell us how you "
                "would use CuraTrace. The student team reads every message.")
    if REQUEST_FORM_URL:
        if "docs.google.com" in REQUEST_FORM_URL:            # Google Forms
            url = REQUEST_FORM_URL.split("?")[0].replace("/viewform", "").rstrip("/") + "/viewform?embedded=true"
        else:                                                 # Microsoft Forms
            url = REQUEST_FORM_URL + ("&" if "?" in REQUEST_FORM_URL else "?") + "embed=true"
        st.components.v1.iframe(url, height=900, scrolling=True)
        st.link_button("Open the form in a new tab", REQUEST_FORM_URL)
    else:
        st.info("The question form is being set up. Please check back soon.")
    st.markdown('<div class="note">Please do not write anyone\'s personal health details. CuraTrace works only '
                'with public, combined district figures.</div>', unsafe_allow_html=True)


def page_about():
    head("ℹ️ About and method", "What this is, where the data comes from, how it works, and what it cannot do.")
    st.markdown(f"""
### What is {o.NAME}?
*(Our first version was called **ORACLE**.)*

A computer program that explores India's district health data **by itself**. It picks pairs of health
numbers, tests whether they move together, checks every result on states it has never seen, and keeps
a memory of every experiment, including the failures. It was built by three school students for the
**Times NIE Vista Ideathon**.

### The data
- **NFHS-5 district factsheets, 2019–21** — the National Family Health Survey, round 5, carried out
  by the International Institute for Population Sciences (IIPS) for the Ministry of Health and Family
  Welfare. About **6.37 lakh households** were surveyed.
- **707 districts**, 36 states and union territories, 104 health indicators.
- We used a public copy of the factsheets shared on GitHub (repository *SaiSiddhardhaKalla/NFHS*).
  It also carries the **NFHS-4 (2015–16)** value for each district, used for change over time.
- **NFHS-6 district fact sheets, 2023–24 (provisional)** — published by IIPS as compendiums for 35
  states/UTs. We used a table of them prepared by N. K. Patra (GitHub *nabinpatra007/nfhs6-district-data-india*).
  62 of our 86 indicators are in it; anaemia, clean fuel and sanitation are not yet.
- Only public, combined district figures. **No names, no personal records.**

### How it works
1. **Clean the data.** We found and fixed six errors, and set aside 18 indicators where hidden zeros
   meant "not published".
2. **Ask a question.** Pick two health numbers (86 usable indicators → 3,655 pairs).
3. **Test it.** Spearman rank correlation: do districts that are high on one tend to be high (or low) on the other?
4. **Luck check.** Benjamini–Hochberg correction across all tests, so chance findings are removed.
5. **Strength check.** The link must be at least moderate (|rho| ≥ 0.3).
6. **Surprise test.** Re-check on 30% of states hidden during discovery.
7. **Wealth check.** Hold district development (clean fuel, sanitation, electricity, women's schooling) steady.
8. **Remember.** Every result, and every reason for failure, is saved. Memory learns which kinds of ideas hold up.
9. **Change over time.** Test links between *changes* (NFHS-4 → NFHS-5), and re-test every finding on new NFHS-6 data.

### The proof that memory helps
Four versions each get 600 tests and are judged on exam states none of them saw. Memory that learns finds
**+71%** more real findings than no memory; only **+9%** comes from not repeating tests, and **+56%** from learning.

### What it cannot do
- It finds **associations, not causes**. A third factor can explain a link.
- It works on **districts, not people**. A district average says nothing certain about one person.
- Discoveries come from **2019–21**, partly during COVID; NFHS-6 is used only to re-check them, and it is provisional.
- Small districts give less exact numbers.

### Team
Srinivasan V · S V Esakki Roshan · Barath S — Bhaktavatsalam Vidyashram, Chennai.
The idea, the design and the testing are ours: we chose every check, found the errors in the data, ran the experiments and explained the results. We used AI as an assistant to help us write and debug the code.

### How to cite
*{o.NAME}: Autonomous Public Health Knowledge Discovery Engine. Times NIE Vista Ideathon, 2026.
Data: NFHS-5 district factsheets (2019–21), MoHFW / IIPS.*
""")


# ---------------- NAVIGATION ----------------
P_TEST = st.Page(page_test, title="Test any pair", icon="🧪", url_path="test-any-pair")
P_GENDER = st.Page(page_gender, title="Women and men", icon="⚧️", url_path="women-and-men")
P_AGE = st.Page(page_age, title="Age groups", icon="👨‍👩‍👧", url_path="age-groups")
P_ASK = st.Page(page_ask, title="Ask CuraTrace", icon="💬", url_path="ask")
P_REQUEST = st.Page(page_request, title="Send us a question", icon="✉️", url_path="send-a-question")
P_MEMORY = st.Page(page_memory, title="Does memory help?", icon="🏁", url_path="does-memory-help")
P_HOME = st.Page(page_home, title="Home", icon="🏠", default=True)
P_OVERVIEW = st.Page(page_overview, url_path="discoveries-overview", title="Discoveries overview", icon="📊")
P_ISSUES = st.Page(page_issues, url_path="health-issues", title="Health issues", icon="🩺")
P_TRENDS = st.Page(page_trends, url_path="trends", title="Trends 2015 → 2024", icon="📈")
P_ABOUT = st.Page(page_about, url_path="about", title="About and method", icon="ℹ️")
nav = st.navigation({
    "Start": [P_HOME],
    "Discoveries": [P_OVERVIEW,
                    st.Page(page_explore, url_path="explore", title="Explore a finding", icon="🔬"),
                    st.Page(page_surprises, url_path="real-surprises", title="Real surprises", icon="💡"),
                    st.Page(page_failures, url_path="failures", title="Failures explained", icon="🕵️")],
    "Live lab": [P_ASK, P_TEST,
                 st.Page(page_whatif, url_path="what-if", title="What if?", icon="🎚️"), P_REQUEST],
    "Health atlas": [P_ISSUES,
                     P_GENDER, P_AGE,
                     st.Page(page_tn, url_path="tamil-nadu", title="Tamil Nadu explorer", icon="📍")],
    "Memory and proof": [st.Page(page_learned, url_path="memory-learned", title="What memory learned", icon="🧠"),
                         P_MEMORY],
    "Time machine": [P_TRENDS,
                     st.Page(page_change, url_path="changing-together", title="Changing together", icon="🔗"),
                     st.Page(page_retest, url_path="nfhs6-retest", title="NFHS-6 retest", icon="🔁")],
    "About": [P_ABOUT],
}, expanded=True)
with st.sidebar:
    st.markdown(f'<div class="side-logo">{logo_mark(40)}<span><b>Cura</b><i>Trace</i></span></div>', unsafe_allow_html=True)
    st.caption("Autonomous Public Health Knowledge Discovery Engine")
nav.run()
with st.sidebar:
    st.divider()
    st.caption("Data: NFHS-4 (2015–16), NFHS-5 (2019–21) and provisional NFHS-6 (2023–24) district fact sheets, Ministry of Health and Family Welfare. "
               "Public, aggregated data only. Associations, never causes.")
    with st.expander("📖 Words used on this site"):
        st.markdown("""
- **Link / association**: two numbers rise and fall together across districts. It does **not** mean one causes the other.
- **rho (link strength)**: from −1 to +1. 0 = no link; near ±1 = very strong. Minus = one goes up as the other goes down.
- **p-value**: how likely a link this strong would appear by pure luck. Smaller = less likely to be luck.
- **Luck check (Benjamini–Hochberg)**: when you test thousands of pairs, some look real by chance. This removes them.
- **Hidden states**: states CuraTrace never looked at while discovering. A link must hold there too.
- **Validated**: passed the luck check, is at least moderate, and held on hidden states.
- **Wealth (development) check**: is the link still there once richer, better-educated districts are accounted for?
- **Median district**: the middle district when all are lined up; not pulled by a few extreme ones.
""")
    st.caption("Team: Srinivasan V · S V Esakki Roshan · Barath S · Bhaktavatsalam Vidyashram")
