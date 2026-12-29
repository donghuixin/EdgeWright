# 协作中心 · 从选型提问到联合评审

[工作台入门](README.md) · [岗位与分工](engineering-roles.md) · [桌面助手](desktop.md) · [用量与额度](usage.md) · [远程节点与手机审批](remote.md)

从**工作台**或**工程团队**打开「协作中心」。总架构师负责确定分工和工单依赖。协作中心处理执行过程中缺少工况、需要同事复核、负责人介入和更换执行人等情况。所有记录都归当前项目所有。

| 遇到的问题 | 界面入口 | 命令 |
|---|---|---|
| 把进展告诉团队，或让一人专门调查 | 会话与协商 | `team post`，加 `--send` 同时派单 |
| 邀请多人依次补充意见 | 会话与协商 → 邀请工程师讨论 | `team discuss` |
| 研判缺少关键工况 | 派工与会签 → 等待答复 | `team ask`，由同事交付或负责人 `team reply` |
| 换人、人工接管、恢复领取 | 派工与会签 | `team transfer`、`team takeover`、`team resume_task` |
| 接收前让多人独立复核 | 派工与会签 → 发起联合评审 | `team panel` |
| 让下次研判知道结论的出处 | 设计记忆 | `team remember`、`team hub` |
| 定时提醒、查看等待原因 | 后台唤醒 | `team alarm`、`watch` |
| 限制项目或成员用量 | 用量与额度 | [`usage`、`limit`](usage.md) |

![协作中心的会话和任务操作](collaboration.png)

在已有 `mechanical` 和 `layout` 成员的项目里，用 `python -m edgewright team discuss --reviewers mechanical layout --body "J1 离板边多少才有插拔空间？" -w ./sensor` 邀请 2 至 8 位工程师按顺序研判。下一位能读取前一位的交付。答复发到项目群组，适合协商。需要独立表决时，请用联合评审。两种方式均只创建待办，仍需宿主、人工或获授权的模型交付。

## 1. 向电源工程师确认选型边界

在仓库根目录使用一个**新的演示目录**。以下示例只演练协作，电压和评审意见均为示例输入。已有项目可跳过组队，用 `status` 查实际成员 ID 和工单号。合并岗位时，先核对承担该职责的成员 ID。

```bash
python -m edgewright init -w ./team-demo
python -m edgewright new components -w ./team-demo
python -m edgewright new power -w ./team-demo
python -m edgewright new review -w ./team-demo
python -m edgewright team post --body "首版只评审选型约束，暂不定料。" -w ./team-demo
python -m edgewright team post --agent components --send --body "梳理温度传感器的电源约束。" -w ./team-demo
python -m edgewright team ask --task 1 --agent power --body "传感器供电电压是多少？" -w ./team-demo
python -m edgewright team hub -w ./team-demo
```

第 1 单等待回复。`ask` 返回 `question` 和 `child`。前者是**问题消息号**，后者是**答复工单号**。本例中问题为 #3，答复工单为 #2。负责人可以在「会话与协商」直接答复，或让电源工程师完成 #2。下面模拟负责人接管 #2 并给出结论。

```bash
python -m edgewright team takeover --task 2 -w ./team-demo
python -m edgewright team human --task 2 --body "本例采用 1.8 V 电源，容差 ±5%。" -w ./team-demo
python -m edgewright status -w ./team-demo
```

#2 交付后，回复进入 #1 的会话，#1 解除等待，下一次领取时可见答复。向负责人提问时用 `--agent owner`，不会产生子工单。负责人用 `team reply --id 问题消息号 --body "补充工况"` 回复。如果同事正在执行答复工单，请先让其交付或接管该单。答复人仍缺资料时只能向负责人追问，避免互相等待。

## 2. 桌面助手如何提问和续接

执行中的研判使用本次 `run` 和领取凭据提交**一份纯 JSON 文本**，不带代码围栏或额外说明。`to` 默认是 `owner`，也可填另一位在岗成员 ID。`checkpoint` 可省略，建议写清已完成的核算和下一步缺少的条件。

