# VideoCut · 电路与科研视频剪辑

把一段硬件演示剪成可复查的短片，或把录屏、照片和板图回放编排成带章节的长片。保留原技能名 [`circuit-video-studio`](circuit-video-studio/SKILL.md)，可以独立使用。EdgeWright 的设计复核工具无需安装视频依赖。

![九秒示例的三处抽帧，依次为原理图、主板卡片和整机装配](preview.jpg)

整板默认采用[完整原理图与全器件布局](circuit-video-studio/references/full-project.md)。支持图页跳转、逐笔连线、按位号定位和立创保存后位置复核。

## 电路动效与实拍

从[完整步骤](circuit-video-studio/references/studio.md)开始。先备好板图和原理图局部，按需渲染绿色薄板、卫星器件环绕和单层地铜回流。用 [VideoRecord](../videorecord/) 采集编辑器窗口，按[插镜示例](circuit-video-studio/assets/studio.example.json)接入逐拍时间线。没有插镜时保留原七章。

## 先跑一个 9 秒示例

从 EdgeWright 仓库根目录执行，建议在 Python 3.11 虚拟环境中运行。示例读取本仓库 [docs/media](../docs/media) 的三段 GIF，合成 1080p、30 fps 的 H.264 视频与 AAC 配乐。中间一镜使用无字卡片。

```sh
python -m pip install -r videocut/requirements.txt
python videocut/circuit-video-studio/scripts/studio.py doctor
python videocut/demo.py ../video-work
```

打开 `../video-work/04_projects/edge-demo/04_export/final.mp4`。同一项目的 `01_material/episode.json` 是可编辑分镜，`05_check/` 有预览、切点抽帧和质量报告。示例脚本遇到已有项目会停止。修改分镜后可在原目录重剪。

```sh
python videocut/circuit-video-studio/scripts/studio.py preview edge-demo --root ../video-work
python videocut/circuit-video-studio/scripts/studio.py build edge-demo --root ../video-work
```

默认使用 Windows 的微软雅黑、Arial 和 Consolas。其他系统请先把 `FONT_B`、`FONT_M` 设为中文粗体和常规字体文件路径，`FONT_NUM`、`FONT_MONO` 设为数字和等宽字体路径。三路评测和长片字幕另用 `COMPARE_BOLD`、`COMPARE_REG`。FFmpeg 由 imageio-ffmpeg 提供。仅在渲染 PCB 浏览器舞台时需要 Chrome 或 Edge，可指定 `CHROME` 路径，或运行 `python -m playwright install chromium`。

## 让助手剪自己的项目

在仓库中让助手读取 [SKILL.md](circuit-video-studio/SKILL.md)。如需单独安装，可把整个 `videocut/circuit-video-studio` 文件夹复制到客户端的技能目录，例如 `~/.agents/skills/`，保留其中的脚本、模板和参考文档。下面是两种常用请求。

> 用 $circuit-video-studio 把这份 KiCad 板图做成逐层回放，给我离线交互页、MP4 和逐拍表。结尾接一段真实装配录像。

> 用 $circuit-video-studio 把我的实验记录和参会照片做成科研回顾。代码演示放进卡片，合影不加字幕，只遮挡我指定的证书字段。

| 内容 | 制作入口与输出 |
| --- | --- |
| 工程展示、横竖版、批处理 | [制作接口](circuit-video-studio/references/production.md) · 文件剪辑、素材索引、配乐、可选口播与质量报告 |
| 科研回顾、照片和实录 | [卡片与实录](circuit-video-studio/references/recap.md) · 无字插镜、局部遮挡、角色动作与航线分镜 |
| PCB 动画 | [动效与建模](circuit-video-studio/references/motion.md) · KiCad 几何导出、七章离线回放、可选 Blender 简模 |
| 三路对比 | [多路复盘](circuit-video-studio/references/compare.md) · 共用时钟、时间锚点和完成帧核对 |
| 教程、章节长片 | [文案编排](circuit-video-studio/references/sequence.md) · 镜头登记、离线选镜台、Markdown 脚本和 MP4 章节 |

模板只含通用代码与配置。用户的工程、角色帧、照片、录屏、音乐和测量报告按需在工作区提供。旧版 source 自动操作录制和散热示范需另备可信归档。板图动画只按导出的几何重建，不能证明布线耗时、DRC 或仿真结果。

## 回归检查

```sh
python -m unittest discover -s videocut/circuit-video-studio/scripts -v
```

其中两个可选测试依赖已经导出的三路对比工程和完整选镜台工程。分别向 `test_compare_edit.py` 和 `test_sequence.py` 传入对应工程目录即可验证。
