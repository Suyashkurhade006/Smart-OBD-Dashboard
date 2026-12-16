"""Overall vehicle health score (0-100) built from faults, maintenance state, and age / mileage."""
from __future__ import annotations

from datetime import date

import pandas as pd

from .theme import C

W_ISSUES, W_MAINT, W_AGE = 0.40, 0.30, 0.30


def label_for(score: float) -> tuple[str, str]:
    if score >= 85:
        return "Excellent", C["green"]
    if score >= 70:
        return "Good", C["green"]
    if score >= 50:
        return "Fair", C["amber"]
    return "Poor", C["red"]


def _issues(dtcs: list[dict], findings: list[dict]) -> float:
    ded = sum(r["health_deduction"] for r in dtcs)
    ded += sum({"Critical": 12, "Warning": 5}.get(f["level"], 0) for f in findings if not f.get("from_dtc"))
    return float(max(0, 100 - ded))


def _maint(maint: pd.DataFrame) -> float:
    if maint is None or maint.empty:
        return 100.0
    over = int((maint["status"] == "Overdue").sum())
    insp = int((maint["status"] == "Inspect now").sum())
    soon = int((maint["status"] == "Due soon").sum())
    return float(max(0, 100 - over * 12 - insp * 8 - soon * 4))


def _age(vehicle: dict) -> float:
    age = max(0, date.today().year - int(vehicle.get("year", date.today().year)))
    km = float(vehicle.get("mileage", 0))
    return float(max(0, 100 - min(20, age * 0.8) - min(40, km / 1000 * 0.1)))


def compute(vehicle: dict, dtcs: list[dict], findings: list[dict], maint: pd.DataFrame) -> dict:
    issues, mnt, age = _issues(dtcs, findings), _maint(maint), _age(vehicle)
    overall = W_ISSUES * issues + W_MAINT * mnt + W_AGE * age
    label, color = label_for(overall)
    best = W_ISSUES * 100 + W_MAINT * mnt + W_AGE * age
    return dict(overall=round(overall, 1), issues=round(issues, 1), maintenance=round(mnt, 1),
                age_miles=round(age, 1), label=label, color=color,
                potential_gain=round(best - overall, 1))


def score_color(v: float) -> str:
    return C["green"] if v >= 80 else C["amber"] if v >= 60 else C["red"]
