"""Combat tracker popout page (served at /tracker). DCC uses the rulebook's five-phase round;
SW5e and D&D 5e use initiative order. All state lives on the server, so this window and the
main app stay in sync."""

TRACKER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Combat Tracker</title>
<style>
  :root { --bg:#0b0f19; --card:#111827; --border:#1f2937; --muted:#94a3b8; --text:#e5e7eb; --accent:#8b5cf6; --green:#10b981; --red:#ef4444; --amber:#f59e0b; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:13px/1.4 system-ui, -apple-system, Segoe UI, sans-serif; }
  header { position:sticky; top:0; z-index:5; background:#0d1322; border-bottom:1px solid var(--border); padding:8px 10px; }
  .row { display:flex; gap:6px; align-items:center; flex-wrap:wrap; }
  button, select, input { font:inherit; color:var(--text); background:#1f2937; border:1px solid #374151; border-radius:6px; padding:4px 8px; }
  button { cursor:pointer; }
  button:hover { border-color:var(--accent); }
  button.primary { background:var(--accent); border-color:var(--accent); color:#fff; font-weight:700; }
  button.small { padding:2px 6px; font-size:11px; }
  input.num { width:52px; text-align:center; }
  .muted { color:var(--muted); font-size:11px; }
  .round { font-weight:800; font-size:15px; color:#fde68a; }
  .phases { display:grid; grid-template-columns:repeat(5,1fr); gap:3px; margin-top:6px; }
  .phase { font-size:10px; text-align:center; padding:4px 2px; border-radius:5px; border:1px solid var(--border); color:var(--muted); cursor:pointer; }
  .phase.on { background:#3b2f0b; border-color:var(--amber); color:#fde68a; font-weight:700; }
  .hint { margin-top:5px; font-size:11px; color:#c4b5fd; }
  main { padding:8px 10px 60px; }
  .group-title { margin:10px 0 4px; font-size:11px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); }
  .cb { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:7px 8px; margin-bottom:6px; }
  .cb.turn { border-color:var(--amber); box-shadow:0 0 0 1px var(--amber) inset; }
  .cb.out { opacity:.45; }
  .cb.dying { border-color:var(--red); }
  .name { font-weight:700; }
  .badge { font-size:10px; padding:1px 6px; border-radius:10px; border:1px solid #374151; color:var(--muted); }
  .badge.boss { border-color:#f43f5e; color:#fda4af; }
  .badge.elite { border-color:#f59e0b; color:#fde68a; }
  .badge.pc { border-color:#10b981; color:#a7f3d0; }
  .hb { display:flex; gap:2px; margin-top:5px; flex-wrap:wrap; }
  .slot { width:16px; height:14px; border-radius:3px; border:1px solid #065f46; background:#064e3b; cursor:pointer; }
  .slot.lost { background:#2a0b0b; border-color:#7f1d1d; }
  .pips { display:flex; gap:3px; }
  .pip { width:14px; height:14px; border-radius:50%; border:1px solid #6366f1; background:#4338ca; cursor:pointer; }
  .pip.used { background:transparent; border-color:#374151; }
  .stats { font-size:11px; color:var(--muted); }
  .addbar { position:fixed; bottom:0; left:0; right:0; background:#0d1322; border-top:1px solid var(--border); padding:6px 10px; }
  .err { color:#fca5a5; font-size:11px; }
</style>
</head>
<body>
<header>
  <div class="row" style="justify-content:space-between;">
    <div class="row">
      <select id="sys" onchange="switchSystem(this)" title="Game system for this encounter">
        <option value="dcc">💣 DCC</option>
        <option value="dnd5e">🐉 D&amp;D 5e</option>
        <option value="sw5e">🚀 SW5e</option>
      </select>
      <span class="round" id="roundLbl">Not started</span>
    </div>
    <div class="row">
      <button class="small" id="pinBtn" onclick="togglePin()" title="Keep this window above the main app">📌 On top</button>
      <button class="small" onclick="if(confirm('End this encounter and clear the tracker?')) act({action:'clear'})">🧹 Clear</button>
    </div>
  </div>
  <div id="dccControls">
    <div class="phases" id="phases"></div>
    <div class="row" style="margin-top:6px; justify-content:space-between;">
      <span class="hint" id="phaseHint"></span>
      <button class="primary" id="phaseBtn" onclick="act({action:'phase_next'})">Start round ▶</button>
    </div>
  </div>
  <div id="initControls" style="display:none; margin-top:6px;">
    <div class="row">
      <button onclick="act({action:'roll', which:'unrolled'})" title="Roll d20 + bonus for everyone without an initiative yet">🎲 Roll missing</button>
      <button onclick="act({action:'sort'})">↕ Sort</button>
      <button onclick="act({action:'prev'})">◀ Prev</button>
      <button class="primary" onclick="act(state.round ? {action:'next'} : {action:'start'})" id="nextBtn">Start ▶</button>
    </div>
  </div>
  <div class="err" id="err"></div>
</header>

<main id="list"></main>

<div class="addbar">
  <div class="row">
    <button onclick="act({action:'add_party', system:state.system})">＋ Party</button>
    <select id="nodeSel" style="max-width:150px;" title="Add the monsters/NPCs at this campaign node"></select>
    <button onclick="addNode()">＋ Monsters</button>
    <input id="cName" placeholder="Name" style="width:90px;">
    <input id="cA" class="num" placeholder="">
    <input id="cB" class="num" placeholder="">
    <button onclick="addCustom()">＋</button>
  </div>
</div>

<script>
const HUB_TOKEN = '__HUB_SESSION_TOKEN__';
const PHASES = ['Mob Action Declaration', 'Crawler Reaction Phase', 'Mob Action Resolution', 'Crawler Action Phase', 'Clean Up'];
const PHASE_SHORT = ['1 Declare', '2 React', '3 Resolve', '4 Act', '5 Clean Up'];
const PHASE_HINT = [
  'GM announces every Mob\'s movement, attacks, and targets.',
  'Crawlers may spend Actions on Interrupts: Evade (roll vs. each attack), Intervene (+1d6), Catcher, Taunt, Heal.',
  'Mobs deal damage to anyone who didn\'t Evade. Apply DR, then mark Health Bar slots.',
  'Crawlers spend remaining Actions in any order — attack vs. Mob Evade (10 + DEX + Floor).',
  'End-of-round Buffs/Debuffs apply. Next round resets Actions and ticks Dying countdowns.',
];
let state = { system: 'dcc', combatants: [], round: 0, phase: 1 };
let lastJson = '';
let pinned = true;

function esc(v) { return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

async function api(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json', 'X-Hub-Token': HUB_TOKEN } };
  if (body) opts.body = JSON.stringify(body);
  const r = await fetch(path, opts);
  return r.json();
}

async function act(body) {
  const res = await api('/api/tracker', 'POST', body);
  document.getElementById('err').textContent = res.ok ? '' : (res.error || 'Something went wrong.');
  if (res.state) render(res.state, true);
}

async function poll() {
  try {
    const res = await api('/api/tracker');
    if (res.state) render(res.state, false);
  } catch (e) {}
}

async function loadNodes() {
  const sel = document.getElementById('nodeSel');
  const prev = sel.value;
  try {
    const t = await api('/api/campaign/tree?system=' + encodeURIComponent(state.system));
    const hubs = Object.fromEntries((t.hubs || []).map(h => [h.id, h]));
    sel.innerHTML = '<option value="">Monsters from node…</option>' + (t.nodes || []).map(n =>
      `<option value="${esc(n.id)}">${esc((hubs[n.hub_id]?.name ? hubs[n.hub_id].name + ' › ' : '') + n.name)}</option>`).join('');
    if (prev) sel.value = prev;
  } catch (e) {}
}

function switchSystem(sel) {
  if ((state.combatants || []).length && !confirm('Switching game systems ends the current encounter. Continue?')) {
    sel.value = state.system;
    return;
  }
  act({ action: 'set_system', value: sel.value });
}

function addNode() {
  const node_id = document.getElementById('nodeSel').value;
  if (!node_id) { document.getElementById('err').textContent = 'Pick a campaign node first.'; return; }
  act({ action: 'add_node', system: state.system, node_id });
}

function addCustom() {
  const name = document.getElementById('cName').value.trim();
  const a = document.getElementById('cA').value, b = document.getElementById('cB').value;
  const body = state.system === 'dcc'
    ? { action: 'add_custom', name, hb_slots: a || 3, ac: b }
    : { action: 'add_custom', name, init_mod: a || 0, hp_max: b || 0 };
  act(body);
  document.getElementById('cName').value = ''; document.getElementById('cA').value = ''; document.getElementById('cB').value = '';
}

async function togglePin() {
  pinned = !pinned;
  const r = await api('/api/window/tracker', 'POST', { action: 'on_top', value: pinned });
  if (r.fallback) { document.getElementById('pinBtn').style.display = 'none'; return; }
  document.getElementById('pinBtn').style.opacity = pinned ? '1' : '.5';
}

function healthHtml(c) {
  const h = c.health || {};
  if (h.type === 'hb') {
    const slots = h.slots || 10, lost = h.damaged || 0, left = slots - lost;
    let s = '<div class="hb">';
    for (let i = 1; i <= slots; i++) {
      const alive = i <= left;
      // click: set remaining slots to i (or one lower if clicking the top live slot)
      const target = (i === left) ? slots - (i - 1) : slots - i;
      s += `<div class="slot ${alive ? '' : 'lost'}" title="${Math.round(i * 100 / slots)}%" onclick="act({action:'hp', cid:'${c.cid}', value:${target}})"></div>`;
    }
    s += '</div>';
    const val = h.value ? ` × ${h.value}` : '';
    s += `<div class="row" style="margin-top:3px;">
      <span class="stats">${left}/${slots} slots${val}</span>
      <button class="small" onclick="act({action:'hp', cid:'${c.cid}', delta:1})" title="Lose 1 slot">−1</button>
      <button class="small" onclick="act({action:'hp', cid:'${c.cid}', delta:-1})" title="Heal 1 slot">+1</button>
      <button class="small" onclick="act({action:'hp', cid:'${c.cid}', delta:-2})" title="Heal spell: 2 slots">Heal 2</button>
    </div>`;
    return s;
  }
  return `<div class="row" style="margin-top:4px;">
    <span class="stats">HP <b style="color:var(--text);">${h.cur ?? 0}</b>/${h.max ?? 0}</span>
    <input class="num" id="amt-${c.cid}" type="number" placeholder="amt">
    <button class="small" onclick="hpBy('${c.cid}', -1)">Dmg</button>
    <button class="small" onclick="hpBy('${c.cid}', 1)">Heal</button>
  </div>`;
}

function hpBy(cid, sign) {
  const v = parseInt(document.getElementById('amt-' + cid).value || '0', 10);
  if (v) act({ action: 'hp', cid, delta: sign * v });
}

function defenseHtml(c) {
  return (c.defense || []).map(d => `${esc(d.label)} <b style="color:var(--text);">${esc(d.value)}</b>`).join(' · ');
}

function dccCard(c) {
  const used = c.actions_used || 0, max = c.actions_max || 2;
  let pips = '';
  for (let i = 0; i < max; i++) pips += `<div class="pip ${i < used ? 'used' : ''}" title="Action ${i + 1}" onclick="act({action:'use_action', cid:'${c.cid}', delta:${i < used ? -1 : 1}})"></div>`;
  const rank = c.kind === 'pc' ? '<span class="badge pc">Crawler</span>'
    : `<select class="small" style="font-size:10px; padding:0 3px;" onchange="act({action:'set_rank', cid:'${c.cid}', value:this.value})">
         ${['mob', 'elite', 'boss'].map(r => `<option value="${r}" ${c.rank === r ? 'selected' : ''}>${r === 'mob' ? 'Mob' : r === 'elite' ? 'Elite' : 'Boss'}</option>`).join('')}
       </select>`;
  const dying = c.kind === 'pc' && c.at_zero;
  const favor = c.kind === 'pc'
    ? `<button class="small" onclick="act({action:'favor_action', cid:'${c.cid}'})" title="Spend 1 AI Favor for an extra non-Attack Action this round">${c.favor_action ? '★ Favor used' : '☆ AI Favor (' + (c.ai_favor ?? 0) + ')'}</button>` : '';
  return `<div class="cb ${dying ? 'dying' : ''} ${c.out ? 'out' : ''}">
    <div class="row" style="justify-content:space-between;">
      <div class="row"><span class="name">${esc(c.name)}</span>${rank}${c.missing ? '<span class="err">sheet missing</span>' : ''}</div>
      <div class="row"><div class="pips">${pips}</div><button class="small" onclick="act({action:'remove', cid:'${c.cid}'})" title="Remove">✕</button></div>
    </div>
    <div class="stats">${defenseHtml(c)}${c.mana ? ` · Mana <b style="color:var(--text);">${c.mana.cur}/${c.mana.max}</b>` : ''}</div>
    ${healthHtml(c)}
    ${dying ? `<div class="row" style="margin-top:4px;"><span class="err">☠ DYING — ${c.dying_left ?? '?'} round(s) left (heal ≥1 slot)</span>
      <button class="small" onclick="act({action:'dying', cid:'${c.cid}', delta:-1})">−1</button>
      <button class="small" onclick="act({action:'dying', cid:'${c.cid}', delta:1})">+1</button></div>` : ''}
    <div class="row" style="margin-top:4px;">
      ${favor}
      <input style="flex:1; min-width:100px; font-size:11px;" placeholder="Buffs / Debuffs" value="${esc(c.conditions)}" onchange="act({action:'conditions', cid:'${c.cid}', value:this.value})">
    </div>
  </div>`;
}

function initCard(c, isTurn) {
  return `<div class="cb ${isTurn ? 'turn' : ''} ${c.out ? 'out' : ''}">
    <div class="row" style="justify-content:space-between;">
      <div class="row">
        <input class="num" type="number" value="${c.init ?? ''}" placeholder="init" title="Initiative" onchange="act({action:'set_init', cid:'${c.cid}', value:this.value})">
        <span class="name">${esc(c.name)}</span>${c.kind === 'pc' ? '<span class="badge pc">PC</span>' : ''}
        <span class="muted" title="Initiative bonus">(${c.init_mod >= 0 ? '+' : ''}${c.init_mod})</span>
      </div>
      <div class="row">
        <button class="small" onclick="act({action:'set_turn', cid:'${c.cid}'})" title="Make it this combatant's turn">▶</button>
        <button class="small" onclick="act({action:'toggle_out', cid:'${c.cid}'})" title="Out of the fight (skipped)">${c.out ? '↺' : '💀'}</button>
        <button class="small" onclick="act({action:'remove', cid:'${c.cid}'})" title="Remove">✕</button>
      </div>
    </div>
    <div class="stats">${defenseHtml(c)}</div>
    ${healthHtml(c)}
    <input style="width:100%; margin-top:4px; font-size:11px;" placeholder="Conditions" value="${esc(c.conditions)}" onchange="act({action:'conditions', cid:'${c.cid}', value:this.value})">
  </div>`;
}

function render(st, force) {
  const json = JSON.stringify(st);
  // Don't redraw while someone is typing in a field (unless they just made a change)
  if (!force && (json === lastJson || (document.activeElement && document.activeElement.tagName === 'INPUT'))) return;
  const sysChanged = st.system !== state.system;
  lastJson = json; state = st;
  if (sysChanged) loadNodes();
  document.getElementById('sys').value = st.system;
  const isDcc = st.system === 'dcc';
  document.getElementById('dccControls').style.display = isDcc ? '' : 'none';
  document.getElementById('initControls').style.display = isDcc ? 'none' : '';
  document.getElementById('cA').placeholder = isDcc ? 'slots' : 'init+';
  document.getElementById('cB').placeholder = isDcc ? 'Evade' : 'HP';
  document.getElementById('roundLbl').textContent = st.round ? `Round ${st.round}` : 'Not started';
  const list = document.getElementById('list');
  const cs = st.combatants || [];

  if (isDcc) {
    const ph = st.round ? (st.phase || 1) : 0;
    document.getElementById('phases').innerHTML = PHASE_SHORT.map((p, i) =>
      `<div class="phase ${ph === i + 1 ? 'on' : ''}" onclick="act({action:'phase_set', value:${i + 1}})" title="${PHASES[i]}">${p}</div>`).join('');
    document.getElementById('phaseHint').textContent = ph ? `${PHASES[ph - 1]}: ${PHASE_HINT[ph - 1]}` : 'Mobs act first unless the crawlers surprised them (one free Action each).';
    document.getElementById('phaseBtn').textContent = !st.round ? 'Start round ▶' : (ph >= 5 ? 'Next round ▶' : 'Next phase ▶');
    const mobs = cs.filter(c => c.kind !== 'pc'), pcs = cs.filter(c => c.kind === 'pc');
    list.innerHTML = (cs.length ? '' : '<p class="muted">Add your party and the monsters at a campaign node using the bar below.</p>')
      + (mobs.length ? '<div class="group-title">Mobs &amp; Bosses</div>' + mobs.map(dccCard).join('') : '')
      + (pcs.length ? '<div class="group-title">Crawlers</div>' + pcs.map(dccCard).join('') : '');
  } else {
    document.getElementById('nextBtn').textContent = st.round ? 'Next ▶' : 'Start ▶';
    list.innerHTML = cs.length ? cs.map(c => initCard(c, c.cid === st.turn_cid)).join('')
      : '<p class="muted">Add your party and monsters, roll initiative, then press Start.</p>';
  }
}

poll(); loadNodes();
setInterval(poll, 1500);
</script>
</body>
</html>
"""
