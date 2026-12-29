import { Board, adapt, layerColor, layerName } from './board.js';
import { graph, attach } from './flow.js';
const $ = (id) => document.getElementById(id);
const paths = {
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
  block: '阻断',
  info: '已交付',
  review: '待复核',
  done: '完成',
  failed: '执行失败',
  queued: '待处理',
  running: '执行中',
  accepted: '已接收',
};
const eventsText = {
  staff: '研发分工',
  new: '加入团队',
  profile: '模型变更',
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
const status = (t) => tag(stateText[state(t)], state(t));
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
const fmt = (n) => (Number.isFinite(n) ? n.toFixed(3) : '—');
let sessionToken = location.hash.slice(1) || sessionStorage.getItem('ew-key') || '';
if (location.hash) {
  sessionStorage.setItem('ew-key', sessionToken);
  history.replaceState({}, '', location.pathname);
}
let showFlow = false;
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
  polling = false;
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
const rows = () => S.tasks.filter((t) => !agentFilter || t.agent === agentFilter);
const jobsDone = () => currentJobs().filter((t) => t.state === 'done').length;
const currentJobs = () => S.tasks.filter(currentJob);

function notify(text, error = false) {
  $('notice').textContent = text;
  $('notice').className = error ? 'error visible' : 'visible';
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => ($('notice').className = ''), error ? 8500 : 3500);
}
async function api(action, params = {}, silent = false) {
  if (!silent) {
    loading++;
    document.body.classList.add('busy');
  }
  try {
    const res = await fetch('/api', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + sessionToken },
      body: JSON.stringify({ action, params, project }),
    });
    const body = await res.json();
    if (!res.ok) throw Error(body.error || '本地工作台连接失败');
    return body.data;
  } finally {
    if (!silent && --loading === 0) document.body.classList.remove('busy');
  }
}
function failure(e) {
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
  const old = project;
  const s = await api('status', {}, true);
  if (project !== old) return;
  if (
    skip &&
    S &&
    s.events[0]?.id === S.events[0]?.id &&
    s.projects.join() === S.projects.join() &&
    s.models_error === S.models_error &&
    JSON.stringify(s.models) === JSON.stringify(S.models)
  )
    return;
  S = s;
  if (!sources().includes(source)) source = sources()[0] || '';
  if (!source && s.tasks.length) showFlow = true;
  if (!s.tasks.length) showFlow = false;
  render();
  if (mode === 'work') await loadBoard();
}
function render() {
  if (!S) return;
  $('workspace').hidden = mode !== 'work';
  $('other').hidden = mode === 'work';
  const demo = { solo: '单人示例', pair: '双人示例', full: '全阵容示例' }[S.meta.demo];
  document.title = S.name + ' · EdgeWright';
  $('project').innerHTML =
    ic('folder') + `<strong>${esc(S.name)}</strong>` + (demo ? tag(demo) : '') + ic('down', 14);
  $('nav').innerHTML = [
    ['work', 'board', '设计工作台'],
    ['team', 'team', '工程团队'],
    ['eda', 'terminal', '嘉立创 EDA'],
  ]
    .map(([v, i, n]) => btn('mode', i, n, v, mode === v ? 'active' : ''))
    .join('');
  $('topline').innerHTML =
    `<div class="bread">${ic('layers')}<b>${mode === 'team' ? '岗位与成员' : mode === 'eda' ? '原生编辑器' : '工程空间'}</b>${ic('right', 12)}<span>${esc(S.name)}</span></div>` +
    `<div class="spacer"></div>${btn('architect', 'architect', '总架构师', '', 'arch-entry')}${btn('collab', 'team', '协作中心', '', 'quiet-btn')}${btn('wish', 'wand', '输入需求', '', 'quiet-btn')}${btn('plan', 'layers', '排程', '', 'quiet-btn')}${btn('assign', 'add', '派工', '', 'outline')}${btn('run', 'play', '运行就绪工单', '', 'primary')}`;
  const done = jobsDone();
  $('status').innerHTML =
    `<span class="online"><i></i>本地项目</span><span>${ic('team', 14)} ${S.agents.length} 名成员</span><span>${ic('ok', 14)} ${done} / ${currentJobs().length} 已交付</span>
    <span class="${issues().length ? 'amber' : ''}">${ic('issue', 14)} ${issues().length} 项阻断</span><div class="spacer"></div>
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
    `<button class="row ${!agentFilter ? 'selected' : ''}" data-op="filter" data-v="">${ic('team')}<span>全部成员</span><small>${S.tasks.length}</small></button>
    <div id="roster">` +
    S.agents
      .map((a) => {
        const jobs = S.tasks.filter((j) => j.agent === a.id);
        const condition = a.paused
          ? 'paused'
          : jobs.some((t) => t.state === 'running')
            ? 'running'
            : jobs.some(stateClass)
              ? 'block'
              : jobs.length && jobs.every((t) => t.state === 'done')
                ? 'pass'
                : 'idle';
        return `<button class="row agent ${agentFilter === a.id ? 'selected' : ''}" data-op="filter" data-v="${esc(a.id)}" title="${esc(a.name)} · ${jobs.length} 张工单">${ic(roleIcon(a.role))}<span>${esc(a.name)}</span><i class="dot ${condition}"></i></button>`;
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
    const pos = [$('flow').scrollLeft, $('flow').scrollTop];
    const tasks = currentJobs();
    const visible = new Set(tasks.map((t) => t.id));
    // Keep old nodes if any retained work still depends on a previous revision.
    const complete = tasks.length && tasks.every((t) => t.deps.every((i) => visible.has(i)));
    attach($('flow'), graph(complete ? { ...S, tasks } : S, esc, agentName, status));
    $('flow').scrollTo(...pos);
    $('tools').innerHTML =
      btn('plan', 'layers', '按输入排程', '', 'lit') + '<small>悬停追踪依赖 · 点击检查工单</small>';
    return;
  }
  $('tools').innerHTML =
    ico('fit', 'fit', '适应窗口 · 0') +
    ico('zoom', 'minus', '缩小', '0.8') +
    '<span id="zoom" class="mono">100%</span>' +
    ico('zoom', 'add', '放大', '1.25') +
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
        ? '<span>SCH</span> ' +
          (b.preview && board.opts.refs && board.opts.lines
            ? esc(b.preview.title) + ' · 原生图页'
            : '图页几何')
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
      `<div class="start">${ic('board', 42)}<h2>${S.agents.length ? '等待设计输入' : '从一块板开始'}</h2>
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
      info('当前工单', currentJobs().length) +
      info('已交付', jobsDone()) +
      info('有阻断', issues().length) +
      info(
        '待模型领取',
        S.tasks.filter((t) => t.action === 'consult' && t.state === 'queued' && !t.waiting).length,
      ) +
      info('需补充输入', S.tasks.filter((t) => t.waiting.startsWith('待输入')).length) +
      '</div>' +
      title('优先处理') +
      '<div class="section">' +
      S.tasks
        .filter((t) => t.state === 'failed' || t.verdict === 'block' || t.waiting.startsWith('待输入'))
        .map((t) => btn('task', 'issue', '#' + t.id + ' ' + t.title, t.id, 'row'))
        .join('') +
      msg('分支可并行执行，汇合前检查上游证据。提交修改会重新排队受影响的工单。') +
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
    h += `<div class="section">${info('岗位实例', S.agents.length)}${info('设计输入', Object.keys(S.inputs).length)}${info('已交付', jobsDone() + ' / ' + currentJobs().length)}${info('阻断', issues().length)}</div>`;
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
  let h = `<div class="cbar">${btn('tab', 'list', '工单 ' + list.length, 'tasks', tab === 'tasks' ? 'active' : '')}${btn('tab', 'issue', '阻断 ' + list.filter(stateClass).length, 'issues', tab === 'issues' ? 'active' : '')}${btn('tab', 'history', '动态', 'events', tab === 'events' ? 'active' : '')}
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
            `<tr class="${active(t)}" data-op="task" data-v="${t.id}" tabindex="0"><td>#${String(t.id).padStart(2, '0')}</td><td title="${esc(t.title)}">${esc(t.title)}</td><td>${esc(agentName(t.agent))}</td><td>${status(t)}</td><td>${esc(t.summary || t.waiting || taskHint(t))}</td></tr>`,
        )
        .join('') +
      '</tbody></table>' +
      (!selected.length ? msg(tab === 'issues' ? '当前筛选没有阻断工单。' : '尚无工单，可在上方派工。') : '');
  }
  $('console').innerHTML = h + '</div>';
  $('tableWrap').scrollTop = y;
}

