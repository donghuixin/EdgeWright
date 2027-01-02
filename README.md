<h1 align="center">EdgeWright · 开物</h1>

<p align="center">
  <strong>一个人组建硬件研发团队 · 嘉立创 EDA 专业版工作台</strong><br>
  从元器件选型到首板验证，总架构师按需安排人手，你决定方案和验收。
</p>

<p align="center">
  <a href="https://github.com/donghuixin/EdgeWright/stargazers"><img src="https://img.shields.io/github/stars/donghuixin/EdgeWright?style=flat" alt="GitHub stars"></a>
  <a href="https://github.com/donghuixin/EdgeWright/commits/main/"><img src="https://img.shields.io/github/last-commit/donghuixin/EdgeWright" alt="最近提交"></a>
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="docs/company/architect.md">总架构师</a> ·
  <a href="docs/company/director.md">自主调度</a> ·
  <a href="#添加工程师">添加工程师</a> ·
  <a href="docs/company/desktop.md">Codex / Antigravity</a> ·
  <a href="docs/company/models.md">模型接入</a> ·
  <a href="docs/company/lceda.md">嘉立创 EDA CLI</a> ·
  <a href="#从预布局到布线放行">布线放行</a> ·
  <a href="docs/engineering-cases.md">工程案例</a>
</p>

**“做一块双层低功耗蓝牙传感板，给出选型、布局布线和打样资料。”** 在工作台打开 **总架构师**，预览每个人负责的工单、为什么这样分工、还差哪些资料。应用后先跑本地检查。工单能追溯到输入版本、计算方法和交付证据。

![双层传感板示例，11 名工程师承担 15 项职责](docs/company/architect.png)

| 项目 | 总架构师建议的分工 | 先看什么 |
|---|---|---|
| 给 1.8 V 温度传感器选型 | 总架构师、元器件工程师、独立评审 | 引脚最坏供电、温度范围、最大电流、封装工艺与手册出处 |
| 双层蓝牙传感板 | 一人兼任 PCB 布局和布线，两项交付依次复核 | 板框、禁布区、射频净空、全部器件位置 |
| 八层 i.MX8 算力卡 | 分开布局、布线，另安排电源与仿真 | BGA 扇出、走线通道、参考面、叠层与时序要求 |

岗位可以合并或拆分，总架构师和独立评审各自保留。默认以研发打样为终点。录屏和剪辑可以单独派工。

### 让总架构师持续推进

在工作台打开 **自主调度**，就能同时查看多块板的工单、负责人、前置交付、剩余时间和 Codex CLI 用量。给出各项目需求即可生成分工草稿。授权一次计划后，调度器按依赖分派只读研判，空闲岗位先做可并行的工作。工程问题留在团队，目标取舍、实物补证和额外授权集中到「需要你确认」。

[用两块板试一次自主调度](docs/company/director.md) · [查看交接和等待原因](docs/company/handoffs.md)

默认关闭真实模型。只有显式启动指定计划才会占用模型额度。调度器不改写 EDA、接收设计或批准投板。

