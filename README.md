<h1 align="center">EdgeWright · 开物</h1>

<p align="center">
  <strong>一个人组建硬件研发团队 · 嘉立创 EDA 专业版工作台</strong><br>
  由你担任 CEO，按需组建原理图、Layout、结构、射频、固件、采购、测试等团队。
</p>

<p align="center">
  <a href="https://github.com/donghuixin/EdgeWright/stargazers"><img src="https://img.shields.io/github/stars/donghuixin/EdgeWright?style=flat" alt="GitHub stars"></a>
  <a href="https://github.com/donghuixin/EdgeWright/commits/main/"><img src="https://img.shields.io/github/last-commit/donghuixin/EdgeWright" alt="最近提交"></a>
</p>

<p align="center">
  <a href="docs/company/README.md">硬件一人公司</a> ·
  <a href="docs/company/lceda.md">嘉立创 CLI</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="example/README.md">可穿戴案例</a> ·
  <a href="#从编辑器自动复核">MCP 自动复核</a> ·
  <a href="#跨域设计引擎">跨域设计引擎</a> ·
  <a href="#运行两个改版检查">接口与装配示例</a> ·
  <a href="skills/mainboard-pcb/layout-review.md">布局布线复盘</a> ·
  <a href="videorecord/">窗口录制</a> ·
  <a href="videocut/">视频剪辑</a> ·
  <a href="SKILL.md">Skill 入口</a> ·
  <a href="#star-history">Star History</a>
</p>

## 先开一个硬件项目

在仓库根目录双击 Windows 的 [EdgeWright.cmd](EdgeWright.cmd)，或使用 Python 3.11+ 运行以下命令。工作台和离线算例只用标准库。初次可直接选择空白项目、单人布局、结构与布局双人协作、22 岗联调。

```bash
python -m edgewright serve --open -w ./my-board
```

![EdgeWright 设计工作台](docs/company/workbench.png)

输入需求后可调整参与岗位。导入设计输入后，点「排程」选择实际检查，点「运行就绪工单」并行计算。在工序图中查看依赖，点击工单核对证据。自动执行的本地工具与需另行授权的模型研判分开。用户掌握采纳、验收和 EDA 写入决策。

[组队、模型和示例](docs/company/README.md) · [嘉立创 EDA CLI](docs/company/lceda.md) · [Orca 源码对照](docs/company/orca.md) · [开发计划](docs/company/plan.md)


## 参赛演示 · BLE 记录器改版复核

**#嘉立创EDA AI生态热身赛**

