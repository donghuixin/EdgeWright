# 总架构师怎样按项目分工

在仓库根目录运行 `python -m edgewright serve --open --view architect -w ./sensor`，或在工作台点「总架构师」。写清楚要交付什么、层数、器件规模和关键接口。已有工程输入时也可以留空，让本地规则根据资料排一次工。

![双层蓝牙传感板的分工预览，11 名工程师承担 15 项职责](architect.png)

1. 写需求后点「预览推荐分工」或按 Ctrl+Enter。也可点左侧硬件示例直接预览。不同的 Q 版机器人代表不同专业。团队图连线表示分组，在「工单」里点前置编号才能追踪交接依赖。「待补」列出缺少的资料。
2. 在「PCB 布局与布线」中切换「自动」「一人兼任」或「分开负责」。点击机器人可查看职责、工单、拆出一项职责或将它转给其他工程师。桌面还可以把一名成员拖到另一名成员上，合并两人的职责。总架构师与独立评审各自保留。切换布局布线模式会重新推荐全队，可点右上角撤销或重做。
3. 点「应用方案并派工」保存。应用只建立团队和工单，不启动模型、不修改 EDA 工程。兼任者共用一套模型配置，各项职责仍分工单交付。

## 如何查看实际工作进度

应用后的「工程团队」按当前实际负责人显示工单，改派后可用成员名或职责搜索。选「异常」只看需要排查的工程师。点击红色提示可直接到具体工单。

| 显示 | 含义 | 下一步 |
|---|---|---|
| 检查未通过 | 检查已执行，有指标不满足或资料不一致 | 核对报告中的具体器件、网络或门限，修正输入后重跑 |
| 运行失败 | 本次执行未正常完成 | 查看报错和历史记录，排除故障后重试 |
| 缺资料、等答复 | 缺输入或在等同事答复 | 补交输入或打开协作中心 |
| 待复核 | 需要人工核对依据或范围 | 阅读交付再决定接收或退回 |

异常数量按工单统计。独立评审也可能因上游未通过而被列入，点评审中的编号可回到源工单。同一问题有时会影响多张工单。

## 三个可复现的项目

以下命令分别使用三个空项目目录。默认只预览，加 `--apply` 后才派工。实际项目导入资料后，人数与工单可能变化。

### 只选 U3 温度传感器

```bash
python -m edgewright put selection example/selection.json -w ./u3
python -m edgewright architect "仅选型，给 1.8 V I²C 温度传感器对比 TMP117 和 TMP116。" --apply -w ./u3
python -m edgewright run -w ./u3
python -m edgewright show 2 -w ./u3
```

总架构师确认范围，元器件工程师执行第 2 单，独立评审检查依据。示例的 TMP116 供电下限不满足要求，TMP117 进入复核。工单状态 `done` 表示已完成比较，结论 `review` 仍需复核。换料前按[选型教程](selection.md)核实完整订货号、封装、工况与裕量。

### 双层蓝牙传感板

```bash
python -m edgewright architect "做一块双层低功耗蓝牙传感板，含元器件选型、布局布线和打样。" -w ./sensor
python -m edgewright architect "做一块双层低功耗蓝牙传感板，含元器件选型、布局布线和打样。" --apply -w ./sensor
python -m edgewright status -w ./sensor
```

默认由 11 人承担 15 项职责。检查返回值中的 `agents.layout` 和 `agents.routing`，两者均为 `pcb-design`。同一人先交付全器件布局，再按确认的布局布线。缺少候选表时，选型工单会等待 `selection`。没有实际板框和器件坐标时，先补输入或做专业研判。

### 八层 i.MX8 算力卡

```bash
python -m edgewright architect "8 层 i.MX8 算力卡，BGA、LPDDR4、PCIe、千兆以太网，完成布局布线和打样。" -w ./imx8
```

预览为复杂项目，布局、布线分岗，另安排电源与仿真。布局交接应附封装扇出、器件坐标和通道。布线接手前确认板厂叠层、参考面、阻抗和时序约束。此时不会调用双层摆件算法。只有需求文本时，预览不代表已经完成高速布线或仿真。

## 手动合拆与精确分组

`--mode auto` 按风险分工。例如 6 层及以上、至少 150 个器件或识别到高速互连时，默认拆开布局和布线。这些是分工经验值。用以下命令对比同一项目的两种方案，选定后在相应命令末尾加 `--apply`。

```bash
python -m edgewright architect --mode split -w ./sensor
python -m edgewright architect --mode merge -w ./sensor
```

要同时调整其他岗位，取预览里各组的 `roles`，把每位工程师负责的岗位 ID 写成一个子数组。下例适用于上面已派工、未额外导入数据的双层传感板。它把封装单独拆出，将选型和物料核对交给一人，布局、布线分别负责。保存为 UTF-8 文件 `sensor-groups.json`。

```json
[
  ["architect"],
  ["product"],
  ["components", "sourcing"],
  ["library"],
  ["power", "analog"],
  ["rf"],
  ["mechanical"],
  ["schematic"],
  ["layout"],
  ["routing"],
  ["manufacturing"],
  ["test"],
  ["review"]
]
```

```bash
python -m edgewright architect --groups sensor-groups.json -w ./sensor
python -m edgewright architect --groups sensor-groups.json --apply -w ./sensor
```

`--groups` 提供完整分组，优先于自动合拆。每项预览职责必须恰好出现一次，子数组不能为空。`architect` 和 `review` 必须各自单列。想改回一人画 PCB，把 `["layout"], ["routing"]` 改为 `["layout", "routing"]` 后重新预览。

## 改版和复核

- **改组前**检查当前任务。重复应用相同方案会复用工单。新版替换旧版待办，保留历史交付与已有成员。旧版有运行中工单时先等它完成。另有手动工单依赖旧版时，请保留原项目，在独立项目中改组。
- **派工后**用 `python -m edgewright run -w ./sensor` 执行可运行的本地检查。专业研判需由宿主接手或另行授权模型。缺资料、跨岗分歧和会签见[协作中心](collaboration.md)。
- **打样前**按[岗位交接手册](engineering-roles.md)核对同版工程的全页原理图、全器件布局、ERC、DRC、未布网络、BOM 和贴装坐标。物料岗核对试制用料与可贴装性，系统不代下单。独立评审与项目负责人的最终放行分开记录。
