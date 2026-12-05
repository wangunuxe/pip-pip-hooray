"""Roaming meerkat guide: walks over the page, inspects cards, warns about machine traffic and stamps a fix."""
import base64
import json
from pathlib import Path

import streamlit.components.v1 as components

SPRITE = Path(__file__).resolve().parent.parent / "assets" / "meerkat.svg"

GUIDE_JS = r"""
(function () {
  const W = window;
  if (W.__pphMeerkat) { W.__pphMeerkat.setEnabled(__ENABLED__); return; }
  const D = document;
  const css = D.createElement('style');
  css.textContent = `
  #pph-mk {position:fixed; left:40px; top:70vh; z-index:99999; pointer-events:none;
           transition:left 1.6s linear, top 1.6s linear; width:76px;}
  #pph-mk .wrap {transform-origin:center bottom; filter:drop-shadow(0 6px 8px rgba(0,0,0,.42));}
  #pph-mk.flip .wrap {transform:scaleX(-1);}
  #pph-mk svg {width:76px; height:88px; display:block; animation:pph-breathe 1.8s infinite ease-in-out;}
  #pph-mk.walk svg {animation:pph-bob .32s infinite ease-in-out;}
  #pph-mk.walk .leg-left {animation:pph-legA .32s infinite steps(2);}
  #pph-mk.walk .leg-right {animation:pph-legB .32s infinite steps(2);}
  #pph-mk.alarm svg {animation:pph-shake .42s infinite ease-in-out;}
  #pph-mk.cheer svg {animation:pph-jump .65s infinite ease-out;}
  #pph-mk.cheer #paws-normal {display:none;} #pph-mk.cheer #paws-cheer {display:inline !important;}
  #pph-mk .pph-ant {animation:pph-blink 1s steps(2) infinite;}
  @keyframes pph-breathe {0%,100%{transform:translateY(0) scaleY(1)} 50%{transform:translateY(-2px) scaleY(1.02)}}
  @keyframes pph-bob {0%,100%{transform:translateY(0) rotate(0)} 25%{transform:translateY(-4px) rotate(-3deg)} 75%{transform:translateY(-4px) rotate(3deg)}}
  @keyframes pph-jump {0%,100%{transform:translateY(0) scale(1)} 30%{transform:translateY(-18px) scale(1.08)} 55%{transform:translateY(-6px) scale(.97)} 80%{transform:translateY(-14px) scale(1.05)}}
  @keyframes pph-shake {0%,100%{transform:translateX(0) rotate(0)} 20%{transform:translateX(-5px) rotate(-6deg)} 40%{transform:translateX(5px) rotate(6deg)} 60%{transform:translateX(-4px) rotate(-4deg)} 80%{transform:translateX(4px) rotate(4deg)}}
  @keyframes pph-legA {0%{transform:translateY(-2px)} 100%{transform:translateY(1px)}}
  @keyframes pph-legB {0%{transform:translateY(1px)} 100%{transform:translateY(-2px)}}
  @keyframes pph-blink {0%{fill:#FAFF69} 100%{fill:#FF6B00}}
  #pph-bubble {position:absolute; bottom:100%; left:50%; transform:translateX(-50%); margin-bottom:4px;
     width:max-content; max-width:300px; padding:6px 10px; background:#0B0D10; color:#F8FAFC; border-radius:6px;
     border:2px solid #FF6B00; font:700 12.5px/1.35 'JetBrains Mono', ui-monospace, Menlo, monospace;
     box-shadow:0 6px 18px rgba(0,0,0,.5); opacity:0; transition:opacity .2s;}
  #pph-bubble.show {opacity:1;}
  #pph-fx {position:absolute; bottom:100%; left:50%; transform:translateX(-50%); margin-bottom:2px;
     display:flex; flex-direction:column; align-items:center; gap:6px; opacity:0; transition:opacity .15s;}
  #pph-fx.show {opacity:1;}
  #pph-fx .emo {font:900 18px/1 'JetBrains Mono', ui-monospace, monospace; padding:7px 9px; border-radius:6px;
     border:3px solid #0B0D10; box-shadow:0 3px 0 rgba(0,0,0,.5); animation:pph-pop .5s steps(3) infinite alternate;}
  #pph-fx .tag {width:max-content; padding:5px 10px; border-radius:6px; border:2px solid;
     font:800 12.5px 'JetBrains Mono', ui-monospace, monospace; letter-spacing:.04em; background:#0B0D10;}
  #pph-fx.warn .emo {background:#DC2626; color:#FDE047; border-color:#FDE047;}
  #pph-fx.warn .tag {color:#FDBA74; border-color:#FF6B00;}
  #pph-fx.good .emo {background:#065F46; color:#ECFDF5; border-color:#34D399;}
  #pph-fx.good .tag {color:#FAFF69; border-color:#34D399; background:#064E3B;}
  #pph-fx.hold .emo {background:#FACC15; color:#0B0D10;}
  #pph-fx.hold .tag {color:#FAFF69; border-color:#FACC15;}
  @keyframes pph-pop {0%{transform:translateY(0) scale(1)} 100%{transform:translateY(-4px) scale(1.12)}}
  #pph-mk.tilt svg {animation:pph-tilt 1.2s infinite ease-in-out;}
  @keyframes pph-tilt {0%,100%{transform:rotate(0)} 35%{transform:rotate(10deg)} 70%{transform:rotate(-6deg)}}
  #pph-bubble.warn {background:#DC2626; color:#FEF08A; border-color:#FDE047;}
  #pph-bubble.good {background:#065F46; color:#ECFDF5; border-color:#34D399;}
  #pph-bubble.hold {background:#FACC15; color:#0B0D10; border-color:#0B0D10;}
  #pph-ctl {position:fixed; top:14px; left:50%; transform:translateX(-50%); z-index:999995; display:flex; gap:8px;
     font:700 12px 'JetBrains Mono', ui-monospace, monospace;}
  #pph-ctl button {background:#1A202C; color:#F8FAFC; border:1px solid #2A3241; border-radius:7px; padding:5px 10px; cursor:pointer;}
  #pph-ctl button:hover {border-color:#FF6B00;}
  #pph-ctl .dot {display:inline-block; width:8px; height:8px; border-radius:50%; background:#34D399; margin-right:6px;}
  #pph-ctl.paused .dot {background:#94A3B8;}
  .pph-off #pph-ctl {display:none;}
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
  mk.innerHTML = '<div id="pph-bubble"></div><div id="pph-fx"><div class="emo"></div><div class="tag"></div></div><div class="wrap">__SVG__</div>';
  D.body.appendChild(mk);
  const ctl = D.createElement('div');
  ctl.id = 'pph-ctl';
  ctl.innerHTML = '<button class="pt"><span class="dot"></span><span class="lb">Meerkat patrolling</span></button>'
    + '<button class="ch">🎉 Cheer</button><button class="al">❗ Alert</button>';
  D.body.appendChild(ctl);
  const bubble = mk.querySelector('#pph-bubble');
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let enabled = true, busy = false, clickTarget = null, paused = false;
  ctl.querySelector('.pt').onclick = () => {
    paused = !paused; ctl.classList.toggle('paused', paused);
    ctl.querySelector('.lb').textContent = paused ? 'Patrol paused (click anywhere to summon)' : 'Meerkat patrolling';
  };
  const FX = {warn: ['alarm', '!!!', 'FAKE CI / BOT CLUSTER!'], good: ['cheer', '🎉', 'REAL GROWTH! HOORAY!'], hold: ['tilt', '?', 'NEEDS A HUMAN?']};
  async function emote(kind, tag, ms) {
    const fx = mk.querySelector('#pph-fx'), f = FX[kind];
    mk.classList.add(f[0]);
    fx.className = 'show ' + kind;
    fx.querySelector('.emo').textContent = f[1];
    fx.querySelector('.tag').textContent = (kind === 'hold' ? '? ' : kind === 'good' ? '🎉 ' : '') + (tag || f[2]);
    fit(fx);
    await sleep(ms || 1800);
    fx.className = '';
  }
  function calm() { mk.classList.remove('alarm', 'cheer', 'tilt'); }
  async function react(kind) { await emote(kind, null, 2400); calm(); }
  ctl.querySelector('.ch').onclick = () => react('good');
  ctl.querySelector('.al').onclick = () => react('warn');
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
  function fit(box) {
    box.style.transform = 'translateX(-50%)'; box.style.top = ''; box.style.bottom = '';
    const r = box.getBoundingClientRect(), vw = D.documentElement.clientWidth;
    const dx = r.left < 6 ? 6 - r.left : r.right > vw - 6 ? vw - 6 - r.right : 0;
    box.style.transform = `translateX(calc(-50% + ${dx}px))`;
    if (r.top < 6) { box.style.bottom = 'auto'; box.style.top = '100%'; }
  }
  async function say(text, kind, ms) {
    bubble.className = 'show ' + (kind || '');
    bubble.textContent = text;
    fit(bubble);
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
    stamp(el, j.stamp, j.kind);
    D.dispatchEvent(new CustomEvent('pph-step', {detail: {kind: j.kind, stamp: j.stamp, queue: /status:/.test(el.innerText || ''),
      pkg: (grab(el.innerText || '', /^\s*([A-Za-z0-9_.\-]+)/) || '').trim()}}));
    const tag = /APPROVED/.test(j.stamp) ? 'APPROVED! HOORAY!' : /REJECTED/.test(j.stamp) ? 'REJECTED · NOTHING SENT'
      : /WAITING/.test(j.stamp) ? 'REAL GROWTH · WAITING FOR HUMAN' : null;
    await emote(j.kind, tag, 1900);
    await say(j.say, j.kind, 3200);
    calm();
  }
  async function patrol() {
    while (true) {
      await sleep(600);
      if (!enabled || busy) continue;
      busy = true;
      try {
        if (clickTarget) { const c = clickTarget; clickTarget = null; await walkTo(c.x - 38, c.y - 90); await say('On my way! 🐾 In position, awaiting orders.', '', 1600); continue; }
        if (paused) continue;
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
  D.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('#pph-map, #pph-ctl')) return; if (enabled) clickTarget = {x: e.clientX, y: e.clientY}; }, true);
  W.__pphMeerkat = {setEnabled(v) { enabled = v; mk.style.display = v ? 'block' : 'none'; ctl.style.display = v ? 'flex' : 'none'; const m = D.getElementById('pph-map'); if (m) m.style.display = v ? 'block' : 'none'; D.documentElement.classList.toggle('pph-off', !v); }};
  W.__pphMeerkat.setEnabled(__ENABLED__);
  patrol();
})();
"""


