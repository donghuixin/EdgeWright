/** Dependency graph. Every edge is a persisted, version-invalidating engineering handoff. */
export function graph(state, esc, agentName, status) {
  const tasks = state.tasks,
    cols = [],
    levels = new Map(),
    seen = new Map();
  const ww = 236,
    hh = 88,
    X = ww + 46,
    Y = hh + 22;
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
    nodes += `<button class="node ${t.verdict || t.state}" data-op="task" data-v="${t.id}" style="left:${p.x}px;top:${p.y}px;width:${ww}px;height:${hh}px" title="${esc(t.title)}">
      <span class="node-title"><b>#${t.id}</b> ${esc(t.title)}</span><span class="node-meta"><small>${esc(agentName(t.agent))}</small>${status(t)}</span></button>`;
  }
  return {
    html: `<div class="flowCanvas" style="width:${w}px;height:${h}px">${headers}
     <svg width="${w}" height="${h}" fill="none" aria-hidden="true">${links}</svg>${nodes}</div>`,
    seen,
    width: w,
    height: h,
  };
}

function attach(root, model) {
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

const MARGIN = 16;
const MAX_SCALE = 2.5;
const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

export function flowViewport(root, onScale) {
  const views = new Map();
  let view, model, canvas, drag, suppressClick = false;

  function fitScale() {
    const width = Math.max(1, root.clientWidth - 2 * MARGIN);
    const height = Math.max(1, root.clientHeight - 2 * MARGIN);
    return Math.min(1, width / model.width, height / model.height);
  }

  // The camera stores the graph coordinate at the screen center, so switching
  // projects, rerendering jobs, or resizing doesn't discard the user's place.
  function draw() {
    const width = root.clientWidth, height = root.clientHeight;
    if (root.hidden || !canvas?.isConnected || !width || !height) return;
    if (view.fitted) {
      view.scale = fitScale();
      view.x = model.width / 2;
      view.y = model.height / 2;
    }
    const { scale } = view;
    function offset(center, viewport, extent) {
      const size = extent * scale;
      if (size <= viewport - 2 * MARGIN) return (viewport - size) / 2;
      return clamp(viewport / 2 - center * scale, viewport - size - MARGIN, MARGIN);
    }
    const left = offset(view.x, width, model.width);
    const top = offset(view.y, height, model.height);
    view.x = (width / 2 - left) / scale;
    view.y = (height / 2 - top) / scale;
    canvas.style.transform = `translate(${left}px, ${top}px) scale(${scale})`;
    onScale(scale, Math.min(0.1, fitScale()), MAX_SCALE);
  }

  function fit() {
    if (!view) return;
    view.fitted = true;
    draw();
  }

  function zoom(factor, x = root.clientWidth / 2, y = root.clientHeight / 2) {
    if (!view || root.hidden) return;
    const { scale } = view;
    const next = clamp(scale * factor, Math.min(0.1, fitScale()), MAX_SCALE);
    if (scale === next) return;
    // Preserve the graph point under the cursor, up to the canvas edges.
    view.x += (x - root.clientWidth / 2) * (1 / scale - 1 / next);
    view.y += (y - root.clientHeight / 2) * (1 / scale - 1 / next);
    view.scale = next;
    view.fitted = false;
    draw();
  }

  function pan(dx, dy) {
    view.fitted = false;
    view.x -= dx / view.scale;
    view.y -= dy / view.scale;
    draw();
  }

  root.addEventListener('wheel', (event) => {
    if (!view || !event.deltaY) return;
    event.preventDefault();
    const box = root.getBoundingClientRect();
    const unit = [1, 16, root.clientHeight][event.deltaMode] || 1;
    const delta = clamp(event.deltaY * unit, -160, 160);
    zoom(Math.exp(-delta * 0.002), event.clientX - box.left, event.clientY - box.top);
  }, { passive: false });

  root.addEventListener('pointerdown', (event) => {
    if (!view || !event.isPrimary || event.button !== 0) return;
    suppressClick = false;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, active: false };
    if (!event.target.closest('.node')) root.focus({ preventScroll: true });
  });
  root.addEventListener('pointermove', (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (!drag.active && Math.hypot(dx, dy) < 5) return;
    if (!drag.active) {
      drag.active = true;
      suppressClick = true;
      root.setPointerCapture(event.pointerId);
      root.classList.add('dragging');
    }
    pan(dx, dy);
    drag.x = event.clientX;
    drag.y = event.clientY;
  });
  function endDrag(event) {
    if (drag?.id !== event.pointerId) return;
    drag = null;
    root.classList.remove('dragging');
  }
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    root.addEventListener(event, endDrag);
  }
  root.addEventListener('pointerleave', (event) => {
    if (!drag?.active) endDrag(event);
  });
  root.addEventListener('click', (event) => {
    if (!suppressClick || event.detail === 0) return;
    suppressClick = false;
    event.stopPropagation();
    event.preventDefault();
  }, true);

  root.addEventListener('keydown', (event) => {
    if (!view || event.ctrlKey || event.metaKey || event.altKey) return;
    switch (event.key) {
      case '0': fit(); break;
      case '+': case '=': zoom(1.25); break;
      case '-': zoom(0.8); break;
      case 'ArrowUp': pan(0, 48); break;
      case 'ArrowDown': pan(0, -48); break;
      case 'ArrowLeft': pan(48, 0); break;
      case 'ArrowRight': pan(-48, 0); break;
      default: return;
    }
    event.preventDefault();
    event.stopPropagation();
  });
  root.addEventListener('focusin', (event) => {
    if (!view || !event.target.matches('.node:focus-visible')) return;
    const bounds = root.getBoundingClientRect();
    const node = event.target.getBoundingClientRect();
    const dx = node.left < bounds.left ? bounds.left - node.left + MARGIN :
      node.right > bounds.right ? bounds.right - node.right - MARGIN : 0;
    const dy = node.top < bounds.top ? bounds.top - node.top + MARGIN :
      node.bottom > bounds.bottom ? bounds.bottom - node.bottom - MARGIN : 0;
    if (dx || dy) pan(dx, dy);
  });
  new ResizeObserver(draw).observe(root);

  return {
    fit,
    zoom,
    reset: () => { if (view) zoom(1 / view.scale); },
    show(next, project) {
      if (drag && root.hasPointerCapture(drag.id)) root.releasePointerCapture(drag.id);
      drag = null;
      root.classList.remove('dragging');
      model = next;
      if (!views.has(project)) views.set(project, { fitted: true, scale: 1, x: 0, y: 0 });
      view = views.get(project);
      attach(root, model);
      canvas = root.querySelector('.flowCanvas');
      draw();
    },
  };
}
