import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type TabId = "overview" | "budgets" | "layout" | "verify";

let activeTab: TabId = "overview";
let currentData: Record<string, any> = {};
let serverToolsEnabled = false;

const app = new App({ name: "EdgeWright Studio", version: "0.2.0" }, {});

function esc(val: unknown): string {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function badge(status: string): string {
  const s = String(status || "").toLowerCase();
  const cls =
    s === "pass" || s === "valid" || s === "committed" || s === "true"
      ? "badge-ok"
      : s === "fail" || s === "false"
        ? "badge-err"
        : "badge-warn";
  return `<span class="badge ${cls}">${esc(status.toUpperCase())}</span>`;
}

function renderWaveformSvg(points: Array<Record<string, number>>): string {
  if (!Array.isArray(points) || points.length < 2) return "";
  const xKey = "freq_hz" in points[0] ? "freq_hz" : "t_us";
  const yKey =
    "gain_db" in points[0]
      ? "gain_db"
      : "v_rail" in points[0]
        ? "v_rail"
        : "i_inrush_a";
  const xs = points.map((p) =>
    xKey === "freq_hz" ? Math.log10(Math.max(1e-3, Number(p[xKey] || 1))) : Number(p[xKey] || 0)
  );
  const ys = points.map((p) => Number(p[yKey] || 0));
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs) || minX + 1;
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys) === minY ? minY + 1 : Math.max(...ys);

  const W = 460;
  const H = 140;
  const pad = 22;
  const coords = xs
    .map((x, i) => {
      const px = pad + ((x - minX) / (maxX - minX || 1)) * (W - 2 * pad);
      const py = H - pad - ((ys[i] - minY) / (maxY - minY || 1)) * (H - 2 * pad);
      return `${px.toFixed(1)},${py.toFixed(1)}`;
    })
    .join(" ");

  return `
    <div class="svg-wrap">
      <div class="svg-caption">${esc(xKey === "freq_hz" ? "log10(f [Hz])" : "t [µs]")} vs ${esc(yKey)} (${minY.toFixed(3)} .. ${maxY.toFixed(3)})</div>
      <svg viewBox="0 0 ${W} ${H}" class="chart-svg">
        <rect x="${pad}" y="${pad}" width="${W - 2 * pad}" height="${H - 2 * pad}" fill="none" stroke="currentColor" stroke-opacity="0.18"/>
        <polyline fill="none" stroke="#14b8a6" stroke-width="2.2" points="${coords}"/>
      </svg>
    </div>
  `;
}

function renderPlacementSvg(plan: Record<string, any> | undefined): string {
  if (!plan || !Array.isArray(plan.placement_details)) return "";
  const bw = Number(plan.board_width_mm || 40);
  const bh = Number(plan.board_height_mm || 30);
  const scale = Math.min(420 / bw, 220 / bh);
  const sw = bw * scale + 24;
  const sh = bh * scale + 24;

  const rects = plan.placement_details
    .map((p: Record<string, any>) => {
      const w = Number(p.width_mm || 2) * scale;
      const h = Number(p.height_mm || 2) * scale;
      const x = 12 + Number(p.x_mm) * scale - w / 2;
      const y = 12 + (bh - Number(p.y_mm)) * scale - h / 2;
      const role = String(p.role || "");
      const color =
        role === "edge_connector"
          ? "#f59e0b"
          : role === "master_ic"
            ? "#14b8a6"
            : "#60a5fa";
      return `
        <g>
          <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}"
                fill="${color}" fill-opacity="0.22" stroke="${color}" stroke-width="1.4" rx="2"/>
          <text x="${(x + w / 2).toFixed(1)}" y="${(y + h / 2 + 3).toFixed(1)}" text-anchor="middle" font-size="9" fill="currentColor">${esc(p.reference)}</text>
        </g>`;
    })
    .join("");

  return `
    <div class="svg-wrap">
      <div class="svg-caption">板框 ${bw} × ${bh} mm（橙: 板边接口 / 青: 核心芯片 / 蓝: 外围成簇）</div>
      <svg viewBox="0 0 ${sw.toFixed(0)} ${sh.toFixed(0)}" class="chart-svg">
        <rect x="12" y="12" width="${(bw * scale).toFixed(1)}" height="${(bh * scale).toFixed(1)}"
              fill="none" stroke="currentColor" stroke-opacity="0.45" stroke-dasharray="4 2" rx="4"/>
        ${rects}
      </svg>
    </div>
  `;
}

