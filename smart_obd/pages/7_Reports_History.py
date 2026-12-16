import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from core import health, history, report, state, theme
from core.boot import boot, status_chip
from core.theme import C, SEV_COLOR

boot()
ss = st.session_state
theme.header("Reports & History", "Previous scan results and PDF diagnostic reports", status_chip())
st.caption("Scans use the active DTC codes: " + (", ".join(ss.dtcs) if ss.dtcs else "none (healthy baseline)") + " — change them on the Home page.")

b1, b2, b3, b4 = st.columns([1.2, 1.3, 1.1, 1.1])
if b1.button("Run & save new scan (active codes)", type="primary", width="stretch", disabled=not ss.get("connected")):
    bar = st.progress(0.0, text="Scanning vehicle…")
    sid = state.run_full_scan(progress=bar)
    bar.empty()
    st.toast(f"Scan #{sid} saved", icon=":material/check_circle:")
    st.rerun()

a = state.assess()
cur = {k: a[k] for k in ("vehicle", "source", "ts", "dtcs", "findings", "summary", "stats", "health", "recs")}
b2.download_button("Report for current state (PDF)", data=report.build_pdf(cur), file_name="smart_obd_current_report.pdf",
                   mime="application/pdf", width="stretch")

scans = history.list_scans()
if b3.button("Load demo history", width="stretch", help="Adds 8 synthetic past scans for demonstration."):
    history.seed_demo(ss.vehicle)
    st.rerun()
if b4.button("Delete all history", width="stretch", disabled=scans.empty, help="Removes every saved scan."):
    history.clear_all()
    st.toast("All history deleted", icon=":material/delete:")
    st.rerun()

if scans.empty:
    st.info("No saved scans yet. Run a scan, or load demo history to explore this page.")
    st.stop()

st.markdown("#### Scan history")
table = scans.copy()
table["ts"] = table["ts"].dt.strftime("%Y-%m-%d %H:%M")
view = table[["id", "ts", "vehicle", "mileage", "health", "dtc_count", "critical_count", "source"]]
ev = st.dataframe(
    view, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="hist_tbl",
    column_config={"id": "ID", "ts": "Date", "vehicle": "Vehicle",
                   "mileage": st.column_config.NumberColumn("Odometer (km)", format="%d"),
                   "health": st.column_config.ProgressColumn("Health", min_value=0, max_value=100, format="%.0f"),
                   "dtc_count": "Faults", "critical_count": "Critical", "source": "Source"})
st.download_button("Export history (CSV)", data=scans.to_csv(index=False), file_name="smart_obd_history.csv", mime="text/csv")

sel = ev.selection.rows if ev and ev.selection else []
sid = int(view.iloc[sel[0]]["id"]) if sel else int(view.iloc[0]["id"])
scan = history.get_scan(sid)
if scan:
    st.divider()
    h = scan["health"]
    st.markdown(f"#### Scan #{sid} · {str(scan['ts'])[:16].replace('T', ' ')}")
    k = st.columns(5)
    k[0].markdown(theme.kpi("Overall", f"{h['overall']:.0f}", sub=h["label"], color=h["color"]), unsafe_allow_html=True)
    for col, (lab, key) in zip(k[1:4], (("Issues", "issues"), ("Maintenance", "maintenance"), ("Age / Miles", "age_miles"))):
        col.markdown(theme.kpi(lab, f"{h[key]:.0f}", color=health.score_color(h[key])), unsafe_allow_html=True)
    k[4].markdown(theme.kpi("Faults", len(scan["dtcs"]), sub=f"{len(scan['findings'])} AI finding(s)"), unsafe_allow_html=True)
    st.write("")

    d1, d2 = st.columns(2)
    with d1:
        st.markdown("**Fault codes**")
        if scan["dtcs"]:
            for d in scan["dtcs"]:
                col = SEV_COLOR[d["severity"]]
                st.markdown(f'<div class="row-alert"><div style="min-width:64px;font-weight:800;color:{col}">{d["code"]}</div>'
                            f'<div style="flex:1"><div class="t">{d["description"]}</div>'
                            f'<div class="d">{d["maintenance_group"]}</div></div>{theme.pill(d["severity"].upper(), col)}</div>',
                            unsafe_allow_html=True)
        else:
            st.caption("No fault codes in this scan.")
    with d2:
        st.markdown("**AI findings & recommendations**")
        if scan["findings"]:
            for f in scan["findings"]:
                col = SEV_COLOR[f["level"]]
                st.markdown(f'<div class="finding" style="border-left-color:{col}"><div class="t">{f["title"]}</div>'
                            f'<div class="d">{f["evidence"]}</div></div>', unsafe_allow_html=True)
        else:
            st.caption("No AI findings in this scan.")
        for r in scan.get("recs", [])[:5]:
            st.markdown(f"- **{r['priority']}** — {r['title']}")

    c1, c2 = st.columns([1, 1])
    c1.download_button("Download PDF report", data=report.build_pdf(scan), file_name=f"smart_obd_report_{sid}.pdf",
                       mime="application/pdf", type="primary", width="stretch", key=f"pdf_{sid}")
    if c2.button("Delete this scan", width="stretch", key=f"del_{sid}"):
        history.delete_scan(sid)
        st.toast(f"Scan #{sid} deleted", icon=":material/delete:")
        st.rerun()
