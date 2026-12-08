---
name: enclosure-cad
description: 从器件包络出发设计外壳：草图、拉伸、圆角、前腔放样、抽壳与开孔，并在模型上实测壁厚与间隙。开始外壳结构设计、或需要从现有外壳模型提取轮廓与尺寸时使用。
---

# 外壳结构

## 1. 从包络开始

1. 取主板、电池、TF 卡、按键等器件的真实轮廓（主板用 EDA 导出的 STEP，见 [assembly-check](../assembly-check/SKILL.md) 的转换脚本）。
2. 在前视平面画出包络，外形轮廓由包络向外偏移得到，标出外形尺寸和主板到外壁的最小间隙。
3. 侧视平面画机身厚度、前腔轮廓和出声口轴线，标出角度。

`scripts/silhouette.py` 可以从已有模型直接提取这些轮廓（毫米）：

```bash
blender -b shell.blend --python scripts/export_tris.py -- tris.npz
python scripts/silhouette.py tris.npz XZ front_shell flat_back     # 前视外轮廓
python scripts/silhouette.py tris.npz YZ front_shell flat_back     # 侧视轮廓
```

## 2. 建模顺序

| 步骤 | 内容 | 要确认的 |
|---|---|---|
| 拉伸 | 前视轮廓拉伸出机身 | 机身厚度 |
| 圆角 | 边缘倒圆 | 圆角半径与握持手感 |
| 前腔放样 | 从机身前面长出前腔和出声口 | 出声口轴线角度、口径 |
| 抽壳 | 掏空并分出前壳、后盖 | 壁厚 |
| 开孔与细节 | 按键、卡槽、PPG 窗口、出声口 | 与器件位置对齐 |

## 3. 实测壁厚与间隙

壁厚在模型上用射线实测，不凭建模参数估算：

```bash
# 从机身外侧沿 -X 方向射入，测侧壁
python scripts/wall_thickness.py tris.npz front_shell 15 0.5 15 -1 0 0
```

本例的实测：侧壁 1.2 mm，后盖 0.8 mm，顶壁 1.7 mm；主板到外壁 2.1 mm；出声口轴线 44°。

## 4. 检查清单

- [ ] 外形由器件包络推出，最小间隙已标注
- [ ] 壁厚已在模型上实测并记录
- [ ] 按键、卡槽、窗口、出声口与器件位置对齐
- [ ] 主板每次改版后重新做装配复核

## 注意

- 外壳文件常常只保存成品网格，没有建模历史。需要说明设计过程时，可以从成品轮廓和截面反推步骤，但要标注为示意。
- 模型单位确认为毫米或米再测量，避免差三个数量级。

![外壳从草图到实体](../../docs/media/06_shell_cad.gif)
