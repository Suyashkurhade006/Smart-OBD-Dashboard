import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from core import dtc, state, theme
from core.boot import boot, status_chip
from core.theme import C, SEV_COLOR

boot()
ss = st.session_state
df = dtc.load_dtc()
theme.header("DTC Diagnostics", f"Search {len(df):,} generic OBD-II fault codes · prefix (P, P0, P03) or exact code (P0301)",
             status_chip())

q1, q2, q3, q4 = st.columns([2, 1.2, 1.2, 1.4])
query = q1.text_input("Search code or keyword", placeholder="P  ·  P0  ·  P0301  ·  misfire  ·  coolant", key="dtc_q")
cats = q2.multiselect("System", sorted(df["category_name"].unique()), key="dtc_cat")
sevs = q3.multiselect("Severity", ["High", "Medium", "Low"], key="dtc_sev")
groups = q4.multiselect("Maintenance group", sorted(df["maintenance_group"].unique()), key="dtc_grp")

res = dtc.search(df, query, cats, sevs, groups)
st.caption(f"{len(res):,} matching code(s)" + (" — showing the first 500" if len(res) > 500 else ""))
view = res.head(500).reset_index(drop=True)

left, right = st.columns([1.5, 1])
with left:
    show = view[["code", "description", "severity", "maintenance_group"]].rename(columns={
        "code": "Code", "description": "Description", "severity": "Severity", "maintenance_group": "System / group"})
    ev = st.dataframe(show, hide_index=True, width="stretch", height=min(520, 40 + 35 * max(len(view), 1)), on_select="rerun",
                      selection_mode="single-row", key="dtc_table",
                      column_config={"Code": st.column_config.TextColumn(width=72),
                                     "Severity": st.column_config.TextColumn(width=78),
                                     "Description": st.column_config.TextColumn(width=250),
                                     "System / group": st.column_config.TextColumn(width=170)})
with right:
    row = None
    sel = ev.selection.rows if ev and ev.selection else []
    if sel and sel[0] < len(view):
        row = view.iloc[sel[0]].to_dict()
    elif len(view) == 1:
        row = view.iloc[0].to_dict()
    if row is None:
        st.markdown('<div class="card"><h4>Code details</h4><div class="sub">Select a row (or search an exact code) '
                    'to see the description, affected system, severity and recommended first checks.</div></div>',
                    unsafe_allow_html=True)
    else:
        col = SEV_COLOR[row["severity"]]
        st.markdown(
            f'<div class="card" style="border-top:3px solid {col}"><h4>Code details</h4>'
            f'<div style="font-size:2rem;font-weight:800;color:{col}">{row["code"]}</div>'
            f'<div style="font-size:1.1rem;font-weight:600;margin:2px 0 10px">{row["description"]}</div>'
            f'{theme.pill(row["severity"].upper() + " SEVERITY", col)} '
            f'{theme.pill(row["alert_level"].upper(), SEV_COLOR[row["alert_level"]])} '
            f'{theme.pill(row["category_name"].upper(), C["blue"])}'
            f'<hr style="border-color:#1f2b45;margin:14px 0">'
            f'<div class="kpi-l">Affected system</div><div style="margin-bottom:8px">{row["maintenance_group"]}</div>'
            f'<div class="kpi-l">Fault type</div><div style="margin-bottom:8px">{row["fault_type"]}</div>'
            f'<div class="kpi-l">Recommended first check</div><div style="margin-bottom:8px;font-weight:600">{row["first_check"]}</div>'
            f'<div class="kpi-l">Related live PID</div><div style="margin-bottom:8px">{row["related_live_pid"]}</div>'
            f'<div class="kpi-l">Readable on a real car</div><div style="margin-bottom:8px">{row["readable_on_real_car"]}</div>'
            f'<div class="kpi-l">Health score impact</div><div>−{row["health_deduction"]} points</div></div>',
            unsafe_allow_html=True)
        b1, b2 = st.columns(2)
        if b1.button("Add to detected faults", width="stretch", disabled=row["code"] in ss.dtcs):
            ss.dtcs.append(row["code"])
            ss.scan_done = True
            st.toast(f"{row['code']} added to the active fault list")
            st.rerun()
        if row["category"] == "B" and "Airbag" in row["maintenance_group"]:
            b2.warning("Do not probe SRS circuits.")

st.divider()
h1, h2 = st.columns([3, 1])
h1.markdown("#### Active fault list")
if h2.button("Read from vehicle", width="stretch", disabled=not ss.get("connected")):
    state.read_faults()
    st.rerun()
active = dtc.enrich(ss.dtcs)
if active:
    import pandas as pd
    tbl = pd.DataFrame(active)[["code", "description", "severity", "maintenance_group", "first_check"]]
    tbl.columns = ["Code", "Description", "Severity", "System", "Recommended first check"]
    st.dataframe(tbl, hide_index=True, width="stretch")
    if st.button("Clear in-app list", help="Only clears the list in this dashboard; the vehicle's ECU is not touched."):
        ss.dtcs = []
        st.rerun()
else:
    st.caption("No active faults. Read them from the vehicle or add codes from the search results.")
