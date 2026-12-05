"""Pip Pip Hooray look: ClickHouse black/yellow with a Mistral-orange pixel meerkat."""
import streamlit as st

YELLOW = "#FAFF69"
STRIPES = ["#FFD800", "#FFAF00", "#FF8205", "#FA500F", "#E10500"]

# Original pixel-art meerkat sentinel with radar waves.
# X fur, B belly, H paws, D eye mask, O eye, N nose, T tail, A radar.
MEERKAT = [
    "......XXXX..........",
    ".....XXXXXX.....A...",
    "....DXXXXXXX.....A.A",
    "....DXDDDXXXX....A.A",
    "....XXDODXXXXX...A.A",
    ".....XXDDXXXXXN..A.A",
    "......XXXXXX....A..A",
    ".......XXXX.......A.",
    "......XXXXXX........",
    ".....XXBBBBXX.......",
    ".....XXBBBHHH.......",
    ".....XXBBBBXH.......",
    ".....XXBBBBXX.......",
    "....XXXBBBBXXX......",
    "....XXXBBBBXXX......",
    "....XXXBBBBXXX......",
    ".....XXXBBXXX.......",
    ".....XXXXXXXX.......",
    ".....XX....XX.......",
    "T....XX....XX.......",
    "TT..XXX...XXX.......",
    ".TTTTTT.............",
]
PALETTE = {"X": "#FF8205", "T": "#E10500", "H": "#FFAF00", "D": "#3A1800",
           "O": YELLOW, "N": "#2A1200", "B": "#FFD800", "A": YELLOW}


def logo_svg(px: int = 4) -> str:
    cells = [
        f'<rect x="{x * px}" y="{y * px}" width="{px}" height="{px}" fill="{PALETTE[ch]}"/>'
        for y, line in enumerate(MEERKAT) for x, ch in enumerate(line) if ch in PALETTE
    ]
    w, h = len(MEERKAT[0]) * px, len(MEERKAT) * px
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">'
        f'{"".join(cells)}</svg>'
    )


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
        f'<div class="pph-header">{logo_svg()}<div><div class="pph-title">Pip Pip <span>Hooray</span></div>'
        f'<div class="pph-sub">{subtitle}</div></div></div><div class="pph-stripes">{stripes}</div>',
        unsafe_allow_html=True)
