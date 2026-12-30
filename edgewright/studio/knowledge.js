// The project and its engineering team are supplied by Studio, never inferred from a project name.
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const count = (v) => Number(v || 0).toLocaleString('zh-CN');
const version = (v) => esc(String(v || '').slice(0, 10));
const empty = (text) => `<div class="kb-blank" role="status">${esc(text)}</div>`;

function original(url) {
  if (!/^https?:\/\/[^/\s]/i.test(url || '')) return '';
  return `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">原站 ↗</a>`;
}

async function openPdf(ctx, active, button) {
  const { code, page } = button.dataset;
  const tab = window.open('about:blank', '_blank');
  button.disabled = true;
  try {
    if (tab) {
      tab.opener = null;
      tab.document.title = '正在读取 ' + code;
      tab.document.body.textContent = '正在校验本地 PDF…';
    }
    const blob = await ctx.api('knowledge.pdf', { code }, true, ctx.project);
    if (!active()) return tab?.close();
    if (!(blob instanceof Blob) || !blob.size) throw new Error('未收到 PDF 文件');
    const url = URL.createObjectURL(blob.type === 'application/pdf' ? blob : new Blob([blob], { type: 'application/pdf' }));
    setTimeout(() => URL.revokeObjectURL(url), 120000);
    if (tab && !tab.closed) tab.location.replace(url + '#page=' + (Number(page) || 1));
    else if (!tab) {
      const a = document.createElement('a');
      a.href = url;
      a.download = code + '.pdf';
      a.click();
      ctx.notify('新窗口被拦截，已改为下载 PDF');
    }
  } catch (err) {
    tab?.close();
    if (active()) ctx.notify(err.message, true);
  } finally {
    button.disabled = false;
  }
}

