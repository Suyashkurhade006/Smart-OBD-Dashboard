import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import ai, dtc, health, history, maintenance, simulate, state, theme
from core.boot import boot, status_chip
from core.theme import C, SEV_COLOR

boot()
ss = st.session_state
theme.header("Analytics", "Fault distribution, severity, parameter trends and health-score changes — driven by the active DTC codes",
             status_chip())

codes = tuple(ss.dtcs)
rows = dtc.enrich(list(codes))
if codes:
    st.caption("Active codes: " + ", ".join(codes))
else:
    st.info("No DTC codes are active — charts show a healthy baseline. Add codes on the **Home** page.")

scans = history.list_scans()
tab1, tab2, tab3, tab4 = st.tabs(["Fault distribution", "Parameter trends", "Health score", "Code knowledge base"])

# ------------------------------------------------------------------ 1. fault distribution & severity
with tab1:
    scope = st.radio("Scope", ["Active DTC codes", "All saved scans"], horizontal=True, key="an_scope")
    data: list[dict] = []
    if scope == "Active DTC codes":
        data = rows
    else:
        for sid in scans["id"].tolist() if not scans.empty else []:
            sc = history.get_scan(sid)
            if sc:
                data += sc["dtcs"]
    if not data:
        st.info("No fault data for this scope. Add DTC codes on Home, or run a scan / load demo history on Reports & History.")
    else:
        f = pd.DataFrame(data)
        m = st.columns(4)
        m[0].markdown(theme.kpi("Faults", len(f)), unsafe_allow_html=True)
        m[1].markdown(theme.kpi("High severity", int((f["severity"] == "High").sum()), color=C["red"]), unsafe_allow_html=True)
        m[2].markdown(theme.kpi("Medium", int((f["severity"] == "Medium").sum()), color=C["amber"]), unsafe_allow_html=True)
        m[3].markdown(theme.kpi("Low", int((f["severity"] == "Low").sum()), color=C["green"]), unsafe_allow_html=True)
        st.write("")
        c1, c2 = st.columns(2)
        with c1:
            sev = f["severity"].value_counts().reindex(["High", "Medium", "Low"]).dropna()
            fig = go.Figure(go.Pie(labels=sev.index, values=sev.values, hole=0.6,
                                   marker=dict(colors=[SEV_COLOR[s] for s in sev.index]), textinfo="label+value"))
            theme.style_fig(fig, 320, "Severity levels")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_sev")
        with c2:
            sysd = f["category_name"].value_counts()
            fig = go.Figure(go.Bar(x=sysd.index, y=sysd.values, marker_color=C["blue"], text=sysd.values, textposition="outside"))
            theme.style_fig(fig, 320, "Faults by vehicle system")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_sys")
        c3, c4 = st.columns(2)
        with c3:
            g = f["maintenance_group"].value_counts().head(10)
            fig = go.Figure(go.Bar(y=g.index, x=g.values, orientation="h", marker_color=C["cyan"]))
            fig.update_yaxes(autorange="reversed")
            theme.style_fig(fig, 320, "Faults by maintenance group")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_grp")
        with c4:
            ft = f["fault_type"].value_counts()
            fig = go.Figure(go.Pie(labels=ft.index, values=ft.values, hole=0.55))
            theme.style_fig(fig, 320, "Fault types")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_ft")
        if scope == "Active DTC codes":
            imp = f.sort_values("health_deduction", ascending=False)
            fig = go.Figure(go.Bar(x=imp["code"], y=imp["health_deduction"], marker_color=[SEV_COLOR[s] for s in imp["severity"]],
                                   text=imp["health_deduction"], textposition="outside"))
            theme.style_fig(fig, 280, "Health-score deduction per code (points)")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_imp")
        else:
            top = f["code"].value_counts().head(8)
            st.markdown("**Most frequent codes**")
            st.dataframe(top.rename_axis("Code").reset_index(name="Occurrences"), hide_index=True, width="stretch")

