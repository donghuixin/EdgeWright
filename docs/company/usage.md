# 按项目管理研判次数、Token 和费用

[返回工作台](README.md) · [接入模型](models.md) · [计量代码](../../edgewright/usage.py)

本地求解、人工接管和离线排程不调用模型。项目账本按**非本地研判的领取次数**计数，每张新领取的工单留一条记录，包括失败、重试和未交付的领取。只有模型服务实际提供的数字才会进入用量列。桌面宿主或 Codex CLI 未返回用量时显示未知。

## 1. 设置一个额度

下面的命令不会发出模型请求。在仓库根目录执行，使用自己的项目目录替换 `./demo`。工程师 ID 先用 `status` 查看，模型配置名先用 `models list` 查看。

```bash
python -m edgewright usage -w ./demo
python -m edgewright limit --scope project --max-calls 20 -w ./demo
python -m edgewright status -w ./demo
python -m edgewright models list
```

项目中已有 `layout` 工程师和 `review` 模型配置时，可以继续指定更小的范围。三层限制同时生效，任意一层不满足就不能继续领取。给模型设限会累计项目内所有绑定它的工程师，给工程师设限则跨其不同模型累计。

```bash
python -m edgewright limit --scope agent --target layout --max-calls 5 -w ./demo
python -m edgewright limit --scope profile --target review --max-tokens 50000 --max-cost 3 --currency USD -w ./demo
python -m edgewright usage --json -w ./demo
python -m edgewright limit --scope profile --target review --clear -w ./demo
```

同一范围和目标的下一条设置会替换该条的所有字段。若希望同时限制次数和金额，在同一条命令写齐。用 `--clear` 删除一条限制，历史消耗仍保留。指定 `--max-calls 0` 可阻止该范围的新研判。CLI 的 `run --max-turns` 控制本次运行，长期项目额度跨进程和多次运行累计。

## 2. 为 API 填写参考单价

下列单价仅为命令示例。请按当前合同核实模型、币种、区域、缓存折扣及阶梯费率。示例只是本地注册，实际接入仍需按[模型教程](models.md)设置环境变量。配置名已存在时，修改需提供完整参数并加 `--replace`。

```bash
python -m edgewright models add review --provider responses --model YOUR_MODEL_ID --input-per-million 2 --output-per-million 4 --currency USD
```

- **服务实报**。若兼容接口明确返回 `usage.cost` 和三位 `usage.currency`，账本标为 `reported`。没有币种的费用不直接采用。
- **本地估算**。如配置了两项每百万 Token 单价，且输入加输出与总数一致，按输入量乘输入价加输出量乘输出价，再除以一百万。100 输入、25 输出在上面假设下为 0.0003 USD。标记为 `estimated`。计价采用领取时的配置，改价不会追溯改写历史。
- **未知金额**。缺少单价、缺少用量或口径不符时，金额留空。不同币种各自汇总，不换汇。缓存折扣、税费、阶梯计价、额外工具及订阅费用不在该估算中。实际费用以服务商账单为准。

## 3. 读账本与处理等待

`total` 为项目累计，`agents` 和 `profiles` 按成员与模型配置分组，`entries` 是可追到工单与尝试编号的明细。`calls` 含在途和失败的已领取研判，`active` 为尚未结束的领取。`input_tokens`、`output_tokens`、`total_tokens` 只合计已知部分，`unknown_tokens` 记录总量未知的条数。`costs` 按币种合计已知金额，`unknown_cost` 与 `estimated_cost` 是条数。零次领取与已领取但计量未知的情况分别显示零和空值。

- 额度检查和领取登记使用同一个 SQLite 写事务。两个工程师同时争夺最后一次机会时只允许一人领取。
- 启用 Token 或金额限额后，同一受限范围内上一单结束前不再接第二单。计量依赖模型响应，**最后一单仍可能越过预算**。限额控制后续领取，服务商提供的硬性限额另行配置。
- 受限范围已有未知用量，或金额预算缺单价、币种不一致时，后续领取暂停。先核对服务账单和目标范围。可为有计量的 API 配置独立额度，给桌面宿主和 CLI 使用次数上限。不要用零替换未知值。
- 服务返回 HTTP 429 等暂态错误时，传输层将 `Retry-After` 等待信息交给调度器，每次重试仍需相应调用授权。出现超时应先确认服务端执行和计费情况。
- 账本从升级后的新领取开始，不猜测旧工单的用量。项目外的 `models test`、宿主自己的额外对话或其他客户端独立发起的请求不计入这份账本。

## 计量依据

- [OpenAI 用量说明](https://developers.openai.com/api/docs/guides/token-counting)及 [Chat Completions 返回示例](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/)区分输入与生成 Token。输出以接口数字为准，不按可见文本长度估算。
- [Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create) 的缓存创建和缓存读取单独计数。此处将其并入输入量，用统一输入单价时可能与缓存费用有差异。
- [Gemini UsageMetadata](https://ai.google.dev/api/generate-content) 的提示已含缓存。工具提示计输入，候选和思考计输出，已包含的缓存不再重复相加。
