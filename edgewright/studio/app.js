import { openPlanner, portrait } from './planner.js';
import { Board, adapt, layerColor, layerName } from './board.js';
import { graph, flowViewport } from './flow.js';
const $ = (id) => document.getElementById(id);
const paths = {
  undo: 'M9 5L3 11l6 6M4 11h10a6 6 0 0 1 6 6v2',
  redo: 'M15 5l6 6-6 6m5-6H10a6 6 0 0 0-6 6v2',
  moon: 'M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z',
  sun: 'M17 12a5 5 0 1 0-10 0 5 5 0 0 0 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4',
  split: 'M3 12h4c5 0 5-7 10-7h4m-4-4 4 4-4 4M7 12c5 0 5 7 10 7h4m-4-4 4 4-4 4',
  merge: 'M3 5h3c5 0 5 7 10 7h5m-4-4 4 4-4 4M3 19h3c5 0 5-7 10-7',
  shield: 'M12 2 3 6v6c0 5 5 8 9 10 4-2 9-5 9-10V6ZM8 12l3 3 5-6',
  back: 'M20 12H4m6-6-6 6 6 6',
  tasks: 'M8 4H4v17h16V4h-4M8 2h8v5H8ZM8 12h8m-8 4h6',
  architect: 'M8 3h8v5H8zM12 8v4M5 16v-4h14v4M2 16h6v5H2zM16 16h6v5h-6z',
  board: 'M4 3h16v18H4zM8 7h8v7H8zM8 18h2m4 0h2',
  chip: 'M5 5h14v14H5zM9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  team: 'M15 21v-2c0-3-2-5-6-5s-6 2-6 5v2M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8m7-7a4 4 0 0 1 0 7m1 5q4 1 4 6',
  bolt: 'M14 2 4 14h7l-1 8 10-13h-7l1-7Z',
  add: 'M5 12h14M12 5v14',
  down: 'm6 9 6 6 6-6',
  right: 'm9 6 6 6-6 6',
  play: 'm7 4 13 8-13 8Z',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  close: 'm6 6 12 12M6 18 18 6',
  cursor: 'M4 3 21 11l-7 2-3 7Z',
  layers: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  fit: 'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6M8 8h8v8H8z',
  minus: 'M5 12h14',
  grid: 'M4 4h16v16H4zM4 12h16M12 4v16',
  upload: 'M12 16V3m-6 6 6-6 6 6M4 16v5h16v-5',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 3l-1 1v1m0 3v.2',
  terminal: 'M3 4h18v16H3zM7 9l3 3-3 3m6 0h4',
  folder: 'M3 5h7l2 2h9v12H3z',
  check: 'm4 12 5 5L20 6',
  ok: 'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M7 12l3 3 7-7',
  issue: 'M12 3 2 21h20ZM12 9v5m0 3v.2',
  list: 'M9 5h12M9 12h12M9 19h12M3 5h1m-1 7h1m-1 7h1',
  link: 'M2 7h6l8 10h6M8 7h8l3-4M5 15h4m7-8v2',
  net: 'M2 17h6V7h8v10h6M2 15v4m20-4v4M6 5h4v4H6zm8 0h4v4h-4z',
  box: 'm3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M8 4l9 5',
  history: 'M3 10a9 9 0 1 1 1 7M3 4v6h6m3-3v6l4 2',
  eye: 'M2 12q10-16 20 0-10 16-20 0Zm7 0a3 3 0 1 0 6 0 3 3 0 0 0-6 0',
  file: 'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6m-6 4h6',
  search: 'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0m-2 6 5 5',
  save: 'M4 3h12l4 4v14H4ZM8 3v6h8V3M8 21v-7h8v7',
  refresh: 'M21 10a9 9 0 0 0-16-4L3 9m0-6v6h6m-6 5a9 9 0 0 0 16 4l2-3m0 6v-6h-6',
  pause: 'M8 5v14m8-14v14',
  edit: 'M4 16 17 3l4 4L8 20H4zm10-10 4 4',
  wand: 'm4 18 12-12 3 3L7 21zM13 9l3 3M5 2v6M2 5h6m11 10v6m-3-3h6',
  knob: 'M3 7h5m4 0h9M3 17h11m4 0h3M8 5h4v4H8zm6 10h4v4h-4z',
  download: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  chart: 'M3 12h4l3-8 4 16 3-8h4',
};
const ic = (name, size = 16) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name] || paths.chip}"/></svg>`;
const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const clip = (t, n = 45) => esc((t || '').length > n ? t.slice(0, n) + '…' : t);
const title = (t, side = '') => `<div class="sect"><b>${esc(t)}</b>${side}</div>`;
const tag = (t, c = '') => `<span class="tag ${c}">${esc(t)}</span>`;
const btn = (op, icon, label, v = '', cls = '', hint = '') =>
  `<button type="button" class="${cls}" data-op="${op}" data-v="${esc(v)}" title="${esc(hint || label)}" aria-label="${esc(hint || label)}">${icon ? ic(icon) : ''}${label ? `<span>${esc(label)}</span>` : ''}</button>`;
const ico = (op, icon, hint, v = '', cls = '') => btn(op, icon, '', v, 'square ' + cls, hint);
const info = (name, val) =>
  `<div class="kv"><span>${esc(name)}</span><strong>${esc(val ?? '—')}</strong></div>`;
const field = (name, label, input) =>
  `<label class="field"><span>${esc(label)}</span>${input || `<input name="${name}" required autocomplete="off">`}</label>`;
const opt = (v, label, selected = false) =>
  `<option value="${esc(v)}" ${selected ? 'selected' : ''}>${esc(label)}</option>`;
const viewJson = (v) => `<pre>${esc(JSON.stringify(v, null, 2))}</pre>`;
const msg = (t) => `<p class="quiet">${esc(t)}</p>`;
const time = (t) => new Date(1000 * t).toLocaleTimeString('zh-CN', { hour12: false });
const stateText = {
  superseded: '已换版',
  pass: '通过',
  block: '检查未通过',
  info: '已交付',
  review: '待复核',
  done: '完成',
  failed: '运行失败',
  queued: '待处理',
  running: '执行中',
  accepted: '已接收',
};
const eventsText = {
  constraint: '设计约束',
  staff: '研发分工',
  new: '加入团队',
  profile: '模型变更',
  'project-progress': '项目状态',
  adopt: '采用提案',
  plan: '排程',
  input: '输入修订',
  assign: '工单分派',
  done: '交付',
  running: '执行',
  failed: '异常',
  pause: '暂停',
  resume: '恢复',
  accepted: '接收',
  requeued: '重排',
  note: '笔记',
  demo: '示例',
  wish: '产品需求',
  specialize: '新岗位',
};
const currentJob = (t) => t.state !== 'superseded' && t.active !== false;
const state = (t) => t.decision || t.verdict || t.state;
function needsRevision(t, projectId, group = collection(S)) {
  const outcome = group?.progress?.review_outcomes?.[projectId]?.[t.id];
  return t.state === 'done' && t.verdict === 'review' && !t.decision &&
    outcome?.outcome === 'revise' && outcome.run === t.run;
}
function status(t, projectId = S.project) {
  if (t.historical) return tag('历史已隔离', 'muted');
  if (t.route_waiting && currentJob(t)) return tag(t.action === 'place' ? '布局未放行' : '布线未放行', 'review');
  if (needsRevision(t, projectId)) return tag('需修订', 'review');
  return tag(stateText[state(t)], state(t));
}
const roleIcon = (r) =>
  ({
    architect: 'architect',
    components: 'chip',
    library: 'grid',
    mechanical: 'box',
    assembly: 'box',
    layout: 'board',
    routing: 'net',
    power: 'bolt',
    review: 'ok',
    firmware: 'terminal',
    embedded: 'terminal',
    sourcing: 'list',
    product: 'wand',
    analog: 'chart',
    test: 'chart',
    rf: 'chart',
    simulation: 'chart',
    schematic: 'link',
    manufacturing: 'layers',
  })[r] || 'chip';
const stateClass = (t) => currentJob(t) && (['failed', 'block'].includes(t.state) || t.verdict === 'block');
const boardName = { pcb: 'PCB 版图', page: '原理图', place: '布局提案' };
const schematicSourceText = {
  native: '嘉立创原图',
  geometry: '几何示意 · 尚无原图',
  filtered: '几何示意 · 已切换显示项',
  unavailable: '几何示意 · 原图加载失败',
  loading: '几何示意 · 原图加载中',
};
const fmt = (n) => (Number.isFinite(n) ? n.toFixed(3) : '—');
const [startupKey, startupView, startupProject] = location.hash.slice(1).split('/');
let sessionToken = startupKey || sessionStorage.getItem('ew-key') || '';
if (location.hash) {
  sessionStorage.setItem('ew-key', sessionToken);
  history.replaceState({}, '', location.pathname);
}
let showFlow = false;
const flow = flowViewport($('flow'), (scale, minimum, maximum) => {
  const readout = $('flow-scale');
  if (!readout) return;
  readout.textContent = (scale * 100).toFixed(scale < 0.1 ? 1 : 0) + '%';
  $('tools').querySelector('[data-op="flow-zoom"][data-v="0.8"]').disabled = scale <= minimum;
  $('tools').querySelector('[data-op="flow-zoom"][data-v="1.25"]').disabled = scale >= maximum;
});
let S,
  project = sessionStorage.getItem('ew-project') || '',
  mode = 'work',
  source = '',
  tab = 'tasks',
  sequence = 0,
  renderKey = '',
  activeTask = 0,
  agentFilter = '',
  noticeTimer,
  loading = 0,
  report = null,
  modalAction,
  latestDoc = null,
  selectedRole = '',
  cli = { session: '', probe: null, tree: null, snapshot: null, report: null },
  polling = false,
  pollTimer,
  pollInterrupted = false;
const modal = $('modal');
const current = () => S.agents.find((a) => a.id === agentFilter);
const agentName = (id) => S.agents.find((a) => a.id === id)?.name || id;
const host = { id: 'host', provider: 'host', model: 'MCP', ready: true };
const models = () => (S.models?.length ? S.models : [host]);
const binding = (agent) => {
  const id = S.agents.find((a) => a.id === agent)?.profile || 'host';
  return models().find((m) => m.id === id) || { id, ready: false, reason: '找不到此配置，请重新绑定。' };
};
const modelName = (m) =>
  m.provider === 'host'
    ? '桌面宿主 · MCP'
    : m.provider === 'codex'
      ? 'Codex CLI'
      : [m.id, m.model].filter(Boolean).join(' · ');
const authorized = (m) => m.enabled ?? S.model_enabled;
const runnable = (m) => m.provider !== 'host' && m.ready && authorized(m);
const accessLabel = (m) => {
  if (!m.ready) return '待配置';
  if (m.provider === 'host') return '宿主领取';
  return authorized(m) ? '逐单确认' : '未授权';
};
function modelHint(m) {
  if (!m.ready) return m.reason || '请先在本机完成配置。';
  if (m.provider === 'host') return '由 Codex、Antigravity 等已接入 MCP 的客户端领取研判工单。';
  if (!authorized(m))
    return (
      '本次启动未授权该接入。请保留原工作目录，使用 serve ' +
      (m.provider === 'codex' ? '--enable-codex' : '--enable-models') +
      ' 重启。'
    );
  return '在研判工单中逐次确认调用。绑定本身不产生请求。';
}
const taskHint = (t) => {
  if (t.historical) return '历史排队已隔离，保留原始记录。需要复查时请用本版资料另派。';
  if (!currentJob(t)) return '已由后续方案替代';
  if (t.action !== 'consult') return '就绪';
  const m = binding(t.agent);
  return m.provider === 'host' ? '等待宿主领取' : accessLabel(m) + ' · ' + modelName(m);
};
const solverName = (action) => S.actions[action]?.[0] || action;
const requiredInput = { fit: 'place', firmware: 'pinmux', timeline: 'shotlist' };
function solverFacts(action) {
  const s = S.solvers?.[action];
  if (!s) return '';
  const prior = requiredInput[action];
  return `<dl class="solver-facts">
    ${prior ? `<dt>前置</dt><dd>须直接关联一张${esc(solverName(prior))}（${esc(prior)}）工单。</dd>` : ''}
    <dt>方法</dt><dd>${esc(s.method)}</dd>
    <dt>输出</dt><dd>${esc(s.output)}</dd>
    <dt>限制</dt><dd>${esc(s.limit)}</dd>
  </dl>`;
}
function roleSolvers(role) {
  const actions = role.tools.filter((action) => action !== 'consult');
  if (!actions.length) return msg('此岗位仅支持专业研判。');
  return `<div class="solver-list"><b>本地求解器</b>${actions
    .map((action) => {
      const facts = solverFacts(action);
      const name = `${esc(solverName(action))} <code>${esc(action)}</code>`;
      return facts
        ? `<details data-solver="${esc(action)}"><summary>${name}</summary>${facts}</details>`
        : `<div>${name}</div>`;
    })
    .join('')}</div>`;
}
function selectedSolver(action) {
  const facts = solverFacts(action);
  if (action === 'consult' || !facts) return '';
  return `<div class="solver-panel" data-solver="${esc(action)}">
    <b>本地求解器 · ${esc(solverName(action))}</b>${facts}
  </div>`;
}
const issues = () => S.tasks.filter(stateClass);
const place = () => S.tasks.filter((t) => t.action === 'place' && t.state === 'done').at(-1);
const archived = () => S.documents || [];

const sourceType = (k = source) => archived().find((d) => d.key === k)?.type || k;
const sources = () => [
  ...(S.inputs.pcb ? ['pcb'] : []),
  ...(S.inputs.page ? ['page'] : []),
  ...(place() ? ['place'] : []),
  ...archived()
    .slice()
    .sort((a, b) => Number(b.type === 'pcb') - Number(a.type === 'pcb'))
    .map((d) => d.key),
];
function viewTabs() {
  return ['pcb', 'page', 'place']
    .map(
      (type) =>
        sources().find((s) => s === source && sourceType(s) === type) ||
        sources().find((s) => sourceType(s) === type),
    )
    .filter(Boolean);
}
const rows = () => currentJobs().filter((t) => !agentFilter || t.agent === agentFilter);
const jobsDone = () => currentJobs().filter((t) => t.state === 'done').length;
const currentJobs = () => S.tasks.filter(currentJob);

