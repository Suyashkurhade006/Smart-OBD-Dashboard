import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import ai, state, theme
from core.boot import boot, status_chip
from core.theme import C

boot()
ss = st.session_state
theme.header("Live Monitoring", "Real-time OBD-II parameters", status_chip())

t1, t2, t3, t4 = st.columns([1, 1.4, 1, 1])
running = t1.toggle("Live streaming", value=True, key="live_running")
window = t2.slider("Time window (samples)", 30, 600, 120, key="live_window")
if t3.button("Clear data", width="stretch"):
    ss.buf, ss.alert_log = [], []
t4.download_button("Download CSV", data=state.buffer_df().to_csv(index=False) if ss.buf else "",
                   file_name="smart_obd_live.csv", mime="text/csv", disabled=not ss.buf, width="stretch")

if not ss.get("connected"):
    st.warning("Not connected. Open **Connection** in the sidebar and start the simulator or connect your ELM327 adapter.")
    st.stop()

INTERVAL = 1.0 if not getattr(ss.src, "is_real", False) else 2.0


def line_chart(df, cols, title, ymin=None, ymax=None, height=250, key=""):
    fig = go.Figure()
    for col, name, color in cols:
        fig.add_trace(go.Scatter(x=df["t"], y=df[col], name=name, mode="lines", line=dict(color=color, width=2.2)))
    theme.style_fig(fig, height, title)
    if ymin is not None:
        fig.update_yaxes(range=[ymin, ymax])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)


def render():
    if ss.get("live_running"):
        s = ss.src.read()
        if s:
            ss.buf.append(s)
            ss.buf = ss.buf[-state.MAX_BUF:]
            for al in ai.live_alerts(s):
                last = next((x for x in reversed(ss.alert_log) if x["rule"] == al["rule"]), None)
                if last is None or len(ss.buf) - last["idx"] > 20:
                    ss.alert_log.append(dict(al, idx=len(ss.buf), time=s["t"].strftime("%H:%M:%S")))
            ss.alert_log = ss.alert_log[-30:]
    if not ss.buf:
        st.info("Waiting for data… switch **Live streaming** on.")
        return
    df = pd.DataFrame(ss.buf[-window:])
    cur = ss.buf[-1]

    def val(key, fmt="{:.0f}"):
        x = cur.get(key)
        return "—" if x is None or x != x else fmt.format(x)

    cool = cur.get("coolant") or 0
    volt = cur.get("voltage") or 0
    cols = st.columns(6)
    cols[0].markdown(theme.kpi("RPM", val("rpm"), "rpm"), unsafe_allow_html=True)
    cols[1].markdown(theme.kpi("Speed", val("speed"), "km/h"), unsafe_allow_html=True)
    cols[2].markdown(theme.kpi("Engine temp", val("coolant"), "°C",
                               color=C["red"] if cool >= 105 else C["amber"] if cool >= 98 else None), unsafe_allow_html=True)
    cols[3].markdown(theme.kpi("Engine load", val("load"), "%"), unsafe_allow_html=True)
    cols[4].markdown(theme.kpi("Throttle", val("throttle"), "%"), unsafe_allow_html=True)
    cols[5].markdown(theme.kpi("Battery", val("voltage", "{:.1f}"), "V",
                               color=C["red"] if 0 < volt < 12.0 and (cur.get("rpm") or 0) > 600 else None),
                     unsafe_allow_html=True)
    st.write("")

    g = st.columns(4)
    g[0].plotly_chart(theme.gauge(cur.get("rpm") or 0, 0, 7000, "RPM", "", 5500, 6500), width="stretch",
                      config={"displayModeBar": False}, key="g_rpm")
    g[1].plotly_chart(theme.gauge(cur.get("speed") or 0, 0, 220, "Speed", "km/h"), width="stretch",
                      config={"displayModeBar": False}, key="g_speed")
    g[2].plotly_chart(theme.gauge(cool, 40, 130, "Coolant", "°C", 98, 105), width="stretch",
                      config={"displayModeBar": False}, key="g_cool")
    g[3].plotly_chart(theme.gauge(volt, 9, 16, "Battery", "V", 13.0, 12.0, low_bad=True, decimals=1),
                      width="stretch", config={"displayModeBar": False}, key="g_volt")

    c1, c2 = st.columns(2)
    with c1:
        line_chart(df, [("rpm", "RPM", C["blue"])], "RPM", key="c_rpm")
        line_chart(df, [("coolant", "Coolant", C["red"]), ("intake", "Intake", C["amber"])], "Temperatures (°C)", key="c_temp")
    with c2:
        line_chart(df, [("speed", "Speed (km/h)", C["cyan"])], "Vehicle speed", key="c_spd")
        line_chart(df, [("load", "Load %", C["violet"]), ("throttle", "Throttle %", C["green"])],
                   "Engine load & throttle position", 0, 100, key="c_load")
    line_chart(df, [("voltage", "Battery voltage", C["orange"])], "Battery / system voltage (V)", 9, 16, 220, key="c_volt")

    st.markdown("#### Alerts")
    if ss.alert_log:
        log = pd.DataFrame(ss.alert_log[::-1])[["level", "rule", "value", "time"]]
        log.columns = ["Status", "Rule", "Value", "Time"]
        st.dataframe(log, hide_index=True, width="stretch")
    else:
        st.caption("No alerts raised in this session.")


frag = st.fragment(run_every=INTERVAL if running else None)(render)
frag()
