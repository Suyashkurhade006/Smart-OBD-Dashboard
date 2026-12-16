import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import maintenance, state, theme
from core.boot import boot, status_chip
from core.theme import C, PRIORITY_COLOR

boot()
ss = st.session_state
theme.header("Predictive Maintenance", "Inspection suggestions and maintenance priorities driven by the active DTC codes and service history",
             status_chip())
if not ss.dtcs:
    st.info("No DTC codes are active — showing the mileage-based schedule only. Add codes on the **Home** page to see fault-driven priorities.")
else:
    st.caption("Active codes: " + ", ".join(ss.dtcs))

a = state.assess()
maint, recs = a["maint"], a["recs"]

counts = {p: sum(1 for r in recs if r["priority"] == p) for p in ("Urgent", "High", "Medium", "Low")}
k = st.columns(4)
for col, p in zip(k, counts):
    col.markdown(theme.kpi(f"{p} priority", counts[p], sub="actions", color=PRIORITY_COLOR[p] if counts[p] else C["green"]),
                 unsafe_allow_html=True)
st.write("")

tab1, tab2, tab3 = st.tabs(["Priority actions", "Service schedule", "System risk"])

with tab1:
    if not recs:
        st.success("No maintenance actions needed right now.")
    for r in recs:
        col = PRIORITY_COLOR[r["priority"]]
        st.markdown(
            f'<div class="finding" style="border-left-color:{col}">'
            f'<div style="display:flex;justify-content:space-between;align-items:center">'
            f'<div class="t">{r["title"]}</div><div>{theme.pill(r["priority"].upper(), col)} '
            f'{theme.pill(r["source"].upper(), C["blue"])}</div></div>'
            f'<div class="d">{r["detail"]}</div><div class="d"><b>Action:</b> {r["action"]}</div></div>',
            unsafe_allow_html=True)

with tab2:
    st.caption(f"Odometer: {float(ss.vehicle['mileage']):,.0f} km · assumed usage {ss.vehicle['km_per_day']} km/day "
               "(edit on the Home page). Edit **Last service (km)** below to update the schedule.")
    show = maint[["item", "trigger", "last_km", "interval_km", "due_at_km", "remaining_km", "life_used_pct", "status", "est_due_date"]].copy()
    edited = st.data_editor(
        show, hide_index=True, width="stretch", key="sched_editor",
        disabled=["item", "trigger", "interval_km", "due_at_km", "remaining_km", "life_used_pct", "status", "est_due_date"],
        column_config={
            "item": "Service item", "trigger": st.column_config.TextColumn("Trigger", width=170), "last_km": st.column_config.NumberColumn("Last service (km)", format="%d", step=500),
            "interval_km": st.column_config.NumberColumn("Interval (km)", format="%d"),
            "due_at_km": st.column_config.NumberColumn("Due at (km)", format="%d"),
            "remaining_km": st.column_config.NumberColumn("Remaining (km)", format="%d"),
            "life_used_pct": st.column_config.ProgressColumn("Interval used", min_value=0, max_value=100, format="%.0f%%"),
            "status": st.column_config.TextColumn("Status", width=105), "est_due_date": "Est. due date"})
    if st.button("Save service history", type="primary"):
        for _, row in edited.iterrows():
            ss.vehicle["last_service"][row["item"]] = float(row["last_km"])
        st.rerun()

    fig = go.Figure()
    SC = {"Overdue": C["red"], "Inspect now": C["red"], "Due soon": C["amber"], "Monitor": C["cyan"], "OK": C["green"]}
    colors = [SC[s] for s in maint["status"]]
    fig.add_trace(go.Bar(y=maint["item"], x=maint["remaining_km"], orientation="h", marker_color=colors,
                         text=["Inspect now" if s == "Inspect now" else "Monitor" if s == "Monitor" else f"{v:,.0f} km"
                               for s, v in zip(maint["status"], maint["remaining_km"])], textposition="outside"))
    fig.add_vline(x=0, line=dict(color="#fff", width=1))
    theme.style_fig(fig, 420, "Distance remaining to next service (negative = overdue, red = overdue / fault-linked)")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="pm_bar")

with tab3:
    risk = maintenance.system_risk(a["dtcs"], a["findings"], maint)
    if risk.empty:
        st.success("No system shows elevated risk.")
    else:
        colors = [C["red"] if r >= 60 else C["amber"] if r >= 30 else C["green"] for r in risk["risk"]]
        fig = go.Figure(go.Bar(x=risk["risk"], y=risk["system"], orientation="h", marker_color=colors,
                               text=risk["risk"].round(0), textposition="outside"))
        theme.style_fig(fig, max(260, 44 * len(risk)), "Risk index by vehicle system (0–100)")
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(range=[0, 110])
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="pm_risk")
        st.caption("Index combines active fault severity and overdue / due-soon service items per system.")