function notify(text, error = false) {
  if (!sessionToken) return;
  $('notice').textContent = text;
  $('notice').className = error ? 'error visible' : 'visible';
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => ($('notice').className = ''), error ? 8500 : 3500);
}
async function api(action, params = {}, silent = false, targetProject = project) {
  if (!sessionToken) throw Error('工作台会话已失效');
  if (!silent) {
    loading++;
    document.body.classList.add('busy');
  }
  try {
    const res = await fetch('/api', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + sessionToken },
      body: JSON.stringify({ action, params, project: targetProject }),
    });
    if (res.status === 403) {
      if (sessionToken) requireSession();
      throw Error('工作台会话已失效');
    }
    if (!sessionToken) throw Error('工作台会话已失效');
    if (res.ok && ['review.asset','knowledge.pdf'].includes(action)) return res.blob();
    const body = await res.json();
    if (!sessionToken) throw Error('工作台会话已失效');
    if (!res.ok) {
      const error = Error(body.error || '本地工作台连接失败');
      error.status = res.status;
      throw error;
    }
    return body.data;
  } finally {
    if (!silent && --loading === 0) document.body.classList.remove('busy');
  }
}
function failure(e) {
  if (!sessionToken) return;
  notify(e.message || String(e), true);
  console.warn(e);
}
const board = new Board($('board'), {
  select: (ref) => selectRef(ref),
  net: (name) => selectNet(name),
  move: (x, y) => {
    $('coordinates').textContent = `X  ${fmt(x)}     Y  ${fmt(y)}   ${board.data.unit}`;
  },
  draw: ({ zoom, unit, len, grid }) => {
    if ($('zoom')) $('zoom').textContent = zoom + '%';
    $('scale').innerHTML = `<span style="width:${len}px"></span>${unit} ${board.data.unit}`;
    if ($('gridSize')) $('gridSize').textContent = grid + ' ' + board.data.unit;
    const preview = board.pagePreviewSource();
    const label = $('schematic-source');
    if (label && schematicSourceText[preview] && label.textContent !== schematicSourceText[preview])
      label.textContent = schematicSourceText[preview];
    if ($('schematic-pixels')) $('schematic-pixels').disabled = preview !== 'native';
  },
});
function selectRef(ref, focus = false) {
  board.net = '';
  board.ref = ref;
  board.refresh();
  if (focus) board.focus(ref);
  renderInspector();
}
function selectNet(name) {
  board.net = board.net === name ? '' : name;
  board.ref = '';
  board.refresh();
  renderInspector();
}
function resetProject(id) {
  knowledgeDest = null;
  sessionStorage.setItem('ew-project', id);
  $('flow').replaceChildren();
  showFlow = false;
  project = id;
  mode = 'work';
  agentFilter = '';
  activeTask = 0;
  tab = 'tasks';
  source = '';
  renderKey = '';
  cli = { session: '', probe: null, tree: null, snapshot: null, report: null };
  latestDoc = null;
  report = null;
  board.load(null);
}
async function refresh(skip = false) {
  if (skip && mode === 'director') return renderDirector();
  const old = project;
  const s = await api('status', {}, true);
  if (project !== old) return;
  if (
    skip &&
    S &&
    s.events[0]?.id === S.events[0]?.id &&
    journalVersion(s) === journalVersion(S) &&
    s.meta.studio_collection === S.meta.studio_collection &&
    s.projects.join() === S.projects.join() &&
    s.models_error === S.models_error &&
    s.knowledge_enabled === S.knowledge_enabled &&
    JSON.stringify(s.models) === JSON.stringify(S.models)
  ) {
    // A sibling board can receive a result without an event on this board.
    if (mode === 'journal' && journalData.length > 1) {
      const active = S, seq = journalSeq;
      const others = journalData.filter(b => b.id !== s.project);
      const checks = await Promise.all(others.map(b => api('status', {}, true, b.id)));
      if (mode === 'journal' && active === S && seq === journalSeq &&
          checks.some((other,i) => journalVersion(other) !== others[i].version)) await loadJournal();
    }
    return;
  }
  S = s;
  if (!sources().includes(source)) source = sources()[0] || '';
  if (!source && s.tasks.length) showFlow = true;
  if (!s.tasks.length) showFlow = false;
  render();
  if (mode === 'work') await loadBoard();
}
let knowledgeModule, knowledgeDest;
let directorState, directorSeq = 0;
async function renderDirector() {
  const seq = ++directorSeq;
  const d = await api('director.status', {}, true, '');
  if (seq !== directorSeq || mode !== 'director') return;
  directorState = d;
  const pane = $('other');
  const top = pane.querySelector('.dir') ? pane.scrollTop : 0;
  const heading = '<div class="dir-label">总架构师　/　跨项目只读评审</div>';
  if (d.state==='empty') {
    pane.innerHTML = '<div class="room dir">'+heading+'<h1>自主调度</h1>'+
      msg('暂无已授权计划。在本机导入项目清单并启动常驻进程后，这里会显示分派、交接和模型用量。')+
      '<pre>python -m edgewright.director --help</pre></div>';
    return;
  }
  const now = Date.now()/1000;
  const terminal = ['stopped','expired','exhausted','finished'].includes(d.state);
  const stale = d.heartbeat && now-d.heartbeat>30 && !terminal;
  const label = {armed:'等待启动',active:'调度中',paused:'已暂停',stopped:'已结束',expired:'已到期',exhausted:'次数用完',waiting:'等待补充',finished:'研判结束'}[d.state];
  const jobs = [...d.jobs].sort((a,b)=>a.rank-b.rank);
  const done = jobs.filter(j=>j.state==='done').length;
  const running = jobs.filter(j=>j.state==='running').length;
  const issues = d.issues.filter(i=>i.kind!=='team');
  const team = d.issues.filter(i=>i.kind==='team');
  const count = issues.filter(i=>!i.answer).length;
  const tokens = jobs.reduce((sum,j)=>sum+(j.tokens||0),0);
  const projects = new Set(jobs.map(j=>j.project)).size;
  const returned = jobs.filter(j=>j.verdict==='block').length;
  $('status').innerHTML = '<span class="online">'+esc(label)+'</span><span>'+projects+' 个项目</span>'+
    '<span>'+done+' / '+jobs.length+' 已交付</span><span class="amber">'+returned+' 单建议退修</span>'+
    '<div class="spacer"></div><span>最近心跳　'+esc(journalStamp(d.heartbeat)||'待启动')+'</span>';
  const action = d.state==='paused'?'resume':'pause';
  const controls = terminal ? '' : btn('director-action','',action==='pause'?'暂停派工':'恢复派工',action,'outline')+
    btn('director-action','','结束本轮','stop','quiet-btn');
  const metric = (key,value,hint)=>'<div><small>'+esc(key)+'</small><strong>'+esc(value)+'</strong><small>'+esc(hint)+'</small></div>';
  const topicRow = (i) => '<article><div>'+tag({goal:'设计目标',physical:'实物证据',authorization:'授权',team:'团队'}[i.kind])+
    ' '+esc(i.question)+'<small>涉及 '+esc(i.jobs.join('、'))+'</small>'+(i.answer?msg(i.answer):'')+'</div>'+
    (i.kind==='team'?'':i.answer?tag('已记录'):btn('director-answer','','补充',i.id,'outline'))+'</article>';
  const rows = jobs.map(j=>{
    const label = j.state==='done' ? (j.verdict==='block'?'建议退修':'已交付') :
      ({running:'研判中',pending:terminal?'未执行':'待分派',failed:'需复查'}[j.state]);
    const desc = j.reason || (j.state==='done'?j.summary:j.after.length?'前置 '+j.after.join('、'):'无前置');
    return '<article class="dir-row"><b>'+esc(j.id)+'</b><div><strong>'+esc(j.title)+'</strong><small>'+esc(desc||'')+'</small></div>'+
      '<div>'+esc(dutyLabel(j.role))+'<small>'+esc(j.project)+'</small></div>'+
      tag(label,j.verdict==='block'?'review':j.state==='failed'?'failed':j.state==='done'?'done':j.state==='running'?'running':'')+
      (j.task?btn('director-job','','#'+j.task,j.id,'outline'):'<span>—</span>')+'</article>';
  }).join('');
  pane.innerHTML = '<div class="room dir">'+heading+'<div class="dir-head"><h1>'+esc(d.name)+'</h1>'+
    tag(stale?'心跳中断':label,stale?'failed':terminal?'muted':'running')+'<div class="spacer"></div>'+controls+'</div>'+
    '<div class="dir-metrics">'+metric('评审交付',done+' / '+jobs.length,running+' 单研判中 · 并行上限 '+d.parallel)+
    metric('Codex CLI',d.spent+' / '+d.limit+' 次',tokens?'已报告 '+tokens.toLocaleString()+' tokens':'含失败与在途调用')+
    metric('剩余时间',terminal?'本轮结束':(d.deadline?Math.max(0,Math.ceil((d.deadline-now)/60)):d.minutes)+' 分钟',d.deadline?'截止 '+journalStamp(d.deadline):'随进程开始计时')+
    metric('待你确认',count+' 项','团队自行跟进 '+team.length+' 项')+'</div>'+
    '<p class="dir-note">'+esc(d.scope)+'</p>'+
    '<div class="dir-grid"><section><h2>工单进度</h2><div class="dir-list">'+rows+'</div></section>'+
    '<aside><h2>需要你确认</h2><div class="dir-list">'+(issues.map(topicRow).join('')||msg('暂无需要你决定的事项'))+
    '</div><h2>团队跟进</h2><div class="dir-list">'+(team.map(topicRow).join('')||msg('暂无共同问题'))+
    '</div><h2>最近调度</h2><div class="dir-list">'+d.log.slice(-10).reverse().map(x=>'<article><div>'+esc(x.message)+'<small>'+esc(journalStamp(x.at))+'</small></div></article>').join('')+
    '</div></aside></div></div>';
  pane.scrollTop = top;
}
async function renderKnowledge() {
  const target = project, active = S;
  knowledgeModule ??= await import('./knowledge.js');
  if (active !== S || mode !== 'knowledge') return;
  const desired = knowledgeDest;
  knowledgeDest = null;
  await knowledgeModule.showKnowledge({
    project: target, el: $('other'), state: S, api, notify,
    active: () => mode === 'knowledge' && project === target,
    task: id => taskDetails(id),
  }, desired);
}
let reviewModule, openOutput;
async function renderReview() {
  const active = S, target = project;
  reviewModule ??= await import('./review.js');
  if (active !== S || mode !== 'review') return;
  const dest = openOutput;
  openOutput = null;
  await reviewModule.showReview({
    project: target, el: $('other'), state: S, group: collection(S), notify, api, refresh,
    active: () => mode === 'review' && project === target,
    task: id => taskDetails(id),
    switchProject: async id => {
      if (!S.projects.includes(id)) throw Error('请核对项目。');
      resetProject(id);
      mode = 'review';
      await refresh();
    }
  }, dest);
}
function render() {
  if (!S) return;
  document.body.classList.remove('connection-required');
  if (mode === 'review' && !S.review_enabled) mode = 'journal';
  if (mode === 'knowledge' && !S.knowledge_enabled) mode = 'team';
  if (mode !== 'review') reviewModule?.leaveReview();
  $('workspace').hidden = mode !== 'work';
  $('other').hidden = mode === 'work';
  const demo = { solo: '单人示例', pair: '双人示例', full: '全阵容示例' }[S.meta.demo];
  const progress = collection(S)?.progress;
  document.title = S.name + ' · EdgeWright';
  $('project').innerHTML =
    ic('folder') + `<strong>${esc(S.name)}</strong>` + (demo ? tag(demo) : '') + ic('down', 14);
  $('nav').innerHTML =
    [
      ['work', 'board', '设计工作台'],
      ...(S.review_enabled ? [['review','layers','设计产物']] : []),
      ['journal', 'history', '工单与记录'],
      ['director', 'architect', '自主调度'],
      ['team', 'team', '工程团队'],
      ...(S.knowledge_enabled ? [['knowledge', 'search', '工程知识库']] : []),
      ['eda', 'terminal', '嘉立创 EDA'],
    ]
      .map(([v, i, n]) => btn('mode', i, n, v, mode === v ? 'active' : ''))
      .join('') + btn('models', 'chip', '模型接入', '', 'model-entry');
  $('topline').innerHTML =
    `<div class="bread">${ic('layers')}<b>${mode === 'team' ? '岗位与成员' : mode === 'eda' ? '原生编辑器' : '工程空间'}</b>${ic('right', 12)}<span>${esc(S.name)}</span></div>` +
    `<div class="spacer"></div>${btn('architect', 'architect', '总架构师', '', 'arch-entry')}${btn('collab', 'team', '协作中心', '', 'quiet-btn')}${btn('wish', 'wand', '输入需求', '', 'quiet-btn')}${btn('plan', 'layers', '排程', '', 'quiet-btn')}${btn('assign', 'add', '派工', '', 'outline')}${btn('run', 'play', '运行本地检查', '', 'primary')}`;
  const banner = $('project-progress');
  banner.textContent = typeof progress?.summary === 'string' && progress.summary.trim()
    ? progress.summary.trim() : progress?.state === 'paused' ? '开发暂停' : '';
  banner.hidden = mode === 'director' || !banner.textContent;
  if (!banner.hidden && progress?.recordQuery) {
    if (Number.isFinite(progress.checkedAt)) banner.append(' · 成果更新 ' + journalStamp(progress.checkedAt));
    banner.insertAdjacentHTML('beforeend', btn('journal-latest', 'layers', '查看本轮成果', '', 'outline'));
  }
  document.body.classList.toggle('with-project-progress', !banner.hidden);
  const done = jobsDone();
  const boardLabel = collection(S)?.boards.find(b => b.id === S.project)?.name;
  $('status').innerHTML =
    `<span class="online"><i></i>本地项目</span><span>${ic('team', 14)} ${S.agents.length} 名成员</span><span>${ic('ok', 14)} ${boardLabel ? esc(boardLabel) + ' · ' : ''}${done} / ${currentJobs().length} 已交付</span>
    <span class="${issues().length ? 'amber' : ''}">${ic('issue', 14)} ${issues().length} 张异常工单</span><div class="spacer"></div>
    <span class="mono" id="gridSize"></span>${btn('mode', 'terminal', cli.probe ? 'CLI 已连接' : S.editor.installed ? 'CLI 本机可用' : 'CLI 未配置', 'eda')}<span class="mono">v${esc(S.version)}</span>`;
  if (mode === 'work') {
    renderLeft();
    renderTools();
    renderInspector();
    renderConsole();
    board.refresh();
  }
  if (mode === 'team') renderTeam();
  if (mode === 'eda') renderEDA();
  if (mode === 'journal') loadJournal().catch(failure);
  if (mode === 'director') renderDirector().catch(failure);
  if (mode === 'review') renderReview().catch(failure);
  if (mode === 'knowledge') renderKnowledge().catch(failure);
}
function renderLeft() {
  const items = viewTabs();
  $('tree').innerHTML =
    title('项目文件', ico('put', 'upload', '导入 JSON 输入')) +
    items
      .map(
        (k) =>
          `<button class="row ${source === k && !showFlow ? 'selected' : ''}" data-op="source" data-v="${esc(k)}">${ic(sourceType(k) === 'page' ? 'link' : 'board')}<span>${boardName[sourceType(k)]}</span><small>${k === 'place' ? '#' + place().id : 'v' + S.inputs[k].revision}</small></button>`,
      )
      .join('') +
    (archived().length ? btn('archive', 'layers', '文档归档 · ' + archived().length, '', 'row') : '') +
    `<button class="row" data-op="inputs">${ic('folder')}<span>设计输入</span><small>${Object.keys(S.inputs).length}</small></button>
    <button class="row" data-op="find">${ic('search')}<span>器件与网络</span><kbd>F</kbd></button>`;
  const scroll = $('roster')?.scrollTop || 0;
  $('members').innerHTML =
    title('工程团队 · ' + S.agents.length, ico('new', 'add', '新建工程师')) +
    `<button class="row ${!agentFilter ? 'selected' : ''}" data-op="filter" data-v="">${ic('team')}<span>全部成员</span><small>${currentJobs().length}</small></button>
    <div id="roster">` +
    S.agents
      .map((a) => {
        const jobs = currentJobs().filter((j) => j.agent === a.id);
        const condition = a.paused
          ? 'paused'
          : jobs.some((t) => t.state === 'running')
            ? 'running'
            : jobs.some(stateClass)
              ? 'block'
              : jobs.length && jobs.every((t) => t.state === 'done')
                ? 'pass'
                : 'idle';
        return `<button class="row agent ${agentFilter === a.id ? 'selected' : ''}" data-op="filter" data-v="${esc(a.id)}" title="${esc(a.name)} · ${jobs.length} 张工单">${portrait(a.role, S.roles[a.role]?.duties)}<span>${esc(a.name)}</span><i class="dot ${condition}"></i></button>`;
      })
      .join('') +
    (!S.agents.length ? msg('按项目需求添加岗位。') : '') +
    `</div>${btn('new', 'add', '新建工程师', '', 'outline grow')}`;
  $('roster').scrollTop = scroll;
}
function renderTools() {
  const ss = viewTabs();
  $('tabs').innerHTML =
    ss
      .map((k) =>
        btn(
          'source',
          sourceType(k) === 'page' ? 'link' : 'board',
          boardName[sourceType(k)],
          k,
          k === source && !showFlow ? 'active' : '',
        ),
      )
      .join('') +
    (S.tasks.length
      ? btn('flow', 'net', '工序图', '', showFlow ? 'active' : '')
      : !ss.length
        ? btn('mode', 'board', '设计工作台', 'work', 'active')
        : '') +
    `<div class="spacer"></div>` +
    (showFlow ? tag('工序依赖') : source ? tag(source === 'place' ? '布局建议' : 'EDA 快照', 'muted') : '') +
    (archived().length ? ico('archive', 'layers', '全部文档') : '') +
    ico('inputs', 'folder', '设计输入', '', 'narrow') +
    ico('refresh', 'refresh', '刷新工程');
  $('flow').hidden = !showFlow;
  if (!showFlow) $('flow').replaceChildren();
  if (showFlow) {
    const tasks = currentJobs();
    const visible = new Set(tasks.map((t) => t.id));
    // Keep old nodes if any retained work still depends on a previous revision.
    const complete = tasks.length && tasks.every((t) => t.deps.every((i) => visible.has(i)));
    $('tools').innerHTML =
      btn('plan', 'layers', '按输入排程', '', 'lit') +
      '<div class="vr"></div>' +
      btn('flow-fit', 'fit', '查看全图', '', '', '查看全图 · 0') +
      ico('flow-zoom', 'minus', '缩小工序图', '0.8') +
      btn('flow-reset', '', '100%', '', 'mono', '恢复 100%') +
      ico('flow-zoom', 'add', '放大工序图', '1.25') +
      '<small class="flowHint">滚轮缩放 · 拖动平移 · 点击工单查看详情</small>';
    $('tools').querySelector('[data-op="flow-reset"] span').id = 'flow-scale';
    flow.show(graph(complete ? { ...S, tasks } : S, esc, agentName, status), project);
    return;
  }
  const schematic = sourceType() === 'page';
  $('tools').innerHTML =
    (schematic ? btn('fit', 'fit', '全图', '', '', '全图 · 0') : ico('fit', 'fit', '适应窗口 · 0')) +
    ico('zoom', 'minus', '缩小', '0.8') +
    '<span id="zoom" class="mono">100%</span>' +
    ico('zoom', 'add', '放大', '1.25') +
    (schematic ? '<button id="schematic-pixels" type="button" data-op="schematic-pixels" ' +
      'title="保持画面中心，以原图像素比例检查局部" disabled>原图 1∶1</button>' : '') +
    `<div class="vr"></div>` +
    ico('toggle', 'grid', '切换网格', 'grid', board.opts.grid ? 'lit' : '') +
    btn('toggle', 'net', source === 'place' ? '飞线' : '走线', 'lines', board.opts.lines ? 'lit' : '') +
    btn('toggle', 'chip', '位号', 'refs', board.opts.refs ? 'lit' : '') +
    `<div class="spacer"></div>` +
    ico('find', 'search', '查找器件或网络 · F') +
    btn('layers', 'layers', '图层', '', 'quiet-btn');
}
function renderLegend() {
  const b = board.data;
  $('legend').innerHTML = !b
    ? ''
    : source === 'place'
      ? '<span>2L</span> 布局 · 飞线示意'
      : sourceType() === 'page'
        ? '<span>SCH</span> <strong id="schematic-source">' +
          esc(schematicSourceText[board.pagePreviewSource()]) + '</strong>'
        : `<span>PCB</span> ${b.tracks.length.toLocaleString()} 线段 · ${b.vias.length.toLocaleString()} 过孔`;
  $('coordinates').textContent = '';
  $('scale').textContent = '';
}
async function loadBoard(force = false) {
  const k = source === 'place' ? place()?.run : S.inputs[source]?.sha256;
  const version = project + '|' + source + '|' + (k || '');
  if (!force && renderKey === version) return;
  const num = ++sequence;
  $('empty').innerHTML = '';
  board.load(null);
  renderLegend();
  if (!source) {
    renderKey = version;
    $('empty').innerHTML =
      `<div class="start">${portrait('architect')}<h2>${S.agents.length ? '等待设计输入' : '从一块板开始'}</h2>
    <p>${S.agents.length ? '读取嘉立创图页或导入蓝图，完成布局工单后在这里查看结果。' : '写下产品需求，选择需要的工程师。也可以先试跑示例。'}</p>
      <div class="actions">${btn('architect', 'architect', '规划研发团队', '', 'primary')}${btn('wish', 'wand', '输入需求', '', 'outline')}${btn('mode', 'terminal', '连接嘉立创', 'eda', 'outline')}</div>
    ${!S.agents.length && !Object.keys(S.inputs).length ? `<div class="samples">${btn('demo', 'chip', '单人布局', 'solo')}${btn('demo', 'box', '结构 + 布局', 'pair')}${btn('demo', 'team', '22 岗联调', 'full')}</div>` : btn('put', 'upload', '导入输入', '', 'outline')} </div>`;
    renderInspector();
    return;
  }
  const data = await api('board', { source, task: place()?.id });
  if (num !== sequence) return;
  const b = adapt(data);
  board.load(b);
  renderKey = version;
  board.ref =
    (
      b.parts.find((p) => p.reference === (source === 'place' ? 'U2' : 'U1')) ||
      b.parts.find((p) => p.reference.startsWith('U')) ||
      b.parts[0]
    )?.reference || '';
  renderLegend();
  renderTools();
  renderInspector();
  board.refresh();
}
function renderInspector() {
  const b = board.data,
    p = b?.parts.find((t) => t.reference === board.ref);
  let h = title('属性检查器', ico('find', 'search', '查找器件与网络'));
  if (showFlow) {
    $('inspector').innerHTML =
      title('工序概览') +
      '<div class="section">' +
      info('有效工单', currentJobs().length) +
      info('可运行本地检查', S.handoffs?.ready.local.length ?? '—') +
      info('已交付', jobsDone()) +
      info('异常工单', issues().length) +
      info(
        '待宿主 / 绑定模型',
        S.handoffs ? S.handoffs.ready.host.length + ' / ' + S.handoffs.ready.bound.length : '—',
      ) +
      info('需补充输入', currentJobs().filter((t) => t.waiting.startsWith('待输入')).length) +
      '</div>' +
      title('优先处理') +
      '<div class="section">' +
      currentJobs()
        .filter((t) => t.state === 'failed' || t.verdict === 'block' || t.needs_revision || t.waiting.startsWith('待输入'))
        .map((t) => btn('task', 'issue', '#' + t.id + ' ' + t.title, t.id, 'row'))
        .join('') +
      btn('journal-handoffs','team','查看交接与等待原因','','outline') +
      msg('本地检查不会启动模型。未就绪的分支单独等待。') +
      '</div>' +
      title('项目输入') +
      '<div class="section">' +
      btn('inputs', 'folder', '查看或修订输入', '', 'row') +
      btn('put', 'upload', '导入 JSON', '', 'row') +
      '</div>';
    return;
  }
  if (b && board.net) {
    const pins = [...(b.nets[board.net] || [])];
    const tracks = b.tracks.filter((t) => t.net === board.net);
    const length = tracks.reduce((a, t) => a + Math.hypot(t.x1 - t.x2, t.y1 - t.y2), 0);
    h +=
      `<div class="section"><div class="object">${ic('net', 25)}<b>${esc(board.net)}</b>${ico('net', 'close', '退出高亮', board.net)}</div>${info('节点', pins.length)}${info('直线段', tracks.length)}${tracks.length ? info('线段总长', fmt(length) + ' ' + b.unit) : ''}</div>` +
      title('网络节点') +
      `<div class="pinlist">${pins.map((t) => btn('ref', 'chip', t, t.split('.')[0], 'row')).join('')}</div>`;
  } else if (p) {
    const unit = b.unit,
      yy = source === 'place' ? p.y : -p.y;
    h += `<div class="section"><div class="object">${ic('chip', 26)}<div><b>${esc(p.reference)}</b><small>${esc(p.part || p.value || '未标注')}</small></div>${ico('focus', 'fit', '定位器件', p.reference)}</div>
    ${info('器件值', p.value)}${info('封装', p.footprint)}${sourceType() === 'page' ? '' : info('所在层', layerName(p.layer || 1))}
    ${info('X', fmt(p.x) + ' ' + unit)}${info('Y', fmt(yy) + ' ' + unit)}${info('旋转', (p.rotation || 0) + '°')}

    ${source === 'place' ? info('占位', p.w + ' × ' + p.h + ' mm') : ''}</div>`;
    h +=
      title('引脚与网络', tag(p.pins.length)) +
      `<div class="pinlist">` +
      p.pins
        .map(
          (pin) =>
            `<button class="pin" data-op="net" data-v="${esc(pin.net)}"><b>${esc(pin.n)}</b><span>${esc(pin.net || '未标网')}</span>${ic('right', 13)}</button>`,
        )
        .join('') +
      (!p.pins.length ? msg('快照中无引脚映射') : '') +
      '</div>';
  } else {
    h += `<div class="section">${info('岗位实例', S.agents.length)}${info('设计输入', Object.keys(S.inputs).length)}${info('已交付', jobsDone() + ' / ' + currentJobs().length)}${info('异常工单', issues().length)}</div>`;
  }
  if (b) {
    h +=
      title('设计数据', ico('layers', 'layers', '管理图层')) +
      `<div class="section">${info('器件', b.parts.length)}${info('网络', Object.keys(b.nets).length)}${source === 'place' ? info('板框', b.width + ' × ' + b.height + ' mm') : ''}
    ${sourceType() === 'pcb' ? info('飞线', b.source?.summary?.ratline_count ?? '未读取') : ''}
    ${sourceType() !== 'page' ? `<div class="layers">${b.layers.map((l, i) => `<button class="layer ${board.layers.has(l) ? '' : 'off'}" data-op="layer" data-v="${l}"><i style="background:${layerColor(l, i)}"></i>${layerName(l)}</button>`).join('')}</div>` : ''}</div>`;
  }
  h +=
    title('交付来源') +
    `<div class="section">${source === 'place' ? btn('task', 'file', '#' + place()?.id + ' · 布局报告', place()?.id, 'row') : source ? btn('input', 'file', source + ' · v' + S.inputs[source]?.revision, source, 'row') : btn('inputs', 'file', '设计输入', '', 'row')}
  ${msg(source === 'place' ? '占位和飞线用于评估布局，封装与走线需在 EDA 内复核。' : source ? (b?.name || '') + ' · 仅展示已采集的几何与网络。' : '先导入输入或运行示例。')}</div>`;
  $('inspector').innerHTML = h;
}
function renderConsole() {
  const list = rows(),
    selected = tab === 'issues' ? list.filter(stateClass) : list;
  const y = $('tableWrap')?.scrollTop || 0;
  const active = (t) => (t.id === activeTask ? 'active' : '');
  let h = `<div class="cbar">${btn('tab', 'list', '工单 ' + list.length, 'tasks', tab === 'tasks' ? 'active' : '')}${btn('tab', 'issue', '异常 ' + list.filter(stateClass).length, 'issues', tab === 'issues' ? 'active' : '')}${btn('tab', 'history', '动态', 'events', tab === 'events' ? 'active' : '')}
    <div class="spacer"></div>${current() ? btn('filter', 'close', current().name, '', 'strip') : ''}${ico('expand', 'fit', '展开或收起工单区')}</div><div id="tableWrap">`;
  if (tab === 'events') {
    h += S.events
      .filter((e) => !agentFilter || e.agent === agentFilter)
      .map(
        (e) =>
          `<div class="event"><time>${time(e.at)}</time><b>${esc(eventsText[e.kind] || e.kind)}</b><span>${e.task ? '#' + e.task + ' · ' : ''}${esc(e.note)}</span></div>`,
      )
      .join('');
  } else {
    h +=
      `<table><thead><tr><th>ID</th><th>工单</th><th>负责人</th><th>状态</th><th>交付摘要</th></tr></thead><tbody>` +
      selected
        .map(
          (t) =>
            `<tr class="${active(t)}" data-op="task" data-v="${t.id}" tabindex="0"><td>#${String(t.id).padStart(2, '0')}</td><td title="${esc(t.title)}">${esc(t.title)}</td><td>${esc(agentName(t.agent))}</td><td>${status(t)}</td><td>${esc(t.route_waiting || t.summary || t.waiting || taskHint(t))}</td></tr>`,
        )
        .join('') +
      '</tbody></table>' +
      (!selected.length
        ? msg(tab === 'issues' ? '当前筛选没有运行失败或检查未通过的工单。' : '尚无工单，可在上方派工。')
        : '');
  }
  $('console').innerHTML = h + '</div>';
  $('tableWrap').scrollTop = y;
}