| 我想做什么 | 从这里开始 |
|---|---|
| 先看一次真实操作 | [BLE 记录器改版复核 · 72 秒](https://github.com/donghuixin/EdgeWright/releases/tag/demo-v1) · [下载 1080p 视频](https://github.com/donghuixin/EdgeWright/releases/download/demo-v1/EdgeWright-demo-1080p.mp4) |
| 从想法开始组建团队 | [按需求自动分工或手动合拆](docs/company/architect.md) · [22 个岗位的职责与交接](docs/company/engineering-roles.md) |
| 先把关键器件选对 | [用订货号和数据手册比较 TMP117 与 TMP116](docs/company/selection.md) |
| 组织协作、改派和会签 | [工作台入门](docs/company/README.md) · [会话、设计记忆、定时运行和人工接管](docs/company/collaboration.md) |
| 管理模型和异地协作 | [Token、成本与额度](docs/company/usage.md) · [远程工作节点与手机审批](docs/company/remote.md) |
| 维护工作台 | [项目架构与验证边界](docs/company/plan.md) · [自动测试、发布、升级与回退](docs/company/release.md) |
| 用现有 AI 桌面端处理工单 | [生成 MCP 配置并验证连接](docs/company/desktop.md) |
| 为每位工程师指定不同模型 | [OpenAI、Claude、Gemini、兼容网关和本机模型](docs/company/models.md) |
| 用自己的电路做复核 | [嘉立创 EDA 专业版](docs/company/lceda.md) · [编辑器同步](docs/eda-sync.md) · [数据格式](docs/company/README.md#数据契约) |
| 查看双板研发复盘 | [工序放行、版次归档与交接](docs/company/delivery-workflow.md) |

## 快速开始

安装 Python 3.11+。在终端运行以下命令，或[下载仓库](https://github.com/donghuixin/EdgeWright/archive/refs/heads/main.zip)并解压，在 Windows 双击 [EdgeWright.cmd](EdgeWright.cmd)，选择双人示例。基础工作台和示例只需 Python 标准库，无需 API 密钥。

```bash
git clone https://github.com/donghuixin/EdgeWright.git
cd EdgeWright
python -m edgewright demo pair -w ./lab-pair
python -m edgewright serve --open -w ./lab-pair
```

打开工序图，依次检查 **板框与禁布区 → 双层板布局提案 → 复核板框与摆件**。示例使用合成蓝图，虚线表示网络关系。`-w` 指定项目目录。示例只需生成一次，重新打开项目时直接运行最后一行。按 Ctrl+C 停止服务。

**想给工程师选模型？** 点顶部「嘉立创 EDA」右侧的 **[模型接入](docs/company/models.md)**，选择 Codex CLI、Antigravity 桌面 MCP、DeepSeek API 或 OpenAI API，再选择工程师并保存绑定。也可以直达设置页。

```bash
python -m edgewright serve --open --view models -w ./lab-pair
```

### 用自己的需求组队

换一个项目目录，在工作台点 **总架构师 → 预览推荐分工 → 应用方案并派工**。也可以直接试跑选型。下面的示例使用手册参数和假设工况，缺失的实时库存、报价和实测数据会保留为待核实项。

```bash
python -m edgewright put selection example/selection.json -w ./u3
python -m edgewright architect "仅选型，比较 TMP117 与 TMP116" --apply -w ./u3
python -m edgewright run -w ./u3
python -m edgewright serve --open -w ./u3
```

在团队图中点 AI 机器人查看职责，拖动合并分工，或点「拆出」分岗。调整后可以撤销。进入 **协作中心**，可以让结构与 Layout 讨论板边间隙，再请独立评审复核。要持续处理本地任务，在另一个终端执行 `python -m edgewright watch -w ./u3`。退出监听会保留记录和待办。

## 从预布局到布线放行

原理图复核进行时，可以先做板框、接口和器件预布局。同版原理图与布局满足复核条件后，工作台才放行布线工单。嘉立创工程通过网页或桌面 MCP 增写线段、过孔或铺铜时，团队工作区使用同一套原生归档和签收条件。

从「工序图」查看前置检查和阻断原因。点失败的工单查看该次证据，在「设计产物」按版次翻看已归档图纸。原理图变更后重新归档，受影响的复核重新提交。 [双板开发复盘与工序规则](docs/company/delivery-workflow.md)

原理图按功能分图页，电路拓扑与设计说明分栏。复核时同时看原生整页、局部细节和逐脚连接。 [原理图绘制与审查 Skill](skills/schematic-capture/SKILL.md)

### 新增保护芯片前先回答六问

在 **设计工作台 → 设计输入 → 保护六问与位号统计** 查看当前板。工程师逐颗说明具体故障、已有保护、PG / EN / RESET / ADC 复用、删件后果、含配套件的代价和证据。缺项会影响对应图页的签收与布线。位号目标按板设置，只用来比较方案。 [填表、自动识别范围和命令行用法](docs/company/protection.md)

浏览器工作台通过启动器或 `serve --open` 打开。服务重启后，用启动器打开的新标签页继续。可以在工序图滚轮缩放、拖动平移，或点击「查看全图」。

## 添加工程师

1. 进入 **工程团队 → 新建工程师**，选择岗位，查看职责、技能和本地工具。
2. 填写成员名称，首轮保留 `host`，点击 **加入团队**。同岗可有多人，各有独立 ID、笔记和工单。
3. 在成员卡片点 **派工**，选择本地计算或专业研判，关联前置工单。涉及布线时同时关联同版原理图、布局和已有的相关检查。
4. 点击 **运行就绪工单**。打开工单查看证据，决定接收、退回或补充输入。专业研判另行领取或授权。

<details>
<summary>用命令行新建团队，跑完第一组工单</summary>

在仓库根目录使用一个新的项目路径，以下编号从 1 开始。

```bash
python -m edgewright roles
python -m edgewright new 结构工程师 --name 小林 -w ./sensor
python -m edgewright new layout --name 小苏 -w ./sensor
python -m edgewright put board example/module-power-analog.json -w ./sensor
python -m edgewright assign mechanical envelope -w ./sensor
python -m edgewright assign layout place --after 1 --resource pcb -w ./sensor
python -m edgewright assign mechanical fit --after 2 -w ./sensor
python -m edgewright run -w ./sensor
python -m edgewright show 3 -w ./sensor
```

需要增员时，再加一位 Layout 工程师，或从 **自定义岗位** 继承已有岗位。继承会复用原有工具，改名不会增加新的物理求解能力。

```bash
python -m edgewright new layout --name 小周 -w ./sensor
python -m edgewright specialize thermal --like mechanical --title 热设计工程师 --mission 复核热源与外壳间距 -w ./sensor
python -m edgewright new thermal -w ./sensor
python -m edgewright status -w ./sensor
```

</details>

## 哪些工作会调用模型

22 个内置岗位共享 30 项本地工具，涵盖预算、几何、规则检查、代码生成和交付整理。`run` 默认只执行本地工具。用现有输入重算功耗、检查封装或比对针脚时，无需模型。只有需要解释取舍、分析资料或提出方案时，才派发 **专业研判**。

| 任务 | 负责岗位 | 本地工具示例 |
|---|---|---|
| 一次充电能否工作 120 小时 | 系统架构、电源、射频 | 续航预算、负载阶跃、无线链路余量 |
| 连接器移动后还能否装配 | 结构、装配、Layout | 禁布区、摆件碰撞、基准点配准 |
| 两块板对插后引脚是否正确 | 原理图、元器件、封装 | 物理对插表、引脚差异、焊盘与钢网 |
| 下一版能否进入试制 | 采购、制造、测试、评审 | 物料与贴片核对、制板规则、验证矩阵和阻断项 |

<details>
<summary>查看结构工程师的图形化工单</summary>

下图在 42 × 28 mm 示例板上额外设置了 5 个矩形禁布区，红色区域来自输入坐标。工单同时显示算法、适用范围、尺寸和原始结果，便于复核。

<img src="docs/company/solver-report.png" width="560" alt="结构工程师板框和五个禁布区的求解报告">

</details>

[岗位与技能映射](edgewright/roles.json) · [算法和适用范围](edgewright/solver_catalog.py) · [全部输入示例](docs/company/README.md#数据契约)

## 接入桌面客户端

让已有助手通过 MCP 操作同一个项目。工程师选择 `host`，在仓库根目录按客户端运行下面一条命令。需要已有的 MCP Python 环境或 uv，[准备环境和粘贴位置见教程](docs/company/desktop.md)。

```bash
python -m edgewright.desktop codex --check
python -m edgewright.desktop antigravity --check
python -m edgewright.desktop claude --check
python -m edgewright.desktop vscode --check
```

命令输出本机专用配置，并启动一次服务验证工具发现。将输出的 EdgeWright 条目合并到客户端配置，重启客户端。把下面的目录替换为自己的项目绝对路径，发给助手。

> 用 ew_company 查看 E:\boards\sensor 的团队和工单。只领取一张就绪的 host 专业研判，检查连接器和外壳的风险，注明依据与缺失尺寸，提交建议后停下。不要改动工程。

通过桌面端接入时，模型由对应客户端选择。需要每位成员自动使用不同的模型时，按下一节配置。

## 接入模型 API

在顶部 **模型接入 → DeepSeek API / OpenAI API** 填写配置名和模型 ID，点击 **保存本机配置**。选好工程师及研判模型后点击 **保存绑定**。密钥留在本机环境变量中。其他兼容服务可以用「服务与接口」生成终端命令。[查看图解与授权步骤](docs/company/models.md)

也可全程使用 PowerShell 7。已在界面保存过同名配置的用户跳过 `models add`。`models test` 会发送一次短测试，可能产生费用。

```powershell
$env:OPENAI_API_KEY = Read-Host "OpenAI API Key" -MaskInput
$model = Read-Host "模型 ID"
python -m edgewright models add review --provider responses --model "$model"
python -m edgewright models test review
python -m edgewright new rf --name 小陈 --profile review -w ./radio
python -m edgewright serve --open --enable-models -w ./radio
```

在小陈的卡片上选择 **派工 → 专业研判**，写明问题，打开工单确认调用一次。已有工程师点成员卡片上的模型名称即可换绑。命令行可用 `python -m edgewright bind rf host -w ./radio` 交回桌面客户端。

**接入配置保存在本机，密钥从环境变量读取。** 工作包可能包含工程数据和上游交付，发送前请确认范围。返回的建议需要人工复核。[多模型分工、离线模型与常见错误](docs/company/models.md)

## 真实工程与扩展

- **#嘉立创EDA AI生态热身赛** · [演示与验证命令](docs/engineering-cases.md) · [验收记录](docs/acceptance.md) · [可穿戴设备案例](example/README.md)
- [从蓝图到原生 EDA 快照](docs/company/lceda.md) · [跨域预算与公式](docs/design-review.md) · [布局布线复盘](skills/mainboard-pcb/layout-review.md)
- [Skill 入口](SKILL.md) · [MCP Studio 和按需扩展](docs/mcp-studio.md) · [开发计划](docs/company/plan.md)
- [窗口录制 VideoRecord](videorecord/) · [剪辑 VideoCut](videocut/) · [全工程原理图和布局回放](videocut/circuit-video-studio/references/full-project.md)

## Star History

<a href="https://www.star-history.com/#donghuixin/EdgeWright&amp;Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=donghuixin/EdgeWright&amp;type=Date&amp;theme=dark">
    <img src="https://api.star-history.com/svg?repos=donghuixin/EdgeWright&amp;type=Date" alt="EdgeWright 的 GitHub Star 增长历史" width="100%">
  </picture>
</a>

## 作者

Huixin Dong · Chunshen Li

Edge 指边缘与嵌入式设备，Wright 是造物的匠人。中文名「开物」取自《周易》的「开物成务」。