function renderOverviewTab(): string {
  const cfg = currentData.config || { enabled_modules: [], review_only: false, locked_refs: [], pcb_layers: 2 };
  const avail = currentData.available_modules || {};
  const enabledSet = new Set<string>(cfg.enabled_modules || []);
  const ledger = currentData.ledger || { valid: true, count: 0, recent: [] };
  const snap = currentData.snapshot;

  const moduleCards = Object.entries(avail)
    .map(([id, meta]: [string, any]) => {
      const on = enabledSet.has(id);
      return `
        <div class="mod-row">
          <div>
            <div class="mod-title"><code>${esc(id)}</code> · ${esc(meta.title)}</div>
            <div class="mod-desc">${esc(meta.description)}</div>
          </div>
          ${
            serverToolsEnabled
              ? `<button class="btn ${on ? "btn-active" : ""}" data-toggle-mod="${esc(id)}" data-currently-on="${on ? "1" : "0"}">${on ? "已启用" : "启用"}</button>`
              : badge(on ? "enabled" : "off")
          }
        </div>
      `;
    })
    .join("");

  const snapBlock = snap
    ? `<div class="kv-grid">
         <div><span>活动文档</span><strong>${esc(snap.project)}/${esc(snap.document)} (${esc(snap.type)})</strong></div>
         <div><span>基线指纹</span><code>${esc(snap.snapshot_hash)}</code></div>
         <div><span>器件数量</span><strong>${esc(snap.component_count)}</strong></div>
         <div><span>编辑器锁定件</span><strong>${esc((snap.locked_in_editor || []).join(", ") || "无")}</strong></div>
       </div>`
    : `<div class="muted">尚未采集嘉立创快照。打开目标原理图页或 PCB 后可点击下方按钮采集。</div>`;

  const actionsBar = serverToolsEnabled
    ? `<div class="action-bar">
         <button class="btn" id="btn-snap">采集嘉立创快照</button>
         <button class="btn" id="btn-review-lock">${cfg.review_only ? "解除只读复核锁" : "开启只读复核锁"}</button>
         <button class="btn btn-warn" id="btn-undo">回退上一笔 PCB 事务</button>
       </div>`
    : "";

  return `
    <section class="card">
      <div class="card-head">
        <h3>按需功能模块</h3>
        <span>${cfg.pcb_layers || 2} 层板 · 复核锁 ${cfg.review_only ? "开启" : "关闭"}</span>
      </div>
      ${moduleCards || '<div class="muted">加载中...</div>'}
      ${actionsBar}
    </section>

    <section class="card">
      <div class="card-head">
        <h3>嘉立创 EDA 快照与锁定基准</h3>
        <span>${currentData.lceda_executable ? "本地客户端已就绪" : "离线模式"}</span>
      </div>
      ${snapBlock}
      <div class="muted" style="margin-top:8px">配置锁定位号: ${esc((cfg.locked_refs || []).join(", ") || "无")}</div>
    </section>

    <section class="card">
      <div class="card-head">
        <h3>操作台账 (SHA-256 哈希链)</h3>
        ${badge(ledger.valid ? "valid" : "corrupt")}
      </div>
      <div class="muted">累计记录 ${esc(ledger.count)} 条</div>
      ${
        Array.isArray(ledger.recent) && ledger.recent.length
          ? `<table class="tbl">
               <thead><tr><th>#</th><th>动作</th><th>目标</th><th>状态</th></tr></thead>
               <tbody>
                 ${ledger.recent
                   .map(
                     (r: any) =>
                       `<tr><td>${esc(r.seq)}</td><td><code>${esc(r.action)}</code></td><td>${esc(r.target)}</td><td>${badge(r.status)}</td></tr>`
                   )
                   .join("")}
               </tbody>
             </table>`
          : ""
      }
    </section>
  `;
}