function memberState(agent, jobs) {
  if (agent.paused) return tag('已暂停', 'muted');
  if (jobs.some((t) => t.state === 'running')) return tag('运行中', 'info');
  if (jobs.some((t) => t.hold?.kind === 'question')) return tag('等答复', 'review');
  if (jobs.some((t) => t.hold?.kind === 'human')) return tag('人工接管', 'review');
  if (jobs.some((t) => t.state === 'queued' && !t.waiting)) return tag('待领取', 'info');
  if (jobs.some((t) => t.waiting?.startsWith('待输入'))) return tag('缺资料', 'review');
  if (jobs.some((t) => t.waiting)) return tag('等待中', 'muted');
  if (jobs.some((t) => !t.decision && t.verdict === 'review')) return tag('待复核', 'review');
  return jobs.length ? tag('已交付', 'pass') : tag('空闲', 'muted');
}
function renderTeam() {
  const roster = S.agents;
  const card = (a) => {
    const spec = S.roles[a.role],
      m = binding(a.id),
      assignments = currentJobs().filter((t) => t.agent === a.id),
      done = assignments.filter((t) => t.state === 'done').length;
    const problems = assignments.filter(stateClass);
    const attention = assignments.some(
      (t) => t.hold || t.waiting?.startsWith('待输入') || (!t.decision && t.verdict === 'review'),
    );
    return `<article class="member" data-bad="${problems.length > 0}" data-open="${!!assignments.length}" data-attention="${attention}" data-key="${esc([a.name, a.id, spec.title, spec.team, ...(spec.duties || []).map(dutyLabel)].join(' '))}">
      <div class="object">${portrait(a.role, spec.duties)}<div><b>${esc(a.name)}</b><small>${esc(spec.team)} · ${esc(a.id)}</small></div>${problems.length ? btn('task', 'issue', problems.length > 1 ? problems.length + ' 单异常' : problems[0].state === 'failed' ? '运行失败' : '检查未通过', problems[0].id, 'ew-issue-btn', '查看异常工单 #' + problems[0].id) : memberState(a, assignments)}</div>
      ${spec.duties?.length > 1 ? `<div class="arch-duties">${spec.duties.map((r) => tag(dutyLabel(r), 'info')).join('')}</div>` : ''}
      <p>${esc(spec.mission)}</p>
      ${S.knowledge_enabled && !['record', 'cut'].includes(a.role) ? btn('kb-agent', 'search', '岗位知识', a.id, 'outline') : ''}
      ${problems.map((t) => btn('task', 'right', '#' + t.id + ' ' + (t.summary || t.title), t.id, 'ew-problem', t.title + ' · ' + (t.summary || '查看原因'))).join('')}
      <div class="ew-load" aria-hidden="true"><i style="width:${assignments.length ? (100 * done) / assignments.length : 0}%"></i></div>
      <button class="model-binding" data-op="binding" data-v="${esc(a.id)}" title="${esc(modelName(m))} · 切换模型">
        ${ic(m.provider === 'host' ? 'terminal' : 'wand')}<span>${esc(modelName(m))}</span><b>切换</b>
        ${tag(accessLabel(m), !m.ready || (m.provider !== 'host' && !authorized(m)) ? 'review' : 'muted')}${ic('down', 14)}
      </button>
      <div class="memberbar">${btn('filter', 'list', '已交付 ' + done + '/' + assignments.length, a.id)}<div class="spacer"></div>${ico('profile', 'file', '岗位与笔记', a.id)}${ico('pause', a.paused ? 'play' : 'pause', a.paused ? '恢复' : '暂停', a.id)}${btn('assign', 'add', '派工', a.id, 'outline')}</div></article>`;
  };
  $('other').innerHTML =
    `<section class="room"><div class="heading"><div><h1>工程团队 <small>${roster.length} 人</small></h1><p>${S.rd_plan?.stale ? '工程输入已变更，请重新核对总架构师分工。' : S.rd_plan ? '方案安排 ' + S.rd_plan.groups.length + ' 位 AI · 下方按实际负责人统计当前工单' : '按岗位查看工单进度，也可以给每位 AI 绑定不同的模型。'}</p></div><div class="actions">${btn('architect', 'architect', '总架构师', '', 'arch-entry')}${btn('collab', 'team', '协作中心', '', 'outline')}${btn('models', 'link', '模型接入', '', 'outline')}${btn('specialize', 'edit', '自定义岗位', '', 'outline')}${btn('new', 'add', '新建工程师', '', 'primary')}</div></div>
    ${
      roster.length
        ? `<div class="ew-people-tools"><div role="group" aria-label="成员筛选">${[
            ['all', '全部'],
            ['open', '有工单'],
            ['attention', '需跟进'],
            ['bad', '异常'],
          ]
            .map(
              ([id, label]) =>
                `<button type="button" data-people="${id}" aria-pressed="${id === 'all'}">${label}<span></span></button>`,
            )
            .join('')}</div>
     <label>${ic('search')}<input id="peopleSearch" type="search" aria-label="搜索工程师和职责" placeholder="搜索工程师或职责"></label></div>`
        : ''
    }
    <div class="cards">${roster.map(card).join('')}</div>
    <p id="peopleEmpty" hidden>没有符合条件的工程师。</p>
    ${title('可用岗位 · ' + Object.keys(S.roles).length)}
    <div class="pool">${Object.entries(S.roles)
      .map(([r, s]) => btn('new', roleIcon(r), s.title, r, 'outline'))
      .join('')}</div></section>`;
  if (!roster.length) return;
  const controls = [...$('other').querySelectorAll('[data-people]')];
  const members = [...$('other').querySelectorAll('.member')];
  const has = (el, f) => f === 'all' || el.dataset[f] === 'true';
  let selected = 'all';
  function filter() {
    const word = $('peopleSearch').value.trim().toLowerCase();
    for (const el of members) el.hidden = !has(el, selected) || !el.dataset.key.toLowerCase().includes(word);
    for (const b of controls) b.setAttribute('aria-pressed', String(selected === b.dataset.people));
    $('peopleEmpty').hidden = members.some((el) => !el.hidden);
  }
  $('peopleSearch').oninput = filter;
  for (const b of controls) {
    b.querySelector('span').textContent = members.filter((el) => has(el, b.dataset.people)).length;
    b.onclick = () => {
      selected = b.dataset.people;
      filter();
    };
  }
}
function renderEDA() {
  const sessions = cli.probe?.sessions || [],
    doc = cli.tree,
    snap = cli.snapshot;
  $('other').innerHTML =
    `<section class="room"><div class="heading"><div><h1>嘉立创 EDA <small>专业版 CLI</small></h1>
    <p>${cli.probe ? esc(cli.probe.doctor.bridgeVersion) + ' · ' + sessions.length + ' 个活动会话' : S.editor.installed ? '已发现本机编辑器。读取会话后，选择目标工程。' : '请设置 EDGEWRIGHT_LCEDA_EXE 后重启工作台。'}</p></div>
    <div class="actions">${btn('docs', 'search', '查 API', '', 'outline')}${btn('probe', 'refresh', '读取会话', '', 'primary')}</div></div>
    <div class="edaGrid"><article>${title('01  编辑器会话', S.editor.review_only ? tag('只读', 'review') : '')}
    <div class="section">
    <select id="sessions" aria-label="目标会话">${opt('', '请选择会话')}${sessions.map((s) => opt(s.sessionId, (s.title || s.origin) + ' · ' + String(s.sessionId).slice(0, 8) + ' · ' + s.mode, s.sessionId === cli.session)).join('')}</select>
    ${cli.session ? info('会话 ID', cli.session) : msg('仅连接你指定的会话。')}
    ${btn('documents', 'folder', '读取文档树', '', 'outline grow')}</div>
    ${title('02  工程文档', tag(doc?.documents?.length || 0))}
    <div class="section">${doc ? `<h3>${esc(doc.title)}</h3>${doc.documents.map((d) => btn('document', d.type === 'pcb' ? 'board' : 'link', d.title, d.uuid, 'row ' + (d.uuid === doc.active ? 'selected' : ''), d.title + ' · ' + d.uuid)).join('')}` : msg('载入文档后可切换到指定 PCB 或原理图。')}</div></article>
    <article>${title('03  设计快照', snap ? tag(snap.type.toUpperCase(), 'pass') : '')}
    <div class="section">${btn('snapshot', 'download', '同步当前文档', '', 'primary')} ${btn('nativeCheck', 'ok', 'ERC / DRC', '', 'outline')}
    ${
      snap
        ? info('工程', snap.project) +
          info('文档', snap.document) +
          info('基线', snap.snapshot_hash) +
          info('器件', snap.parts.length) +
          info('引脚映射', Object.keys(snap.pin_map || {}).length) +
          (snap.type === 'pcb'
            ? info('走线', snap.summary.track_count) +
              info('过孔', snap.summary.via_count) +
              info('飞线', snap.summary.ratline_count)
            : info('导线', snap.summary.wire_count)) +
          `<div class="actions">${btn('source', 'board', '查看快照', snap.type, 'outline')}${btn('nativeAudit', 'list', '派发复核', snap.type, 'outline')}</div>`
        : msg('同步会更新本项目的 pcb 或 page 输入，旧版下游任务会重新排队。')
    }</div>
    ${title('04  受控写入')}<div class="section">
    ${S.editor.review_only ? msg('项目只读。') : !snap ? msg('同步后可校验补丁和保存当前图页。') : `<div class="actions">${btn('nativeWrite', 'edit', '应用补丁', snap.type === 'pcb' ? 'pcb' : 'schematic', 'outline')}${btn('nativeWrite', 'save', '保存文档', 'save', 'outline')}${snap.type === 'pcb' ? btn('nativeWrite', 'history', '回退位移', 'undo', 'outline') : ''}</div>`}
    ${msg('写入会修改真实编辑器。先在副本核对工程、页和基线。原理图可能部分生效。')}</div>
    ${title('最近一次结果')}<div class="section">${cli.report ? viewJson(cli.report) : msg('尚未运行原生检查。')}</div></article>
    <article>${title('命令参考')}<div class="section">${msg('终端透传完整官方 CLI，包括标准流和返回码。')}
      <pre>python -m edgewright eda -- --help</pre>
      ${['doctor', 'session list', 'open --help', 'mode query', 'invoke --help', 'functions --help', 'extension --help', 'doc api --help', 'doc external --help', 'doc format --help', 'format validate --help', '--mcp stdio'].map((c) => btn('copyCmd', 'terminal', c, c, 'row')).join('')}
      ${msg('点击复制命令。请在自己的终端核对执行。')}</div></article></div></section>`;
}
function dialog(label, content, onSubmit, submit = '确定', wide = false) {
  modalAction = onSubmit;
  modal.className = wide ? 'wide' : '';
  modal.innerHTML = `<form id="dialogForm"><div class="dialoghead"><h2>${esc(label)}</h2><div class="spacer"></div>${ico('close', 'close', '关闭')}</div>
    <div class="dialogbody">${content}</div><div id="dialogError" role="alert"></div>
    ${onSubmit ? `<div class="dialogfoot">${btn('close', '', '取消', '', 'outline')}<button class="primary" type="submit">${esc(submit)}${ic('arrow')}</button></div>` : ''}
    </form>`;
  if (!modal.open) modal.showModal();
  const initial = modal.querySelector('input:not([type=checkbox]):not([type=file]),textarea,select');
  initial?.focus();
}
modal.onsubmit = async (e) => {
  e.preventDefault();
  const fn = modalAction;
  if (!fn || loading) return;
  const data = Object.fromEntries(new FormData(e.target));
  const submit = e.target.querySelector('[type=submit]');
  if (submit) submit.disabled = true;
  try {
    const keep = await fn(data);
    if (modalAction === fn && !keep) modal.close();
  } catch (err) {
    if (modal.open && $('dialogError')) $('dialogError').textContent = err.message;
    else failure(err);
  } finally {
    if (submit) submit.disabled = false;
  }
};
const selectRoles = (role = '') =>
  Object.entries(S.roles)
    .map(([id, s]) => opt(id, s.title + ' · ' + id, id === role))
    .join('');
