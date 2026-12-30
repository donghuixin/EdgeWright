// A preview is ephemeral. Only the footer action may submit a fingerprint to staff().
const examples = [
  ['双层传感板', '做一块双层低功耗蓝牙传感板，含元器件选型、布局布线和打样。'],
  ['多层算力卡', '8 层 i.MX8 算力卡，BGA、LPDDR4、PCIe、千兆以太网，完成布局布线和打样。'],
  ['器件选型', '仅选型，给 1.8 V I²C 温度传感器对比 TMP117 和 TMP116。'],
];
const strategies = { auto: ['wand', '自动'], merge: ['merge', '一人兼任'], split: ['split', '分开负责'] };
const departments = [
  ['chip', '方案与器件', ['product', 'components', 'library', 'mechanical', 'assembly', 'embedded']],
  ['layers', '电路与 PCB', ['schematic', 'power', 'analog', 'rf', 'layout', 'routing', 'flex']],
  ['shield', '打样与验证', ['simulation', 'sourcing', 'manufacturing', 'firmware', 'test', 'review']],
  ['play', '影像制作', ['record', 'cut']],
];
const descriptions = {
  architect: '统筹分工与交接',
  product: '明确指标与工况',
  components: '料号与替代方案',
  library: '引脚与焊盘',
  mechanical: '板框与限高',
  assembly: '装配与干涉',
  embedded: '引脚与外设',
  schematic: '全页电路与连通性',
  power: '供电与降额',
  analog: '噪声与滤波',
  rf: '天线与射频净空',
  layout: '全板器件位置',
  routing: '走线与参考面',
  flex: '跨板互连',
  simulation: '关键工况仿真',
  sourcing: '物料与贴装数据',
  manufacturing: '制板工艺',
  firmware: '驱动与初始化',
  test: '首板测试计划',
  review: '独立核验证据',
  record: '录屏与镜头清单',
  cut: '剪辑与时间线',
};
const fixed = (g) => g.roles.some((r) => r === 'review' || r === 'architect');
const roleSet = (p) => p.groups.map((g) => [...g.roles]);
export function portrait(role, duties) {
  return `<span class="ew-person" aria-hidden="true">${window.ewPortrait?.(role, duties) || ''}</span>`;
}

// Small self-contained isometric drawings. These are template icons, never CAD evidence.
function sampleArt(type) {
  const chip = type === 2,
    n = chip ? 7 : 9;
  const repeat = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join('');
  const colors = [
    ['#137363', '#2ebe98', '#9affce'],
    ['#30389a', '#6970ed', '#c2ccff'],
    ['#252b44', '#465372', '#8c99b8'],
  ][type];
  const plate = `<rect x="-29" y="-22" width="58" height="44" rx="5" fill="${colors[0]}"/><rect x="-29" y="-25" width="58" height="44" rx="5" fill="${colors[1]}" stroke="${colors[2]}"/>`;
  const pads = repeat(
    n,
    (i) => `<rect x="${-22 + (i * 44) / (n - 1)}" y="-26" width="3.3" height="7" rx=".8"/>`,
  );
  const pins = `<g fill="#f6c362" stroke="#ab6914" stroke-width=".45">${pads}<g transform="translate(0 39)">${pads}</g><g transform="rotate(90) scale(.76 1.15)">${pads}<g transform="translate(0 39)">${pads}</g></g></g>`;
  const core = `<rect x="-27" y="-24" width="54" height="44" rx="4" fill="#1b253e"/><rect x="-27" y="-29" width="54" height="44" rx="4" fill="#374461" stroke="#8593b7"/><rect x="-18" y="-22" width="36" height="30" rx="3" fill="#222d48"/><circle cx="-22" cy="10" r="1.8" fill="#ffe29a"/><path d="M-10 -16h18v16h-18zM-14 -12h-4m4 4h-4m4 4h-4M12 -12h4m-4 4h4m-4 4h4" fill="none" stroke="#8394c0" stroke-width="1.5"/>`;
  return `<svg class="sample-art" viewBox="0 0 100 76" aria-hidden="true"><ellipse cx="49" cy="60" rx="29" ry="5" fill="#2f3a71" opacity=".08"/><g transform="translate(50 42) matrix(1 .54 -1 .54 0 0) scale(${chip ? 0.76 : 0.86})">
 ${
   chip
     ? pins + `<g transform="scale(.84)">${core}</g>`
     : `${type ? `<g transform="translate(7 7)">${plate}</g><g transform="translate(3.5 3.5)">${plate}</g>` : ''}${plate}
 <g fill="none" stroke="${colors[2]}" stroke-width="1.1">${repeat(5, (i) => `<path d="M-27 ${-12 + 4 * i}h7l6 6h21l6 -6h14M${-6 + 3 * i} -25v44"/>`)}</g>
 <g transform="translate(-4 -3) scale(.46)">${pins}${core}</g>
 <g fill="#ffc763">${repeat(7, (i) => `<rect x="${-17 + 4.4 * i}" y="13" width="2.8" height="6"/>`)}<circle cx="-23" cy="-20" r="3"/><circle cx="23" cy="13" r="3"/></g>
 <g fill="#243048"><circle cx="-23" cy="-20" r="1.6"/><circle cx="23" cy="13" r="1.6"/><rect x="13" y="-21" width="9" height="19" rx="1.4"/><rect x="-26" y="-9" width="6" height="16" rx="1.2"/></g>
 <path d="M14 -15h7m-7 6h7" stroke="#7684ab" stroke-width="1.4"/><path d="M14 2h4m2 0h4m-10 4h4m2 0h4" stroke="#ffdf94" stroke-width="2.8"/>`
 }</g></svg>`;
}

