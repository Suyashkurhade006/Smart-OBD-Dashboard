"""Shared bootstrap executed at the top of the app and of every page."""
from __future__ import annotations

import streamlit as st

from . import state, theme


def boot() -> None:
    theme.apply_theme()
    state.init_state()


def status_chip() -> str:
    ss = st.session_state
    ok = ss.get("connected", False)
    color = theme.C["green"] if ok else theme.C["red"]
    text = ss.get("conn_msg", "Disconnected")
    return (f'<span class="pill" style="color:{color};border-color:{color}66;background:{color}1f">'
            f'<span class="dot" style="background:{color};margin-right:6px"></span>{text}</span>')