把发射功率提高 4 dB，链路余量增加了，电池还能撑满 120 小时吗？[观看 72 秒操作实录](https://github.com/donghuixin/EdgeWright/releases/tag/demo-v1) · [目标验收表与逐项命令](docs/acceptance.md) · [本次运行记录](docs/demo-session.txt)

<details>
<summary>在本页观看完整静音回放，或下载 1080p 视频</summary>

![BLE 记录器预算、配针和嘉立创 EDA 快照复核](docs/media/EdgeWright-demo.gif)

[下载 1080p MP4](https://github.com/donghuixin/EdgeWright/releases/download/demo-v1/EdgeWright-demo-1080p.mp4) · [视频简介与章节](docs/demo.md)

</details>

安装 Git 和 Python 3.9+ 后，在终端执行以下命令。三个案例只用标准库，下载后可离线运行。系统若使用 `python3`，请替换最后一行的 `python`。

```sh
git clone https://github.com/donghuixin/EdgeWright.git
cd EdgeWright
python scripts/verify_examples.py all
```

| 单独运行 | 预期结果 |
|---|---|
| `python scripts/verify_examples.py budget` | 基准 8 项通过，改版检出 6 项超限，续航从 163.2 h 降至 113.7 h。 |
| `python scripts/verify_examples.py mating` | 找到柔性板上接反的 SCL、SDA，在临时副本修正后 4 对触点全部匹配。 |
| `python scripts/verify_examples.py lceda` | 嘉立创 EDA 合成快照缺少发射功率时拒绝更新，原状态不变，补回字段后复核通过。 |
| `python scripts/verify_modules.py all` | 核对电路蓝图静态检查、三维锚点配准、锁定件事务回滚，以及 `power-analog`、`embedded`、`highspeed-hdi` 三个按需模块（详见 [MCP 服务与模块化面板说明](docs/mcp-studio.md)）。 |

三个案例会主动引入故障。验收脚本核对诊断、数值与恢复结果，全部符合预期时输出 `All 3 examples passed.` 并返回 `0`。视频展示的是合成输入上的真实命令执行，未连接在线编辑器，预算结果仍需实测。

## 连接器移动 2.6 mm，外壳还能装上吗？

一台可穿戴研究设备里，传感器柔性板从主板背面绕过底边，伸入前腔。主板改到 v33 后，板对板连接器 CN1 向板边移动了约 **2.6 mm**。把柔性板跟着平移，末端就会伸出底壳。USB 也上移了约 **1.6 mm**，开孔需要重新核对。

| 六层主板 · 17.0 × 34.3 mm | 整机装配 · 主板、电池、柔性板与外壳 |
|:---:|:---:|
| ![主板布局布线和叠层](docs/media/04_mainboard_pcb.gif) | ![整机装配顺序](docs/media/07_assembly.gif) |

EdgeWright 帮你追踪一次改动会影响哪些部件、哪些结论还能沿用、哪些检查需要重做。这个案例里，可以先用三个固定器件对齐新版 STEP，再单独检查 CN1 和 USB，最后比较调整柔性板长度与修改底壳的代价。两种方案都要复核传感器窗口和装配余量。[查看项目规格与改版记录](example/README.md)

## 快速开始

在终端里按使用的客户端选一条命令，保留整个仓库的目录结构。

**Codex**

```sh
git clone https://github.com/donghuixin/EdgeWright.git ~/.agents/skills/edgewright
```

**Claude Code**

```sh
git clone https://github.com/donghuixin/EdgeWright.git ~/.claude/skills/edgewright
```

新开会话，在 Codex 输入 `$edgewright`，在 Claude Code 输入 `/edgewright`，接上你的任务。例如：

> 我要做一台白天佩戴的 BLE 记录器，连续采集 PPG，断连时写入 TF 卡。先帮我问清续航和采样需求，算出平均电流上限与缓存容量，再列出需要提供的器件手册。

> 主板换版了。请用两侧网表检查连接器，用固定器件对齐新版 STEP 和旧外壳，列出必须复核的开孔、弯折区和传感器位置。

开始新设计时，助手会引导你[配置嘉立创 EDA 或 KiCad 的 MCP](https://github.com/donghuixin/low-power-iot-hardware-design/blob/main/references/11-eda-mcp-setup.md)。直接操作编辑器需要相应服务和权限。方案讨论、已有文件评审和下面两个示例都可以离线进行。

## 从编辑器自动复核

打开嘉立创 EDA 专业版的 PCB 或原理图页，或 KiCad 10 的 PCB，直接告诉 EdgeWright：

> 请读取当前工程，沿用上次的设计目标，检查这次换料和 USB 移位影响了哪些预算。缺少的工况先查项目资料，再问我。

助手通过 MCP 只读获取位号、规格、器件属性和 PCB 坐标，识别阻容值并保存参数来源。首次确认电路用途后，后续改版沿用绑定关系。例如更换一阶滤波器的电容后，工具会重算等效噪声带宽和信噪比。移动接口后，会按开孔基准复核单边间隙。用户可以直接用自然语言补充续航、传输距离等目标，无需填写 JSON。

需要持续复核时，在助手中说“每 5 秒检查一次当前 PCB”。独立监听进程会轮询 MCP，发现采集字段变化后重新计算。仅能访问助手内置连接时，由助手在每次工程修改后重新读取。[接入方式、提取范围与命令](docs/eda-sync.md)

## 跨域设计引擎

**把发射功率提高 4 dB，电池还能撑 120 小时吗？** 用同一份工况文件记录发射档位和对应电流，就能同时看到通信收益和供电代价。工具也会检查每条模拟通道的噪声、整机间隙、开孔偏差与柔性板弯折半径。

在仓库根目录用 Python 3.9+ 运行，只需标准库。

```sh
python3 scripts/design_review.py example/design-v1.json
python3 scripts/design_review.py example/design-v2.json --baseline example/design-v1.json
```

第二条命令演示一次有意引入问题的改版。除了提高发射档位，还将前端等效噪声带宽扩大到 4 kHz，移动 USB 并缩短弯折段。以下为合成计算结果。

| 检查 | 基准版 | 改版 | 目标 |
|---|---:|---:|---:|
| 链路余量 | 13.26 dB | 17.26 dB | ≥ 10 dB |
| 估算续航 | 163.2 h | **113.7 h** | ≥ 120 h |
| 峰值负载下输入电压 | 3.040 V | **2.992 V** | ≥ 3.000 V |
| 输入等效噪声 | 0.672 µV RMS | **1.205 µV RMS** | ≤ 0.9 µV RMS |
| 信噪比 | 43.45 dB | **38.38 dB** | ≥ 40 dB |
| 电池方向间隙 | 0.40 mm | 0.40 mm | ≥ 0.25 mm |
| USB 开孔单边间隙 | 0.35 mm | **−0.05 mm** | ≥ 0.20 mm |
| 柔性板弯折半径 | 2.446 mm | **1.810 mm** | ≥ 2 mm |

工具会标出 6 项超限并返回 `1`。加 `--json` 可读取结构化结果，加 `--watch` 可在当前 JSON 每次保存后自动复核。改版时 Skill 会引导更新设计输入，报告余量变化、删除项、放宽的门限和建议复测的项目。[字段、公式和适用范围](docs/design-review.md)

## 运行两个改版检查

在克隆后的 `edgewright` 根目录运行。两个示例使用**合成数据**，可以独立复现检查方法。案例工程的原始坐标、逐针定义和生产文件未公开。

### 1. 两块板的网络名都对，引脚也对吗？

```sh
python3 skills/schematic-capture/scripts/check_mating.py example/mating.json
```

[四针示例](example/mating.json)特意交换了柔性板上的两根信号线。脚本按物理配对表检查两端，预期返回码为 `1`，并指出两处错误。

```text
flex.3: expected SCL, got SDA
flex.2: expected SDA, got SCL
```

在副本中将 `flex` 的 2 脚改成 `SDA`、3 脚改成 `SCL`，再次运行应得到 `Matched 4 contact pairs.`。实际项目请用两份网表和独立确认的接口定义。[输入格式与检查范围](skills/schematic-capture/SKILL.md)

### 2. 主板换了坐标系，哪些器件真的移动了？

```sh
python3 -m pip install numpy
python3 skills/assembly-check/scripts/align_by_refdes.py example/assembly-pairs.json --anchors A B C
```

[坐标示例](example/assembly-pairs.json)包含整体旋转和平移。脚本只用 A、B、C 拟合，输出变换矩阵和每个位号的偏移。CN1 偏移 **2.600 mm**，USB 偏移 **1.600 mm**。要判断是否干涉，还需把器件包络、方向和装配公差放回外壳模型中核对。[装配复核方法](skills/assembly-check/SKILL.md)

## 从使用场景到回板测试

当设备同时采样、写卡和发射时，同一段工作时序会影响续航、复位风险和传感器读数。[主 Skill](SKILL.md) 让助手把每个目标对应到工况、计算依据和验收方法，改版时沿着这些关系复核。

| 设计问题 | 设计阶段需要的依据 | 回板后怎么查 |
|---|---|---|
| 电池能撑一天吗？ | 可用容量、各状态电流与持续时间 | 在电池端记录完整工作周期并积分 |
| 写卡时发射会复位吗？ | 电池末期电压、峰值负载、供电路径阻抗和复位门限 | 同步采集负载事件、电源轨和复位信号 |
| 蓝牙发射会干扰 PPG 吗？ | 光学窗口、模拟回流、天线位置和采样时序 | 固定光学条件，对比无线静默与发射时的原始读数 |
| 断连期间会丢数据吗？ | 采样率、帧长、最长离线时长和有效吞吐 | 比较缓存峰值、帧序号与恢复上传时间 |

### 七个阶段

| 阶段 | 主要产出 |
|---|---|
| [需求与构思](skills/concept-sketch/SKILL.md) | 可核验的需求表，系统、佩戴结构与外观草图 |
| [原理图](skills/schematic-capture/SKILL.md) | 模块设计注解、电源状态和跨板逐针核对表 |
| [主板 PCB](skills/mainboard-pcb/SKILL.md) | 锁定件、叠层、[高密度布线与过孔预算](skills/mainboard-pcb/high-density-routing.md)、版本化 STEP |
| [柔性板](skills/flex-pcb/SKILL.md) | 真实板厚、补强与弯折区域、回流路径 |
| [外壳 CAD](skills/enclosure-cad/SKILL.md) | 器件包络、开孔、壁厚与间隙 |
| [装配复核](skills/assembly-check/SKILL.md) | 基准残差、位号偏移、干涉与改版清单 |
| [仿真与验证](skills/sim-verify/SKILL.md) | 逐通道对照试验、验收指标和待测项 |

<details>
<summary>展开查看其余六张过程动图</summary>

| 从需求到电路 | 从结构到感知 |
|:---:|:---:|
| ![拆解用户需求](docs/media/01_wish.gif) | ![系统、佩戴与外观草图](docs/media/02_concept.gif) |
| 需求拆解 | 系统与结构构思 |
| ![分模块绘制原理图](docs/media/03_schematic.gif) | ![柔性板绕过板边](docs/media/05_flex_bend.gif) |
| 原理图与设计注解 | 传感端柔性板弯折 |
| ![外壳建模示意](docs/media/06_shell_cad.gif) | ![六路感知通道及示意波形](docs/media/08_sensing.gif) |
| 从成品模型反推的建模步骤 | 传感器位置与示意波形 |

动图基于案例工程整理。外壳建模过程为重建示意，感知波形用于说明通道用途。实物性能需结合对应版本的测试记录判断。

</details>

## 工具与路线

仓库提供设计流程、检查清单和 Python 工具。按需使用 NumPy 做坐标对齐、OCP 读取 STEP、Blender 处理网格与弯折。轮廓提取还需 Pillow 和 scikit-image。

后续计划包括嘉立创 EDA 工程写入、与 TraceSurgeon 的局部重布线联动，以及附原始测试记录的更多整机案例。

- [low-power-iot-hardware-design](https://github.com/donghuixin/low-power-iot-hardware-design) 提供低功耗选型、功耗预算、布局布线与调试细则。
- [TraceSurgeon（游刃）](https://github.com/leeechsh/TraceSurgeon) 关注约束驱动的局部重布线与版图求解。
- [easyeda-agent](https://github.com/zhoushoujianwork/easyeda-agent) 展示了嘉立创 EDA 自动化、保存后回读和案例复核的实践。

## 从电路复核到工程视频

[完整原理图和器件布局](videocut/circuit-video-studio/references/full-project.md)按页核对多单元器件和每个板上位号。支持原理图逐页回放、双面落位、按位号查图和保存后坐标复核。

1. [布局布线复盘](skills/mainboard-pcb/layout-review.md)从主器件与卫星器件、BGA 扇出、分组走线与回流讲到跨 EDA 验收。用 [routing_review.py](scripts/routing_review.py) 检查通道容量、分层线长、孔跨和铜区记录。
2. [VideoRecord](videorecord/) 采集指定编辑器窗口或登记已有截图，原件与校验记录保存在本地项目中。
3. [VideoCut](videocut/) 将原理图逐笔绘制、PCB 局部实图、Blender 环绕、网络高亮和单层直流示例插入[同一条节拍时间线](videocut/circuit-video-studio/references/studio.md)，也可以按文案组装多模板长片。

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
