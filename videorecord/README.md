# VideoRecord · 截图与短录屏

[Skill 入口](SKILL.md) · [插入动效板](../videocut/circuit-video-studio/references/studio.md) · [剪成长片](../videocut/circuit-video-studio/references/sequence.md)

在仓库根目录使用 Python 3.11+。实时模式依赖支持 Windows Graphics Capture 的 Windows 环境及可见编辑器窗口。已有 PNG 可以跨平台登记。把工作区和 Python 环境放在有足够空间的非系统盘，以下使用 E 盘举例。

```powershell
python -m pip install -r videorecord/requirements.txt
$p = 'E:\video-work\04_projects\revA'
python videorecord/record.py $p buck --image 'E:\source\buck.png'
# 换成目标窗口的完整标题。两次命令分别采集静帧与有变化的操作片段。
python videorecord/record.py $p layout --title '完整工程窗口标题'
python videorecord/record.py $p zoom01 --title '完整工程窗口标题' --seconds 5 --fps 30
python -m unittest discover -s videorecord -v
```

- 每次写入 `02_capture/ID.png` 或 `ID.mp4` 和 `ID.json`。凭据记录来源、文件名、尺寸、SHA-256，录像另含帧率、帧数与发生变化的采样次数。窗口标题、原文件路径不写入凭据。画面本身仍可能含个人信息。
- 只录特定窗口，无光标、无声，不自动点击界面。开始前先定位正确视图。标题变化、同名窗口、最小化、尺寸变化或编码明显落后时检查窗口状态再采集。MP4 需要偶数宽高，支持 15、24、25、30、60 fps，最长 600 秒。静止操作用单帧。采样时间不能证明求解或布线耗时。
- ID 用英数开头，可带连字符和下划线。拒绝同名覆盖、内容完全相同、首帧近乎空白和整段无明显变化。录屏依赖 windows-capture 提供的 OpenCV。选窗仍需人工或 UI 自动化核对可见内容。
- 动效板 `capture` 读 PNG 的采集 ID。操作录像需复制审核过的副本到 `01_material/media`，用 [file 镜头](../videocut/circuit-video-studio/references/production.md) 的 `file` 填 `media/zoom01.mp4`，并保留源文件和凭据。