export async function showKnowledge(ctx, desired = {}) {
  if (!ctx.active()) return;
  const root = document.createElement('div');
  root.id = 'ewKnowledge';
  root.className = 'room';
  const active = () => ctx.active() && ctx.el.contains(root);
  const find = (sel) => root.querySelector(sel);
  ctx.el.replaceChildren(root);
  ctx.el.scrollTop = 0;
  root.innerHTML = empty('正在读取本地知识库…');
  let index;
  try {
    index = await ctx.api('knowledge.index', {}, true, ctx.project);
  } catch (err) {
    if (!active()) return;
    root.innerHTML = `<h1>工程知识库</h1>${empty(err.message)}<button class="outline">重新加载</button>`;
    find('button').onclick = () => showKnowledge(ctx, desired);
    return;
  }
  if (!active()) return;
  const { roles, documents } = index;
  const docs = new Map(documents.map(d => [d.code, d]));
  const team = ctx.state.agents || [];
  const jobs = [...(ctx.state.tasks || [])].sort((a, b) => b.id - a.id);
  const members = new Map(team.map(a => [a.id, a]));
  const otherRoles = Object.entries(roles).filter(([key]) => !team.some(a => a.role === key));
  const duties = new Set(team.flatMap(({ role }) => [
    role, roles[role]?.base, ...(ctx.state.roles?.[role]?.duties || []),
  ]));
  const examples = ['时钟跨分割', '差分对换层回流', ...[
    ['flex', 'FPC 连接器针序'],
    ['rf', 'WiFi 天线净空'],
    ['analog', 'ADC 接地'],
    ['manufacturing', '阻抗测试条'],
  ].filter(([duty]) => duties.has(duty)).map(([, query]) => query)].slice(0, 4);
  let agent = desired?.agent || '', role = '', job = desired?.task, attempt = desired?.attempt;
  let response, tab = '', requestId = 0;
  const currentJob = () => jobs.find(t => t.id === job);
  const filters = [
    { key: '', title: '全部知识卡', count: index.cards },
    ...team.map(a => {
      const info = roles[a.role];
      return { key: 'a:' + a.id, title: a.name, desc: info?.title || ctx.state.roles?.[a.role]?.title || a.role,
        count: info?.count || 0, topics: info?.topics };
    }),
    ...otherRoles.map(([key, r]) => ({ key: 'r:' + key, title: r.title, count: r.count, topics: r.topics })),
  ];
  const filterRow = (f) => `<button type="button" data-filter="${esc(f.key)}" title="${esc(f.topics || f.title)}">
    <span>${esc(f.title)}${f.desc && f.desc !== f.title ? `<small>${esc(f.desc)}</small>` : ''}</span>
    <b>${count(f.count)}</b></button>`;
  root.innerHTML = `
    <div class="kb-line kb-head">
      <div><h1>工程知识库</h1><p>${count(index.cards)} 张知识卡　${count(index.pdfs)} 份已索引 PDF　${count(index.pages)} 页　${count(index.passages)} 个原文片段</p></div>
      <div class="kb-line"><small title="${esc(index.version)}">版本 ${version(index.version)}</small>
        <button type="button" class="outline" data-books aria-expanded="false">来源书目 · ${count(documents.length)}</button></div>
    </div>
    <div class="kb-box kb-books" hidden></div>
    <div class="kb-box kb-tools">
      <form class="kb-search" role="search">
        <input type="search" maxlength="600" aria-label="检索知识卡和原文" placeholder="输入网络名、接口或问题，检索知识卡和原文" autocomplete="off">
        <button class="primary" type="submit">检索</button>
        <select aria-label="按工单查看知识" data-jobs ${jobs.length ? '' : 'disabled'}>
          <option value="">${jobs.length ? '按工单查看…' : '当前项目暂无工单'}</option>
          ${jobs.map(t => `<option value="${esc(t.id)}">#${esc(t.id)}　${esc(t.title)}</option>`).join('')}
        </select>
      </form>
      <div class="kb-line kb-examples"><small>试试</small>
        ${examples.map(q => `<button type="button" data-ask="${esc(q)}">${esc(q)}</button>`).join('')}
        <button type="button" data-reset>清空筛选</button>
      </div>
    </div>
    <div class="kb-grid">
      <div class="kb-box kb-team">
        <div class="kb-line"><b>项目工程师 · ${count(team.length)}</b><small>知识卡</small></div>
        ${filters.slice(0, team.length + 1).map(filterRow).join('')}
        ${otherRoles.length ? `<details><summary>其他岗位 · ${count(otherRoles.length)}</summary>${filters.slice(team.length + 1).map(filterRow).join('')}</details>` : ''}
      </div>
      <select class="kb-compact" aria-label="工程师与岗位">
        ${filters.map(f => `<option value="${esc(f.key)}">${esc(f.title)} ${esc(f.desc)} · ${count(f.count)} 张</option>`).join('')}
      </select>
      <div class="kb-main" aria-live="polite"></div>
    </div>`;
  const main = find('.kb-main'), input = find('input'), jobsSelect = find('[data-jobs]');
  function source(ref) {
    const doc = docs.get(ref.code);
    const pages = (ref.pages || []).filter(p => Number.isInteger(p) && p > 0);
    const title = ref.title || doc?.title || ref.code;
    const pageButton = p => `<button data-code="${esc(ref.code)}" data-page="${p}" title="${esc(title)}">${p ? '第 ' + p + ' 页' : '打开 PDF'}</button>`;
    const local = doc?.sha256 || ref.local;
    return `<div class="kb-source"><b>${esc(ref.code)}</b><span>${esc(title)}</span>
       ${local ? (pages.length ? pages.map(pageButton).join('') : pageButton(0))
          : pages.length ? `<small>PDF 第 ${pages.join('、')} 页</small>` : ''}
       ${original(ref.url || doc?.url)}</div>`;
  }
  function card(c) {
    return `<div class="kb-box kb-card">
      <div class="kb-line"><span class="kb-code">${esc(c.id)}</span><h2>${esc(c.title)}</h2></div>
      <dl><dt>适用</dt><dd>${esc(c.when)}</dd><dt>执行</dt><dd>${esc(c.action)}</dd><dt>验证</dt><dd>${esc(c.verify)}</dd></dl>
      <div class="kb-refs">${(c.sources || []).map(source).join('')}</div>
    </div>`;
  }
  function render() {
    const r = response;
    const task = currentJob();
    const key = task ? task.duty || members.get(task.agent)?.role : members.get(agent)?.role || role;
    const scope = roles[key] || roles[r.role];
    const name = task ? r.agent : members.get(agent)?.name;
    const heading = [...new Set([name, scope?.title].filter(Boolean))].join(' · ') || '全部岗位';
    const captured = r.captured;
    const tabs = [
      ...(job != null ? [['captured', '工单记录', captured?.items?.length], ['preview', '现版建议', r.preview?.items?.length]] : []),
      ['items', '相关知识卡', r.total], ['passages', '原文片段', r.passages.length],
    ];
    const packet = tab === 'captured' ? captured : tab === 'preview' ? r.preview : null;
    let note = '', body = '';
    if (tab === 'captured') {
      note = !captured ? '本次运行没有知识快照，无法确认当时是否收到了资料。'
        : captured.status === 'unavailable' ? '本次运行未能读取知识库。' + (captured.reason || '')
        : '本次运行的工单包实际附带了以下资料。是否采纳请查看工程师交付记录。';
    } else if (tab === 'preview') {
      note = (captured ? '' : '该工单未记录本次运行的知识快照。') + '以下建议由当前版本按工单和岗位生成，仅供复核。';
    } else if (tab === 'passages') {
      note = '原文来自全库检索，优先显示岗位相关资料。页码按 PDF 文件顺序计。';
      body = r.passages.map(p => `<div class="kb-box kb-card">${source({ ...p, pages: [p.page] })}${p.via ? '<small>由知识卡 ' + esc(p.via) + ' 引用，供延伸阅读</small>' : ''}<p dir="auto">${esc(p.text)}</p></div>`).join('')
        || empty(r.query ? '未检索到相关原文。' : '输入关键词后可查看原文片段。');
    } else {
      if (r.total > r.items.length) note = '仅展示前 ' + r.items.length + ' 张，请增加检索词缩小范围。';
      if (job != null) note = '按当前工单内容匹配，实际附带的资料请查看工单记录。' + note;
      body = r.items.map(card).join('') || empty('没有匹配的知识卡。请换个关键词或选择全部岗位。');
    }
    if (packet) body = (packet.items || []).map(card).join('');
    if (tab === 'preview' && !body) body = empty('当前没有可推荐的知识卡。');
    main.innerHTML = `
      ${job != null ? `<div class="kb-line kb-job"><b>#${esc(job)} · ${esc(task?.title)}</b>
        <small>${attempt || task?.attempt ? '第 ' + esc(attempt || task?.attempt) + ' 次运行' : '尚未运行'}</small>
        <button type="button" class="outline" data-task>查看工单</button></div>` : ''}
      <div class="kb-line kb-scope"><b>${esc(heading)}</b>${scope ? `<small>${count(scope.count)} 张卡 · ${count(scope.docs)} 份来源</small>` : ''}</div>
      ${scope?.topics ? `<p class="kb-topics">${esc(scope.topics)}</p>` : ''}
      <div class="kb-line kb-tabs">${tabs.map(([id, label, n]) =>
        `<button type="button" data-tab="${id}" aria-pressed="${tab === id}">${label}${n == null ? '' : ' · ' + count(n)}</button>`).join('')}</div>
      ${note ? `<div class="kb-note">${esc(note)} ${packet?.version ? '版本 ' + version(packet.version) : ''}</div>` : ''}
      ${body}`;
  }
  async function search() {
    const id = ++requestId;
    if (root.getBoundingClientRect().top < ctx.el.getBoundingClientRect().top) ctx.el.scrollTop = 0;
    const scope = currentJob()?.agent || agent;
    const filter = scope ? 'a:' + scope : role ? 'r:' + role : '';
    for (const el of root.querySelectorAll('[data-filter]')) el.setAttribute('aria-pressed', el.dataset.filter === filter);
    find('.kb-compact').value = filter;
    jobsSelect.value = job ?? '';
    main.innerHTML = empty('正在检索…');
    const params = job != null ? { task: job, attempt } : { query: input.value.trim(), agent, role };
    try {
      const result = await ctx.api('knowledge.search', params, true, ctx.project);
      if (!active() || id !== requestId) return;
      response = result;
      tab = job == null ? 'items' : result.captured ? 'captured' : 'preview';
      render();
    } catch (err) {
      if (active() && id === requestId) main.innerHTML = empty(err.message);
    }
  }
  function manual(filter) {
    if (filter === undefined && currentJob()) filter = 'a:' + currentJob().agent;
    job = attempt = undefined;
    if (filter !== undefined) {
      agent = filter.startsWith('a:') ? filter.slice(2) : '';
      role = filter.startsWith('r:') ? filter.slice(2) : '';
    }
    return search();
  }
  find('form').onsubmit = e => { e.preventDefault(); manual(); };
  find('.kb-compact').onchange = e => manual(e.target.value);
  jobsSelect.onchange = () => {
    if (!jobsSelect.value) return manual('');
    job = Number(jobsSelect.value);
    attempt = undefined;
    agent = role = input.value = '';
    search();
  };
  root.onclick = e => {
    const button = e.target.closest('button');
    if (!button || !active()) return;
    const data = button.dataset;
    if ('code' in data) return openPdf(ctx, active, button);
    if ('task' in data) return ctx.task(job);
    if ('filter' in data) return manual(data.filter);
    if ('ask' in data) { input.value = data.ask; return manual(); }
    if ('reset' in data) { input.value = ''; return manual(''); }
    if ('tab' in data) { tab = data.tab; return render(); }
    if ('books' in data) {
      const list = find('.kb-books');
      list.hidden = !list.hidden;
      button.setAttribute('aria-expanded', !list.hidden);
      if (!list.hidden) list.innerHTML = `<h2>来源书目</h2><p>页码按 PDF 文件顺序计。仅有原站链接的资料需在线复核。</p>${documents.map(source).join('')}`;
    }
  };
  await search();
}