# ------------------------------------------------------------------ 2. parameter trends (simulated from codes)
with tab2:
    df, effects = simulate.simulate_params(codes)
    st.caption("Simulated sensor data generated from the active DTC codes (a healthy drive cycle with each fault's effect applied).")
    if effects:
        with st.expander(f"Fault effects applied ({len(effects)})", expanded=True):
            for e in effects:
                st.markdown(f"- {e}")
    opts = list(ai.LABELS)
    default = ["rpm", "coolant", "voltage"]
    pick = st.multiselect("Parameters", opts, default=default, format_func=lambda p: ai.LABELS[p], key="an_params")
    smooth = st.slider("Smoothing (rolling mean, samples)", 1, 30, 5, key="an_smooth")
    norm = st.checkbox("Normalise to 0–100 % of each parameter's range (to compare trends)", value=len(pick) > 2)
    fig = go.Figure()
    for p in pick:
        y = pd.to_numeric(df[p], errors="coerce").rolling(smooth, min_periods=1).mean()
        if norm:
            rng = (y.max() - y.min()) or 1
            y = (y - y.min()) / rng * 100
        fig.add_trace(go.Scatter(x=df["t"], y=y, name=f"{ai.LABELS[p]} ({ai.UNITS[p]})", mode="lines"))
    theme.style_fig(fig, 380, "Parameter trends")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_trend")
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure(go.Scatter(x=df["throttle"], y=df["rpm"], mode="markers",
                                   marker=dict(color=df["load"], colorscale="Turbo", size=6, showscale=True,
                                               colorbar=dict(title="Load %", thickness=10)), name="samples"))
        theme.style_fig(fig, 320, "RPM vs throttle (colour = engine load)")
        fig.update_xaxes(title="Throttle %")
        fig.update_yaxes(title="RPM")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_sc")
    with c2:
        p = st.selectbox("Distribution of", opts, format_func=lambda x: ai.LABELS[x], key="an_dist")
        fig = go.Figure(go.Histogram(x=df[p], nbinsx=30, marker_color=C["violet"]))
        theme.style_fig(fig, 290, f"{ai.LABELS[p]} distribution")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_hist")

# ------------------------------------------------------------------ 3. health score & changes
with tab3:
    cur = state.assess()["health"]
    base_maint = maintenance.evaluate(ss.vehicle, [])
    base = health.compute(ss.vehicle, [], [], base_maint)["overall"]

    # waterfall: score impact of each code, added one at a time
    steps, prev = [], base
    for i in range(len(rows)):
        sc = health.compute(ss.vehicle, rows[: i + 1], [], maintenance.evaluate(ss.vehicle, rows[: i + 1]))["overall"]
        steps.append((rows[i]["code"], sc - prev))
        prev = sc
    last_saved = None if scans.empty else float(scans.sort_values("ts").iloc[-1]["health"])
    m = st.columns(4)
    m[0].markdown(theme.kpi("Current score", f"{cur['overall']:.0f}", sub=cur["label"], color=cur["color"]), unsafe_allow_html=True)
    m[1].markdown(theme.kpi("No-fault baseline", f"{base:.0f}"), unsafe_allow_html=True)
    d0 = cur["overall"] - base
    m[2].markdown(theme.kpi("Change vs baseline", f"{d0:+.0f}", color=C["green"] if d0 >= 0 else C["red"],
                            sub=f"{len(rows)} active code(s)"), unsafe_allow_html=True)
    if last_saved is not None:
        d1 = cur["overall"] - last_saved
        m[3].markdown(theme.kpi("Change vs last saved scan", f"{d1:+.0f}", color=C["green"] if d1 >= 0 else C["red"]),
                      unsafe_allow_html=True)
    else:
        m[3].markdown(theme.kpi("Saved scans", 0, sub="run a scan on Home"), unsafe_allow_html=True)
    st.write("")

    fig = go.Figure(go.Waterfall(
        x=["No-fault baseline"] + [c for c, _ in steps] + ["Current score"],
        y=[base] + [d for _, d in steps] + [0],
        measure=["absolute"] + ["relative"] * len(steps) + ["total"],
        text=[f"{base:.0f}"] + [f"{d:+.1f}" for _, d in steps] + [f"{cur['overall']:.0f}"], textposition="outside",
        decreasing=dict(marker=dict(color=C["red"])), increasing=dict(marker=dict(color=C["green"])),
        totals=dict(marker=dict(color=C["blue"])), connector=dict(line=dict(color="#324066"))))
    theme.style_fig(fig, 340, "How each active code changes the health score")
    fig.update_yaxes(range=[max(0, min(cur["overall"], base) - 25), 105])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_wf")

    fig = go.Figure()
    if not scans.empty:
        s = scans.sort_values("ts")
        fig.add_trace(go.Scatter(x=s["ts"], y=s["health"], name="Saved scans", mode="lines+markers",
                                 line=dict(color=C["green"], width=3), marker=dict(size=9)))
        for col, name, colr in (("issues", "Issues", C["red"]), ("maintenance", "Maintenance", C["blue"]),
                                ("age_miles", "Age / Miles", C["violet"])):
            fig.add_trace(go.Scatter(x=s["ts"], y=s[col], name=name, mode="lines", line=dict(color=colr, width=1.5, dash="dot")))
    now = pd.Timestamp.now()
    fig.add_trace(go.Scatter(x=[now], y=[cur["overall"]], name="Current (unsaved)", mode="markers",
                             marker=dict(size=15, color=cur["color"], symbol="star", line=dict(color="#fff", width=1))))
    theme.style_fig(fig, 340, "Health score over time")
    fig.update_yaxes(range=[0, 105])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_health")
    if scans.empty:
        st.caption("Run a scan on Home or load demo history (Reports & History) to build a score history.")
    else:
        fig = go.Figure(go.Bar(x=scans.sort_values("ts")["ts"], y=scans.sort_values("ts")["dtc_count"], marker_color=C["amber"]))
        theme.style_fig(fig, 240, "Fault count per saved scan")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_cnt")