```json
{"ask":"需要支持几个地址？","to":"owner","checkpoint":"已记录 1.71 至 1.89 V，待确认地址数量。"}
```

以下 PowerShell 示例接着处理 #1。凭据仅临时传给本机命令，不要把 `claim` 的完整输出贴到群聊。`heartbeat` 用于延长有效领取，`team checkpoint` 可单独保存阶段进度。提交提问即释放本次执行权，原凭据失效。

```powershell
$ticket = python -m edgewright claim --task 1 -w ./team-demo --json | ConvertFrom-Json
if (-not $ticket.run) { throw "工单尚不可领取，请先检查 status" }
$env:EW_TOKEN = $ticket.token
try {
    python -m edgewright heartbeat $ticket.run -w ./team-demo
    python -m edgewright team checkpoint --run $ticket.run --body "已筛查温度范围。" -w ./team-demo
    '{"ask":"需要支持几个地址？","to":"owner","checkpoint":"已记录 1.71 至 1.89 V，待确认地址数量。"}' |
        Set-Content -Encoding utf8 ./team-demo/question.json
    $question = python -m edgewright complete $ticket.run ./team-demo/question.json -w ./team-demo --json | ConvertFrom-Json
} finally {
    Remove-Item Env:EW_TOKEN -ErrorAction SilentlyContinue
    Remove-Variable ticket
}
python -m edgewright team reply --id $question.question --body "一颗传感器，仅需一个可用地址。" -w ./team-demo
```

重新领取时读取 `packet.conversation` 中的 `history`、`decisions`、`checkpoint` 和 `review_of`。系统只附带近期相关记录，长时间有效的约束应存为设计输入或决策。未接入桌面助手时，也可以从上节直接走以下人工交付流程。

```bash
python -m edgewright team takeover --task 1 -w ./team-demo
python -m edgewright team human --task 1 --body "筛选供电覆盖 1.71 至 1.89 V 且地址可用的器件，后续核验数据手册。" -w ./team-demo
python -m edgewright show 1 -w ./team-demo
```

## 3. 让电源和独立评审共同签字

对当前版本**已交付、尚未接收**的工单，指定 2 至 8 位不同的在岗成员，排除原交付人。每个版本只发起一次会签。记录 `show 1` 返回的 `task.run`，后续只验收这个版本。

```bash
python -m edgewright team panel --task 1 --reviewers power review -w ./team-demo
python -m edgewright team hub -w ./team-demo
```

本例会生成 #3 和 #4。两名评审分别核对各自工作包的 `upstream`，按[桌面助手流程](desktop.md)领取并提交自己的意见。也可以由负责人逐单接管，在「提交人工结论」中填入 JSON。每单只提交一个对象。

```json
{"vote":"approve","advice":"示例。1.8 V 按 ±5% 计算的边界与交付一致。只确认筛选条件。"}
```

需要退回时写出具体缺口。

```json
{"vote":"revise","advice":"候选手册未给出最低工作电压，补齐章节及页码再评。"}
```

`team hub` 的 `votes` 列出每一票。普通文本、待答或 `revise` 都不能通过会签。全员明确 `approve` 后仍需负责人验收。验收同时检查前置交付、阻断项和关联会签。下列两条命令按实际情况**选一条**，把 `RUN_ID` 换成核对过的运行 ID。

```bash
python -m edgewright accept 1 --expected RUN_ID -w ./team-demo
python -m edgewright return 1 --expected RUN_ID --reason "补齐电压依据并重新评审" -w ./team-demo
```

退回会使受影响的下游交付失效并重排，新版交付后需重新发起评审。验收只记录项目决定，采纳工程输入提案另用 `adopt`，不触发采购或生产。

## 4. 改派、交接和记忆

以下另建一张研判单并转给电源工程师。示例假定新单号为 #5，请以 `assign` 输出为准。

