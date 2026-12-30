const palette = ['#e97062', '#5988fb', '#b089ff', '#23c3ba', '#d7b05d', '#c886cd', '#67b8e2', '#97ca67'];
export const layerColor = (l, i) => (l === 1 ? palette[0] : l === 2 ? palette[1] : palette[2 + (i % 6)]);
export const layerName = (l) => (l === 1 ? '顶层' : l === 2 ? '底层' : 'L' + l);
const fmt = (x) => Number(x.toFixed(2));
const valid = (p) => Number.isFinite(p.x) && Number.isFinite(p.y);
const empty = () => ({ parts: [], pads: [], tracks: [], vias: [], texts: [], nets: {}, layers: [], keepouts: [] });

export function adapt(raw) {
  const b = empty();
  b.mode = raw.type || 'place';
  b.unit = b.mode === 'page' ? 'grid' : 'mm';
  const add = (net, name) => {
    if (net) (b.nets[net] ??= new Set()).add(name);
  };
  b.nets = Object.create(null);
  const xy = (x, y) => ({ x, y: -y });
  if (b.mode === 'place') {
    const env = raw.envelope;
    b.bounds = [0, 0, env.width_mm, env.height_mm];
    b.keepouts = env.keepouts_mm || [];
    b.name = raw.board;
    b.parts = raw.placement_details.map((p) => {
      const def = raw.components.find((r) => r.ref === p.reference) || {};
      const pins = Object.entries(def.pins || {}).map(([n, a]) => ({ n, net: a.net, label: a.name }));
      pins.forEach((pin) => add(pin.net, p.reference + '.' + pin.n));
      return {
        ...p,
        x: p.x_mm,
        y: p.y_mm,
        w: p.width_mm,
        h: p.height_mm,
        value: def.value,
        part: def.part,
        footprint: def.footprint,
        pins,
      };
    });
    b.layers = [1, 2];
    b.rails = raw.rails;
  } else {
    const geo = raw.geometry || {},
      pins = new Map();
    b.name = raw.title || raw.document;
    for (const [key, net] of Object.entries(raw.pin_map || {})) {
      const ref = key.split('.')[0];
      if (!pins.has(ref)) pins.set(ref, []);
      pins.get(ref).push({ n: key.slice(ref.length + 1), net });
      add(net, key);
    }
    const page = b.mode === 'page';
    b.parts = (raw.parts || [])
      .map((p) => ({
        ...p,
        ...xy(p.x_mm ?? p.x_grid, p.y_mm ?? p.y_grid),
        w: page ? 14 : 1.3,
        h: page ? 10 : 1.3,
        pins: pins.get(p.reference) || [],
        symbolPins: p.pins || [],
      }))
      .filter(valid);
    b.pads = (geo.pads || []).map((p) => ({ ...p, ...xy(p.x_mm, p.y_mm) })).filter(valid);
    b.tracks = (geo.tracks || []).map((t) => ({ ...t, x1: t.x1_mm, y1: -t.y1_mm, x2: t.x2_mm, y2: -t.y2_mm }));
    b.vias = (geo.vias || []).map((v) => ({ ...v, ...xy(v.x_mm, v.y_mm) })).filter(valid);
    if (page) {
      for (const w of geo.wires || []) {
        const lines = Array.isArray(w.line[0]) ? w.line : [w.line];
        for (const line of lines)
          for (let i = 0; i + 3 < line.length; i += 4) {
            b.tracks.push({
              net: w.net,
              x1: line[i],
              y1: -line[i + 1],
              x2: line[i + 2],
              y2: -line[i + 3],
              layer: 1,
            });
          }
      }
      b.texts = [
        ...(geo.flags || []).map((p) => ({ ...p, y: -p.y, text: p.net, color: '#62ddc6' })),
        ...(geo.texts || []).map((p) => ({ ...p, y: -p.y, color: '#d4b478' })),
      ];
    }
    b.layers = [...new Set([1, ...b.tracks.map((t) => t.layer), ...b.pads.map((p) => p.layer)])].sort(
      (a, b) => a - b,
    );
    let x1 = Infinity,
      y1 = Infinity,
      x2 = -Infinity,
      y2 = -Infinity;
    function inc(x, y) {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      x1 = Math.min(x1, x);
      x2 = Math.max(x2, x);
      y1 = Math.min(y1, y);
      y2 = Math.max(y2, y);
    }
    for (const p of [...b.parts, ...b.pads, ...b.vias, ...b.texts]) inc(p.x, p.y);
    for (const t of b.tracks) {
      inc(t.x1, t.y1);
      inc(t.x2, t.y2);
      if (t.net) b.nets[t.net] ??= new Set();
    }
    if (!isFinite(x1)) {
      x1 = y1 = 0;
      x2 = page ? 800 : 42;
      y2 = page ? 550 : 28;
    }
    const m = page ? 25 : 0.9;
    b.bounds = [x1 - m, y1 - m, x2 + m, y2 + m];
    if (page && raw.preview?.png) {
      const r = raw.preview.region;
      b.bounds = [r.minX, -r.maxY, r.maxX, -r.minY];
      b.preview = raw.preview;
    }
    b.source = raw;
  }
  b.layers.forEach((l, i) => {
    for (const t of b.tracks) if (t.layer === l) t.color = layerColor(l, i);
  });
  b.width = b.bounds[2] - b.bounds[0];
  b.height = b.bounds[3] - b.bounds[1];
  return b;
}