function renderBudgetsTab(): string {
  const rep = currentData.budget_report;
  const bp = currentData.blueprint_report;
  let html = "";

  if (bp) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>电路蓝图静态检查 · ${esc(bp.name)}</h3>
          ${badge(bp.status)}
        </div>
        <div class="muted">${esc(bp.component_count)} 器件 · ${esc(bp.net_count)} 网络 · 睡眠常开电阻漏流 ${esc(bp.sleep_leakage_ua)} µA</div>
        ${
          bp.errors?.length
            ? `<ul class="list-err">${bp.errors.map((e: string) => `<li>${esc(e)}</li>`).join("")}</ul>`
            : `<div class="ok-note">未检出电压越界、漏接上拉、悬空控制脚或配针冲突。</div>`
        }
      </section>
    `;
  }

  if (rep && rep.checks) {
    const rows = Object.entries(rep.checks)
      .map(([name, c]: [string, any]) => {
        const dir = c.direction === "max" ? "<=" : ">=";
        return `<tr>
          <td><code>${esc(name)}</code></td>
          <td>${Number(c.value).toFixed(3)} ${esc(c.unit)}</td>
          <td>${dir} ${Number(c.limit).toFixed(3)}</td>
          <td>${Number(c.margin >= 0 ? "+" : "")}${Number(c.margin).toFixed(3)}</td>
          <td>${badge(c.change || (c.passed ? "pass" : "fail"))}</td>
        </tr>`;
      })
      .join("");
    html += `
      <section class="card">
        <div class="card-head">
          <h3>整机跨域预算 · ${esc(rep.baseline ? `${rep.baseline} → ${rep.revision}` : rep.revision)}</h3>
          ${badge(rep.status)}
        </div>
        <table class="tbl">
          <thead><tr><th>检查项</th><th>当前值</th><th>门限</th><th>余量</th><th>判定</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
        ${
          rep.retest?.length
            ? `<div class="muted" style="margin-top:8px"><strong>建议复测:</strong> ${esc(rep.retest.join("；"))}</div>`
            : ""
        }
      </section>
    `;
  }

  if (!html) {
    html = `<section class="card"><div class="muted">运行 <code>ew_budget_review</code> 或 <code>ew_blueprint_check</code> 后在此展示跨域余量与蓝图检查明细。</div></section>`;
  }
  return html;
}

function renderLayoutTab(): string {
  const plan = currentData.layout_plan;
  const pm = currentData.pinmux_report;
  const smt = currentData.smt_report;
  let html = "";

  if (plan) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>2 层板成簇排布预览 · ${esc(plan.name)}</h3>
          ${badge(plan.collisions?.length ? "fail" : "pass")}
        </div>
        ${renderPlacementSvg(plan)}
      </section>
    `;
  }

  if (pm) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>MCU 引脚协同求解 · ${esc(pm.mcu)}</h3>
          ${badge("pass")}
        </div>
        <div class="muted">飞线交叉由 <strong>${esc(pm.baseline_crossings)}</strong> 降至 <strong>${esc(pm.optimized_crossings)}</strong>（减少 ${esc(pm.crossings_reduced)} 处）</div>
        <table class="tbl">
          <thead><tr><th>信号</th><th>功能</th><th>原引脚</th><th>新引脚</th><th>外设方位</th></tr></thead>
          <tbody>
            ${(pm.assignments || [])
              .map(
                (a: any) =>
                  `<tr><td>${esc(a.signal)}</td><td><code>${esc(a.function)}</code></td><td>${esc(a.old_pin)}</td><td><strong>${esc(a.new_pin)}</strong></td><td>${esc(a.target_angle_deg)}°</td></tr>`
              )
              .join("")}
          </tbody>
        </table>
      </section>
    `;
  }

  if (smt) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>SMT 用料档位与贴片角度复核</h3>
          <span>扩展库换料费预估 ¥${esc(smt.estimated_feeder_fee_cny)}</span>
        </div>
        <div class="muted">基础库 ${esc(smt.basic_count)} 种 · 扩展库 ${esc(smt.extended_count)} 种 · CPL 角度校准项 ${esc((smt.cpl_adjustments || []).length)} 个</div>
        ${
          smt.consolidation_hints?.length
            ? `<ul class="list-warn">${smt.consolidation_hints.map((h: string) => `<li>${esc(h)}</li>`).join("")}</ul>`
            : ""
        }
      </section>
    `;
  }

  if (!html) {
    html = `<section class="card"><div class="muted">运行 <code>ew_layout_2layer_plan</code>、<code>ew_pinmux_solve</code> 或 <code>ew_smt_bom_cpl_check</code> 后在此显示排布、引脚交换与贴片复核结果。</div></section>`;
  }
  return html;
}

