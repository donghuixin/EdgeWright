# 用桌面助手管理 EdgeWright 硬件团队

如果已经在用 Codex、Antigravity、Claude Desktop 或 VS Code，可以让当前对话中的模型调用本机 EdgeWright 工具。桌面应用负责登录和选择模型，EdgeWright 负责岗位、工单和工程记录。接入本地 MCP 无须再给 EdgeWright 填模型 API 密钥。要让工作台直接调用不同模型，请看[团队与模型配置](models.md)。

## 1. 在仓库根目录生成配置

使用 Python 3.11 或更高版本。已安装 `uv` 或当前 Python 已有 `mcp>=1.28,<2` 时，按所用客户端任选一行。

```bash
python -m edgewright.desktop codex --check
python -m edgewright.desktop antigravity --check
python -m edgewright.desktop claude --check
python -m edgewright.desktop vscode --check
python -m edgewright.desktop vscode-local --check
```

看到「本地 MCP 握手成功」后，只复制下面的 TOML 或 JSON。`--check` 会启动一次真实服务，完成[初始化](https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle)和工具发现，检查团队、工单领取、提交、立创 EDA 与 Studio 工具。它不创建工程、不操作 EDA，也不修改客户端配置。省略 `--check` 只打印配置。客户端能否访问还要按第 3 步确认。

默认优先使用当前已有 MCP 依赖的 Python，否则查找 `uv`。加 `--uv` 可明确选择 uv，首次启动可能联网下载依赖。已有虚拟环境时，加 `--python` 指向其中的解释器。

<details>
<summary>没有可用环境时，单独创建一个</summary>

Windows PowerShell 示例将依赖安装到 E 盘。把最后一行的 `codex` 换成需要的客户端名即可。

```powershell
python -m venv E:\tools\ew-mcp
& E:\tools\ew-mcp\Scripts\python.exe -m pip install --no-cache-dir "mcp>=1.28,<2"
python -m edgewright.desktop codex --python E:\tools\ew-mcp\Scripts\python.exe --check
```

macOS / Linux 示例

```bash
python3 -m venv "$HOME/.venvs/ew-mcp"
"$HOME/.venvs/ew-mcp/bin/python" -m pip install "mcp>=1.28,<2"
python3 -m edgewright.desktop antigravity --python "$HOME/.venvs/ew-mcp/bin/python" --check
```

以后继续使用同一个解释器和仓库路径。移动或删除这两个目录后需要重新生成配置。

</details>

## 2. 把 edgewright 加到客户端

只选当前客户端对应的一种方式。先备份已有配置，已有其他服务器时只合并 `edgewright` 条目。生成的路径属于本机，请勿提交到共享仓库。如果已经通过插件加载了同一组工具，保留一个入口即可。

### Codex

1. 运行 `python -m edgewright.desktop codex --check`。打开用户配置 `~/.codex/config.toml`，Windows 默认为 `%USERPROFILE%\.codex\config.toml`。
2. 追加输出的 `[mcp_servers.edgewright]` 整段。已有同名节时，仅替换该节。只给一个受信任项目启用时，可用项目下的 `.codex/config.toml`。
3. 保存后重启桌面客户端，打开 **Settings → MCP servers** 检查状态。装了 CLI 也可运行 `codex mcp list` 或在交互会话输入 `/mcp`。

