# EdgeWright 硬件研发工作台

你定义目标、确认分工并验收交付。总架构师按现有输入安排人手，缺少的依据保留在工单里。软件记录输入、前置交付、操作、版本和负责人。每名工程师有独立身份、岗位、默认 Skill、工作记忆与限时执行凭据。项目之间采用独立数据库。原有单项工具、技能目录和 MCP Studio 继续保留。

建议先读[总架构师分工教程](architect.md)，再看[各岗位的输入与交付](engineering-roles.md)。只想挑器件时，可以先跑[元器件选型示例](selection.md)。完整项目还可配置[协作、改派、定时运行](collaboration.md)、[模型额度](usage.md)、[远程节点和移动审批](remote.md)。[系统架构](plan.md)和[版本升级](release.md)供维护者使用。

装有工程资料库的工作台会显示「工程知识库」。可在成员卡片查看岗位知识，或从工单详情查看领取时的依据。参见[本地检索、资料分配与版本追溯](knowledge.md)。

从[工单交接与独立运行](handoffs.md)查看谁能接单、哪些资料阻塞了下游、如何从会话派出带版本依据的研判，以及怎样限制后台模型调用次数。

多板并行评审可使用[总架构师自主调度](director.md)。父工作区统一管理期限、调用次数、岗位分派、跨板结论和需要负责人确认的事项。

布线前先核对同版原理图和布局。遇到归档、签收或会签阻断，打开工序图中的布线工单查看前置证据。 [双板研发复盘与工序规则](delivery-workflow.md)

## 三分钟上手

从仓库根目录运行，需要 Python 3.11+。Windows 也可双击 `EdgeWright.cmd`。启动后使用终端显示的本机链接，按 Ctrl+C 停止。请勿分享带有访问凭据的链接。默认不会启动模型、写入 EDA 或联网采购。

```bash
python -m edgewright demo pair -w ./lab-pair
python -m edgewright serve --open -w ./lab-pair
```

| 示例 | 规模 | 重点 |
|---|---|---|
| `demo solo -w ./lab-one` | 1 人，1 张工单 | 用 42 × 28 mm 蓝图计算 9 个器件的双层板正面布局 |
| `demo pair -w ./lab-pair` | 2 人，3 张工单 | 结构给板框，Layout 拟布局，结构回查位号、包围盒和禁布区 |
| `demo full -w ./lab-full` | 22 人，24 张工单 | 并行检查、生成固件文件、汇合、独立复核和视频制作计划 |

示例命令仅接受空项目，已有示例可直接 serve。全阵容使用多组彼此独立的合成算例，包含故意设置的边界问题。6 份直接阻断加上 1 份独立审查阻断，合计 7 张。演示中不冒充实际样机、真实库存或量产放行。界面上的「通过」仅针对工单范围。布局的器件外形为估计占位，虚线表示网络关系。原生快照使用实际采集的几何。

![样例工作台](workbench.png)

点击顶部 **[模型接入](models.md)** 给各岗位选择模型。启动时可以用 `--view models` 直达接入页，或用 `--view architect` 直接打开团队编排，用 `--view team` 进入成员视图，或用 `--view collab` 打开协作中心。默认仍进入设计工作台。点击右上角的月亮或太阳切换工作台明暗主题。

## 自己建组

进入 **工程团队 → 新建工程师**，选择岗位、姓名和专业研判模型。默认使用 `host`，本地工具无需配置模型。同岗可以重复添加。需要细分职责时，点击 **自定义岗位** 继承已有技能和工具。工程师卡片可查看本地计算能力、派工或更换模型。

```bash
python -m edgewright roles
python -m edgewright new 结构工程师 --name 结构甲 -w ./watch
python -m edgewright new layout -w ./watch
python -m edgewright new layout --name 布局乙 -w ./watch
python -m edgewright specialize thermal --like mechanical --title 热设计工程师 --mission 复核热源与外壳间距 -w ./watch
python -m edgewright new thermal -w ./watch
python -m edgewright note mechanical "J1 必须贴左边，先检查支撑柱" -w ./watch
python -m edgewright pause layout-2 -w ./watch
python -m edgewright resume layout-2 -w ./watch
```

同岗多人拥有不同 ID。暂停阻止新的领取，在途工单仍保留。自定义岗位继承既有工具、技能和验收要求。岗位数与并行度分开。岗位和技能映射见 [roles.json](../../edgewright/roles.json)。每次派发都从受信任仓库读取相应的 SKILL.md，并在工作包中固定正文、路径和摘要。

| 方向 | 岗位 | 交付 |
|---|---|---|
| 产品 | 产品经理、总架构师 | 需求量值、缺项、跨域预算和变更 |
| 电气 | 元器件、封装、原理图、电源、模拟、射频 | 引脚比对、焊盘、连通、降额、滤波、链路 |
| 机械 | 结构、装配 | 板框、禁布区、二维干涉与三维锚点残差 |
| 电路板 | PCB 布局、PCB 布线、柔性板 | 摆件、走线组、通道与跨板配合 |
| 验证与软件 | 仿真、嵌入式、固件 | 负载阶跃、引脚分配、固件源文件 |
| 打样与质量 | 物料与贴装、制造、测试、独立评审 | 物料与旋转检查、DFM、验证矩阵、阻断清单 |
| 内容 | 录屏、剪辑 | 基于交付的镜头清单与帧时间线，真实录制和渲染继续使用对应 Skill |

