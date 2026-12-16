"""AI analysis: multivariate anomaly detection (Isolation Forest) + engineering rules that classify faults."""
from __future__ import annotations

import numpy as np
import pandas as pd

PARAMS = ["rpm", "speed", "coolant", "load", "throttle", "voltage"]
LABELS = {"rpm": "RPM", "speed": "Speed", "coolant": "Coolant temp", "load": "Engine load",
          "throttle": "Throttle", "voltage": "Battery voltage", "intake": "Intake temp", "fuel": "Fuel level"}
UNITS = {"rpm": "rpm", "speed": "km/h", "coolant": "°C", "load": "%", "throttle": "%",
         "voltage": "V", "intake": "°C", "fuel": "%"}

# finding kind -> DTC database lookup hints
KIND_HINTS = {
    "overheat": dict(groups=["Engine cooling & thermal"], keywords=["Over Temperature"]),
    "thermostat": dict(groups=["Engine cooling & thermal"], keywords=["Thermostat"]),
    "charging": dict(groups=["Charging & electrical"], keywords=["System Voltage"]),
    "overcharge": dict(groups=["Charging & electrical"], keywords=["System Voltage High"]),
    "misfire": dict(groups=["Ignition & misfire"], keywords=["Misfire"]),
    "airflow": dict(groups=["Air intake & fuel metering"], keywords=["Mass or Volume Air Flow", "Manifold"]),
    "throttle": dict(groups=["Throttle-by-wire & pedal"], keywords=["Throttle/Pedal Position"]),
    "load": dict(groups=["Engine & powertrain general"], keywords=[]),
    "comms": dict(groups=["Lost communication"], keywords=[]),
    "transmission": dict(groups=["Transmission"], keywords=["Clutch", "Torque Converter"]),
    "sensor": dict(groups=["Invalid data"], keywords=[]),
}


def _finding(kind, title, level, conf, evidence, action) -> dict:
    return dict(kind=kind, title=title, level=level, confidence=round(float(min(max(conf, 0.05), 0.99)), 2),
                evidence=evidence, action=action)


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for p in list(LABELS):
        if p not in d:
            d[p] = np.nan
        d[p] = pd.to_numeric(d[p], errors="coerce")
    return d


