import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const entry = path.join(__dirname, "src", "app.ts");
const outHtml = path.join(__dirname, "studio.html");

const result = await esbuild.build({
  entryPoints: [entry],
  bundle: true,
  minify: true,
  format: "esm",
  target: ["es2020"],
  write: false,
});

const jsCode = result.outputFiles[0].text;

const html = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>EdgeWright Studio</title>
<style>
  :root {
    color-scheme: light dark;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 12px;
    background: var(--color-background-primary, #0f1419);
    color: var(--color-text-primary, #e6edf3);
    font-family: var(--font-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
    font-size: 13px;
    line-height: 1.45;
  }
  .top-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-bottom: 10px;
    margin-bottom: 12px;
    border-bottom: 1px solid var(--color-border-primary, rgba(128,128,128,0.25));
  }
  .brand { display: flex; align-items: center; gap: 8px; font-size: 14px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: #14b8a6; display: inline-block; }
  .tabs { display: flex; gap: 4px; flex-wrap: wrap; }
  .tab-btn {
    border: 1px solid var(--color-border-primary, rgba(128,128,128,0.3));
    background: var(--color-background-secondary, rgba(128,128,128,0.1));
    color: var(--color-text-secondary, inherit);
    padding: 4px 10px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 12px;
  }
  .tab-btn.active {
    background: #14b8a6;
    border-color: #14b8a6;
    color: #042f2e;
    font-weight: 600;
  }
  .card {
    background: var(--color-background-secondary, rgba(128,128,128,0.08));
    border: 1px solid var(--color-border-primary, rgba(128,128,128,0.22));
    border-radius: 8px;
    padding: 10px 12px;
    margin-bottom: 10px;
  }
  .card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
  }
  .card-head h3 { margin: 0; font-size: 13px; }
  .mod-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 7px 0;
    border-top: 1px solid var(--color-border-primary, rgba(128,128,128,0.15));
  }
  .mod-title { font-weight: 600; margin-bottom: 2px; }
  .mod-desc, .muted { color: var(--color-text-secondary, #8b949e); font-size: 12px; }
  .btn {
    border: 1px solid var(--color-border-primary, rgba(128,128,128,0.35));
    background: var(--color-background-primary, rgba(128,128,128,0.14));
    color: var(--color-text-primary, inherit);
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 12px;
    cursor: pointer;
    white-space: nowrap;
  }
  .btn-active { border-color: #14b8a6; color: #14b8a6; font-weight: 600; }
  .btn-warn { border-color: #f59e0b; }
  .action-bar { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
  .badge {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }
  .badge-ok { background: rgba(20,184,166,0.18); color: #2dd4bf; }
  .badge-err { background: rgba(239,68,68,0.18); color: #f87171; }
  .badge-warn { background: rgba(245,158,11,0.18); color: #fbbf24; }
  .kv-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 8px;
  }
  .kv-grid span { display: block; font-size: 11px; color: var(--color-text-secondary, #8b949e); }
  .tbl { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }
  .tbl th, .tbl td {
    text-align: left;
    padding: 5px 6px;
    border-bottom: 1px solid var(--color-border-primary, rgba(128,128,128,0.16));
  }
  .svg-wrap { margin-top: 8px; }
  .svg-caption { font-size: 11px; color: var(--color-text-secondary, #8b949e); margin-bottom: 4px; }
  .chart-svg { width: 100%; max-height: 220px; display: block; }
  .list-err, .list-warn, .list-note { margin: 6px 0 0; padding-left: 18px; font-size: 12px; }
  .list-err { color: var(--color-text-danger, #f87171); }
  .list-warn { color: var(--color-text-warning, #fbbf24); }
  .ok-note { color: var(--color-text-success, #2dd4bf); font-size: 12px; margin-top: 6px; }
  code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; }
</style>
</head>
<body>
<div id="app"></div>
<script type="module">${jsCode.replace(/<\/script>/gi, "<\\/script>")}</script>
</body>
</html>
`;

fs.writeFileSync(outHtml, html, "utf8");
console.log(`Built ${outHtml} (${Buffer.byteLength(html)} bytes)`);