function renderVerifyTab(): string {
  const iv = currentData.interval_report;
  const sp = currentData.spice_report;
  const cr = currentData.corridor_report;
  const dfm = currentData.dfm_report;
  let html = "";

  if (iv) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>容差区间最坏角 · ${esc(iv.kind)}</h3>
          ${badge(iv.verdict)}
        </div>
        <div>${esc(iv.summary)}</div>
        ${
          iv.missing_bounds?.length
            ? `<ul class="list-warn">${iv.missing_bounds.map((m: string) => `<li>待补边界: ${esc(m)}</li>`).join("")}</ul>`
            : ""
        }
      </section>
    `;
  }

  if (sp) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>动态频响/瞬态复核 · ${esc(sp.template)}</h3>
          ${badge(sp.status)}
        </div>
        <div class="muted">求解器: ${esc(sp.engine)} · ${esc(sp.summary)}</div>
        ${renderWaveformSvg(sp.waveform || [])}
      </section>
    `;
  }

  if (cr) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>窄通道截面车道与过孔预算</h3>
          ${badge(cr.passed ? "pass" : "fail")}
        </div>
        ${(cr.corridors || [])
          .map(
            (c: any) =>
              `<div class="muted" style="margin-bottom:6px"><strong>${esc(c.name)}</strong>: 容量 ${esc(c.max_uniform_lanes)} 线 / 需求 ${esc(c.required_lanes)} 线 — 顺序 [${esc((c.ordered_lane_table || []).join(" → "))}]</div>`
          )
          .join("")}
      </section>
    `;
  }

  if (dfm) {
    html += `
      <section class="card">
        <div class="card-head">
          <h3>${esc(dfm.layers)} 层制造工艺与回流面预检</h3>
          ${badge(dfm.status)}
        </div>
        ${dfm.blockers?.length ? `<ul class="list-err">${dfm.blockers.map((b: string) => `<li>[阻断] ${esc(b)}</li>`).join("")}</ul>` : ""}
        ${dfm.surcharges?.length ? `<ul class="list-warn">${dfm.surcharges.map((s: string) => `<li>[加价] ${esc(s)}</li>`).join("")}</ul>` : ""}
        ${dfm.advisories?.length ? `<ul class="list-note">${dfm.advisories.map((a: string) => `<li>[建议] ${esc(a)}</li>`).join("")}</ul>` : ""}
        <div class="muted">${esc(dfm.note)}</div>
      </section>
    `;
  }

  if (!html) {
    html = `<section class="card"><div class="muted">运行区间核算、SPICE 仿真、车道规划或制造预检后在此展示波形曲线与待办清单。</div></section>`;
  }
  return html;
}

function autoPickTab(data: Record<string, any>): void {
  const v = String(data.view || "");
  if (v === "budgets" || v === "blueprint") activeTab = "budgets";
  else if (v === "layout" || v === "pinmux" || v === "smt") activeTab = "layout";
  else if (v === "simulation" || v === "corridor" || v === "dfm") activeTab = "verify";
}

function render(): void {
  const root = document.getElementById("app");
  if (!root) return;

  const tabs: Array<[TabId, string]> = [
    ["overview", "模块与台账"],
    ["budgets", "预算与蓝图"],
    ["layout", "布局与引脚"],
    ["verify", "仿真与工艺"],
  ];

  const tabHtml = tabs
    .map(
      ([id, label]) =>
        `<button class="tab-btn ${activeTab === id ? "active" : ""}" data-tab="${id}">${esc(label)}</button>`
    )
    .join("");

  const bodyHtml =
    activeTab === "overview"
      ? renderOverviewTab()
      : activeTab === "budgets"
        ? renderBudgetsTab()
        : activeTab === "layout"
          ? renderLayoutTab()
          : renderVerifyTab();

  root.innerHTML = `
    <header class="top-bar">
      <div class="brand">
        <span class="dot"></span>
        <strong>EdgeWright · 开物</strong>
      </div>
      <nav class="tabs">${tabHtml}</nav>
    </header>
    <main class="content">${bodyHtml}</main>
  `;

  root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
    btn.onclick = () => {
      activeTab = (btn.dataset.tab as TabId) || "overview";
      render();
    };
  });

  root.querySelectorAll<HTMLButtonElement>("[data-toggle-mod]").forEach((btn) => {
    btn.onclick = async () => {
      const mod = btn.dataset.toggleMod!;
      const isOn = btn.dataset.currentlyOn === "1";
      btn.disabled = true;
      try {
        const res = await app.callServerTool({
          name: "ew_modules",
          arguments: {
            workdir: currentData.workdir || ".",
            enable: isOn ? undefined : [mod],
            disable: isOn ? [mod] : undefined,
          },
        });
        if (res.structuredContent) {
          currentData = { ...currentData, ...(res.structuredContent as Record<string, any>) };
        }
      } finally {
        render();
      }
    };
  });

  const snapBtn = document.getElementById("btn-snap") as HTMLButtonElement | null;
  if (snapBtn) {
    snapBtn.onclick = async () => {
      snapBtn.disabled = true;
      try {
        const res = await app.callServerTool({
          name: "ew_lceda_snapshot",
          arguments: { workdir: currentData.workdir || "." },
        });
        if (res.structuredContent) {
          currentData = { ...currentData, ...(res.structuredContent as Record<string, any>) };
        }
      } finally {
        render();
      }
    };
  }

  const lockBtn = document.getElementById("btn-review-lock") as HTMLButtonElement | null;
  if (lockBtn) {
    lockBtn.onclick = async () => {
      lockBtn.disabled = true;
      const curLock = Boolean(currentData.config?.review_only);
      try {
        const res = await app.callServerTool({
          name: "ew_modules",
          arguments: { workdir: currentData.workdir || ".", review_only: !curLock },
        });
        if (res.structuredContent) {
          currentData = { ...currentData, ...(res.structuredContent as Record<string, any>) };
        }
      } finally {
        render();
      }
    };
  }

  const undoBtn = document.getElementById("btn-undo") as HTMLButtonElement | null;
  if (undoBtn) {
    undoBtn.onclick = async () => {
      undoBtn.disabled = true;
      try {
        const res = await app.callServerTool({
          name: "ew_lceda_undo",
          arguments: { workdir: currentData.workdir || "." },
        });
        if (res.structuredContent) {
          currentData = { ...currentData, ...(res.structuredContent as Record<string, any>) };
        }
      } finally {
        render();
      }
    };
  }
}

app.ontoolinput = () => {
  if (!Object.keys(currentData).length) render();
};

app.ontoolresult = (result) => {
  if (result?.structuredContent && typeof result.structuredContent === "object") {
    currentData = { ...currentData, ...(result.structuredContent as Record<string, any>) };
    autoPickTab(result.structuredContent as Record<string, any>);
    render();
  }
};

app.onhostcontextchanged = (ctx) => {
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function boot() {
  render();
  try {
    await app.connect();
    const caps = app.getHostCapabilities();
    serverToolsEnabled = Boolean(caps?.serverTools);
    const ctx = app.getHostContext();
    if (ctx?.theme) applyDocumentTheme(ctx.theme);
    if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    render();
  } catch {
    render();
  }
}

boot();
