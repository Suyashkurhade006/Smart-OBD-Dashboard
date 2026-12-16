import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import ai, dtc, state, theme
from core.boot import boot, status_chip
from core.theme import C, SEV_COLOR

boot()
ss = st.session_state
theme.header("AI Analysis", "Anomaly detection and fault classification on live vehicle data", status_chip())

b1, b2, b3, _ = st.columns([1.3, 1.3, 1, 2.5])
if b1.button("Capture 60 more samples", width="stretch", disabled=not ss.get("connected")):
    bar = st.progress(0.0, text="Capturing…")
    state.capture(60 if not getattr(ss.src, "is_real", False) else 20, bar)
    bar.empty()
    st.rerun()
if b2.button("Capture 150 samples", width="stretch", disabled=not ss.get("connected")):
    bar = st.progress(0.0, text="Capturing…")
    state.capture(150 if not getattr(ss.src, "is_real", False) else 40, bar)
    bar.empty()
    st.rerun()
if b3.button("Clear data", width="stretch"):
    ss.buf = []
    st.rerun()

a = state.assess_live()
summ, frame = a["summary"], a["frame"]

if frame is None:
    st.info(f"At least 20 samples are needed for analysis (have {summ['samples']}). "
            "Capture data above or stream on the **Live Monitoring** page.")
    st.stop()

status_col = {"Normal": C["green"], "Watch": C["amber"], "Attention": C["amber"], "Critical": C["red"]}[summ["status"]]
k = st.columns(4)
k[0].markdown(theme.kpi("Overall status", summ["status"], color=status_col, sub=f"method: {summ['method']}"), unsafe_allow_html=True)
k[1].markdown(theme.kpi("Samples analysed", summ["samples"]), unsafe_allow_html=True)
k[2].markdown(theme.kpi("Outlier samples", f"{summ['outlier_pct']:.1f}", "%",
                        sub="multivariate anomalies", color=C["amber"] if summ["outlier_pct"] > 8 else None), unsafe_allow_html=True)
k[3].markdown(theme.kpi("Findings", len(a["findings"]), sub=f"confidence {summ['confidence'] * 100:.0f}% data quality"),
              unsafe_allow_html=True)
st.write("")

st.markdown("#### Detected issues")
if not a["findings"]:
    st.success("No abnormal behaviour detected — all monitored parameters are within expected patterns.")
for i, f in enumerate(a["findings"]):
    col = SEV_COLOR[f["level"]]
    st.markdown(
        f'<div class="finding" style="border-left-color:{col}">'
        f'<div style="display:flex;justify-content:space-between;align-items:center">'
        f'<div class="t">{f["title"]}</div><div>{theme.pill(f["level"].upper(), col)} '
        f'{theme.pill(f"{f["confidence"] * 100:.0f}% CONFIDENCE", C["blue"])}</div></div>'
        f'<div class="d"><b>Evidence:</b> {f["evidence"]}</div>'
        f'<div class="d"><b>Suggested action:</b> {f["action"]}</div></div>', unsafe_allow_html=True)
    hints = ai.KIND_HINTS.get(f["kind"], {})
    cand = dtc.suggest_for(hints.get("groups"), hints.get("keywords"))
    if not cand.empty:
        with st.expander(f"Possible related fault codes — {f['title']}"):
            show = cand[["code", "description", "severity", "first_check"]]
            show.columns = ["Code", "Description", "Severity", "First check"]
            st.dataframe(show, hide_index=True, width="stretch")

st.markdown("#### Anomaly timeline")
x = frame["t"] if "t" in frame else frame.index
fig = go.Figure()
fig.add_trace(go.Scatter(x=x, y=frame["rpm"], name="RPM", line=dict(color=C["blue"], width=2)))
fig.add_trace(go.Scatter(x=x, y=frame["coolant"] * 20, name="Coolant ×20 (°C scaled)", line=dict(color=C["red"], width=1.5), opacity=0.7))
an = frame[frame["anomaly"]]
fig.add_trace(go.Scatter(x=an["t"] if "t" in an else an.index, y=an["rpm"], mode="markers", name="Anomaly",
                         marker=dict(color=C["amber"], size=10, line=dict(color="#fff", width=1))))
theme.style_fig(fig, 320)
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="ai_tl")

c1, c2 = st.columns([1.2, 1])
with c1:
    fig = go.Figure(go.Scatter(x=x, y=frame["anomaly_score"], fill="tozeroy", mode="lines",
                               line=dict(color=C["violet"], width=1.8), name="Anomaly score"))
    fig.add_hline(y=75, line=dict(color=C["red"], dash="dash"), annotation_text="alert level")
    theme.style_fig(fig, 280, "Anomaly score (0–100)")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="ai_score")
with c2:
    zc = [f"z_{p}" for p in ai.PARAMS]
    z = frame[zc].tail(80).abs().T
    fig = go.Figure(go.Heatmap(z=z.values, y=[ai.LABELS[p] for p in ai.PARAMS], colorscale=[[0, "#0b1326"], [0.5, "#1d4ed8"], [1, "#ef4444"]],
                               zmin=0, zmax=6, colorbar=dict(title="|z|", thickness=10)))
    theme.style_fig(fig, 280, "Deviation per parameter (last 80 samples)")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="ai_heat")

st.markdown("#### Parameter statistics")
stats = pd.DataFrame(summ["stats"]).T.rename(columns={"min": "Min", "mean": "Mean", "max": "Max"})
stats.index = [f"{ai.LABELS[i]} ({ai.UNITS[i]})" for i in stats.index]
st.dataframe(stats.round(1), width="stretch")
st.caption("Method: an Isolation Forest flags unusual combinations of RPM, speed, temperature, load, throttle and voltage; "
           "engineering rules then classify what is wrong. Results are indicators, not a diagnosis — confirm with the suggested checks.")
