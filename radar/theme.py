"""Pip Pip Hooray look: ClickHouse black/yellow with the team's meerkat logo."""
import base64
from pathlib import Path

import streamlit as st

YELLOW = "#FAFF69"
STRIPES = ["#FFD800", "#FFAF00", "#FF8205", "#FA500F", "#E10500"]

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.png"


def logo_img(height: int = 120) -> str:
    data = base64.b64encode(LOGO_PATH.read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}" height="{height}" alt="Pip Pip Hooray meerkat logo"/>'


CSS = f"""
<style>
.block-container {{padding-top: 2.2rem;}}
.pph-header {{display:flex; align-items:center; gap:22px; margin-bottom:6px;}}
.pph-title {{font-family: ui-monospace, "SFMono-Regular", Menlo, monospace; font-weight:800;
  font-size: 2.6rem; letter-spacing: 0.04em; color:#F4F4F0; line-height:1;}}
.pph-title span {{color:{YELLOW};}}
.pph-sub {{font-family: ui-monospace, Menlo, monospace; color:#A8A8A0; font-size:0.9rem; margin-top:8px;}}
.pph-stripes {{display:flex; height:6px; margin:10px 0 18px 0;}}
.pph-stripes div {{flex:1;}}
[data-testid="stVerticalBlockBorderWrapper"] {{border-color: rgba(250,255,105,0.35) !important;
  background: #121214; border-radius: 4px !important;}}
[data-testid="stMetricValue"] {{color:{YELLOW}; font-family: ui-monospace, Menlo, monospace;}}
[data-testid="stMetricLabel"] p {{color:#A8A8A0; text-transform: uppercase; letter-spacing:0.06em; font-size:0.75rem;}}
.stTabs [data-baseweb="tab"] p {{font-family: ui-monospace, Menlo, monospace; font-size:0.95rem;}}
.stTabs [aria-selected="true"] p {{color:{YELLOW};}}
.stTabs [data-baseweb="tab-highlight"] {{background-color:#FF7000;}}
code {{color:{YELLOW} !important; background:#1F1F22 !important;}}
.stButton button {{border-radius:2px; border:1px solid #FF7000; font-family: ui-monospace, Menlo, monospace;}}
.stButton button:hover {{background:#FF7000; color:#0B0B0B;}}
section[data-testid="stSidebar"] {{background:#111113; border-right:1px solid rgba(250,255,105,0.2);}}
</style>
"""


def apply_theme(subtitle: str):
    stripes = "".join(f'<div style="background:{c}"></div>' for c in STRIPES + [YELLOW])
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="pph-header">{logo_img()}<div><div class="pph-title">Pip Pip <span>Hooray</span></div>'
        f'<div class="pph-sub">{subtitle}</div></div></div><div class="pph-stripes">{stripes}</div>',
        unsafe_allow_html=True)
