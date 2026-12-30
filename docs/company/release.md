# 质量检查、发布与可回退升级

[回到工作台](README.md) · [持续集成工作流](../../.github/workflows/quality-and-release.yml) · [打包脚本](../../scripts/release.py) · [版本管理脚本](../../scripts/upgrade.py)

使用 Python 3.11+。开发者做质量检查和打包还需要 Git。以下命令在仓库根目录的 PowerShell 中运行。应用版本取自 [edgewright/__init__.py](../../edgewright/__init__.py)。本文的示例版本只说明命令格式，实际可用产物以 [GitHub Releases](https://github.com/donghuixin/EdgeWright/releases) 为准。

## 1. 提交前检查与本地演练

```powershell
python -B -X utf8 scripts/release.py check
python -B -X utf8 scripts/release.py build --out E:\builds\EdgeWright --staged
```

`check` 对当前工作区依次执行单元测试、全部工程示例、全部工具模块验证，任何一组失败都会返回非零状态。测试中包含故意构造的错误工程，验证的是工具是否准确报告问题。它不包含真实付费模型、浏览器录屏、外部 EDA 会话或实物测试。

`--staged` 用 Git 暂存区预演，结果名称带 `-preview`。先用 `git diff --cached --stat` 确认要包含的内容。它忽略尚未暂存的修改，不创建提交或标签。预演版和正式版使用不同的应用管理目录，避免相同版本号对应不同文件。

## 2. 正式构建与自动发布

```powershell
python -B -X utf8 scripts/release.py build --tag v0.4.1 --out E:\builds\EdgeWright
```

正式构建使用当前仓库 `HEAD` 对应的 Git 归档。`--tag` 核对版本文字，不创建标签或推送。构建会验证 ZIP 结构、核心入口、视频技能和完整性，生成 `EdgeWright-v0.4.1.zip` 与 `EdgeWright-v0.4.1.zip.sha256`。所有已跟踪文件都可能进入归档，发布前请复查工程资料和凭据未进入版本库。

- 主分支、`codex/**` 分支推送、拉取请求、手动运行及 `v*` 标签事件会触发 Windows / Linux 与 Python 3.11 / 3.13 组合的检查和构建。任务只使用官方固定版本的 checkout 和 setup-python，项目检查使用标准库。请按 [GitHub 工作流语法](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)与[固定提交建议](https://docs.github.com/en/actions/reference/security/secure-use)复核配置。
- 维护者确认主分支上的版本号、变更和测试结果后，按需手动创建并推送与源码完全匹配的 `v主.次.修订` 标签。请限制标签创建权限。只有新建版本标签的推送事件才进入发布任务，手动运行检查不会创建 Release。
- 发布任务等全部检查通过，验证该提交属于主分支历史及版本号相符，随后以 [gh release create --verify-tag](https://cli.github.com/manual/gh_release_create) 上传 ZIP 与校验文件。发布任务单独使用仓库内容写权限。仓库需启用 Actions 并允许该权限。失败时核对任务日志、标签位置和已存在的发布项，不能用移动旧标签的方式混用不同内容。

## 3. 安装或升级

`--home` 是应用管理目录。每次升级使用同一目录，`--workspace` 指向独立的项目目录。停止工作台及相关写入进程，另存完整项目副本，尤其是 `.edgewright` 内的数据库、工单和证据。首次使用新版本时，建议先打开副本确认数据兼容。

从受信任的发布渠道取得 ZIP 和对应校验值，使用已有可信版本或可信源码中的 `scripts/upgrade.py`。不要直接运行未经核实的包内脚本。校验值能发现文件不一致，不能独立证明发布者身份。

```powershell
$homeDir = "E:\tools\EdgeWright-managed"
$package = "E:\builds\EdgeWright\EdgeWright-v0.4.1.zip"
$expected = Read-Host "可信发布页提供的 SHA-256 值"
python -B -X utf8 scripts/upgrade.py install "$package" --sha256 "$expected" --home "$homeDir"
python -B -X utf8 scripts/upgrade.py status --home "$homeDir"
python -B -X utf8 scripts/upgrade.py serve --open --home "$homeDir" --workspace E:\boards\sensor-copy
```

安装时先校验整个 ZIP，再在临时目录检查并解包，应用保存在 `releases/<版本>`。相同版本出现文件差异会拒绝覆盖。安装、查询和回退不会更改硬件项目，也不会自动替换 Git 检出目录、桌面客户端或 MCP 配置。应用内容和当前、上一版本指针由 `edgewright-versions.json` 记录。请勿同时执行多次版本切换。

管理目录内的代码保持只读。使用上面的 `serve` 命令运行，避免在程序目录内创建工程或字节码。启动会重新校验当前应用文件。若要让桌面助手也使用新版，在新版本目录按[桌面教程](desktop.md)重新生成配置并检查路径。

## 4. 回退

```powershell
python -B -X utf8 scripts/upgrade.py rollback --home "$homeDir"
python -B -X utf8 scripts/upgrade.py status --home "$homeDir"
```

至少需要两个已安装版本。回退会核对上一版文件并切换指针，保留两个版本及所有外部工程。若要从早期 0.3.0 起步，可以先将可信的 0.3.0 Git 源码 ZIP 作为基线安装，使用新版管理脚本操作。发布包需要以仓库内容为 ZIP 根目录，不使用 GitHub 自动生成的带外层文件夹的源码压缩包。

**应用回退不会降级数据库。** 打开项目时软件可能更新数据库结构。遇到旧版不能读取的新格式，请保留现有目录，切回可用版本或打开升级前备份副本。先检查工单、交付和关键文件，确认无误后再继续开发。