function profileField(selected = 'host') {
  const choices = models().map((m) => opt(m.id, modelName(m) + '  /  ' + accessLabel(m), selected === m.id));
  if (!models().some((m) => m.id === selected))
    choices.unshift('<option disabled selected value="">当前配置已移除，请重新选择</option>');
  return (
    field(
      'profile',
      '专业研判模型',
      `<select name="profile" id="modelProfile" required>${choices.join('')}</select>`,
    ) + '<p id="profileHint" class="quiet" aria-live="polite"></p>'
  );
}
function initProfileField() {
  const el = $('modelProfile');
  if (!el) return;
  const describe = () => {
    const m = models().find((m) => m.id === el.value);
    $('profileHint').textContent = m ? modelHint(m) : '请在此设备上添加原配置，或指定其他模型。';
  };
  el.onchange = describe;
  describe();
}
function changeProfile(id, reopenTask) {
  const m = binding(id);
  dialog(
    '切换模型 · ' + agentName(id),
    info('当前接入', modelName(m)) +
      profileField(m.id) +
      msg('只影响这名工程师尚未领取的研判工单。已完成的交付和本地工程计算保持不变。') +
      btn('models', 'link', '查看配置与接入教程', id, 'outline'),
    async ({ profile }) => {
      if (m.id !== profile) {
        await api('member', { agent: id, profile });
        await refresh();
        notify('已更新接入 · ' + agentName(id));
      }
      if (reopenTask) await taskDetails(reopenTask);
    },
    '保存接入',
  );
  initProfileField();
}
function connections(active = 'codex', agentId = current()?.id, chosen = '', note = '') {
  const codex = models().find((m) => m.provider === 'codex');
  const summary = (family) => {
    const entries = models().filter((m) => m.family === family);
    if (!entries.length) return '添加配置';
    const ready = entries.filter((m) => m.ready);
    return ready.length ? ready.length + ' 项可选 · ' + accessLabel(ready[0]) : '已配置 · 缺少密钥';
  };
  const cards = [
    ['codex', 'terminal', 'Codex CLI', codex?.ready ? '已检测 · ' + accessLabel(codex) : '未检测到 CLI'],
    ['host', 'net', 'Antigravity', '桌面 MCP'],
    ['deepseek', 'layers', 'DeepSeek API', summary('deepseek')],
    ['openai', 'bolt', 'OpenAI API', summary('openai')],
  ]
    .map(
      ([id, icon, name, status]) => `<button type="button" data-access="${id}">
      <i>${ic(icon, 20)}</i><b>${name}</b><small>${status}</small>${ic('ok', 15)}</button>`,
    )
    .join('');
  const entries = models()
    .map((m) => {
      const count = S.agents.filter((a) => (a.profile || 'host') === m.id).length;
      return `<div class="model-row"><div><strong>${esc(modelName(m))}</strong>
      <small>${esc(m.provider)} · ${count} 人绑定</small></div>
      ${tag(accessLabel(m), m.ready && (m.provider === 'host' || authorized(m)) ? 'pass' : 'review')}
      ${!m.ready ? msg(modelHint(m)) : ''}</div>`;
    })
    .join('');
  const assign = S.agents.length
    ? `<div class="bind-line">
         ${field('target', '工程师', `<select id="accessAgent">${S.agents.map((a) => opt(a.id, a.name, agentId === a.id)).join('')}</select>`)}
         ${field('pick', '专业研判模型', `<select id="accessProfile"></select>`)}
         <button type="button" id="accessBind" class="primary">保存绑定</button>
       </div><p id="bindNote" class="quiet" aria-live="polite"></p>`
    : `<div class="access-help"><span>添加工程师后，即可为每人分配模型。</span>${btn('new', 'add', '新建工程师', '', 'outline')}</div>`;
  dialog(
    '模型接入',
    (S.models_error ? `<div class="amber" role="alert">${esc(S.models_error)}</div>` : '') +
      `<div class="access-grid" role="group" aria-label="选择接入方式">${cards}</div>
      <section id="cliSetup" class="access-pane">
        <b>本机命令行</b>
        <p>${codex?.ready ? '已找到 Codex CLI。请确认本机已登录，再给工程师绑定 Codex CLI。' : '请先安装并登录原生 Codex CLI，确认终端能找到 codex。'}</p>
        ${
          authorized(codex || {})
            ? msg('本次已允许逐单确认。打开「专业研判」工单后可确认调用一次。')
            : `<p>若要在工作台执行研判，请将下方目录替换为当前工作目录，再用此命令启动。</p>
          <pre>python -m edgewright serve --open --enable-codex -w "项目目录"</pre>`
        }
        <details><summary>通过 Codex 桌面端领取工单</summary>
          <p>运行下方命令生成 MCP 配置，合并到客户端并重启。给工程师绑定「桌面宿主 · MCP」。</p>
          <pre>python -m edgewright.desktop codex</pre>
        </details>
      </section>
      <section id="mcpSetup" class="access-pane" hidden>
        <b>Antigravity 桌面端 · MCP</b>
        <p>当前工作台支持由桌面端领取工单，尚未接入 Antigravity CLI 直调。</p>
        <pre>python -m edgewright.desktop antigravity</pre>
        <p>在仓库目录执行命令，把输出合并到客户端的 MCP 配置并重启。选择「桌面宿主 · MCP」，在 Antigravity 中指定项目路径并领取研判工单。其他已接入的宿主也能领取。</p>
      </section>
      <section id="apiSetup" class="access-pane" hidden>
        <b>新增 API 配置</b>
        <div id="apiGuide" class="api-guide">
        <label class="field"><span>服务与接口</span><select id="apiKind">
          <option value="deepseek">DeepSeek · Chat Completions</option>
          <option value="responses">OpenAI · Responses</option>
          <option value="chat">OpenAI · Chat Completions</option>
          <option value="anthropic">Anthropic · Claude</option>
          <option value="gemini">Google · Gemini</option>
          <option value="gateway">兼容网关 · Chat Completions</option>
          <option value="loopback">本机模型 · Chat Completions</option>
        </select></label>
        <label class="field"><span>配置名</span><input id="apiAlias" maxlength="56" autocomplete="off"></label>
        <label class="field"><span>模型 ID</span><input id="apiId" placeholder="填入账户可用的模型 ID" maxlength="160" autocomplete="off"></label>
        <label class="field"><span>密钥环境变量名</span><input id="apiEnv" maxlength="128" autocomplete="off"></label>
        <label class="field api-base"><span>API 根地址</span><input id="apiBase" maxlength="255" autocomplete="off"></label>
      </div>
      <div class="access-help"><span>请在本机设置密钥环境变量，勿粘贴密钥。</span>
        <button type="button" class="primary" id="saveOfficial">${ic('save')}保存本机配置</button>
      </div>
      <p id="apiError" role="alert"></p>
      <details id="commandDetails"><summary>终端配置命令</summary>
        <pre id="apiCommand"></pre>
        <button type="button" class="outline" id="copyCommand">复制配置命令</button>
      </details>
      <details><summary>如何授权 API 调用</summary>
        <p>在设置好环境变量的终端中，替换项目目录并重新启动。打开研判工单后逐单确认。</p>
        <pre>python -m edgewright serve --open --enable-models -w "项目目录"</pre>
      </details>
      </section>
      <p id="accessResult" role="status">${esc(note)}</p>
      ${assign}
      <details class="access-existing"><summary>本机配置与绑定人数（${models().length}）</summary>
        <div class="model-list">${entries}</div>
      </details>
      <p class="access-safety">${ic('shield')}保存配置或绑定不会发起模型请求。状态来自本机检测，未测试远端连接。</p>`,
    null,
    '',
    true,
  );
  modal.classList.add('access');
  const pane = $('dialogForm'),
    target = $('accessAgent'),
    profile = $('accessProfile');
  const selectPane = (id) => {
    pane
      .querySelectorAll('[data-access]')
      .forEach((el) => el.setAttribute('aria-pressed', String(el.dataset.access === id)));
    $('cliSetup').hidden = id !== 'codex';
    $('mcpSetup').hidden = id !== 'host';
    $('apiSetup').hidden = ['codex', 'host'].includes(id);
    active = id;
    $('dialogError').textContent = '';
  };
  const updateBinding = () => {
    const old = binding(target.value),
      next = models().find((m) => m.id === profile.value);
    $('accessBind').disabled = !next || old.id === next.id;
    $('bindNote').textContent =
      '当前使用 ' + modelName(old) + '。' + (next ? modelHint(next) : '请先保存上方配置。');
  };
  function populate(prefer = '') {
    if (!target) return;
    const matches = models().filter((m) => (m.family || m.provider) === active);
    const prev = binding(target.value).id;
    const pick = models().some((m) => m.id === prefer)
      ? prefer
      : matches.find((m) => m.id === prev)?.id || matches.find((m) => m.ready)?.id || matches[0]?.id;
    profile.innerHTML =
      (pick ? '' : '<option value="" disabled selected>请先添加配置</option>') +
      models()
        .map((m) => opt(m.id, modelName(m) + ' / ' + accessLabel(m), m.id === pick))
        .join('');
    updateBinding();
  }
  async function save(action, params) {
    if (loading) return;
    const agent = target?.value;
    try {
      await api(action, params);
      await refresh();
      if (modal.open && $('dialogForm') === pane)
        connections(
          active,
          agent,
          params.profile,
          action === 'member'
            ? '已更新 ' + agentName(agent) + ' 的研判模型。'
            : '已保存 ' + params.profile + '。' + (agent ? '请选择工程师并确认绑定。' : '请添加工程师。'),
        );
    } catch (err) {
      if ($('dialogForm') === pane) $('dialogError').textContent = err.message;
      else failure(err);
    }
  }
  if (target) {
    target.onchange = updateBinding;
    profile.onchange = () => {
      const model = models().find((m) => m.id === profile.value);
      const family = model.family || model.provider;
      if (family !== active || (family === 'openai' && model.provider !== $('apiKind').value))
        choose(family, model);
      updateBinding();
    };
    $('accessBind').onclick = () => save('member', { agent: target.value, profile: profile.value });
  }
  const choose = (id, model) => {
    if (['codex', 'host'].includes(id)) selectPane(id);
    else {
      $('apiKind').value =
        id === 'deepseek'
          ? id
          : id === 'openai'
            ? model?.provider || 'responses'
            : ['gemini', 'anthropic'].includes(model?.provider)
              ? model.provider
              : 'gateway';
      $('apiKind').onchange();
    }
    populate(model?.id);
  };
  initApiGuide((family) => {
    selectPane(family);
    populate();
  }, save);
  for (const button of pane.querySelectorAll('[data-access]'))
    button.onclick = () => {
      if (active !== button.dataset.access) choose(button.dataset.access);
    };
  choose(
    active,
    models().find((m) => m.id === chosen),
  );
  pane.querySelector('[aria-pressed=true]')?.focus({ preventScroll: true });
  pane.querySelector('.dialogbody').scrollTop = 0;
  if (note) $('accessResult').scrollIntoView({ block: 'nearest' });
}
function initApiGuide(selectFamily, save) {
  const defaults = {
    deepseek: ['deepseek', 'DEEPSEEK_API_KEY'],
    responses: ['my-openai', 'OPENAI_API_KEY'],
    chat: ['my-chat', 'OPENAI_API_KEY'],
    anthropic: ['my-claude', 'ANTHROPIC_API_KEY'],
    gemini: ['my-gemini', 'GEMINI_API_KEY'],
    gateway: ['my-gateway', 'EW_GATEWAY_KEY'],
    loopback: ['local-chat', ''],
  };
  const kind = $('apiKind'),
    env = $('apiEnv'),
    base = $('apiBase'),
    output = $('apiCommand');
  const copy = $('copyCommand'),
    create = $('saveOfficial');
  const official = () => ['deepseek', 'responses', 'chat'].includes(kind.value);
  function updateCommand() {
    const local = kind.value === 'loopback',
      custom = local || kind.value === 'gateway';
    const alias = $('apiAlias').value.trim(),
      model = $('apiId').value.trim();
    const root = base.value.trim(),
      key = env.value.trim();
    const deepseek = kind.value === 'deepseek';
    const provider = custom || deepseek ? 'chat' : kind.value;
    create.disabled = true;
    $('apiError').textContent = '';
    const invalid = (reason) => {
      $('apiError').textContent = reason;
      output.textContent = reason;
      copy.disabled = true;
    };
    // Only emit shell-safe arguments. The browser never executes them or stores a credential.
    if (
      !/^[a-z][a-z0-9_-]{0,55}$/.test(alias) ||
      /^(host|local|bound|human|codex|ceo|owner|boss|gm|con|prn|aux|nul|(?:com|lpt)\d)$/.test(alias)
    )
      return invalid('请用小写字母开头，避开保留名称。');
    if (
      [alias, model, key].some((s) =>
        /(?:^|[._-])(?:sk[-_]|rk[-_]|gh[pousr]_|github_pat_|glpat-|xox[a-z]-|akia|aiza|eyJ|bearer)|[a-z0-9]{24,}/i.test(
          s,
        ),
      )
    )
      return invalid('请勿输入密钥，只需填写公开的配置名和模型 ID。');
    if (models().some((m) => m.id === alias)) return invalid('配置名已存在，请换一个名称。');
    if (model && !/^[A-Za-z0-9][A-Za-z0-9_./:+-]*$/.test(model))
      return invalid('请检查模型 ID。含特殊符号的 ID 请在终端单独配置。');
    if (!local && !/^[A-Za-z_][A-Za-z_0-9]{0,127}$/.test(key))
      return invalid('请填写环境变量名，例如 EW_GATEWAY_KEY。');
    if (custom) {
      if (!/^(?:https?:\/\/)(?:[a-zA-Z0-9.-]+|\[::1\])(?::\d+)?(?:\/[a-zA-Z0-9._~/-]*)?$/.test(root))
        return invalid('请填写完整根地址，省略凭据、参数和接口后缀。');
      let url;
      try {
        url = new URL(root);
      } catch {
        return invalid('请检查主机与端口。');
      }
      if (local && !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname))
        return invalid('免密服务只允许使用本机回环地址。');
      if (!local && url.protocol !== 'https:') return invalid('远程网关必须使用 HTTPS。');
    }
    output.textContent =
      `python -m edgewright models add ${alias} --provider ${provider} --model ${model || 'my-model'}` +
      (deepseek ? ' --base-url "https://api.deepseek.com"' : custom ? ` --base-url "${root}"` : '') +
      (local ? ' --no-key' : ` --key-env ${key}`);
    copy.disabled = !model;
    if (official() && model && (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(model) || model.includes('..'))) {
      $('apiError').textContent = '此模型 ID 请使用下方终端命令配置。';
      return;
    }
    create.disabled = !official() || !model || !!S.models_error;
  }
  kind.onchange = () => {
    const local = kind.value === 'loopback';
    [$('apiAlias').value, env.value] = defaults[kind.value];
    env.disabled = local;
    env.readOnly = official();
    create.hidden = !official();
    $('commandDetails').open = !official();
    const family = !official() ? 'other' : kind.value === 'deepseek' ? 'deepseek' : 'openai';
    selectFamily(family);
    const initial = $('apiAlias').value;
    for (let i = 2; models().some((m) => m.id === $('apiAlias').value); i++)
      $('apiAlias').value = initial + '-' + i;
    env.placeholder = local ? '免密 · 本机回环' : '';
    base.disabled = !local && kind.value !== 'gateway';
    base.closest('label').hidden = base.disabled;
    base.value = local ? 'http://127.0.0.1:11434/v1' : '';
    $('apiId').value = kind.value === 'deepseek' ? 'deepseek-flash' : '';
    updateCommand();
  };
  $('apiGuide').oninput = updateCommand;
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(output.textContent);
      notify('已复制配置命令');
    } catch {
      notify('请手动复制上方命令');
    }
  };
  create.onclick = () =>
    save('add_official', {
      kind: kind.value,
      profile: $('apiAlias').value.trim(),
      model: $('apiId').value.trim(),
    });
}
function hire(role = '') {
  const active = role || 'layout';
  dialog(
    '新建工程师',
    field('role', '选择岗位', `<select name="role" id="role">${selectRoles(active)}</select>`) +
      `<div id="spec"></div>` +
      field('name', '成员名称（选填）', '<input name="name" placeholder="留空自动编号">') +
      (S.models ? profileField() : ''),
    async (p) => {
      const r = await api('new', p);
      await refresh();
      notify('已加入团队 · ' + r.agent);
    },
    '加入团队',
  );
  const change = () => {
    const s = S.roles[$('role').value];
    $('spec').innerHTML =
      `<p>${esc(s.mission)}</p>${msg(s.check)}<div class="skillset">${s.skills.map((t) => tag(t)).join('')}</div>` +
      roleSolvers(s);
  };
  $('role').onchange = change;
  change();
  initProfileField();
}
function setDependencies(action) {
  const required = requiredInput[action];
  const options = currentJobs().filter((t) => t.action === required);
  const checked = new Set(
    Array.from(modal.querySelectorAll('[name="after"]:checked'), (el) => Number(el.value)),
  );
  const label = (t) => '#' + t.id + ' · ' + t.title + ' · ' + agentName(t.agent);
  $('optionalAfter').innerHTML = currentJobs()
    .filter((t) => t.action !== required)
    .map(
      (t) =>
        `<label><input type="checkbox" name="after" value="${t.id}" ${checked.has(t.id) ? 'checked' : ''}>${esc(label(t))}</label>`,
    )
    .join('');
  const missing = required && !options.length;
  modal.querySelector('[type="submit"]').disabled = Boolean(missing);
  if (!required) {
    $('requiredAfter').innerHTML = '';
    return;
  }
  const prompt = missing ? '请先派发「' + solverName(required) + '」工单' : '请选择一张前置工单';
  const choices = options.map((t) => opt(t.id, label(t), options.length === 1)).join('');
  $('requiredAfter').innerHTML = field(
    'after',
    '直接前置工单 · ' + required + '（必选一张）',
    `<select id="directAfter" required>${opt('', prompt)}${choices}</select>`,
  );
}
function assign(id = '') {
  if (!S.agents.length) return hire();
  const active = id || agentFilter || S.agents[0].id;
  dialog(
    '派发工单',
    field(
      'agent',
      '负责人',
      `<select name="agent" id="assignee">${S.agents.map((a) => opt(a.id, a.name + (a.paused ? ' · 已暂停' : ''), active === a.id)).join('')}</select>`,
    ) +
      field('action', '工程能力', '<select id="action" name="action"></select>') +
      '<div id="assignmentProfile"></div>' +
      '<div id="requiredAfter"></div>' +
      field('source', '输入数据', '<select id="inputKey" name="source"></select>') +
      field(
        'title',
        '交付要求',
        '<textarea name="title" rows="3" maxlength="2000" id="taskTitle"></textarea>',
      ) +
      `<details><summary>前置工单与互斥资源</summary><div id="optionalAfter" class="checks"></div>${field('resource', '互斥资源名（选填）', '<input placeholder="pcb" name="resource">')}</details>`,
    async (p) => {
      p.after = Array.from(modal.querySelectorAll('[name="after"]:checked')).map((el) => Number(el.value));
      if ($('directAfter')) p.after.push(Number($('directAfter').value));
      const r = await api('assign', p);
      tab = 'tasks';
      activeTask = r.task;
      mode = 'work';
      agentFilter = '';
      await refresh();
      $('tableWrap').scrollTop = $('tableWrap').scrollHeight;
      notify('已派发 #' + r.task);
    },
    '派发',
  );
  const actionChanged = () => {
    const v = $('action').value,
      [title, source] = S.actions[v];
    $('inputKey').innerHTML =
      opt('', source ? source + ' · 默认' : '仅使用交接与要求') +
      Object.keys(S.inputs)
        .map((k) => opt(k, k + ' · v' + S.inputs[k].revision))
        .join('');
    const m = binding($('assignee').value);
    $('assignmentProfile').innerHTML =
      v === 'consult' ? info('研判接入', modelName(m)) + msg(modelHint(m)) +
        msg('工程研判请绑定本版输入或前置工单。只填写题面时，接手人无法核对工程版本。') : selectedSolver(v);
    setDependencies(v);
    $('taskTitle').placeholder = v === 'consult' ? '写明约束和希望得到的结论。' : title;
    $('taskTitle').required = v === 'consult';
  };
  const agentChanged = () => {
    const r = S.agents.find((a) => a.id === $('assignee').value).role;
    $('action').innerHTML = [...S.roles[r].tools, 'consult']
      .map((v) => opt(v, S.actions[v][0] + ' · ' + v))
      .join('');
    actionChanged();
  };
  $('assignee').onchange = agentChanged;
  $('action').onchange = actionChanged;
  agentChanged();
}
const dutyLabel = (role) => (S.roles[role]?.title || role).replace(/工程师$/, '');
function architectDialog() {
  const target = project;
  openPlanner({
    S,
    modal,
    dialog,
    ic,
    esc,
    btn,
    opt,
    api,
    dutyLabel,
    failure,
    active: () => target === project,
    busy: () => loading > 0,
    async applied(result) {
      agentFilter = '';
      mode = 'work';
      tab = 'tasks';
      showFlow = true;
      await refresh();
      notify('已应用分工 · 新建 ' + result.created.length + ' 张工单 · 复用 ' + result.reused.length + ' 张');
    },
  });
}