TRACE_FILE = Path(__file__).resolve().parent.parent / "assets" / "trace_final.json"

MINIMAP_JS = r"""
(function () {
  const W = window.parent || window, D = W.document;
  if (D.getElementById('pph-map')) return;
  const TRACE = __TRACE__;
  const css = D.createElement('style');
  css.textContent = `
  #pph-map {position:fixed; left:14px; bottom:14px; width:292px; z-index:999994; background:rgba(11,13,16,.94);
    border:2px solid #FF6B00; border-radius:10px; box-shadow:0 0 0 2px #0B0D10, 0 12px 30px rgba(0,0,0,.7);
    font:11px 'JetBrains Mono', ui-monospace, monospace; color:#94A3B8; image-rendering:pixelated;}
  #pph-map .hd {display:flex; justify-content:space-between; padding:6px 9px; border-bottom:1px solid #2A3241;}
  #pph-map .hd b {color:#FF6B00; letter-spacing:.06em;} #pph-map a {color:#FAFF69; text-decoration:none;}
  #pph-map svg {display:block; margin:6px auto; width:calc(100% - 20px); height:auto;}
  #pph-map .now {padding:4px 9px 8px; color:#F8FAFC; min-height:28px; border-top:1px solid #2A3241;}
  #pph-map .now i {color:#94A3B8; font-style:normal;}
  #pph-map.min svg, #pph-map.min .now {display:none;}`;
  D.head.appendChild(css);
  const box = D.createElement('div'); box.id = 'pph-map';
  box.innerHTML = `<div class="hd"><b>◆ LANGFUSE TRACE · MINIMAP</b><span><a href="${TRACE.url}" target="_blank">open ↗</a> · <a href="#" class="tg">–</a></span></div>
    <svg class="pg" viewBox="0 0 272 132"></svg><svg class="tr" viewBox="0 0 272 118"></svg>
    <div class="now">▶ <span class="t">orchestrator.plan</span> <i class="d">· patrol starting</i></div>`;
  D.body.appendChild(box);
  function dock() {
    const sb = D.querySelector('[data-testid="stSidebar"]');
    const w = sb && sb.getAttribute('aria-expanded') === 'true' ? sb.getBoundingClientRect().width : 0;
    box.style.width = (w > 160 ? Math.min(292, w - 28) : 292) + 'px';
  }
  dock(); W.addEventListener('resize', dock); setInterval(dock, 1000);
  box.querySelector('.tg').onclick = (e) => { e.preventDefault(); box.classList.toggle('min'); };
  const NS = 'http://www.w3.org/2000/svg';
  const el = (n, a, p) => { const e = D.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e; };
  const pg = box.querySelector('.pg'), tr = box.querySelector('.tr');
  const col = {warn:'#FF7A33', good:'#34D399', hold:'#FAFF69'};

  // --- page minimap (LoL style): page boxes, camera, meerkat trail ---
  const trail = [];
  function scroller() {
    for (const s of [D.querySelector('[data-testid="stMain"]'), D.querySelector('[data-testid="stAppViewContainer"]'), D.scrollingElement])
      if (s && s.scrollHeight > s.clientHeight + 4) return s;
    return D.scrollingElement;
  }
  function drawPage() {
    const sc = scroller(), H = Math.max(sc.scrollHeight, W.innerHeight), Wd = W.innerWidth;
    const k = Math.min(272 / Wd, 132 / H), ox = (272 - Wd * k) / 2;
    pg.innerHTML = '';
    el('rect', {x: ox, y: 0, width: Wd * k, height: H * k, fill: '#13171F', stroke: '#2A3241'}, pg);
    const panel = [...D.querySelectorAll('[role="tabpanel"]')].find((p) => p.offsetParent !== null && !p.hidden) || D.body;
    const cards = [...D.querySelectorAll('.pph-card'), ...panel.querySelectorAll('[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stVerticalBlock"]')]
      .filter((b) => parseFloat(getComputedStyle(b).borderTopWidth) > 0 && b.offsetHeight > 40);
    for (const b of cards) {
      const r = b.getBoundingClientRect();
      const kind = ['warn', 'good', 'hold'].find((c) => b.classList.contains('pph-fix-' + c));
      el('rect', {x: ox + r.left * k, y: (r.top + sc.scrollTop) * k, width: Math.max(2, r.width * k), height: Math.max(2, r.height * k),
        fill: kind ? col[kind] + '55' : '#1A202C', stroke: kind ? col[kind] : '#2A3241', 'stroke-width': 1}, pg);
    }
    el('rect', {x: ox + 1, y: sc.scrollTop * k, width: Wd * k - 2, height: W.innerHeight * k, fill: 'none', stroke: '#F8FAFC', 'stroke-width': 1.2, 'stroke-dasharray': '3 2'}, pg);
    const mk = D.getElementById('pph-mk');
    if (mk && mk.style.display !== 'none') {
      const r = mk.getBoundingClientRect(), x = ox + (r.left + r.width / 2) * k, y = (r.top + r.height * 0.8 + sc.scrollTop) * k;
      const last = trail[trail.length - 1];
      if (!last || Math.hypot(last[0] - x, last[1] - y) > 1.5) { trail.push([x, y]); if (trail.length > 140) trail.shift(); }
      if (trail.length > 1) el('polyline', {points: trail.map((p) => p.join(',')).join(' '), fill: 'none', stroke: '#FF6B00', 'stroke-width': 1.6, 'stroke-dasharray': '2 2'}, pg);
      el('rect', {x: x - 3, y: y - 3, width: 6, height: 6, fill: '#FAFF69', stroke: '#0B0D10'}, pg);
    }
  }
  pg.addEventListener('click', (e) => {
    const sc = scroller(), H = Math.max(sc.scrollHeight, W.innerHeight), k = Math.min(272 / W.innerWidth, 132 / H);
    sc.scrollTo({top: e.offsetY * 132 / pg.getBoundingClientRect().height / k - W.innerHeight / 2, behavior: 'smooth'});
  });

  // --- trace map: Langfuse spans as a pixel path the meerkat walks ---
  const N = TRACE.nodes, per = Math.ceil(N.length / 2);
  const P = N.map((n, i) => { const row = Math.floor(i / per), c = i % per, cx = row ? per - 1 - c : c;
    return [22 + cx * (228 / Math.max(per - 1, 1)), 26 + row * 62]; });
  const visited = new Set([0]); let cur = 0; const path = [0];
  function drawTrace() {
    tr.innerHTML = '';
    el('polyline', {points: P.map((p) => p.join(',')).join(' '), fill: 'none', stroke: '#2A3241', 'stroke-width': 3}, tr);
    el('polyline', {points: path.map((i) => P[i].join(',')).join(' '), fill: 'none', stroke: '#FF6B00', 'stroke-width': 2, 'stroke-dasharray': '3 2'}, tr);
    N.forEach((n, i) => {
      const [x, y] = P[i], on = visited.has(i);
      const g = el('g', {style: 'cursor:pointer'}, tr);
      el('title', {}, g).textContent = `${n.name} · ${n.type} · ${n.secs.toFixed(1)}s`;
      el('rect', {x: x - 7, y: y - 7, width: 14, height: 14, fill: on ? (n.color || '#FF6B00') : '#13171F', stroke: i === cur ? '#FAFF69' : '#2A3241', 'stroke-width': i === cur ? 2.4 : 1.2}, g);
      const t = el('text', {x: x, y: y + (i < per ? -12 : 22), 'text-anchor': 'middle', fill: on ? '#F8FAFC' : '#94A3B8', 'font-size': 8.5}, g);
      t.textContent = n.short;
      g.addEventListener('click', () => W.open(TRACE.url, '_blank'));
    });
    const [x, y] = P[cur];
    el('image', {href: TRACE.sprite, x: x - 11, y: y - 31, width: 22, height: 26}, tr);
  }
  const idx = (name) => Math.max(0, N.findIndex((n) => n.name === name));
  function goTo(target, note) {
    if (target < cur) { path.length = 0; path.push(0); cur = 0; }
    for (let i = cur + 1; i <= target; i++) { visited.add(i); path.push(i); }
    cur = target; drawTrace();
    box.querySelector('.t').textContent = N[cur].name;
    box.querySelector('.d').textContent = '· ' + note;
  }
  D.addEventListener('pph-step', (e) => {
    const d = e.detail;
    if (d.queue) {
      goTo(idx('drafter'), `${d.pkg} card drafted`);
      setTimeout(() => goTo(N.length - 1, `${d.pkg} → ${d.stamp}`), 1500);
    } else {
      goTo(idx('critic'), `${d.pkg}: critic → ${d.stamp}`);
      setTimeout(() => goTo(d.kind === 'good' ? idx('sql:competitor_benchmark') : idx('orchestrator.route'),
        d.kind === 'good' ? `${d.pkg}: benchmark vs competitors` : `${d.pkg}: route skips benchmark (LLM call saved)`), 1500);
    }
  });
  drawTrace();
  setTimeout(() => goTo(idx('critic') - 1, 'data + Timestral forecasts loaded'), 1200);
  setInterval(drawPage, 250);
})();
"""

