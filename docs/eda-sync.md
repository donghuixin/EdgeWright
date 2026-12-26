# 从立创 EDA 和 KiCad 自动同步设计参数

打开目标板后，可以直接说「用 EdgeWright 复核当前工程，重点看模拟前端和 USB 开孔」。助手负责读取、登记和复核。已知的设计意图从项目资料和对话中取，缺少时只问会影响判断的事项。例如「R7、C3 是这一路唯一的一阶低通吗？」或「装壳后 USB 中心允许偏移多少？」。

## 选择接入方式

按[安装教程](https://github.com/donghuixin/low-power-iot-hardware-design/blob/main/references/11-eda-mcp-setup.md)配置嘉立创 EDA 专业版桌面端或 KiCad 10 + HackInvent/kicad-mcp v0.3.1。脚本只调用读取接口，不会保存或更改 EDA 工程。每个工况在用户项目目录运行，各命令中的脚本路径按安装位置替换为绝对路径。

### 助手已有 MCP 连接

1. **嘉立创 EDA**。调用 `LCEDA-Pro.help`，再通过 `LCEDA-Pro.call` 的 `session.list` 选择目标活动窗口。读取 [read_lceda.js](../scripts/read_lceda.js) 原文作为 `invoke` 的 `input.code`，`input.session` 使用实际会话 ID。将返回的完整对象交给下面的标准输入。只读取当前 PCB 或当前原理图页，切换图页时使用独立状态。
2. **KiCad**。依次调用 `get_board_info`、`list_footprints`、`get_bom`、`get_board_stackup`，再调用 `get_board_info`。BOM 参数用 `grouped=false`、`include_dnp=true`、`include_excluded=true`。将各返回对象按工具名汇总，第二次板卡信息放在 `get_board_info_after`。当前适配器覆盖 PCB 编辑器。
3. 由助手将上述工具结果直接序列化并通过标准输入传给脚本，避免将器件字段拼接成 shell 命令。完整保留数值和位号。遇到工具输出截断时重新采集。以下两条命令按来源二选一。

```sh
python3 scripts/eda_sync.py lceda --stdin --json
python3 scripts/eda_sync.py kicad --stdin --json
```

此方式仅用 Python 标准库。每轮工程改动后重新调用 MCP，再送入同一个状态文件。宿主转发适用于助手已有连接、独立进程无法访问该编辑器窗口的情况。

### 独立运行和持续监听

使用 `uv` 和 Python 3.11+，脚本声明了所需的 MCP 客户端依赖。终端能找到对应的 `lceda-pro` 或 `kicad-mcp` 时运行：

```sh
uv run --script scripts/eda_sync.py lceda --watch 5
uv run --script scripts/eda_sync.py kicad --watch 5
```

若程序不在 PATH，用 `--server` 指定已安装的可执行文件绝对路径。两个入口分别启动 `--mcp stdio` 和 `serve --transport stdio --read-only`。立创有多个活动窗口时用 `--session` 选择目标。省略 `--watch` 时读取一次。监听每隔指定秒数读取当前编辑器，按采集内容去重，包括尚未保存到磁盘的改动。按 Ctrl+C 停止。连接中断后重新运行，沿用原基准。

## 助手如何同步

- 读取位号、型号、封装、器件值和可用属性。PCB 另读位置、层和旋转角。立创 PCB 的 mil 转换为 mm，原理图坐标不作机械尺寸。KiCad 还读取板厚、层数和器件装配标志。KiCad 的 DNP 器件保留在差异里，跳过其电气参数。立创装配变体需另核 BOM。
- `report.candidates` 列出可识别的阻容，如 `4K7`、`10kΩ`、`100nF`。电容裸码、用途不明的元件保留原值。只有确认了拓扑与用途，才建立下表中的动态绑定。
- 具有明确单位的属性可按[引擎字段](design-review.md)自动映射，如 `radio.tx_dbm`、`EW.analog.AFE1.gain`。也识别 `tx_power_dbm`、`tx_dbm`、`battery_tx_ma`、`radio_frequency_mhz`、`sensitivity_dbm`、`usable_mah`、`eol_v`。同字段多来源时，核对器件后用 `@field` 明确指定。
- 已有工况文件可用 `--seed 文件路径` 导入一次。助手通过重复的 `--input 字段=值` 补充手册、实测或用户目标，按 `--input 'sources.简称=出处和工况'` 记录来源。这些输入及绑定保存到本地状态，后续自动复用。`--unset 字段` 可清除先前的命令行设置。既有工况文件更新后再次导入。
- 首次采集后，助手可以用 `--cached` 仅补齐参数并试算，无需重复传输快照。下次读取工程会重新解析绑定。修改参数前先停止使用同一状态文件的监听进程。

| 绑定示例 | 自动计算与适用条件 |
|---|---|
| `analog.AFE1.source_ohm=@ohm:R1` | 取已确认的等效源电阻 |
| `analog.AFE1.enbw_hz=@rc:R7:C3` | 单极点 RC 低通的单边等效噪声带宽 1/(4RC)，R 用 Ω，C 用 F |
| `analog.AFE1.gain=@gain:R9:R8` | 同相放大器 1 + R9/R8，R9 为反馈电阻 |
| `mechanical.USB_y.offset_mm=@offset:J1:y:10` | 位号原点的 Y 坐标减去 10 mm。须确认与开孔中心同坐标系且封装原点已补偿 |
| `mechanical.battery_z.stack_mm=@stack:5.4:0.2` | KiCad 板厚加电池和胶层，返回各层厚度列表 |
| `radio.tx_ma=@field:U1:battery_tx_ma` | 从指定器件属性取发射时的电池侧增量电流 |

例如用户已经确认 J1 原点与开孔基准的关系，并给出开孔及公差，助手可基于刚采集的 KiCad 快照执行：

```sh
python3 scripts/eda_sync.py kicad --cached \
  --input mechanical.USB_y.kind=opening \
  --input mechanical.USB_y.offset_mm=@offset:J1:y:10 \
  --input mechanical.USB_y.opening_mm=4.4 \
  --input mechanical.USB_y.part_mm=3.2 \
  --input mechanical.USB_y.tolerance_mm=0.15 \
  --input mechanical.USB_y.min_gap_mm=0.2
```

这些尺寸仅为演示。传输距离、任务占空比、实际可用容量、装壳损耗、噪声密度与外壳公差需从对应版本的资料或对话取得。首次只有普通 BOM 时，工具先列器件和缺项，能算的域独立运行。

## 改版与结果

默认本地缓存为工作目录下的 `.edgewright/lceda.json` 或 `.edgewright/kicad.json`，含器件数据。用 `--state 路径` 为不同板卡、图页、工况或新基准指定独立文件。KiCad 以板名识别目标，同名工程须分开存放。首个输入完整且通过的已评估范围用作比较基准，后续改版不会自动覆盖它。报告的 `current` 输入和 `report` 结果均在同一状态文件中。

`--json` 输出预算、来源绑定、器件差异、位移、缺项和超限。单次返回码 0 表示已评估项通过，1 表示超限、工程变化待核或资料不足，2 表示读取或输入错误。项目切换、同名位号、丢失绑定或工具报错时保留最后一份有效状态。检查失败时以本轮错误为准。

自动复核覆盖采集到的字段。仅走线形状、软件时序、外壳文件或实物环境变化，需要重新读取相应资料并更新工况。位号原点的位移不包含三维坐标配准，装配仍按[固定基准与包络复核](../skills/assembly-check/SKILL.md)处理。
