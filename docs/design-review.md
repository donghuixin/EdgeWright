# 跨域设计计算与改版复核

连接编辑器时，先用 [MCP 同步](eda-sync.md) 自动生成输入和复核报告。离线计算时，每份 JSON 描述一个工况。用 Python 3.9 或以上版本从 EdgeWright 根目录运行，只依赖标准库。输入路径可以指向用户工程里的文件。

```sh
python3 scripts/design_review.py example/design-v1.json
python3 scripts/design_review.py example/design-v2.json --baseline example/design-v1.json
```

[基准版](../example/design-v1.json)的 8 项检查均达标。[改版](../example/design-v2.json)特意提高发射档位、扩大前端带宽、移动 USB 并缩短弯折段，预期有 6 项从达标变为超限。数值是合成算例。

## 在自己的项目里用

1. 按示例建立一份工况文件，填写 `revision`。建议在 `sources` 中用短名称关联手册版本与页码、网表、STEP、测试记录和假设。一个文件只使用一个发射档位和一条单向链路。不同温度、上下行、裸板与装壳分别建文件，用对应工况的旧版做比较。
2. 在 `power`、`link`、`analog`、`mechanical` 中至少填写一域。缺少整个域时报告列入 `unassessed`。域内缺字段、重复键、非有限数值或单位拼错会报错。保持状态、通道和结构项目名称稳定，名称中避免英文句点。
3. 把已确认输入保留为独立基准文件。更新当前文件中的版本、参数和资料出处。原理图、版图、外壳或固件有变更时，先从相应版本重新提取参数。工具读取 JSON，工程源文件的变化需先同步到这份输入。
4. 一次复核用 `--baseline`。需要边调参数边看结果时，运行下面的命令，将路径换成实际文件。每次保存当前 JSON 后自动重新计算。按 Ctrl+C 停止。

```sh
python3 scripts/design_review.py current.json --baseline approved.json --watch
```

监听时基准固定为启动时读入的版本。省略 `--baseline` 时使用首份有效输入。替换基准后重新启动。文件暂时缺失或写到一半时会报告错误，恢复有效内容后继续计算。可加 `--json` 让每次结果占一行，错误写到标准错误流。

## 输入与计算

### 功耗与供电

`power.states` 列出一个完整周期内互斥的状态。每项填总时长 `duration_ms`、电池侧非发射负载平均电流 `other_ma` 和布尔值 `tx`。发射时叠加 `radio.tx_ma`，使用对应发射档位下的电池侧增量电流。上报与写卡重合时单列并发状态。电流应已含转换损耗、静态消耗和其他常开负载，避免把整机实测电流和其中的射频电流重复相加。

- 各状态平均贡献为状态电流 × 时长 / 周期。求和得平均电流，乘 `nominal_v` 估算平均功率。以 `usable_mah` 除以平均电流计算续航，要求至少达到 `min_life_h`。
- `other_peak_ma` 可给出同一状态中非发射负载的峰值，省略时采用该状态平均值。取各状态总峰值的最大值。输入最低电压估算为 `eol_v − peak_ma × series_ohm / 1000`，要求至少达到 `min_input_v`。串联电阻包括电池内阻和供电路径，用电池末期的开路电压和对应工况的电阻。
- 发射状态按给定电流与其他负载峰值同时出现估算。储能电容、环路瞬态、温度及电池老化对可用容量的影响需通过提供的工况参数和回板测试复核。

### 链路预算

发射功率用 `radio.tx_dbm`，与上述电流取自同一工作点。只算链路时可单独给功率。频率用 MHz，距离用 m，收发天线增益用 dBi，接收灵敏度用目标 PHY 和误包率下的 dBm。