function wish() {
  dialog(
    '输入产品需求',
    field(
      'text',
      '想做一款什么产品？',
      `<textarea name="text" id="wishText" required maxlength="8000" rows="4" placeholder="例如，做一个 42 × 28 mm 的蓝牙传感板，USB 供电，需要外壳、原理图和 PCB 布局。"></textarea>`,
    ) +
      `<div class="between"><b>参与岗位</b>${btn('suggest', 'wand', '按需求推荐', '', 'outline')}</div>
    <div class="checks roles">${Object.entries(S.roles)
      .map(([id, s]) => `<label><input type="checkbox" name="rolelist" value="${id}">${esc(s.title)}</label>`)
      .join('')}</div>` +
      msg(
        '留空将按关键词组队。自动复用在岗成员，先提取需求。新成员默认由桌面宿主领取，也可在团队中绑定模型。不会自动调用模型。',
      ),
    async ({ text }) => {
      const roles = Array.from(modal.querySelectorAll('[name="rolelist"]:checked')).map((x) => x.value);
      const res = await api('wish', { text, roles: roles.length ? roles : null });
      agentFilter = '';
      tab = 'tasks';
      mode = 'work';
      await api('run');
      await refresh();
      notify('已为 ' + Object.keys(res.team).length + ' 个岗位派工');
    },
    '组队并派工',
    true,
  );
}
function profile(id) {
  const a = S.agents.find((a) => a.id === id),
    r = S.roles[a.role];
  dialog(
    a.name,
    `<div class="ap-profile">${portrait(a.role, r.duties)}<p>${esc(r.mission)}</p></div><b>验收要求</b>${msg(r.check)}<div class="skillset">${r.skills.map((t) => tag(t)).join('')}</div>` +
      roleSolvers(r) +
      info('研判模型', modelName(binding(id))) +
      title('工作记忆') +
      `<pre>${esc(a.memory || '暂无')}</pre>` +
      field('note', '新增交接笔记', '<textarea name="note" required rows="3"></textarea>'),
    async ({ note }) => {
      await api('member', { agent: id, note });
      await refresh();
    },
    '保存笔记',
  );
}
function projectDialog() {
  dialog(
    '切换项目',
    btn('project', 'folder', S.main, '', 'row ' + (!project ? 'selected' : '')) +
      S.projects
        .map((k) => btn('project', 'folder', k, k, 'row ' + (k === project ? 'selected' : '')))
        .join('') +
      title('新建独立项目') +
      field(
        'id',
        '目录名（小写字母、数字、短横线或下划线）',
        '<input required name="id" pattern="[a-z][a-z0-9_\\-]{0,55}" placeholder="sensor-v1">',
      ) +
      msg('新项目保存在当前工作台根目录下，团队、输入与交付各自独立。'),
    async (p) => {
      const out = await api('create', p);
      resetProject(out.project);
      await refresh();
    },
    '创建并进入',
  );
}
function protectionDialog(id) {
  const board = id === S.project ? S : journalData.find(b => b.id === id);
  const p = board?.protection;
  if (!p) throw Error('请先刷新本板的设计约束。');
  const lines = [];
  if (p.target) {
    lines.push(info('下一版优化目标 · 可调整', p.target.join('～') + ' 个位号'));
    if (Number.isInteger(p.count) && p.count > p.target[1])
      lines.push(msg('距目标上限相差 ' + (p.count - p.target[1]) + ' 个位号。目标可达性待验证，不作为删件或放行依据。'));
  }
  const entries = Object.entries(p.candidates);
  const part = ([ref, c]) => btn('protection-part', 'chip', ref + ' · ' + (c.model || '型号待核') +
    ' · ' + (c.need || (c.kind === 'other' ? '非保护用途' : '六问已填 · 待复核')), JSON.stringify([id, ref]), 'row');
  dialog('保护六问 · ' + (collection(S)?.boards.find(b => b.id === id)?.name || board.name),
    (p.complete ? info(p.scope === 'native' ? '归档原理图' : '原理图蓝图',
      p.count + ' 个独立位号 · 含 ' + p.excluded + ' 个空装或排除项') : msg('原理图缺失或不完整，暂不统计位号。')) +
    (p.baseline != null ? info('比较基准 · ' + p.revision, p.baseline + ' 个位号') : '') +
    lines.join('') +
    title('新增或变更的芯片', tag(Object.keys(p.pending).length + ' 颗待补充')) +
    (entries.length ? entries.map(part).join('') : msg('暂无待分类的新增芯片。既有设计的保护必要性仍需独立复核。')) +
    (p.unmatched.length && id === S.project ? btn('input','file','查看完整记录','protection','outline') : '') +
    (p.unmatched.length ? msg('当前原理图未匹配到 ' + p.unmatched.join('、')) : '') +
    '<ol class="protection-questions">' + p.questions.map(q => '<li>' + esc(q) + '</li>').join('') + '</ol>' +
    msg('按位号记录。手册和实测依据由工程师核验。非 U、IC 前缀的保护芯片请主动登记。') +
    btn('protection-part', 'add', '登记保护芯片', JSON.stringify([id, '']), 'outline'), null, '', true);
}
async function protectionPart(id, ref) {
  const state = await api('status', {}, true, id);
  const previous = state.inputs.protection?.sha256 || '';
  const parts = previous ? (await api('get', {source:'protection'}, true, id)).parts : [];
  const match = r => r.ref.trim().toUpperCase() === ref;
  const saved = parts.find(match), current = state.protection.candidates[ref];
  const old = saved && (!current || current.model === saved.model) ? saved : {};
  const box = (k, label, val, numeric = false) => field(k, label,
    '<input name="' + k + '" required ' + (numeric ? 'type="number" min="0" step="any"' : '') +
    ' value="' + esc(val) + '">');
  const choice = (k, label, options, selected) => field(k, label, '<select name="' + k + '">' +
    Object.entries(options).map(([v,t]) => opt(v,t,v === selected)).join('') + '</select>');
  const signals = ['PG','EN','RESET','ADC'];
  const q = state.protection.questions;
  dialog('芯片用途与依据 · ' + (collection(S)?.boards.find(b => b.id === id)?.name || state.name),
    '<div class="protection-grid">' + box('ref','位号',ref) + box('model','型号',current?.model || old.model) + '</div>' +
    choice('kind','用途',current?.declared ? {protection:'保护芯片'} : {protection:'保护芯片',other:'其他功能芯片'},old.type) +
    '<section id="otherPart">' + box('reason','说明这颗芯片的实际功能',old.reason) + '</section>' +
    '<section id="protectPart">' + box('fault',q[0],old.fault) + box('existing',q[1],old.existing) +
    msg(q[2]) + '<div class="protection-grid">' + signals.map(k=>box(k,k,old.reuse?.[k])).join('') + '</div>' +
    box('removal',q[3],old.removal) + msg(q[4]) + '<div class="protection-grid">' +
    box('area','面积增量 · mm²',old.impact?.area_mm2,true) + box('power','功耗增量 · mW',old.impact?.power_mw,true) +
    box('cost','单板成本增量 · 元',old.impact?.cost_cny,true) + box('basis','配套件、工况与估算依据',old.impact?.basis) + '</div>' +
    box('risks','引入的故障点及影响',old.impact?.new_faults) +
    choice('evidence',q[5],{datasheet:'数据手册',test:'实测记录'},old.evidence?.kind) +
    box('record','文档名称与版本或实测记录编号',old.evidence?.source) +
    box('locator','页码、章节或测量文件位置',old.evidence?.locator) +
    '<div id="testPart">' + box('conditions','实测工况',old.evidence?.conditions) + '</div></section>' +
    msg('保存后，涉及该位号的复核工单及下游将重排，历史证据保留。'),
    async d => {
      const key = d.ref.trim().toUpperCase();
      if (!ref && parts.some(r => r.ref.trim().toUpperCase() === key))
        throw Error('该位号已有记录，请从列表打开。');
      const row = {ref:key, model:d.model.trim(), type:d.kind};
      if (d.kind === 'other') row.reason = d.reason;
      else Object.assign(row, {fault:d.fault, existing:d.existing, removal:d.removal,
        reuse:Object.fromEntries(signals.map(k=>[k,d[k]])),
        impact:{area_mm2:Number(d.area),power_mw:Number(d.power),cost_cny:Number(d.cost),basis:d.basis,new_faults:d.risks},
        evidence:{kind:d.evidence,source:d.record,locator:d.locator,conditions:d.conditions}});
      const result = await api('put', {source:'protection', previous, value:{parts:[...parts.filter(r=>!match(r)),row]}}, false, id);
      await refresh();
      notify(key + ' 已保存 · 重排 ' + result.invalidated.length + ' 张工单');
    }, '保存记录', true);
  const f = $('dialogForm').elements;
  f.ref.readOnly = Boolean(ref);
  f.model.readOnly = Boolean(current?.model);
  const visible = (name, on) => {
    $(name).hidden = !on;
    $(name).querySelectorAll('input,select').forEach(el => el.disabled = !on);
  };
  f.kind.onchange = f.evidence.onchange = () => {
    const active = f.kind.value === 'protection';
    visible('otherPart', !active);
    visible('protectPart', active);
    visible('testPart', active && f.evidence.value === 'test');
  };
  f.kind.onchange();
}
function showInputs() {
  dialog(
    '设计输入',
    (S.protection ? btn('protection','shield','保护六问与位号统计',S.project,'outline') : '') +
    Object.entries(S.inputs)
      .map(
        ([k, v]) =>
          `<div class="between">${btn('input', 'file', k + ' · v' + v.revision, k)}<code>${v.sha256.slice(0, 12)}</code></div>`,
      )
      .join('') +
      `<div class="actions">${btn('put', 'upload', '导入 JSON', '', 'outline')}${btn('input', 'chip', S.inputs.selection ? '查看选型表' : '导入选型表', 'selection', 'outline')}</div>` +
      msg('选型表使用 selection 输入标识，格式见 example/selection.json。'),
  );
}
async function editInput(id) {
  const existing = id && S.inputs[id];
  const v = existing ? await api('get', { source: id }) : {};
  const txt = JSON.stringify(v, null, 2);
  dialog(
    existing ? '查看或修订输入' : '导入设计输入',
    field('source', '输入标识', `<input name="source" required value="${esc(id)}" placeholder="board">`) +
      field('file', '读取本地 JSON 文件', '<input type="file" accept=".json" id="jsonFile">') +
      field(
        'body',
        'JSON 对象',
        `<textarea name="body" class="mono" id="jsonText" rows="13" required>${esc(txt)}</textarea>`,
      ) +
      msg('同名内容变化后，关联工单与下游验收自动失效，旧版交付可从工单历史查阅。'),
    async ({ source, body }) => {
      const r = await api('put', { source, value: JSON.parse(body) });
      await refresh();
      notify('输入 v' + r.revision + ' · 重排 ' + r.invalidated.length + ' 张工单');
    },
    '保存修订',
    true,
  );
  $('jsonFile').onchange = async (e) => {
    if (e.target.files[0]) $('jsonText').value = await e.target.files[0].text();
  };
}
function layerDialog() {
  const b = board.data;
  if (!b) return notify('请先载入设计');
  const draw = () => {
    $('layerRows').innerHTML =
      b.layers
        .map(
          (l, i) =>
            `<button class="row" data-op="layer" data-v="${l}"><i class="swatch" style="background:${layerColor(l, i)}"></i><span>${layerName(l)} · ID ${l}</span>${board.layers.has(l) ? ic('eye') : '隐藏'}</button>`,
        )
        .join('') +
      Object.entries({ refs: '位号', pads: '焊盘', vias: '过孔', lines: '线段 / 飞线', grid: '网格' })
        .map(([k, t]) => btn('toggle', board.opts[k] ? 'check' : 'minus', t, k, 'row'))
        .join('');
  };
  dialog('图层与可见性', '<div id="layerRows"></div>' + msg('图层号沿用编辑器 ID。布局提案为正面占位。'));
  draw();
  $('layerRows').redraw = draw;
}
function find() {
  const b = board.data;
  if (!b) return notify('当前还没有器件或网络数据');
  dialog('定位器件与网络', '<input id="query" placeholder="搜索位号、器件值、网络名"><div id="found"></div>');
  const draw = () => {
    const q = $('query').value.toLowerCase();
    const matches = b.parts.filter((p) =>
      (p.reference + ' ' + p.value + ' ' + p.part).toLowerCase().includes(q),
    );
    const nets = Object.keys(b.nets).filter((n) => n.toLowerCase().includes(q));
    $('found').innerHTML =
      title('器件 · ' + matches.length) +
      matches
        .slice(0, 65)
        .map((p) => btn('locate', 'chip', p.reference + '  ' + (p.part || p.value || ''), p.reference, 'row'))
        .join('') +
      title('网络 · ' + nets.length) +
      nets
        .slice(0, 65)
        .map((n) => btn('net', 'net', n, n, 'row'))
        .join('');
  };
  $('query').oninput = draw;
  draw();
}
function resultDetails(action, data) {
  if (action === 'consult' && data.advice) return title('交付明细') + `<pre>${esc(data.advice)}</pre>` +
    [['evidence','依据'],['open_items','待核项'],['next_step','接手方法']].map(([k,v]) =>
      data[k] ? title(v) + msg(data[k]) : '').join('');
  let overview;
  try {
    overview = window.ewReport?.(action, data) || '';
  } catch {
    overview = msg('当前交付格式无法生成图表，请查看下方原始数据。');
  }
  const reportOverview = overview ? title('结果概览') + overview : '';
  const readability = action === 'page_review' && data.readability;
  if (!readability) return reportOverview + title('交付明细') + viewJson(data);

  const point = (coords) => '(' + coords.join(', ') + ')';
  function example(value) {
    if (typeof value === 'string') return value;
    if (Array.isArray(value)) return point(value);
    if (Object.hasOwn(value, 'reference')) return Object.hasOwn(value, 'pin')
      ? value.reference + '.' + (value.pin ?? '脚号缺失')
      : value.reference + ' · ' + value.pins + ' 脚';
    if (value.from && value.to)
      return (value.wire || '导线') + ' · ' + point(value.from) + ' → ' + point(value.to);
    return value.text + ' · ' + point(value.at);
  }
  const findings = readability.findings.map((item) =>
    '<li><strong>' + esc(item.summary) + '</strong> · ' + esc(item.count) +
    (item.examples.length ? msg(item.examples.slice(0, 3).map(example).join('　·　')) : '') + '</li>',
  );
  return reportOverview + title('原理图可读性') + msg(readability.scope) +
    info('正交线段', readability.metrics.orthogonal_segments) +
    info('需人工判读的导线记录', readability.metrics.ambiguous_wire_records) +
    (findings.length ? '<ul>' + findings.join('') + '</ul>' : msg('自动检查 0 项发现。')) +
    '<h3>原图复核</h3><ul>' + readability.manual_checks.map((check) => '<li>' + esc(check) + '</li>').join('') + '</ul>' +
    '<details><summary>查看完整原始数据</summary>' + viewJson(data) + '</details>';
}
function issueDetail(t, data) {
  if (!currentJob(t) || !stateClass(t)) return '';
  let lines = [];
  if (t.state === 'failed') lines = ['这次运行没有完成。核对上方报错和输入后，可以重试。'];
  else if (data) {
    if (data.summary?.ratline_count)
      lines.push('归档时有 ' + data.summary.ratline_count + ' 根飞线。请在原生 PCB 复查未连网络和 DRC。');
    if (Array.isArray(data.exceeded) && data.exceeded.length)
      lines.push('超出装配公差的器件 · ' + data.exceeded.join('、'));
    if (Array.isArray(data.failed) && data.failed.length) lines.push('超限指标 · ' + data.failed.join('、'));
    if (Array.isArray(data.checks))
      for (const c of data.checks) {
        if (c?.passed === false && c.metric === 'effective_capacitance_min_uf')
          lines.push('最坏工况下有效电容 ' + c.worst + ' µF，低于要求的 ' + c.limit + ' µF。');
      }
    if (Array.isArray(data.groups))
      for (const g of data.groups)
        if (g?.over_via_budget)
          lines.push(
            g.name + ' 预计使用 ' + g.evaluated_vias + ' 个过孔，超过预算 ' + g.via_budget + ' 个。',
          );
    if (Array.isArray(data.errors))
      lines.push(
        ...data.errors.map((error) =>
          String(error).replace(/^(.+?): expected (.+), got (.+)$/, '$1 应接 $2，实际接到 $3。'),
        ),
      );
    if (Array.isArray(data.blockers)) lines.push(...data.blockers);
  }
  const upstream =
    t.action === 'audit' && Array.isArray(data?.blocked) ? data.blocked.filter(Number.isInteger) : [];
  if (upstream.length) lines.push('上游 ' + upstream.length + ' 张工单未通过。先处理对应工单，再重新评审。');
  if (!lines.length) lines.push('检查结果未达到要求，具体指标见下方报告。');
  return `<div class="ew-issue-detail"><strong>${ic('issue')}${t.state === 'failed' ? '运行失败' : '暂时无法验收'}</strong>
   ${lines
     .slice(0, 4)
     .map((line) => `<p>${esc(line)}</p>`)
     .join('')}
   ${upstream.map((i) => btn('task', 'arrow', '#' + i, i, 'strip')).join('')}</div>`;
}
async function taskDetails(id, attempt) {
  const target = project;
  const r = await api('show', { task: Number(id), attempt });
  if (target !== project) return;
  report = r;
  activeTask = Number(id);
  renderConsole();
  const t = r.task,
    e = r.evidence,
    result = e?.result;
  const past = attempt != null;
  const pending = !past && currentJob(t) && t.state === 'queued' && t.action === 'consult';
  const model = binding(t.agent);
  const live = !past && S.tasks.find((j) => j.id === t.id);
  const waiting = live?.waiting;
  const byId = new Map(S.tasks.map(row => [row.id, row]));
  const links = ids => ids.map(i => btn('task','file','#' + i + ' ' + agentName(byId.get(i)?.agent),i,'strip',byId.get(i)?.title)).join('');
  const deps = links(t.deps);
  const next = !past && links(S.handoffs?.downstream[t.id] || []);
  let actions = !past && currentJob(t) ? btn('talk-job', 'team', '工单讨论', id, 'outline') : '';
  if (!past && result && currentJob(t)) {
    actions += btn('export', 'download', '导出交付', '', 'outline');
    if (result.data.proposal) actions += btn('adopt', 'edit', '查看输入提案', id, 'outline');
    if (t.verdict !== 'block' && !needsRevision(t, project) && !t.decision && !live?.route_waiting) actions += btn('accept', 'check', '接收交付', id, 'primary');
  }
  if (pending && !t.director) {
    if (!waiting && runnable(model)) actions += btn('model', 'wand', '执行模型研判', id, 'primary');
    actions += btn('taskBinding', 'knob', '切换模型', id, 'outline');
    if (!runnable(model)) actions += btn('models', 'link', '接入教程', t.agent, 'outline');
  }
  if (!past && t.state === 'failed') actions += btn('retry', 'refresh', '重试', id, 'outline');
  if (!past && currentJob(t) && t.state !== 'running')
    actions += btn('return', 'edit', '退回修改', id, 'outline');
  if (!past && currentJob(t) && t.state === 'queued' && t.source && !S.inputs[t.source])
    actions += btn('put', 'upload', '补充输入', t.source, 'primary');
  if (t.director) actions = btn('director-back', 'architect', '查看自主调度', '', 'outline');
  if (S.knowledge_enabled && !['record','cut'].includes(t.duty || S.agents.find(a=>a.id===t.agent)?.role))
    actions += btn('kb-job', 'search', '知识依据', past ? id+'@'+attempt : id, 'outline');
  if (S.review_enabled)
    actions += btn('see-output', 'layers', past ? '查看本次产物' : '查看设计产物', past ? id+'@'+attempt : id, 'outline');
  if (S.inputs['dev-history'] && !past)
    actions += btn('journal-linked', 'folder', '关联成果', id, 'outline');
  const version = r.history
    .map((h) => opt(h.attempt, '第 ' + h.attempt + ' 次 · ' + time(h.started), h.attempt === t.attempt))
    .join('');
  dialog(
    '#' + id + '  ' + t.title,
    `<div class="between">${status(live || t)}<span>${esc(agentName(t.agent))} · ${esc(t.action)}</span>
    ${version ? `<select id="attempt">${version}</select>` : ''}</div>
      <h3>${esc(!currentJob(t) ? taskHint(t) : live?.route_waiting || readableSummary(t.summary) || waiting || (pending ? taskHint(t) : '等待执行'))}</h3>
    ${!past ? issueDetail(t, result?.data) : ''}
    ${t.source ? info('输入', t.source) : ''}${deps ? `<div class="deps">前置交付 ${deps}</div>` : ''}
    ${next ? `<div class="deps">交给 ${next}</div>` : ''}
    ${t.action === 'consult' && !t.source && !deps ? msg('未关联设计输入或前序交付，不能据此认定图板已核对。') : ''}
    ${!past && live?.state === 'queued' ? msg(S.roles[t.duty || S.agents.find(a => a.id === t.agent)?.role]?.check || '') : ''}
    ${t.feedback ? msg('修改意见 · ' + t.feedback) : ''}
    ${e ? info('校验摘要', e.sha256) + msg(e.check) : ''}
    ${pending ? info('研判接入', modelName(model)) + msg(modelHint(model)) : selectedSolver(t.action)}
    <div class="actions">${actions}</div>
    ${result ? resultDetails(t.action, result.data) : ''}`,
    null,
    '',
    true,
  );
  if ($('attempt'))
    $('attempt').onchange = (e) =>
      taskDetails(
        id,
        Number(e.target.value) === r.history.at(-1).attempt ? undefined : Number(e.target.value),
      ).catch(failure);
}

