# 运行与返工

从本 Skill 目录执行下列 PowerShell 命令。Python 3.11 环境使用上级目录 requirements.txt 安装依赖。工作区优先使用 --root，其次 CIRCUIT_STUDIO_ROOT，默认当前目录。doctor 检查文件剪辑所需的字体与编码器。PCB 动画录制另需 Chromium。

```powershell
$tool = "scripts/studio.py"
python $tool doctor
python $tool init ep02
# 复制输入到 01_material/media 后
python $tool inspect ep02
# Codex 查看拼图并写分镜
python $tool preview ep02
python $tool build ep02
python $tool build ep02 --format vertical
python $tool check ep02
```

项目在工作流根目录的 04_projects/<id>，ID 使用英文字母、数字、连字符或下划线。init 只初始化新项目。普通项目从空分镜起步。批量制作时逐集运行，出错只处理失败集，不并发写同一集。

inspect 会读取本期 media 和 02_capture，生成 05_check/inventory/index.json 和每条视频最多 12 张采样的拼图，含定位时间、分辨率和校验值。采样可能漏掉快速动作，关键位置另看连续帧。自动检查生成的 cuts.jpg 依次为转场前两帧、切点、后两帧。

多期在写好分镜后运行同目录的 `python batch.py ep02 ep03 --action preview`，检查后运行 `python batch.py ep02 ep03`。默认横竖都出。只需竖屏在最后加 `--formats vertical`。失败会继续其他项并返回非零状态，见 04_projects/queue-*.json。重新跑相同编号会更新交付物。

## 自定义分镜

由 Codex 写 01_material/episode.json。以下为单镜格式示例。示例文件名、可见内容和时间需按本期素材核对后填写。无实际视频时可用静态 PNG、JPEG、WebP。

```json
{
  "series":"板上找问题","title":"回流往哪走？","label":"示例估算",
  "format":"wide","bpm":120,"role":"claude",
  "shots":[
    {"file":"media/flow.mp4","at":0.4,"until":3.6,"duration":3,
     "title":"回流往哪走？","metric":"U4","note":"先选负载，再看参考层",
     "caption":"选中 U4，对照两层的回流分布。",
     "evidence":"flow.mp4 的 0.4 至 3.6 秒，左侧显示 U4 为当前负载"}
  ]
}
```

- file 和 source 二选一。file 为 01_material 内的相对路径，使用前复制到 media。外来媒体只取画面，原声要单独准备为 voice 或 music。source 值为下列录屏 ID。每个 shot 需要 duration（秒）、title（画面标题，最多两行）、note（一句补充）、caption（SRT 和口播稿）、evidence（输入、定位和条件）。metric 可写核心数值及单位。全局 title 是主题，实际开头由第一镜 title 决定。
- at 为源入点秒数，until 为源出点，二者共同决定变速。省略 until 则按 duration × speed 取材，默认 1 倍。按实际可见动作取段，预留约两帧。crop 为归一化 [左,上,宽,高]。默认完整置入，fill 为 true 时中心裁满并轻推，只在四周有余量时用。避免竖屏把整张横版 UI 缩得看不清，先定位重点区域。
- 可选 bars、chart_labels 和 chart_title 为最多四个同单位非负数、同数量短标签和含单位标题，数值按一位小数显示，使用前确认精度。跨镜比较时保持参考最大值一致。pose 省略即隐藏角色，role 可在单镜覆盖。角色资产需另备，见[卡片与实录](recap.md)。
- music、voice、beats 均为 01_material 下相对路径。音乐和口播在 0 秒进入，按画面长度混音，先核对长度，避免截断人声。voice 应先与分镜对齐，SRT 按镜头分段，并非语音识别结果。无音乐时自动生成节奏。snap 为 true 时使用手工 beats 文件（对象含以秒计的 beats 升序数组）、归档模式的用户音乐自动检测或合成拍网格，将镜头起点微调至 ±0.25 秒内的拍点。文件模式使用外部音乐吸拍时要提供 beats 文件。归档模式检测未知音乐时删除 bpm，已知速度则保留。动作落拍需要调 at，不能只吸附切点。
- 归档模式可用 record <id> 可只录需要的 source。plan <id> 在原始录屏就绪后校验输入，生成 03_edit/plan.json。归档模式的 preview 和 build 也会自动补录，输入哈希变化会备份旧镜头并重录。04_export 保存 final.mp4、静音 master.mp4、cover.jpg、captions.srt、narration.txt 和 evidence.md。竖版写入 04_export/vertical 和 05_check/vertical。同一 ID、同一画幅重做会更新输出，需保留旧版时先另存，独立试验开新 ID。

## 另备归档时的硬件输入

采集指定编辑器窗口可独立使用 [VideoRecord](../../../videorecord/README.md)，录像副本走 file 镜头。只有原工作室的自动录制、source 镜头和散热 demo 需要此模式。将 CIRCUIT_STUDIO_ROOT 指向可信归档，包含 03_workflow/flow.py、01_sources/record-69e5006 与 01_sources/1minVideo。设置 CIRCUIT_STUDIO_LEGACY=1 后会加载该目录的 Python 代码。完成后取消该变量即可回到文件模式。普通剪辑无需设置。

init 预置归档中的示例页，以下路径相对 01_material。真实工程需先更换相应输入，检查截图及源文件。只换名称不会改变数据。

|source|实际输入与操作|
|---|---|
|schematic-drawing|docs/record/schematic-demo.html 是教学动画。实板优先用 EDA 实录或可信导出替换|
|planner-satellites、planner-satellites-3d|tests/fixtures/planner-good-layout.json，调整 docs/record/planner*.py 的位号位置、旋转和目标点|
|verifier-current、verifier-emi、verifier-thermal|assets/layout-verify-example.json，核对 verifier.py 中负载、源、环境和 HOT 覆盖项|
|verifier3d-current、verifier3d-emi、verifier3d-thermal、verifier3d-modes|同一输入，检查 verifier3d.py 的相机、位号与档位|
|verifier-routed|同时读取 tests/fixtures/copper-demo-trace.json，核对几何来源和问题卡片|

验证器在 05_check/<source>.events.jsonl 保存面板变化。只取 busy 为 false 的稳定结果，按 frame / 30 定位并抽帧核对。thermal 专用模板通过状态定位取段，推导四档示例的差值。其他题目按可见事件写分镜。KiCad 走线逐层发光的可选流程见根目录 03_workflow/制作工作流.md 第五节，渲染后用 file 接入，切勿沿用示例的虚构报错和用量。