### 查看工程师的计算结果

打开本地工单可查看方法、输出、限制和结果概览。结构工程师展示板框以及禁布区，仿真工程师展示结果中已有的波形，物料与贴装工程师核对物料与贴片数据。长表格与密集图形只预览部分内容，可用 `show` 或导出的原始结果复核全量数据。布局复核、固件文件和时间线分别需要布局提案、引脚分配和镜头清单作为直接前置工单。

[查看带五个禁布区的结构工单](solver-report.png) · [岗位能力](../../edgewright/roles.json) · [各计算方法的边界](../../edgewright/solver_catalog.py)

### 为新岗位复用工具或增加算法

以热设计工程师为例，`specialize thermal --like mechanical` 继承板框、干涉和装配对准能力，适合复核散热件净空。需要计算结温时，应先实现带明确输入和单位的热模型。让多个岗位共享同一份实现，能避免结论来自不同公式。

1. 在 [ACTIONS](../../edgewright/catalog.py) 注册动作名、中文名称和默认输入。在 [roles.json](../../edgewright/roles.json) 将该动作放入需要它的岗位的 `tools`。项目里的自定义岗位保存创建时的配置，已有岗位也要核对。
2. 在 [engineering.execute](../../edgewright/engineering.py) 从工作包取输入和前置结果，调用本地函数。明确单位、工况、有效区间和缺失字段，返回结构化数据、摘要与判定。没有可靠门限的结果应交由人工复核。
3. 在 [solver_catalog.py](../../edgewright/solver_catalog.py) 补齐方法、输出和限制。希望自动推荐时更新 [workflow.py](../../edgewright/workflow.py)，需要专门图表时扩展 [report.js](../../edgewright/studio/report.js)。
4. 增加正常、边界、超限和缺失输入测试。运行文末验证命令，再在空项目中手工派单，核对单位、证据和上游变更后的复算。不要让工程数据指定可执行文件。

## 两种起点

只有一个想法时，先用 `wish`。按关键词推荐岗位，可以手选。系统保留提问原文，生成一份独立输入。产品经理提取量值，其他岗位等待宿主或已授权的模型完成研判。缺少实测、板框或器件数据时，系统不会塞入示例。

```bash
python -m edgewright wish "做一块 42×28 mm 蓝牙传感板，需要外壳、原理图和 PCB 布局" --preview -w ./watch
python -m edgewright wish "给我的传感板做结构和布局" --roles product mechanical layout -w ./watch
python -m edgewright run -w ./watch
python -m edgewright status -w ./watch
```

已经有工程数据时，在 UI 导入 JSON，或运行以下命令。先查看排程，再选择要创建的检查。相同排程会沿用现有工单。按输入变化自动重排受影响的工单，保留原版证据。

```bash
python -m edgewright put board example/module-power-analog.json -w ./sensor
python -m edgewright plan -w ./sensor
python -m edgewright plan --apply -w ./sensor
python -m edgewright run --jobs 4 -w ./sensor
python -m edgewright show 3 -w ./sensor
```

手动指定工单时，使用成员 ID。下例从空目录开始。

```bash
python -m edgewright new 结构 -w ./manual
python -m edgewright new layout -w ./manual
python -m edgewright put board example/module-power-analog.json -w ./manual
python -m edgewright assign mechanical envelope -w ./manual
python -m edgewright assign layout place --after 1 --resource pcb -w ./manual
python -m edgewright assign mechanical fit --after 2 -w ./manual
python -m edgewright run -w ./manual
python -m edgewright return 2 --reason "复核连接器与右上禁布区" -w ./manual
python -m edgewright run -w ./manual
python -m edgewright show 2 --attempt 1 -w ./manual
```

退回意见会进入新的工作包。确定性计算只在设计数据修订后产生不同的工程结果。用户可用 `accept 3` 接收本次交付，遇到阻断或损坏的证据会被拒绝。执行异常修复后使用 `retry ID`。`run` 遇执行失败返回 1，参数错误返回 2。工单执行完成仍须审阅 `verdict`。产线自动化不能只看程序退出码。

## 数据契约

| 输入标识 | 内容 | 最小示例 |
|---|---|---|
| board | board_width_mm、board_height_mm、blueprint，可加 keepouts_mm 矩形数组 | [电源板](../../example/module-power-analog.json) |
| design | 单个设计，或含 design、baseline 的对象 | [系统预算](../../example/design-v2.json) |
| pins、package、mlcc、step、filter | 引脚表与型号、封装参数、电容、瞬态或滤波参数 | [分拆函数 samples](../../edgewright/planning.py) |
| mcu、smt | MCU 与 signals、board_id，或 bom_rows、cpl_rows | [嵌入式](../../example/module-embedded.json) |
| bus、fab | 通道和线组，或 board 与 layers | [高速](../../example/module-highspeed.json) |
| assembly、mating | pairs、anchors、tolerance_mm，或两端网络与对插表 | [锚点](../../example/assembly-pairs.json) · [对插](../../example/mating.json) |
| page、pcb、eda-index | 原生会话快照与全工程文档索引 | [嘉立创 CLI 操作](lceda.md) |