async function eda(action, p = {}) {
  if (!cli.session) throw Error('先读取并选择目标会话');
  return api('eda.' + action, { session: cli.session, ...p });
}
async function syncEditor() {
  const snap = await eda('snapshot');
  cli.snapshot = snap;
  if (snap.preview_error) cli.report = { preview_error: snap.preview_error };
  if (cli.tree) cli.tree.active = snap.document;
  await refresh();
  return snap;
}
function nativeWrite(action) {
  const s = cli.snapshot;
  const edit = ['schematic', 'pcb'].includes(action);
  const label = { pcb: 'PCB 补丁', schematic: '原理图补丁', undo: '回退最近位移', save: '保存当前文档' }[
    action
  ];
  dialog(
    label,
    info('工程 ID', s.project) +
      info('文档 ID', s.document) +
      info('快照指纹', s.snapshot_hash) +
      (edit
        ? field('patch', '补丁 JSON', '<textarea name="patch" class="mono" rows="8" required></textarea>')
        : '') +
      msg('此操作会改动真实画布或文件。确认副本、目标文档和当前快照一致后，输入指纹末 6 位。') +
      field('confirm', '确认码 · ' + s.snapshot_hash.slice(-6)),
    async (p) => {
      if (p.confirm !== s.snapshot_hash.slice(-6)) throw Error('确认码不匹配');
      const data = { expected: s.snapshot_hash, confirm: s.snapshot_hash };
      if (edit) data.patch = JSON.parse(p.patch);
      try {
        cli.report = await eda(action, data);
        await syncEditor();
        notify('操作完成，已重新读取画布');
      } catch (e) {
        cli.snapshot = null;
        renderEDA();
        modal.close();
        failure(e);
        notify('请先回读现场，勿自动重发。' + e.message, true);
      }
    },
    '确认执行',
    true,
  );
}
async function operate(op, v) {
  switch (op) {
    case 'kb-agent':
    case 'kb-job': {
      if (modal.open) modal.close();
      const [taskId, attempt] = String(v).split('@');
      knowledgeDest = op === 'kb-agent' ? { agent: v }
        : { task: Number(taskId), attempt: Number(attempt) || undefined };
      mode = 'knowledge';
      render();
      break;
    }
    case 'see-output':
      if (modal.open) modal.close();
      openOutput = { task: Number(v.split('@')[0]), attempt: Number(v.split('@')[1]) || 0 };
      mode = 'review';
      render();
      break;
    case 'talk-job':
      if (modal.open) modal.close();
      await window.ewCollab.open({ api, refresh, notify, state: S, project, job: Number(v) });
      break;
    case 'journal-open':
      await journalOpen(v);
      break;
    case 'journal-latest':
      mode = 'journal';
      Object.assign(journalView, {key:undefined, scope:'', tab:'records', query:collection(S)?.progress?.recordQuery || ''});
      render();
      break;
    case 'journal-handoffs':
      mode = 'journal';
      Object.assign(journalView, {key:undefined, scope:'', tab:'handoffs', query:''});
      render();
      break;
    case 'journal-tab':
      journalView.tab = v;
      journalView.query = '';
      drawJournal();
      break;
    case 'journal-scope':
      journalView.scope = v;
      if (v && v !== project && journalData.some(b => b.id === v)) {
        resetProject(v);
        mode = 'journal';
        await refresh();
      } else drawJournal();
      break;
    case 'journal-linked':
      if (modal.open) modal.close();
      mode = 'journal';
      journalView.key = undefined;
      journalView.scope = project;
      journalView.tab = 'records';
      journalView.query = journalId(Number(v));
      render();
      break;
    case 'journal-reload':
      await refresh();
      break;
    case 'journal-export':
      journalExport();
      break;
    case 'close':
      modal.close();
      break;
    case 'projects':
      projectDialog();
      break;
    case 'project':
      modal.close();
      $('notice').className = '';
      resetProject(v);
      if (collection(S)?.boards.some(b=>b.id===v)) mode = 'review';
      await refresh();
      break;
    case 'director-back':
      modal.close();
      return operate('mode','director');
    case 'director-job': {
      const j = directorState.jobs.find(row=>row.id===v);
      const r = await api('show',{task:j.task},false,j.project);
      const data = r.evidence?.result.data;
      const fields = data ? [['研判',data.advice],['证据',data.evidence],['待核实',data.open_items],['交接',data.next_step]] : [['进度',r.task.summary||j.reason||'正在研判']];
      dialog(j.title, msg(j.project+' · #'+j.task+' · '+dutyLabel(j.role)) +
        fields.filter(([,value])=>value).map(([label,value])=>'<h3>'+label+'</h3><p class="dir-text">'+esc(value)+'</p>').join('') +
        msg('前置工单　'+(j.after.join('、') || '无'))+msg('运行　'+(r.task.run||'待领取')),null,'',true);
      break;
    }
    case 'director-action': {
      const plan = directorState.plan;
      const change = async () => {await api('director.'+v,{plan}); await renderDirector();};
      if (v==='stop') dialog('结束本轮调度',msg('停止派单且本轮不可重启。已发出的研判仍会记账。'),change,'结束本轮');
      else await change();
      break;
    }
    case 'director-answer': {
      const plan = directorState.plan, i = directorState.issues.find(item=>item.id===v);
      dialog('补充资料',msg(i.question)+msg('仅作为后续评审输入，可能提交给已授权模型。请勿填写密码、密钥或个人信息。不会改变硬件放行状态。')+
        field('answer','补充说明','<textarea name="answer" required maxlength="1500" rows="4"></textarea>'),
        async ({answer})=>{await api('director.answer',{plan,topic:v,answer}); await renderDirector();},'保存说明');
      break;
    }
    case 'mode':
      mode = v;
      render();
      if (mode === 'work') await loadBoard();
      break;
    case 'flow':
      showFlow = true;
      render();
      break;
    case 'flow-fit':
      flow.fit();
      break;
    case 'flow-zoom':
      flow.zoom(Number(v));
      break;
    case 'flow-reset':
      flow.reset();
      break;
    case 'source':
      showFlow = false;
      source = v;
      mode = 'work';
      render();
      await loadBoard();
      break;
    case 'refresh':
      await refresh();
      await loadBoard(true);
      notify('已刷新');
      break;
    case 'new':
      hire(v);
      break;
    case 'models': {
      // The latest status already contains the local profiles. Opening the panel needs no round trip.
      const selected = v ? binding(v) : null;
      connections(selected?.family || selected?.provider || 'codex', v || current()?.id, selected?.id);
      break;
    }
    case 'binding':
      changeProfile(v);
      break;
    case 'taskBinding':
      changeProfile(report.task.agent, report.task.id);
      break;
    case 'specialize':
      dialog(
        '自定义岗位',
        field('like', '继承岗位', `<select name="like">${selectRoles('mechanical')}</select>`) +
          field('code', '岗位 ID，例如 thermal') +
          field('title', '岗位名称') +
          field('mission', '职责说明', '<textarea name="mission" required rows="4"></textarea>') +
          msg('继承其默认技能、受控工程能力和验收要求。'),
        async (p) => {
          await api('specialize', p);
          await refresh();
          hire(p.code);
        },
        '保存并招聘',
      );
      break;
    case 'pause':
      await api('member', { agent: v, paused: !S.agents.find((a) => a.id === v).paused });
      await refresh();
      break;
    case 'profile':
      profile(v);
      break;
    case 'collab':
      if (!window.ewCollab?.open) throw Error('协作中心暂未加载，请刷新页面。');
      await window.ewCollab.open({ api, refresh, notify, state: S, project });
      break;
    case 'architect':
      architectDialog();
      break;
    case 'wish':
      wish();
      break;
    case 'suggest': {
      const { roles } = await api('suggest', { text: $('wishText').value });
      for (const el of modal.querySelectorAll('[name="rolelist"]')) el.checked = roles.includes(el.value);
      break;
    }
    case 'run': {
      const r = await api('run');
      await refresh();
      const waiting = r.tasks.filter((t) => currentJob(t) && t.state === 'queued' && t.action === 'consult').length;
      notify(
        '已交付 ' +
          jobsDone() +
          ' / ' +
          currentJobs().length +
          (waiting ? ' · ' + waiting + ' 张研判工单待处理' : '') +
          (issues().length ? ' · ' + issues().length + ' 张异常工单' : ''),
      );
      break;
    }
    case 'demo':
      await api('demo', { size: v });
      await api('run');
      await refresh();
      break;
    case 'plan': {
      const { jobs, fingerprint } = await api('propose');
      if (!jobs.length) {
        dialog(
          '按输入排程',
          msg('还没有匹配的设计输入。项目可从结构尺寸和原理图蓝图、官方 EDA 快照、电源预算或 BOM 等开始。') +
            btn('put', 'upload', '导入 JSON', '', 'outline'),
        );
        break;
      }
      dialog(
        '按输入排程 · ' + jobs.length + ' 张工单',
        msg('复用在岗成员和相同工单。仅加入所选工作与必要前序，测试和审查范围跟随选择。') +
          '<div class="checks proposed">' +
          jobs
            .map(
              (job, i) =>
                `<label><input type="checkbox" name="include" value="${i}" checked>${esc(job.title)} <small>${esc(S.roles[job.role].title)}</small></label>`,
            )
            .join('') +
          '</div>',
        async () => {
          const selected = Array.from(modal.querySelectorAll('[name="include"]:checked')).map((c) =>
            Number(c.value),
          );
          const r = await api('schedule', { fingerprint, selected });
          showFlow = true;
          mode = 'work';
          await refresh();
          notify('新建 ' + r.created.length + ' 张 · 沿用 ' + r.reused.length + ' 张');
        },
        '确认排程',
        true,
      );
      break;
    }
    case 'assign':
      assign(v);
      break;
    case 'input':
    case 'put':
      await editInput(v);
      break;
    case 'protection':
      protectionDialog(v);
      break;
    case 'protection-part':
      await protectionPart(...JSON.parse(v));
      break;
    case 'archive':
      dialog(
        '工程文档 · ' + archived().length,
        archived()
          .map((doc) =>
            btn(
              'cached',
              doc.type === 'pcb' ? 'board' : 'link',
              doc.title,
              doc.key,
              'row ' + (doc.key === source ? 'selected' : ''),
            ),
          )
          .join('') + msg('离线快照。查看本地数据不会切换原生编辑器。'),
        null,
        '',
        true,
      );
      break;
    case 'cached':
      modal.close();
      showFlow = false;
      source = v;
      mode = 'work';
      render();
      await loadBoard();
      break;
    case 'inputs':
      showInputs();
      break;
    case 'filter':
      agentFilter = v;
      tab = 'tasks';
      mode = 'work';
      render();
      await loadBoard();
      $('tableWrap').scrollTop = 0;
      break;
    case 'tab':
      tab = v;
      renderConsole();
      $('tableWrap').scrollTop = 0;
      break;
    case 'task':
      await taskDetails(v);
      break;
    case 'adopt': {
      const task = report.task,
        p = report.evidence.result.data.proposal;
      const previous = S.inputs[p.source]?.sha256 || '';
      const old = previous ? await api('get', { source: p.source }) : null;
      const keys = [...new Set([...Object.keys(old || {}), ...Object.keys(p.value)])];
      const changed = keys.filter((k) => JSON.stringify(old?.[k]) !== JSON.stringify(p.value[k]));
      dialog(
        '核对输入提案 · ' + p.source,
        msg('采用将更新设计输入并重排关联工单。原有建议保留在历史中，真实 EDA 画布不受影响。') +
          info('来源', '#' + task.id + ' · ' + agentName(task.agent)) +
          info('变化字段', changed.join('、') || '无') +
          (old ? `<details><summary>当前输入</summary>${viewJson(old)}</details>` : '') +
          title('拟采用的完整输入') +
          viewJson(p.value),
        async () => {
          const out = await api('adopt', { task: task.id, expected: task.run, previous });
          await refresh();
          notify('已写入 ' + out.source + ' v' + out.revision + '，可按输入排程');
        },
        '采用这份输入',
        true,
      );
      break;
    }
    case 'model': {
      const task = report.task;
      const model = binding(task.agent);
      if (task.id !== Number(v) || task.action !== 'consult' || task.state !== 'queued' || !runnable(model))
        throw Error('当前工单或模型接入状态已变，请先刷新。');
      dialog(
        '执行一次模型研判',
        info('接入配置', model.id) +
          info('提供方', model.provider) +
          info('模型', model.model || '客户端默认模型') +
          info('工单', '#' + task.id + ' · ' + task.title) +
          info('负责人', agentName(task.agent)) +
          info('关联输入', task.source || '无') +
          msg(
            '本次将工单要求、岗位记忆、技能正文、关联输入和前置证据发送给上述接入，可能消耗模型额度。请确认允许共享这些资料。结果进入待复核。',
          ),
        async () => {
          modal.close();
          try {
            await api('model', { confirm: model.id, task: task.id });
          } finally {
            await refresh();
          }
          await taskDetails(task.id);
        },
        '调用一次',
      );
      break;
    }
    case 'retry':
    case 'accept':
      await api('decide', { task: Number(v), decision: op, expected: report.task.run });
      modal.close();
      await refresh();
      notify(op === 'accept' ? '已接收交付，未执行生产操作' : '已重新排队');
      break;
    case 'return':
      dialog(
        '退回 #' + v + ' 并重排下游',
        field('reason', '修改要求', '<textarea name="reason" rows="4" required></textarea>') +
          msg('依赖这份交付的下游结果和接收状态同时失效，历史版本仍可查阅。'),
        async (p) => {
          const result = await api('decide', {
            decision: 'return',
            task: Number(v),
            expected: report.task.run,
            reason: p.reason,
          });
          await refresh();
          notify('已重排 ' + result.invalidated.length + ' 张工单');
        },
        '退回',
      );
      break;
    case 'export': {
      const out = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(out);
      a.download = 'EW-' + report.task.id + '-v' + report.task.attempt + '.json';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      break;
    }
    case 'fit':
      board.fit();
      break;
    case 'schematic-pixels':
      board.inspectPixels();
      break;
    case 'zoom':
      board.enlarge(Number(v));
      break;
    case 'focus':
      board.focus(v);
      break;
    case 'ref':
    case 'locate':
      modal.close();
      showFlow = false;
      renderTools();
      selectRef(v, true);
      break;
    case 'net':
      modal.close();
      showFlow = false;
      renderTools();
      selectNet(v);
      break;
    case 'find':
      find();
      break;
    case 'layers':
      layerDialog();
      break;
    case 'toggle':
      board.opts[v] = !board.opts[v];
      board.refresh();
      renderTools();
      renderLegend();
      $('layerRows')?.redraw();
      break;
    case 'layer': {
      const l = Number(v);
      if (board.layers.has(l)) board.layers.delete(l);
      else board.layers.add(l);
      board.refresh();
      renderInspector();
      $('layerRows')?.redraw();
      break;
    }
    case 'expand':
      $('stage').classList.toggle('expanded');
      break;
    case 'probe': {
      const result = await api('eda.probe');
      cli = { session: '', probe: result, tree: null, snapshot: null, report: null };
      renderEDA();
      notify('已读取 ' + result.sessions.length + ' 个活动会话');
      break;
    }
    case 'documents':
      cli.tree = await eda('documents');
      renderEDA();
      break;
    case 'document':
      cli.snapshot = null;
      cli.report = null;
      await eda('select', { project: cli.tree.project, document: v });
      await syncEditor();
      notify('已打开并同步所选文档');
      break;
    case 'snapshot':
      await syncEditor();
      notify('已同步设计输入');
      break;
    case 'nativeCheck':
      cli.report = await eda('check');
      if (cli.snapshot?.snapshot_hash !== cli.report.snapshot_hash) cli.snapshot = null;
      renderEDA();
      notify(cli.report.passed ? '原生检查通过，请核对检查范围' : '原生检查未通过', !cli.report.passed);
      break;
    case 'nativeWrite':
      nativeWrite(v);
      break;
    case 'nativeAudit': {
      const role = v === 'pcb' ? 'layout' : 'schematic';
      const id = S.agents.find((a) => !a.paused && a.role === role)?.id || (await api('new', { role })).agent;
      const task = await api('assign', { agent: id, action: v + '_review' });
      await api('run');
      await refresh();
      await taskDetails(task.task);
      break;
    }
    case 'docs':
      dialog(
        '官方 CLI 文档',
        field(
          'area',
          '命名空间',
          '<select name="area"><option value="api">编辑器 API</option><option value="format">文件格式</option></select>',
        ) +
          field('query', '检索词') +
          '<div id="docsResult"></div>',
        async (p) => {
          $('docsResult').innerHTML = viewJson(await api('eda.docs', p));
          return true;
        },
        '查询',
        true,
      );
      break;
    case 'copyCmd':
      await navigator.clipboard.writeText('python -m edgewright eda -- ' + v);
      notify('已复制终端命令');
      break;
    case 'help':
      dialog(
        '工作台帮助',
        `<p>先输入需求，或导入结构、蓝图和预算数据。通过「新建工程师」增减岗位，派工时可指定前置工单。点击工单查看报告、历史与退回操作。</p>
      <p>运行按钮只执行本地工程工具。模型研判可由桌面宿主通过 MCP 领取，也可在「工程团队」绑定模型后逐单调用。运行失败表示没有完成检查。检查未通过表示已有结果，需先处理具体问题，相关工单才能验收。</p>
      ${btn('models', 'link', '模型接入与配置教程', '', 'outline')}
      ${info('搜索位号 / 网络', 'F')}${info('缩放', '滚轮 · + / −')}${info('平移画布', '拖动')}${info('复位视角', '双击或 0')}${info('关闭对话框', 'Esc')}
      ${msg('本地单人使用。请勿转发工作台链接。示例中的独立回归数据不可当作实测结果。')}`,
      );
      break;
  }
}
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-op]');
  if (!el || (loading && el.dataset.op !== 'close')) return;
  operate(el.dataset.op, el.dataset.v || '').catch((err) => {
    if (modal.open && $('dialogError')) $('dialogError').textContent = err.message;
    else failure(err);
  });
});
document.addEventListener('change', (e) => {
  if (e.target.id === 'sessions') {
    cli.session = e.target.value;
    cli.tree = null;
    cli.snapshot = null;
    cli.report = null;
    renderEDA();
  }
});
document.addEventListener('keydown', (e) => {
  if (e.target.closest('tr[data-op]') && e.key === 'Enter') e.target.closest('tr').click();
  if (modal.open || mode !== 'work' || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key.toLowerCase() === 'f') find();
  if (e.key === '0' && !e.target.closest('input, textarea, select, [contenteditable]')) {
    if (showFlow) flow.fit();
    else board.fit();
  }
});
const split = document.querySelector('.split');
split.onpointerdown = (e) => {
  split.setPointerCapture(e.pointerId);
  $('stage').classList.remove('expanded');
};
function setBottom(h) {
  const max = $('stage').clientHeight - 215;
  $('stage').style.setProperty('--bottom', Math.max(84, Math.min(max, h)) + 'px');
}
split.onpointermove = (e) => {
  if (split.hasPointerCapture(e.pointerId)) setBottom($('stage').getBoundingClientRect().bottom - e.clientY);
};
split.onkeydown = (e) => {
  if (['ArrowUp', 'ArrowDown'].includes(e.key))
    setBottom($('console').clientHeight + (e.key === 'ArrowUp' ? 25 : -25));
};
document.querySelectorAll('[data-ico]').forEach((el) => (el.innerHTML = ic(el.dataset.ico, 18)));
function theme(dark) {
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  const el = $('colorMode');
  el.title = dark ? '切换到浅色' : '切换到深色';
  el.setAttribute('aria-label', el.title);
  el.innerHTML = ic(dark ? 'sun' : 'moon', 18);
}
$('colorMode').onclick = () => {
  theme(document.documentElement.dataset.theme !== 'dark');
  try {
    localStorage.setItem('ew.theme', document.documentElement.dataset.theme);
  } catch {}
};
try {
  theme(localStorage.getItem('ew.theme') === 'dark');
} catch {
  theme(false);
}
// A collection points only to first-level workspaces exposed by this authenticated server.
function collection(s) {
  try {
    const group = JSON.parse(s.meta.studio_collection || 'null');
    if (!group?.boards?.length || !group.boards.some(b => b.id === group.home) ||
        !group.boards.every(b => s.projects.includes(b.id) && typeof b.name === 'string')) return null;
    return group;
  } catch { return null; }
}
let journalSeq = 0;
const journalView = { tab: 'tasks', scope: '', query: '', scroll: 0 };
const journalLabels = { tasks: '交互工单', handoffs:'工单交接', messages: '会话', runs: '运行版本', events: '项目动态', records: '阶段成果', issues: '待核实' };
let journalData = [];
const journalStamp = at => at ? new Date(at * 1000).toLocaleString('zh-CN', { hour12: false }) : '';
const journalId = n => '#' + String(n).padStart(2, '0');
const readableSummary = value => String(value || '').split('证据相对于')[0].trim();

