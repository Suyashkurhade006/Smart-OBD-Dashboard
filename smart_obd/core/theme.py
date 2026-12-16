"""Dark automotive theme: CSS, colours and small HTML/Plotly helpers."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

C = dict(
    bg="#080d19", card="#0f172a", border="#1f2b45", text="#e6ecff", muted="#8a97b8",
    blue="#3b82f6", cyan="#22d3ee", green="#22c55e", amber="#f59e0b", red="#ef4444",
    violet="#8b5cf6", orange="#fb923c", track="#1b2744",
)
SEV_COLOR = {"Low": C["green"], "Medium": C["amber"], "High": C["red"],
             "Warning": C["amber"], "Critical": C["red"], "Info": C["cyan"]}
PRIORITY_COLOR = {"Urgent": C["red"], "High": C["orange"], "Medium": C["amber"], "Low": C["cyan"]}

CSS = """
<style>
.stApp{background:radial-gradient(1100px 560px at 75% -8%, rgba(37,99,235,.16), transparent 60%), #080d19;}
section[data-testid="stSidebar"]{background:#0a1122;border-right:1px solid #1b2744}
.block-container{padding-top:3.2rem;max-width:1450px}
.card{background:linear-gradient(180deg,#131c33,#0f172a);border:1px solid #1f2b45;border-radius:16px;padding:18px 20px;margin-bottom:12px}
.card h4{margin:0 0 8px 0;font-size:.95rem;color:#8a97b8;font-weight:600;letter-spacing:.6px;text-transform:uppercase}
.kpi{background:linear-gradient(180deg,#131c33,#0f172a);border:1px solid #1f2b45;border-radius:14px;padding:14px 16px;height:100%}
.kpi-l{font-size:.68rem;white-space:nowrap;color:#8a97b8;letter-spacing:.5px;text-transform:uppercase;font-weight:600}
.kpi-v{font-size:1.9rem;font-weight:700;line-height:1.25;margin-top:2px}
.kpi-u{font-size:.9rem;font-weight:500;color:#8a97b8;margin-left:4px}
.kpi-s{font-size:.78rem;color:#8a97b8;margin-top:2px}
.title-xl{font-size:2.3rem;font-weight:800;letter-spacing:1.5px;line-height:1.1}
.sub{color:#8a97b8;font-size:.95rem}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.72rem;font-weight:700;border:1px solid;letter-spacing:.4px}
.row-alert{display:flex;align-items:center;gap:12px;padding:10px 14px;border-radius:12px;background:#0b1326;border:1px solid #1f2b45;margin-bottom:8px}
.row-alert .t{font-weight:600}
.row-alert .d{color:#8a97b8;font-size:.82rem}
.finding{border-left:4px solid;border-radius:12px;padding:12px 16px;background:#0b1326;border-top:1px solid #1f2b45;border-right:1px solid #1f2b45;border-bottom:1px solid #1f2b45;margin-bottom:8px}
.finding .t{font-weight:700;font-size:1rem}
.finding .d{color:#b9c4e3;font-size:.86rem;margin-top:4px}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px}
.logo{font-size:1.35rem;font-weight:800;letter-spacing:1.2px}
.logo span{color:#3b82f6}
.stButton>button,.stDownloadButton>button{border-radius:10px}
div[data-testid="stTabs"] button{font-weight:600}
/* let multiselect chips (e.g. the DTC code field) wrap instead of scrolling in one line */
[data-testid="stMultiSelect"] div:has(> input){flex-wrap:wrap !important;overflow:visible !important;height:auto !important;flex:1 1 0;min-width:0}
[data-testid="stMultiSelect"] div:has(> div > input){height:auto !important;max-height:none !important;min-height:2.5rem;width:100% !important;max-width:100% !important;align-items:flex-start !important}
[data-testid="stMultiSelect"] div:has(> div > div > input){height:auto !important}
[data-testid="stMultiSelect"] div:has(> div > input) > button{align-self:center}
</style>
"""


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def kpi(label: str, value, unit: str = "", sub: str = "", color: str | None = None) -> str:
    col = color or C["text"]
    return (f'<div class="kpi"><div class="kpi-l">{label}</div>'
            f'<div class="kpi-v" style="color:{col}">{value}<span class="kpi-u">{unit}</span></div>'
            f'<div class="kpi-s">{sub}</div></div>')


def pill(text: str, color: str) -> str:
    return (f'<span class="pill" style="color:{color};border-color:{color}66;'
            f'background:{color}1f">{text}</span>')


def header(title: str, subtitle: str = "", right_html: str = "") -> None:
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:14px">'
        f'<div><div class="title-xl">{title.upper()}</div><div class="sub">{subtitle}</div></div>'
        f'<div>{right_html}</div></div>', unsafe_allow_html=True)


def card_open(title: str = "") -> str:
    return f'<div class="card">{f"<h4>{title}</h4>" if title else ""}'


def style_fig(fig: go.Figure, height: int = 320, title: str | None = None) -> go.Figure:
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        height=height, margin=dict(l=10, r=10, t=48 if title else 30, b=10),
        font=dict(color=C["text"], size=12),
        title=dict(text=title, font=dict(size=14, color=C["text"]), x=0.01) if title else None,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(gridcolor="#18233f", zeroline=False)
    fig.update_yaxes(gridcolor="#18233f", zeroline=False)
    return fig


def health_ring(score: float, color: str, height: int = 250) -> go.Figure:
    fig = go.Figure(go.Pie(values=[max(score, 0.01), max(100 - score, 0.01)], hole=0.8, sort=False,
                           marker=dict(colors=[color, C["track"]]), textinfo="none",
                           hoverinfo="skip", showlegend=False, direction="clockwise"))
    fig.add_annotation(text=f"<b>{score:.0f}</b>", showarrow=False, y=0.54,
                       font=dict(size=54, color="#ffffff"))
    fig.add_annotation(text="HEALTH SCORE", showarrow=False, y=0.34, font=dict(size=11, color=C["muted"]))
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=0, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


def gauge(value: float, lo: float, hi: float, title: str, unit: str = "",
          warn: float | None = None, crit: float | None = None, low_bad: bool = False,
          height: int = 190, decimals: int = 0) -> go.Figure:
    steps = []
    if warn is not None and crit is not None:
        if low_bad:
            steps = [dict(range=[lo, crit], color="#7f1d1d"), dict(range=[crit, warn], color="#78350f"),
                     dict(range=[warn, hi], color="#0f2a1e")]
        else:
            steps = [dict(range=[lo, warn], color="#0f2a1e"), dict(range=[warn, crit], color="#78350f"),
                     dict(range=[crit, hi], color="#7f1d1d")]
    v = 0 if value != value else value  # NaN -> 0
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=v,
        number=dict(suffix=f" {unit}" if unit else "", font=dict(size=26, color=C["text"]),
                    valueformat=f".{decimals}f"),
        title=dict(text=title, font=dict(size=13, color=C["muted"])),
        gauge=dict(axis=dict(range=[lo, hi], tickcolor=C["muted"], tickfont=dict(size=9)),
                   bar=dict(color=C["blue"], thickness=0.28), bgcolor="#0b1326",
                   borderwidth=0, steps=steps)))
    fig.update_layout(height=height, margin=dict(l=18, r=18, t=38, b=6),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(color=C["text"]))
    return fig
