"""EdgeWright project commands. Every command uses the same durable company state."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import models
from .catalog import ACTIONS, encode
from .company import Company
from .planning import demo, suggest, wish


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-w", "--workspace", default=argparse.SUPPRESS, help="项目目录")
    common.add_argument(
        "--json", action="store_true", default=argparse.SUPPRESS, help="JSON 输出"
    )
    top = argparse.ArgumentParser(
        prog="python -m edgewright",
        description="EdgeWright 硬件设计工作台",
        parents=[common],
    )
    subs = top.add_subparsers(dest="cmd", required=True)

    def command(name, help_text):
        return subs.add_parser(name, help=help_text, parents=[common])

    for name, help_text in (
        ("init", "初始化项目"),
        ("roles", "列出岗位、工具与默认技能"),
        ("status", "查看团队与工单"),
    ):
        command(name, help_text)
    p = command("new", "招聘工程师，可重复创建同岗成员")
    p.add_argument("role")
    p.add_argument("--name")
    p.add_argument(
        "--profile", default="host", help="host、codex 或已添加的模型配置 ID"
    )
    p = command("bind", "更换工程师研判模型")
    p.add_argument("agent")
    p.add_argument("profile")
    p = command("models", "管理当前用户的 API 配置")
    model_cmd = p.add_subparsers(dest="operation", required=True)
    model_cmd.add_parser("list", help="列出配置，不联网", parents=[common])
    add = model_cmd.add_parser(
        "add", help="添加 API 配置，密钥从环境变量读取", parents=[common]
    )
    add.add_argument("profile")
    add.add_argument("--provider", choices=list(models.DEFAULTS), required=True)
    add.add_argument("--model", required=True)
    add.add_argument("--base-url", help="含版本路径的 API 根地址")
    keys = add.add_mutually_exclusive_group()
    keys.add_argument("--key-env", help="密钥所在的环境变量名")
    keys.add_argument("--no-key", action="store_true", help="仅用于免密回环服务")
    add.add_argument("--timeout", type=int, default=120)
    add.add_argument("--input-per-million", type=float)
    add.add_argument("--output-per-million", type=float)
    add.add_argument("--currency", default="USD")
    add.add_argument("--replace", action="store_true")
    for operation, label in (
        ("remove", "删除配置"),
        ("test", "发送一次无项目数据的短文本请求，可能计费"),
    ):
        model_cmd.add_parser(operation, help=label, parents=[common]).add_argument(
            "profile"
        )
    p = command("specialize", "从岗位模板派生新岗位")
    p.add_argument("code")
    for opt in ("like", "title", "mission"):
        p.add_argument("--" + opt, required=True)
    for name, help_text in (
        ("pause", "暂停领取"),
        ("resume", "恢复领取"),
        ("note", "追加交接笔记"),
    ):
        p = command(name, help_text)
        p.add_argument("agent")
        if name == "note":
            p.add_argument("text")
    command("usage", "查看当前项目模型用量与费用")
    p = command("limit", "设置或清除项目、工程师、模型配置的额度")
    p.add_argument(
        "--scope", choices=("project", "profile", "agent"), default="project"
    )
    p.add_argument("--target", default="")
    p.add_argument("--max-calls", type=int)
    p.add_argument("--max-tokens", type=int)
    p.add_argument("--max-cost", type=float)
    p.add_argument("--currency", default="USD")
    p.add_argument("--clear", action="store_true")
    p = command("watch", "常驻调度，默认仅本地工具")
    p.add_argument("--poll", type=float, default=3)
    p.add_argument("--once", action="store_true")
    p.add_argument("--model", choices=("bound",))
    p.add_argument("--max-turns", type=int, default=0)
    p.add_argument("--jobs", type=int, default=4)
    p = command("team", "工程协作、交接、会签、定时和记忆")
    p.add_argument(
        "op",
        choices=(
            "hub",
            "post",
            "ask",
            "reply",
            "transfer",
            "takeover",
            "resume_task",
            "human",
            "panel",
            "discuss",
            "remember",
            "alarm",
            "cancel_alarm",
            "signal",
            "space",
            "checkpoint",
        ),
    )
    p.add_argument("--body", default="")
    p.add_argument("--agent")
    p.add_argument("--task", type=int)
    p.add_argument("--id", type=int)
    p.add_argument("--run")
    p.add_argument("--send", action="store_true")
    p.add_argument("--query", default="")
    p.add_argument("--kind", choices=("decision", "lesson"), default="decision")
    p.add_argument("--source", default="")
    p.add_argument("--delay", type=int, default=60)
    p.add_argument("--period", type=int, default=0)
    p.add_argument("--key")
    p.add_argument("--reviewers", nargs="+")
    p = command("architect", "由总架构师按首板需求分工，默认只预览")
    p.add_argument("text", nargs="?", default="", help="研发目标，留空按项目输入规划")
    p.add_argument(
        "--mode",
        choices=("auto", "merge", "split"),
        default="auto",
        help="布局/布线合拆策略",
    )
    p.add_argument("--groups", help="完整分组 JSON 文件，二维岗位 ID 数组")
    p.add_argument(
        "--apply", action="store_true", help="按当前输入创建或更新本项目研发分工"
    )
    p = command("wish", "从产品愿望组队，默认仅派工，可预览")
    p.add_argument("text")
    p.add_argument("--roles", nargs="+")
    p.add_argument("--preview", action="store_true")
    p = command("plan", "按当前设计输入推荐工程工单")
    p.add_argument("--apply", action="store_true", help="创建并复用团队与工单")
    p = command("assign", "指定岗位实例与前置工单")
    p.add_argument("agent")
    p.add_argument("action", nargs="?", choices=list(ACTIONS), default="consult")
    p.add_argument("--title")
    p.add_argument("--input", dest="source")
    p.add_argument("--after", type=int, nargs="*", default=[])
    p.add_argument("--resource", default="")
    p = command("put", "导入或修订一份设计输入")
    p.add_argument("source")
    p.add_argument("path")
    command("get", "输出当前输入").add_argument("source")
    p = command("protection", "查看保护六问和本板位号统计")
    p.add_argument("--target", nargs=2, type=int, metavar=("MIN", "MAX"), help="设置本板下一版位号优化目标")
    p = command("claim", "宿主领取一份研判任务")
    p.add_argument("--task", type=int)
    p.add_argument("--lease", type=int, default=900)
    for cmd, label in (("complete", "宿主提交建议"), ("heartbeat", "续期领取")):
        p = command(cmd, label)
        p.add_argument("run")
        p.add_argument("--token", help="也可通过 EW_TOKEN 环境变量提供")
        if cmd == "complete":
            p.add_argument("answer_file")
    p = command("show", "查看交付、校验结果与历史")
    p.add_argument("task", type=int)
    p.add_argument("--attempt", type=int)
    for name, help_text in (
        ("accept", "用户验收交付"),
        ("return", "退回并重排下游"),
        ("retry", "重试执行失败的任务"),
    ):
        p = command(name, help_text)
        p.add_argument("task", type=int)
        p.add_argument("--reason", default="", required=name == "return")
        p.add_argument("--expected", help="指定要验收的运行 ID")
    for cmd, label in (
        ("run", "执行所有就绪的本地检查"),
        ("demo", "在空项目中重放示例"),
    ):
        p = command(cmd, label)
        p.add_argument("-j", "--jobs", type=int, default=4)
        if cmd == "demo":
            p.add_argument("size", choices=["solo", "pair", "full"])
            p.add_argument("--plan-only", action="store_true")
        else:
            p.add_argument(
                "--max-turns", type=int, default=1, help="本次允许的最多模型调用数"
            )
            p.add_argument(
                "--model", help="授权 bound 按成员配置执行，或指定 codex / API 配置 ID"
            )
    p = command("adopt", "用户明确采纳一份工程输入提案")
    p.add_argument("task", type=int)
    p.add_argument("--expected", required=True, help="研判运行 ID")
    p.add_argument("--previous", default="", help="覆盖旧输入时需要本次预览的 sha256")
    p = command("archive", "从无界面 CLI 会话读取工程全部原理图和 PCB 快照")
    p.add_argument("--session", required=True)
    p.add_argument("--skip-previews", action="store_true")
    p = command("serve", "启动本机硬件工作台")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--open", action="store_true")
    p.add_argument(
        "--view",
        choices=("work", "architect", "team", "collab", "models", "knowledge", "director"),
        default="work",
        help="启动时打开指定工作区",
    )
    p.add_argument(
        "--enable-codex", action="store_true", help="启用本机用户逐单选择模型执行"
    )
    p.add_argument(
        "--enable-models",
        action="store_true",
        help="允许在工作台逐单授权已绑定的 API 与 Codex CLI",
    )
    p = command("eda", "透传官方 CLI，示例 eda -- doctor")
    p.add_argument("args", nargs=argparse.REMAINDER)
    return top


def dispatch(a):
    import os

    cmd = a.cmd
    if cmd == "models":
        if a.operation == "list":
            return {
                "file": str(models.path()),
                "profiles": models.available(enable_models=True, details=True),
            }
        if a.operation == "test":
            return models.test_connection(a.profile)
        if a.operation == "remove":
            return models.remove(a.profile)
        return models.add(
            a.profile,
            a.provider,
            a.model,
            base_url=a.base_url,
            key_env="" if a.no_key else a.key_env,
            timeout=a.timeout,
            input_per_million=a.input_per_million,
            output_per_million=a.output_per_million,
            currency=a.currency,
            replace=a.replace,
        )
    if cmd == "eda":
        from edgewright_mcp.native import forward

        args = a.args[1:] if a.args[:1] == ["--"] else a.args
        raise SystemExit(forward(args or ["--help"]))
    if cmd == "wish" and a.preview:
        return {"roles": a.roles or suggest(a.text)}
    c = Company(getattr(a, "workspace", "."))
    if cmd == "protection":
        return c.protection_review(a.target)
    if cmd == "watch":
        from .runner import watch

        return watch(
            c,
            poll=a.poll,
            once=a.once,
            jobs=a.jobs,
            model=a.model,
            max_turns=a.max_turns,
        )
    if cmd in ("team", "limit", "usage"):
        from .service import request

        if cmd == "usage":
            return request(c, "usage")
        if cmd == "limit":
            has_value = any(
                n is not None for n in (a.max_calls, a.max_tokens, a.max_cost)
            )
            if a.clear == has_value:
                raise ValueError("请指定额度或单独使用 --clear 清除该条额度")
            return request(
                c,
                "limit",
                dict(
                    scope=a.scope,
                    target=a.target,
                    max_calls=a.max_calls,
                    max_tokens=a.max_tokens,
                    max_cost=a.max_cost,
                    currency=a.currency,
                ),
                owner=True,
            )
        params = {"body": a.body, "task": a.task, "agent": a.agent or ""}
        if a.op == "hub":
            params = {"q": a.query, "room": a.agent or "", "task": a.task}
        elif a.op == "remember":
            params = {
                "body": a.body,
                "kind": a.kind,
                "task": a.task,
                "source": a.source,
            }
        elif a.op == "post":
            params.update(room=a.agent or "team", send=a.send)
        elif a.op == "ask":
            params.update(target=a.agent or "owner")
        elif a.op == "reply":
            params.update(question=a.id)
        elif a.op == "alarm":
            params.update(delay=a.delay, period=a.period)
        elif a.op == "cancel_alarm":
            params.update(id=a.id)
        elif a.op == "signal":
            params.update(key=a.key, body=a.body or a.key)
        elif a.op in ("panel", "discuss"):
            params.update(reviewers=a.reviewers)
        elif a.op == "checkpoint":
            params = {
                "run": a.run,
                "token": os.environ.get("EW_TOKEN", ""),
                "body": a.body,
            }
        return request(c, a.op, params, owner=True)
    if cmd == "architect":
        from .architect import preview, staff

        groups = json.loads(Path(a.groups).read_text("utf-8-sig")) if a.groups else None
        plan = preview(c, text=a.text, mode=a.mode, groups=groups)
        if not a.apply:
            return plan
        return staff(
            c, text=a.text, mode=a.mode, groups=groups, fingerprint=plan["fingerprint"]
        )
    if cmd == "adopt":
        return c.adopt(a.task, a.expected, a.previous)
    if cmd == "archive":
        import asyncio

        from edgewright_mcp.native import CliLcedaBackend

        from .archive import archive

        return asyncio.run(
            archive(c, CliLcedaBackend(), a.session, not a.skip_previews)
        )
    if cmd == "serve":
        from .web import serve

        return serve(c, a.port, a.open, a.enable_codex, a.enable_models, a.view)
    if cmd == "roles":
        return c.roles()
    if cmd in ("init", "status"):
        return c.status()
    if cmd == "new":
        return {"id": c.new(a.role, a.name, a.profile), "profile": a.profile}
    if cmd == "bind":
        member = c.member(a.agent, profile=a.profile)
        return {"id": member["id"], "profile": member["profile"]}
    if cmd == "specialize":
        return c.specialize(a.code, a.like, a.title, a.mission)
    if cmd in ("pause", "resume", "note"):
        return (
            c.member(a.agent, note=a.text)
            if cmd == "note"
            else c.member(a.agent, paused=cmd == "pause")
        )
    if cmd == "wish":
        return wish(c, a.text, a.roles)
    if cmd == "plan":
        from .workflow import propose, schedule

        plan = propose(c)
        return schedule(c, plan["fingerprint"]) if a.apply else plan
    if cmd == "assign":
        return {
            "task": c.assign(
                a.agent,
                a.action,
                title=a.title,
                source=a.source,
                after=a.after,
                resource=a.resource,
            )
        }
    if cmd == "put":
        return c.put(a.source, json.loads(Path(a.path).read_text("utf-8-sig")))
    if cmd == "get":
        return c.get(a.source)
    if cmd == "show":
        return c.show(a.task, a.attempt)
    if cmd in ("accept", "return", "retry"):
        return c.decide(a.task, cmd, a.reason, a.expected)
    if cmd == "claim":
        return c.claim(task=a.task, lease=a.lease) or {"ready": False}
    if cmd in ("heartbeat", "complete"):
        token = a.token or os.environ.get("EW_TOKEN", "")
        if cmd == "heartbeat":
            return {"until": c.heartbeat(a.run, token)}
        return c.complete(a.run, token, Path(a.answer_file).read_text("utf-8-sig"))
    if cmd == "demo":
        status = demo(c, a.size)
        return status if a.plan_only else c.run(a.jobs)
    return c.run(a.jobs, a.model, a.max_turns)


def main():
    a = parser().parse_args()
    # A worker must be able to decode its lease even on a Windows GBK pipe.
    if getattr(a, "json", False) and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = dispatch(a)
        if result is None:
            return 0
        if getattr(a, "json", False):
            print(encode(result))
        elif a.cmd in ("init", "status", "run", "demo"):
            print(
                f"{result['name']} · CEO 用户 · {len(result['agents'])} 名工程师 · {len(result['tasks'])} 张工单"
            )
            for agent in result["agents"]:
                print(
                    f"  {agent['id']:<18} {agent['name']} · {agent['profile']}"
                    + (" [暂停]" if agent["paused"] else "")
                )
            for t in result["tasks"]:
                print(
                    f"#{t['id']:03d} {t['agent']:<16} {t['state']:<8} {t['verdict'] or '-':<7} "
                    f"{t['title']}  {t['summary'] or t['waiting'] or ''} {t['decision'] or ''}"
                )
        elif a.cmd == "roles":
            for code, r in result.items():
                print(
                    f"{code:<16} {r['title']} · {', '.join(r['tools'])} · {', '.join(r['skills'])}"
                )
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        if a.cmd == "archive" and result["errors"]:
            return 1
        if a.cmd in ("run", "demo") and any(
            t["state"] == "failed" for t in result["tasks"]
        ):
            return 1
        return 0
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RuntimeError,
        sqlite3.Error,
    ) as exc:
        print(f"EdgeWright · {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