function renderTeam() {
  const roster = S.agents;
  const card = (a) => {
    const spec = S.roles[a.role],
      m = binding(a.id),
      assignments = currentJobs().filter((t) => t.agent === a.id),
      done = assignments.filter((t) => t.state === 'done').length;
    return `<article class="member"><div class="object">${ic(roleIcon(a.role), 25)}<div><b>${esc(a.name)}</b><small>${esc(a.id)} · ${esc(spec.team)}</small></div>${tag(a.paused ? '暂停' : assignments.some(stateClass) ? '有阻断' : done === assignments.length ? '空闲' : '有工单', a.paused ? 'muted' : assignments.some(stateClass) ? 'block' : 'pass')}</div>
      ${spec.duties?.length > 1 ? `<div class="arch-duties">${spec.duties.map((r) => tag(dutyLabel(r), 'info')).join('')}</div>` : ''}
      <p>${esc(spec.mission)}</p><div class="skillset">${spec.skills.map((s) => tag(s)).join('')}</div>
      <button class="model-binding" data-op="binding" data-v="${esc(a.id)}" title="${esc(modelName(m))} · 切换模型">
        ${ic(m.provider === 'host' ? 'terminal' : 'wand')}<span>${esc(modelName(m))}</span>
        ${tag(accessLabel(m), !m.ready || (m.provider !== 'host' && !authorized(m)) ? 'review' : 'muted')}${ic('down', 14)}
      </button>
      <div class="memberbar">${btn('filter', 'list', done + ' / ' + assignments.length, a.id)}<div class="spacer"></div>${ico('profile', 'file', '岗位与笔记', a.id)}${ico('pause', a.paused ? 'play' : 'pause', a.paused ? '恢复' : '暂停', a.id)}${btn('assign', 'add', '派工', a.id, 'outline')}</div></article>`;
  };
  $('other').innerHTML =
    `<section class="room"><div class="heading"><div><h1>工程团队 <small>${roster.length} 人</small></h1><p>${S.rd_plan ? '最近方案安排 ' + S.rd_plan.groups.length + ' 人。保留未参与本版的成员。' : '让总架构师安排研发分工，或手动增员并绑定模型。'}</p></div><div class="actions">${btn('architect', 'architect', '总架构师', '', 'arch-entry')}${btn('collab', 'team', '协作中心', '', 'outline')}${btn('models', 'link', '模型接入', '', 'outline')}${btn('specialize', 'edit', '自定义岗位', '', 'outline')}${btn('new', 'add', '新建工程师', '', 'primary')}</div></div>
    <div class="cards">${roster.map(card).join('')}</div>
    ${title('可用岗位 · ' + Object.keys(S.roles).length)}
    <div class="pool">${Object.entries(S.roles)
      .map(([r, s]) => btn('new', roleIcon(r), s.title, r, 'outline'))
      .join('')}</div></section>`;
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
      btn('models', 'link', '查看配置与接入教程', '', 'outline'),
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
function connections() {
  const commands = (lines) =>
    `<pre>${lines.map((line) => `<span class="setup-code">${esc(line)}</span>`).join('\n')}</pre>`;
  const entries = models()
    .map((m) => {
      const count = S.agents.filter((a) => (a.profile || 'host') === m.id).length;
      return `<div class="model-row"><div><strong>${esc(modelName(m))}</strong>
      <small>${esc(m.provider)} · ${count} 人绑定</small></div>
      ${tag(accessLabel(m), m.ready && (m.provider === 'host' || authorized(m)) ? 'pass' : 'review')}
      ${!m.ready ? msg(modelHint(m)) : ''}</div>`;
    })
    .join('');
  dialog(
    '模型接入',
    (S.models_error ? `<div class="amber" role="alert">${esc(S.models_error)}</div>` : '') +
      `<div class="model-list">${entries}</div>` +
      msg('接入配置保存在本机用户账户下，工程师绑定保存在项目中。以上状态仅反映本地配置与启动授权。') +
      title('派发第一张研判工单') +
      msg(
        '新建工程师或在成员卡片上切换模型。点击「派工」，选「专业研判」并写明要求。打开工单，确认调用一次，或让已接入的桌面客户端领取。',
      ) +
      title('使用桌面客户端') +
      msg(
        '在仓库根目录运行对应命令，将输出合并到客户端的 MCP 配置。Claude Desktop 和 VS Code 可分别将命令末尾换成 claude 和 vscode。重启客户端后，提供项目的绝对路径，请它列出并领取研判工单。',
      ) +
      commands(['python -m edgewright.desktop codex', 'python -m edgewright.desktop antigravity']) +
      title('生成 API 配置命令') +
      msg('这里只填模型 ID 和环境变量名。请勿粘贴密钥。复制命令，在仓库根目录运行。') +
      `<div id="apiGuide" class="api-guide">
        <label class="field"><span>服务与接口</span><select id="apiKind">
          <option value="responses">OpenAI · Responses</option>
          <option value="chat">OpenAI · Chat Completions</option>
          <option value="anthropic">Anthropic · Claude</option>
          <option value="gemini">Google · Gemini</option>
          <option value="gateway">兼容网关 · Chat Completions</option>
          <option value="loopback">本机模型 · Chat Completions</option>
        </select></label>
        <label class="field"><span>配置名</span><input id="apiAlias" maxlength="56" autocomplete="off"></label>
        <label class="field"><span>模型 ID</span><input id="apiId" placeholder="填入服务商提供的模型 ID" maxlength="160" autocomplete="off"></label>
        <label class="field"><span>密钥环境变量名</span><input id="apiEnv" maxlength="128" autocomplete="off"></label>
        <label class="field api-base"><span>API 根地址</span><input id="apiBase" maxlength="255" autocomplete="off"></label>
      </div>
      <pre id="apiCommand" aria-live="polite"></pre>
      <button type="button" class="outline" id="copyCommand">复制配置命令</button>` +
      msg('在同一终端设置环境变量后启动工作台。可用 python -m edgewright models list 检查配置。') +
      title('逐单授权') +
      msg('将命令中的目录换成当前项目路径。仅使用 Codex CLI 时可将 --enable-models 改成 --enable-codex。') +
      commands(['python -m edgewright serve --open --enable-models -w "项目目录"']),
    null,
    '',
    true,
  );
  initApiGuide();
}
function initApiGuide() {
  const defaults = {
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
  const copy = $('copyCommand');
  function updateCommand() {
    const local = kind.value === 'loopback',
      custom = local || kind.value === 'gateway';
    const alias = $('apiAlias').value.trim(),
      model = $('apiId').value.trim();
    const root = base.value.trim(),
      key = env.value.trim();
    const provider = custom ? 'chat' : kind.value;
    const invalid = (reason) => {
      output.textContent = reason;
      copy.disabled = true;
    };
    // Only emit shell-safe arguments. The browser never executes them or stores a credential.
    if (
      !/^[a-z][a-z0-9_-]{0,55}$/.test(alias) ||
      /^(host|local|bound|human|codex|ceo|owner|boss|gm|con|prn|aux|nul|(?:com|lpt)\d)$/.test(alias)
    )
      return invalid('请用小写字母开头，避开保留名称。');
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
      (custom ? ` --base-url "${root}"` : '') +
      (local ? ' --no-key' : ` --key-env ${key}`);
    copy.disabled = !model;
  }
  kind.onchange = () => {
    const local = kind.value === 'loopback';
    [$('apiAlias').value, env.value] = defaults[kind.value];
    env.disabled = local;
    env.placeholder = local ? '免密 · 本机回环' : '';
    base.disabled = !local && kind.value !== 'gateway';
    base.closest('label').hidden = base.disabled;
    base.value = local ? 'http://127.0.0.1:11434/v1' : '';
    $('apiId').value = '';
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
  kind.onchange();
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
      v === 'consult' ? info('研判接入', modelName(m)) + msg(modelHint(m)) : selectedSolver(v);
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
const architectPresets = [
  ['双层传感板', '做一块双层低功耗蓝牙传感板，含元器件选型、布局布线和打样。'],
  ['多层算力卡', '8 层 i.MX8 算力卡，BGA、LPDDR4、PCIe、千兆以太网，完成布局布线和打样。'],
  ['仅做选型', '仅选型，给 1.8 V I²C 温度传感器对比 TMP117 和 TMP116。'],
];
const pcbModes = { auto: '自动判断', merge: '一人兼任', split: '分别负责' };
const independent = (roles) => roles.some((role) => ['architect', 'review'].includes(role));

function teamPreview(groups, jobs) {
  const priority = (g) =>
    ['architect', 'layout', 'routing', 'components'].findIndex((r) => g.roles.includes(r));
  const rank = (g) => (priority(g) < 0 ? 4 : priority(g));
  return [...groups]
    .sort((a, b) => rank(a) - rank(b))
    .map((g) => {
      const index = groups.indexOf(g);
      const count = jobs.filter((job) => g.roles.includes(job.role)).length;
      const existing = S.agents.find((a) => a.id === g.agent);
      const roles = g.roles.map((role) => {
        if (independent(g.roles)) return tag(role === 'review' ? '独立评审' : '统筹', 'muted');
        const name = dutyLabel(role);
        const choices = groups
          .map((target, k) =>
            k === index || independent(target.roles) ? '' : opt(k, '交给 ' + target.title + ' 兼任'),
          )
          .join('');
        if (!choices && g.roles.length === 1) return tag(name);
        return `<label class="arch-task" title="调整负责此职责的工程师">
        ${esc(name)}${ic('down', 13)}
        <select data-duty="${esc(role)}" aria-label="调整${esc(name)}的负责人">
          ${opt('', name + ' · 当前分工', true)}
          ${g.roles.length > 1 ? opt('solo', '拆分为独立岗位') : ''}
          ${choices}
        </select></label>`;
      });
      return `<div class="arch-group" data-member="${esc(g.agent)}">
      <div class="arch-symbol">${ic(roleIcon(g.roles[0]), 19)}</div>
      <div><div class="arch-line"><b>${esc(g.title)}</b>
        ${existing ? tag('在岗 · ' + existing.name, 'info') : ''}
        ${g.roles.length > 1 ? tag('兼任 ' + g.roles.length + ' 项', 'pass') : ''}
        <small>${count} 单</small></div>
        <p>${esc(g.reason)}</p>
      </div><div class="arch-duties">${roles.join('')}</div>
    </div>`;
    })
    .join('');
}

function jobPreview(jobs) {
  return jobs
    .map((job, i) => {
      const deps = job.after.map((j) => String(j + 1)).join('、');
      return `<div class="arch-group arch-job">
      <div class="arch-symbol mono">${String(i + 1).padStart(2, '0')}</div>
      <div><b>${esc(job.title)}</b>
        <p>${esc(dutyLabel(job.role))} · ${esc(agentName(job.agent))}${job.source ? ' · ' + esc(job.source) : ''}</p>
        ${job.waiting ? `<small class="amber">${esc(job.waiting)}</small>` : ''}
        ${deps ? `<p>前置序号　${deps}</p>` : ''}
      </div>${tag(job.action === 'consult' ? '专业研判' : solverName(job.action), job.action === 'consult' ? 'review' : 'info')}
    </div>`;
    })
    .join('');
}

function architectDialog() {
  const last = S.rd_plan;
  const inputs = Object.keys(S.inputs).filter((id) => !id.startsWith('rd-spec-'));
  dialog(
    '总架构师 · 研发分工',
    `<div class="arch-main">
      <div class="arch-setup">
        <div class="between"><b>项目需求</b>${tag(S.name)}</div>
        <textarea id="archText" aria-label="项目需求" rows="4" maxlength="8000"
          placeholder="写下板卡用途、层数、尺寸和接口。已导入输入时可留空。">${esc(last?.text || '')}</textarea>
        <div class="arch-presets"><small>试用</small>
          ${architectPresets.map(([label], i) => `<button type="button" data-example="${i}">${label}</button>`).join('')}
        </div>
        <div class="arch-option"><b>PCB 布局与布线</b></div>
        <div id="archModes" role="group" aria-label="PCB 布局与布线">
          ${Object.entries(pcbModes)
            .map(([k, v]) => `<button type="button" data-pcb="${k}">${v}</button>`)
            .join('')}
        </div>
        <button type="button" class="outline" id="archPreview">${ic('architect')}预览推荐分工</button>
        <div id="archRationale"></div>
        <details class="arch-sources"><summary>已有设计输入 · ${inputs.length}</summary>
          <div class="arch-duties">${inputs.map((id) => tag(id)).join('')}</div>
          <p>选型可在「设计输入」导入 selection 数据。格式见 example/selection.json。</p>
        </details>
      </div>
      <div class="arch-result" id="archResult"></div>
    </div>`,
    null,
    '',
    true,
  );
  modal.classList.add('architect');
  const form = $('dialogForm');
  const body = form.querySelector('.dialogbody');
  const output = $('archResult');
  const reasons = $('archRationale');
  const text = $('archText');
  const submitError = $('dialogError');
  const preview = $('archPreview');
  form.insertAdjacentHTML(
    'beforeend',
    `<div class="dialogfoot">
    <span id="archStatus" role="status"></span>${btn('close', '', '取消', '', 'outline')}
    <button class="primary" type="button" id="archApply" disabled>应用方案并派工 ${ic('arrow')}</button>
    </div>`,
  );
  const apply = $('archApply');
  const status = $('archStatus');
  const modes = [...form.querySelectorAll('[data-pcb]')];
  let pcb = last?.mode || 'auto',
    version = 0,
    pane = 'team',
    plan;
  function modeButtons() {
    for (const el of modes) el.setAttribute('aria-pressed', String(el.dataset.pcb === pcb));
  }
  function reset() {
    version++;
    plan = null;
    apply.disabled = true;
    preview.disabled = false;
    reasons.replaceChildren();
    submitError.textContent = '';
    status.textContent = '预览不会修改项目，也不会调用模型。';
    output.innerHTML = `<div class="arch-empty">
      ${ic('architect', 34)}<h3>按需求组建研发团队</h3>
      <p>预览可以看到工程师分工、工单依赖与待补资料。<br>可把多项职责交给一人，也可单独拆分。</p>
      <p>总架构师与独立评审分别负责。</p></div>`;
  }
  function showPlan(scroll = 0) {
    const { groups, jobs, gaps, focus, complexity } = plan;
    const n = groups.reduce((k, g) => k + g.roles.length, 0);
    const tabs = [
      ['team', '分工', groups.length],
      ['jobs', '工单', jobs.length],
      ['gaps', '待补', gaps.length],
    ];
    output.innerHTML = `<div class="arch-nav">${tabs
      .map(
        ([id, name, count]) =>
          `<button type="button" data-pane="${id}" aria-pressed="${pane === id}">${name} <span>${count}</span></button>`,
      )
      .join('')}
      <small>${groups.length} 人 · ${n} 项职责</small></div>
      <p class="arch-guide">${
        pane === 'team'
          ? '点击职责标签调整兼任或拆分。切换布局布线模式会重置手动安排。'
          : pane === 'jobs'
            ? '序号仅用于本次预览。专业研判需由宿主领取或另行授权。'
            : '补充输入后，请重新预览，确认受影响的工单。'
      }</p>
      <div class="arch-list" tabindex="0">${
        pane === 'team'
          ? teamPreview(groups, jobs)
          : pane === 'jobs'
            ? jobPreview(jobs)
            : gaps.map((gap) => `<div class="arch-gap">${ic('issue')}${esc(gap)}</div>`).join('') ||
              msg('本次分工没有额外提示，仍需按工单核验设计与测试结果。')
      }</div>`;
    output.querySelector('.arch-list').scrollTop = scroll;
    const layout = groups.find((g) => g.roles.includes('layout'));
    const routing = groups.find((g) => g.roles.includes('routing'));
    const pair = layout && routing;
    reasons.innerHTML = `<div class="arch-line">${tag(focus, 'pass')}${tag(complexity, 'info')}${tag(pair ? (layout === routing ? '布局布线兼任' : '布局布线分岗') : '未安排双岗')}</div>
      <ul>${plan.reasons.map((reason) => `<li>${esc(reason)}</li>`).join('')}</ul>`;
    status.textContent = plan.applied
      ? '当前方案已应用。'
      : last
        ? '应用后会重排原方案的待办，保留历史交付和已有成员。'
        : '仅创建分工和工单，不启动模型或修改电路。';
    apply.disabled = Boolean(plan.applied) || !jobs.length;
  }
  async function requestPlan(groups, keepPosition = false) {
    const before = keepPosition ? output.querySelector('.arch-list')?.scrollTop : 0;
    const token = ++version;
    const request = { text: text.value.trim(), mode: pcb, groups };
    apply.disabled = true;
    preview.disabled = true;
    submitError.textContent = '';
    status.textContent = '正在核对项目输入与职责分配…';
    try {
      const answer = await api('architect', request, true);
      if (version !== token || !modal.open || !form.isConnected) return;
      plan = answer;
      pane = 'team';
      showPlan(before);
      if (!keepPosition && matchMedia('(max-width:760px)').matches)
        body.scrollTop = output.offsetTop - body.offsetTop;
    } catch (e) {
      if (version !== token) return;
      reset();
      submitError.textContent = e.message;
    } finally {
      if (version === token) preview.disabled = false;
    }
  }
  modeButtons();
  reset();
  text.oninput = reset;
  preview.onclick = () => requestPlan();
  for (const el of modes)
    el.onclick = () => {
      pcb = el.dataset.pcb;
      modeButtons();
      if (text.value.trim() || inputs.length) requestPlan();
    };
  for (const el of form.querySelectorAll('[data-example]'))
    el.onclick = () => {
      text.value = architectPresets[Number(el.dataset.example)][1];
      requestPlan();
    };
  output.onclick = (e) => {
    const selected = e.target.closest('[data-pane]');
    if (!selected || !plan || preview.disabled) return;
    pane = selected.dataset.pane;
    showPlan();
  };
  output.onchange = (e) => {
    const select = e.target;
    const role = select.dataset.duty;
    if (!role || !select.value || !plan || preview.disabled) return;
    const groups = plan.groups.map((group) => group.roles.filter((r) => r !== role));
    if (select.value === 'solo') groups.push([role]);
    else groups[Number(select.value)].push(role);
    requestPlan(
      groups.filter((group) => group.length),
      true,
    );
  };
  apply.onclick = async () => {
    if (!plan || apply.disabled || preview.disabled || loading) return;
    const target = project;
    const { groups, fingerprint } = plan;
    apply.disabled = true;
    body.inert = true;
    status.textContent = '正在应用方案…';
    try {
      const result = await api('staff', {
        text: text.value.trim(),
        mode: pcb,
        groups: groups.map((g) => g.roles),
        fingerprint,
      });
      if (target !== project) return;
      if (form.isConnected && modal.open) modal.close();
      agentFilter = '';
      mode = 'work';
      tab = 'tasks';
      showFlow = true;
      await refresh();
      notify('已应用分工 · 新建 ' + result.created.length + ' 张工单 · 复用 ' + result.reused.length + ' 张');
    } catch (e) {
      if (!form.isConnected || !modal.open) return failure(e);
      reset();
      submitError.textContent = e.message;
    } finally {
      body.inert = false;
    }
  };
  if (last) requestPlan(last.groups.map((group) => group.roles));
  else if (inputs.length) requestPlan();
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
    `<p>${esc(r.mission)}</p><b>验收要求</b>${msg(r.check)}<div class="skillset">${r.skills.map((t) => tag(t)).join('')}</div>` +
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
function showInputs() {
  dialog(
    '设计输入',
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
  if (action === 'consult' && data.advice) return title('交付明细') + `<pre>${esc(data.advice)}</pre>`;
  let overview;
  try {
    overview = window.ewReport?.(action, data) || '';
  } catch {
    overview = msg('当前交付格式无法生成图表，请查看下方原始数据。');
  }
  return (overview ? title('结果概览') + overview : '') + title('交付明细') + viewJson(data);
}
async function taskDetails(id, attempt) {
  const r = await api('show', { task: Number(id), attempt });
  report = r;
  activeTask = Number(id);
  renderConsole();
  const t = r.task,
    e = r.evidence,
    result = e?.result;
  const past = attempt != null;
  const pending = !past && t.state === 'queued' && t.action === 'consult';
  const model = binding(t.agent);
  const waiting = S.tasks.find((j) => j.id === t.id)?.waiting;
  const deps = t.deps.map((i) => btn('task', 'file', '#' + i, i, 'strip')).join('');
  let actions = '';
  if (!past && result && currentJob(t)) {
    actions += btn('export', 'download', '导出交付', '', 'outline');
    if (result.data.proposal) actions += btn('adopt', 'edit', '查看输入提案', id, 'outline');
    if (t.verdict !== 'block' && !t.decision) actions += btn('accept', 'check', '接收交付', id, 'primary');
  }
  if (pending) {
    if (!waiting && runnable(model)) actions += btn('model', 'wand', '执行模型研判', id, 'primary');
    actions += btn('taskBinding', 'knob', '切换模型', id, 'outline');
    if (!runnable(model)) actions += btn('models', 'link', '接入教程', '', 'outline');
  }
  if (!past && t.state === 'failed') actions += btn('retry', 'refresh', '重试', id, 'outline');
  if (!past && currentJob(t) && t.state !== 'running')
    actions += btn('return', 'edit', '退回修改', id, 'outline');
  if (!past && t.state === 'queued' && t.source && !S.inputs[t.source])
    actions += btn('put', 'upload', '补充输入', t.source, 'primary');
  const version = r.history
    .map((h) => opt(h.attempt, '第 ' + h.attempt + ' 次 · ' + time(h.started), h.attempt === t.attempt))
    .join('');
  dialog(
    '#' + id + '  ' + t.title,
    `<div class="between">${status(t)}<span>${esc(agentName(t.agent))} · ${esc(t.action)}</span>
    ${version ? `<select id="attempt">${version}</select>` : ''}</div>
      <h3>${esc(!currentJob(t) ? taskHint(t) : t.summary || waiting || (pending ? taskHint(t) : '等待执行'))}</h3>
    ${t.source ? info('输入', t.source) : ''}${deps ? `<div class="deps">前置交付 ${deps}</div>` : ''}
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
      await refresh();
      break;
    case 'mode':
      mode = v;
      render();
      if (mode === 'work') await loadBoard();
      break;
    case 'flow':
      showFlow = true;
      render();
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
    case 'models':
      await refresh();
      connections();
      break;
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
      const waiting = r.tasks.filter((t) => t.state === 'queued' && t.action === 'consult').length;
      notify(
        '已交付 ' +
          jobsDone() +
          ' / ' +
          currentJobs().length +
          (waiting ? ' · ' + waiting + ' 张研判工单待处理' : '') +
          (issues().length ? ' · ' + issues().length + ' 项阻断' : ''),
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
      <p>运行按钮只执行本地工程工具。模型研判可由桌面宿主通过 MCP 领取，也可在「工程团队」绑定模型后逐单调用。执行完仍可能存在阻断。</p>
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
  if (e.key === '0') board.fit();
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
async function init() {
  try {
    await refresh();
  } catch (e) {
    if (project) {
      resetProject('');
      await refresh();
    } else throw e;
  }
  setInterval(async () => {
    if (loading || polling || modal.open || document.hidden) return;
    polling = true;
    try {
      await refresh(true);
    } catch (e) {
      notify('连接中断 · ' + e.message, true);
    } finally {
      polling = false;
    }
  }, 4500);
}
init().catch(failure);
