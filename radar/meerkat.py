"""Roaming meerkat guide: walks over the page, inspects cards, warns about machine traffic and stamps a fix."""
import base64
import json
from pathlib import Path

import streamlit.components.v1 as components

SPRITE = Path(__file__).resolve().parent.parent / "assets" / "meerkat.png"

GUIDE_JS = r"""
(function () {
  const W = window;
  if (W.__pphMeerkat) { W.__pphMeerkat.setEnabled(__ENABLED__); return; }
  const D = document;
  const css = D.createElement('style');
  css.textContent = `
  #pph-mk {position:fixed; left:40px; top:70vh; z-index:99999; pointer-events:none;
           transition:left 1.6s linear, top 1.6s linear; width:72px;}
  #pph-mk img {width:72px; image-rendering:pixelated; display:block; filter:drop-shadow(0 4px 0 rgba(0,0,0,.45));}
  #pph-mk.walk img {animation:pph-hop .28s steps(2) infinite;}
  #pph-mk.flip img {transform:scaleX(-1);}
  #pph-mk.flip.walk img {animation:pph-hop-flip .28s steps(2) infinite;}
  #pph-mk.alarm img {animation:pph-alarm .18s steps(2) 6;}
  #pph-mk.cheer img {animation:pph-cheer .35s ease-in-out 4;}
  @keyframes pph-hop {0%{transform:translateY(0)}100%{transform:translateY(-6px)}}
  @keyframes pph-hop-flip {0%{transform:scaleX(-1) translateY(0)}100%{transform:scaleX(-1) translateY(-6px)}}
  @keyframes pph-alarm {0%{transform:translateX(-3px)}100%{transform:translateX(3px)}}
  @keyframes pph-cheer {0%,100%{transform:translateY(0)}50%{transform:translateY(-22px)}}
  #pph-bubble {position:absolute; bottom:100%; left:50%; transform:translateX(-30%); margin-bottom:8px;
     min-width:210px; max-width:300px; padding:8px 10px; background:#0B0B0B; color:#F4F4F0;
     border:3px solid #FAFF69; font:600 12.5px/1.35 ui-monospace,Menlo,monospace;
     box-shadow:4px 4px 0 #FF8205; opacity:0; transition:opacity .2s;}
  #pph-bubble.show {opacity:1;}
  #pph-bubble.warn {border-color:#E10500; box-shadow:4px 4px 0 #FA500F;}
  #pph-bubble.good {border-color:#3DDC84; box-shadow:4px 4px 0 #FAFF69;}
  #pph-bubble.hold {border-color:#FFAF00;}
  .pph-checked {position:relative; transition:box-shadow .3s;}
  .pph-fix-warn {box-shadow:0 0 0 3px #E10500 inset, 0 0 18px rgba(225,5,0,.35) !important;}
  .pph-fix-good {box-shadow:0 0 0 3px #3DDC84 inset, 0 0 18px rgba(61,220,132,.3) !important;}
  .pph-fix-hold {box-shadow:0 0 0 3px #FFAF00 inset !important;}
  .pph-stamp {position:absolute; top:10px; right:10px; z-index:5; padding:3px 8px; transform:rotate(-6deg);
     font:800 12px ui-monospace,Menlo,monospace; letter-spacing:.06em; border:3px solid; background:#0B0B0B;
     animation:pph-stamp .35s ease-out; pointer-events:none;}
  .pph-stamp.low {top:auto; bottom:10px;}
  .pph-stamp.warn {color:#FF4B3E; border-color:#E10500;}
  .pph-stamp.good {color:#3DDC84; border-color:#3DDC84;}
  .pph-stamp.hold {color:#FFAF00; border-color:#FFAF00;}
  .pph-off .pph-stamp {display:none;}
  .pph-off .pph-checked {box-shadow:none !important;}
  @keyframes pph-stamp {0%{transform:scale(2.2) rotate(-6deg); opacity:0} 100%{transform:scale(1) rotate(-6deg); opacity:1}}
  `;
  D.head.appendChild(css);
  const mk = D.createElement('div');
  mk.id = 'pph-mk';
  mk.innerHTML = '<div id="pph-bubble"></div><img src="__SPRITE__" alt="meerkat guide"/>';
  D.body.appendChild(mk);
  const bubble = mk.querySelector('#pph-bubble');
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let enabled = true, busy = false, clickTarget = null;
  const visited = new WeakSet();

  function pos() { return {x: parseFloat(mk.style.left) || 40, y: parseFloat(mk.style.top) || W.innerHeight * 0.7}; }
  async function walkTo(x, y) {
    x = Math.max(8, Math.min(W.innerWidth - 90, x));
    y = Math.max(60, Math.min(W.innerHeight - 140, y));
    const p = pos();
    const dist = Math.hypot(x - p.x, y - p.y);
    const t = Math.max(0.5, Math.min(2.4, dist / 420));
    mk.style.transition = `left ${t}s linear, top ${t}s linear`;
    mk.classList.toggle('flip', x < p.x);
    mk.classList.add('walk');
    mk.style.left = x + 'px'; mk.style.top = y + 'px';
    await sleep(t * 1000 + 60);
    mk.classList.remove('walk');
  }
  async function say(text, kind, ms) {
    bubble.className = 'show ' + (kind || '');
    bubble.textContent = text;
    await sleep(ms || 2600);
    bubble.className = '';
  }
  function stamp(el, text, kind) {
    el.classList.remove('pph-fix-warn', 'pph-fix-good', 'pph-fix-hold');
    el.classList.add('pph-checked', 'pph-fix-' + kind);
    let s = el.querySelector(':scope > .pph-stamp');
    if (!s) { s = D.createElement('div'); el.appendChild(s); }
    s.className = 'pph-stamp ' + kind + (el.querySelector('button') ? ' low' : ''); s.textContent = text;
  }
  function activePanel() {
    return [...D.querySelectorAll('[role="tabpanel"]')].find((p) => p.offsetParent !== null && !p.hidden) || D.body;
  }
  function boxes(panel) {
    const all = [...panel.querySelectorAll('[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stVerticalBlock"]')];
    return all.filter((el) => {
      const cs = getComputedStyle(el);
      return parseFloat(cs.borderTopWidth) > 0 && el.offsetHeight > 60;
    });
  }
  function grab(text, re) { const m = text.match(re); return m ? m[1] : null; }
  function judge(el) {
    const t = el.innerText || '';
    const pkg = (grab(t, /^\s*([A-Za-z0-9_.\-]+)/) || 'this package').trim();
    if (/Rule verdict/.test(t)) {
      const country = grab(t, /top country\s+\d+\s+·\s+([A-Z]{2}\s+\([\d.]+%\))/);
      const inc = grab(t, /rest-of-world lift\s+([\d.]+%)/);
      if (/bot_or_ci/.test(t)) return {kind:'warn', stamp:'FLEET → IGNORE',
        say:`⚠ Danger! ${pkg}: ${country || 'one country'} of downloads, ${inc || '~100%'} of the increase from that one country, one installer, one version. Machine fleet, not developers. Marked: ignore.`};
      if (/real_growth/.test(t)) return {kind:'good', stamp:'ORGANIC ✓',
        say:`Pip pip hooray! ${pkg} is real growth: spread across ${grab(t, /top country\s+(\d+)/) || 'many'} countries.`};
      return {kind:'hold', stamp:'HUMAN REVIEW', say:`${pkg}: signals disagree. Flagged for a human.`};
    }
    if (/Approve|status:/.test(t)) {
      if (/status:\s*approved/.test(t)) return {kind:'good', stamp:'APPROVED ✓', say:`${pkg}: a human approved this. Logged to ClickHouse + Langfuse.`};
      if (/status:\s*rejected/.test(t)) return {kind:'hold', stamp:'REJECTED', say:`${pkg}: a human rejected this. Nothing was sent.`};
      if (/critic:\s*bot_or_ci/.test(t)) return {kind:'warn', stamp:'FLEET · PARKED', say:`⚠ ${pkg} is fleet traffic. I parked the card; no outreach.`};
      if (/critic:\s*unclear/.test(t)) return {kind:'hold', stamp:'TOO UNCERTAIN', say:`${pkg}: interval too wide. Needs a human call.`};
      if (/critic:\s*real_growth/.test(t)) return {kind:'good', stamp:'WAITING FOR HUMAN', say:`${pkg}: real breakout. I won't act alone — press Approve or Reject.`};
      return {kind:'hold', stamp:'HUMAN REVIEW', say:`${pkg}: not a clear breakout (${grab(t, /critic:\s*([a-z_]+)/) || 'unclear'}). Waiting for a human.`};
    }
    return null;
  }
  async function inspect(el, j) {
    const r = el.getBoundingClientRect();
    if (r.top < 60 || r.bottom > W.innerHeight) {
      el.scrollIntoView({behavior:'smooth', block:'center'});
      await sleep(700);
    }
    const r2 = el.getBoundingClientRect();
    await walkTo(r2.left + r2.width / 2 - 36, Math.min(r2.bottom - 120, r2.top + 160));
    await say('sniff… sniff…', '', 900);
    if (j.kind === 'warn') mk.classList.add('alarm');
    if (j.kind === 'good') mk.classList.add('cheer');
    stamp(el, j.stamp, j.kind);
    await say(j.say, j.kind, 3600);
    mk.classList.remove('alarm', 'cheer');
  }
  async function patrol() {
    while (true) {
      await sleep(600);
      if (!enabled || busy) continue;
      busy = true;
      try {
        if (clickTarget) { const c = clickTarget; clickTarget = null; await walkTo(c.x - 36, c.y - 130); await say('On it! Checking this spot.', '', 1400); continue; }
        const panel = activePanel();
        const todo = boxes(panel).map((el) => [el, judge(el)]).filter(([el, j]) => j && !visited.has(el));
        boxes(panel).forEach((el) => { const j = judge(el); const s = el.querySelector(':scope > .pph-stamp'); if (j && visited.has(el) && (!s || s.textContent !== j.stamp)) stamp(el, j.stamp, j.kind); });
        if (todo.length) { const [el, j] = todo[0]; visited.add(el); await inspect(el, j); await sleep(500); }
        else {
          const p = pos();
          await walkTo(p.x + (Math.random() - 0.5) * 360, p.y + (Math.random() - 0.5) * 160);
          if (Math.random() < 0.25) await say('All clear on this tab. Standing guard.', '', 1800);
          await sleep(1800);
        }
      } finally { busy = false; }
    }
  }
  D.addEventListener('click', (e) => { if (enabled) clickTarget = {x: e.clientX, y: e.clientY}; }, true);
  W.__pphMeerkat = {setEnabled(v) { enabled = v; mk.style.display = v ? 'block' : 'none'; D.documentElement.classList.toggle('pph-off', !v); }};
  W.__pphMeerkat.setEnabled(__ENABLED__);
  patrol();
})();
"""


def meerkat_guide(enabled: bool = True):
    sprite = "data:image/png;base64," + base64.b64encode(SPRITE.read_bytes()).decode()
    code = GUIDE_JS.replace("__SPRITE__", sprite).replace("__ENABLED__", "true" if enabled else "false")
    components.html(
        "<script>const d = window.parent.document; const s = d.createElement('script');"
        f"s.textContent = {json.dumps(code)}; d.body.appendChild(s);</script>",
        height=0,
    )
