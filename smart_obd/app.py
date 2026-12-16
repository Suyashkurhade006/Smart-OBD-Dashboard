"""SMART OBD — AI-Powered Vehicle Health Monitoring and Diagnostic System (Streamlit entry point)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

st.set_page_config(page_title="SMART OBD", page_icon=":material/directions_car:", layout="wide",
                   initial_sidebar_state="expanded")

from core import sources, state
from core.boot import boot, status_chip

boot()

PAGES = [
    st.Page("pages/1_Home.py", title="Home", icon=":material/home:", default=True),
    st.Page("pages/2_Live_Monitoring.py", title="Live Monitoring", icon=":material/speed:"),
    st.Page("pages/3_DTC_Diagnostics.py", title="DTC Diagnostics", icon=":material/troubleshoot:"),
    st.Page("pages/4_AI_Analysis.py", title="AI Analysis", icon=":material/psychology:"),
    st.Page("pages/5_Predictive_Maintenance.py", title="Predictive Maintenance", icon=":material/build:"),
    st.Page("pages/6_Analytics.py", title="Analytics", icon=":material/monitoring:"),
    st.Page("pages/7_Reports_History.py", title="Reports & History", icon=":material/description:"),
]
nav = st.navigation(PAGES)


def sidebar() -> None:
    ss = st.session_state
    with st.sidebar:
        st.markdown('<div class="logo">SMART <span>OBD</span></div>'
                    '<div class="sub" style="margin-bottom:10px">AI vehicle health &amp; diagnostics</div>',
                    unsafe_allow_html=True)
        st.markdown(status_chip(), unsafe_allow_html=True)
        n = len(ss.get("dtcs", []))
        st.markdown(f'<div class="sub" style="margin-top:8px">DTC simulation: <b>{n}</b> active code(s)</div>',
                    unsafe_allow_html=True)
        st.write("")
        with st.expander("Connection", expanded=not ss.get("connected")):
            mode = st.radio("Data source", ["Demo simulator", "ELM327 Bluetooth / USB"], key="ui_mode")
            if mode == "Demo simulator":
                sc = st.selectbox("Fault scenario", sources.SimSource.SCENARIOS, key="ui_scenario",
                                  help="Injects a realistic fault pattern into the simulated car.")
                src = ss.get("src")
                if isinstance(src, sources.SimSource) and ss.get("connected") and src.scenario != sc:
                    src.scenario = sc
                if st.button("Start / restart simulator", width="stretch"):
                    state.connect("Demo simulator", scenario=sc)
                    st.rerun()
            else:
                port = st.text_input("Serial / COM port", key="ui_port", placeholder="COM5  or  /dev/rfcomm0",
                                     help="Leave blank to auto-detect.")
                baud = st.selectbox("Baud rate", ["auto", "9600", "38400", "115200"], key="ui_baud")
                if st.button("Connect to ELM327", type="primary", width="stretch"):
                    with st.spinner("Connecting to adapter…"):
                        ok, msg = state.connect("ELM327", port, baud)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()
                if st.button("List serial ports", width="stretch"):
                    ports = sources.list_serial_ports()
                    st.code("\n".join(ports) if ports else "No serial ports found.\nPair the adapter first (PIN 1234 / 0000).")
            if ss.get("connected") and st.button("Disconnect", width="stretch"):
                state.disconnect()
                st.rerun()
        st.caption("Read-only: this app only reads data and fault codes; it never clears codes or writes to the ECU.")


sidebar()
nav.run()