```bash
python -m edgewright assign components --title "复核电源预算。" -w ./team-demo
python -m edgewright team transfer --task 5 --agent power -w ./team-demo
python -m edgewright team takeover --task 5 -w ./team-demo
python -m edgewright team resume_task --task 5 -w ./team-demo
```

- **改派**保留工单号和历史。新成员须具备所需职责及工具。会签人已锁定，独立评审不能自审。运行中的本地计算须先结束。
- **人工接管**适用于研判单。接管或改派会撤销旧的执行凭据，已发送的模型请求仍可能计费。接管后可用 `team human` 交付，或用 `team resume_task` 恢复自动领取。已有未答问题时先答复。
- **暂停成员**用 `pause power`，恢复用 `resume power`，作用于成员后续领取。`team resume_task` 只处理一张非问询等待单。

通过会签并接收 #1 后，可以记录决策、检索依据、导出个人工作区。

```bash
python -m edgewright note components "交接时列出每个候选的手册版本。" -w ./team-demo
python -m edgewright team remember --kind decision --task 1 --body "按 1.71 至 1.89 V 筛查。" -w ./team-demo
python -m edgewright team remember --kind lesson --body "评审供电时同时列出上下限和容差来源。" -w ./team-demo
python -m edgewright team hub --query "容差" -w ./team-demo
python -m edgewright team space --agent components -w ./team-demo
```

`--task` 绑定有效交付的运行版本，`--source selection` 可绑定已导入的选型输入。来源变化或交付失效后，旧记录仍可搜索，标为 `stale` 并退出后续研判依据。未绑定的项目通用记忆适合保存长期经验。

个人快照位于 `项目/.edgewright/company/people/成员ID/session.json`，包含成员信息、工单与相关会话。重新导出会更新快照。继续工作时以原项目数据库为准。授权外部模型或远程设备领取前，核对工作包中的岗位笔记、会话、决策、输入与上游交付，避免写入密钥或无关隐私。

## 5. 让项目按事件和时间继续推进

```bash
python -m edgewright team alarm --delay 0 --period 3600 --agent components --body "复查候选手册。" -w ./team-demo
python -m edgewright team signal --key rev-b --body "收到 B 版资料。" -w ./team-demo
python -m edgewright watch --once -w ./team-demo
python -m edgewright team hub -w ./team-demo
python -m edgewright team cancel_alarm --id 1 -w ./team-demo
```

- `alarm` 以秒计时。省略 `--period` 则只执行一次，循环最短 60 秒。指定成员会创建研判工单，省略成员则提醒群组。取消使用实际闹钟 ID。停机期间错过多次的同一提醒，恢复后合并处理一次。
- `signal` 适合导入脚本完成后通知调度器。同一项目的同一个 `--key` 只生效一次，资料再次更新时换用新版本键。发送事件本身不会导入文件。
- `watch --once` 处理一次到期待办和就绪工单。持续运行用 `python -m edgewright watch --poll 3 --jobs 4 -w ./team-demo`，按 Ctrl+C 退出。仅设置提醒或打开网页不会启动后台进程。
- 默认只执行本地工具。确实要让已绑定的模型自动研判时，先检查[外发范围与绑定](models.md)及[用量与额度](usage.md)，再运行 `python -m edgewright watch --model bound --max-turns 3 -w ./team-demo`。这次进程最多领取三次模型任务，重启会重置进程上限。`host` 仍由宿主主动领取。

**断线后先看 `status`、`team hub` 和 `show 工单号`。** 监听器会恢复符合条件的超时本地计算。临时服务故障按等待时间退避，恢复后仍需有效授权和额度。外部执行者领取超时后，先核对已有结果和费用，再对失败单执行 `python -m edgewright retry 工单号 -w ./team-demo`。需要从另一台电脑续接或手机审批时，按[远程节点与手机审批](remote.md)重新核对本次授权范围。