- 自由空间远场损耗为 `20 log10(4π × distance_m × frequency_mhz × 10⁶ / 299792458)` dB。
- 接收电平为发射功率加两端增益，再减自由空间损耗与 `extra_loss_db`。后者包含尚未计入增益的馈线、人体、外壳和环境损耗。链路余量为接收电平减 `sensitivity_dbm`，与 `min_margin_db` 比较。
- 贴身、遮挡或多径场景需用实测修正附加损耗。结构改版会提示重新测试，工具不会从壳体尺寸推断射频损耗。[ITU-R P.525](https://www.itu.int/rec/R-REC-P.525/en)

### 模拟噪声

`analog` 下每个名称对应一条通道。使用单边白噪声密度、纯阻性等效源和等效噪声带宽 `enbw_hz`。以下各项均折算到传感器输入端，按不相关噪声的均方根合成。

| 分量 | 输入等效噪声（µV RMS） |
|---|---|
| 源电阻热噪声 | √(4kTRB) × 10⁶，T = temperature_c + 273.15，R = source_ohm，B = enbw_hz |
| 电压噪声 | voltage_nv_sqrt_hz × √B × 10⁻³ |
| 电流噪声 | current_pa_sqrt_hz × R × √B × 10⁻⁶ |
| ADC | ADC 引脚处的 RMS 噪声（µV）除以前端线性电压增益 gain |

优先给工作带宽下含量化误差的 ADC 自身噪声 `adc_noise_uv_rms`。另可给满量程总跨度 `adc_span_v` 和整数 `adc_bits`，以 1 LSB / √12 估算理想 ADC 全奈奎斯特带宽的量化噪声。两种输入互斥。理想模型假设量化误差近似均匀，未折算数字滤波或过采样收益。

用总噪声核对 `max_noise_uv_rms`，用 `20 log10(signal_uv_rms / 总噪声)` 核对 `min_snr_db`。低频闪烁噪声、频变噪声增益、干扰尖峰及相关噪声需另行评估。[ADI MT-047](https://www.analog.com/media/en/training-seminars/tutorials/mt-047.pdf) · [ADI MT-001](https://www.analog.com/media/en/training-seminars/tutorials/MT-001.pdf)

### 结构约束

`mechanical` 下每个名称对应一个检查。长度统一用 mm，容差 `tolerance_mm` 为已合成的单边最坏偏差，计算时从名义结果扣除一次。

| kind | 名义结果 | 要求 |
|---|---|---|
| clearance | available_mm − Σ(stack_mm)，例如电池、胶层和主板占用同一厚度方向 | ≥ min_gap_mm |
| opening | (opening_mm − part_mm) / 2 − abs(offset_mm)，负数表示侵入 | ≥ min_gap_mm |
| bend | arc_mm / radians(angle_deg)，按中性面等半径圆弧求半径 | ≥ min_radius_mm |

开孔按轴分别检查。用[固定基准对齐](../skills/assembly-check/SKILL.md)后，将原中心相对开孔的有符号偏差加上该轴位移填入 `offset_mm`。若开孔本身移动，还要减去开孔位移。弯折检查的容差指半径偏差，最小半径来自对应板厂叠层和弯折工况。复杂曲面、旋转、插拔路径及整机干涉需回到 CAD 核对。

## 阅读报告

反推值可用于下一轮选型。在其余参数不变时，`power.required_usable_mah` 是达成续航所需的可用容量，`power.required_eol_v` 是抵消峰值压降后满足最低输入所需的末期开路电压，`link.required_tx_dbm` 是满足目标链路余量所需的发射功率。实际换电池或切换射频档位后，需带入新内阻、容量和档位电流重新计算。

`metrics` 给出分量，`checks` 给出数值、单位、门限与余量。余量正值表示满足要求，零为边界。改版报告附输入差异、旧值、余量变化、删除项和复测建议。门限变化会影响余量，需同时查看 `delta`（计算值变化）和 `margin_delta`（余量变化）。

| 单次退出码 | 含义 |
|---|---|
| 0 | 已提供的检查通过，未评估域另列 |
| 1 | `fail` 表示存在超限，`review` 表示需核对删项、放宽门限、未更新的版本或发射档位电流 |
| 2 | 输入或命令无效，修正后重跑 |

`regression` 表示原先通过、现在超限，`recovered` 表示恢复达标，`relaxed_pass` 表示达标时伴随门限放宽。新增项标为 `added`，仍应查看它的 `passed`。所有结论都基于输入模型，实际测试证据单独记录。
