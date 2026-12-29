/** Dependency graph. Every edge is a persisted, version-invalidating engineering handoff. */
export function graph(state, esc, agentName, status) {
  const tasks = state.tasks,
    cols = [],
    levels = new Map(),
    seen = new Map();
  const X = 246,
    Y = 93,
    ww = 202,
    hh = 70;
  for (const t of tasks) {
    const level = t.deps.length ? Math.max(...t.deps.map((i) => levels.get(i))) + 1 : 0;
    levels.set(t.id, level);
    (cols[level] ??= []).push(t);
  }
  const positions = new Map();
  const count = Math.max(1, ...cols.map((col) => col.length));
  cols.forEach((col, index) => {
    col.forEach((t, i) => {
      const span = Math.min(count - col.length, 3);
      const slot = i + (span * (i + 1)) / (col.length + 1);
      positions.set(t.id, { x: 22 + index * X, y: 45 + slot * Y });
    });
  });
  const w = Math.max(400, cols.length * X + 12),
    h = count * Y + 64;
  let links = '',
    nodes = '';
  const headers = cols
    .map(
      (col, i) =>
        `<span class="flowStep" style="left:${i * X + 22}px">${String(i + 1).padStart(2, '0')} · ${i === 0 ? '起始工序' : '交接'} / ${col.length}</span>`,
    )
    .join('');
  for (const t of tasks) {
    const p = positions.get(t.id);
    const ancestors = new Set();
    for (const dep of t.deps) {
      ancestors.add(dep);
      for (const prev of seen.get(dep)) ancestors.add(prev);
      const indirect = t.deps.some((j) => j !== dep && seen.get(j).has(dep));
      const from = positions.get(dep);
      const a = from.x + ww,
        b = from.y + hh / 2,
        c = p.x,
        d = p.y + hh / 2;
      const mid = (c - a) * 0.45;
      links += `<path class="${indirect ? 'indirect' : ''}" data-start="${dep}" data-end="${t.id}" d="M${a} ${b} C${a + mid} ${b} ${c - mid} ${d} ${c} ${d}" />`;
    }
    seen.set(t.id, ancestors);
    nodes += `<button class="node ${t.verdict || t.state}" data-op="task" data-v="${t.id}" style="left:${p.x}px;top:${p.y}px" title="${esc(t.title)}">
      <span><b>#${t.id}</b> ${esc(t.title)}</span><span><small>${esc(agentName(t.agent))}</small>${status(t)}</span></button>`;
  }
  return {
    html: `<div class="flowCanvas" style="width:${w}px;height:${h}px">${headers}
     <svg width="${w}" height="${h}" fill="none" aria-hidden="true">${links}</svg>${nodes}</div>`,
    seen,
  };
}

export function attach(root, model) {
  root.innerHTML = model.html;
  const buttons = root.querySelectorAll('.node'),
    edges = root.querySelectorAll('path');
  function focus(i) {
    const active = (n) => i === n || model.seen.get(i)?.has(n) || model.seen.get(n)?.has(i);
    buttons.forEach((btn) => btn.classList.toggle('faint', !!i && !active(Number(btn.dataset.v))));
    edges.forEach((edge) =>
      edge.classList.toggle(
        'connected',
        !!i && active(Number(edge.dataset.start)) && active(Number(edge.dataset.end)),
      ),
    );
  }
  buttons.forEach((btn) => {
    btn.onmouseenter = btn.onfocus = () => focus(Number(btn.dataset.v));
    btn.onmouseleave = btn.onblur = () => focus(0);
  });
}
