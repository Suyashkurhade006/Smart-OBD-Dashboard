"""Predictive maintenance: service schedule + prioritised recommendations driven by active fault codes."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

# item, interval (km), primary system group, extra groups whose faults also point to this item
SCHEDULE = [
    ("Engine oil & filter", 10000, "Engine & powertrain general", ("Idle, speed & oil pressure",)),
    ("Tyre rotation & check", 10000, "Tyre pressure", ()),
    ("Engine air filter", 20000, "Air intake & fuel metering", ()),
    ("12 V battery test", 30000, "Charging & electrical", ()),
    ("Brake fluid", 40000, "Brake system", ("ABS / wheel speed", "Steering & stability")),
    ("Spark plugs", 60000, "Ignition & misfire", ()),
    ("Coolant flush", 60000, "Engine cooling & thermal", ()),
    ("Transmission fluid", 60000, "Transmission", ()),
    ("Fuel filter & injector service", 60000, "Fuel delivery & injection", ()),
    ("Catalyst & emissions check", 60000, "Emission control", ()),
    ("Throttle body cleaning", 60000, "Throttle-by-wire & pedal", ()),
    ("Turbo & intercooler inspection", 80000, "Turbo & diesel systems", ()),
    ("Oxygen sensor inspection", 100000, "Oxygen sensors", ()),
    ("Timing belt / chain inspection", 100000, "Crank/cam & knock sensors", ()),
]
ITEM_GROUPS = {item: (grp, *extra) for item, _, grp, extra in SCHEDULE}
GROUP_TO_ITEMS: dict[str, list[str]] = {}
for _item, _groups in ITEM_GROUPS.items():
    for _g in _groups:
        GROUP_TO_ITEMS.setdefault(_g, []).append(_item)

USED_FACTOR = [0.55, 0.7, 0.5, 0.6, 0.8, 0.65, 0.7, 0.6, 0.5, 0.55, 0.6, 0.5, 0.4, 0.4]
PRIORITY_ORDER = {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}
SEV_TO_PRIORITY = {"High": "Urgent", "Medium": "High", "Low": "Medium"}
FIND_TO_PRIORITY = {"Critical": "Urgent", "Warning": "High", "Info": "Low"}
SEV_RANK = {"Low": 1, "Medium": 2, "High": 3}
FAULT_STATUSES = ("Overdue", "Inspect now")


def default_last_service(mileage: float) -> dict:
    """Plausible service history: every item mid-interval, so a clean car shows nothing overdue."""
    m = float(mileage)
    return {item: max(0.0, m - interval * f) for (item, interval, _g, _e), f in zip(SCHEDULE, USED_FACTOR)}


def evaluate(vehicle: dict, dtcs: list[dict] | None = None) -> pd.DataFrame:
    """Service schedule; items linked to active fault codes are escalated to 'Inspect now' / 'Monitor'."""
    mileage = float(vehicle.get("mileage", 0))
    per_day = max(float(vehicle.get("km_per_day", 40)), 1.0)
    last = vehicle.get("last_service", {})
    linked: dict[str, list[dict]] = {}
    for r in dtcs or []:
        for item in GROUP_TO_ITEMS.get(r["maintenance_group"], []):
            linked.setdefault(item, []).append(r)
    rows = []
    for item, interval, group, _extra in SCHEDULE:
        last_km = float(last.get(item, max(0.0, mileage - interval * 0.5)))
        due_at = last_km + interval
        remaining = due_at - mileage
        used = min(max((mileage - last_km) / interval * 100, 0), 150)
        if remaining < 0:
            status = "Overdue"
        elif remaining <= 0.15 * interval:
            status = "Due soon"
        else:
            status = "OK"
        trigger = "Mileage" if status != "OK" else "—"
        if item in linked:
            rs = linked[item]
            worst = max(rs, key=lambda x: SEV_RANK.get(x["severity"], 2))
            codes = ", ".join(x["code"] for x in rs)
            if worst["severity"] in ("High", "Medium"):
                if status != "Overdue":
                    status = "Inspect now"
                    remaining = min(remaining, 0.0)
                    used = max(used, 100.0)
            elif status == "OK":
                status = "Monitor"
            trigger = f"Fault {codes}" + (" + mileage" if remaining < 0 and status == "Overdue" else "")
        due_date = date.today() + timedelta(days=max(0, int(remaining / per_day)))
        rows.append(dict(item=item, system=group, interval_km=interval, last_km=last_km, due_at_km=due_at,
                         remaining_km=remaining, life_used_pct=used, status=status, trigger=trigger,
                         est_due_date=due_date.isoformat()))
    return pd.DataFrame(rows)


def recommendations(vehicle: dict, dtcs: list[dict], findings: list[dict], maint: pd.DataFrame) -> list[dict]:
    recs: list[dict] = []
    # 1) fault codes, grouped by system
    groups: dict[str, list[dict]] = {}
    for r in dtcs:
        groups.setdefault(r["maintenance_group"], []).append(r)
    for g, rows in groups.items():
        worst = max(rows, key=lambda r: SEV_RANK.get(r["severity"], 2))
        codes = ", ".join(r["code"] for r in rows)
        recs.append(dict(priority=SEV_TO_PRIORITY.get(worst["severity"], "High"), source="Fault codes",
                         system=g, title=f"Inspect {g.lower()} ({codes})",
                         detail=worst["description"], action=worst["first_check"]))
    # 2) AI insights (code correlations) and live-data findings; per-group DTC findings are already covered above
    for f in findings:
        if f.get("from_dtc") and not f.get("insight"):
            continue
        recs.append(dict(priority=FIND_TO_PRIORITY.get(f["level"], "Low"), source="AI analysis",
                         system=f["kind"].title(), title=f["title"], detail=f["evidence"], action=f["action"]))
    # 3) service schedule
    for _, r in maint.iterrows():
        if r["status"] == "Overdue":
            recs.append(dict(priority="High", source="Service schedule", system=r["system"],
                             title=f"{r['item']} overdue" + (f" by {abs(r['remaining_km']):,.0f} km" if r["remaining_km"] < 0 else ""),
                             detail=f"Trigger: {r['trigger']}. Interval {r['interval_km']:,.0f} km; last done at {r['last_km']:,.0f} km.",
                             action=f"Service as soon as possible: {r['item']}."))
        elif r["status"] == "Inspect now":
            recs.append(dict(priority="Medium", source="Service schedule", system=r["system"],
                             title=f"{r['item']}: inspect now",
                             detail=f"Triggered by {r['trigger']}.",
                             action=f"Check / service now: {r['item']}."))
        elif r["status"] == "Monitor":
            recs.append(dict(priority="Low", source="Service schedule", system=r["system"],
                             title=f"{r['item']}: monitor",
                             detail=f"Minor fault logged ({r['trigger']}).",
                             action=f"Re-check at the next service: {r['item']}."))
        elif r["status"] == "Due soon":
            recs.append(dict(priority="Low", source="Service schedule", system=r["system"],
                             title=f"{r['item']} due in {r['remaining_km']:,.0f} km",
                             detail=f"Estimated {r['est_due_date']} at current usage.",
                             action=f"Schedule at the next visit: {r['item']}."))
    recs.sort(key=lambda x: PRIORITY_ORDER[x["priority"]])
    return recs


def system_risk(dtcs: list[dict], findings: list[dict], maint: pd.DataFrame) -> pd.DataFrame:
    """0-100 risk index per vehicle system from fault severity, live findings and mileage-based service state."""
    risk: dict[str, float] = {}
    for r in dtcs:
        risk[r["maintenance_group"]] = risk.get(r["maintenance_group"], 0) + r["health_deduction"] * 2
    for _, r in maint.iterrows():
        if r["status"] == "Overdue":
            risk[r["system"]] = risk.get(r["system"], 0) + 25
        elif r["status"] == "Due soon":
            risk[r["system"]] = risk.get(r["system"], 0) + 10
    from .ai import KIND_HINTS
    for f in findings:
        if f.get("from_dtc"):
            continue
        for g in KIND_HINTS.get(f["kind"], {}).get("groups", []):
            risk[g] = risk.get(g, 0) + {"Critical": 40, "Warning": 20, "Info": 5}.get(f["level"], 5)
    df = pd.DataFrame([dict(system=k, risk=min(v, 100)) for k, v in risk.items()])
    return df.sort_values("risk", ascending=False) if not df.empty else df
