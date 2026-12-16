"""Session state, connection handling, data capture, full-scan orchestration."""
from __future__ import annotations

import copy
from datetime import datetime

import pandas as pd
import streamlit as st

from . import ai, dtc, health, history, maintenance, simulate, sources

MAX_BUF = 900

DEFAULT_VEHICLE = dict(make="MAZDA", model="Mazda6", year=2017, vin="JM1GL1W51H1138487",
                       mileage=140964, km_per_day=40,
                       last_service=maintenance.default_last_service(140964))


def init_state() -> None:
    ss = st.session_state
    if "src" not in ss:
        ss.src = sources.SimSource("Healthy")
        ss.connected = True
        ss.conn_msg = "Demo simulator running"
    ss.setdefault("buf", [])
    ss.setdefault("dtcs", [])
    ss.setdefault("scan_done", False)
    ss.setdefault("last_scan_ts", None)
    ss.setdefault("alert_log", [])
    if "vehicle" not in ss:
        ss.vehicle = copy.deepcopy(DEFAULT_VEHICLE)
    history.init_db()


def connect(mode: str, port: str = "", baud: str = "auto", scenario: str = "Healthy") -> tuple[bool, str]:
    ss = st.session_state
    disconnect()
    ss.buf, ss.scan_done = [], False
    if mode == "Demo simulator":
        ss.src = sources.SimSource(scenario)
        ss.connected, ss.conn_msg = True, "Demo simulator running"
        return True, ss.conn_msg
    src = sources.ELM327Source(port, baud)
    ok, msg = src.connect()
    if ok:
        ss.src, ss.connected, ss.conn_msg = src, True, msg
        vin = src.vin()
        if vin:
            ss.vehicle["vin"] = vin
    else:
        ss.connected, ss.conn_msg = False, msg
    return ok, msg


def disconnect() -> None:
    ss = st.session_state
    src = ss.get("src")
    if src is not None and getattr(src, "is_real", False):
        src.close()
    ss.connected = False
    ss.conn_msg = "Disconnected"


def capture(n: int, progress=None) -> None:
    ss = st.session_state
    if not ss.get("connected"):
        return
    for i in range(n):
        s = ss.src.read()
        if s:
            ss.buf.append(s)
        if progress is not None:
            progress.progress((i + 1) / n)
    ss.buf = ss.buf[-MAX_BUF:]


def read_faults() -> list[str]:
    ss = st.session_state
    codes = ss.src.read_dtcs() if ss.get("connected") else []
    ss.dtcs = [c.upper() for c in codes]
    ss.scan_done = True
    return ss.dtcs


def buffer_df(n: int | None = None) -> pd.DataFrame:
    buf = st.session_state.get("buf", [])
    df = pd.DataFrame(buf[-n:] if n else buf)
    return df


def set_codes(values) -> list[str]:
    """Normalise typed/selected codes into the active DTC list (single source of truth for the app)."""
    ss = st.session_state
    ok, bad = dtc.normalise(values)
    ss.dtcs = ok
    ss.dtc_invalid = bad
    ss.scan_done = True
    return ok


def assess_live() -> dict:
    """Analysis of the live-data buffer (used by the AI Analysis page; independent of the DTC simulation)."""
    ss = st.session_state
    df = buffer_df(600)
    res = ai.analyze(df if not df.empty else None)
    rows = dtc.enrich(ss.dtcs)
    maint = maintenance.evaluate(ss.vehicle, rows)
    h = health.compute(ss.vehicle, rows, res["findings"], maint)
    recs = maintenance.recommendations(ss.vehicle, rows, res["findings"], maint)
    return dict(vehicle=copy.deepcopy(ss.vehicle), source=getattr(ss.src, "name", "-"),
                ts=datetime.now().isoformat(timespec="seconds"), dtcs=rows, findings=res["findings"],
                frame=res["frame"], summary=res["summary"], stats=res["summary"].get("stats", {}),
                health=h, recs=recs, maint=maint)


def assess() -> dict:
    """DTC-driven assessment: everything is derived from the active fault codes + vehicle profile."""
    ss = st.session_state
    codes = tuple(ss.dtcs)
    rows = dtc.enrich(list(codes))
    maint = maintenance.evaluate(ss.vehicle, rows)
    insights = ai.dtc_insights(rows)
    summary = ai.dtc_summary(rows, insights)
    sim, effects = simulate.simulate_params(codes)
    stats = ai.param_stats(sim)
    summary["stats"] = stats
    summary["samples"] = int(len(sim))
    h = health.compute(ss.vehicle, rows, insights, maint)
    recs = maintenance.recommendations(ss.vehicle, rows, insights, maint)
    source = "DTC simulation" if not getattr(ss.src, "is_real", False) else f"{ss.src.name} + DTC list"
    return dict(vehicle=copy.deepcopy(ss.vehicle), source=source, ts=datetime.now().isoformat(timespec="seconds"),
                dtcs=rows, findings=insights, summary=summary, stats=stats, health=h, recs=recs, maint=maint,
                sim=sim, effects=effects)


def run_full_scan(progress=None, samples: int | None = None) -> int:
    """Scan using the active DTC codes, analyse and store the result in history.
    With a real adapter the fault codes are first read from the ECU."""
    ss = st.session_state
    if getattr(ss.src, "is_real", False) and ss.get("connected"):
        read_faults()
        capture(samples or 30, progress)
    elif progress is not None:
        progress.progress(1.0)
    a = assess()
    scan = {k: a[k] for k in ("vehicle", "source", "ts", "dtcs", "findings", "summary", "stats", "health", "recs")}
    sid = history.save_scan(scan)
    ss.last_scan_ts = a["ts"]
    return sid
