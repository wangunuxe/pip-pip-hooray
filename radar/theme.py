"""Pip Pip Hooray look: ClickHouse black/yellow with the team's meerkat logo."""
import base64
from pathlib import Path

import streamlit as st

YELLOW = "#FAFF69"

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.png"


def logo_img(height: int = 120) -> str:
    data = base64.b64encode(LOGO_PATH.read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}" height="{height}" alt="Pip Pip Hooray meerkat logo"/>'


ORANGE = "#FF6B00"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&family=JetBrains+Mono:wght@400;600;800&display=swap');
:root {{--bg:#0B0D10; --surface:#13171F; --alt:#1A202C; --line:#2A3241; --txt:#F8FAFC; --muted:#94A3B8;
  --orange:{ORANGE}; --yellow:{YELLOW}; --mono:'JetBrains Mono', ui-monospace, Menlo, monospace;}}
.stApp {{background-color:var(--bg); background-image: radial-gradient(circle at 85% 10%, rgba(255,107,0,.08), transparent 35%),
  radial-gradient(circle at 15% 85%, rgba(250,255,105,.05), transparent 40%); font-family:'Inter', sans-serif;}}
.block-container {{padding-top:1.6rem; padding-bottom:340px; max-width:1400px;}}
.pph-card {{background:var(--surface); border:1px solid var(--line); border-radius:12px; padding:18px 20px;
  box-shadow:0 10px 30px -10px rgba(0,0,0,.7);}}
.pph-head {{display:flex; justify-content:space-between; align-items:center; gap:18px; flex-wrap:wrap;}}
.pph-brand {{display:flex; align-items:center; gap:16px;}}
.pph-brand img {{border-radius:12px; border:1px solid var(--line);}}
.pph-title {{font-size:1.75rem; font-weight:800; letter-spacing:-.01em; color:var(--txt); line-height:1.1;}}
.pph-badge {{display:inline-block; margin-left:10px; padding:2px 8px; border:1px solid var(--orange); color:var(--orange);
  font:700 11px var(--mono); border-radius:4px; vertical-align:middle; letter-spacing:.04em;}}
.pph-chip {{display:inline-block; margin-top:8px; padding:2px 8px; background:var(--alt); color:var(--muted);
  font:12px var(--mono); border-radius:4px;}}
.pph-sub {{color:var(--muted); font-size:.88rem; margin-top:6px;}}
.pph-stats {{background:var(--alt); border:1px solid var(--line); border-radius:8px; padding:10px 14px;
  font:12.5px var(--mono); color:var(--muted); display:flex; gap:14px; flex-wrap:wrap; align-items:center;}}
