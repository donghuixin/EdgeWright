# EdgeWright 目标验收表

**#嘉立创EDA AI生态热身赛**

一台 BLE 记录器改版后，发射功率上调，柔性板重新配针。送板前先回答三个问题：电池还能撑 120 小时吗？主板和柔性板的时钟、数据引脚对得上吗？如果嘉立创 EDA 快照丢了发射功率字段，能否保留上一次有效状态？

## 安装和运行

安装 [Git](https://git-scm.com/downloads) 和 [Python 3.9 或更高版本](https://www.python.org/downloads/)，在终端执行以下命令。也可下载仓库 ZIP，解压并进入包含 `scripts` 和 `example` 的目录，从第 3 行开始。若系统使用 `python3` 或 `py -3`，请将下文的 `python` 换成对应命令。

```sh
git clone https://github.com/donghuixin/EdgeWright.git
cd EdgeWright
python --version
python scripts/verify_examples.py all
```

这三个案例只用 Python 标准库。下载后可以断网运行，无需安装 EDA、配置 MCP 或提供密钥。脚本会启动仓库里的实际检查程序，在临时目录写入修复副本和同步状态。预期三个案例都显示 `PASS`，整批退出码为 `0`。要复核某一项，可单独运行表内的命令。

## 目标与判据

本次在 Windows、Python 3.11 环境运行。**三项验收均通过，18 项单元测试全部通过。** 表中时间对应演示视频的章节起点，实际数值和退出码可在[本次运行记录](demo-session.txt)中逐行核对。

| 编号 | 验收目标和输入 | 独立运行命令 | 预期结果 | 实录与代码 |
|---|---|---|---|---|
| 01 | 比较 [v1](../example/design-v1.json) 与 [v2](../example/design-v2.json)，同时检查通信、供电、模拟前端和结构 | `python scripts/verify_examples.py budget` | 基准 8 项通过。改版有 5 项输入变化、6 项由通过变为超限。链路余量从 13.26 增到 17.26 dB，续航从 163.2 降到 113.7 h，低于 120 h。USB 单边间隙从 0.35 降到 −0.05 mm。 | 00:06 · [设计评审](../scripts/design_review.py) |
| 02 | 根据[物理配对表](../example/mating.json)定位柔性板错接，在副本修复并复查 | `python scripts/verify_examples.py mating` | 指出 flex.3 应为 SCL、flex.2 应为 SDA。对调两脚网络后，4 对触点全部通过，源文件不变。 | 00:21 · [逐针对照](../skills/schematic-capture/scripts/check_mating.py) |
| 03 | 用[嘉立创 EDA 格式的合成快照](../example/lceda-radio.json)回放改值、丢字段与恢复 | `python scripts/verify_examples.py lceda` | U1 发射功率从 0 改到 −8 dBm，余量从 13.26 降至 5.26 dB，低于 10 dB。缺失 `tx_dbm` 时拒绝更新，状态文件逐字节不变。补回 0 dBm 后复核通过。 | 00:43 · [只读同步](../scripts/eda_sync.py) |

**如何判断异常是否处理正确？** 下列底层命令直接运行故意接反的样例，应返回 `1`，同时打印两条诊断。紧接着运行案例 02 可看到修复和复查结果。

```sh
python skills/schematic-capture/scripts/check_mating.py example/mating.json
python scripts/verify_examples.py mating
```

```text
flex.3: expected SCL, got SDA
flex.2: expected SDA, got SCL
```

本例中，底层程序返回 `0` 表示检查通过，`1` 表示发现设计问题，`2` 表示输入异常。验收脚本还会核对输出和状态。只有预设故障被正确检出、预期的恢复步骤通过，案例才算通过。任一不符均应检查命令输出和输入版本。

## Agent 判读验证

三组测试全部通过，是否就能放行改版？[模型验证记录](agent-validation.md)提供使用的模型标识、输入、命令、原始回答和判据。宿主运行脚本，由模型根据实际输出判断工程风险。

## 完成范围与复查

- **已覆盖**　上述三条离线流程。[本次终端记录](demo-session.txt)保留命令、输出和退出码。[演示视频和章节](https://github.com/donghuixin/EdgeWright/releases/tag/demo-v1)可与表中时间对照。
- **验证边界**　输入均为合成数据，续航和链路为模型估算。案例 03 通过 `lceda --stdin` 回放，没有连接桌面编辑器或写回 PCB。真实工程仍需核对输入、做电气和装配检查，并通过实物测试确认续航与无线性能。
- **进一步复查**　在仓库根目录执行 `python -m unittest discover -s tests -v`，预期末行 `OK`。另见[预算公式和单位](design-review.md)、[连接编辑器的单独配置](eda-sync.md)与[提交历史](https://github.com/donghuixin/EdgeWright/commits/main/)。
