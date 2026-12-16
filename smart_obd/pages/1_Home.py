import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from core import dtc, health, state, theme
from core.boot import boot, status_chip
from core.theme import C, SEV_COLOR

boot()
ss = st.session_state


# ---------------- DTC input callbacks ----------------
def _on_codes_change() -> None:
    state.set_codes(ss.get("home_dtc_widget", []))


def _on_preset() -> None:
    name = ss.get("home_preset")
    if name:
        state.set_codes(dtc.PRESETS[name])
        ss.home_preset = None


def _clear_codes() -> None:
    state.set_codes([])


# keep the widget in sync with the active list (it can also be changed from the DTC Diagnostics page)
ss.setdefault("dtc_invalid", [])
ss.home_dtc_widget = list(ss.dtcs)

a = state.assess()
h, v = a["health"], ss.vehicle

theme.header("Vehicle Health", "Overall condition, detected faults and critical alerts", status_chip())

# ---------------- actions ----------------
b1, b2, b3, _ = st.columns([1.2, 1, 1, 3])
if b1.button("Run full scan", type="primary", width="stretch", disabled=not ss.get("connected"),
             help="Scans using the active DTC codes, analyses them and saves the result to history."):
    bar = st.progress(0.0, text="Scanning vehicle…")
    sid = state.run_full_scan(progress=bar)
    bar.empty()
    st.toast(f"Scan #{sid} saved to history", icon=":material/check_circle:")
    st.rerun()
b2.button("Clear DTC codes", width="stretch", on_click=_clear_codes, disabled=not ss.dtcs)
if b3.button("Capture live sample", width="stretch", disabled=not ss.get("connected"),
             help="Captures live-data samples for the Live Monitoring and AI Analysis pages."):
    bar = st.progress(0.0, text="Capturing live data…")
    state.capture(60 if not getattr(ss.src, "is_real", False) else 20, bar)
    bar.empty()
    st.rerun()

# ---------------- vehicle + score ----------------
c1, c2, c3 = st.columns([1.35, 1.05, 1.25])
with c1:
    st.markdown(
        f'<div class="card" style="margin-bottom:6px"><h4>Vehicle</h4>'
        f'<div style="font-size:1.6rem;font-weight:800">{v["year"]} {v["make"]} {v["model"]}</div>'
        f'<div class="sub" style="margin-bottom:12px">VIN: {v["vin"] or "—"}</div>'
        f'<div style="display:flex;gap:28px;flex-wrap:wrap">'
        f'<div><div class="kpi-l">Odometer</div><div style="font-size:1.25rem;font-weight:700">{float(v["mileage"]):,.0f} km</div></div>'
        f'<div><div class="kpi-l">Data source</div><div style="font-size:1.05rem;font-weight:600">{a["source"]}</div></div>'
        f'<div><div class="kpi-l">Last scan</div><div style="font-size:1.05rem;font-weight:600">'
        f'{(ss.last_scan_ts or "—").replace("T", " ")}</div></div></div></div>', unsafe_allow_html=True)

    # --- DTC code field: searchable dropdown + free typing ---
    labels = dtc.option_labels()
    options = list(labels) + [c for c in ss.dtcs if c not in labels]
    st.multiselect(
        "DTC code(s)", options, key="home_dtc_widget", on_change=_on_codes_change, accept_new_options=True,
        format_func=lambda c: labels.get(c, f"{c} · custom code"),
        placeholder="Search a code or description, or type any code (e.g. P0301) and press Enter",
        help="Pick standard OBD-II codes or type your own (P/B/C/U + 4 hex digits). Several codes are allowed; "
             "everything on Home, Predictive Maintenance, Analytics and Reports follows these codes.")
    if ss.dtc_invalid:
        st.warning("Ignored invalid code(s): " + ", ".join(ss.dtc_invalid) + " — use P/B/C/U followed by 4 hex digits, e.g. P0301.")
    st.selectbox("Quick preset", list(dtc.PRESETS), index=None, key="home_preset", on_change=_on_preset,
                 placeholder="Load a preset fault scenario…")

    with st.expander("Edit vehicle profile"):
        with st.form("veh_form"):
            f1, f2 = st.columns(2)
            make = f1.text_input("Make", v["make"])
            model = f2.text_input("Model", v["model"])
            f3, f4 = st.columns(2)
            year = f3.number_input("Year", 1990, 2035, int(v["year"]))
            km = f4.number_input("Odometer (km)", 0, 1_000_000, int(v["mileage"]), step=100)
            vin = st.text_input("VIN", v["vin"])
            perday = st.number_input("Typical daily distance (km)", 1, 500, int(v["km_per_day"]))
            if st.form_submit_button("Save profile"):
                ss.vehicle.update(make=make, model=model, year=int(year), mileage=float(km), vin=vin,
                                  km_per_day=int(perday))
                st.rerun()

