# 给工程师接入不同的模型

绑定前先设置[项目、模型和成员额度](usage.md)。使用持续运行时再核对[唤醒条件与恢复规则](collaboration.md)。

[返回首页](../../README.md) · [添加工程师](README.md#自己建组) · [接入 Codex、Antigravity 等桌面客户端](desktop.md)

假设你有三名工程师。结构工程师用现有桌面助手，Layout 工程师用本机推理服务，射频工程师用云端模型。三个人都能照常运行本地规则。遇到需要判断的工单时，各自使用绑定的模型。

| 接入方式 | 工程师选择 | 谁发起研判 | 适用情况 |
|---|---|---|---|
| 本地工具 | 任何绑定 | `run` 或「运行就绪工单」 | 有确定性算法、工程输入或上游结果，无模型调用 |
| 桌面客户端 | `host`，默认 | 客户端通过 MCP 领取 | 已在 Codex、Antigravity、Claude Desktop 或其他客户端工作 |
| 原生 Codex CLI | `codex` | 工作台逐单确认或命令行授权 | 已有可用的原生 `codex` 可执行文件和登录环境 |
| API | 自己命名的配置，如 `radio`、`lab` | 工作台逐单确认或命令行授权 | 不同岗位各用指定模型，含兼容接口和本机模型 |

桌面客户端自行管理登录、选模和额度。MCP 让客户端使用 EdgeWright 的工具，不会把桌面会话转换为 API 密钥。若只需要桌面接入，直接阅读[桌面教程](desktop.md)。

## 1. 准备一个配置

以下命令从仓库根目录运行。每个配置绑定一个协议、模型 ID、根地址和密钥环境变量名。配置名用小写英文字母开头，可以包含数字、短横线或下划线。`host`、`codex`、`local` 和 `bound` 为保留名。先选一种方式即可。

点工作台顶部「嘉立创 EDA」右侧的 **模型接入**，也可以直接启动到这一页。请把 `./mixed` 换成自己的工作目录。

```bash
python -m edgewright serve --open --view models -w ./mixed
```

![模型接入面板，选择 DeepSeek API 后可保存本机配置并绑定到工程师](model-access.png)

1. 选择接入方式。**Codex CLI** 会检查本机可执行文件，登录情况需要单独确认。**Antigravity** 通过[桌面 MCP](desktop.md) 领取 `host` 工单，目前不支持由工作台直调 Antigravity CLI。绑定 `host` 的工单可以被其他已接入的桌面宿主领取。
2. 如果选 **DeepSeek API** 或 **OpenAI API**，输入不重复的配置名和公开模型 ID，点 **保存本机配置**。已有配置可以直接在下方选用。若用其他服务，从「服务与接口」选择协议，在「终端配置命令」里复制命令并在仓库目录运行。不要把密钥输入工作台。
3. 选择工程师和专业研判模型，点 **保存绑定**。当前绑定显示在下方。没有成员时先点 **新建工程师**。配置由本机账户共享，绑定记录在当前项目中。
4. 点选、保存与绑定都不会发起模型调用。「已检测」表示本机找到程序。「未授权」表示本次启动未开启直接调用。需要时使用 `serve --enable-codex` 或 `serve --enable-models` 重新启动，打开具体专业研判工单并逐次确认。调用时才会向所选模型服务发送该单的工作包。

### DeepSeek

界面预设使用 [DeepSeek 官方兼容接口](https://api-docs.deepseek.com/zh-cn/)，默认填入 `deepseek-flash`，可改为账户可用的模型 ID。在 PowerShell 7 同一窗口内输入密钥并启动。已通过界面保存同名配置时跳过 `models add`。

```powershell
$env:DEEPSEEK_API_KEY = Read-Host "DeepSeek API Key" -MaskInput
python -m edgewright models add deepseek --provider chat --base-url https://api.deepseek.com --key-env DEEPSEEK_API_KEY --model deepseek-flash
python -m edgewright serve --open --view models --enable-models -w ./mixed
```

### OpenAI

PowerShell 7 示例。密钥仅为当前终端及其子进程设置。在同一个窗口启动工作台，双击启动的另一个进程通常不会继承临时变量。

```powershell
$env:OPENAI_API_KEY = Read-Host "输入 OpenAI API Key" -MaskInput
$id = Read-Host "输入账户可用的模型 ID"
python -m edgewright models add radio --provider responses --model "$id"
python -m edgewright models list
python -m edgewright models test radio
```

macOS 或 Linux 的 Bash 可用下面的写法。

```bash
read -rsp "OpenAI API Key " OPENAI_API_KEY && echo
export OPENAI_API_KEY
read -rp "Model ID " model_id
python -m edgewright models add radio --provider responses --model "$model_id"
python -m edgewright models test radio
```

`models list` 仅检查配置和环境变量。`models test` 向指定服务发一条简短的连通性请求，不带工程资料，可能产生费用。`received_text` 为真表示收到文本，工程判断质量仍需要实际工单验证。

### Anthropic Claude 或 Google Gemini

按需要选择一组。每家使用独立的环境变量。模型 ID 取自服务商控制台。

```powershell
$env:ANTHROPIC_API_KEY = Read-Host "Anthropic Key" -MaskInput
$id = Read-Host "Claude 模型 ID"
python -m edgewright models add claude-review --provider anthropic --model "$id"
python -m edgewright models test claude-review
```

```powershell
$env:GEMINI_API_KEY = Read-Host "Gemini Key" -MaskInput
$id = Read-Host "Gemini 模型 ID"
python -m edgewright models add gem-review --provider gemini --model "$id"
python -m edgewright models test gem-review
```

### OpenAI 兼容网关

服务支持 Chat Completions 时使用 `chat`。填入服务商给出的 API 根地址，通常以 `/v1` 结尾。不要把 `/chat/completions` 写进根地址。自定义服务需显式选择环境变量名，建议每个服务单独使用一个变量。

```powershell
$env:EW_GATEWAY_KEY = Read-Host "网关密钥" -MaskInput
$base = Read-Host "服务商提供的 HTTPS 根地址"
$id = Read-Host "服务商的模型 ID"
python -m edgewright models add gateway --provider chat --base-url "$base" --key-env EW_GATEWAY_KEY --model "$id"
python -m edgewright models test gateway
```

兼容程度由服务端决定。需要额外签名、查询参数或非标准消息格式的服务须另配适配器。

### 本机推理服务

使用[本机 Ollama 的兼容接口](https://docs.ollama.com/api/openai-compatibility)时，先确保服务已启动，运行 `ollama list`，复制本机已有的模型名称和标签。其他兼容服务器使用它们实际监听的端口和 API 路径。

```powershell
$id = Read-Host "本机已安装的模型名和标签"
python -m edgewright models add lab --provider chat --base-url http://127.0.0.1:11434/v1 --no-key --model "$id" --timeout 240
python -m edgewright models test lab
```

远程地址必须使用 HTTPS。免密仅开放给 `127.0.0.1`、`localhost` 和 `::1`。请确认本机服务的推理和转发策略。EdgeWright 不替你安装模型或启动推理服务。

## 2. 为工程师分配模型

在顶部 **模型接入 → 本机配置与绑定人数** 查看可用配置。新成员在 **新建工程师 → 专业研判模型** 选择，已有成员点卡片上的模型名称，选择配置后点 **保存接入**。正在执行的工单结束后才可换绑。重开旧项目时，历史成员默认使用 `host`。

![在成员卡片中为一位工程师切换模型](model-binding.png)

下例使用一个全新的 `./mixed` 项目，假设已配置 `lab` 和 `radio`。若只配了一种，另一名成员可保留 `host`。实际 ID 以 `status` 输出为准。

```bash
python -m edgewright new mechanical --name 结构甲 -w ./mixed
python -m edgewright new layout --name 布局乙 --profile lab -w ./mixed
python -m edgewright new rf --name 射频丙 --profile radio -w ./mixed
python -m edgewright status -w ./mixed
python -m edgewright bind rf host -w ./mixed
python -m edgewright bind rf radio -w ./mixed
```

## 3. 用真实的计算结果派一张研判

先用合成数据计算无线链路，再把报告交给射频工程师。工单编号按空白项目计算，已有工单时请把 `--after 1` 换成实际的上游编号。

```bash
python -m edgewright put design example/design-v2.json -w ./mixed
python -m edgewright assign rf link -w ./mixed
python -m edgewright run -w ./mixed
python -m edgewright show 1 -w ./mixed
python -m edgewright assign rf consult --after 1 --title "复核链路余量，列出仍需实测的工况" -w ./mixed
```

工作台与命令行任选其一。向模型发送的工作包可能包含岗位技能、笔记、输入和前置交付，请先判断这些资料能否离开本机。

**工作台逐单确认**

```bash
python -m edgewright serve --open --enable-models -w ./mixed
```

打开第 2 张工单，核对配置、提供方和模型，确认调用一次。结果进入待复核。启动时省略 `--enable-models` 仍可管理绑定、进行离线计算和通过 MCP 领取 `host` 工作。

**命令行按上限执行**

```bash
python -m edgewright run --model bound --max-turns 1 -w ./mixed
python -m edgewright show 2 -w ./mixed
```

| 命令选项 | 调用范围 |
|---|---|
| 省略 `--model` | 只执行本地工具 |
| `--model bound` | 使用每个成员绑定的 API 或 Codex CLI，跳过 `host` |
| `--model radio` | 只取明确绑定 `radio` 的研判，不接管其他人的工单 |
| `--model codex` | 兼容原有 CLI 调用方式，也会领取默认 `host` 的就绪研判。只想处理已绑定工单时用 `bound` 或工作台 |
| `--max-turns N` | 本次运行所有并行工程师共享 N 次模型调用机会，默认 1，失败也计入。这是次数上限，费用和 token 仍由服务与请求长度决定 |

**只用 Codex CLI** 时，先在终端确认原生 `codex` 已登录且可运行。Windows 纯 `.cmd` 或 `.bat` 包装器可改走[桌面 MCP](desktop.md)。把指定工程师绑到 `codex`，再以 `serve --enable-codex --open` 启动可仅开放 CLI 的逐单调用。执行使用临时目录和只读沙箱，详见 [Codex 非交互执行](https://developers.openai.com/codex/noninteractive)。

## 4. 管理、切换与排错

配置默认保存到当前用户的 `~/.edgewright/models.json`，设置 `EDGEWRIGHT_MODELS_FILE` 可改用其他绝对路径。配置保存变量名，API Key 由运行时读取。不要在模型 ID、地址、工作包或项目笔记里粘贴密钥。不要将配置指向来历不明的项目文件。

- 换模型时重复 `models add` 的完整命令并加 `--replace`。同名配置会影响本机所有引用它的项目。
- 删除前先 `bind rf host -w ./mixed`，然后运行 `python -m edgewright models remove radio`。历史交付保留，其他项目中仍引用该配置的成员需要重新绑定。
- 关闭工作台后可用 `Remove-Item Env:OPENAI_API_KEY` 或 Bash 的 `unset OPENAI_API_KEY` 清除当前终端变量。
- 找不到模型或密钥时先检查 `models list`，并确认工作台由设置环境变量的同一个终端启动。
- 401 或 403 先检查密钥、权限和服务商。404 检查 API 根路径和模型 ID。429 检查额度或速率限制。单次 HTTP 请求不自动重试，也不跟随重定向。临时故障可能进入限时等待，调度器在授权和额度内处理到期工单。建议先检查服务商的调用记录，确认工单为失败状态后再用 `retry ID`。
- `run` 后仍在排队时检查成员是否暂停、前置工单和输入是否齐全，以及对应的研判是否有接收方。`host` 由桌面助手领取。

### 支持的文本协议

| `--provider` | 默认 API 根地址 | 自动追加的路径 | 默认密钥变量 |
|---|---|---|---|
| [responses](https://developers.openai.com/api/docs/guides/text) | `https://api.openai.com/v1` | `/responses` | `OPENAI_API_KEY` |
| [chat](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/) | `https://api.openai.com/v1` | `/chat/completions` | `OPENAI_API_KEY` |
| [anthropic](https://platform.claude.com/docs/en/build-with-claude/working-with-messages) | `https://api.anthropic.com/v1` | `/messages` | `ANTHROPIC_API_KEY` |
| [gemini](https://ai.google.dev/api/generate-content) | `https://generativelanguage.googleapis.com/v1beta` | `/models/{模型}:generateContent` | `GEMINI_API_KEY` |

当前接口支持单次非流式文本研判。输出为建议，不能替代工程实测或授权修改设计。需要在线操作编辑器时，单独配置[嘉立创 EDA CLI](lceda.md)。
