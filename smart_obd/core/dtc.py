"""DTC knowledge base: loading, searching and enriching fault codes."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parent.parent / "data" / "generic_obd_codes_enriched_13cols.csv"
SEV_RANK = {"Low": 1, "Medium": 2, "High": 3}
CAT_NAMES = {"P": "Powertrain", "B": "Body", "C": "Chassis", "U": "Network"}


@st.cache_resource(show_spinner=False)
def load_dtc() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    df["code"] = df["code"].astype(str).str.upper().str.strip()
    df["related_live_pid"] = df["related_live_pid"].fillna("—")
    return df


@st.cache_resource(show_spinner=False)
def _index() -> dict:
    return {r["code"]: r for r in load_dtc().to_dict("records")}


def lookup(code: str) -> dict | None:
    return _index().get(str(code).upper().strip())


CODE_RE = re.compile(r"^[PBCU][0-9A-F]{4}$")
CAT_GROUP = {"P": "Engine & powertrain general", "B": "Body & interior general",
             "C": "Chassis & suspension general", "U": "Network & module communication"}

# quick-start simulations for the Home page
PRESETS = {
    "Healthy (no codes)": [],
    "Engine overheating": ["P0217", "P0480"],
    "Charging system failure": ["P0562", "P0620"],
    "Random misfire + catalyst": ["P0300", "P0301", "P0420"],
    "Lean condition": ["P0171", "P0101"],
    "Throttle / airflow fault": ["P0121", "P0101"],
    "Communication & ABS faults": ["U0100", "C0035"],
    "SRS airbag fault": ["B0001"],
    "Multiple critical faults": ["P0217", "P0300", "P0335", "U0100", "B0001"],
}


def normalise(values) -> tuple[list[str], list[str]]:
    """Split typed/selected entries into (valid codes, rejected tokens). Accepts 'p0301, P0420 u0100'."""
    ok: list[str] = []
    bad: list[str] = []
    for v in values or []:
        for tok in re.split(r"[\s,;]+", str(v).split("·")[0].strip().upper()):
            if not tok:
                continue
            if CODE_RE.match(tok):
                if tok not in ok:
                    ok.append(tok)
            else:
                bad.append(tok)
    return ok, bad


@st.cache_resource(show_spinner=False)
def option_labels() -> dict:
    df = load_dtc()
    return {c: f"{c} · {d[:42]}" for c, d in zip(df["code"], df["description"])}


def enrich(codes: list[str]) -> list[dict]:
    """Return a full record for each code (fallback record if not in the database)."""
    out = []
    for c in codes:
        c = str(c).upper().strip()
        row = lookup(c)
        if row:
            d = dict(row)
            d["in_db"] = True
            out.append(d)
        else:
            first = c[:1] if c and c[:1] in CAT_NAMES else "P"
            out.append(dict(
                code=c, category=first, category_name=CAT_NAMES.get(first, "Unknown"),
                sae_range=c[:2] + "xxx", maintenance_group=CAT_GROUP.get(first, "Engine & powertrain general"),
                description="Custom / manufacturer-specific code (not in the generic database)",
                fault_type="Other", severity="Medium", alert_level="Warning", health_deduction=15,
                related_live_pid="—", readable_on_real_car="Yes - OBD-II Mode 03/07/0A via ELM327",
                first_check="Read freeze-frame data and consult the manufacturer service manual", in_db=False))
    return out


def search(df: pd.DataFrame, query: str, categories=None, severities=None, groups=None) -> pd.DataFrame:
    """Prefix search (P, P0, P03, exact P0301) with keyword fallback on the description."""
    q = (query or "").strip()
    res = df
    if q:
        qu = q.upper()
        mask = None
        if re.fullmatch(r"[PBCU][0-9A-F]{0,4}", qu):
            mask = df["code"].str.startswith(qu)
            if not mask.any():
                mask = None
        if mask is None:
            mask = (df["description"].str.contains(q, case=False, regex=False)
                    | df["maintenance_group"].str.contains(q, case=False, regex=False))
        res = df[mask]
    if categories:
        res = res[res["category_name"].isin(categories)]
    if severities:
        res = res[res["severity"].isin(severities)]
    if groups:
        res = res[res["maintenance_group"].isin(groups)]
    return res


def suggest_for(groups: list[str] | None = None, keywords: list[str] | None = None, n: int = 6) -> pd.DataFrame:
    """Candidate DTCs related to an AI finding (matched on system group / keywords)."""
    df = load_dtc()
    mask = pd.Series(False, index=df.index)
    if groups:
        mask |= df["maintenance_group"].isin(groups)
    for k in keywords or []:
        mask |= df["description"].str.contains(k, case=False, regex=False)
    res = df[mask & (df["category"] == "P") & (df["sae_range"] == "P0xxx")].copy()
    res["_r"] = res["severity"].map(SEV_RANK)
    return res.sort_values(["_r", "code"], ascending=[False, True]).head(n).drop(columns="_r")