function journalVersion(s) {
  return JSON.stringify([s.events[0]?.id, s.inputs['dev-history'], s.meta.studio_collection, s.tasks.length, s.handoffs]);
}
function handoffRows(s, archive, tasks) {
  const h = s.handoffs, rows = [], progress = collection(s)?.progress;
  function add(title, body, ids = [], affected = [], artifact = '') {
    const all = [...ids, ...affected];
    const owners = new Set(tasks.filter(t => ids.includes(t.id)).map(t => t.writer));
    rows.push({ title, body, writer:[...owners].join('、'), tasks:all, direct:ids, affected, artifact });
  }
  if (!h) {
    add('服务待更新', '当前工作台服务尚未加载交接统计。');
    return rows;
  }
  for (const v of Object.values(progress?.independentReview || {})) {
    const record = archive.records?.find(r => r.uid === v.uid);
    if (record) add('独立评审 · ' + v.pages + ' 页', record.title + '。正式基线为 ' + v.formal_index +
      (record.tasks?.length ? '。请核对关联工单版本。' : '。成果尚未关联工单，不能沿用正式基线的签收。'), record.tasks, [], record.uid);
  }
  const {local, host, bound} = h.ready;
  add('可领取 · 本地 ' + local.length + '　宿主 ' + host.length + '　绑定模型 ' + bound.length,
    '本地检查只运行确定性工具。宿主工单须由桌面助手领取，绑定模型仍需运行授权和额度。');
  for (const [label, ids] of [['本地检查',local],['等待宿主领取',host],['等待绑定模型执行',bound]]) {
    if (ids.length) add(label + ' · ' + ids.length + ' 张', '点击工单查看输入和接手人。', ids);
  }
  for (const w of h.waits) add('等待处理 · ' + w.tasks.length + ' 张，影响下游 ' + w.affected.length + ' 张',
    w.reason, w.tasks, w.affected);
  const repairs = tasks.filter(t => currentJob(t) && (t.verdict === 'block' || t.needs_revision)).map(t => t.id);
  if (repairs.length) add('检查未通过或需修订 · ' + repairs.length + ' 张', '按工单的输入版本核实。旧版结论不能直接转成新版缺陷或放行依据。', repairs);
  if (h.unlinked.length) add('缺少显式输入 · ' + h.unlinked.length + ' 张', '这些研判只绑定了题面，没有工程输入或前序工单。历史记录仅供追溯，复用时请关联同版证据。', h.unlinked);
  if (h.historical.length) add('历史已隔离 · ' + h.historical.length + ' 张', '保留原始队列记录，执行器会跳过这些工单。', h.historical);
  return rows;
}
async function boardLog(b, active) {
  const call = (a, p) => api(a, p, true, b.id);
  const s = b.id === active.project ? active : await call('status', {});
  const archive = s.inputs['dev-history'] ? await call('get', { source: 'dev-history' }) : {};
  let activity;
  if (s.activity_enabled) activity = await call('activity', {});
  else {
    // Older, still-running servers expose only the latest 120 events in status.
    const hub = await call('hub', {});
    const events = [...new Map([...(archive.events || []), ...s.events].map(x => [x.id, x])).values()];
    const runs = [...(archive.runs || [])];
    const changed = s.tasks.filter(t => t.attempt && !runs.some(r => r.task === t.id && r.attempt === t.attempt && r.ended));
    for (const t of changed) {
      const detail = await call('show', { task: t.id });
      for (const r of detail.history) {
        const i = runs.findIndex(x => x.task === t.id && x.attempt === r.attempt);
        const row = { task: t.id, attempt: r.attempt, started: r.started, ended: r.ended, worker: r.worker, error: r.error };
        if (i === -1) runs.push(row);
        else runs[i] = row;
      }
    }
    activity = { events, runs, messages: hub.messages };
  }
  const names = Object.fromEntries(s.agents.map(a => [a.id, a.name]));
  const name = id => id === 'owner' ? '负责人' : names[id] || id || '';
  const byId = Object.fromEntries(s.tasks.map(t => [t.id, t]));
  const chat = activity.messages.map(x => ({ ...x, writer: name(x.author), archived: archive.archivedAnswerIds?.includes(x.id) }));
  const tasks = s.tasks.map(t => ({ ...t, task: t.id, writer: name(t.agent), body: t.route_waiting || t.summary || t.waiting || t.feedback,
    count: chat.filter(x => x.task === t.id).length, at: Math.max(0,...activity.events.filter(e => e.task === t.id).map(e => e.at)) }));
  const runs = activity.runs.map(x => ({ ...x, at: x.ended || x.started, title: byId[x.task]?.title,
    writer: name(byId[x.task]?.agent), body: x.error || (x.ended ? '已归档' : '执行中') }));
  const events = activity.events.map(x => ({ ...x, title: eventsText[x.kind] || ({running:'开始执行',done:'提交结果',answer:'研判答复'})[x.kind] || x.kind, body:x.note,writer:name(x.agent) }));
  return { ...b, version:journalVersion(s), protection:s.protection, tasks, messages: chat, runs, events, records: archive.records || [], issues: archive.issues || [],
    handoffs: handoffRows(s,archive,tasks), filesRoot: archive.filesRoot, provenance: archive.provenance, titles: byId };
}