全阵容演示可通过 `python -m edgewright get mlcc -w ./lab-full` 获取独立输入样本。自定义输入名使用 `assign ... --input my-key`。每个工单至多绑定一份直接输入，其他信息可用 `--after` 汇合多份交付。

## 原生 EDA 归档

在自己的离线项目副本上用官方 CLI 打开一个 headless 会话，然后运行以下命令。归档会依次激活文档，并尽力恢复起始页，不保存画布。UI 通过「文档归档」切换离线页。检查 `errors` 和每页 `preview_error`。仅用于可读工程快照，不能代替原始工程备份。

```bash
python -m edgewright archive --session SESSION_ID -w ./real-board
python -m edgewright plan --apply -w ./real-board
python -m edgewright run -w ./real-board
python -m edgewright serve --open -w ./real-board
```

## 模型和宿主

工作台在本机运行，浏览器连接 `127.0.0.1`。项目文件、工单和本地计算都在当前电脑上。日常单机开发直接使用浏览器即可，桌面快捷方式也能启动相同服务。另装窗口程序不会改变远端推理速度。需要定时处理工单时，可单独运行 `watch`。使用外部模型前请确认允许发送的工程内容。

从 [桌面 MCP 接入](desktop.md) 或 [按成员配置模型 API](models.md) 选择一种起点。`new layout --profile lab` 给新成员选择已注册的 `lab` 配置。`bind layout host` 让已有成员回到宿主模式。使用和项目相同的 `-w` 路径。

- **本地工具**由 22 岗共享，包括求解器、规则检查与生成器。查看 [30 项工具的方法、输出和适用范围](../../edgewright/solver_catalog.py)。工作台的普通运行按钮只执行本地工单。
- **按绑定调用模型**可用 `run --model bound --max-turns 1`。工作台用 `serve --enable-models --open` 启动，然后打开具体研判单，确认单次调用。返回值仍需复核。

- **宿主领取**。MCP 通过 `ew_company` 执行 status、architect、staff、new、wish、propose、schedule、put、assign、run、show 等。`ew_company_claim` 只领取绑定 `host` 的就绪研判工单。`ew_company_heartbeat` 续期。`ew_company_complete` 提交文字建议。不要写入日志或分享 token。命令行也可 `claim --json`，通过 `EW_TOKEN` 和 `complete RUN_ID answer.txt` 回传。过期、重放和错误凭据被拒绝。
- **按需调用 Codex**。本机需有已登录且支持所用参数的原生 Codex CLI。`run --model codex --max-turns 1` 额外允许调用一次模型，兼容默认 `host` 和显式 `codex` 工单，或 `serve --enable-codex --open` 后在指定工单里逐次授权。会把对应工作包发给模型服务并消耗额度，先检查内容能否离开本机。独立临时目录、只读沙箱、关闭子代理，模型返回始终进入待复核。运行失败后查看工单再决定是否重试。
- **结构化交接**。可提交 `{"advice":"依据与缺项","proposal":{"source":"board","value":{...}}}`。只有用户在 UI 检查差异、选择采用，或执行 `adopt ID --expected RUN_ID --previous 当前输入摘要`，才更新输入。出现旧版本冲突时重新读取。采用提案不会写 EDA、购买物料或触发发布。

## 存储与复现

所有状态保存在工作区 `.edgewright/company/`。备份时停服并复制整个目录。`team.sqlite` 保存人员、笔记、输入、任务、事件和运行记录。`runs/<id>/packet.json`、`result.json` 和源文件为版本化交接。`previews` 保存原生图页，`projects` 存放工作台新建的独立项目。包含私有设计数据，默认被 Git 忽略。仅在信任的本地目录使用，文件摘要防止意外漂移，不能对抗控制本机和数据库的人员。

调度用 SQLite 事务和唯一索引防止多人抢同一任务或共享资源。仅接受既有前置任务，因此依赖不会成环。上游执行失败会阻塞下游。工程检查报错仍可作为证据流向测试、审查。工具和工单的互斥不能阻止第三方直接编辑源文件。使用前请保留可恢复工程副本。

```bash
python -m unittest discover -s tests -q
python scripts/verify_examples.py all
python scripts/verify_modules.py all
# 可选，需要 mcp>=1.28,<2 或 Playwright 与本地 Chromium
python scripts/verify_company_mcp.py
python scripts/verify_workbench.py --browser PATH_TO_CHROME --output ./checks
python scripts/verify_model_ui.py --browser PATH_TO_CHROME
python scripts/verify_reports.py --browser PATH_TO_CHROME
```

[开发计划](plan.md) · [原生 CLI 测试与边界](lceda.md)