export function openPlanner({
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
  active,
  busy,
  applied,
}) {
  const $ = (id) => document.getElementById(id);
  const last = S.rd_plan;
  const inputs = Object.keys(S.inputs).filter((id) => !id.startsWith('rd-spec-'));
  const narrow = () => matchMedia('(max-width: 800px)').matches;
  const iconBtn = (cmd, icon, label) =>
    `<button type="button" data-act="${cmd}" title="${label}" aria-label="${label}">${ic(icon, 18)}</button>`;
  dialog(
    '研发团队编排',
    `<div class="arch-main">
  <aside class="arch-sidebar">
   <div class="arch-setup">
    <div class="ap-line"><label for="archText">项目需求</label><button type="button" id="archClear">清空</button></div>
    <textarea id="archText" aria-label="项目需求" rows="4" maxlength="8000" placeholder="输入板卡用途、层数和关键接口，或选用下方示例。">${esc(last?.text || '')}</textarea>
    <div class="ap-label">快速示例</div>
    <div class="arch-presets">${examples.map(([label], i) => `<button type="button" data-example="${i}" aria-label="${label}">${sampleArt(i)}<span>${label}</span>${ic('check', 13)}</button>`).join('')}</div>
    <div class="ap-label">PCB 布局与布线</div>
    <div id="archModes" role="group" aria-label="PCB 布局与布线">${Object.entries(strategies)
      .map(([k, [icon, name]]) => `<button type="button" data-pcb="${k}">${ic(icon, 16)}${name}</button>`)
      .join('')}</div>
    <button type="button" id="archPreview">${ic('wand', 17)} 预览推荐分工</button>
    <div id="archRationale"></div>
    <details class="arch-sources"><summary>${ic('folder', 16)}设计输入 <b>${inputs.length}</b>${ic('down', 15)}</summary>
    <div>${inputs.map((id) => `<code>${esc(id)}</code>`).join(' ') || '暂无输入。可在工作台的「设计输入」中导入器件选型表和工程数据。'}</div></details>
   </div>
   <section id="archDetail" hidden></section>
  </aside>
  <div class="arch-result" id="archResult"></div>
 </div>`,
    null,
    '',
    true,
  );
  modal.classList.add('architect');
  const form = $('dialogForm'),
    body = form.querySelector('.dialogbody'),
    output = $('archResult'),
    reasons = $('archRationale'),
    text = $('archText'),
    error = $('dialogError'),
    preview = $('archPreview'),
    detail = $('archDetail'),
    setup = form.querySelector('.arch-setup'),
    side = form.querySelector('.arch-sidebar');
  const head = form.querySelector('.dialoghead');
  head
    .querySelector('h2')
    .insertAdjacentHTML('beforebegin', `<span class="ap-logo">${ic('architect', 21)}</span>`);
  head
    .querySelector('h2')
    .insertAdjacentHTML('afterend', `<span class="ap-project">${ic('folder')} ${esc(S.name)}</span>`);
  head
    .querySelector('.spacer')
    .insertAdjacentHTML(
      'afterend',
      `<div class="ap-history">${iconBtn('undo', 'undo', '撤销上次调整')}${iconBtn('redo', 'redo', '重做调整')}</div>`,
    );
  form.insertAdjacentHTML(
    'beforeend',
    `<div class="dialogfoot">
  <div id="archStatus" role="status"></div>${btn('close', '', '取消', '', 'outline')}
  <button type="button" id="archApply" disabled>应用方案并派工 ${ic('arrow', 18)}</button></div>`,
  );
  const apply = $('archApply'),
    status = $('archStatus');
  let pcb = last?.stale ? 'auto' : last?.mode || 'auto',
    version = 0,
    pane = 'team',
    plan,
    selected = '',
    moved = '',
    dragging = -1,
    dirty = true;
  const undo = [],
    redo = [];
  const syncButtons = () => {
    for (const el of form.querySelectorAll('[data-pcb]'))
      el.setAttribute('aria-pressed', String(el.dataset.pcb === pcb));
    for (const el of form.querySelectorAll('[data-example]'))
      el.setAttribute('aria-pressed', String(text.value.trim() === examples[+el.dataset.example][1]));
    for (const [op, stack] of [
      ['undo', undo],
      ['redo', redo],
    ])
      form.querySelector(`[data-act="${op}"]`).disabled = preview.disabled || !stack.length;
    $('archClear').disabled = !text.value;
  };
  function closeDetail(focus = false) {
    const prev = selected;
    selected = '';
    detail.hidden = true;
    detail.replaceChildren();
    setup.hidden = false;
    side.classList.remove('inspecting');
    output.querySelectorAll('[data-member]').forEach((el) => {
      el.setAttribute('aria-pressed', 'false');
      if (focus && el.dataset.member === prev) {
        el.focus({ preventScroll: true });
        el.scrollIntoView({ block: 'nearest' });
      }
    });
  }
  function reset() {
    version++;
    dirty = true;
    closeDetail();
    apply.disabled = true;
    preview.disabled = false;
    reasons.replaceChildren();
    error.textContent = '';
    output.removeAttribute('aria-busy');
    status.innerHTML = ic('eye') + '仅预览，确认后再派工';
    preview.innerHTML = ic('wand', 17) + '预览推荐分工';
    apply.innerHTML = '应用方案并派工 ' + ic('arrow', 17);
    output.innerHTML = `<div class="ap-empty">
   <div class="ap-illustration">${portrait('architect')}<i></i><div>${portrait('mechanical')}${portrait('layout')}${portrait('test')}</div></div>
   <h3>${plan ? '需求已变更' : '这次要做什么硬件？'}</h3><p>${plan ? '更新预览，重新核对人员和工单。' : '写下需求或选择示例，总架构师会按项目推荐分工。'}</p>
   <button type="button" data-act="begin">${ic(plan || text.value ? 'wand' : 'play', 16)} ${plan || text.value ? '更新预览' : '试试双层传感板'}</button></div>`;
    syncButtons();
  }
  function person(g, i) {
    const lead = g.roles.includes('architect'),
      n = g.roles.length,
      member = S.agents.find((a) => a.id === g.agent);
    const title = g.title.replace(/工程师$/, '');
    const role = g.roles[0];
    const caption =
      member && member.name !== g.title
        ? member.name
        : n > 1
          ? g.roles
              .map(
                (r) =>
                  ({ components: '选型', sourcing: '贴装', layout: '布局', routing: '布线' })[r] ||
                  dutyLabel(r),
              )
              .join(' · ')
          : descriptions[role] || g.reason;
    const count = plan.jobs.filter((j) => g.roles.includes(j.role)).length;
    return `<button type="button" class="arch-group${lead ? ' ap-lead' : ''}${moved && g.roles.includes(moved) ? ' ap-changed' : ''}" data-member="${esc(g.agent)}" data-person="${i}" draggable="${!fixed(g)}" aria-pressed="${selected === g.agent}" aria-label="${esc(g.title)}，${count} 张工单，查看分工" title="${esc(g.title + ' · ' + g.reason)}">
  ${portrait(g.agent, g.roles)}
  <span class="ap-who"><strong>${esc(title)}</strong><small>${esc(caption)}</small></span>
  ${n > 1 ? `<span class="ap-multi">兼 ${n}</span>` : ic('right', 15)}</button>`;
  }
  function team() {
    const { groups } = plan;
    const lead = groups.findIndex((g) => g.roles.includes('architect'));
    const cols = departments
      .map(([icon, label, roles], i) => ({
        icon,
        label,
        i,
        cards: groups.map((g, k) => (roles.includes(g.roles[0]) ? person(g, k) : '')).join(''),
        n: groups.filter((g) => roles.includes(g.roles[0])).length,
      }))
      .filter((c) => c.n);
    const layout = cols.length > 3 ? 'ap-four' : '';
    return `<div class="ap-org ${layout}" style="--columns:${cols.length}">
   ${person(groups[lead], lead)}
   <div class="ap-trunk"></div>
   <div class="ap-lanes">${cols.map((c) => `<section class="ap-lane lane-${c.i}"><h3>${ic(c.icon, 17)}${c.label}<small>${c.n}</small></h3>${c.cards}</section>`).join('')}</div>
  </div>`;
  }

  function inspect(i) {
    const g = plan.groups[i];
    if (!g) return;
    const member = S.agents.find((a) => a.id === g.agent);
    selected = g.agent;
    setup.hidden = true;
    detail.hidden = false;
    side.classList.add('inspecting');
    output
      .querySelectorAll('[data-member]')
      .forEach((el) => el.setAttribute('aria-pressed', String(el.dataset.member === g.agent)));
    const jobs = plan.jobs
      .map((j, k) =>
        g.roles.includes(j.role)
          ? `<button type="button" data-job="${k}"><em>${k + 1}</em>${esc(j.title)}${ic('right', 14)}</button>`
          : '',
      )
      .join('');
    const roles = g.roles
      .map((role) => {
        const opts = plan.groups
          .map((target, k) => (k === i || fixed(target) ? '' : opt(k, '交给 ' + target.title)))
          .join('');
        const name = dutyLabel(role);
        return `<div class="ap-duty"><div>${ic('chip', 16)}<b>${esc(name)}</b>${!fixed(g) && g.roles.length > 1 ? `<button type="button" data-solo="${esc(role)}">${ic('split', 14)}拆出</button>` : ''}</div>
     <p>${esc(S.roles[role]?.mission || g.reason)}</p>
     ${!fixed(g) && opts ? `<select data-duty="${esc(role)}" aria-label="调整${esc(name)}的负责人">${opt('', '转交给其他工程师…', true)}${g.roles.length > 1 ? opt('solo', '拆分为独立岗位') : ''}${opts}</select>` : ''}</div>`;
      })
      .join('');
    detail.innerHTML = `<button type="button" class="ap-back" data-act="back">${ic('back')}返回项目需求</button>
    <div class="ap-profile">${portrait(g.agent, g.roles)}<div><strong>${esc(g.title)}</strong><p>${esc(member && member.name !== g.title ? member.name + ' · ' : '')}${g.roles.length} 项职责 · ${plan.jobs.filter((j) => g.roles.includes(j.role)).length} 张工单</p></div></div>
    <p class="ap-why">${esc(g.reason)}</p>
    <div class="ap-label">${fixed(g) ? '固定职责' : '调整职责'}</div>${roles}
    <div class="ap-label">计划工单</div><div class="ap-links">${jobs}</div>`;
    side.scrollTop = 0;
    detail.querySelector('button').focus({ preventScroll: true });
  }
  function jobsView() {
    const { jobs, groups } = plan;
    return `<div class="ap-jobs">${jobs
      .map((j, i) => {
        const g = groups.find((g) => g.roles.includes(j.role));
        const who = g.title;
        const deps = j.after
          .map(
            (d) =>
              `<button type="button" data-job="${d}" title="${esc(jobs[d].title)}">#${d + 1} ${esc(dutyLabel(jobs[d].role))}</button>`,
          )
          .join('');
        return `<article tabindex="-1" class="arch-job" id="ap-job-${i}"><em>${String(i + 1).padStart(2, '0')}</em>
      <div><strong>${esc(j.title)}</strong>
      <div class="ap-by"><button type="button" data-worker="${groups.indexOf(g)}">${portrait(g.agent, g.roles)}${esc(who)}</button>
      <small>${esc(j.action === 'consult' ? '专业研判' : S.actions[j.action]?.[0] || j.action)}${j.source ? ' · ' + esc(j.source) : ''}</small></div>
      ${j.waiting ? `<p class="ap-wait">${ic('history', 14)}${esc(j.waiting)}</p>` : ''}
      ${deps ? `<div class="ap-deps">前置 ${deps}</div>` : ''}</div></article>`;
      })
      .join('')}</div>`;
  }
  function gapsView() {
    if (!plan.gaps.length)
      return `<div class="ap-empty">${ic('ok', 32)}<h3>当前没有待补提示</h3><p>验收时仍需核对交付证据。</p></div>`;
    return `<div class="ap-gaps">${plan.gaps
      .map((gap, i) => {
        const role = /selection|选型|器件料号/.test(gap)
          ? 'components'
          : /板框|禁布/.test(gap)
            ? 'mechanical'
            : /叠层|阻抗|工艺/.test(gap)
              ? 'routing'
              : /放行|检查/.test(gap)
                ? 'review'
                : 'architect';
        const k = plan.groups.findIndex((g) => g.roles.includes(role));
        return `<article><em>${i + 1}</em><div><strong>${esc(gap)}</strong>
   ${k >= 0 ? `<button type="button" data-worker="${k}">查看${esc(dutyLabel(role))}分工 ${ic('arrow', 14)}</button>` : ''}</div></article>`;
      })
      .join('')}</div>`;
  }
  function showPlan(scroll = 0) {
    const { groups, jobs, gaps, complexity } = plan;
    const n = groups.reduce((k, g) => k + g.roles.length, 0);
    const tabs = [
      ['team', 'team', '团队', groups.length],
      ['jobs', 'tasks', '工单', jobs.length],
      ['gaps', 'issue', '待补', gaps.length],
    ];
    const layout = groups.find((g) => g.roles.includes('layout')),
      routing = groups.find((g) => g.roles.includes('routing'));
    const pair = layout && routing;
    output.innerHTML = `<div class="arch-nav">${tabs.map(([id, icon, name, count]) => `<button type="button" data-pane="${id}" aria-pressed="${pane === id}">${ic(icon, 17)}${name} <span>${count}</span></button>`).join('')}
    <small>${groups.length} 位 AI · ${n} 项职责</small></div>
    <div class="arch-list" tabindex="0" aria-label="${pane === 'team' ? '组织架构' : pane === 'jobs' ? '计划工单' : '待补资料'}">${pane === 'team' ? team() : pane === 'jobs' ? jobsView() : gapsView()}</div>
    <div class="ap-guide">${ic(pane === 'team' ? 'cursor' : 'eye', 15)}${pane === 'team' ? `<span>点击 AI 查看职责<span class="ap-desktop">，拖到另一位 AI 上可合并分工</span></span>` : pane === 'jobs' ? '点击前置工单查看依赖。序号仅用于本次预览。' : '补充资料后，请重新预览分工。'}</div>`;
    output.querySelector('.arch-list').scrollTop = scroll;
    const recommend = pair
      ? layout === routing
        ? '布局与布线由同一人负责'
        : '布局与布线分开负责'
      : plan.focus;
    const reasonsText = plan.reasons.map((r) => r.replace(/^声明 /, '')).join(' · ');
    reasons.innerHTML = `<div class="ap-rule"><div>${ic('layers', 16)}<b>${esc(recommend)}</b><small>${esc(complexity)}</small></div>
    <p>${esc(reasonsText)}</p>${pair && layout === routing && complexity === '复杂' ? '<p class="ap-wait">复杂板建议分开复核走线与参考面。</p>' : ''}</div>`;
    apply.disabled = Boolean(plan.applied) || !jobs.length;
    apply.innerHTML = plan.applied ? ic('check') + '当前分工已应用' : '应用方案并派工 ' + ic('arrow', 17);
    const notice = last?.stale
      ? '输入已变更，当前为重新规划的预览'
      : plan.applied
        ? '与当前方案一致'
        : last
          ? '将重排原方案的待办，保留历史交付'
          : '只创建工单，不会调用模型或修改电路';
    status.innerHTML = `<b>${groups.length} 位 AI <i>·</i> ${jobs.length} 张工单</b><span>${notice}</span>`;
    preview.innerHTML = ic('refresh', 16) + '重新推荐分工';
  }
  const snapshot = (p) => ({ text: p.text, mode: p.mode, groups: roleSet(p) });
  async function requestPlan(groups, history = '', highlight = '') {
    if (!form.isConnected || !active()) return;
    const before = highlight ? output.querySelector('.arch-list')?.scrollTop : 0;
    const token = ++version;
    const req = { text: text.value.trim(), mode: pcb, groups };
    const old = plan,
      oldDirty = dirty;
    const animate =
      !!old &&
      !dirty &&
      pane === 'team' &&
      !narrow() &&
      !matchMedia('(prefers-reduced-motion: reduce)').matches;
    const positions = new Map();
    if (animate)
      for (const el of output.querySelectorAll('[data-person]')) {
        const box = el.getBoundingClientRect();
        for (const role of old.groups[+el.dataset.person].roles) positions.set(role, box);
      }
    preview.disabled = true;
    apply.disabled = true;
    error.textContent = '';
    status.textContent = '正在核对项目输入与分工…';
    output.setAttribute('aria-busy', 'true');
    syncButtons();
    try {
      const answer = await api('architect', req, true);
      if (version !== token || !modal.open || !form.isConnected || !active()) return;
      if (history === 'undo') {
        redo.push(snapshot(old));
        undo.pop();
      } else if (history === 'redo') {
        undo.push(snapshot(old));
        redo.pop();
      } else if (old && old.plan !== answer.plan) {
        undo.push(snapshot(old));
        if (undo.length > 30) undo.shift();
        redo.length = 0;
      }
      closeDetail();
      plan = answer;
      dirty = false;
      pcb = answer.mode;
      if (answer.text !== text.value.trim()) text.value = answer.text;
      moved = highlight;
      pane = 'team';
      showPlan(before);
      moved = '';
      if (animate && old.plan !== answer.plan)
        for (const el of output.querySelectorAll('[data-person]')) {
          const prev = positions.get(answer.groups[+el.dataset.person].roles[0]);
          const box = el.getBoundingClientRect();
          const from = prev ? `translate(${prev.left - box.left}px,${prev.top - box.top}px)` : 'scale(.9)';
          el.animate(
            [
              { transform: from, opacity: prev ? 0.82 : 0 },
              { transform: 'none', opacity: 1 },
            ],
            { duration: 235, easing: 'cubic-bezier(.22,1,.36,1)' },
          );
        }
      if (highlight) {
        const idx = answer.groups.findIndex((g) => g.roles.includes(highlight));
        const el = output.querySelector(`[data-person="${idx}"]`);
        el?.focus({ preventScroll: true });
        el?.scrollIntoView({ block: 'nearest' });
      }
      if (narrow() && history !== 'initial' && !highlight) body.scrollTop = output.offsetTop - body.offsetTop;
    } catch (e) {
      if (version !== token || !modal.open || !form.isConnected) return;
      if (old && !oldDirty) {
        pcb = old.mode;
        text.value = old.text;
        closeDetail();
        showPlan(before);
      } else reset();
      error.textContent = e.message;
    } finally {
      if (form.isConnected && version === token) {
        preview.disabled = false;
        output.removeAttribute('aria-busy');
        syncButtons();
      }
    }
  }
  function moveRole(role, target) {
    if (!role || !target || !plan || dirty || preview.disabled) return;
    const groups = roleSet(plan).map((r) => r.filter((x) => x !== role));
    if (target === 'solo') groups.push([role]);
    else groups[Number(target)].push(role);
    requestPlan(
      groups.filter((g) => g.length),
      '',
      role,
    );
  }
  function revealJob(k) {
    closeDetail();
    pane = 'jobs';
    showPlan();
    const item = $('ap-job-' + k);
    item?.focus({ preventScroll: true });
    item?.scrollIntoView({ block: 'nearest' });
  }
  function example(i) {
    text.value = examples[i][1];
    pcb = 'auto';
    requestPlan();
  }
  form.onclick = (e) => {
    const el = e.target.closest('button');
    if (!el || !form.contains(el) || el.dataset.op) return;
    const d = el.dataset;
    if (d.act === 'back') {
      closeDetail(true);
      return;
    }
    if (el.id === 'archClear') {
      text.value = '';
      reset();
      text.focus();
      return;
    }
    if (preview.disabled) return;
    if (el === preview) {
      requestPlan();
      return;
    }
    if (d.act === 'begin') {
      if (!text.value.trim() && !inputs.length && !plan) example(0);
      else requestPlan();
      return;
    }
    if (d.example !== undefined) {
      example(+d.example);
      return;
    }
    if (d.pcb) {
      pcb = d.pcb;
      syncButtons();
      if (text.value.trim() || inputs.length) requestPlan();
      return;
    }
    if (!plan) return;
    if (['undo', 'redo'].includes(d.act)) {
      const state = (d.act === 'undo' ? undo : redo).at(-1);
      if (state) {
        pcb = state.mode;
        text.value = state.text;
        requestPlan(state.groups, d.act);
      }
      return;
    }
    if (dirty) return;
    if (d.pane) {
      closeDetail();
      pane = d.pane;
      showPlan();
      output.querySelector(`[data-pane="${pane}"]`).focus({ preventScroll: true });
    } else if (d.person !== undefined) {
      if (selected === d.member) closeDetail(true);
      else inspect(+d.person);
    } else if (d.worker !== undefined) {
      closeDetail();
      pane = 'team';
      showPlan();
      inspect(+d.worker);
    } else if (d.job !== undefined) revealJob(+d.job);
    else if (d.solo) moveRole(d.solo, 'solo');
  };
  form.onchange = (e) => moveRole(e.target.dataset.duty, e.target.value);
  form.onkeydown = (e) => {
    if (e.key === 'Escape' && selected) {
      e.preventDefault();
      closeDetail(true);
    }
    if (e.target === text) {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        preview.click();
      }
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      e.preventDefault();
      form.querySelector(e.shiftKey ? '[data-act="redo"]' : '[data-act="undo"]').click();
    }
  };
  function dropTarget(e) {
    const el = e.target.closest('[data-person]');
    if (!el || dragging < 0 || +el.dataset.person === dragging || fixed(plan.groups[+el.dataset.person]))
      return;
    return el;
  }
  function finishDrag() {
    dragging = -1;
    output
      .querySelectorAll('.ap-target,.ap-dragging')
      .forEach((el) => el.classList.remove('ap-target', 'ap-dragging'));
  }
  output.ondragstart = (e) => {
    const el = e.target.closest('[data-person]');
    if (!el || preview.disabled || fixed(plan.groups[+el.dataset.person])) return e.preventDefault();
    dragging = +el.dataset.person;
    el.classList.add('ap-dragging');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', '合并分工');
  };
  output.ondragover = (e) => {
    const el = dropTarget(e);
    if (el) {
      e.preventDefault();
      el.classList.add('ap-target');
    }
  };
  output.ondragleave = (e) => {
    const el = e.target.closest('[data-person]');
    if (el && !el.contains(e.relatedTarget)) el.classList.remove('ap-target');
  };
  output.ondragend = finishDrag;
  output.ondrop = (e) => {
    e.preventDefault();
    const el = dropTarget(e);
    if (!el) return finishDrag();
    const groups = roleSet(plan),
      source = groups[dragging];
    groups[+el.dataset.person].push(...source);
    groups.splice(dragging, 1);
    finishDrag();
    requestPlan(groups, '', source[0]);
  };
  text.oninput = reset;
  apply.onclick = async () => {
    if (!plan || dirty || apply.disabled || preview.disabled || busy() || !active()) return;
    apply.disabled = true;
    body.inert = true;
    status.textContent = '正在应用方案…';
    try {
      const result = await api('staff', {
        text: plan.text,
        mode: plan.mode,
        groups: roleSet(plan),
        fingerprint: plan.fingerprint,
      });
      if (!active()) return;
      if (form.isConnected && modal.open) modal.close();
      await applied(result);
    } catch (e) {
      if (!form.isConnected || !modal.open) return failure(e);
      reset();
      error.textContent = e.message;
    } finally {
      body.inert = false;
    }
  };
  reset();
  if (last && !last.stale) requestPlan(roleSet(last), 'initial');
  else if (inputs.length || last) requestPlan(undefined, 'initial');
}
