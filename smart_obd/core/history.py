"""SQLite-backed scan history."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

DB = Path(__file__).resolve().parent.parent / "data" / "history.db"


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db() -> None:
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS scans(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, vehicle TEXT, mileage REAL,
            health REAL, issues REAL, maintenance REAL, age_miles REAL,
            dtc_count INTEGER, critical_count INTEGER, source TEXT, payload TEXT)""")


def save_scan(scan: dict) -> int:
    v, h = scan["vehicle"], scan["health"]
    crit = sum(1 for d in scan["dtcs"] if d.get("alert_level") == "Critical")
    crit += sum(1 for f in scan["findings"] if f["level"] == "Critical" and (not f.get("from_dtc") or f.get("insight")))
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO scans(ts,vehicle,mileage,health,issues,maintenance,age_miles,dtc_count,critical_count,source,payload)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (scan["ts"], f"{v['year']} {v['make']} {v['model']}", v["mileage"], h["overall"], h["issues"],
             h["maintenance"], h["age_miles"], len(scan["dtcs"]), crit, scan.get("source", ""),
             json.dumps(scan, default=str)))
        return int(cur.lastrowid)


def list_scans() -> pd.DataFrame:
    with _conn() as c:
        rows = c.execute("SELECT id,ts,vehicle,mileage,health,issues,maintenance,age_miles,dtc_count,"
                         "critical_count,source FROM scans ORDER BY ts DESC").fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    if not df.empty:
        df["ts"] = pd.to_datetime(df["ts"])
    return df


def get_scan(scan_id: int) -> dict | None:
    with _conn() as c:
        r = c.execute("SELECT payload,id FROM scans WHERE id=?", (int(scan_id),)).fetchone()
    if not r:
        return None
    d = json.loads(r["payload"])
    d["id"] = r["id"]
    return d


def delete_scan(scan_id: int) -> None:
    with _conn() as c:
        c.execute("DELETE FROM scans WHERE id=?", (int(scan_id),))


def clear_all() -> None:
    with _conn() as c:
        c.execute("DELETE FROM scans")


def seed_demo(vehicle: dict, n: int = 8) -> int:
    """Insert n synthetic past scans so the analytics / history pages have something to show."""
    from . import ai, dtc, health, maintenance
    rng = np.random.default_rng(7)
    pools = [[], ["P0420"], ["P0171"], ["P0128"], ["P0301", "P0300"], ["P0562"], ["P0217", "P0480"], ["P0101"], []]
    now = datetime.now()
    for i in range(n):
        days_ago = (n - i) * 14
        v = dict(vehicle)
        v["mileage"] = max(0, float(vehicle["mileage"]) - days_ago * float(vehicle.get("km_per_day", 40)))
        v["last_service"] = {k: min(val, v["mileage"]) for k, val in vehicle["last_service"].items()}
        codes = pools[int(rng.integers(0, len(pools)))]
        rows = dtc.enrich(codes)
        maint = maintenance.evaluate(v, rows)
        findings = ai.dtc_insights(rows)
        h = health.compute(v, rows, findings, maint)
        scan = dict(ts=(now - timedelta(days=days_ago, minutes=int(rng.integers(0, 600)))).isoformat(timespec="seconds"),
                    source="Demo history (DTC simulation)", vehicle=v, health=h, dtcs=rows, findings=findings,
                    stats={}, recs=maintenance.recommendations(v, rows, findings, maint),
                    summary=dict(status="Normal", samples=0, outlier_pct=0, confidence=0, method="-"))
        save_scan(scan)
    return n
