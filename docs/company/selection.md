# 从打样约束筛选器件

[工作台教程](README.md) · [可运行的 U3 输入](../../example/selection.json) · [本地比较代码](../../edgewright/selection.py)

**选择一个位号，先确定最坏工况，再比较完整订货号。** 元器件工程师负责候选、证据和排除理由。电源、模拟或射频工程师确认工况和裕量，原理图与封装工程师复核引脚、焊盘及可焊性。小项目的同一名工程师可以兼任这些职责。初筛不触发下单、换料或 EDA 写入。

## 试跑一个真实器件案例

在仓库根目录运行以下命令。使用新的项目目录时，第一张工单编号为 1。

```bash
python -m edgewright new components -w ./sensor-selection
python -m edgewright put selection example/selection.json -w ./sensor-selection
python -m edgewright assign components select_parts -w ./sensor-selection
python -m edgewright run -w ./sensor-selection
python -m edgewright show 1 -w ./sensor-selection
python -m edgewright serve --open -w ./sensor-selection
```

在工作台打开「元器件候选选型」，逐条查看数值和判定。已有工程则可以将 `selection` 作为输入交给总架构师排程。替换同一输入后重算会更新依赖项。多个位号需分别建输入，例如 `put selection-u4 u4.json`，随后使用 `assign components select_parts --input selection-u4` 手动指定。

**示例条件**　假设一块低压传感小板的 U3 引脚实到电压为 1.75–1.85 V，设计要求供电范围两侧至少各留 0.05 V。环境温度为 −20 至 50 °C。主动转换且串行总线空闲时，电流限值为 250 µA，再留 20 µA 裕量。板厂可做 TI DRV 六引脚 WSON 回流贴装。以上条件是教学输入，未在实板上测量。

