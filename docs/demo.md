**#嘉立创EDA AI生态热身赛**

一台 BLE 记录器要连续工作 120 小时。提高发射功率后，链路余量增加了 4 dB，估算续航却跌到 113.7 小时。送板前，还要找出柔性板的错接，并确认缺字段的快照不会覆盖上次结果。

[下载 1080p MP4，含提示音](https://github.com/donghuixin/EdgeWright/releases/download/demo-v1/EdgeWright-demo-1080p.mp4) · [目标验收表](https://github.com/donghuixin/EdgeWright/blob/demo-v1/docs/acceptance.md) · [逐条命令与原始输出](https://github.com/donghuixin/EdgeWright/blob/demo-v1/docs/demo-session.txt)

**完整画面回放**　下方动图保留全部 72 秒内容，降低了帧率，静音循环。若页面不播放，请下载上方 MP4。

![EdgeWright 设计复核全程演示](https://raw.githubusercontent.com/donghuixin/EdgeWright/demo-v1/docs/media/EdgeWright-demo.gif)

| 时间 | 操作与结果 |
|---|---|
| 00:00 | 说明使用场景和 120 小时续航目标。 |
| 00:06 | 对比两个版本，核对链路和电池预算，检出 6 项超限。 |
| 00:21 | 直接检查四针连接器，显示两处 SCL、SDA 错接和退出码 1。 |
| 00:31 | 在临时副本中对调两根信号线，复查 4 对触点全部匹配。 |
| 00:43 | 离线回放嘉立创 EDA 快照。降低发射功率后链路告警，删去字段后返回 2。核对状态文件未变，补齐字段重试。 |
| 01:00 | 总结完成范围、限制和复现步骤。 |

**实录范围**　为便于阅读，录制时用本地命令输入框调用仓库中的 Python 程序，保留实际输出和退出码，调整了输入与结果停留时间。右侧中文注解解释结果。三组离线流程均通过验收，使用合成数据，未连接桌面 EDA。通信、续航和装配估算仍需要样机验证。

**复现方法**　安装 Git 和 Python 3.9+ 后运行以下命令。三个案例只需标准库。预期输出 `All 3 examples passed.`，总退出码为 `0`。

```sh
git clone --branch demo-v1 --depth 1 https://github.com/donghuixin/EdgeWright.git
cd EdgeWright
python scripts/verify_examples.py all
```