.pph-stats b {{color:var(--txt);}} .pph-stats .o {{color:var(--orange);}} .pph-stats .g {{color:#34D399;}}
.pph-stats a {{color:var(--yellow); text-decoration:none;}}
.pph-dot {{width:8px; height:8px; border-radius:50%; background:#34D399; display:inline-block; margin-right:6px;
  animation:pph-pulse 1.4s infinite;}}
@keyframes pph-pulse {{50% {{opacity:.3}}}}
.pph-orch {{margin-top:14px;}}
.pph-orch-top {{display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; font:12px var(--mono); color:var(--muted);
  margin-bottom:10px;}}
.pph-orch-top .t {{color:var(--orange); font:800 13px 'Inter'; letter-spacing:.06em; text-transform:uppercase;}}
.pph-orch-top .r {{background:var(--alt); padding:2px 8px; border-radius:4px; margin-left:10px;}}
.pph-steps {{display:grid; grid-template-columns:repeat(6, 1fr); gap:10px;}}
.pph-step {{background:var(--alt); border:1px solid var(--line); border-left:4px solid; border-radius:8px; padding:9px 11px;}}
.pph-step b {{display:block; font:700 12.5px var(--mono); color:var(--txt);}}
.pph-step span {{font-size:11px; color:var(--muted);}}
.pph-section {{display:flex; justify-content:space-between; align-items:end; margin:22px 0 10px;}}
.pph-section h2 {{font:800 13px 'Inter'; letter-spacing:.08em; text-transform:uppercase; color:var(--txt); margin:0; padding:0;}}
.pph-section span {{font:12px var(--mono); color:var(--muted);}}
[data-testid="stVerticalBlockBorderWrapper"], div[data-testid="stVerticalBlock"][style*="border"] {{
  background:var(--surface); border-color:var(--line) !important; border-radius:12px !important;}}
.pph-k {{display:flex; flex-direction:column; align-items:flex-start; gap:6px;}}
.pph-k h3 {{word-break:normal; overflow-wrap:anywhere; font:800 1.15rem var(--mono); color:var(--txt); margin:0; padding:0;}}
.pph-pill {{font:700 11px var(--mono); padding:2px 8px; border-radius:4px; border:1px solid var(--line); color:var(--muted);
  background:var(--alt); white-space:nowrap;}}
.pph-v {{display:inline-block; font:700 11px var(--mono); padding:2px 8px; border-radius:4px; border:1px solid; margin-top:6px;}}
.pph-v.real {{background:rgba(16,185,129,.14); color:#34D399; border-color:rgba(52,211,153,.35);}}
.pph-v.bot {{background:rgba(255,85,0,.16); color:#FF7A33; border-color:rgba(255,107,0,.45);}}
.pph-v.warn {{background:rgba(250,255,105,.14); color:var(--yellow); border-color:rgba(250,255,105,.4);}}
.pph-big {{font:800 1.5rem var(--mono); color:var(--yellow); margin-top:10px;}}
.pph-small {{font-size:11.5px; color:var(--muted);}}
.pph-sig {{background:var(--alt); border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin-top:12px;
  font-size:12px; color:var(--muted);}}
.pph-sig div {{display:flex; justify-content:space-between; gap:8px; padding:2px 0;}}
.pph-sig div b {{font:600 12px var(--mono); color:var(--txt); text-align:right;}}
.pph-call {{margin-top:12px; padding:10px 12px; border-radius:8px; border:1px solid; font-size:12px;}}
.pph-call.bot {{border-color:rgba(255,107,0,.45); background:rgba(255,85,0,.08); color:#FFB088;}}
.pph-call.real {{border-color:rgba(52,211,153,.35); background:rgba(16,185,129,.08); color:#A7F3D0;}}
.pph-call.warn {{border-color:rgba(250,255,105,.4); background:rgba(250,255,105,.06); color:#F5F7B0;}}
.pph-call b {{font-family:var(--mono);}}
[data-testid="stMetricValue"] {{color:var(--yellow); font-family:var(--mono);}}
[data-testid="stMetricLabel"] p {{color:var(--muted); text-transform:uppercase; letter-spacing:.06em; font-size:.75rem;}}
.stTabs [data-baseweb="tab-list"] {{gap:6px; border-bottom:1px solid var(--line);}}
.stTabs [data-baseweb="tab"] p {{font:600 .9rem var(--mono);}}
.stTabs [aria-selected="true"] p {{color:var(--orange);}}
.stTabs [data-baseweb="tab-highlight"] {{background-color:var(--orange);}}
code {{color:var(--yellow) !important; background:var(--alt) !important;}}
.stButton button {{border-radius:8px; border:1px solid var(--line); font:700 13px var(--mono); background:var(--alt);}}
.stButton button[kind="primary"], .stButton button:hover {{background:var(--orange); border-color:var(--orange); color:#0B0D10;}}
section[data-testid="stSidebar"] {{background:#0F1217; border-right:1px solid var(--line);}}
</style>
"""

STEPS = [
    ("1. Orchestrator", "#FF6B00"), ("2. Data Agent", "#FAFF69"), ("3. Forecast UDF", "#FFAF00"),
    ("4. Critic (6 signals)", "#FF7A33"), ("5. Benchmark", "#38BDF8"), ("6. Drafter & Gate", "#34D399"),
]


def apply_theme(subtitle: str, stats: dict | None = None, steps: list[str] | None = None):
    stats = stats or {}
    st.markdown(CSS, unsafe_allow_html=True)
    trace = stats.get("trace_url")
    trace_html = f'<a href="{trace}" target="_blank">#{stats.get("trace_id", "")[:8]}</a>' if trace else "—"
    stat_html = (
        f'<span><span class="pph-dot"></span>Langfuse: {trace_html}</span><span>|</span>'
        f'<span>Cost: <b class="o">{stats.get("cost", "—")}</b></span><span>|</span>'
        f'<span>Rule↔LLM agree: <b>{stats.get("agreement", "—")}</b></span><span>|</span>'
        f'<span>Human gate: <b class="g">{stats.get("gate", "—")}</b></span><span>|</span>'
        f'<span>Pending: <b>{stats.get("pending", "—")}</b></span>'
    )
    step_notes = steps or [""] * len(STEPS)
    step_html = "".join(
        f'<div class="pph-step" style="border-left-color:{color}"><b>{name}</b><span>{note}</span></div>'
        for (name, color), note in zip(STEPS, step_notes)
    )
    st.markdown(
        f'<div class="pph-card"><div class="pph-head"><div class="pph-brand">{logo_img(64)}<div>'
        f'<div class="pph-title">Pip Pip Hooray<span class="pph-badge">TRACK 4 · ORGANIC BREAKOUT RADAR</span></div>'
        f'<div class="pph-chip">Mistral Large 4 × ClickHouse × Timestral</div><div class="pph-sub">{subtitle}</div>'
        f'</div></div><div class="pph-stats">{stat_html}</div></div></div>'
        f'<div class="pph-card pph-orch"><div class="pph-orch-top"><div><span class="t">Multi-agent orchestration</span>'
        f'<span class="r">{stats.get("run_id", "")}</span></div>'
        f'<div>Sandbox mode: zero external writes until human approval</div></div>'
        f'<div class="pph-steps">{step_html}</div></div>',
        unsafe_allow_html=True)
