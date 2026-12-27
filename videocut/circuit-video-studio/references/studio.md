# 把编辑器、原理图、三维和回流剪在同一条时间线上

[镜头配置示例](../assets/studio.example.json) · [录制](../../../videorecord/README.md) · [布局布线依据](../../../skills/mainboard-pcb/layout-review.md) · [文案与多模板长片](sequence.md)

整板制作先完成[全页与全器件核对](full-project.md)，下面的局部讲解与插镜在此基础上追加。

## 先选一条能看懂的电路路径

例片先在立创原理图上看见 PMIC，再从输入旁路逐笔画向开关节点。切到 PCB 上同一组位号，电感与电容分三镜环绕、归位。数据线用一组内存总线示范顶层与内层出口。末段用地铜和人为选择的两个端口解释回流。两段网络切换时明确网名。不要让观众误以为示例激励就是内存的工作电流。

| 镜头 | 推荐拍数 | 取材与剪接 |
|---|---:|---|
| 结果开场 | 4 | 先见板框和成板方向。需要原理图先行就把其 before 设为 intro |
| 编辑器定位 | 2–4 | 露出页名与工具栏，在目标区域停稳。用同一位号接下一镜 |
| 原理图局部 | 8 | 先有器件和引脚，再沿真实线段逐笔生长。需要两组就拆两次导出 |
| PCB 定位与环绕 | 2 + 12 | 原生 PCB 截图 → 核心居中 → 斜视绕行 → 展开收回到真实落点 |
| 总线 | 4–8 | 选一组真实网络，弱化其余铜线。保留逐层全板展示 |
| 回流与成品 | 8 + 8 | 端口、铜面、流线同向，标明层和工况。停稳后收尾 |

画面默认少字，按需只留位号、层、网名、数值与来源。配乐加音效，默认无旁白。角色只用获准的本地素材。交付前缩到手机尺寸检查走线、焦点、字幕与动作切点。

## 1　素材

以下 PowerShell 从仓库根目录执行，假设 Python 3.11、Chrome 或 Edge 已就绪。设置 CHROME 可指定其他 Chromium 路径。项目、依赖与缓存按工作站要求放非系统盘。新建独立单板项目，源设计保存在项目外的只读基线或项目的原件目录。

```powershell
$root = 'E:\video-work'
$p = "$root\04_projects\revA"
$m = "$p\01_material"
$s = 'videocut\circuit-video-studio\scripts'
New-Item -ItemType Directory -Force $m
python -m pip install -r videocut/requirements.txt
python "$s\motion_board.py" 'E:\source\board.kicad_pcb' "$m\board.json" --main U1
python "$s\schematic_export.py" 'E:\source\power.esch2' "$m\pmic.json" --rect 100 700 930 1100 --origin 120 1060
```

- 板图接受 [既有导出器](motion.md) 支持的输入，或预先验证的 `pcb-motion/1`。这里不直接解析 PcbDoc。核原文件摘要、图层、板框、位号、孔跨、铜区内环、计数与 warnings。不要把无孔跨的示意数据用于求解。
- 原理图读取独立文本 .esch2 的单个 SCH_PAGE。用编辑器内部坐标给出左下、右上边界和起笔点。仅保留两端都在框内、有网名的 LINE。可重复加 `--net 名称`。按同网已绘端点优先、笔尖就近排序。只画可识别的非镜像、直角旋转器件的 RECT、POLY 和 PIN，弧、文字、总线、镜像等需要检查或另配原图。检查 skipped 清单及每个局部与界面的对位。它不导出可编辑原理图或推断连接关系。
- 需要三维时用 Blender 4.5 验证的独立场景。下面的位号仅举例。第一个必须是核心，其余为已核过的正面配套件。只想要成品模型可仅运行第一行。

```powershell
blender -b --factory-startup --python-exit-code 1 --python "$s\board_scene.py" -- "$m\board.json" "$m\model" --frames 48 --width 1920 --green --display-mm 0.8
blender -b --factory-startup --python-exit-code 1 --python "$s\board_scene.py" -- "$m\board.json" "$m\orbit" --frames 168 --width 1920 --green --display-mm 0.8 --orbit U1 L1 C1 C2 C9 C8 L3 L5 C15 C16
```

