"""DTC-driven parameter simulation: turns a set of active fault codes into plausible OBD sensor data.

A healthy drive cycle (SimSource) is generated first, then each fault's system group distorts the
signals it would affect on a real car (e.g. cooling faults raise coolant temperature).
"""
from __future__ import annotations

import zlib

import numpy as np
import pandas as pd
import streamlit as st

from . import dtc, sources


def _effects(df: pd.DataFrame, r: dict, rng: np.random.Generator, notes: list[str]) -> None:
    n = len(df)
    t = np.arange(n)
    g, sev, desc = r["maintenance_group"], r["severity"], r["description"].lower()
    run = df["rpm"] > 600
    idle = df["speed"] <= 1

    if g == "Engine cooling & thermal":
        if "thermostat" in desc or sev == "Low":
            df["coolant"] = np.minimum(df["coolant"], 72 + rng.normal(0, 0.6, n))
            notes.append(f"{r['code']}: coolant never reaches operating temperature")
        else:
            extra = 24 if sev == "High" else 12
            df["coolant"] = df["coolant"] + np.clip((t - 0.25 * n) / (0.5 * n), 0, 1) * extra
            notes.append(f"{r['code']}: coolant temperature climbs +{extra} °C")
    elif g == "Charging & electrical":
        if "high" in desc:
            df.loc[run, "voltage"] = 15.4 + rng.normal(0, 0.12, int(run.sum()))
            notes.append(f"{r['code']}: charging over-voltage (≈15.4 V)")
        else:
            v = 12.2 + 0.3 * np.sin(t / 6) + rng.normal(0, 0.12, n)
            df.loc[run, "voltage"] = v[run.to_numpy()]
            notes.append(f"{r['code']}: battery not charging (≈12.2 V while running)")
    elif g == "Ignition & misfire":
        sd = 200 if sev == "High" else 110
        noise = rng.normal(0, sd, n)
        df["rpm"] = df["rpm"] + np.where(idle, noise, noise * 0.35)
        dips = rng.random(n) < (0.12 if sev == "High" else 0.05)
        df.loc[dips, "rpm"] -= 330
        df["load"] = df["load"] + rng.normal(0, 5, n)
        notes.append(f"{r['code']}: unstable idle and RPM dips (misfire)")
    elif g == "Air intake & fuel metering":
        m = (df["throttle"] < 8) & (rng.random(n) < 0.45)
        df.loc[m, "load"] = 72 + rng.uniform(0, 14, int(m.sum()))
        notes.append(f"{r['code']}: engine load high with throttle closed (airflow/MAF issue)")
    elif g == "Throttle-by-wire & pedal":
        df["throttle"] = 2.0 + rng.normal(0, 0.05, n)
        notes.append(f"{r['code']}: throttle position signal stuck")
    elif g == "Fuel delivery & injection":
        d = (df["speed"] > 5) & (rng.random(n) < 0.12)
        df.loc[d, "rpm"] -= rng.uniform(250, 500, int(d.sum()))
        df["load"] = df["load"] + rng.normal(0, 4, n)
        notes.append(f"{r['code']}: hesitation / RPM dips under load")
    elif g == "Crank/cam & knock sensors":
        df.loc[rng.random(n) < 0.04, "rpm"] = np.nan
        notes.append(f"{r['code']}: RPM signal dropouts")
    elif g == "Transmission":
        m = df["speed"] > 20
        df.loc[m, "rpm"] = df.loc[m, "rpm"] * 1.35
        notes.append(f"{r['code']}: RPM too high for road speed (slip)")
    elif g == "Idle, speed & oil pressure":
        df["rpm"] = df["rpm"] + np.where(idle, 300 * np.sin(t / 3), 0)
        notes.append(f"{r['code']}: idle speed hunting")
    elif g in ("Oxygen sensors", "Emission control"):
        df["load"] = df["load"] + 6
        notes.append(f"{r['code']}: slightly richer/higher load from emission-system fault")
    elif g == "Turbo & diesel systems":
        m = df["throttle"] > 30
        df.loc[m, "load"] = df.loc[m, "load"] + 15
        notes.append(f"{r['code']}: abnormal load under boost")
    elif g in ("Lost communication", "Network & module communication", "CAN bus", "Invalid data", "ECU / computer"):
        for col in ("rpm", "speed", "coolant", "voltage"):
            df.loc[rng.random(n) < 0.2, col] = np.nan
        notes.append(f"{r['code']}: missing sensor data (communication loss)")
    elif g in ("ABS / wheel speed", "Brake system", "Steering & stability"):
        sp = rng.random(n) < 0.08
        df.loc[sp, "speed"] = df.loc[sp, "speed"] + rng.choice([-9, 9], int(sp.sum()))
        notes.append(f"{r['code']}: wheel-speed signal spikes")


@st.cache_data(show_spinner=False)
def simulate_params(codes: tuple, n: int = 240) -> tuple[pd.DataFrame, list[str]]:
    """Return (dataframe of simulated parameters, list of human-readable effects) for the active codes."""
    seed = zlib.crc32(",".join(sorted(codes)).encode()) if codes else 11
    src = sources.SimSource("Healthy", seed=seed)
    df = pd.DataFrame([src.read() for _ in range(n)])
    rng = np.random.default_rng(seed + 1)
    notes: list[str] = []
    for r in dtc.enrich(list(codes)):
        _effects(df, r, rng, notes)
    df["rpm"] = df["rpm"].clip(lower=0)
    df["speed"] = df["speed"].clip(lower=0)
    df["load"] = df["load"].clip(0, 100)
    df["throttle"] = df["throttle"].clip(0, 100)
    return df, notes
