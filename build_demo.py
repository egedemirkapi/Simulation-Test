"""Build simulation_demo.html — Bloomberg-terminal style, 500 agent profiles."""
import json, os

_HERE = os.path.dirname(os.path.abspath(__file__))
_CANDIDATES = [
    os.path.join(_HERE, "human-sim", "simulation-data.json"),
    "C:/Users/egede/Geco_Folder_1/frontend/public/simulation-data.json",
]
SIM_JSON = next((p for p in _CANDIDATES if os.path.exists(p)), _CANDIDATES[-1])
OUT = os.path.join(_HERE, "simulation_demo.html")

with open(SIM_JSON, encoding="utf-8") as f:
    raw = json.load(f)

DATA_JS = json.dumps(raw, ensure_ascii=False)

HTML = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gecko — Kriz Davranış Simülasyonu</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
*,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
:root{{
  --bg:#0a0a0a;--card:#111;--border:#1e1e1e;--border2:#2a2a2a;
  --text:#d4d4d4;--text2:#888;--text3:#555;
  --blue:#3b82f6;--green:#10b981;--red:#ef4444;--amber:#f59e0b;--purple:#8b5cf6;
  --q1:#c0392b;--q2:#e67e22;--q3:#d4ac0d;--q4:#27ae60;--q5:#1a8a4a;
  --constrained:#3b82f6;--free:#f97316;
}}
html,body{{height:100%;overflow:hidden;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif;font-size:13px}}
a{{color:inherit;text-decoration:none}}
button{{cursor:pointer;border:none;background:none;color:inherit;font:inherit}}

/* ── Layout ── */
#app{{display:flex;flex-direction:column;height:100vh}}
#topbar{{height:44px;border-bottom:1px solid var(--border);display:flex;align-items:center;padding:0 16px;gap:12px;flex-shrink:0;background:var(--bg)}}
#main{{display:flex;flex:1;overflow:hidden}}
#sidebar{{width:260px;flex-shrink:0;border-right:1px solid var(--border);display:flex;flex-direction:column;overflow:hidden}}
#content{{flex:1;overflow-y:auto;overflow-x:hidden}}

