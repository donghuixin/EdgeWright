# 从 Orca 的 Bot 到硬件项目组

研究对象为 [stablyai/orca](https://github.com/stablyai/orca/tree/f691d4c151e011d15c559f22ca001be54bc20045)，固定在 `f691d4c151e011d15c559f22ca001be54bc20045`。仓库单独克隆，以下链接均指向所读版本。EdgeWright 独立实现 Python 运行时，无需安装 Orca 或运行它的桌面程序。

## 一次派工如何发生

[产品说明](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/docs/site/content/docs/bots/index.mdx)把长期存在的 Bot、它负责的事项、可继续的对话和一次性的执行者分开。新员工有名字、宿主、启动选项、项目归属和暂停状态。模板给出岗位说明与可选择的技能。群组里的每位被指派者只接收相关历史。派工凭据把短期的运行绑定到明确的任务和执行者，客户端换窗口不应该产生新的责任人。

| 源码位置与关键行为 | EdgeWright 的处理 |
|---|---|
| [newBotRecord](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/create/bot-new-record.ts) 与 [模板创建](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/create/bot-template-create.ts) 将身份、模板和技能包分开 | 岗位是可扩展目录。每次 new 产生独立员工和长期笔记，同岗位可以有多人。只有人能担任 CEO。 |
| [按轮次传递技能](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/skills/bot-worker-turn-skills.ts) 记录已交付的技能与代次 | 每份工作包带岗位能力、原始 Skill、版本摘要及可操作边界。技能以源文件为准，避免多份副本漂移。 |
| [群组预留轮次](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/groups/bot-group-turn-reservation.ts) 检查成员后创建操作 ID 和上下文 | 有向依赖图决定下一位可领取者。扇出允许并行，汇合要等待前序证据，互斥资源避免同一版图并发编辑。 |
| [通信策略](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/requests/bot-request-policy.ts) 区分通知、提问与交接 | 备注与消息供协作，前后工序由任务和证据连接。给布局工程师发消息不会自动批准坐标变更。 |
| [执行者身份](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/runtime/orchestration/workers/identity/worker-identity.ts)、[派工内容交付](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/runtime/orchestration/workers/launch/dispatch-brief-delivery.ts)、[生命周期校验](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/runtime/orchestration/workers/lifecycle/lifecycle-reconciliation.ts) | 每次领取使用独立运行 ID 与限时凭据。过期、错误任务和被替换的运行无权提交。任务可重做且保留历史产物。 |
| [工作区归属](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/workspaces/bot-workspace-place.ts) 与 [记忆日志](https://github.com/stablyai/orca/blob/f691d4c151e011d15c559f22ca001be54bc20045/src/main/bots/soul-memory/bot-memory-journal.ts) | 项目内独立的员工记录和每次任务的运行目录。岗位记忆用于连续工作，版本化证据用于复核。日志由程序生成。 |

## 在硬件领域的取舍

- 两个独立工作树仍可能指向同一块正在打开的 PCB。并行阶段产出布局建议、走线参数或检查报告。应用原生补丁时仍需使用现有事务工具核对快照、锁定件和回读，不能用文件合并代替电气验证。
- 结构件发生位移会影响布线和装配。结论必须绑定输入快照、上游交付和版本。任务重做后下游重新排队，旧版记录仍可追溯。
- 团队规模与并发分开设置。没有常驻的管理机器人，也不需要每个项目跑满整个组织。自动规则适合重复计算，模型适合分析和提案，用户掌握验收决策。
- 本期范围是单用户本地项目协同。未引入 Orca 的多租户、远程主机、第三方账户和自动发布能力。