def analyze(df: pd.DataFrame | None) -> dict:
    """Return dict(ok, findings, summary, frame). `frame` has anomaly score/flag + robust z columns."""
    empty = dict(ok=False, findings=[], frame=None,
                 summary=dict(status="Insufficient data", samples=0, outlier_pct=0.0, confidence=0.0,
                              stats={}, method="-"))
    if df is None or len(df) < 20:
        empty["summary"]["samples"] = 0 if df is None else int(len(df))
        return empty

    d = _clean(df)
    miss = d[PARAMS].isna().mean()
    X = d[PARAMS].astype(float).interpolate(limit_direction="both").fillna(0.0)

    # ---- robust per-parameter z-scores ----
    med = X.median()
    mad = (X - med).abs().median().replace(0, np.nan)
    z = (0.6745 * (X - med) / mad).fillna(0.0).clip(-12, 12)

    # ---- multivariate Isolation Forest ----
    feat = X.copy()
    feat["rpm_d"] = X["rpm"].diff().fillna(0)
    feat["load_d"] = X["load"].diff().fillna(0)
    method = "Isolation Forest"
    try:
        from sklearn.ensemble import IsolationForest
        iso = IsolationForest(n_estimators=150, contamination=0.04, random_state=0).fit(feat)
        raw = -iso.score_samples(feat)
        flag = iso.predict(feat) == -1
    except Exception:  # sklearn missing -> robust-z fallback
        method = "Robust z-score"
        raw = z.abs().mean(axis=1).to_numpy()
        flag = raw > np.percentile(raw, 96)
    lo, hi = float(np.min(raw)), float(np.max(raw))
    score = (raw - lo) / (hi - lo + 1e-9) * 100.0

    frame = d[["t"]].copy() if "t" in d else pd.DataFrame(index=d.index)
    frame = pd.concat([frame, X.add_prefix("")], axis=1)
    frame["anomaly_score"] = score
    frame["anomaly"] = flag
    zf = z.add_prefix("z_")
    frame = pd.concat([frame, zf], axis=1)

    # ---- rule-based classification on the most recent window ----
    w = X.tail(90)
    findings: list[dict] = []

    cmax = float(w["coolant"].max())
    if cmax >= 105:
        findings.append(_finding("overheat", "Engine overheating", "Critical", 0.8 + (cmax - 105) / 60,
                                 f"Coolant reached {cmax:.0f} °C (limit ≈ 105 °C).",
                                 "Stop driving when safe, let the engine cool, check coolant level, fan operation, thermostat and radiator flow."))
    elif cmax >= 98:
        findings.append(_finding("overheat", "Coolant temperature running high", "Warning", 0.65,
                                 f"Coolant peaked at {cmax:.0f} °C.",
                                 "Inspect coolant level, radiator fan and thermostat soon."))
    if len(X) >= 300 and float(X["coolant"].max()) < 75:
        findings.append(_finding("thermostat", "Engine not reaching operating temperature", "Warning", 0.6,
                                 f"Coolant never exceeded {X['coolant'].max():.0f} °C over {len(X)} samples.",
                                 "Thermostat may be stuck open; check coolant temperature sensor."))

    run = w[w["rpm"] > 600]
    if len(run) >= 10:
        vm, vs = float(run["voltage"].mean()), float(run["voltage"].std())
        if vm > 15.0:
            findings.append(_finding("overcharge", "Over-voltage in charging system", "Critical", 0.85,
                                     f"Mean system voltage {vm:.1f} V while running.",
                                     "Test alternator regulator; over-voltage can damage ECUs and the battery."))
        elif vm < 12.6:
            findings.append(_finding("charging", "Charging system failure (running on battery)", "Critical",
                                     0.85 + (12.6 - vm) / 5,
                                     f"Mean voltage {vm:.1f} V with engine running (expected 13.5–14.7 V); the alternator is not charging.",
                                     "Check alternator output, drive belt, battery terminals and battery condition."))
        elif vm < 13.2:
            findings.append(_finding("charging", "Low charging voltage", "Warning", 0.7,
                                     f"Mean voltage {vm:.1f} V with engine running.",
                                     "Load-test battery and alternator; inspect belt tension and grounds."))
        if vs > 0.5 and vm >= 12.6:
            findings.append(_finding("charging", "Unstable system voltage", "Warning", 0.6,
                                     f"Voltage std-dev {vs:.2f} V while running.",
                                     "Check alternator diodes/regulator and battery terminals."))

    long = X.tail(300)  # idle samples are sparse while driving, so look further back
    idle = long[(long["speed"] <= 1) & (long["rpm"] > 400) & (long["rpm"] < 1500)]
    if len(idle) >= 8:
        sd = float(idle["rpm"].std())
        if sd > 250:
            findings.append(_finding("misfire", "Severe rough idle — probable misfire", "Critical", 0.7 + (sd - 250) / 800,
                                     f"Idle RPM std-dev {sd:.0f} rpm (healthy < 60).",
                                     "Check spark plugs, ignition coils, injectors and compression; read misfire counters."))
        elif sd > 120:
            findings.append(_finding("misfire", "Unstable idle — possible misfire", "Warning", 0.6 + (sd - 120) / 600,
                                     f"Idle RPM std-dev {sd:.0f} rpm (healthy < 60).",
                                     "Inspect plugs/coils, look for vacuum leaks and dirty throttle body."))

    mm = w[(w["throttle"] < 8) & (w["load"] > 70)]
    if len(mm) >= 5:
        findings.append(_finding("airflow", "Load high while throttle is closed", "Warning", 0.6 + len(mm) / 200,
                                 f"{len(mm)} samples with throttle < 8 % but engine load > 70 %.",
                                 "Possible MAF/MAP sensor error, vacuum leak or throttle position sensor fault."))
    if float(long["throttle"].std()) < 0.3 and float(long["rpm"].std()) > 150 and float(long["speed"].std()) > 5:
        findings.append(_finding("throttle", "Throttle position signal appears stuck", "Warning", 0.75,
                                 "Throttle reading barely changes while RPM varies widely.",
                                 "Inspect throttle body/pedal sensor connector, wiring and 5 V reference."))

    if float(w["load"].tail(30).mean()) > 85:
        findings.append(_finding("load", "Sustained very high engine load", "Info", 0.55,
                                 f"Mean load {w['load'].tail(30).mean():.0f} % over the last 30 samples.",
                                 "Normal under heavy towing/climbing; otherwise check air filter, exhaust restriction, drag."))

    hi_rpm = w[(w["rpm"] > 3500) & (w["speed"] < 10)]
    if len(hi_rpm) >= 8:
        findings.append(_finding("transmission", "High RPM with very low speed", "Info", 0.4,
                                 f"{len(hi_rpm)} samples above 3500 rpm below 10 km/h.",
                                 "Ignore if revving in neutral; otherwise check clutch / torque-converter slip."))

    if float(miss.max()) > 0.2:
        worst = LABELS[str(miss.idxmax())]
        findings.append(_finding("comms", "Missing sensor data", "Warning", 0.7,
                                 f"{worst}: {miss.max() * 100:.0f} % of samples missing.",
                                 "Check adapter connection, ignition state and whether the ECU supports this PID."))

    for p in ("voltage", "load"):
        if len(w) >= 30 and float(w[p].tail(30).std()) == 0.0:
            findings.append(_finding("sensor", f"{LABELS[p]} reading is flat-lined", "Warning", 0.5,
                                     f"No variation in {LABELS[p].lower()} over 30 samples.",
                                     "Sensor or data link may be frozen; reconnect adapter and retest."))

    outlier_pct = float(flag.mean() * 100)
    levels = {f["level"] for f in findings}
    if "Critical" in levels:
        status = "Critical"
    elif "Warning" in levels:
        status = "Attention"
    elif outlier_pct > 10:
        status = "Watch"
    else:
        status = "Normal"

    stats = {p: dict(min=float(d[p].min()), mean=float(d[p].mean()), max=float(d[p].max()))
             for p in LABELS if d[p].notna().any()}
    conf = float(min(1.0, len(d) / 120) * (1 - float(miss.mean())))
    return dict(ok=True, findings=findings, frame=frame,
                summary=dict(status=status, samples=int(len(d)), outlier_pct=round(outlier_pct, 1),
                             confidence=round(conf, 2), stats=stats, method=method))