async function loadJournal() {
  const seq = ++journalSeq, active = S, group = collection(active);
  const boards = group?.boards || [{ id: active.project, name: active.name }];
  const key = JSON.stringify(boards);
  if (journalView.key !== key) {
    if (journalView.key !== undefined) Object.assign(journalView, {tab:'tasks',scope:'',query:''});
    journalView.key = key;
    journalData = [];
  }
  if (!$('ewJournal') || !journalData.length) $('other').innerHTML = '<div class="room">读取工单和开发记录…</div>';
  try {
    const data = await Promise.all(boards.map(b => boardLog(b, active)));
    if (mode !== 'journal' || seq !== journalSeq || active !== S) return;
    journalData = data;
    drawJournal();
  } catch (e) {
    if (mode !== 'journal' || seq !== journalSeq) return;
    $('other').innerHTML = '<section class="room">' + msg(e.message) + btn('journal-reload','refresh','重新读取','','outline') + '</section>';
  }
}

function journalRows(kind) {
  const seen = new Map(), rows = [];
  for (const b of journalData) {
    if (journalView.scope && journalView.scope !== b.id) continue;
    for (const x of b[kind]) {
      const item = { ...x, b, linked: [{ b, ids:x.tasks || [] }] };
      if (x.uid && seen.has(x.uid)) { seen.get(x.uid).linked.push(...item.linked); continue; }
      if (x.uid) seen.set(x.uid, item);
      rows.push(item);
    }
  }
  if (!['tasks','issues','handoffs'].includes(kind)) rows.sort((a,b) => b.at - a.at);
  if (kind === 'issues' && collection(S)?.progress?.currentIssues?.length) {
    const current = new Set(collection(S).progress.currentIssues);
    rows.sort((a,b) => Number(current.has(b.uid)) - Number(current.has(a.uid)));
  }
  return rows;
}

function journalExport() {
  const payload = journalData.filter(b => !journalView.scope || b.id === journalView.scope);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type:'application/json' }));
  a.download = (journalView.scope || S.main) + '-开发记录.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

async function journalOpen(value) {
  const [target, action, id, attempt] = JSON.parse(value);
  const b = journalData.find(b => b.id === target);
  if (!b || (id && !b.titles[id])) throw Error('工程或工单已变更，请刷新。');
  if (action === 'path') {
    await navigator.clipboard.writeText(attempt);
    notify('已复制本机路径');
    return;
  }
  if (target !== project) {
    resetProject(target);
    mode = 'journal';
    await refresh();
  }
  if (project !== target || S.project !== target) return;
  if (action === 'output') return operate('see-output', String(id) + (attempt ? '@'+attempt : ''));
  if (action === 'artifact') {
    openOutput = {item: attempt};
    mode = 'review';
    render();
    return;
  }
  if (action === 'work') return operate('mode','work');
  if (action === 'talk') return operate('talk-job', id);
  if (action === 'room') return window.ewCollab.open({api,refresh,notify,state:S,project,room:attempt});
  return taskDetails(id, attempt);
}

function previousQueue(t, group = collection(S)) {
  return t.state === 'queued' && !t.attempt && group?.progress?.priorQueue?.[t.b.id]?.[t.id] === t.title &&
    typeof t.title === 'string';
}
function drawJournal() {
  if (mode !== 'journal' || !journalData.length) return;
  const { scope, tab, query } = journalView, root = $('other');
  const group = collection(S), buttons = [];
  const count = kind => journalRows(kind).length;
  const entries = journalRows('tasks');
  const priorCount = entries.filter(t => previousQueue(t,group)).length;
  const issueCount = entries.filter(t => t.verdict === 'block').length;
  const revisionCount = entries.filter(t => needsRevision(t, t.b.id, group)).length;
  const pendingPages = entries.filter(t => t.run && t.state==='done' && !t.decision && t.verdict==='review' &&
    group?.progress?.pageChecks?.[t.b.id]?.[t.id]===t.run).length;
  if (journalData.length > 1) buttons.push(btn('journal-scope','','全部板卡','',!scope ? 'selected':''));
  for (const b of journalData) buttons.push(btn('journal-scope','', b.name + ' · ' + b.tasks.length, b.id,scope === b.id || journalData.length === 1 ? 'selected':''));
  const tabs = Object.entries(journalLabels).map(([key, label]) => {
    const n = count(key);
    return n || !['issues','records'].includes(key) ? btn('journal-tab','',key === 'handoffs' ? label : label + ' ' + n,key,tab === key ? 'selected':'') : '';
  }).join('');
  const provenance = journalData.find(x => x.provenance)?.provenance;
  const constraints = journalData.filter(b => (!scope || scope === b.id) && b.protection &&
    (b.protection.target || Object.keys(b.protection.pending).length)).map(b => {
    const p = b.protection, pending = Object.keys(p.pending).length;
    const text = pending ? pending + ' 颗待补充' : (p.count ?? '待核') + ' 位号 · 目标 ' + p.target.join('～');
    const variant = Object.values(group?.progress?.independentReview || {}).find(v => b.records.some(r => r.uid === v.uid));
    return btn('protection', 'shield', (variant?.formal_index || b.name) + ' · 保护六问 · ' + text, b.id, 'outline');
  }).join('');
  const oldScroll = $('jrRows')?.scrollTop || 0;
  const preserve = $('ewJournal')?.dataset.tab === tab + scope;
  const editing = document.activeElement?.id === 'jrSearch';
  root.innerHTML = `<section id="ewJournal" data-tab="${esc(tab + scope)}">
    <div class="jr-head"><div><small>开发记录</small><h1>${esc(group?.title || S.name)}</h1></div>
    <div class="jr-tools">${constraints}${btn('journal-reload','refresh','刷新','','outline')}${btn('journal-export','download','导出记录','','outline')}</div></div>
    <div class="jr-scopes"><div>${buttons.join('')}</div>
    <span>${pendingPages ? (group?.progress?.independentReview ? '正式基线 ' : '本轮 ') + pendingPages + ' 页待复核 · ' : ''}累计 ${entries.filter(t => t.state === 'done').length} / ${entries.length} 已交付 · ${entries.filter(t => t.decision === 'accepted').length} 已签收${priorCount ? ' · 历史排队 ' + priorCount : ''}${issueCount ? ' · <b>' + issueCount + ' 张检查未通过</b>' : ''}${revisionCount ? ' · <b>' + revisionCount + ' 张需修订</b>' : ''}</span></div>
    <div class="jr-panel"><div class="jr-tabs">${tabs}<div class="spacer"></div><input id="jrSearch" type="search" aria-label="搜索开发记录" placeholder="搜工单号、工程师、网络或文件" value="${esc(query)}"></div>
    <div id="jrRows"></div></div>
    <div class="jr-note">${esc(provenance || '按工程保存工单、会话与运行版本。')} ${tab === 'records' ? '阶段成果日期采用文件修改时间。' : '点击工单查看交付和历史版本，选择讨论可继续追问。'}</div>
  </section>`;
  $('jrSearch').oninput = e => { journalView.query = e.target.value; journalList(); };
  journalList();
  if (preserve) $('jrRows').scrollTop = oldScroll;
  if (editing) $('jrSearch').focus();
}
function journalList() {
  const { tab, query } = journalView;
  const q = query.trim().toLowerCase();
  const rowList = journalRows(tab).filter(x => {
    const ids = x.task ? [x.task] : x.linked.flatMap(y => y.ids);
    if (/^#\d+$/.test(q)) return ids.includes(Number(q.slice(1)));
    return [x.title,x.body,x.b.name,x.writer,x.agent,x.author,x.b.titles[x.task]?.title,...(x.files || [])]
      .filter(Boolean).join(' ').toLowerCase().includes(q);
  });
  $('jrRows').innerHTML = rowList.map(x => {
    const b=x.b, id=x.task;
    const op = (action,label,icon='',task=id,more,board=b,style='outline') =>
      btn('journal-open',icon,label,JSON.stringify([board.id,action,task,more]),style);
    const boardName = x.linked.length > 1 ? '两板共用' : b.name;
    const boardButton = x.linked.length > 1 ? tag(boardName) : op('work',boardName,'',null,null,b,'jr-board');
    const number = id ? journalId(id) : '';
    let heading = x.title || '', body = x.body || '', actions='', extra='', detail='';
    if (tab === 'handoffs') {
      const refs = ids => ids.map(n => op('task',journalId(n),'',n,null,b,'strip')).join('');
      const links = refs(x.direct) + (x.affected.length ? '<br>受影响　' + refs(x.affected) : '');
      if (links) extra = x.tasks.length <= 5 ? links :
        '<details class="jr-files"><summary>查看 ' + x.tasks.length + ' 张工单</summary>' + links + '</details>';
      if (x.artifact && S.review_enabled) actions += op('artifact','看图','layers',null,x.artifact);
    } else if (tab === 'tasks') {
      body = readableSummary(body);
      heading = number + '　' + heading;
      extra = !x.historical && previousQueue(x) ? tag('历史排队', 'queued') : status(x, b.id);
      detail = '运行 ' + x.attempt + ' 次 · 会话 ' + x.count + ' 条';
    } else if (tab === 'messages') {
      heading = (x.archived ? '归档答复' : '消息') + (id ? ' · ' + number + ' ' + (b.titles[id]?.title || '') : '');
      if (x.archived && body.includes('证据相对于')) {
        extra = '<details class="jr-files"><summary>文件与校验值</summary><p>' + esc(body.slice(body.indexOf('证据相对于'))) + '</p></details>';
        body = readableSummary(body);
      }
      actions += op('room','进入会话','team',null,x.room);
    } else if (tab === 'runs') {
      heading = number + ' · 第 ' + x.attempt + ' 次　' + heading;
      detail = ({local:'本地工具',host:'宿主',human:'人工'})[x.worker] || x.worker;
    } else if (tab === 'events') {
      heading = [number,heading].filter(Boolean).join(' · ');
    } else {
      detail = tab === 'records' ? '文件修改时间' : '评审记录';
      const current = collection(S)?.progress?.currentIssues;
      if (tab === 'issues' && current?.length) {
        detail = current.includes(x.uid) ? '本轮待核实' : '历史评审记录 · 选版和尺寸以本轮资料为准';
      }
      const links = x.linked.map(y => y.ids.map(n => op('task',y.b.name+' '+journalId(n),'',n,null,y.b,'strip')).join('')).join('');
      const files = (x.files || []).map(f => `<div><code>${esc(f)}</code>${op('path','复制路径','',null,b.filesRoot + '\\' + f.replaceAll('/','\\'))}</div>`).join('');
      extra = `<details class="jr-files"><summary>关联工单与文件（${x.files?.length || 0}）</summary>${links}${files}</details>`;
      if (tab === 'records' && S.review_enabled) actions += op('artifact','看图','layers',null,x.uid);
    }
    if (id && b.titles[id]) {
      if (tab === 'tasks' && S.review_enabled) actions += op('output','看图','layers',id);
      if (tab === 'runs' && S.review_enabled) actions += op('output','本次产物','layers',id,x.attempt);
      actions += op('task', tab === 'runs' ? '查看此版' : '查看工单', '', id, tab === 'runs' ? x.attempt : null);
      if (tab === 'tasks' && currentJob(b.titles[id])) actions += op('talk','讨论','team',id,null,b,'jr-talk');
    }
    return `<article><div class="jr-by">${boardButton}<span>${esc(x.writer)}</span><time>${esc(journalStamp(x.at))}</time></div>
      <div class="jr-copy"><strong>${esc(heading)}</strong> ${extra}<p>${esc(body)}</p>${detail ? '<small>'+esc(detail)+'</small>' : ''}</div>
      <div class="jr-tools">${actions}</div></article>`;
  }).join('') || msg(q ? '没有匹配的记录，试试其他工单号或关键词。' : '当前范围没有这类记录。');
}
async function init() {
  try {
    await refresh();
  } catch (e) {
    if (project && e.status === 400 && ['找不到项目', '项目路径无效'].includes(e.message)) {
      resetProject('');
      await refresh();
    } else throw e;
  }
  const landing = collection(S);
  if (startupView === 'knowledge' && S.knowledge_enabled) {
    if (startupProject && S.projects.includes(startupProject)) resetProject(startupProject);
    else if (landing && !project) resetProject(landing.home);
    mode = 'knowledge';
    await refresh();
  } else if (['journal','handoffs'].includes(startupView) || (!startupView && landing?.progress?.landing === 'records')) {
    const chosen = S.projects.includes(startupProject) ? startupProject : '';
    if (chosen && chosen !== project) resetProject(chosen);
    else if (!project && landing) resetProject(landing.home);
    journalView.scope = chosen;
    if (startupView === 'handoffs') journalView.tab = 'handoffs';
    else if (landing?.progress?.landing === 'records') journalView.tab = 'records';
    mode = 'journal';
    await refresh();
  } else if (startupView === 'director') await operate('mode', 'director');
  else if (landing && !project && !S.tasks.length && !S.agents.length && !sessionStorage.getItem('ew-project')) {
    resetProject(landing.home);
    mode = 'review';
    await refresh();
  } else if (startupView === 'review' || (!startupView && S.review_enabled)) await operate('mode','review');
  else if (landing && !startupView) await operate('mode', 'journal');
  else if (startupView === 'team') await operate('mode', 'team');
  else if (['architect', 'collab', 'models'].includes(startupView)) await operate(startupView);
  pollTimer = setInterval(async () => {
    if (loading || polling || document.querySelector('dialog[open]') || document.hidden) return;
    polling = true;
    try {
      await refresh(true);
      if (pollInterrupted) {
        pollInterrupted = false;
        notify('已重新连接工作台');
      }
    } catch (e) {
      if (sessionToken && !pollInterrupted) {
        pollInterrupted = true;
        notify('暂时无法连接工作台，正在重试。', true);
      }
    } finally {
      polling = false;
    }
  }, 4500);
}

function connectionCard(title, hint) {
  document.title = title + ' · EdgeWright';
  document.body.classList.add('connection-required');
  document.body.classList.remove('with-project-progress');
  $('project-progress').hidden = true;
  $('workspace').hidden = true;
  $('other').hidden = false;
  $('other').innerHTML = '<section class="connection-card" aria-labelledby="connection-title">' +
    '<h1 id="connection-title" tabindex="-1">' + esc(title) + '</h1>' + hint + '</section>';
  $('connection-title').focus({ preventScroll: true });
}

function requireSession() {
  sessionToken = '';
  sessionStorage.removeItem('ew-key');
  clearInterval(pollTimer);
  clearTimeout(noticeTimer);
  $('notice').className = '';
  $('notice').textContent = '';
  mode = 'disconnected';
  S = null;
  reviewModule?.leaveReview();
  document.querySelectorAll('dialog[open]').forEach((dialog) => dialog.close());
  connectionCard('请重新打开本机工作台',
    '<p>此标签页没有有效会话。请切回最近一次启动时打开的标签页。</p>' +
    '<p>如果工作台已重启，可再用原来的启动方式打开项目。Windows 可用 <strong>EdgeWright.cmd</strong>，终端可运行 <code>python -m edgewright serve --open -w "项目路径"</code>。</p>');
}

async function start() {
  if (!sessionToken) return requireSession();
  try {
    await init();
  } catch (e) {
    if (!sessionToken) return;
    connectionCard('暂时无法连接工作台',
      '<p>确认本机工作台进程仍在运行，再重试连接。</p>' + msg(e.message) +
      '<button id="retry-connection" class="outline" type="button">重试连接</button>');
    $('retry-connection').addEventListener('click', (event) => {
      event.currentTarget.disabled = true;
      start();
    }, { once: true });
  }
}

window.addEventListener('hashchange', () => {
  // A launcher URL may be pasted into this tab, which only changes its fragment.
  if (location.hash.length > 1) location.reload();
});
start();
