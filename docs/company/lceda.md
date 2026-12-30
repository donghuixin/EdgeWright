# 嘉立创 EDA 专业版与 EdgeWright

有两个入口。终端透传覆盖本机官方 CLI 的完整命令面。团队和桌面使用受限的原生操作，按工程、文档、快照和回读管理变更。旧版浏览器扩展的 `easyeda` 守护进程不参与此链路。

## 配置与探测

在仓库根目录运行。Python 3.11+。程序查找 `PATH` 和常见安装目录。自定义路径在 PowerShell 中设置 `$env:EDGEWRIGHT_LCEDA_EXE = 'E:\Program Files\lceda-pro\lceda-pro.exe'`。请使用自己的安装路径。以 [嘉立创 EDA CLI 文档](https://prodocs.lceda.cn/cn/api/guide/cli.html) 和本机 `--help` 为准。

```powershell
python -m edgewright eda -- --help
python -m edgewright eda -- doctor
python -m edgewright eda -- session list
python -m edgewright eda -- doc api --search getRatlines
python -m edgewright eda -- doc api --class-name PCB_Document --method-name getRatlines
python -m edgewright eda -- doc format --class-name TPreference
python -m edgewright eda -- format validate --file ".\board\pcb\PCB1.epcb2"
```

`eda --` 后的参数原样交给官方程序，包括未知的新命令。直接继承标准输入、输出、错误输出和退出码，不经 shell 拼接。能传递未来版本的参数。这个入口具有真实编辑器的能力，不受工作台只读设置和工单权限约束。只在本人终端执行自己审核过的命令。无法仅凭退出码判定工程操作成功。除外层 `ok`，还应检查 `value` 内的业务状态。特别留意 `format validate` 的 `value.ok` 和 `value.summary.error`。

| 官方命令覆盖 | 操作 |
|---|---|
| activate、open、stop、doctor | 启动和诊断。避免在有未保存编辑的机器上 stop |
| session list / close / abort | 只关闭自己新建并确认已保存的测试会话 |
| mode query / switch | 查询或切换模式。临时工程优先 open --mode offline |
| invoke、functions | 运行已注册函数或脚本，读取能力清单 |
| extension install / uninstall / set-status | 扩展生命周期，只开放给终端使用者 |
| doc api / external / format、--search | 按当前安装版发现 API、外部扩展和文件格式 |
| format validate | 检查完整记录流。宽松模式的警告不得当成严格通过 |
| --mcp stdio / http | 向官方程序转发流，不在 Web 端开放任意脚本 |

```powershell
# 建议使用隔离的项目副本。每次 open 都会创建新会话
$r = python -m edgewright eda -- open --headless --mode offline --path "E:\lab\copy\sample.eprj3" | ConvertFrom-Json
if (-not $r.ok -or -not $r.value.sessionId) { throw 'open failed' }
$sid = $r.value.sessionId
python -m edgewright eda -- invoke --session $sid --code 'return await eda.dmt_Project.getCurrentProjectInfo()'
# 只在确认该测试会话用完后关闭
python -m edgewright eda -- session close --session $sid
```

长脚本可用 `--code-file path.js`，或通过 `--code-file -` 从标准输入传递 UTF-8。CLI 超时可能只停止等待，编辑器仍在执行。发生超时请先回读，不要自动重复写入。

## 工作台和 MCP

1. 读取会话清单，显式选中目标，读取文档树。支持有板子节点和独立导入的 PCB、图页。切换文档后等待编辑器就绪，再次核对 UUID。
2. 同步活动页快照到本项目输入 `page` 或 `pcb`。一份工作区每类只保留一份当前输入。更换页会让依赖这份输入的交付失效。过去运行的工作包仍可追溯。如需并行处理多页，用独立输入名归档。
3. 批量归档后，对原理图图页派 `page_review`，对布线前的 PCB 派 `placement_review`。布局复核记录器件位置、焊盘和待布线飞线。完成走线后再派 `pcb_review`，核对飞线和带网名的直线段。原生 ERC、DRC、含弧走线、叠层与时序各自验证。
4. 用户检查目标并明确提交补丁，才能通过受控入口写画布。核对项目只读配置、锁定位号、快照指纹和回读。位移、走线和过孔使用 mm，原理图采用编辑器坐标。快照覆盖所采集的器件、引脚、线段、过孔、铺铜信息或图页标注，不能替代整工程备份。工作区互斥只保护通过 EdgeWright 进入的并发操作。手动编辑和外部脚本仍可能并发。
5. 原生 PCB 使用命令组。位移可回退，包含增线、增孔的事务不提供位移式撤销。原理图操作可能部分生效。失败后先回读，必要时用工程副本还原。撤销与显式保存分开。实际 ERC、DRC、飞线清单、制造文件与实物独立验收。内置检查不签发生产文件。
6. 通过 `ew_lceda_cli` 查询和同步，写入使用 `ew_lceda_apply_pcb` 或 `ew_lceda_apply_schematic` 并传 `session_id` 与 `expected_hash`。可用 `EDGEWRIGHT_LCEDA_TRANSPORT=stdio` 为原有 Studio 脚本工具选择官方 MCP 传输。新团队会话入口使用原生 CLI。`python scripts/verify_company_mcp.py` 可验证宿主协议，加 `--session` 可只读测试指定活动页。

工作台与桌面 MCP 在同一团队工作区执行布铜补丁时，都会检查归档的原理图、PCB 基线和对应签收。布局位移可以先进行。以当前基线新增铜、孔或铺铜前，核对各图页与布局并完成签收。修改原理图后，使用新版工程重新归档再复核。终端透传和独立编辑器操作按各自接口执行。 [工序规则与复盘](delivery-workflow.md)

PCB 补丁示意，坐标仅用于测试副本。

```json
{"add_tracks":[{"net":"EW_PROBE","layer":1,"x1_mm":0,"y1_mm":0,"x2_mm":6.35,"y2_mm":0,"width_mm":0.254}],"add_vias":[{"net":"EW_PROBE","x_mm":6.35,"y_mm":0,"hole_mm":0.3,"diameter_mm":0.6}]}
```

图页补丁示意。线与标识创建后按回读几何校验。编辑器可能合并线组和反转线段方向。折点检查不能证明网络电气正确。

```json
{"annotations":[{"x":0,"y":0,"text":"3V3"}],"wires":[{"points":[[100,100],[180,100],[180,70]],"net":"VCC_3V3"}],"net_flags":[{"kind":"Power","net":"VCC_3V3","x":100,"y":100}]}
```

## 已验证边界

Windows，嘉立创 EDA 专业版 4.1.140.8cc86230。独立离线测试会话完成建板、切换图页、原理图注释和导线、电源标识、PCB 走线与过孔、保存、关闭、重开、坐标与网络回读、ERC 及 DRC/飞线查询。原生保存的样本在严格校验时发现 PCB 默认显示与偏好字段缺 4 处、图页文字缺 strikeout。仅在一次性验证副本上补足显示字段后，两个文件严格检查均为 0 错误，图页仍有 1 条配套记录警告。未改动用户工程，也没有对产品内的源文件做自动修补。

使用另一个多层板副本实测只读快照。未对已有用户会话执行扩展安装、全局模式切换、关闭服务、自动布线、制造下单等操作。透传能力和每项命令的现场验证范围应分别看待。