# ------------------------------------------------------------------ 4. knowledge base
with tab4:
    kb = dtc.load_dtc()
    if rows:
        st.markdown("#### Active codes in the knowledge base")
        t = pd.DataFrame(rows)[["code", "description", "severity", "fault_type", "maintenance_group", "related_live_pid", "first_check"]]
        t.columns = ["Code", "Description", "Severity", "Fault type", "System group", "Related live PID", "Recommended first check"]
        st.dataframe(t, hide_index=True, width="stretch")
        active_groups = sorted({r["maintenance_group"] for r in rows})
        related = kb[kb["maintenance_group"].isin(active_groups) & ~kb["code"].isin(codes)]
        st.markdown(f"#### Other codes in the same system group(s): {', '.join(active_groups)}")
        sev_rank = related["severity"].map({"High": 0, "Medium": 1, "Low": 2})
        rel = related.assign(_r=sev_rank).sort_values(["_r", "code"]).head(60)
        st.dataframe(rel[["code", "description", "severity", "first_check"]].rename(
            columns={"code": "Code", "description": "Description", "severity": "Severity", "first_check": "First check"}),
            hide_index=True, width="stretch", height=300)
        st.caption(f"{len(related):,} related codes in the library — showing the 60 most severe.")
        show_all = st.checkbox("Show the whole code library in the treemap", value=False)
        tm_src = kb if show_all else kb[kb["maintenance_group"].isin(active_groups)]
    else:
        st.info("No active codes — showing the whole library. Add codes on Home to focus this view.")
        tm_src = kb
    st.caption(f"Reference dataset: {len(kb):,} generic OBD-II codes.")
    tm = tm_src.groupby(["category_name", "maintenance_group", "severity"]).size().reset_index(name="codes")
    fig = px.treemap(tm, path=["category_name", "maintenance_group", "severity"], values="codes", color="severity",
                     color_discrete_map={"High": C["red"], "Medium": C["amber"], "Low": C["green"], "(?)": "#1b2744"})
    theme.style_fig(fig, 480, "Code library by system, group and severity")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="an_tree")