先以 36 帧、960 宽试镜。正式帧数约为拍数 × 60 / BPM × fps。可用 `--save` 保存场景，支持的显卡再开 `--optix`。简模只表达正面落位，绿色与 0.8 mm 是视觉参数。检查 camera.json 的原始来源、落点误差与首中尾帧。生成位置误差不能证明实物装配精度。大序列会占较多浏览器内存，长片应分章导出。

### 可选的单层直流示例

在 01_material/solver.json 设置工况。以下是字段示例。先在实际板上核对层名和铜区、孔径和层跨、开窗、板边、额外机械孔、铜厚和端口位置。`ports` 为 board.json 的两条 via 记录末字段，须唯一、同网、穿过该层且不重叠。`holes_mm` 为额外圆孔 [x,y,直径]，已有过孔钻孔自动扣除。核对完再把 geometry_checked 改为 true。

```json
{
  "geometry_checked": false,
  "layer": "In1.Cu", "net": "GND", "ports": ["713","328"],
  "current_mA": 100, "copper_um": 35, "rho_ohm_m": 1.72e-8,
  "grid_mm": [0.09,0.065], "lines": 240,
  "holes_mm": [[3.5,3.5,3.2],[51.5,3.5,3.2],[3.5,36.5,3.2],[51.5,36.5,3.2]]
}
```

```powershell
python -m pip install -r videocut/requirements-flow.txt
python "$s\return_plane.py" "$p"
```

仅用对应层和网的实铜 fills 进行二维有限体积求解。孔和外边界绝缘，两个端口等势，均匀方阻。只解连通区域，忽略独立走线、未合并焊盘、其它层、孔桶阻抗、频率和热效应。小于网格的通路可能丢失或被短接。铜不完整、端口不可靠或网格变化影响判断时，重做输入或取消 flow。

检查 solver/report.json 中的矩形解析基准、两档网格压降、端口平衡、最大残差与焦耳功率。field.npz 留存数值场，current.png 使用面电流密度 A/m 的 99.6 百分位作饱和上限，非体电流密度。流线由通量积分，亮点随节拍移动。颜色与点速不能读成传播速度。对比镜头须另锁统一色标。板图、配置或图像变化需重新计算并复核。

## 2　窗口实拍

按 [VideoRecord](../../../videorecord/README.md) 分别采集原理图与 PCB。示例 ID 为 buck、layout。只登记真实来源，换标签页后核对新画面。截图可以进动效板，操作录像走 file 镜头。未授权发布的项目、标题、账号、表情、音频与画面一律留在本地。

## 3　插镜和交付

```powershell
Copy-Item 'videocut\circuit-video-studio\assets\studio.example.json' "$m\studio.json"
# 按本板材料修改或删除整条镜头，先预览，再加 --build
python "$s\motion.py" "$p" --root "$root" --title "Rev A" --credit "Design team" --no-role --bpm 129
python "$s\motion.py" "$p" --root "$root" --title "Rev A" --credit "Design team" --no-role --bpm 129 --build
```

studio.json 是数组。同一 before 依文件顺序插在该阶段的第一拍之前。可用 intro、place、fan、route、via、stack、finish。每项必须有正整数 beats，caption 可为空。capture 读采集 ID，schematic 读 01_material/ID.json，nets 读有走线记录的完整网名列表，orbit、flow 读固定目录。纯铜区网络不能用 nets 替代。未配置时仍按原七章制作。

打开 01_material/motion/index.html 检查跳章、拖动与真实过渡。原章节文案按 sourceBeat 覆盖，最终 beat 和时间看 03_edit/beats.csv。外部音乐需要重新覆盖插镜后的完整节拍表。确认 05_check/motion-preview.jpg、motion-quality.json 和 04_export/motion.mp4 一致。动效网页依赖本地数据与相对目录，含可读取的工程数据，不能当匿名文件发布。再剪长片时用[选镜与章节编排](sequence.md)登记片段。