with c2:
    st.plotly_chart(theme.health_ring(h["overall"], h["color"]), width="stretch", config={"displayModeBar": False}, key="home_ring")
    st.markdown(f'<div style="text-align:center;margin-top:-14px;font-size:1.05rem">'
                f'{theme.pill(h["label"].upper(), h["color"])}</div>', unsafe_allow_html=True)

with c3:
    k1, k2, k3 = st.columns(3)
    for col, (lab, val) in zip((k1, k2, k3), (("Maintenance", h["maintenance"]), ("Age / Miles", h["age_miles"]),
                                              ("Issues", h["issues"]))):
        col.markdown(theme.kpi(lab, f"{val:.0f}", color=health.score_color(val)), unsafe_allow_html=True)
    st.write("")
    gain = h["potential_gain"]
    tip = (f"Resolve the active fault codes and linked services (+{gain:.0f} points)" if gain >= 1
           else "No outstanding issues — keep up with scheduled maintenance")
    conf = a["summary"]["confidence"] * 100
    st.markdown(f'<div class="card" style="padding:12px 16px"><span style="font-size:1.2rem">💡</span> {tip}'
                f'<div class="sub" style="margin-top:6px">DTC simulation mode · {len(a["dtcs"])} active code(s) · '
                f'{conf:.0f}% data confidence</div></div>', unsafe_allow_html=True)

# ---------------- KPI strip (all driven by the active DTC codes) ----------------
n_f = len(a["dtcs"])
crit_dtc = sum(1 for d in a["dtcs"] if d["alert_level"] == "Critical")
crit_ai = sum(1 for f in a["findings"] if f["level"] == "Critical" and f.get("insight"))
crit_total = crit_dtc + crit_ai
overdue = int(a["maint"]["status"].isin(["Overdue", "Inspect now"]).sum())
status = a["summary"]["status"]
status_col = {"Normal": C["green"], "Attention": C["amber"], "Critical": C["red"]}.get(status, C["muted"])
if crit_total:
    crit_txt, crit_col = "CRITICAL", C["red"]
elif n_f:
    crit_txt, crit_col = "WARNING", C["amber"]
else:
    crit_txt, crit_col = "NORMAL", C["green"]
k = st.columns(4)
k[0].markdown(theme.kpi("Faults", n_f, sub=f"{crit_dtc} critical · {n_f - crit_dtc} other",
                        color=C["red"] if crit_dtc else (C["amber"] if n_f else C["green"])), unsafe_allow_html=True)
k[1].markdown(theme.kpi("Critical status", crit_txt, sub=f"{crit_total} critical alert(s)", color=crit_col),
              unsafe_allow_html=True)
k[2].markdown(theme.kpi("AI status", status, sub=f"{len(a['findings'])} AI finding(s)", color=status_col),
              unsafe_allow_html=True)
k[3].markdown(theme.kpi("Service overdue", overdue, sub="incl. fault-linked services",
                        color=C["red"] if overdue else C["green"]), unsafe_allow_html=True)
st.write("")

# ---------------- faults + alerts ----------------
l, r = st.columns([1.5, 1])
with l:
    st.markdown("#### Detected faults")
    if a["dtcs"]:
        for d in a["dtcs"]:
            col = SEV_COLOR[d["severity"]]
            custom = "" if d.get("in_db", True) else " · custom code"
            st.markdown(
                f'<div class="row-alert"><div style="min-width:70px;font-weight:800;font-size:1.05rem;color:{col}">{d["code"]}</div>'
                f'<div style="flex:1"><div class="t">{d["description"]}</div>'
                f'<div class="d">{d["maintenance_group"]}{custom} · first check: {d["first_check"]}</div></div>'
                f'<div>{theme.pill(d["severity"].upper(), col)}</div></div>', unsafe_allow_html=True)
    else:
        st.success("No fault codes active. Add DTC code(s) in the Vehicle section above to simulate faults.")
with r:
    st.markdown("#### Critical alerts")
    alerts = [(d["code"], d["description"], "Critical") for d in a["dtcs"] if d["alert_level"] == "Critical"]
    alerts += [("AI", f["title"], f["level"]) for f in a["findings"] if f.get("insight") and f["level"] != "Info"]
    if alerts:
        for code, text, lvl in alerts:
            col = SEV_COLOR[lvl]
            st.markdown(f'<div class="row-alert" style="border-left:4px solid {col}"><div style="flex:1">'
                        f'<div class="t">{text}</div><div class="d">{code} · {lvl}</div></div></div>',
                        unsafe_allow_html=True)
    else:
        st.info("No critical alerts.")