NODE_COLORS = {"AGENT": "#FAFF69", "GENERATION": "#FF6B00", "EVALUATOR": "#FF7A33", "SPAN": "#38BDF8", "TOOL": "#38BDF8"}
SHORT = {"orchestrator.plan": "plan", "data_agent": "data", "forecast_agent": "timestral", "forecast_agent.nonci": "non-CI",
         "data_agent.ci_recovery": "ci split", "critic": "critic", "orchestrator.route": "route",
         "sql:competitor_benchmark": "bench", "drafter": "drafter", "orchestrator.final": "final", "human.gate": "human"}


def trace_nodes() -> dict:
    """Ordered agent steps of the stored final Langfuse trace (replay-safe, no API call)."""
    import datetime as dt

    data = json.loads(TRACE_FILE.read_text())
    obs = data["observations"]
    root = next(o["id"] for o in obs if not o["parentObservationId"])
    nodes = []
    for o in obs:
        if o["name"] not in SHORT or (o["parentObservationId"] in (None,) and o["name"] != "orchestrator.plan"):
            continue
        t0 = dt.datetime.fromisoformat(o["startTime"].replace("Z", "+00:00"))
        t1 = dt.datetime.fromisoformat((o["endTime"] or o["startTime"]).replace("Z", "+00:00"))
        if o["parentObservationId"] != root and o["name"] != "sql:competitor_benchmark":
            continue
        nodes.append({"name": o["name"], "type": o["type"], "short": SHORT[o["name"]],
                      "secs": (t1 - t0).total_seconds(), "color": NODE_COLORS.get(o["type"], "#FF6B00")})
    order = list(SHORT)
    nodes.sort(key=lambda n: order.index(n["name"]))
    nodes.append({"name": "human.gate", "type": "APPROVAL", "short": "human", "secs": 0.0, "color": "#34D399"})
    return {"url": data["url"], "nodes": nodes}


def meerkat_guide(enabled: bool = True):
    svg = SPRITE.read_text()
    sprite = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    trace = trace_nodes()
    trace["sprite"] = sprite
    code = GUIDE_JS.replace("__SVG__", svg.replace("'", '"')).replace("__ENABLED__", "true" if enabled else "false")
    code += MINIMAP_JS.replace("__TRACE__", json.dumps(trace))
    components.html(
        "<script>const d = window.parent.document; const s = d.createElement('script');"
        f"s.textContent = {json.dumps(code)}; d.body.appendChild(s);</script>",
        height=0,
    )
