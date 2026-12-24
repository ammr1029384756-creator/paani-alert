"""Modern, clean aquatic/civic-intelligence UI theme for PAANI ALERT."""
from __future__ import annotations

import streamlit as st


def inject_theme() -> None:
    st.markdown(
        """
        <style>
        .main .block-container {
            padding-top: 1.2rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }
        .paani-hero {
            background: linear-gradient(125deg, #0b3c5d 0%, #0e6ba8 55%, #00a896 100%);
            color: #ffffff;
            padding: 1.25rem 1.6rem;
            border-radius: 14px;
            margin-bottom: 1.0rem;
            box-shadow: 0 6px 20px rgba(11, 60, 93, 0.18);
        }
        .paani-hero h1 {
            margin: 0;
            font-size: 1.85rem;
            font-weight: 800;
            letter-spacing: 0.3px;
            color: #ffffff;
        }
        .paani-hero p {
            margin: 0.3rem 0 0 0;
            font-size: 0.96rem;
            opacity: 0.94;
            color: #eaf7ff;
        }
        .paani-kpi {
            background: #ffffff;
            border: 1px solid #d9e6f2;
            border-left: 5px solid #0e6ba8;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            box-shadow: 0 2px 8px rgba(11, 60, 93, 0.06);
            margin-bottom: 0.5rem;
        }
        .paani-kpi.alert { border-left-color: #d62828; }
        .paani-kpi.ok { border-left-color: #2a9d8f; }
        .paani-kpi.warn { border-left-color: #f4a261; }
        .paani-kpi .lbl {
            font-size: 0.78rem;
            color: #52677a;
            text-transform: uppercase;
            letter-spacing: 0.4px;
            font-weight: 600;
        }
        .paani-kpi .val {
            font-size: 1.55rem;
            font-weight: 800;
            color: #0b3c5d;
            margin-top: 0.15rem;
        }
        .paani-badge {
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.3px;
            margin-right: 4px;
        }
        .badge-green { background: #d8f3dc; color: #1b4332; }
        .badge-yellow { background: #fff3cd; color: #7f5500; }
        .badge-red { background: #f8d7da; color: #842029; }
        .badge-blue { background: #cfe2ff; color: #084298; }
        .badge-orange { background: #ffe5d0; color: #9a3412; }
        .badge-purple { background: #e9d5ff; color: #581c87; }
        .badge-cyan { background: #cff4fc; color: #055160; }
        .badge-grey { background: #e9ecef; color: #343a40; }
        .paani-disclaimer {
            background: #f0f7fb;
            border: 1px solid #b6d4e6;
            border-radius: 8px;
            padding: 0.55rem 0.9rem;
            font-size: 0.82rem;
            color: #204a63;
            margin-bottom: 0.8rem;
        }
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0b2d45 0%, #10405e 100%);
        }
        section[data-testid="stSidebar"] * {
            color: #f0f7fb !important;
        }
        section[data-testid="stSidebar"] input,
        section[data-testid="stSidebar"] textarea,
        section[data-testid="stSidebar"] select {
            color: #111827 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero(title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="paani-hero"><h1>💧 {title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str | int, tone: str = "") -> None:
    cls = f"paani-kpi {tone}".strip()
    st.markdown(
        f'<div class="{cls}"><div class="lbl">{label}</div><div class="val">{value}</div></div>',
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    s = (status or "").upper()
    if s in {"RESIDENT CONFIRMED", "DELIVERED", "RESOLVED", "COMPLETED"}:
        cls = "badge-green"
    elif s in {"DISPUTED", "REJECTED", "CANCELLED", "CRITICAL", "FLAGGED SUSPICIOUS", "NEEDS URGENT ATTENTION"}:
        cls = "badge-red"
    elif s in {"PENDING VERIFICATION", "AUTHORITY REPORTED", "PARTIALLY CONFIRMED", "UNDER REVIEW", "REQUESTED", "PENDING"}:
        cls = "badge-yellow"
    elif s in {"SCHEDULED", "ACCEPTED", "DISPATCHED"}:
        cls = "badge-blue"
    elif s in {"IN PROGRESS", "OPEN", "SHORTAGE REPORTED"}:
        cls = "badge-orange"
    else:
        cls = "badge-grey"
    return f'<span class="paani-badge {cls}">{status}</span>'
