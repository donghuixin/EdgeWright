// Compact, read-only views of engineering.py outputs. Keep raw inputs out of HTML attributes.
(() => {
  'use strict';
  const ROWS = 24;
  const arr = (v) => (Array.isArray(v) ? v : []);
  const pairs = (obj, limit = ROWS) => {
    const out = [];
    if (obj && typeof obj === 'object') {
      for (const key in obj) {
        if (!Object.hasOwn(obj, key)) continue;
        out.push([key, obj[key]]);
        if (out.length > limit) break;
      }
    }
    return out;
  };
  const clip = (s, max) => (s.length > max ? s.slice(0, max) + '…' : s);
  const scalar = (v) => {
    if (typeof v === 'boolean') return v ? '是' : '否';
    if (Number.isFinite(v)) return String(+v.toPrecision(6));
    if (typeof v === 'string') return v || '—';
    return '—';
  };
  const fmt = (v) => {
    if (Array.isArray(v))
      return (
        v
          .slice(0, 10)
          .map((s) => clip(scalar(s), 36))
          .join(' · ') + (v.length > 10 ? ' …' : '')
      );
    if (v && typeof v === 'object')
      return pairs(v, 5)
        .slice(0, 5)
        .map(([k, s]) => clip(k, 30) + ' ' + clip(scalar(s), 60))
        .join(' · ');
    return scalar(v);
  };
  const esc = (v, max = 180) =>
    clip(fmt(v), max).replace(
      /[&<>"']/g,
      (s) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s],
    );
  const note = (v) => (v ? `<div class="er-note">${esc(v, 480)}</div>` : '');
  const limited = (v, n) => (v.length > n ? note('仅显示前 ' + n + ' 项，完整记录见原始数据。') : '');
  const heads = (...cards) =>
    `<div class="er-heads">${cards
      .filter(([, v]) => v != null)
      .map(
        ([k, v, bad]) =>
          `<div${bad ? ' class="er-bad"' : ''}><small>${esc(k, 44)}</small><strong>${esc(v, 72)}</strong></div>`,
      )
      .join('')}</div>`;
  const flags = (label, rows, bad = false) =>
    arr(rows).length
      ? `<div class="er-flags${bad ? ' er-bad' : ''}"><strong>${esc(label)} · ${rows.length}</strong>
      ${rows
        .slice(0, 6)
        .map((s) => `<div>${esc(s, 240)}</div>`)
        .join('')}${limited(rows, 6)}</div>`
      : '';
  const table = (columns, rows, format, failed = () => false) => {
    const list = arr(rows);
    if (!list.length) return '';
    return `<div class="er-scroll"><table><thead><tr>${columns
      .map((v) => `<th scope="col">${esc(v)}</th>`)
      .join('')}</tr></thead><tbody>${list
      .slice(0, ROWS)
      .map((item, i) => {
        const row = item ?? {};
        return `<tr${failed(row) ? ' class="er-bad"' : ''}>${format(row, i)
          .map((cell) => `<td>${esc(cell)}</td>`)
          .join('')}</tr>`;
      })
      .join('')}</tbody></table></div>${limited(list, ROWS)}`;
  };
  const xy = (x, y) => scalar(x) + ' × ' + scalar(y);
  const size = (p) => xy(p.width_mm, p.height_mm);
  const check = (ok) => (ok === true ? '通过' : ok === false ? '超限' : '待核对');
  const spec = (m) => (m.direction === 'min' ? '≥ ' : m.direction === 'max' ? '≤ ' : '') + scalar(m.limit);
  const col = (label, data, value) => table([label, value], pairs(data), ([name, n]) => [name, n]);
  const num = (v) => Number.isFinite(v) && Math.abs(v) < 1e8;
  const fixed = (v) => (num(v) ? +v.toFixed(3) : 0);
  const plot = (label, height, body) =>
    `<svg class="er-plot" role="img" aria-label="${esc(label)}" viewBox="0 0 520 ${height}">${body}</svg>`;
  const line = (x, y, u, v, css = 'er-axis', width = 1) =>
    `<line class="${css}" x1="${fixed(x)}" y1="${fixed(y)}" x2="${fixed(u)}" y2="${fixed(v)}" stroke-width="${fixed(width)}"/>`;
  const text = (x, y, v, anchor = 'middle') =>
    `<text x="${fixed(x)}" y="${fixed(y)}" text-anchor="${anchor}">${esc(v, 46)}</text>`;
  const rect = (x, y, w, h, css, angle = 0, title = '') =>
    `<rect x="${fixed(x - w / 2)}" y="${fixed(y - h / 2)}" width="${fixed(w)}" height="${fixed(h)}"
      class="${css}" transform="rotate(${fixed(angle)} ${fixed(x)} ${fixed(y)})"><title>${esc(title, 64)}</title></rect>`;

  // Coordinates are in mm. The board planner uses screen Y, footprint pads use Cartesian Y.
  function geometry(d, footprint = false) {
    const box = footprint ? d.courtyard_mm : d.envelope || d;
    const { width_mm: w, height_mm: h } = box || {};
    if (!num(w) || !num(h) || w <= 0 || h <= 0) return '';
    const s = Math.min(422 / w, 192 / h);
    const left = 260 - (s * w) / 2,
      top = 133 - (s * h) / 2;
    const X = (x) => (footprint ? 260 : left) + x * s;
    const Y = (y) => (footprint ? 133 - y * s : top + y * s);
    const parts = arr(footprint ? d.pads : d.placement_details);
    const keepouts = arr(box.keepouts_mm);
    let body = rect(260, 133, w * s, h * s, footprint ? 'er-court' : 'er-pcb');
    body += line(left, top - 9, 520 - left, top - 9) + text(260, top - 15, scalar(w) + ' mm');
    body += `<g transform="translate(${fixed(left - 14)} 133) rotate(-90)">${text(0, 0, scalar(h) + ' mm')}</g>`;
    for (const k of keepouts.slice(0, 48)) {
      if (!Array.isArray(k) || k.length !== 4 || !k.every(num)) continue;
      const [a, b, c, e] = k;
      if (a < c && b < e)
        body += rect(X((a + c) / 2), Y((b + e) / 2), (c - a) * s, (e - b) * s, 'er-forbidden');
    }
    const draw = (p, css) => {
      if (!p || ![p.x_mm, p.y_mm, p.width_mm, p.height_mm].every(num) || p.width_mm <= 0 || p.height_mm <= 0)
        return '';
      const x = X(p.x_mm),
        y = Y(p.y_mm),
        name = p.reference ?? p.number;
      const a = p.width_mm * s,
        b = p.height_mm * s;
      const shape = rect(x, y, a, b, css, p.rotation, name);
      return shape + (name != null && Math.min(a, b) > 13 && Math.max(a, b) > 18 ? text(x, y + 4, name) : '');
    };
    for (const p of parts.slice(0, 160)) body += draw(p, footprint ? 'er-pad' : 'er-part');
    if (footprint) for (const p of arr(d.paste_windows).slice(0, 48)) body += draw(p, 'er-paste');
    return (
      plot(footprint ? '庭院、焊盘与锡膏窗' : '板框与禁布区', 246, body) +
      limited(parts, 160) +
      limited(keepouts, 48) +
      limited(arr(d.paste_windows), 48)
    );
  }

  function route(d) {
    const tracks = arr(d.tracks)
      .slice(0, 240)
      .filter((t) => t && [t.x1_mm, t.x2_mm, t.y1_mm, t.y2_mm].every(num));
    const vias = arr(d.vias)
      .slice(0, 80)
      .filter((v) => v && [v.x_mm, v.y_mm].every(num));
    if (!tracks.length) return '';
    const xs = tracks.flatMap((t) => [t.x1_mm, t.x2_mm]).concat(vias.map((v) => v.x_mm));
    const ys = tracks.flatMap((t) => [t.y1_mm, t.y2_mm]).concat(vias.map((v) => v.y_mm));
    const l = Math.min(...xs),
      r = Math.max(...xs),
      b = Math.min(...ys),
      t = Math.max(...ys);
    const scale = Math.min(476 / Math.max(r - l, 0.01), 132 / Math.max(t - b, 0.01));
    const X = (x) => 260 + (x - (l + r) / 2) * scale,
      Y = (y) => 84 - (y - (t + b) / 2) * scale;
    const colors = new Map();
    let body = '';
    for (const tr of tracks) {
      if (!colors.has(tr.net)) colors.set(tr.net, colors.size % 4);
      const width = num(tr.width_mm) ? Math.max(1, Math.min(10, tr.width_mm * scale)) : 1;
      body += `<g><title>${esc(tr.net, 60)} · L${esc(tr.layer, 8)}</title>${line(
        X(tr.x1_mm),
        Y(tr.y1_mm),
        X(tr.x2_mm),
        Y(tr.y2_mm),
        'er-lane' + colors.get(tr.net),
        width,
      )}</g>`;
    }
    for (const v of vias) {
      const radius = num(v.diameter_mm) ? Math.max(2, Math.min(10, (v.diameter_mm * scale) / 2)) : 3;
      body += `<circle cx="${fixed(X(v.x_mm))}" cy="${fixed(Y(v.y_mm))}" r="${fixed(radius)}"><title>${esc(v.net)}</title></circle>`;
    }
    return plot('走线中心线与过孔位置', 168, body) + limited(arr(d.tracks), 240) + limited(arr(d.vias), 80);
  }

  function waveform(d, ac) {
    const samples = arr(d.waveform);
    // A hard limit avoids silently dropping a spike by decimating a long trace.
    if (samples.length > 2048) return note('波形超过 2048 个采样点，图形省略，请核对原始波形。');
    if (samples.length < 2) return '';
    const xs = samples.map((p) => (ac ? p?.freq_hz : p?.t_us));
    const ys = samples.map((p) => (ac ? p?.gain_db : p?.v_rail));
    if (!ys.every(num) || !xs.every((x) => num(x) && (!ac || x > 0)))
      return note('采样点数据不完整，未绘图。');
    const x = ac ? xs.map(Math.log10) : xs;
    const l = Math.min(...x),
      r = Math.max(...x);
    const low = Math.min(...ys),
      high = Math.max(...ys);
    if (l === r) return '';
    const X = (v) => 78 + (412 * (v - l)) / (r - l);
    const Y = (v) => (low === high ? 81 : 24 + (114 * (high - v)) / (high - low));
    const points = ys.map((v, i) => [fixed(X(x[i])), fixed(Y(v))].join(',')).join(' ');
    const unit = ac ? 'Hz · 对数' : 'μs';
    let body = text(12, 17, ac ? '增益 dB' : '电压 V', 'start');
    for (const v of new Set([high, low])) body += line(78, Y(v), 490, Y(v)) + text(71, Y(v) + 4, v, 'end');
    body +=
      text(78, 161, Math.min(...xs), 'start') + text(284, 161, unit) + text(490, 161, Math.max(...xs), 'end');
    body += `<polyline points="${points}" class="er-lane0" stroke-width="2" fill="none"/>`;
    return plot(ac ? '频率响应' : '负载阶跃响应', 176, body);
  }

  function details(action, d) {
    const n = (v) => arr(v).length;
    const failures = (label, list) => [label, n(list), n(list) > 0];
    const warnings = flags('提醒', d.warnings);
    switch (action) {
      case 'charter':
        return (
          heads(['目标', d.focus], ['复杂度', d.complexity], ['工程师', arr(d.groups).length]) +
          note(d.wish) + flags('判断依据', d.reasons) +
          table(['工程师', '工作安排', '职责'], d.groups, (g) => [g.title, g.reason, g.roles]) +
          flags('待补资料', d.gaps, true)
        );
      case 'select_parts': {
        const verdict = { shortlist: '入围复核', pending: '待补证据', excluded: '排除' };
        const supply = { available: '有供货依据', unknown: '未确认', insufficient: '供货不符' };
        return heads(['位号', d.reference], ['候选', arr(d.candidates).length], ['入围', arr(d.shortlist).length]) +
          note('以导入的工况和供应快照为准。入围后仍需复核手册、引脚和封装。') +
          table(['型号', '厂商', '选型', '供应', '依据'], d.candidates,
            (r) => [r.mpn, r.manufacturer, verdict[r.verdict] || '待核实', supply[r.supply] || '未确认', r.reasons],
            (r) => r.verdict === 'excluded') +
          arr(d.candidates).slice(0, 6).map((r) => note(r.mpn) +
            table(['约束', '要求', '候选值', '裕量', '预留', '判定', '来源'], r.checks,
              (c) => [c.label || c.field, [c.op, c.limit, c.unit], c.value, c.margin, c.reserve,
                ({ match: '满足', fail: '不符', unknown: '待核实' })[c.status] || c.status, c.source],
              (c) => c.status === 'fail')).join('');
      }
      case 'requirements':
        return (
          note(d.wish) +
          heads(['提取量值', d.mentions], ['待确认', n(d.questions)]) +
          flags('待确认问题', d.questions)
        );
      case 'envelope':
      case 'place': {
        const e = d.envelope || d;
        return (
          heads(['板框 mm', size(e)], ['禁布区', n(e.keepouts_mm)], ['器件', d.fit?.count]) +
          flags('几何问题', d.fit?.issues, true) +
          flags('碰撞', d.collisions, true) +
          geometry(d) +
          note(action === 'place' ? d.fit?.scope : n(e.keepouts_mm) ? '红色为禁布区，坐标单位 mm。' : '') +
          table(['禁布区', 'X 起点', 'Y 起点', 'X 终点', 'Y 终点'], e.keepouts_mm, (k, i) => [
            i + 1,
            k[0],
            k[1],
            k[2],
            k[3],
          ]) +
          table(['位号', 'X mm', 'Y mm', '宽 × 高 mm', '旋转 °'], d.placement_details, (p) => [
            p.reference,
            p.x_mm,
            p.y_mm,
            size(p),
            p.rotation,
          ])
        );
      }
      case 'fit':
        return (
          heads(['复核位号', d.count], failures('干涉或遗漏', d.issues)) +
          flags('检查问题', d.issues, true) +
          note(d.scope)
        );
      case 'blueprint':
      case 'interfaces':
        return (
          heads(['器件', d.component_count], ['网络', d.net_count], ['休眠漏电 μA', d.sleep_leakage_ua]) +
          flags('错误', d.errors, true) +
          warnings +
          table(['漏电路径', '器件', '电流 μA'], d.leakage_paths, (p) => [p.path, p.refs, p.current_ua]) +
          table(['网络', '端点数', '引脚'], pairs(d.connections), ([net, pins]) => [net, n(pins), pins])
        );
      case 'budget':
        return (
          heads(['修订', d.revision], failures('超限', d.failed), ['未评估', n(d.unassessed)]) +
          table(
            ['预算项', '基线', '当前', '约束', '余量', '判定'],
            pairs(d.checks),
            ([id, m]) => [
              scalar(id) + ' · ' + scalar(m?.unit),
              m?.previous?.value,
              m?.value,
              spec(m || {}),
              m?.margin,
              check(m?.passed),
            ],
            ([, m]) => m?.passed === false,
          ) +
          flags('未评估', d.unassessed) +
          flags('已删除', d.removed) +
          warnings +
          flags('复测建议', d.retest)
        );
      case 'link':
        return (
          heads(['链路余量 dB', d.value], ['门限 dB', spec(d)], ['高于门限 dB', d.margin]) +
          table(
            ['版本', '链路 dB', '余量差额 dB', '判定'],
            [d.previous, d].filter(Boolean),
            (m) => [m === d ? '当前' : '基线', m.value, m.margin, check(m.passed)],
            (m) => m.passed === false,
          )
        );
      case 'pinout':
        return (
          heads(['器件', d.part_name], ['引脚数', d.pin_count], ['裸露焊盘', d.has_exposed_pad]) +
          flags('不匹配项', d.discrepancies, true) +
          table(['脚号', '引脚名', '标准名称', '电气类型'], d.verified_pins, (p) => [
            p.number,
            p.name,
            p.canonical_name,
            p.type,
          ])
        );
      case 'footprint':
        return (
          heads(['封装', d.name], ['最小间距 mm', d.min_pad_gap_mm], ['锡膏窗', n(d.paste_windows)]) +
          geometry(d, true) +
          note('虚线为庭院边界，金色为焊盘，青色为锡膏窗。') +
          table(['焊盘', 'X mm', 'Y mm', '宽 × 高 mm'], d.pads, (p) => [p.number, p.x_mm, p.y_mm, size(p)])
        );
      case 'derating':
        return (
          heads(['偏压容量保持率', d.dc_retention_factor], ['缺失边界', n(d.missing_bounds)]) +
          note(d.summary) +
          flags('未给出边界', d.missing_bounds) +
          table(
            ['校核项', '最坏值', '限值', '余量', '判定'],
            d.checks,
            (m) => [
              m.metric === 'voltage_derating_80pct_v'
                ? '电压 V'
                : m.metric === 'effective_capacitance_min_uf'
                  ? '有效容量 μF'
                  : m.metric,
              m.worst,
              m.limit,
              m.margin,
              check(m.passed),
            ],
            (m) => m.passed === false,
          )
        );
      case 'filter':
      case 'transient': {
        const m = d.metrics || {};
        return (
          (action === 'filter'
            ? heads(['−3 dB 频率 Hz', m.f_3db_hz], ['等效噪声带宽 Hz', m.enbw_hz])
            : heads(['压降 mV', m.droop_mv], ['最低轨电压 V', m.v_min_v])) +
          waveform(d, action === 'filter') +
          table(
            ['校核项', '计算值', '限值', '判定'],
            d.checks,
            (p) => [p.metric, p.value, p.limit, check(p.passed)],
            (p) => p.passed === false,
          ) +
          note(d.engine) + note(d.note)
        );
      }
      case 'alignment':
        return (
          heads(
            ['公差 mm', d.tolerance_mm],
            ['锚点最大残差 mm', d.max_anchor_residual_mm],
            failures('超差部件', d.exceeded),
          ) +
          table(
            ['部件', 'ΔX mm', 'ΔY mm', 'ΔZ mm', '残差 mm', '判定'],
            pairs(d.parts),
            ([k, v]) => [
              k,
              v?.dx_mm,
              v?.dy_mm,
              v?.dz_mm,
              v?.residual_mm,
              num(v?.residual_mm) && num(d.tolerance_mm)
                ? v.residual_mm > d.tolerance_mm
                  ? '超差'
                  : v.role === 'anchor'
                    ? '锚点'
                    : '通过'
                : '待核对',
            ],
            ([, v]) => v?.residual_mm > d.tolerance_mm,
          )
        );
      case 'mating':
        return heads(failures('接口映射错误', d.errors)) + flags('接点与预期网络不符', d.errors, true);
      case 'corridor':
        return (
          flags('通道超容量', d.over_capacity, true) +
          flags('过孔超预算', d.via_over_budget, true) +
          table(
            ['通道', '宽度 mm', '需要线数', '最多线数', '空余线数'],
            d.corridors,
            (p) => [p.name, p.width_mm, p.required_lanes, p.max_uniform_lanes, p.spare_lanes],
            (p) => p.passed === false,
          ) +
          table(
            ['线组', '走线层', '过孔数 / 预算', '换脚建议'],
            d.groups,
            (p) => [
              p.name,
              p.layer,
              scalar(p.evaluated_vias) + ' / ' + scalar(p.via_budget),
              p.pin_swap_recommendation,
            ],
            (p) => p.over_via_budget,
          )
        );
      case 'route':
        return (
          heads(['叠层', d.stackup], ['单端 Ω', d.impedance?.z0_ohm], ['差分 Ω', d.impedance?.zdiff_ohm]) +
          route(d) +
          flags('净距冲突', d.clearance_violations, true) +
          note('走线中心线与过孔位置。补偿长度为规划值，待实际布线与 DRC 复核。') +
          table(
            ['网络', '原长 mm', '规划补偿 mm', '目标 mm', '目标延时 ps'],
            pairs(d.lane_lengths_mm),
            ([net, len]) => {
              const t = d.serpentine_tuning?.[net];
              return [net, len, t?.added_mm, t?.target_length_mm, t?.tuned_delay_ps];
            },
          )
        );
      case 'pinmux':
        return (
          heads(
            ['芯片', d.mcu],
            ['交叉数变化', scalar(d.baseline_crossings) + ' → ' + scalar(d.optimized_crossings)],
            ['信号', d.signal_count],
          ) +
          table(['信号', '功能', '原引脚', '建议引脚', '脚号'], d.assignments, (p) => [
            p.signal,
            p.function,
            p.old_pin,
            p.new_pin,
            p.pin_no,
          ])
        );
      case 'firmware':
        return (
          heads(['板卡', d.board_id], ['芯片', d.mcu], ['信号', d.signal_count]) +
          table(['生成文件', '源码预览'], pairs(d.files), ([k, v]) => [k, v]) +
          note('源码仅展示开头片段，仍需编译与上板测试。')
        );
      case 'bom':
        return (
          heads(
            ['贴装件', d.populated_components],
            ['物料种类', d.unique_parts],
            ['预估上料费 ¥', d.estimated_feeder_fee_cny],
          ) +
          flags('位号对账阻断', d.reconciliation?.blockers, true) +
          flags('请核实装配方式', d.reconciliation?.pending) +
          table(['位号', '原旋转 °', '校准 °', '说明'], d.cpl_adjustments, (p) => [
            p.reference,
            p.original_rotation,
            p.calibrated_rotation,
            p.reason,
          ]) +
          table(['料号', '规格', '封装', '数量', '位号', '类别'], d.line_items, (p) => [
            p.lcsc,
            p.value,
            p.footprint,
            p.qty,
            p.references,
            p.tier === 'basic' ? '基础' : p.tier === 'extended' ? '扩展' : p.tier,
          ]) +
          flags('合并建议', d.consolidation_hints)
        );
      case 'dfm': {
        const r = d.tier_rules || {};
        return (
          heads(['层数', d.layers], failures('阻断', d.blockers), ['附加费项', n(d.surcharges)]) +
          flags('制板阻断', d.blockers, true) +
          flags('附加费', d.surcharges) +
          flags('提示', d.advisories) +
          table(
            ['制造能力', '常规 mm', '极限 mm'],
            [
              ['线宽', r.min_trace_std_mm, r.min_trace_lim_mm],
              ['线距', r.min_space_std_mm, r.min_space_lim_mm],
              ['孔径', r.min_via_hole_std_mm, r.min_via_hole_lim_mm],
            ],
            (v) => v,
          ) +
          note(d.note)
        );
      }
      case 'testplan':
      case 'audit':
        return (
          heads(['受检工单', n(d.rows)], failures('未通过', d.blocked), ['待复核', n(d.unverified)]) +
          note(d.laboratory) +
          table(
            ['工单', '结论', '交付摘要', '复核方法'],
            d.rows,
            (p) => [
              '#' + scalar(p.task) + ' ' + scalar(p.item),
              { pass: '通过', block: '未通过', review: '复核', info: '信息' }[p.status] || p.status,
              p.result,
              p.verify,
            ],
            (p) => p.status === 'block',
          )
        );
      case 'shotlist':
      case 'timeline': {
        const edit = action === 'timeline',
          clips = arr(edit ? d.clips : d.shots);
        const duration =
          clips.length <= 1000 && clips.every((p) => num(p?.seconds) && p.seconds >= 0)
            ? clips.reduce((a, p) => a + p.seconds, 0)
            : null;
        return (
          heads(['镜头数', clips.length], ['片段合计 s', duration], ['帧率 fps', d.fps]) +
          table([edit ? '帧区间 [起, 止)' : '镜号', '镜头', '时长 s', '工程依据'], clips, (p, i) => [
            edit ? '[' + scalar(p.start) + ', ' + scalar(p.end_exclusive) + ')' : i + 1,
            p.scene,
            p.seconds,
            p.label,
          ]) +
          note('镜头计划，尚未录制或合成。')
        );
      }
      case 'pcb_review':
      case 'page_review':
        return (
          heads(
            ['文档', d.document],
            ['飞线', d.summary?.ratline_count],
            ['引脚数', d.pin_count],
            ['锁定器件', n(d.locked)],
          ) +
          flags('位号重复或缺失', d.duplicate_or_missing, true) +
          note(d.scope) +
          (action === 'pcb_review'
            ? col('网络', d.straight_mm_by_net, '直线段合计 mm')
            : col('网络', d.wire_nets, '导线组数'))
        );
      default:
        return '';
    }
  }

  window.ewReport = (action, data) => {
    if (!data || typeof data !== 'object' || Array.isArray(data)) return '';
    const body = details(action, data);
    return body ? `<section class="ew-report">${body}</section>` : '';
  };
})();
