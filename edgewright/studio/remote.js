'use strict';
const el = (id) => document.getElementById(id);
let token = '',
  view = null,
  expiry;
function clearReview(text = '') {
  clearTimeout(expiry);
  token = '';
  view = null;
  el('code').value = el('note').value = '';
  for (const id of ['scope', 'title', 'details', 'verdict', 'summary', 'evidence', 'impact'])
    el(id).textContent = '';
  el('pair').hidden = false;
  el('review').hidden = true;
  el('notice').textContent = text;
}
async function request(action, data = {}) {
  el('notice').textContent = '正在核对授权与交付…';
  const res = await fetch('/relay', {
    method: 'POST',
    credentials: 'omit',
    redirect: 'error',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, ...data }),
  });
  const result = await res.json();
  if (!res.ok) throw Error(result.error || '请求未完成，请从主机复核。');
  el('notice').textContent = '';
  return result.data;
}
function render(v) {
  el('scope').textContent = v.project + ' · #' + v.task;
  el('title').textContent = v.title;
  el('details').textContent =
    '负责人 ' +
    v.agent +
    '　·　运行 ' +
    v.run.slice(0, 10) +
    '\n授权至 ' +
    new Date(v.expires * 1000).toLocaleTimeString();
  el('verdict').textContent =
    { block: '检查未通过', review: '待复核', info: '信息交付', pass: '本项通过' }[v.verdict] || v.verdict;
  el('verdict').dataset.state = v.verdict;
  el('summary').textContent = v.result.summary || '';
  el('evidence').textContent = JSON.stringify(v.result.data, null, 2) + '\n\nSHA-256\n' + v.sha256;
  el('impact').textContent = v.affected.length
    ? '退回会同时重排下游 ' + v.affected.map((i) => '#' + i).join('、')
    : '';
  el('pair').hidden = true;
  el('review').hidden = false;
  expiry = setTimeout(() => clearReview('本次授权已到期。'), Math.max(0, v.expires * 1000 - Date.now()));
}
async function act(action) {
  if (action === 'connect') {
    token = el('code').value.trim();
    el('code').value = '';
    if (!token) return clearReview('请输入配对凭据。');
  } else {
    if (!view) return;
    if (action === 'return' && !el('note').value.trim()) {
      el('notice').textContent = '请填写退回意见。';
      return el('note').focus();
    }
    const label = action === 'accept' ? '接收本次交付' : '退回并重排相关工单';
    if (!confirm('确认' + label + '？\n#' + view.task + '　' + view.title)) return;
  }
  document.querySelectorAll('button').forEach((b) => (b.disabled = true));
  try {
    if (action === 'connect') {
      view = await request('review');
      render(view);
    } else {
      const { task, run, agent } = view;
      await request(action, { task, expected: run, agent, reason: el('note').value.trim() });
      clearReview(action === 'accept' ? '已接收本次工单。' : '已退回修改。');
    }
  } catch (e) {
    clearReview(e.message || '请求失败，请在主机复核。');
  } finally {
    document.querySelectorAll('button').forEach((b) => (b.disabled = false));
    el('accept').disabled = view?.verdict === 'block';
  }
}
el('connect').onclick = () => act('connect');
el('back').onclick = () => act('return');
el('accept').onclick = () => act('accept');
el('leave').onclick = () => clearReview();
window.addEventListener('pagehide', () => clearReview());