/* ── Topbar ── */
.logo{{display:flex;align-items:center;gap:7px}}
.logo-mark{{width:22px;height:22px;background:var(--green);border-radius:5px;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:11px;color:#000}}
.logo-name{{font-weight:700;font-size:13px;letter-spacing:-.02em}}
.topbar-sep{{width:1px;height:20px;background:var(--border2)}}
.topbar-title{{color:var(--text2);font-size:12px}}
.topbar-right{{margin-left:auto;display:flex;align-items:center;gap:8px}}
.badge{{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:3px;font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase}}
.badge-green{{background:rgba(16,185,129,.12);color:var(--green);border:1px solid rgba(16,185,129,.2)}}
.badge-blue{{background:rgba(59,130,246,.12);color:var(--blue);border:1px solid rgba(59,130,246,.2)}}
.badge-amber{{background:rgba(245,158,11,.12);color:var(--amber);border:1px solid rgba(245,158,11,.2)}}

/* ── Sidebar ── */
#sb-header{{padding:10px 12px;border-bottom:1px solid var(--border);flex-shrink:0}}
#sb-search{{width:100%;background:var(--card);border:1px solid var(--border2);border-radius:4px;padding:5px 9px;color:var(--text);font-size:12px;outline:none}}
#sb-search:focus{{border-color:var(--blue)}}
#sb-filters{{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}}
.filt{{padding:2px 6px;border-radius:3px;font-size:10px;font-weight:600;border:1px solid var(--border2);color:var(--text3);cursor:pointer;transition:all .1s}}
.filt.active{{border-color:var(--blue);color:var(--blue);background:rgba(59,130,246,.08)}}
#sb-sort{{display:flex;gap:4px;margin-top:6px}}
.sort-btn{{padding:2px 7px;border-radius:3px;font-size:10px;border:1px solid var(--border2);color:var(--text3);cursor:pointer}}
.sort-btn.active{{border-color:var(--text3);color:var(--text)}}
#sb-count{{font-size:10px;color:var(--text3);margin-top:4px}}

/* Virtual scroll */
#vscroll-wrap{{flex:1;overflow-y:auto;position:relative}}
#vscroll-inner{{position:relative}}
.agent-row{{position:absolute;left:0;right:0;height:52px;display:flex;align-items:center;gap:8px;padding:0 10px;cursor:pointer;border-bottom:1px solid var(--border);transition:background .1s}}
.agent-row:hover{{background:rgba(255,255,255,.03)}}
.agent-row.selected{{background:rgba(59,130,246,.08);border-right:2px solid var(--blue)}}
.ar-avatar{{width:34px;height:34px;border-radius:50%;overflow:hidden;flex-shrink:0;background:#1a1a1a}}
.ar-avatar img{{width:100%;height:100%;object-fit:cover}}
.ar-info{{flex:1;min-width:0}}
.ar-name{{font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.ar-meta{{font-size:10px;color:var(--text3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.ar-right{{display:flex;flex-direction:column;align-items:flex-end;gap:3px;flex-shrink:0}}
.ar-stress{{width:32px;height:3px;background:var(--border2);border-radius:2px;overflow:hidden}}
.ar-stress-fill{{height:100%;border-radius:2px}}
.q-dot{{width:8px;height:8px;border-radius:50%;flex-shrink:0}}

/* ── Content panels ── */
#pop-view, #agent-view{{padding:20px}}
#pop-view{{display:block}}
#agent-view{{display:none}}

/* ── Stat tiles ── */
.stat-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:10px;margin-bottom:20px}}
.stat-tile{{background:var(--card);border:1px solid var(--border);border-radius:6px;padding:12px 14px}}
.st-val{{font-size:22px;font-weight:800;font-family:'Courier New',monospace;line-height:1}}
.st-label{{font-size:10px;color:var(--text2);margin-top:4px;text-transform:uppercase;letter-spacing:.06em}}
.st-sub{{font-size:10px;color:var(--text3);margin-top:2px}}

/* ── Section headers ── */
.section-h{{font-size:11px;font-weight:700;color:var(--text2);text-transform:uppercase;letter-spacing:.08em;margin:20px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--border)}}

/* ── Data tables ── */
.dt{{width:100%;border-collapse:collapse;font-size:12px}}
.dt th{{text-align:left;font-size:10px;color:var(--text3);font-weight:600;padding:5px 8px;border-bottom:1px solid var(--border);text-transform:uppercase;letter-spacing:.05em}}
.dt td{{padding:6px 8px;border-bottom:1px solid var(--border);vertical-align:top;line-height:1.4}}
.dt tr:hover td{{background:rgba(255,255,255,.015)}}
.dt tr:last-child td{{border-bottom:none}}
.mono{{font-family:'Courier New',monospace;font-size:11px}}
.action-chip{{display:inline-flex;align-items:center;gap:3px;padding:2px 6px;border-radius:3px;font-size:10px;font-weight:700}}
.sev-bar{{display:inline-block;width:4px;height:12px;border-radius:1px;vertical-align:middle;margin-right:3px}}

/* ── Charts ── */
.chart-wrap{{background:var(--card);border:1px solid var(--border);border-radius:6px;padding:14px;margin-bottom:16px}}
.chart-title{{font-size:11px;font-weight:700;color:var(--text2);text-transform:uppercase;letter-spacing:.06em;margin-bottom:10px}}

/* ── Agent detail ── */
#agent-back{{display:flex;align-items:center;gap:6px;color:var(--text2);font-size:12px;cursor:pointer;margin-bottom:16px}}
#agent-back:hover{{color:var(--text)}}
.agent-hero{{display:flex;gap:16px;align-items:flex-start;margin-bottom:20px}}
.hero-avatar{{width:80px;height:80px;border-radius:50%;overflow:hidden;background:#1a1a1a;flex-shrink:0;border:2px solid var(--border2)}}
.hero-avatar img{{width:100%;height:100%}}
.hero-info{{flex:1}}
.hero-name{{font-size:20px;font-weight:800;line-height:1;margin-bottom:4px}}
.hero-occ{{font-size:13px;color:var(--text2);margin-bottom:8px}}
.hero-badges{{display:flex;gap:6px;flex-wrap:wrap}}

/* Profile grid */
.profile-grid{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:20px}}
.profile-card{{background:var(--card);border:1px solid var(--border);border-radius:6px;padding:12px}}
.pc-title{{font-size:10px;color:var(--text3);text-transform:uppercase;letter-spacing:.07em;font-weight:700;margin-bottom:8px}}
.pc-row{{display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;font-size:12px}}
.pc-key{{color:var(--text2)}}
.pc-val{{font-weight:600;font-family:'Courier New',monospace;font-size:11px}}
.pc-val.red{{color:var(--red)}}
.pc-val.green{{color:var(--green)}}
.pc-val.amber{{color:var(--amber)}}

/* Emotion face */
.emotion-face{{width:60px;height:60px;position:relative;flex-shrink:0}}

/* OCEAN bars */
.ocean-bar{{margin-bottom:6px}}
.ocean-label{{display:flex;justify-content:space-between;font-size:10px;color:var(--text2);margin-bottom:2px}}
.ocean-track{{height:4px;background:var(--border2);border-radius:2px;overflow:hidden}}
.ocean-fill{{height:100%;border-radius:2px;background:var(--blue);transition:width .5s}}

/* Key moments */
.moment-item{{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--border)}}
.moment-item:last-child{{border-bottom:none}}
.moment-tick{{font-size:10px;font-weight:700;font-family:monospace;color:var(--text3);width:40px;flex-shrink:0;padding-top:2px}}
.moment-content{{flex:1}}
.moment-label{{font-size:12px;font-weight:600;margin-bottom:2px}}
.moment-value{{font-size:11px;color:var(--text2)}}
.moment-dot{{width:8px;height:8px;border-radius:50%;flex-shrink:0;margin-top:4px}}

/* Stress level indicator */
.stress-ring{{display:inline-block;width:36px;height:36px;position:relative}}

/* Action reason tooltip */
.reason-text{{color:var(--text2);font-size:10px;line-height:1.4;max-width:300px}}

/* Two-col sections */
.two-col{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
@media(max-width:900px){{.two-col{{grid-template-columns:1fr}}}}
@media(max-width:700px){{.profile-grid{{grid-template-columns:1fr}}}}

/* Scrollbar */
::-webkit-scrollbar{{width:4px;height:4px}}
::-webkit-scrollbar-track{{background:transparent}}
::-webkit-scrollbar-thumb{{background:var(--border2);border-radius:2px}}
::-webkit-scrollbar-thumb:hover{{background:#333}}
</style>
</head>
<body>
<div id="app">

<!-- TOPBAR -->
<div id="topbar">
  <div class="logo">
    <div class="logo-mark">G</div>
    <span class="logo-name">Gecko</span>
  </div>
  <div class="topbar-sep"></div>
  <span class="topbar-title">Kriz Davranış Simülasyonu — Türkiye 2023</span>
  <div class="topbar-right">
    <span class="badge badge-green">&#x2022; WVS Tabanlı</span>
    <span class="badge badge-blue">500 Ajan</span>
    <span class="badge badge-amber">30 Hafta</span>
  </div>
</div>

<!-- MAIN -->
<div id="main">

  <!-- SIDEBAR -->
  <div id="sidebar">
    <div id="sb-header">
      <input id="sb-search" type="text" placeholder="Ajan ara..." oninput="filterAgents()">
      <div id="sb-filters">
        <button class="filt" data-filt="group:constrained" onclick="toggleFilt(this)">Kısıtlı</button>
        <button class="filt" data-filt="group:free" onclick="toggleFilt(this)">Serbest</button>
        <button class="filt" data-filt="q:1" onclick="toggleFilt(this)">Q1</button>
        <button class="filt" data-filt="q:2" onclick="toggleFilt(this)">Q2</button>
        <button class="filt" data-filt="q:3" onclick="toggleFilt(this)">Q3</button>
        <button class="filt" data-filt="q:4" onclick="toggleFilt(this)">Q4</button>
        <button class="filt" data-filt="q:5" onclick="toggleFilt(this)">Q5</button>
        <button class="filt" data-filt="protest" onclick="toggleFilt(this)">Protestocular</button>
        <button class="filt" data-filt="migrate" onclick="toggleFilt(this)">Göç Planı</button>
      </div>
      <div id="sb-sort">
        <button class="sort-btn active" data-sort="id" onclick="setSort(this)">ID</button>
        <button class="sort-btn" data-sort="stress" onclick="setSort(this)">Stres ↓</button>
        <button class="sort-btn" data-sort="savings" onclick="setSort(this)">Birikim ↓</button>
        <button class="sort-btn" data-sort="quintile" onclick="setSort(this)">Gelir</button>
      </div>
      <div id="sb-count"></div>
    </div>
    <div id="vscroll-wrap" onscroll="renderVisibleRows()">
      <div id="vscroll-inner"></div>
    </div>
  </div>

  <!-- CONTENT -->
  <div id="content">

    <!-- POPULATION VIEW -->
    <div id="pop-view">
      <div class="stat-grid" id="stat-grid"></div>
      <div class="two-col">
        <div>
          <div class="section-h">Haftalık Protesto Olasılığı</div>
          <div class="chart-wrap"><canvas id="protest-chart" height="140"></canvas></div>
          <div class="section-h">Duygusal Popülasyon Eğilimi</div>
          <div class="chart-wrap"><canvas id="emotion-chart" height="140"></canvas></div>
        </div>
        <div>
          <div class="section-h">Aksiyon Dağılımı — Kısıtlı vs Serbest</div>
          <div class="chart-wrap"><canvas id="action-chart" height="280"></canvas></div>
        </div>
      </div>
      <div class="section-h">Kriz Zaman Çizelgesi</div>
      <div class="chart-wrap" style="overflow-x:auto;padding:0">
        <table class="dt" id="crisis-table" style="min-width:600px">
          <thead>
            <tr>
              <th>Hafta</th><th>Olay</th><th>Enflasyon</th><th>İşsizlik</th>
              <th>Kısıtlı</th><th>Serbest</th>
            </tr>
          </thead>
          <tbody id="crisis-tbody"></tbody>
        </table>
      </div>
      <div class="section-h">Gelir Grubuna Göre Harcama Kesintisi (Kısıtlı)</div>
      <div class="chart-wrap"><canvas id="spending-chart" height="140"></canvas></div>
    </div>

    <!-- AGENT DETAIL VIEW -->
    <div id="agent-view">
      <div id="agent-back" onclick="showPopView()">&#8592; Tüm Ajanlar</div>
      <div id="agent-detail-inner"></div>
    </div>

  </div><!-- /content -->
</div><!-- /main -->
</div><!-- /app -->

<script>
const D = {DATA_JS};
const AGENTS = D.agents;
const Q_COLORS = {{1:'#c0392b',2:'#e67e22',3:'#d4ac0d',4:'#27ae60',5:'#1a8a4a'}};
const ACTION_COLORS = D.action_colors || {{}};
const ACTION_LABELS = D.action_labels_tr || {{}};
const ROW_H = 52;
let filteredAgents = [...AGENTS];
let activeFilts = new Set();
let currentSort = 'id';
let selectedId = null;
let charts = {{}};

// ── Virtual scroll ──────────────────────────────────────────────────────────
function renderVisibleRows() {{
  const wrap = document.getElementById('vscroll-wrap');
  const inner = document.getElementById('vscroll-inner');
  const total = filteredAgents.length;
  inner.style.height = (total * ROW_H) + 'px';
  const scrollTop = wrap.scrollTop;
  const viewH = wrap.clientHeight;
  const startIdx = Math.max(0, Math.floor(scrollTop / ROW_H) - 3);
  const endIdx = Math.min(total - 1, Math.ceil((scrollTop + viewH) / ROW_H) + 3);

  // Remove rows outside range
  [...inner.querySelectorAll('.agent-row')].forEach(el => {{
    const idx = parseInt(el.dataset.idx);
    if (idx < startIdx || idx > endIdx) el.remove();
  }});

  // Add rows in range
  const existing = new Set([...inner.querySelectorAll('.agent-row')].map(el => parseInt(el.dataset.idx)));
  for (let i = startIdx; i <= endIdx; i++) {{
    if (existing.has(i)) continue;
    const ag = filteredAgents[i];
    const row = document.createElement('div');
    row.className = 'agent-row' + (ag.id === selectedId ? ' selected' : '');
    row.dataset.idx = i;
    row.dataset.aid = ag.id;
    row.style.top = (i * ROW_H) + 'px';
    row.onclick = () => showAgent(ag.id);
    const qc = Q_COLORS[ag.quintile] || '#888';
    const stressPct = Math.round((ag.final_stress || 0) * 100);
    const stressColor = stressPct > 70 ? '#ef4444' : stressPct > 40 ? '#f59e0b' : '#10b981';
    const seed = ag.name.replace(/\\s+/g,'').replace(/[^a-zA-Z]/g,'');
    const protestCount = ag.action_strip.filter(s => s.action === 'PROTEST').length;
    const migrateFlag = ag.action_strip.some(s => s.action === 'PLAN_MIGRATE') ? '&#x2708;' : '';
    row.innerHTML = `
      <div class="ar-avatar"><img src="https://api.dicebear.com/9.x/adventurer/svg?seed=${{seed}}&radius=50" loading="lazy" alt=""></div>
      <div class="ar-info">
        <div class="ar-name">${{ag.name}} ${{migrateFlag}}</div>
        <div class="ar-meta">${{ag.occupation}} &bull; ${{ag.group === 'constrained' ? 'Kısıtlı' : 'Serbest'}}</div>
      </div>
      <div class="ar-right">
        <span style="font-size:9px;font-weight:700;color:${{qc}}">Q${{ag.quintile}}</span>
        <div class="ar-stress"><div class="ar-stress-fill" style="width:${{stressPct}}%;background:${{stressColor}}"></div></div>
        <span style="font-size:9px;color:#555">${{stressPct}}%</span>
      </div>`;
    inner.appendChild(row);
  }}
}}

function filterAgents() {{
  const q = document.getElementById('sb-search').value.toLowerCase().trim();
  filteredAgents = AGENTS.filter(ag => {{
    if (q && !ag.name.toLowerCase().includes(q) && !ag.occupation.toLowerCase().includes(q) && !ag.id.toLowerCase().includes(q)) return false;
    for (const f of activeFilts) {{
      if (f === 'group:constrained' && ag.group !== 'constrained') return false;
      if (f === 'group:free' && ag.group !== 'free') return false;
      if (f.startsWith('q:') && ag.quintile !== parseInt(f.slice(2))) return false;
      if (f === 'protest' && !ag.action_strip.some(s => s.action === 'PROTEST')) return false;
      if (f === 'migrate' && !ag.action_strip.some(s => s.action === 'PLAN_MIGRATE')) return false;
    }}
    return true;
  }});
  sortAgents();
  document.getElementById('sb-count').textContent = filteredAgents.length + ' / ' + AGENTS.length + ' ajan';
  document.getElementById('vscroll-wrap').scrollTop = 0;
  document.getElementById('vscroll-inner').innerHTML = '';
  renderVisibleRows();
}}

function sortAgents() {{
  if (currentSort === 'stress') filteredAgents.sort((a,b) => (b.final_stress||0) - (a.final_stress||0));
  else if (currentSort === 'savings') filteredAgents.sort((a,b) => (b.final_savings||0) - (a.final_savings||0));
  else if (currentSort === 'quintile') filteredAgents.sort((a,b) => a.quintile - b.quintile || a.id.localeCompare(b.id));
  else filteredAgents.sort((a,b) => a.id.localeCompare(b.id));
}}

function toggleFilt(btn) {{
  const f = btn.dataset.filt;
  if (activeFilts.has(f)) {{ activeFilts.delete(f); btn.classList.remove('active'); }}
  else {{ activeFilts.add(f); btn.classList.add('active'); }}
  filterAgents();
}}

function setSort(btn) {{
  document.querySelectorAll('.sort-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  currentSort = btn.dataset.sort;
  filterAgents();
}}

// ── Population view ─────────────────────────────────────────────────────────
function showPopView() {{
  document.getElementById('pop-view').style.display = 'block';
  document.getElementById('agent-view').style.display = 'none';
  selectedId = null;
  document.querySelectorAll('.agent-row').forEach(r => r.classList.remove('selected'));
}}

function buildPopView() {{
  // Stat tiles
  const constAgents = AGENTS.filter(a => a.group === 'constrained');
  const freeAgents = AGENTS.filter(a => a.group === 'free');
  const protesters = AGENTS.filter(a => a.action_strip.some(s => s.action === 'PROTEST'));
  const migrants = AGENTS.filter(a => a.action_strip.some(s => s.action === 'PLAN_MIGRATE'));
  const avgStress = AGENTS.reduce((s,a) => s + (a.final_stress||0), 0) / AGENTS.length;
  const avgSavings = AGENTS.reduce((s,a) => s + (a.final_savings||0), 0) / AGENTS.length;

  const stats = [
    {{val: AGENTS.length, label: 'Toplam Ajan', sub: constAgents.length + ' kısıtlı, ' + freeAgents.length + ' serbest', color: '#3b82f6'}},
    {{val: protesters.length, label: 'En Az 1 Protesto', sub: Math.round(protesters.length/AGENTS.length*100) + '% katılım oranı', color: '#ef4444'}},
    {{val: migrants.length, label: 'Göç Planladı', sub: Math.round(migrants.length/AGENTS.length*100) + '% göç eğilimi', color: '#f97316'}},
    {{val: Math.round(avgStress*100) + '%', label: 'Ort. Stres (Son Hafta)', sub: 'Tüm ajanlar ortalaması', color: avgStress > 0.6 ? '#ef4444' : '#f59e0b'}},
    {{val: Math.round(avgSavings).toLocaleString('tr-TR') + ' TL', label: 'Ort. Son Birikim', sub: 'Kısıtlı grup', color: '#10b981'}},
    {{val: D.meta.ticks, label: 'Simülasyon Haftası', sub: 'Türkiye 2023 krizi', color: '#888'}},
  ];
  const grid = document.getElementById('stat-grid');
  grid.innerHTML = stats.map(s => `
    <div class="stat-tile">
      <div class="st-val" style="color:${{s.color}}">${{s.val}}</div>
      <div class="st-label">${{s.label}}</div>
      <div class="st-sub">${{s.sub}}</div>
    </div>`).join('');

  // Crisis table
  const tbody = document.getElementById('crisis-tbody');
  tbody.innerHTML = D.crisis_timeline.map(t => {{
    const sev = Math.max(1, Math.min(10, t.event_severity || 1));
    const sevColor = sev > 7 ? '#ef4444' : sev > 4 ? '#f59e0b' : '#10b981';
    const ca = t.constrained_top_action || 'NO_CHANGE';
    const fa = t.free_top_action || 'NO_CHANGE';
    return `<tr>
      <td class="mono">Hf. ${{t.tick}}</td>
      <td style="max-width:250px;font-size:11px;color:#aaa">${{t.event || '—'}}</td>
      <td class="mono" style="color:${{t.inflation > 2 ? '#ef4444' : t.inflation > 1.5 ? '#f59e0b' : '#10b981'}}">${{t.inflation}}x</td>
      <td class="mono">${{t.unemployment}}%</td>
      <td><span class="action-chip" style="background:${{ACTION_COLORS[ca]}}22;color:${{ACTION_COLORS[ca]}}">${{ACTION_LABELS[ca] || ca}}</span></td>
      <td><span class="action-chip" style="background:${{ACTION_COLORS[fa]}}22;color:${{ACTION_COLORS[fa]}}">${{ACTION_LABELS[fa] || fa}}</span></td>
    </tr>`;
  }}).join('');

  buildCharts();
}}

function buildCharts() {{
  // Protest curve
  const pc = D.protest_probability_curve || [];
  if (pc.length && !charts.protest) {{
    const ctx = document.getElementById('protest-chart').getContext('2d');
    charts.protest = new Chart(ctx, {{
      type: 'line',
      data: {{
        labels: pc.map(p => 'Hf.' + p.tick),
        datasets: [{{
          label: 'Kısıtlı',
          data: pc.map(p => +(p.constrained*100).toFixed(2)),
          borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,.08)',
          fill: true, tension: 0.4, pointRadius: 2, borderWidth: 1.5,
        }}, {{
          label: 'Serbest',
          data: pc.map(p => +(p.free*100).toFixed(2)),
          borderColor: '#f97316', backgroundColor: 'rgba(249,115,22,.06)',
          fill: true, tension: 0.4, pointRadius: 2, borderWidth: 1.5,
        }}]
      }},
      options: chartOpts('% Protesto')
    }});
  }}

  // Emotion trajectory
  const em = D.emotional_population_trajectory || {{}};
  const ticks = Object.keys(em).sort((a,b) => +a - +b);
  if (ticks.length && !charts.emotion) {{
    const ctx = document.getElementById('emotion-chart').getContext('2d');
    charts.emotion = new Chart(ctx, {{
      type: 'line',
      data: {{
        labels: ticks.map(t => 'Hf.' + t),
        datasets: [
          {{label:'Korku', data: ticks.map(t => +((em[t].fear||0)*100).toFixed(1)), borderColor:'#ef4444', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
          {{label:'Öfke', data: ticks.map(t => +((em[t].anger||0)*100).toFixed(1)), borderColor:'#f59e0b', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
          {{label:'Umut', data: ticks.map(t => +((em[t].hope||0)*100).toFixed(1)), borderColor:'#10b981', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
          {{label:'Çaresizlik', data: ticks.map(t => +((em[t].desperation||0)*100).toFixed(1)), borderColor:'#8b5cf6', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
        ]
      }},
      options: chartOpts('%')
    }});
  }}

  // Action distribution (horizontal bar)
  const ad = D.action_distribution || {{}};
  if (ad.constrained && !charts.action) {{
    const actions = Object.keys(ad.constrained).slice(0,8);
    const ctx = document.getElementById('action-chart').getContext('2d');
    charts.action = new Chart(ctx, {{
      type: 'bar',
      data: {{
        labels: actions.map(a => ACTION_LABELS[a] || a),
        datasets: [
          {{label:'Kısıtlı', data: actions.map(a => ad.constrained[a]||0), backgroundColor: '#3b82f688', borderColor:'#3b82f6', borderWidth:1}},
          {{label:'Serbest', data: actions.map(a => (ad.free||{{}})[a]||0), backgroundColor: '#f9731688', borderColor:'#f97316', borderWidth:1}},
        ]
      }},
      options: {{
        ...chartOpts('%'), indexAxis: 'y',
        plugins: {{legend: {{position:'top', labels: {{color:'#888', font:{{size:10}}}}}}}}
      }}
    }});
  }}

  // Spending by quintile
  const sp = D.spending_by_quintile || {{}};
  const sc = sp.constrained || {{}};
  if (Object.keys(sc).length && !charts.spending) {{
    const qs = ['Q1','Q2','Q3','Q4','Q5'].filter(q => sc[q]);
    const cutTypes = ['CUT_FOOD','CUT_TRANSPORT','CUT_OTHER'];
    const ctx = document.getElementById('spending-chart').getContext('2d');
    charts.spending = new Chart(ctx, {{
      type: 'bar',
      data: {{
        labels: qs,
        datasets: cutTypes.map(ct => ({{
          label: ACTION_LABELS[ct] || ct,
          data: qs.map(q => (sc[q]||{{}})[ct]||0),
          backgroundColor: ACTION_COLORS[ct] + '99',
          borderColor: ACTION_COLORS[ct],
          borderWidth: 1,
        }}))
      }},
      options: {{ ...chartOpts('%'), plugins: {{ legend: {{ position:'top', labels: {{ color:'#888', font:{{size:10}} }} }} }} }}
    }});
  }}
}}

function chartOpts(yLabel) {{
  return {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{ legend: {{ display: false }} }},
    scales: {{
      x: {{ ticks: {{ color:'#555', font:{{size:9}} }}, grid: {{ color:'#1a1a1a' }} }},
      y: {{ ticks: {{ color:'#555', font:{{size:9}} }}, grid: {{ color:'#1a1a1a' }}, title: {{ display:!!yLabel, text:yLabel, color:'#555', font:{{size:9}} }} }},
    }}
  }};
}}

// ── Agent detail view ────────────────────────────────────────────────────────
function showAgent(aid) {{
  const ag = AGENTS.find(a => a.id === aid);
  if (!ag) return;
  selectedId = aid;

  // Highlight in sidebar
  document.querySelectorAll('.agent-row').forEach(r => {{
    r.classList.toggle('selected', r.dataset.aid === aid);
  }});

  document.getElementById('pop-view').style.display = 'none';
  document.getElementById('agent-view').style.display = 'block';
  document.getElementById('content').scrollTop = 0;

  const p = ag.profile;
  const qc = Q_COLORS[ag.quintile] || '#888';
  const seed = ag.name.replace(/\\s+/g,'').replace(/[^a-zA-Z]/g,'');
  const stressPct = Math.round((ag.final_stress||0)*100);
  const stressColor = stressPct > 70 ? '#ef4444' : stressPct > 40 ? '#f59e0b' : '#10b981';
  const ocean = p.ocean || {{}};
  const finalEm = ag.final_emotion || {{}};

  // Protest and migration counts
  const protestTicks = ag.action_strip.filter(s => s.action === 'PROTEST').map(s => s.tick);
  const migrateTicks = ag.action_strip.filter(s => s.action === 'PLAN_MIGRATE').map(s => s.tick);

  // Financial summary
  const incomeMonthly = p.monthly_income_tl || 0;
  const incomeWeekly = Math.round(incomeMonthly / 4.33);
  const rentMonthly = p.monthly_rent_tl || 0;
  const foodFloor = p.food_floor_weekly_tl || 500;
  const finalSavings = ag.final_savings || 0;
  const initSavings = ag.savings_history && ag.savings_history[0] || 0;
  const savingsChange = finalSavings - initSavings;

  // Housing label
  const housingLabels = {{own:'Ev Sahibi', rent:'Kiracı', family:'Aile Evi'}};

  // Education
  const eduLabels = {{primary:'İlkokul', secondary:'Lise', university:'Üniversite', postgrad:'Lisansüstü'}};

  // Location
  const locLabels = {{urban:'Şehir', rural:'Kırsal', suburban:'Banliyö'}};

  const inner = document.getElementById('agent-detail-inner');
  inner.innerHTML = `
  <div class="agent-hero">
    <div class="hero-avatar"><img src="https://api.dicebear.com/9.x/adventurer/svg?seed=${{seed}}&radius=50" alt="${{ag.name}}"></div>
    <div class="hero-info">
      <div class="hero-name">${{ag.name}}</div>
      <div class="hero-occ">${{ag.occupation}} &bull; ${{p.age}} yaşında &bull; ${{p.gender === 'female' ? 'Kadın' : 'Erkek'}}</div>
      <div class="hero-badges">
        <span class="badge" style="background:${{qc}}22;color:${{qc}};border-color:${{qc}}44">Gelir Q${{ag.quintile}}</span>
        <span class="badge" style="background:${{ag.group==='constrained'?'#3b82f622':'#f9731622'}};color:${{ag.group==='constrained'?'#3b82f6':'#f97316'}};border-color:${{ag.group==='constrained'?'#3b82f644':'#f9731644'}}">${{ag.group==='constrained'?'Kısıtlı':'Serbest'}}</span>
        ${{protestTicks.length ? `<span class="badge" style="background:#ef444422;color:#ef4444;border-color:#ef444444">&#x1F4E3; ${{protestTicks.length}} Hafta Protesto</span>` : ''}}
        ${{migrateTicks.length ? `<span class="badge" style="background:#f9731622;color:#f97316;border-color:#f9731644">&#x2708; Göç Planı</span>` : ''}}
        ${{p.has_health_condition ? `<span class="badge" style="background:#ef444422;color:#ef4444;border-color:#ef444444">Sağlık Sorunu</span>` : ''}}
      </div>
    </div>
    <div style="text-align:center;flex-shrink:0">
      <div style="font-size:28px;line-height:1">${{getEmotionFace(finalEm)}}</div>
      <div style="font-size:9px;color:#555;margin-top:3px">${{getEmotionLabel(finalEm)}}</div>
      <div style="margin-top:6px;font-size:10px;color:${{stressColor}};font-weight:700;font-family:monospace">${{stressPct}}% stres</div>
    </div>
  </div>

  <div class="profile-grid">
    <!-- Hane Bilgisi -->
    <div class="profile-card">
      <div class="pc-title">&#x1F3E0; Hane Durumu</div>
      <div class="pc-row"><span class="pc-key">Hane büyüklüğü</span><span class="pc-val">${{p.household_size}} kişi</span></div>
      <div class="pc-row"><span class="pc-key">Çocuk sayısı</span><span class="pc-val">${{p.n_children}}</span></div>
      <div class="pc-row"><span class="pc-key">Yaşlı bağımlı</span><span class="pc-val">${{p.n_elderly}}</span></div>
      <div class="pc-row"><span class="pc-key">Oturma</span><span class="pc-val">${{housingLabels[p.housing]||p.housing}}</span></div>
      ${{rentMonthly > 0 ? `<div class="pc-row"><span class="pc-key">Aylık kira</span><span class="pc-val amber">${{rentMonthly.toLocaleString('tr-TR')}} TL</span></div>` : ''}}
      <div class="pc-row"><span class="pc-key">Gıda tabanı/hafta</span><span class="pc-val red">${{foodFloor.toLocaleString('tr-TR')}} TL</span></div>
      <div class="pc-row"><span class="pc-key">Konum</span><span class="pc-val">${{locLabels[p.location]||p.location}}</span></div>
      <div class="pc-row"><span class="pc-key">Eğitim</span><span class="pc-val">${{eduLabels[p.education]||p.education}}</span></div>
    </div>

    <!-- Mali Durum -->
    <div class="profile-card">
      <div class="pc-title">&#x1F4B0; Mali Tablo</div>
      <div class="pc-row"><span class="pc-key">Aylık gelir</span><span class="pc-val green">${{incomeMonthly.toLocaleString('tr-TR')}} TL</span></div>
      <div class="pc-row"><span class="pc-key">Haftalık gelir</span><span class="pc-val">${{incomeWeekly.toLocaleString('tr-TR')}} TL</span></div>
      <div class="pc-row"><span class="pc-key">Başlangıç birikimi</span><span class="pc-val">${{Math.round(initSavings).toLocaleString('tr-TR')}} TL</span></div>
      <div class="pc-row"><span class="pc-key">Son birikim</span><span class="pc-val ${{finalSavings < 0 ? 'red' : 'green'}}">${{Math.round(finalSavings).toLocaleString('tr-TR')}} TL</span></div>
      <div class="pc-row"><span class="pc-key">30 haftalık değişim</span><span class="pc-val ${{savingsChange < 0 ? 'red' : 'green'}}">${{savingsChange >= 0 ? '+' : ''}}${{Math.round(savingsChange).toLocaleString('tr-TR')}} TL</span></div>
      <div class="pc-row"><span class="pc-key">Kriz deneyimi</span><span class="pc-val">${{p.crisis_experience_count}} önceki kriz</span></div>
    </div>

    <!-- Psikolojik Profil -->
    <div class="profile-card">
      <div class="pc-title">&#x1F9E0; Psikolojik Profil</div>
      <div class="pc-row"><span class="pc-key">Kurumsal güven</span><span class="pc-val" style="color:${{p.institutional_trust > 0.5 ? '#10b981' : '#ef4444'}}">${{Math.round((p.institutional_trust||0.5)*100)}}%</span></div>
      <div class="pc-row"><span class="pc-key">Kayıp kaçınması (λ)</span><span class="pc-val">${{(p.loss_aversion_lambda||2.25).toFixed(2)}}</span></div>
      <div class="pc-row"><span class="pc-key">Granovetter eşiği</span><span class="pc-val">${{Math.round((p.granovetter_threshold||0.5)*100)}}%</span></div>
      <div style="margin-top:8px">
        ${{['O','C','E','A','N'].map((trait,i) => {{
          const keys = ['openness','conscientiousness','extraversion','agreeableness','neuroticism'];
          const labels = ['Açıklık','Sorumluluk','Dışadönüklük','Uyumluluk','Nevrotizm'];
          const val = ocean[keys[i]] || 0;
          return `<div class="ocean-bar">
            <div class="ocean-label"><span>${{labels[i]}}</span><span>${{Math.round(val*100)}}%</span></div>
            <div class="ocean-track"><div class="ocean-fill" style="width:${{Math.round(val*100)}}%"></div></div>
          </div>`;
        }}).join('')}}
      </div>
    </div>

    <!-- Son Duygusal Hal -->
    <div class="profile-card">
      <div class="pc-title">&#x1F4CA; Son Duygusal Hal (Hafta 30)</div>
      <div class="pc-row"><span class="pc-key">Korku</span><span class="pc-val red">${{Math.round((finalEm.fear||0)*100)}}%</span></div>
      <div class="pc-row"><span class="pc-key">Öfke</span><span class="pc-val amber">${{Math.round((finalEm.anger||0)*100)}}%</span></div>
      <div class="pc-row"><span class="pc-key">Umut</span><span class="pc-val green">${{Math.round((finalEm.hope||0)*100)}}%</span></div>
      <div class="pc-row"><span class="pc-key">Çaresizlik</span><span class="pc-val" style="color:#8b5cf6">${{Math.round((finalEm.desperation||0)*100)}}%</span></div>
      <div style="margin-top:10px">
        <div style="font-size:10px;color:#555;margin-bottom:4px">En çok yapılan aksiyonlar</div>
        ${{(ag.top_actions||[]).slice(0,3).map(ta => `
          <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px">
            <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${{ta.color}};flex-shrink:0"></span>
            <span style="font-size:11px;flex:1">${{ta.label||ta.action}}</span>
            <span style="font-size:10px;font-family:monospace;color:#555">${{ta.count}}x</span>
          </div>`).join('')}}
      </div>
    </div>
  </div>

  <!-- Charts -->
  <div class="two-col">
    <div>
      <div class="section-h">Birikim Değişimi — 30 Hafta</div>
      <div class="chart-wrap"><canvas id="ag-savings-chart" height="140"></canvas></div>
    </div>
    <div>
      <div class="section-h">Stres Seviyesi — 30 Hafta</div>
      <div class="chart-wrap"><canvas id="ag-stress-chart" height="140"></canvas></div>
    </div>
  </div>

  <div class="section-h">Duygusal Yay — 30 Hafta</div>
  <div class="chart-wrap"><canvas id="ag-emotion-chart" height="140"></canvas></div>

  ${{ag.key_moments && ag.key_moments.length ? `
  <div class="section-h">Kilit Anlar</div>
  <div class="chart-wrap">
    ${{ag.key_moments.map(m => {{
      const dotColor = m.type==='protest'?'#ef4444':m.type==='migration'?'#f97316':m.type==='stress_spike'?'#f59e0b':m.type==='savings_drop'?'#ef4444':'#10b981';
      return `<div class="moment-item">
        <div class="moment-tick">Hf.${{m.tick}}</div>
        <div class="moment-dot" style="background:${{dotColor}}"></div>
        <div class="moment-content">
          <div class="moment-label">${{m.label}}</div>
          <div class="moment-value">${{m.value}}</div>
        </div>
      </div>`;
    }}).join('')}}
  </div>` : ''}}

  <div class="section-h">30 Haftalık Karar Tablosu</div>
  <div class="chart-wrap" style="padding:0;overflow-x:auto">
    <table class="dt">
      <thead><tr>
        <th>Hafta</th><th>Karar</th><th>Birikim</th><th>Stres</th><th>Açıklama</th>
      </tr></thead>
      <tbody>
        ${{ag.action_strip.map(s => {{
          const ac = s.action || 'NO_CHANGE';
          const color = ACTION_COLORS[ac] || '#888';
          const label = ACTION_LABELS[ac] || ac;
          const stressW = Math.round((s.stress||0)*100);
          const stressC = stressW > 70 ? '#ef4444' : stressW > 40 ? '#f59e0b' : '#10b981';
          return `<tr>
            <td class="mono" style="color:#555">Hf.${{s.tick}}</td>
            <td><span class="action-chip" style="background:${{color}}22;color:${{color}}">${{label}}</span></td>
            <td class="mono" style="color:${{(s.savings_tl||0) < 0 ? '#ef4444' : '#aaa'}}">${{Math.round(s.savings_tl||0).toLocaleString('tr-TR')}} TL</td>
            <td class="mono" style="color:${{stressC}}">${{stressW}}%</td>
            <td class="reason-text">${{(s.reason||'').slice(0,160)}}</td>
          </tr>`;
        }}).join('')}}
      </tbody>
    </table>
  </div>
  `;

  // Build agent charts
  buildAgentCharts(ag);
}}

function buildAgentCharts(ag) {{
  // Destroy old
  ['ag-savings-chart','ag-stress-chart','ag-emotion-chart'].forEach(id => {{
    if (charts[id]) {{ charts[id].destroy(); delete charts[id]; }}
  }});

  const tLabels = ag.savings_history.map((_,i) => 'Hf.'+(i+1));

  // Savings
  const ctxS = document.getElementById('ag-savings-chart');
  if (ctxS) {{
    charts['ag-savings-chart'] = new Chart(ctxS.getContext('2d'), {{
      type: 'line',
      data: {{
        labels: tLabels,
        datasets: [{{
          label: 'Birikim (TL)',
          data: ag.savings_history.map(v => Math.round(v)),
          borderColor: '#10b981', backgroundColor: 'rgba(16,185,129,.07)',
          fill: true, tension: 0.3, pointRadius: 1, borderWidth: 1.5,
        }}]
      }},
      options: chartOpts('TL')
    }});
  }}

  // Stress
  const ctxSt = document.getElementById('ag-stress-chart');
  if (ctxSt) {{
    charts['ag-stress-chart'] = new Chart(ctxSt.getContext('2d'), {{
      type: 'line',
      data: {{
        labels: tLabels,
        datasets: [{{
          label: 'Stres',
          data: ag.stress_history.map(v => +(v*100).toFixed(1)),
          borderColor: '#ef4444', backgroundColor: 'rgba(239,68,68,.07)',
          fill: true, tension: 0.3, pointRadius: 1, borderWidth: 1.5,
        }}]
      }},
      options: chartOpts('%')
    }});
  }}

  // Emotion arc
  const em = ag.emotional_arc || [];
  if (em.length) {{
    const ctxE = document.getElementById('ag-emotion-chart');
    if (ctxE) {{
      charts['ag-emotion-chart'] = new Chart(ctxE.getContext('2d'), {{
        type: 'line',
        data: {{
          labels: em.map(e => 'Hf.'+e.tick),
          datasets: [
            {{label:'Korku', data:em.map(e => +(e.fear*100).toFixed(1)), borderColor:'#ef4444', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
            {{label:'Öfke', data:em.map(e => +(e.anger*100).toFixed(1)), borderColor:'#f59e0b', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
            {{label:'Umut', data:em.map(e => +(e.hope*100).toFixed(1)), borderColor:'#10b981', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
            {{label:'Çaresizlik', data:em.map(e => +((e.desperation||0)*100).toFixed(1)), borderColor:'#8b5cf6', fill:false, tension:0.4, pointRadius:1, borderWidth:1.5}},
          ]
        }},
        options: {{...chartOpts('%'), plugins: {{legend: {{position:'top', labels: {{color:'#888', font:{{size:10}}}}}}}}}}
      }});
    }}
  }}
}}

// ── Helpers ──────────────────────────────────────────────────────────────────
function getEmotionFace(em) {{
  const fear = em.fear || 0;
  const anger = em.anger || 0;
  const hope = em.hope || 0;
  const desp = em.desperation || 0;
  if (desp > 0.5) return '&#x1F62D;'; // crying
  if (fear > 0.5) return '&#x1F628;'; // fearful
  if (anger > 0.4) return '&#x1F620;'; // angry
  if (hope > 0.5) return '&#x1F60A;'; // happy
  if (fear > 0.3 || desp > 0.3) return '&#x1F615;'; // confused/worried
  if (hope > 0.3) return '&#x1F610;'; // neutral-positive
  return '&#x1F614;'; // pensive/tired
}}

function getEmotionLabel(em) {{
  const fear = em.fear || 0;
  const anger = em.anger || 0;
  const hope = em.hope || 0;
  const desp = em.desperation || 0;
  if (desp > 0.5) return 'Çaresiz';
  if (fear > 0.5) return 'Korkmuş';
  if (anger > 0.4) return 'Öfkeli';
  if (hope > 0.5) return 'Umutlu';
  if (fear > 0.3) return 'Endişeli';
  return 'Yorgun';
}}

// ── Init ─────────────────────────────────────────────────────────────────────
window.addEventListener('DOMContentLoaded', () => {{
  // Initial agent list
  filterAgents();
  buildPopView();

  // Observer for virtual scroll resize
  new ResizeObserver(renderVisibleRows).observe(document.getElementById('vscroll-wrap'));
}});
</script>
</body>
</html>"""

with open(OUT, "w", encoding="utf-8") as f:
    f.write(HTML)

print(f"Built {OUT}")
print(f"  Agents in data: {len(raw['agents'])}")
print(f"  Ticks: {raw['meta']['ticks']}")
