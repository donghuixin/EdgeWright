# EdgeWright MCP 服务、Studio 面板与按需功能模块

本文说明如何在支持 MCP 与 MCP App 的客户端中接入 `EdgeWright` 服务端、使用侧边栏面板（`ui://edgewright/studio.html`），以及按任务启用 `embedded`、`power-analog`、`highspeed-hdi` 三个功能模块并执行嘉立创 EDA 专业版受控读写。

## 1. 启动与插件加载

仓库根目录已包含标准 `plugin.json` 与 `mcp_config.json`，通过 `bin/edgewright-server` 启动 `edgewright_mcp/server.py`（优先使用 `uv run --script` 自动解析 Python `>= 3.11` 与 `mcp>=1.28,<2`）。

离线标准库功能验收无需启动桌面编辑器或安装第三方包，直接在仓库根目录运行：

```sh
python3 scripts/verify_examples.py all
python3 scripts/verify_modules.py all
```

两条命令均返回 `0`，分别核对原有的三组改版预算/配针/只读同步案例，以及新增的蓝图检查、三维配准、锁定件事务回滚和三套垂直模块用例。

## 2. 常驻核心工具（`core`）

默认仅激活常驻核心能力，保持上下文精简：

| 工具名 | 作用 | 安全与验收边界 |
|---|---|---|
| `ew_studio` | 打开或刷新 `EdgeWright Studio` 侧边栏面板 | 只读汇总模块开关、快照指纹、锁定件与台账完整性 |
| `ew_modules` | 启停功能模块、切换只读复核锁 `review_only`、登记 `locked_refs` 与板层数 | 状态原子保存至项目 `.edgewright/config.json` |
| `ew_blueprint_check` | 写画布前的电路蓝图静态电气检查 | 拦截耐压超限、开漏/I2C 漏接上拉、悬空输入与跨板配针错位，并核算常开分压睡眠漏流 |
| `ew_budget_review` / `ew_eda_sync` | 执行供电续航、链路余量、模拟前端噪声/SNR 与结构公差预算及基准回归比对 | 丢失已绑定编辑器字段时拒绝覆盖原状态文件 |
| `ew_check_mating` / `ew_align_step` / `ew_routing_review` | 跨板连接器逐针核对、三维 STEP 锚点刚体配准、版图网络组与走廊统计 | 几何与配准证据，不替代原生电气 DRC |
| `ew_lceda_snapshot` | 通过 `lceda-pro --mcp stdio` 采集当前打开的原理图页或 PCB 快照 | 记录 `(project, document)` 与 `snapshot_hash` 基线指纹 |
| `ew_lceda_apply_schematic` / `ew_lceda_apply_pcb` | 受控写入原理图注解/连线或 PCB 器件位移/走线/过孔/铺铜重建 | 强制核对基线哈希、拦截锁定器件移动、同会话回读坐标与引脚连通集合，写入 SHA-256 台账 |
| `ew_lceda_undo` / `ew_ledger_verify` | 单步回退最近一次 PCB 事务、校验 `.edgewright/ledger.jsonl` 哈希链 | 若回退前检测到未经记录的手工改动则停止回退，避免误覆盖人工修改 |
| `ew_lceda_signoff` | 调用嘉立创 EDA 原生 ERC / 详细 DRC 与剩余飞线查询 | 以原生 `0` 错误、`0` 未连接飞线为准并记入台账 |

## 3. 三个按需启用的功能模块

通过 `ew_modules(enable=[...])` 或在 `EdgeWright Studio` 侧边栏点击开关启用（也可使用 `plugins/` 目录下的独立子插件包）：

1. **`power-analog`（电源模拟核算与双层板）**
   - `ew_pinout_footprint_check`：对比手册引脚表文本与封装图提取结果，零分歧后按 IPC-7351 计算焊盘与散热焊盘钢网分窗；
   - `ew_interval_verify`：分压、LDO 压差与结温、电感饱和电流及 MLCC 直流偏压实效容量最坏角区间核算（缺少上下界容差时返回 `unknown`）；
   - `ew_spice_simulate`：调用本机 `ngspice`（未安装时显式采用解析方程/ODE 回退）复核滤波等效噪声带宽、负载阶跃跌落与上电浪涌；
   - `ew_layout_2layer_plan`：生成带设计注解的原理图分块与双层板接口靠边、主从成簇排布补丁。
2. **`embedded`（MCU 引脚与贴片协同）**
   - `ew_pinmux_solve`：读取 `modules/embedded/mcu_defs/` 中的封装周长引脚定义，按外设方位求解最少飞线交叉分配；
   - `ew_firmware_export`：同步生成 `board_pins.h`、`.dtsi` 与回板基础通道自检代码模板；
   - `ew_smt_bom_cpl_check`：统计基础库/扩展库物料数、提示可归并封装的同值阻容，并按常见编带方向核对 CPL 贴片旋转角。
3. **`highspeed-hdi`（多层车道规划与制造预检）**
   - `ew_corridor_plan`：计算窄通道均匀截面容量、检查两端排列逆序与每组 `via_budget`；
   - `ew_group_route_plan`：按叠层计算微带/差分阻抗，生成网格扇出、同层同步 45° 车道走线与集中蛇形等长参数；
   - `ew_tracesurgeon_exchange`：导出局部重布窗口并校验 `TraceSurgeon` 返回结果中的锁定车道与八方向几何规则；
   - `ew_fab_dfm_check`：按 2/4/6+ 层工艺档位预检孔径焊环、盘中孔条件、关键信号跨相邻参考面切缝及散热焊盘过孔。
