# 总架构师自主调度

一份计划可以覆盖多个已有的子项目。项目保留各自的工单、角色和交付。父工作区记录分工、跨板依赖、时限、预算和待确认事项。调度器只安排独立研判，正式工程沿用[设计与放行规则](delivery-workflow.md)。

## 用两块板试一次

在仓库根目录打开 PowerShell，准备 Python 3.11 以上、本机原生 Codex CLI 和有效登录。下例创建两个空子项目。已有工作台可直接用已有项目编号，跳过初始化。

```powershell
$root = "./lab"
python -m edgewright init -w "$root/.edgewright/company/projects/controller"
python -m edgewright init -w "$root/.edgewright/company/projects/adapter"
python -m edgewright.director -w $root draft --name "双板接口复核 01" --scope "仅核对接口、结构、供电和验证资料" --board controller "带 WiFi 和电池的四层主板，FPC 接外设" --board adapter "FPC 转接板，核对连接器与装配" --out review.json
```

**这一步不会调用模型。** 草稿根据需求安排岗位，不自动读取子项目的私有输入。检查 `review.json` 中的任务数、依赖和可外发资料。一次研判占一个调用名额，按工单数加少量补问设置总量。若设得比工单数少，到限会留下一部分未执行。

每个工单包括唯一编号 `id`、项目 `project`、岗位 `role`、标题 `title`、前置编号数组 `after`、本单的资料对象 `input`。资料可以包含版本、输入摘要、实测表摘录、来源及哈希。文件路径只会作为文字传递。无证据的项目保持待核。直接依赖允许跨板，指向同一计划中的编号。总架构师会拒绝环、重号、未知项目和任意执行动作。

把草稿中的宽泛问题换成与实物一一对应的稳定编号。下例可用作 `topics` 内容。

```json
{
  "cable-a": {"kind":"physical","question":"A 侧排线的接触面与针 1 照片是否齐全？"},
  "cable-b": {"kind":"physical","question":"B 侧排线的接触面与针 1 照片是否齐全？"},
  "interface": {"kind":"team","question":"汇总两板针脚与方向差异"},
  "envelope": {"kind":"goal","question":"若板框和外壳空间冲突，哪项可以改动？"},
  "fixture": {"kind":"authorization","question":"是否允许另行安排夹具试制？"}
}
```

同一编号被多个岗位引用，只出现一次，保留来源单号。相似文字不会自动合并不同板侧、极性或版本。未登记的问题仍可记录在交付正文，模型无法自行新增负责人待办。仅 `goal`、`physical`、`authorization` 进入负责人列表，`team` 留给岗位跟进。

## 授权和启动

下面按 4 小时、40 次、并行 2 单举例，请改为自己批准的上限。命令行只向现有子项目分派研判。计划内成员允许使用宿主或 Codex 绑定，此次研判统一使用 Codex CLI，原绑定保持不变。遇到暂停、占用或已绑定其他服务的成员会等待。完全缺少该岗位时自动增设成员。

```powershell
$state = python -m edgewright.director -w $root install review.json --minutes 240 --turns 40 --parallel 2 | ConvertFrom-Json
$state.jobs | Format-Table id,project,role,title,after
$plan = $state.plan
python -m edgewright.director -w $root watch $plan
```

`install` 固化清单。**最后一条命令启动真实调用并开始计时**。在第二个终端打开工作台，或直接进入已有工作台的「自主调度」。

```powershell
python -m edgewright serve -w ./lab --view director --open
```

查看工单编号可读研判、证据、前置及交接动作。暂停、恢复和结束本轮在页面右上角。已发出的请求继续结算。只打开网页不会自动调用模型。常驻进程独立于网页，可关闭浏览器。关机或退出进程后，在原父目录重新运行 `watch` 和相同计划编号。没有安装开机服务。

## 调度策略与故障恢复

- 先比对运行编号和证据摘要，按前置交付及项目轮换派工。每个项目优先选空闲且负荷较低的同岗成员。同板和跨板交付都要核对完整性。跨板传递前置摘要、问题、证据标识与后续动作。模型还会收到计划范围、本单输入、问题目录和本轮负责人回复。请勿附上密钥、私人对话或无关项目资料。
- 退修意见可以交给下游分析影响。这里所有工单均为 `consult`。模型的文字结果不能替代 ERC、DRC、原生布线、硬件实测、批准或签收。
- 在父工作区的 `.edgewright/company/director.sqlite` 串行登记预占，并在子项目登记运行与用量，提交后才启动模型。不同进程共享次数、并发和截止时间。失败和不确定的已发调用不退款。单次最长 480 秒且受剩余时间限制。暂停时仍计时。CLI 回报的 token 数只做统计，缺失回执不按零收费推断。次数是 CLI 研判次数，不能据此推算服务商费用。
- 首轮优先。格式不完整或 CLI 暂不可用时等待 30 秒，在保留首轮额度后至多补正一次。暂停或卡住的岗位不妨碍独立分支。在途进程异常退出后先核对原记录，租期届满仍无结果则隔离，避免重复扣费。修订资料后以新名称生成新计划并单独授权。同一工作区每次仅允许一份计划，归档计划不能重置再跑。
- 所有工单交付后，有待确认事项就保持低频等待。没有新增资料时不再调用模型。补充回复仅作为技术资料，有余量时由总架构师合并尚未发出的补问。停止或到期后仅记录回复。点击结束后本轮不可恢复。
- 计划只认已列出的任务。已有工单、历史失败单、宿主任务、其他模型及普通 `watch` 仍按各自规则工作，独立调用不会扣减本计划的次数。页面心跳中断时先查进程和原计划，避免重建工作区。

```powershell
$s = python -m edgewright.director -w ./lab status | ConvertFrom-Json
$s | Select-Object name,state,spent,limit,deadline,heartbeat
$s.jobs | Format-Table id,project,agent,state,reason
python -m edgewright.director -w ./lab pause $s.plan
python -m edgewright.director -w ./lab resume $s.plan
```