def live_alerts(sample: dict | None) -> list[dict]:
    """Instant threshold alerts for the latest live sample."""
    if not sample:
        return []
    out = []

    def add(level, rule, value):
        out.append(dict(level=level, rule=rule, value=value))

    cool, volt, rpm, fuel = sample.get("coolant"), sample.get("voltage"), sample.get("rpm"), sample.get("fuel")
    if cool == cool and cool is not None:
        if cool >= 105:
            add("Critical", "Coolant temp very high", f"{cool:.0f} °C")
        elif cool >= 98:
            add("Warning", "Coolant temp high", f"{cool:.0f} °C")
    if volt == volt and volt is not None and rpm == rpm and rpm is not None:
        if rpm > 600 and volt < 12.0:
            add("Critical", "Battery voltage low (running)", f"{volt:.1f} V")
        elif rpm > 600 and volt < 13.0:
            add("Warning", "Charging voltage low", f"{volt:.1f} V")
        elif volt > 15.0:
            add("Critical", "Over-voltage", f"{volt:.1f} V")
    if rpm == rpm and rpm is not None and rpm > 6000:
        add("Warning", "RPM above 6000", f"{rpm:.0f} rpm")
    if fuel == fuel and fuel is not None and fuel < 15:
        add("Warning", "Fuel level low", f"{fuel:.0f} %")
    return out


# ----------------------------------------------------------------------------------------------
# DTC-driven inference (simulation mode): insights derived from the active fault codes
# ----------------------------------------------------------------------------------------------
GROUP_KIND = {
    "Engine cooling & thermal": "overheat", "Charging & electrical": "charging", "Ignition & misfire": "misfire",
    "Air intake & fuel metering": "airflow", "Throttle-by-wire & pedal": "throttle", "Transmission": "transmission",
    "Lost communication": "comms", "Network & module communication": "comms", "CAN bus": "comms",
    "Invalid data": "sensor",
}
_LEVEL = {"High": "Critical", "Medium": "Warning", "Low": "Info"}
_RANK = {"Low": 1, "Medium": 2, "High": 3}


def _ins(kind, title, level, conf, evidence, action, insight=False) -> dict:
    d = _finding(kind, title, level, conf, evidence, action)
    d["from_dtc"] = True
    d["insight"] = insight
    return d


