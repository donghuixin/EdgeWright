// Owner-only controls for the active project. The server remains authoritative.
(() => {
  const esc = (v) =>
    String(v ?? '').replace(
      /[&<>"']/g,
      (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
    );
  const cut = (v, n = 75) => (String(v || '').length > n ? v.slice(0, n) + '…' : v);
  const when = (n) => new Date(n * 1000).toLocaleString('zh-CN', { hour12: false });
  const clock = (n) =>
    new Date(n * 1000).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
  const drawings = {
    chat: 'M7 19 3 21V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v8a4 4 0 0 1-4 4ZM7.5 9h9m-9 4h6',
    jobs: 'M8 5H5v16h14V5h-3M9 3h6v4H9zM8.5 13l2.5 2.5 4.5-5',
    book: 'M12 6C9 4 6 4 2 4v15c4 0 7 0 10 2 3-2 6-2 10-2V4c-4 0-7 0-10 2v15',
    time: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2',
    usage: 'M4 4v16h17M9 15v-5m5 5V5m5 10V8',
    close: 'm6 6 12 12M18 6 6 18',
    refresh: 'M20 5v6h-6M4 19v-6h6M4.6 8a8 8 0 0 1 14.8 1M19.4 16a8 8 0 0 1-14.8-1',
    people:
      'M15 20v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2m10-13a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Zm4-3a3.5 3.5 0 0 1 0 6.5m1 3a5 5 0 0 1 5 5V20',
    down: 'm6 9 6 6 6-6',
    export: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
    send: 'M3 3l18 9-18 9 2-9zM5 12h9',
    plus: 'M12 4v16M4 12h16',
    search: 'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0Zm-2 5 5.5 5.5',
    question: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9.5 9a2.5 2.5 0 0 1 5 0c0 2-2.5 2-2.5 5m0 2.5v.2',
    arrow: 'M5 12h14m-5-5 5 5-5 5',
    tick: 'm5 12 4.5 4.5L19 7',
    bolt: 'M14 2 4 14h7l-1 8 10-12h-7z',
    team: 'M3 7V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v2M3 7v9l3-3h2m2-2a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v10l-3-3h-6a2 2 0 0 1-2-2z',
  };
  const icon = (name, size = 17) =>
    '<svg aria-hidden="true" width="' +
    size +
    '" height="' +
    size +
    '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    drawings[name] +
    '"/></svg>';
  const hint = (s) => '<p class="ch-muted">' + esc(s) + '</p>';
  const label = (s, field) => '<label><span>' + esc(s) + '</span>' + field + '</label>';
  const option = (id, text, active) =>
    '<option value="' + esc(id) + '" ' + (active ? 'selected' : '') + '>' + esc(text) + '</option>';
  const select = (id, options, name) =>
    '<select id="ch-' + id + '" aria-label="' + esc(name) + '">' + options + '</select>';
  const input = (id, placeholder, type = 'text', value = '') =>
    '<input id="ch-' +
    id +
    '" aria-label="' +
    esc(placeholder) +
    '" placeholder="' +
    esc(placeholder) +
    '" type="' +
    type +
    '" value="' +
    esc(value) +
    '">';
  const area = (id, placeholder, value = '') =>
    '<textarea id="ch-' +
    id +
    '" rows="3" aria-label="' +
    esc(placeholder) +
    '" placeholder="' +
    esc(placeholder) +
    '">' +
    esc(value) +
    '</textarea>';
  const btn = (action, text, id = '', style = '', symbol = '') =>
    '<button type="button" class="' +
    style +
    '" data-ch="' +
    action +
    '" data-id="' +
    esc(id) +
    '">' +
    (symbol ? icon(symbol) : '') +
    esc(text) +
    '</button>';
  const control = (op, name, symbol = op) =>
    '<button type="button" data-ch="' +
    op +
    '" aria-label="' +
    name +
    '" title="' +
    name +
    '" class="ch-tool">' +
    icon(symbol, 19) +
    '</button>';
  const row = (s) => '<div class="ch-row">' + s + '</div>';
  const heading = (s, i) => '<h3>' + (i ? icon(i, 19) : '') + esc(s) + '</h3>';
  const box = (s, i, body) => '<section class="ch-box">' + heading(s, i) + body + '</section>';
  const feed = (items, empty) =>
    items.length ? items.join('') : '<div class="ch-empty">' + esc(empty) + '</div>';
  const item = (title, body, extra = '') =>
    '<div class="ch-item"><small>' + esc(title) + '</small><p>' + esc(body) + '</p>' + extra + '</div>';
  const tabs = [
    ['会话与协商', '会话', 'chat'],
    ['派工与会签', '派工', 'jobs'],
    ['设计记忆', '记忆', 'book'],
    ['后台唤醒', '唤醒', 'time'],
    ['用量与额度', '用量', 'usage'],
  ];
  let root,
    ctx,
    S,
    hub,
    use,
    tab,
    room,
    search,
    job,
    busy = false,
    page = 0,
    timer;
  const drafts = new Map();
  const $ = (id) => root.querySelector('#ch-' + id);
  const val = (id) => $(id)?.value || '';
  const person = (id) => S.agents.find((a) => a.id === id);
  const nameOf = (id) => {
    if (id === '') return '全部会话';
    if (id === 'team') return '研发群组';
    if (id === 'owner') return '项目负责人';
    return person(id)?.name || id;
  };
  const isActive = (t) => t.active !== false && t.state !== 'superseded';
  const active = () => S.tasks.filter(isActive);
  const canReadJob = (t) => isActive(t) || t.state === 'done';
  const jobList = () => S.tasks.filter(canReadJob);
  const readOnlyRoom = () => !room || room === 'owner';
  const staff = (id, name, extra = '', except = '') =>
    select(
      id,
      extra +
        S.agents
          .filter((a) => a.id !== except && (!a.paused || id === 'room'))
          .map((a) => option(a.id, a.name + ' · ' + a.id, id === 'room' && room === a.id))
          .join(''),
      name,
    );
  function avatar(id) {
    if (id === '') return '<span aria-hidden="true" class="ch-avatar ch-all">' + icon('chat') + '</span>';
    const a = person(id);
    const art = a
      ? window.ewPortrait?.(a.role, S.roles?.[a.role]?.duties)
      : id === 'owner'
        ? window.ewPortrait?.('owner')
        : null;
    const face =
      id === 'team' ? icon('people', 20) : art || (id === 'owner' ? '我' : esc(nameOf(id).slice(0, 1)));
    return (
      '<span aria-hidden="true" class="ch-avatar ' +
      (id === 'team' ? 'ch-group' : id === 'owner' ? 'ch-me' : '') +
      '">' +
      face +
      '</span>'
    );
  }
  function people(except = '') {
    const members = S.agents.filter((a) => !a.paused && a.id !== except);
    return (
      '<div class="ch-review">' +
      members
        .map(
          (a) =>
            '<label><input type="checkbox" name="vote" value="' +
            esc(a.id) +
            '">' +
            avatar(a.id) +
            '<span>' +
            esc(a.name) +
            '</span></label>',
        )
        .join('') +
      '</div>' +
      hint(members.length < 2 ? '至少需要两位可参与的工程师。' : '请选择 2 至 8 人。') +
      '<output id="ch-count" aria-live="polite"></output>'
    );
  }
  function contacts() {
    const list = active();
    const contact = (id) => {
      const a = person(id);
      const pending = hub.questions.filter((q) => q.author === id).length;
      const owned = list.filter((t) => t.agent === id);
      const current = owned.filter((t) => t.state !== 'done').length;
      const subtitle = () => {
        if (id === '') return '群组与工程师记录';
        if (id === 'team') return S.agents.length + ' 位工程师';
        if (id === 'owner') return '收件记录';
        if (a.paused) return '已暂停';
        if (pending) return '等待答复';
        if (current) return current + ' 项待处理';
        return owned.length ? '已交付 ' + owned.length + ' 项' : '暂无工单';
      };
      return (
        '<button type="button" class="ch-contact" data-ch="room" data-id="' +
        esc(id) +
        '" aria-pressed="' +
        (id === room) +
        '">' +
        avatar(id) +
        '<span><b>' +
        esc(nameOf(id)) +
        '</b><small>' +
        esc(subtitle()) +
        '</small></span>' +
        (pending
          ? '<span class="ch-badge" aria-label="' + pending + ' 个待答问题">' + pending + '</span>'
          : '') +
        '</button>'
      );
    };
    return (
      '<section class="ch-contacts" aria-label="联系人"><div class="ch-finder">' +
      icon('search') +
      input('find', '搜索联系人', 'search') +
      '</div>' +
      contact('') +
      contact('team') +
      (room === 'owner' ? contact('owner') : '') +
      '<h4>工程师 <span>' +
      S.agents.length +
      '</span></h4><div class="ch-list">' +
      S.agents.map((a) => contact(a.id)).join('') +
      '<p id="ch-nomatch" ' +
      (S.agents.length ? 'hidden' : '') +
      '>没有匹配的工程师</p></div></section>'
    );
  }
  function originLink(m) {
    if (m.room === 'owner') return btn('room', '负责人收件箱', 'owner', 'ch-origin', 'arrow');
    if (!m.room || (m.room !== 'team' && !person(m.room))) return '';
    const from = m.room === 'team' ? '研发群组' : m.room === m.author ? '个人会话' : nameOf(m.room);
    return btn('room', from, m.room, 'ch-origin', 'arrow');
  }
  function message(m) {
    const own = m.author === 'owner';
    const link = m.task ? btn('task', '#' + m.task, m.task, 'ch-task') : '';
    const label = {
      discussion: '发起讨论',
      signal: '事件',
      alarm: '提醒',
      checkpoint: '进度',
      answer: '工单答复',
      reply: '答复',
      transfer: '改派',
      question: '提问',
      request: '请协助',
    }[m.kind];
    return (
      '<div class="ch-message ' +
      (own ? 'ch-own' : '') +
      '">' +
      avatar(m.author) +
      '<div><div class="ch-meta"><b>' +
      esc(own ? '我' : nameOf(m.author)) +
      '</b>' +
      (label ? '<span>' + esc(label) + '</span>' : '') +
      link +
      (room === '' ? originLink(m) : '') +
      '<time title="' +
      esc(when(m.at)) +
      '">' +
      esc(clock(m.at)) +
      '</time></div><p>' +
      esc(m.body) +
      '</p></div></div>'
    );
  }
  function thread() {
    let date = '';
    const messages = hub.messages.map((m) => {
      const next = new Date(m.at * 1000).toLocaleDateString('zh-CN', {
        month: 'long',
        day: 'numeric',
        year: 'numeric',
      });
      const stamp = date === next ? '' : '<div class="ch-stamp">' + esc(next) + '</div>';
      date = next;
      return stamp + message(m);
    });
    const owner = room === 'owner';
    const team = room === 'team';
    const reading = readOnlyRoom();
    const mobile = staff(
      'room',
      '切换会话',
      option('', '全部会话', room === '') +
        option('team', '研发群组', team) +
        (owner ? option('owner', '负责人收件箱', true) : ''),
    );
    const intro = reading
      ? '进入研发群组或选择工程师，开始第一次讨论。'
      : team
        ? '讨论首板方案、分享设计进展，或邀请工程师依次研判。'
        : '把问题发给' + nameOf(room) + '，需要正式交付时选择「发送并派研判」。';
    const scope = reading ? '按时间汇总 · 点击工单号查看记录' : team ? '项目成员共享' : room;
    const questions = hub.questions.length;
    const title =
      '<div class="ch-thread-title">' +
      avatar(room) +
      '<div class="ch-grow"><h3>' +
      esc(owner ? '负责人收件箱' : nameOf(room)) +
      '</h3>' +
      mobile +
      hint(scope) +
      '</div>' +
      (reading || team ? '' : control('space', '导出个人工作区', 'export')) +
      btn('inbox', '待答 ' + questions, '', 'ch-inbox-btn' + (questions ? ' has-q' : ''), 'question') +
      '</div>';
    const log =
      '<div id="ch-log" role="log" aria-label="沟通记录">' +
      (messages.join('') ||
        '<div class="ch-intro">' +
          icon('chat', 32) +
          '<b>' +
          esc(reading ? '暂无会话记录' : team ? '发起第一次讨论' : '开始会话') +
          '</b>' +
          hint(intro) +
          '</div>') +
      '</div>';
    if (reading) {
      const footer =
        '<div class="ch-summary"><span>最近 ' +
        messages.length +
        ' 条 · 进入会话后可发送消息</span>' +
        (owner
          ? btn('room', '返回全部会话', '', 'ch-plain', 'chat')
          : btn('room', '进入研发群组', 'team', 'ch-plain', 'people')) +
        '</div>';
      return '<section class="ch-thread ch-box ch-aggregate">' + title + log + footer + '</section>';
    }
    const invitation = team
      ? '<button type="button" data-ch="invite" aria-expanded="false" aria-controls="ch-invite" class="ch-plain">' +
        icon('people') +
        '邀请工程师讨论</button>'
      : '';
    const picker =
      '<div id="ch-invite" hidden><div class="ch-row">' +
      heading('邀请工程师讨论', 'people') +
      control('hideinvite', '收起邀请', 'close') +
      '</div>' +
      hint('按下方列表顺序依次创建研判单。成员领取或获授权执行后，答复会发到群组。') +
      people() +
      '</div>';
    const bind =
      '<div class="ch-bind">' +
      select('inputRef',option('', '研判输入 · 仅题面') +
        Object.keys(S.inputs).filter(k => k !== 'dev-history' && !k.startsWith('rd-spec-'))
          .map(k => option(k,k + ' · v' + S.inputs[k].revision)).join(''), '派研判或讨论时附工程输入') +
      select('parentRef',option('', '前序交付 · 可选') +
        active().filter(t => t.state === 'done' && t.run).reverse()
          .map(t => option(t.id, '#' + t.id + ' ' + cut(t.title,50))).join(''), '派研判或讨论时附上游工单') +
      '</div>';
    const composer =
      '<div class="ch-compose">' +
      '<small class="ch-destination">' +
      esc(S.name + ' · 发给' + nameOf(room)) +
      '</small>' +
      area(
        'body',
        team ? '写下问题或分享项目进展…' : '给' + nameOf(room) + '发送消息…',
        drafts.get('room:' + room),
      ) +
      bind +
      '<div class="ch-row">' +
      invitation +
      '<small class="ch-shortcut">Ctrl + Enter</small>' +
      btn('post', '发送消息', '', team ? 'primary' : '', 'send') +
      (team
        ? btn('discuss', '发起群组讨论', '', 'primary', 'people')
        : btn('send', '发送并派研判', '', 'primary', 'jobs')) +
      '</div></div>';
    return (
      '<section class="ch-thread ch-box">' + title + log + (team ? picker : '') + composer + '</section>'
    );
  }
  function inbox() {
    const questions = hub.questions.map(
      (q) =>
        '<article class="ch-question"><div class="ch-row">' +
        avatar(q.author) +
        '<b>' +
        esc(nameOf(q.author)) +
        '</b>' +
        btn('task', '#' + q.task, q.task, 'ch-task') +
        '</div>' +
        '<p>' +
        esc(q.body) +
        '</p>' +
        (q.child ? hint('已转给' + nameOf(q.target) + ' · #' + q.child + '，你也可以直接答复。') : '') +
        area('reply' + q.id, '补充工况或结论', drafts.get(q.id)) +
        btn('reply', '答复并继续', q.id, 'primary', 'arrow') +
        '</article>',
    );
    const related = jobList()
      .filter((t) => readOnlyRoom() || room === 'team' || t.agent === room)
      .reverse()
      .slice(0, 4);
    return (
      '<section class="ch-inbox" aria-label="待处理"><div class="ch-row">' +
      heading('待答问题', 'question') +
      '<span class="ch-badge">' +
      questions.length +
      '</span>' +
      control('outbox', '返回会话', 'close') +
      '</div>' +
      feed(questions, '没有等待答复的问题') +
      heading(readOnlyRoom() || room === 'team' ? '最近工单' : '相关工单', 'jobs') +
      feed(
        related.map(
          (t) =>
            '<button type="button" class="ch-recent" data-ch="task" data-id="' +
            t.id +
            '"><small>#' +
            t.id +
            '</small><span>' +
            esc(
              cut(
                t.title.replace(/^群组讨论，[^·]*·\s*/, () => nameOf(t.agent) + ' · '),
                34,
              ),
            ) +
            '</span>' +
            icon('arrow', 15) +
            '</button>',
        ),
        '暂无工单',
      ) +
      hint('授权模型接单时会附带相关会话、群组近况和有效决策。') +
      '</section>'
    );
  }
  const chats = () => contacts() + thread() + inbox();

  function jobs() {
    const list = jobList();
    if (!list.length) return box('派工', 'jobs', hint('先使用总架构师规划，或为团队创建工单。'));
    const t = list.find((t) => String(t.id) === String(job)) || list[0];
    job = t.id;
    const task = select(
      'job',
      list
        .map((a) =>
          option(
            a.id,
            '#' + a.id + ' ' + (isActive(a) ? '' : '〔归档〕') + cut(a.title, 42) + ' · ' + nameOf(a.agent),
            t.id === a.id,
          ),
        )
        .join(''),
      '选择工单',
    );
    const state =
      t.decision === 'accepted'
        ? '已接收'
        : t.hold?.reason
          ? '等待处理'
          : { queued: '待执行', running: '执行中', done: '已交付', failed: '执行失败' }[t.state] || t.state;
    let body =
      task +
      '<div class="ch-assignee">' +
      avatar(t.agent) +
      '<b>' +
      esc(nameOf(t.agent)) +
      '</b><small>' +
      esc(state) +
      '</small></div>' +
      '<p>' +
      esc(t.title) +
      '</p>' +
      hint(t.hold?.reason || t.waiting || t.summary || '');
    if (!isActive(t)) {
      body += hint('已归档。可回看协作记录、补充备注，原交付状态保持不变。');
    } else if (t.state === 'done') {
      const ballots = hub.votes.filter((v) => v.subject === t.id && !v.stale);
      body += heading('联合评审', 'people');
      if (ballots.length)
        body += ballots
          .map((v) =>
            item(
              '会签 #' + v.task + ' · ' + nameOf(v.reviewer),
              { approve: '赞同', revise: '要求修改' }[v.vote] || '待提交明确意见',
              btn('task', '查看会签单', v.task, 'ch-plain', 'arrow'),
            ),
          )
          .join('');
      else if (t.decision !== 'accepted')
        body +=
          hint('交付人不参与。全部赞同后仍由负责人验收。') +
          people(t.agent) +
          btn('panel', '发起联合评审', '', 'primary', 'people');
      else body += hint('负责人已接收本次交付。');
    } else if (t.hold?.kind === 'question') {
      body += btn('questions', '前往答复', '', 'primary', 'question');
    } else {
      const human = t.hold?.kind === 'human';
      if (t.action === 'consult') {
        const vote = hub.votes.find((v) => v.task === t.id);
        if (vote) body += hint('请用 JSON 提交会签，vote 填 approve 或 revise，advice 写明依据。');
        if (t.state !== 'running')
          body +=
            area(
              'body',
              human ? '填写人工结论，或向同事追问' : '写下需要确认的问题',
              drafts.get('job' + t.id),
            ) +
            row(
              staff('target', '向谁提问', option('owner', '项目负责人', true), t.agent) +
                btn('ask', '等待答复', '', human ? '' : 'primary', 'question'),
            );
        body += row(
          (human ? btn('human', '提交人工结论', '', 'primary', 'tick') : btn('takeover', '人工接管')) +
            (t.hold ? btn('resume_task', '恢复自动领取') : ''),
        );
      }
      if (!hub.votes.some((v) => v.task === t.id) && !(t.state === 'running' && t.action !== 'consult')) {
        body +=
          heading('改派工单', 'arrow') +
          row(
            staff('agent', '接手工程师', option('', '选择接手人', true), t.agent) + btn('transfer', '改派'),
          ) +
          hint('保留原工单号和历史。改派进行中的研判会撤销旧凭据，已发出的模型请求仍可能计费。');
      }
    }
    return (
      box('选择工单', 'jobs', body) +
      box(
        '协作记录',
        'chat',
        btn('room', '与' + nameOf(t.agent) + '会话', t.agent, 'ch-plain', 'chat') +
        feed(
          hub.messages
            .filter((m) => m.task === t.id)
            .map((m) => item(nameOf(m.author) + ' · ' + when(m.at), m.body, originLink(m))),
          '暂无讨论记录。',
        ) +
        label(
          '#' + t.id + ' 工单备注 · 同步到' + nameOf(t.agent) + '的会话',
          area('note', '补充设计依据、问题或复核结论…', drafts.get('note:' + t.id)),
        ) +
        row(btn('note', '写入备注', t.id, 'primary', 'plus') + hint('仅记录，不派单或调用模型。')) +
        (t.state === 'done'
          ? ''
          : hint('研判执行者可用 checkpoint 保存断点。提交提问后释放执行权，答复会进入下次领取的工作包。')),
      )
    );
  }
  function memory() {
    const records = hub.memory.map((m) =>
      item(
        (m.stale ? '已失效 · ' : '') +
          (m.kind === 'lesson' ? '经验' : '决策') +
          ' · ' +
          when(m.at) +
          (m.source ? ' · ' + m.source : '') +
          (m.task ? ' · #' + m.task : ''),
        m.body,
      ),
    );
    return (
      box(
        '写入设计记忆',
        'book',
        select('kind', option('decision', '设计决策') + option('lesson', '复盘经验'), '记录类型') +
          area('body', '记录选择、理由、依据与失效条件', drafts.get('memory')) +
          label(
            '关联工程输入',
            select(
              'source',
              option('', '项目通用') +
                Object.keys(S.inputs)
                  .filter((k) => !k.startsWith('rd-spec-'))
                  .map((k) => option(k, k))
                  .join(''),
              '关联工程输入',
            ),
          ) +
          label(
            '关联已交付工单',
            select(
              'baseline',
              option('', '不指定') +
                active()
                  .filter((t) => t.state === 'done')
                  .map((t) => option(t.id, '#' + t.id + ' ' + t.title))
                  .join(''),
              '关联已交付工单',
            ),
          ) +
          btn('remember', '写入经验库', '', 'primary', 'plus') +
          hint('关联版本失效后仍可检索，后续研判会排除旧记录。'),
      ) +
      box(
        '项目记录',
        'search',
        row(input('search', '搜索决策与经验', 'search', search) + btn('search', '搜索')) +
          feed(records, search ? '没有匹配的记录。' : '暂未记录决策和经验。'),
      )
    );
  }
  function wake() {
    const runner = hub.runner[0];
    return (
      box(
        '定时唤醒',
        'time',
        label('到时执行', staff('alarmagent', '到时执行', option('', '提醒群组并运行就绪工单', true))) +
          area('body', '写下提醒事项，或指定成员的研判任务', drafts.get('wake')) +
          row(
            label('首次延时（秒）', input('delay', '首次延时', 'number', 60)) +
              label('重复间隔（秒）', input('period', '重复间隔', 'number', 0)),
          ) +
          hint('间隔为 0 时只执行一次。循环间隔至少 60 秒。指定成员会创建研判单。') +
          btn('alarm', '添加定时任务', '', 'primary', 'plus') +
          heading('本地监听器', 'bolt') +
          hint(runner ? '上次心跳 ' + when(runner.at) + ' · 事件游标 ' + runner.cursor : '尚无监听心跳。') +
          hint('在仓库根目录启动监听器并保持进程运行，默认只执行本地工具。') +
          '<pre>python -m edgewright watch -w "项目目录"</pre>',
      ) +
      box(
        '待执行 · ' + hub.alarms.length,
        'time',
        feed(
          hub.alarms.map((a) =>
            item(
              when(a.due) +
                ' · ' +
                (a.period ? '每 ' + a.period + ' 秒' : '单次') +
                ' · ' +
                nameOf(a.agent || 'team'),
              a.body,
              btn('cancel_alarm', '取消', a.id),
            ),
          ),
          '暂无定时任务。',
        ) +
          heading('等待恢复', 'jobs') +
          feed(
            hub.holds.map((h) =>
              item(
                '#' + h.task,
                h.reason + (h.until ? ' · ' + when(h.until) : ''),
                btn('task', '查看工单', h.task, 'ch-plain', 'arrow'),
              ),
            ),
            '当前没有异常等待。',
          ),
      )
    );
  }
  function quota() {
    const total = use.total;
    const amounts = (a) =>
      Object.entries(a.costs || {})
        .map(([k, v]) => k + ' ' + v)
        .join(' · ') || '—';
    const render = (name, arr) =>
      heading(name) +
      feed(
        Object.entries(arr).map(([k, v]) =>
          item(
            k + ' · ' + v.calls + ' 次 · ' + v.unknown_tokens + ' 次未知',
            '输入 ' + (v.input_tokens ?? '—') + ' / 输出 ' + (v.output_tokens ?? '—') + ' · ' + amounts(v),
          ),
        ),
        '暂无记录',
      );
    const stat = (key, value) => '<div><small>' + key + '</small><strong>' + esc(value) + '</strong></div>';
    return (
      box(
        '项目用量',
        'usage',
        '<div class="ch-stats">' +
          stat('研判次数', total.calls) +
          stat('Token', total.total_tokens ?? '未知') +
          stat('已知费用', amounts(total)) +
          '</div>' +
          hint(total.unknown_cost + ' 次费用未知。费用根据手填单价估算，以服务商账单为准。') +
          render('按工程师', use.agents) +
          render('按模型配置', use.profiles),
      ) +
      box(
        '限制后续调用',
        'jobs',
        row(
          select(
            'scope',
            option('project', '整个项目') + option('agent', '单个工程师') + option('profile', '单个模型'),
            '额度范围',
          ) + '<div id="ch-targetwrap"></div>',
        ) +
          row(
            label('次数', input('calls', '不限', 'number')) +
              label('Token', input('tokens', '不限', 'number')),
          ) +
          row(
            label('费用', input('cost', '不限', 'number')) +
              label('币种', input('currency', 'USD', 'text', 'USD')),
          ) +
          hint('保存会替换该范围的全部限额。费用或 Token 未知时，相关限额会暂停后续调用。') +
          btn('limit', '保存额度', '', 'primary', 'tick') +
          heading('已设额度') +
          feed(
            use.limits.map((l, i) =>
              item(
                l.target || '项目',
                '次数 ' +
                  (l.max_calls ?? '—') +
                  ' · Token ' +
                  (l.max_tokens ?? '—') +
                  ' · ' +
                  l.currency +
                  ' ' +
                  (l.max_cost ?? '—'),
                btn('clear', '清除此条', i),
              ),
            ),
            '未设置项目额度',
          ),
      )
    );
  }
  function draw() {
    const nav = tabs
      .map(
        ([name, short, symbol], i) =>
          '<button type="button" role="tab" aria-controls="ch-view" aria-label="' +
          name +
          '" aria-selected="' +
          (i === tab) +
          '" tabindex="' +
          (i === tab ? '0' : '-1') +
          '" class="' +
          (i === tab ? 'primary' : '') +
          '" data-ch="tab" data-id="' +
          i +
          '">' +
          icon(symbol) +
          '<span>' +
          name +
          '</span><span>' +
          short +
          '</span></button>',
      )
      .join('');
    root.innerHTML =
      '<div class="ch-head"><div class="ch-brand">' +
      icon('team', 23) +
      '<div><h2 id="ch-title">协作中心</h2><small>' +
      esc(S.name) +
      '</small></div></div>' +
      '<div class="ch-tabs" role="tablist" aria-label="协作功能">' +
      nav +
      '</div><div class="ch-actions">' +
      control('refresh', '刷新') +
      control('close', '关闭') +
      '</div></div>' +
      '<div id="ch-error" role="status"></div><div id="ch-view" role="tabpanel" aria-label="' +
      tabs[tab][0] +
      '" class="ch-grid ' +
      (tab === 0 ? 'ch-chat' : 'ch-settings') +
      '">' +
      [chats, jobs, memory, wake, quota][tab]() +
      '</div>';
    if ($('log')) $('log').scrollTop = $('log').scrollHeight;
  }
  async function load(chooseRoom = false) {
    const seq = ++page;
    const args =
      tab === 2 ? { q: search } : tab === 0 ? { room } : tab === 1 && job ? { task: Number(job) } : {};
    const result = await Promise.all([
      ctx.api('status', {}, true),
      ctx.api('hub', args, true),
      ctx.api('usage', {}, true),
    ]);
    if (page !== seq) return false;
    const state = result[0];
    if (state.project !== ctx.project) throw Error('项目已切换，请重新打开。');
    if (tab === 1 && job && !state.tasks.some((t) => t.id === job && canReadJob(t)))
      throw Error('该工单不存在或已换版，请回工作台选择当前工单。');
    if (tab === 0 && !readOnlyRoom() && room !== 'team' && !state.agents.some((a) => a.id === room))
      throw Error('当前项目中找不到这位工程师。');
    // Preserve the team composer for new projects and explicit room selections.
    if (chooseRoom && !result[1].messages.length) {
      const aggregate = await ctx.api('hub', { room: '' }, true);
      if (page !== seq) return false;
      if (aggregate.messages.length) {
        room = '';
        result[1] = aggregate;
      }
    }
    [S, hub, use] = result;
    draw();
    return true;
  }

  function notice(text, error = false) {
    const panel = $('error');
    panel.textContent = text;
    panel.classList.toggle('ch-failure', error);
    clearTimeout(timer);
    timer = setTimeout(() => (panel.textContent = ''), error ? 9000 : 3600);
  }
  const bodyKey = () => ['room:' + room, 'job' + job, 'memory', 'wake'][tab];
  function showInbox(open) {
    $('view').classList.toggle('ch-reading', open);
    if (open) root.querySelector('[id^="ch-reply"]')?.focus();
    else root.querySelector('[data-ch="inbox"]')?.focus();
  }
  function invitation(open) {
    $('invite').hidden = !open;
    $('view').classList.toggle('ch-picking', open);
    root.querySelector('[data-ch="invite"]').setAttribute('aria-expanded', String(open));
    if (open) $('invite').querySelector('input,button')?.focus();
    else $('body').focus();
  }
  async function go(op, id) {
    if (op === 'tab') {
      tab = Number(id);
      if (tab === 1 && !job) job = active()[0]?.id || jobList()[0]?.id || '';
      await load();
      root.querySelector('[aria-selected="true"]').focus();
      return;
    }
    if (op === 'room') {
      tab = 0;
      room = id;
      await load();
      const contact = root.querySelector('[aria-pressed="true"]');
      contact?.scrollIntoView({ block: 'nearest' });
      ($('body') || ($('room')?.offsetParent ? $('room') : contact))?.focus({ preventScroll: true });
      return;
    }
    if (op === 'task') {
      if (!jobList().some((t) => t.id === +id)) throw Error('该工单已换版，可在工作台查看历史记录。');
      job = +id;
      tab = 1;
      await load();
      $('job')?.focus();
      return;
    }
    if (op === 'inbox' || op === 'outbox') return showInbox(op === 'inbox');
    if (op === 'questions') {
      tab = 0;
      await load();
      return showInbox(true);
    }
    if (op === 'invite' || op === 'hideinvite') return invitation(op === 'invite' && $('invite').hidden);
    if (op === 'refresh') return load();
    if (op === 'search') {
      search = val('search');
      await load();
      $('search').focus();
      return;
    }
    const p = {};
    if (readOnlyRoom() && ['post', 'send', 'discuss', 'space'].includes(op))
      throw Error('请先选择研发群组或一位工程师。');
    if (['post', 'send'].includes(op)) Object.assign(p, { body: val('body'), room, send: op === 'send' });
    if (op === 'note') {
      const t = jobList().find((t) => t.id === job && t.id === +id);
      if (tab !== 1 || !t || !person(t.agent)) throw Error('请重新选择要记录的工单。');
      Object.assign(p, { body: val('note'), room: t.agent, task: t.id, send: false });
    }
    if (op === 'space') {
      const r = await ctx.api('space', { agent: room });
      notice('导出目录 ' + r.workspace);
      return;
    }
    if (op === 'reply') Object.assign(p, { question: +id, body: val('reply' + id) });
    if (['transfer', 'takeover', 'ask', 'human', 'resume_task', 'panel'].includes(op)) p.task = +job;
    if (op === 'transfer') {
      p.agent = val('agent');
      if (!p.agent) throw Error('请先选择接手工程师。');
    }
    if (op === 'ask' || op === 'human') Object.assign(p, { body: val('body'), target: val('target') });
    if (op === 'discuss') p.body = val('body');
    if (op === 'discuss' || op === 'send') {
      if (val('inputRef')) {
        p.source = val('inputRef');
        p.input_sha = S.inputs[p.source].sha256;
      }
      if (val('parentRef')) {
        p.parent = Number(val('parentRef'));
        p.expected = S.tasks.find(t => t.id === p.parent)?.run;
      }
    }
    if (op === 'panel' || op === 'discuss') {
      p.reviewers = Array.from(root.querySelectorAll('input[name=vote]:checked'), (x) => x.value);
      if (p.reviewers.length < 2 || p.reviewers.length > 8) throw Error('请选择 2 至 8 位工程师。');
    }
    if (op === 'remember')
      Object.assign(p, {
        body: val('body'),
        kind: val('kind'),
        source: val('source'),
        task: +val('baseline') || null,
      });
    if (op === 'alarm')
      Object.assign(p, {
        body: val('body'),
        delay: +val('delay'),
        period: +val('period'),
        agent: val('alarmagent'),
      });
    if (op === 'cancel_alarm') p.id = +id;
    if (op === 'clear') {
      const r = use.limits[+id];
      Object.assign(p, { scope: r.scope, target: r.target });
    }
    if (op === 'limit') {
      const num = (k) => (val(k) === '' ? null : Number(val(k)));
      Object.assign(p, {
        scope: val('scope'),
        target: val('target'),
        max_calls: num('calls'),
        max_tokens: num('tokens'),
        max_cost: num('cost'),
        currency: val('currency'),
      });
      if ([p.max_calls, p.max_tokens, p.max_cost].every((v) => v === null))
        throw Error('请至少设置一项额度。');
    }
    if ('body' in p && !p.body.trim()) {
      $(op === 'reply' ? 'reply' + id : op === 'note' ? 'note' : 'body')?.focus();
      throw Error('请先填写内容。');
    }
    const question = {
      transfer: '确认改派给' + nameOf(p.agent) + '？',
      takeover: '接管后，旧执行凭据会立即失效。确认接管？',
      clear: '确认清除这条额度限制？',
    }[op];
    if (question && !window.confirm(question)) return;
    const action = op === 'send' || op === 'note' ? 'post' : op === 'clear' ? 'limit' : op;
    const result = await ctx.api(action, p, false, ctx.project);
    if ('body' in p) drafts.delete(op === 'reply' ? +id : op === 'note' ? 'note:' + id : bodyKey());
    await ctx.refresh();
    await load();
    if (op === 'post' || op === 'send') $('body')?.focus({ preventScroll: true });
    if (op !== 'post') {
      const feedback = {
        send: '已派研判单 #' + result?.task,
        note: '已写入工单 #' + id + ' 的协作记录',
        discuss: '已派发 ' + p.reviewers?.length + ' 张讨论工单',
        reply: '已答复，原工单恢复领取',
        ask: '已发出问题，等待答复',
        takeover: '已接管，请填写人工结论',
        panel: '已发起联合评审',
        alarm: '已添加定时任务',
        remember: '已写入经验库',
      };
      notice(feedback[op] || '已保存');
    }
  }
  async function guard(fn) {
    if (busy) return;
    const previous = { tab, room, search, job };
    const view = $('view');
    busy = true;
    root.setAttribute('aria-busy', 'true');
    try {
      await fn();
    } catch (e) {
      // A failed room or task switch must never retarget a still-visible editor.
      if (view === $('view')) {
        ({ tab, room, search, job } = previous);
        if ($('room')) $('room').value = room;
        if ($('job')) $('job').value = job;
      }
      if ($('error')) notice(e.message, true);
      else ctx.notify(e.message);
    } finally {
      busy = false;
      root.removeAttribute('aria-busy');
    }
  }
  function setup() {
    root = document.createElement('dialog');
    root.id = 'ew-hub';
    root.setAttribute('aria-labelledby', 'ch-title');
    document.body.appendChild(root);
    root.onclick = (e) => {
      const b = e.target.closest('[data-ch]');
      if (!b) return;
      if (b.dataset.ch === 'close') return root.close();
      guard(() => go(b.dataset.ch, b.dataset.id));
    };
    root.onclose = () => {
      page++;
      drafts.clear();
      clearTimeout(timer);
    };
    root.oninput = (e) => {
      const field = e.target;
      if (field === $('body')) drafts.set(bodyKey(), field.value);
      if (field === $('note')) drafts.set('note:' + job, field.value);
      if (field.id.startsWith('ch-reply')) drafts.set(Number(field.id.slice(8)), field.value);
      if (field === $('find')) {
        const q = field.value.toLowerCase().trim();
        let count = 0;
        for (const b of root.querySelectorAll('.ch-list button')) {
          b.hidden = !(b.textContent + ' ' + b.dataset.id).toLowerCase().includes(q);
          count += !b.hidden;
        }
        $('nomatch').hidden = !!count;
      }
    };
    root.onchange = (e) => {
      if (e.target === $('job')) guard(() => go('task', e.target.value));
      if (e.target === $('room')) guard(() => go('room', e.target.value));
      if (e.target.name === 'vote') {
        const checked = root.querySelectorAll('input[name=vote]:checked');
        $('count').textContent = '已选择 ' + checked.length + ' 人';
        for (const el of root.querySelectorAll('input[name=vote]:not(:checked)'))
          el.disabled = checked.length >= 8;
      }
      if (e.target === $('scope'))
        $('targetwrap').innerHTML =
          val('scope') === 'agent'
            ? staff('target', '工程师')
            : val('scope') === 'profile'
              ? select('target', S.models.map((m) => option(m.id, m.id)).join(''), '模型配置')
              : '';
    };
    root.onkeydown = (e) => {
      e.stopPropagation();
      if (e.isComposing) return;
      let op, id;
      if (e.target.matches('[role=tab]') && ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {
        op = 'tab';
        id =
          { Home: 0, End: tabs.length - 1 }[e.key] ??
          (tab + tabs.length + (e.key === 'ArrowRight' ? 1 : -1)) % tabs.length;
      }
      if (e.key === 'Enter' && e.target === $('search')) op = 'search';
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && tab === 0) {
        if (!readOnlyRoom() && e.target === $('body'))
          op = $('invite') && !$('invite').hidden ? 'discuss' : 'post';
        else if (e.target.id.startsWith('ch-reply')) {
          op = 'reply';
          id = e.target.id.slice(8);
        }
      }
      if (e.key === 'Escape') {
        if ($('view').classList.contains('ch-reading')) op = 'outbox';
        else if ($('invite') && !$('invite').hidden) op = 'hideinvite';
      }
      if (op) {
        e.preventDefault();
        guard(() => go(op, id));
      }
    };
  }
  window.ewCollab = {
    open: async (state) => {
      if (!root) setup();
      if (busy) return;
      const requested = state.job ? Number(state.job) : '';
      if (state.job && (!Number.isSafeInteger(requested) || requested <= 0)) throw Error('工单号无效。');
      if (ctx?.project !== state.project) drafts.clear();
      // A direct link can replace a visible thread. Never retarget its old composer.
      root.inert = true;
      ctx = state;
      job = requested;
      tab = job ? 1 : 0;
      room = state.room ?? 'team';
      search = '';
      try {
        if (!(await load(!job && state.room == null))) return;
      } catch (error) {
        if (ctx === state && root.open) root.close();
        throw error;
      } finally {
        if (ctx === state) root.inert = false;
      }
      if (!root.open) root.showModal();
      if ($('log')) $('log').scrollTop = $('log').scrollHeight;
    },
  };
})();