也可以直接用设置中的 **Add server → STDIO**。名称填 `edgewright`，命令只填可执行文件路径，参数按 `args` 数组逐项添加。手填时用真实路径，不带引号和 TOML 转义。桌面、CLI 和 IDE 扩展需要使用同一台主机上的 Codex 配置才能共享设置。参阅 [OpenAI 官方接入指南](https://learn.chatgpt.com/docs/extend/mcp?surface=app)。

### Antigravity

1. 运行 `python -m edgewright.desktop antigravity --check`。
2. 桌面版打开 **Plugins → Installed → MCP Servers → Copy Config File Path**。若当前布局隐藏了 MCP Servers，可在 **Settings → General → Interface Layout** 切到 **Software Engineering**。IDE 版通过 Agent 面板的 **… → MCP Servers → Manage MCP Servers → View raw config** 打开。
3. 以应用显示的文件路径为准。当前桌面版用户文件为 `~/.gemini/config/mcp_config.json`，也可在工作区使用 `.agents/mcp_config.json`。新文件直接粘贴整个 JSON，已有文件则将输出中的 `edgewright` 对象放进原有 `mcpServers`。
4. 保存，在 MCP Servers 列表中重启该服务或重启应用。若弹窗只让填 Server URL，请返回配置文件入口。本地服务使用标准输入输出，不需要 URL。

不同版本的入口见 [Antigravity 桌面文档](https://antigravity.google/docs/mcp/)和 [IDE 文档](https://antigravity.google/docs/mcp/?tab=ide)。

### Claude Desktop、VS Code 与其他客户端

| 客户端 | 命令中的客户端名 | 配置入口 |
|---|---|---|
| [Claude Desktop](https://modelcontextprotocol.io/docs/2026-07-28/develop/connect-local-servers) | `claude` | Settings → Developer → Edit Config，在 `mcpServers` 中合并，完全退出后重开 |
| [VS Code 的 Copilot 宿主](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) | `vscode` | 工作区根目录 `.mcp.json`，顶层键 `mcpServers` |
| [VS Code 的 Local 宿主](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) | `vscode-local` | 工作区 `.vscode/mcp.json`，顶层键 `servers` |

其他支持本地 stdio MCP 的客户端可参考 `claude` 输出，按该客户端的格式录入 `command` 和 `args`。只接受远程 URL 的应用不能直接使用此方案。`edgewright serve` 提供工作台网页，不能用它的地址注册 MCP。

## 3. 从对话验证，再派第一单

先在仓库根目录创建一个空目录专用的演示项目。下面以 Windows 为例，已创建过时直接执行第二行。其他系统换成自己的绝对路径。

```powershell
python -m edgewright demo pair -w E:\Projects\ew-pair
python -m edgewright serve --open -w E:\Projects\ew-pair
```

在客户端开一个新对话，发送下面的指令。

> 请实际调用 edgewright 的 ew_company 工具，workdir 用 E:\Projects\ew-pair，action 用 status。列出每名工程师的岗位和每张工单的当前状态，只查询，不修改。

演示项目应能看到两名工程师和三张工单。对照工作台，确认两边指向同一个目录。接入配置与具体项目分开，每次调用都传绝对路径，生成配置时不用 `-w`。

再试一个新项目，以下指令会写入指定目录。

> 使用 ew_company，所有调用的 workdir 都用 E:\Projects\watch。先查 status。缺少结构工程师就用 new 和参数 {"role":"mechanical","name":"结构甲"} 添加，缺少 PCB 布局工程师就用 new 和 {"role":"layout","name":"布局甲"} 添加。我要设计一块 42 × 28 mm 的双层手表板，J1 紧贴左边。用 wish 记录需求，用 propose 提出分工，先告诉我还缺哪些机械尺寸和封装数据，等我确认再排单。

已排单的研判任务由桌面模型通过 `ew_company_claim` 领取，用 `ew_company_complete` 提交建议。请勿把领取凭据贴进工单正文或日志。用户在工作台验收。真实 EDA 写入需要另行核对目标工程和授权，详见[立创 EDA 操作说明](lceda.md)。

## 常见问题

- **检查成功但客户端没有工具**。确认配置属于当前用户、当前工作区和同一台主机，检查客户端的信任提示及工具开关。重新打开会话。
- **提示找不到 Python、uv 或 mcp**。用 `--python` 指向安装过依赖的解释器，重新运行 `--check`。不要直接把仓库插件使用的 Bash 启动脚本复制到 Windows 桌面配置。
- **工作台和对话显示不同团队**。核对 `workdir` 和 `-w` 的绝对路径。服务脚本所在目录与硬件项目目录可以不同。