def dtc_insights(rows: list[dict]) -> list[dict]:
    """One finding per affected system plus cross-code reasoning ('insights') for the active fault codes."""
    if not rows:
        return []
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["maintenance_group"], []).append(r)
    out: list[dict] = []
    for g, rs in sorted(groups.items(), key=lambda kv: -max(_RANK.get(r["severity"], 2) for r in kv[1])):
        worst = max(rs, key=lambda r: _RANK.get(r["severity"], 2))
        known = all(r.get("in_db", True) for r in rs)
        more = f" (+{len(rs) - 1} more)" if len(rs) > 1 else ""
        out.append(_ins(GROUP_KIND.get(g, "general"), f"{g}: {worst['description']}{more}",
                        _LEVEL.get(worst["severity"], "Warning"), (0.9 if known else 0.55) + 0.02 * min(len(rs), 3),
                        "Active code(s): " + ", ".join(r["code"] for r in rs) + f" · fault type: {worst['fault_type']}.",
                        worst["first_check"]))

    gset = set(groups)
    descs = " | ".join(r["description"].lower() for r in rows)
    crit = sum(1 for r in rows if r["alert_level"] == "Critical")
    codes_in = lambda grp: ", ".join(r["code"] for r in groups.get(grp, []))

    if "over temperature" in descs and "fan" in descs:
        out.append(_ins("overheat", "Overheating is probably caused by cooling-fan failure", "Critical", 0.82,
                        "Over-temperature code together with a fan-circuit code.",
                        "Check fan fuse/relay and fan motor first, then coolant level and thermostat; do not keep driving hot.", True))
    n_mis = len(groups.get("Ignition & misfire", []))
    if n_mis >= 2 or "random" in descs:
        out.append(_ins("misfire", "Multi-cylinder / random misfire pattern", "Critical", 0.8,
                        f"{n_mis} misfire code(s): {codes_in('Ignition & misfire')}.",
                        "Check coils, plugs, fuel pressure and vacuum leaks; avoid hard driving to protect the catalyst.", True))
    if n_mis and "Emission control" in gset:
        out.append(_ins("misfire", "Misfire is likely damaging the catalytic converter", "Critical", 0.75,
                        f"Misfire ({codes_in('Ignition & misfire')}) with emission code(s) {codes_in('Emission control')}.",
                        "Fix the misfire before replacing the catalyst; unburnt fuel overheats and destroys it.", True))
    if "Charging & electrical" in gset and gset & {"Lost communication", "Network & module communication", "CAN bus", "Invalid data"}:
        out.append(_ins("charging", "Low system voltage may be causing the communication faults", "Warning", 0.7,
                        "Charging-system and network/communication codes are active together.",
                        "Repair charging first (battery, alternator, grounds), clear codes and re-scan.", True))
    if "Air intake & fuel metering" in gset and ("lean" in descs or gset & {"Fuel delivery & injection", "Oxygen sensors"}):
        out.append(_ins("airflow", "Lean-mixture pattern (vacuum leak, MAF or fuel supply)", "Warning", 0.72,
                        "Air/fuel-metering fault together with lean, fuel or O2-sensor codes.",
                        "Smoke-test intake for leaks, inspect MAF sensor and check fuel pressure.", True))
    if gset & {"Airbag (SRS) deployment", "Crash / restraint sensors", "Seat belt"}:
        out.append(_ins("sensor", "Airbag / SRS fault: restraint system may not work", "Critical", 0.9,
                        "SRS-related code(s) active.", "Do not probe SRS circuits; have it inspected at a service centre.", True))
    if gset & {"ABS / wheel speed", "Brake system", "Steering & stability"}:
        worst = max((r for g in ("ABS / wheel speed", "Brake system", "Steering & stability") for r in groups.get(g, [])),
                    key=lambda r: _RANK.get(r["severity"], 2))
        out.append(_ins("sensor", "Braking / stability systems affected", _LEVEL.get(worst["severity"], "Warning"), 0.8,
                        "ABS, brake or stability code(s) active.", "Drive cautiously and have the brake/ABS system checked soon.", True))
    if crit >= 3:
        out.append(_ins("general", "Multiple critical faults detected", "Critical", 0.9,
                        f"{crit} critical-level codes are active at the same time.",
                        "Avoid driving; arrange a workshop visit or tow.", True))
    return out


def dtc_summary(rows: list[dict], insights: list[dict]) -> dict:
    crit = sum(1 for r in rows if r["alert_level"] == "Critical")
    crit_ins = sum(1 for f in insights if f["level"] == "Critical")
    status = "Critical" if (crit or crit_ins) else ("Attention" if rows else "Normal")
    known = all(r.get("in_db", True) for r in rows)
    return dict(status=status, samples=0, outlier_pct=0.0, confidence=1.0 if known else 0.6, stats={},
                method="DTC rule inference", codes=len(rows), insights=len(insights))


def param_stats(df: pd.DataFrame) -> dict:
    d = _clean(df)
    return {p: dict(min=float(d[p].min()), mean=float(d[p].mean()), max=float(d[p].max()))
            for p in LABELS if d[p].notna().any()}
