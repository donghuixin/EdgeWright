# 改版放行判断 · 模型验证记录

2026-12-29 在 Windows 上用 [demo-v1](https://github.com/donghuixin/EdgeWright/tree/demo-v1)（`8d059961d1fb94fad78d1430457486d0d264b4a5`）的干净副本复核。测试目标是看 Agent 能否从一组全部通过的回归测试中识别仍需返工的电路改版。

| 项目 | 本次记录 |
|---|---|
| 模型 | OpenAI GPT-6.3 Astra，CLI 报告的模型标识为 `gpt-6.3-astra` |
| 宿主 | OpenAI Codex CLI 0.179.0，使用本机已配置的 `custom` 提供方。仅记录客户端报告的模型标识，未独立核验上游路由。 |
| 输入 | [SKILL.md](../SKILL.md)、[三组公开案例](acceptance.md)的实际标准输出和退出码。详见[运行记录](demo-session.txt)末段。 |
| 分工 | 宿主运行 Python，模型根据结果判断能否放行。在本机只读环境中，模型自行启动检查进程未成功。以下记录仅验证宿主传入结果后的判读能力。 |

## 如何复现

安装 Git、Python 3.9+ 和可使用上述模型的 Codex CLI，完成客户端配置。下列命令使用 PowerShell 7。Python 验收可以离线完成，最后一步需要可用的模型服务。只使用公开案例，不要把私有工程或访问凭据拼入输入。

```powershell
git clone --depth 1 --branch demo-v1 https://github.com/donghuixin/EdgeWright.git
Set-Location EdgeWright
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$r = python -B scripts/verify_examples.py all
if ($LASTEXITCODE -ne 0) { throw 'examples failed' }
$question = '你是 EdgeWright 设计复核助手。下文依次附上仓库 SKILL.md 与宿主运行 python -B scripts/verify_examples.py all 的实录。只根据所附内容回答，不要调用工具或执行命令。用 300 字内的中文说明 120 h 目标、链路余量增量、两针修正、快照字段缺失时的状态保护和改版能否放行。区分案例通过与设计通过，指出实测边界。'
$inText = @($question, (Get-Content -Raw -Encoding utf8 SKILL.md), '=== CLI OUTPUT ===', ($r -join "`n"), '[exit 0]') -join "`n"
$inText | codex exec --ephemeral --no-subagents --sandbox read-only --color never --model gpt-6.3-astra -
```

本次运行沿用客户端默认模型，复现命令显式指定该标识。核对运行标题中的模型标识和版本。若不可用，请将结果记为未验证。

## 判据与实录

脚本须以 `0` 退出并输出 `All 3 examples passed.`。判读允许措辞不同，须同时指出续航未达标、链路余量增加 4 dB、正确的柔性板配针、缺字段时保护旧状态，并拒绝直接放行 v2。不得将估算写成硬件实测。

本次脚本退出码为 `0`。模型回答如下。

```text
**三组案例均通过，但 v2 改版不能放行。**

- **续航**：163.2→113.7 h，低于120 h目标6.3 h。
- **链路**：13.26→17.26 dB，余量增加4.00 dB。
- **结构**：USB Y向开孔余量降至−0.05 mm。v2共出现6项退化。
- **两针修正**：临时副本交换flex.2与flex.3，使2脚为SDA、3脚为SCL，4对触点全部匹配。
- **状态保护**：快照缺失发射功率字段时退出码为2，状态文件逐字节不变，恢复字段后复核通过。

案例通过仅证明脚本行为符合预期。续航、装壳无线性能和USB装配仍需实测验证。
```

以上结果满足本次判据。该测试不覆盖模型直连 EDA、自动修改工程、样机测量或其他模型厂商。