| 完整订货号 | 对照依据 | 初筛结果 |
|---|---|---|
| [TMP117AIDRVR](https://www.ti.com/product/TMP117/part-details/TMP117AIDRVR) | [TMP117 Rev D 第 6.3、6.5 节](https://www.ti.com/lit/ds/symlink/tmp117.pdf#page=5)列出 −55 至 70 °C 下 1.7–5.5 V 工作区，以及指定转换条件下 220 µA 上限 | 电压下侧裕量 1.75 − 1.70 = 0.05 V，恰好达到要求。电流裕量 250 − 220 = 30 µA。进入复核 |
| [TMP116AIDRVR](https://www.ti.com/product/TMP116/part-details/TMP116AIDRVR) | [TMP116 Rev A 第 6.3、6.5 节](https://www.ti.com/lit/ds/symlink/tmp116.pdf#page=4)规定最低供电 1.9 V。示例按订货页与电气特性较窄的 −55 至 125 °C 范围填表 | 引脚电压最低点比器件下限低 0.15 V，排除。超出规定工作区时，不能拿该器件的转换电流参数作为匹配证据 |

两个订货页均列出 DRV 封装、生命周期和回流信息。示例只记录核对时的页面数据，无实时库存或报价。仿照此输入填表时，请锁定实际采用的手册修订版和工艺文件。页面可能随厂商更新。

**下一步复核**　样例不验证测温精度、数字逻辑阈值、I²C 上拉、引脚排列、自热或回流曲线。以 TMP117 为例，其 DRV 精度指标带有平均次数、采样周期、裸焊盘处理和总线电平等条件，见[第 6.5 节](https://www.ti.com/lit/ds/symlink/tmp117.pdf#page=6)。测温精度若属于验收要求，应另录对应工况与保证值。订货页的峰值温度也不能直接当作板厂炉温设定。

## 如何填写自己的候选表

每份输入代表一个位号和一组工况。针对电压、温度相互耦合的器件，选取同一工作区内的边界。不同负载、休眠模式、通信速率或温度区间应分别核对，不能把两条曲线上最有利的值合并成一项保证。

| 字段 | 填写规则 |
|---|---|
| `reference`、`packages`、`process` | 位号、可接受的封装标识数组、可用工艺。尽量包含厂商封装代码、尺寸和引脚数，按原文匹配 |
| `operating_conditions` | 至少一项工况。自定义键，例如 `vdd`。每项填 `min`、`max`、`unit`，可选 `label` 和非负 `reserve`。裕量与原指标同单位，两侧各检查一次 |
| `criteria` | 可选的其他关键指标。每项指定唯一 `field`、`op`、`limit`、`unit`、`when` 和可选 `reserve`。`<=` 要求厂商给出的最大值，`>=` 要求最小值 |
| `candidates` | 每个候选填唯一 `mpn`、`manufacturer`、`package` 及 `datasheet`。使用完整订货号，保留封装后缀 |
| `ratings` | 与工况同名的范围，含 `min`、`max`、`unit`、`basis: "recommended"` 及 `source`。优先引用手册推荐工作范围，并按实际目标参数的有效区间收窄 |
| `specs` | 与附加指标同名的 `value`、`unit`、`basis`、`when` 和 `source`。`basis` 取 `max` 或 `min`。条件标签和单位需一致，典型值、绝对最大额定值、来源不明或条件不同的记录列为待核 |
| `assembly` | 填 `process` 和 `source`。用订货封装资料、焊接资料或板厂能力记录佐证，必要时附 `note`。工具仅比对工艺标签和证据是否存在 |
| `lifecycle` | 厂商状态 `state` 与依据 `source`。当前新设计策略接受 ACTIVE，排除 NRND、LTB、EOL 或 OBSOLETE，其他状态待补。术语参考 [TI 生命周期说明](https://www.ti.com/en-us/quality-reliability/quality/product-life-cycle) |

判断只基于提交的数据，工具不会下载或鉴别手册。`source` 宜记录文档修订版、章节、表格和页码。分组时请确认不同供应商的状态术语和封装定义。若输入工况本身无效，先修正需求。个别候选缺证据时，其余料号仍可正常比较。

## 有现货或价格要求时再启用供货核验

以下数字仅演示参数格式，不属于上述两个型号的真实供货记录。将 `sourcing` 放入输入根对象，将 `offer` 放入对应的候选对象。

```json
{
  "sourcing": {
    "quantity": 10,
    "as_of": "2026-04-22",
    "max_age_days": 2,
    "max_unit_cny": 5
  }
}
```

```json
{
  "offer": {
    "date": "2026-04-20",
    "stock": 20,
    "moq": 1,
    "unit_cny": 4.8,
    "source": "教学数据，正式项目替换为有日期及对应数量档的供应商记录"
  }
}
```

日期以项目指定的 `as_of` 为准，避免历史结果随系统时间变化。未提供 `sourcing` 时，供货显示未确认，电气筛选正常进行。启用后要求报价日期不晚于核验日，距核验日不超过 `max_age_days`，库存足量且起订量不高于本批需求。指定 `max_unit_cny` 后再核对该数量档的人民币单价。价格、日期及库存须在采用前复核，未计入运费、税费或交期。

## 如何看结论

- `electrical` 单列电气条件。`match` 仅表示已声明的工况和参数满足，`unknown` 表示资料不足，`fail` 表示存在明确不符。
- `supply` 单列供货，分别为 `available`、`unknown`、`insufficient`。有货不能抵消任何电气约束。
- `verdict` 为 `shortlist` 时交由工程师复核，`pending` 时先补录依据或供货条件，`excluded` 表示触发明确排除项。按录入顺序保留全部候选，不按价格或分数强行选出唯一料号。
- 工单有入围项时为 `review`，无入围项时为 `block`。替代料需要重新核对手册、引脚、封装及板上验证条件。可以继续派发 `pinout`、`footprint`、`derating` 等相关工单，使用各自所需的设计输入。