export class Board {
  constructor(canvas, events) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.events = events;
    this.zoom = 1;
    this.dx = 0;
    this.dy = 0;
    this.layers = new Set();
    this.opts = { refs: true, lines: true, pads: true, vias: true, grid: true };
    this.ref = '';
    this.net = '';
    this.frame = 0;
    new ResizeObserver(() => this.refresh()).observe(canvas);
    canvas.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        this.enlarge(Math.exp(-e.deltaY * 0.0014), e.offsetX, e.offsetY);
      },
      { passive: false },
    );
    canvas.onpointerdown = (e) => {
      canvas.setPointerCapture(e.pointerId);
      this.drag = { x: e.offsetX, y: e.offsetY, dx: this.dx, dy: this.dy };
    };
    canvas.onpointermove = (e) => {
      if (!this.data || !this.scale) return;
      if (this.drag) {
        this.dx = this.drag.dx + e.offsetX - this.drag.x;
        this.dy = this.drag.dy + e.offsetY - this.drag.y;
        this.refresh();
      }
      const p = this.world(e.offsetX, e.offsetY);
      events.move(p.x, this.data.mode === 'place' ? p.y : -p.y);
      canvas.style.cursor = this.drag ? 'grabbing' : this.partAt(p) ? 'pointer' : 'crosshair';
    };
    canvas.onpointerup = (e) => {
      if (this.drag && this.data && Math.hypot(e.offsetX - this.drag.x, e.offsetY - this.drag.y) < 5) {
        const p = this.world(e.offsetX, e.offsetY),
          part = this.partAt(p);
        if (part) events.select(part.reference);
        else {
          let hit = this.data.pads.find(
            (q) =>
              q.net &&
              this.layers.has(q.layer) &&
              Math.hypot(p.x - q.x, p.y - q.y) < Math.max(0.18, (q.width_mm || 0) / 2),
          );
          if (!hit && this.opts.lines)
            hit = this.data.tracks.find((t) => {
              if (!t.net || !this.layers.has(t.layer)) return false;
              const a = t.x2 - t.x1,
                b = t.y2 - t.y1;
              const f = Math.max(0, Math.min(1, ((p.x - t.x1) * a + (p.y - t.y1) * b) / (a * a + b * b || 1)));
              return Math.hypot(t.x1 + a * f - p.x, t.y1 + b * f - p.y) < 4 / this.scale + (t.width_mm || 0) / 2;
            });
          if (hit) events.net(hit.net);
        }
      }
      this.drag = null;
    };
    canvas.onpointercancel = () => {
      this.drag = null;
    };
    canvas.ondblclick = () => this.fit();
    canvas.onkeydown = (e) => {
      if (e.key === '0' || e.key === 'Home') this.fit();
      if (e.key === '=' || e.key === '+') this.enlarge(1.3);
      if (e.key === '-') this.enlarge(0.77);
    };
  }
  load(data) {
    this.data = data;
    this.layers = new Set(data?.layers || []);
    this.ref = '';
    this.net = '';
    if (data?.preview) {
      const img = new Image();
      img.onload = () => {
        data.image = img;
        if (this.data === data) this.refresh();
      };
      img.onerror = () => {
        data.previewFailed = true;
        if (this.data === data) this.refresh();
      };
      img.src = 'data:image/png;base64,' + data.preview.png;
    }
    this.fit();
  }
  fit() {
    this.dx = 0;
    this.dy = 0;
    this.zoom = 1;
    this.refresh();
  }
  pagePreviewSource() {
    if (this.data?.mode !== 'page') return '';
    if (!this.data.preview) return 'geometry';
    if (!this.opts.lines || !this.opts.refs || !this.layers.has(1)) return 'filtered';
    if (this.data.image) return 'native';
    return this.data.previewFailed ? 'unavailable' : 'loading';
  }
  inspectPixels() {
    if (this.pagePreviewSource() !== 'native' || !this.scale) return;
    this.enlarge(this.data.image.naturalWidth / this.data.width / this.scale);
  }
  enlarge(f, x = this.w / 2, y = this.h / 2) {
    const z = Math.max(0.35, Math.min(45, this.zoom * f));
    this.dx = ((this.dx - x + this.w / 2) * z) / this.zoom + x - this.w / 2;
    this.dy = ((this.dy - y + this.h / 2) * z) / this.zoom + y - this.h / 2;
    this.zoom = z;
    this.refresh();
  }
  focus(ref) {
    const d = this.data,
      p = d?.parts.find((p) => p.reference === ref);
    if (!p) return;
    this.zoom = Math.max(this.zoom, d.mode === 'place' ? 2 : 4);
    const s = this.base * this.zoom;
    this.dx = (d.bounds[0] + d.width / 2 - p.x) * s;
    this.dy = (d.bounds[1] + d.height / 2 - p.y) * s;
    this.refresh();
  }
  world(x, y) {
    return { x: (x - this.tx) / this.scale, y: (y - this.ty) / this.scale };
  }
  partAt(point) {
    let best = null,
      distance = Infinity;
    for (const p of this.data.parts) {
      if (!this.layers.has(p.layer ?? 1)) continue;
      const a = Math.abs(point.x - p.x),
        b = Math.abs(point.y - p.y),
        d = a * a + b * b;
      if (a < Math.max(5 / this.scale, p.w / 2) && b < Math.max(5 / this.scale, p.h / 2) && d < distance) {
        distance = d;
        best = p;
      }
    }
    return best;
  }
  refresh() {
    if (!this.frame)
      this.frame = requestAnimationFrame(() => {
        this.frame = 0;
        this.paint();
      });
  }
  paint() {
    const { canvas, ctx: g, data: b } = this;
    const w = (this.w = canvas.clientWidth),
      h = (this.h = canvas.clientHeight);
    if (!w || !h) return;
    const pixel = Math.min(2, devicePixelRatio || 1);
    canvas.width = Math.round(w * pixel);
    canvas.height = Math.round(h * pixel);
    g.setTransform(pixel, 0, 0, pixel, 0, 0);
    g.fillStyle = '#091117';
    g.fillRect(0, 0, w, h);
    if (!b) return;
    const {
      bounds: [l, t, r, bt],
      width: W,
      height: H,
    } = b;
    const page = b.mode === 'page',
      plan = b.mode === 'place';
    this.base = Math.max(0.001, Math.min((w - 86) / W, (h - 88) / H));
    const s = (this.scale = this.base * this.zoom);
    const left = (this.tx = w / 2 - (l + W / 2) * s + this.dx),
      top = (this.ty = h / 2 - (t + H / 2) * s + this.dy + 3);
    const X = (x) => left + x * s,
      Y = (y) => top + y * s;
    const line = (x, y, u, v, c, k = 1) => {
      g.beginPath();
      g.moveTo(x, y);
      g.lineTo(u, v);
      g.strokeStyle = c;
      g.lineWidth = k;
      g.stroke();
    };
    const rect = (x, y, a, c, rad, fill, stroke, k = 1) => {
      g.beginPath();
      g.roundRect(x, y, a, c, Math.max(0, rad));
      if (fill) {
        g.fillStyle = fill;
        g.fill();
      }
      if (stroke) {
        g.strokeStyle = stroke;
        g.lineWidth = k;
        g.stroke();
      }
    };
    const label = (text, x, y, size, c, align = 'center') => {
      g.font = `500 ${size}px "Cascadia Mono",Consolas,monospace`;
      g.textAlign = align;
      g.textBaseline = 'middle';
      g.fillStyle = c;
      g.fillText(text, x, y);
    };
    const circle = (x, y, rad, fill, stroke, k = 1) => {
      g.beginPath();
      g.arc(x, y, rad, 0, 2 * Math.PI);
      g.fillStyle = fill;
      g.fill();
      if (stroke) {
        g.strokeStyle = stroke;
        g.lineWidth = k;
        g.stroke();
      }
    };
    let grid = page ? 20 : 1;
    while (grid * s < 12) grid *= 2;
    while (grid * s > 28) grid /= 2;
    const step = grid * s;
    if (this.opts.grid) {
      for (let x = left % step; x < w; x += step)
        for (let y = top % step; y < h; y += step) {
          g.fillStyle = '#253741';
          g.fillRect(Math.round(x), Math.round(y), 1.4, 1.4);
        }
    }
    const x = X(l),
      y = Y(t),
      a = W * s,
      c = H * s;
    if (plan) {
      const grad = g.createLinearGradient(x, y, x + a, y + c);
      grad.addColorStop(0, '#104843');
      grad.addColorStop(0.5, '#0f3b3a');
      grad.addColorStop(1, '#123732');
      rect(x, y, a, c, 0.75 * s, grad, '#72d9b5', 1.6);
      const inset = 0.45 * s;
      rect(x + inset, y + inset, a - 2 * inset, c - 2 * inset, 0.42 * s, null, '#548e80', 0.8);
      if (this.opts.grid) {
        g.fillStyle = '#43807877';
        for (let u = x + step; u < x + a - 3; u += step)
          for (let v = y + step; v < y + c - 3; v += step) g.fillRect(u, v, 1, 1);
      }
      // These are board coordinates only. No invented copper, holes or markings.
      for (const [x1, y1, x2, y2] of b.keepouts) {
        rect(X(x1), Y(y1), (x2 - x1) * s, (y2 - y1) * s, 1, '#ff634c30', '#ff826e');
      }
      label(
        b.name.replaceAll('_', ' ').toUpperCase(),
        x + a * 0.068,
        y + c * 0.14,
        Math.min(16, 1.1 * s),
        '#88baa7',
        'left',
      );
      label('TOP   /   PLACEMENT', x + a * 0.068, y + c * 0.21, Math.min(11, 0.85 * s), '#76a79b', 'left');
      label('2L', x + a * 0.93, y + c * 0.86, Math.min(14, 1.2 * s), '#afd2b8', 'right');
      const dim = '#8499ab';
      line(x, y - 16, x + a, y - 16, dim);
      line(x - 16, y, x - 16, y + c, dim);
      for (const u of [x, x + a]) {
        line(u, y - 21, u, y - 5, dim);
        line(u - 3, y - 13, u + 3, y - 19, dim);
      }
      for (const v of [y, y + c]) {
        line(x - 21, v, x - 5, v, dim);
        line(x - 19, v + 3, x - 13, v - 3, dim);
      }
      const size = (m, u, v) => {
        rect(u - 37, v - 9, 74, 18, 2, '#091117');
        label(m.toFixed(2) + ' mm', u, v, 11, '#b5c7d4');
      };
      size(W, x + a / 2, y - 16);
      g.save();
      g.translate(x - 16, y + c / 2);
      g.rotate(-Math.PI / 2);
      size(H, 0, 0);
      g.restore();
      if (this.opts.lines) {
        let n = 0;
        for (const [name, pins] of Object.entries(b.nets)) {
          const color = ['#ff9e75', '#66aee6', '#ffc451', '#5cdad7', '#ee8be5', '#b4b0ff'][n++ % 6];
          const parts = [...new Set([...pins].map((k) => b.parts.find((u) => u.reference === k.split('.')[0])))]
            .filter(Boolean)
            .sort((p, q) => p.x - q.x);
          const highlight = this.net === name;
          g.globalAlpha = this.net ? (highlight ? 1 : 0.1) : 0.75;
          for (let i = 1; i < parts.length; i++) {
            const u = parts[i - 1],
              v = parts[i];
            g.beginPath();
            g.moveTo(X(u.x), Y(u.y));
            g.quadraticCurveTo(
              X((u.x + v.x) / 2),
              Y((u.y + v.y) / 2 + (n % 2 ? 1 : -1) * Math.min(9, Math.abs(v.x - u.x) * 0.45 + n * 0.4)),
              X(v.x),
              Y(v.y),
            );
            g.strokeStyle = color;
            g.lineWidth = highlight ? 2.4 : 1.35;
            g.setLineDash(highlight ? [] : [4, 3]);
            g.stroke();
          }
        }
        g.globalAlpha = 1;
        g.setLineDash([]);
      }
    } else {
      if (!page) rect(x, y, a, c, 6, '#122a2e88');
      if (this.pagePreviewSource() === 'native') {
        rect(x, y, a, c, 2, '#f9f9f6');
        g.drawImage(b.image, x, y, a, c);
        for (const p of b.parts) {
          if (p.reference === this.ref) {
            const u = X(p.x),
              v = Y(p.y);
            rect(u - 7, v - 7, 14, 14, 2, '#21c2a33b', '#049081', 1.6);
          }
        }
        if (this.net)
          for (const wire of b.tracks) {
            if (wire.net === this.net) line(X(wire.x1), Y(wire.y1), X(wire.x2), Y(wire.y2), '#00af92', 3);
          }
        this.metrics(s, grid);
        return;
      }
      const tracks = b.tracks;
      g.lineCap = 'round';
      if (this.opts.lines) {
        const paintTrack = (t, hi) => {
          if (!this.layers.has(t.layer)) return;
          const k = Math.max(page ? 1 : 0.65, (t.width_mm || 0) * s);
          g.globalAlpha = hi
            ? 1
            : this.net
              ? 0.15
              : page
                ? 0.87
                : t.layer === 1
                  ? 0.92
                  : t.layer === 2
                    ? 0.68
                    : 0.5;
          line(X(t.x1), Y(t.y1), X(t.x2), Y(t.y2), hi ? '#69ffe4' : page ? '#75aeef' : t.color, hi ? k + 1.4 : k);
        };
        for (const tr of tracks) if (!this.net || tr.net !== this.net) paintTrack(tr, false);
        if (this.net) for (const tr of tracks) if (tr.net === this.net) paintTrack(tr, true);
      }
      g.globalAlpha = 1;
      if (this.opts.vias)
        for (const p of b.vias) {
          const u = X(p.x),
            v = Y(p.y);
          if (u < -20 || v < -20 || u > w + 20 || v > h + 20) continue;
          g.globalAlpha = this.net && p.net !== this.net ? 0.22 : 1;
          circle(
            u,
            v,
            Math.max(0.65, ((p.diameter_mm || 0.35) * s) / 2),
            p.net === this.net && this.net ? '#36fbd3' : '#bb9975',
          );
          circle(u, v, Math.max(0.32, ((p.hole_mm || 0.2) * s) / 2), '#0b1721');
        }
      if (this.opts.pads)
        for (const p of b.pads) {
          if (!this.layers.has(p.layer) || !p.width_mm || !p.height_mm) continue;
          const u = X(p.x),
            v = Y(p.y);
          if (u < -50 || v < -50 || u > w + 50 || v > h + 50) continue;
          g.globalAlpha = this.net && p.net !== this.net ? 0.25 : p.layer === 2 ? 0.8 : 1;
          const pw = p.width_mm * s,
            ph = p.height_mm * s;
          g.save();
          g.translate(u, v);
          g.rotate((-p.rotation * Math.PI) / 180);
          rect(
            -pw / 2,
            -ph / 2,
            pw,
            ph,
            p.shape === 'RECT' ? 0.15 : Math.min(pw, ph) / 2,
            p.reference === this.ref || (this.net && this.net === p.net)
              ? '#63ffdd'
              : p.layer === 1
                ? '#e9be75'
                : '#8ec2e4',
            '#271f1e',
            0.4,
          );
          g.restore();
        }
      g.globalAlpha = 1;
      if (page && this.opts.refs)
        for (const p of b.texts) {
          const zz = Math.max(8, Math.min(17, s * 7));
          label(String(p.text || '').slice(0, 50), X(p.x), Y(p.y) - zz, zz, p.color, 'left');
        }
    }
    const active = this.ref;
    for (const p of b.parts) {
      if (!this.layers.has(p.layer ?? 1)) continue;
      const u = X(p.x),
        v = Y(p.y),
        pw = p.w * s,
        ph = p.h * s;
      const selected = active === p.reference || (this.net && p.pins.some((q) => q.net === this.net));
      if (u + pw / 2 < -30 || v + ph / 2 < -30 || u - pw / 2 > w + 30 || v - ph / 2 > h + 30) continue;
      if (plan) {
        g.save();
        g.translate(u, v);
        g.rotate((p.rotation * Math.PI) / 180);
        g.shadowColor = '#041612';
        g.shadowOffsetY = 2;
        g.shadowBlur = 3;
        rect(-pw / 2, -ph / 2, pw, ph, 0.1 * s, '#162025', '#abc3ae', 0.9);
        g.shadowBlur = 0;
        g.shadowOffsetY = 0;
        if (this.opts.pads) {
          const conn = p.reference.startsWith('J');
          const count = conn
            ? Math.max(2, Math.min(16, p.pins.length))
            : Math.max(1, Math.ceil(p.pins.length / 2));
          const oro = '#efc77c';
          if (conn) {
            const metal = g.createLinearGradient(-pw / 2, -ph / 2, pw / 3, ph / 2);
            ['#b2c3ce', '#667982', '#adc1c3', '#536773'].forEach((col, i) => metal.addColorStop(i / 3, col));
            rect(-pw * 0.5, -ph * 0.46, pw * 0.87, ph * 0.92, 1, metal, '#d4dcdb');
            rect(-pw * 0.48, -ph * 0.39, pw * 0.065, ph * 0.78, 1, '#1e2932');
            rect(-pw * 0.29, -ph * 0.32, pw * 0.43, ph * 0.64, 1, '#42545788', '#d4dcdb', 0.7);
            for (let j = 0; j < count; j++)
              rect(pw * 0.4, ph * ((j + 0.5) / count - 0.5) * 0.72 - 1, pw * 0.1, 2, 0.3, oro);
          } else {
            const ic = p.reference.startsWith('U');
            for (const side of [-1, 1])
              for (let j = 0; j < count; j++) {
                const top = ph > pw * 1.2 && !ic;
                const f = (j + 0.5) / count - 0.5;
                const m = top ? pw * 0.78 : ic ? pw * 0.15 : pw * 0.24,
                  n = top ? ph * 0.22 : (ph * 0.74) / count;
                rect(
                  (top ? 0 : side * pw * 0.41) - m / 2,
                  (top ? side * ph * 0.39 : ph * f) - n / 2,
                  m,
                  n,
                  0.5,
                  oro,
                );
              }
            if (ic) circle(-pw * 0.19, -ph * 0.32, Math.max(1, 0.075 * s), '#e5e7da');
            else if (p.reference.startsWith('C')) rect(-pw * 0.38, -ph * 0.26, pw * 0.76, ph * 0.52, 1, '#a37c53');
          }
        }
        g.restore();
      } else if (page) {
        rect(u - pw / 2, v - ph / 2, pw, ph, 1, '#203448', '#accbe2');
      }
      if (selected) {
        const ww = Math.max(pw, 14) + 7,
          hh = Math.max(ph, 10) + 7;
        rect(u - ww / 2, v - hh / 2, ww, hh, 2, '#34f8cd10', '#4af2cc', 1.4);
        for (const i of [-1, 1])
          for (const j of [-1, 1]) rect(u + (i * ww) / 2 - 2, v + (j * hh) / 2 - 2, 4, 4, 0.4, '#67efce');
      }
      if (this.opts.refs && (plan || selected || page || s > 28 || p.reference.startsWith('U'))) {
        const size = Math.min(15, Math.max(page ? 8 : 10, (page ? 6 : plan ? 0.8 : 0.34) * s));
        const vy = plan ? v + (p.y < H / 2 || p.reference === 'J1' ? -ph / 2 - 10 : ph / 2 + 10) : v;
        if (!plan || selected)
          rect(
            u - size * 0.34 * p.reference.length - 3,
            vy - size * 0.68,
            size * 0.68 * p.reference.length + 6,
            size * 1.36,
            2,
            selected ? '#12473f' : '#0d2234df',
          );
        label(p.reference, u, vy, size, selected ? '#6ffff0' : '#e5efe3');
      }
    }
    this.metrics(s, grid);
  }
  metrics(s, grid) {
    const unit = 10 ** Math.floor(Math.log10(68 / s));
    this.events.draw({ zoom: Math.round(this.zoom * 100), unit: fmt(unit), len: unit * s, grid: fmt(grid) });
  }
}
