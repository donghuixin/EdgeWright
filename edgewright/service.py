"""Small shared boundary for the desktop UI and hosted MCP tools."""

from edgewright_mcp.config import atomic_write_json
from edgewright_mcp.native import CliLcedaBackend, operate
from edgewright_mcp.transaction import snapshot_fingerprint

from .native_handoff import native_write_guard, note_schematic_change
from .planning import demo, suggest, wish
from .workflow import propose, schedule


def request(company, action, data=None, *, owner=False):
    p = data or {}
    if action in ("knowledge.index", "knowledge.search"):
        from .knowledge import dispatch

        return dispatch(company, action[10:], p)
    if action == "status":
        return company.status()
    if action in ("usage", "limit") and (owner or action == "usage"):
        from . import usage

        if action == "usage":
            return usage.report(company)
        return usage.set_limit(company, **p)
    if owner and action == "space":
        from .collab import manifest

        return manifest(company, p["agent"])
    if action == "checkpoint":
        from .collab import checkpoint

        return checkpoint(company, **p)
    if owner and action in (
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
    ):
        from .collab import dispatch

        return dispatch(company, action, p)
    if action == "new":
        return {"agent": company.new(**p)}
    if action == "specialize":
        return company.specialize(**p)
    if action == "member":
        return company.member(**p)
    if action == "put":
        return company.put(**p)
    if action == "get":
        return company.get(p["source"])
    if action in ("architect", "staff"):
        from .architect import preview, staff

        return (preview if action == "architect" else staff)(company, **p)
    if action == "suggest":
        return {"roles": suggest(p["text"])}
    if action == "wish":
        return wish(company, **p)
    if action == "propose":
        return propose(company)
    if action == "schedule":
        return schedule(company, **p)
    if action == "assign":
        return {"task": company.assign(**p)}
    if action == "demo":
        return demo(company, p["size"])
    if action == "run":
        return company.run(p.get("jobs", 4))
    if action == "show":
        return company.show(**p)
    if action == "retry":
        return company.decide(p["task"], "retry")
    if owner and action == "adopt":
        return company.adopt(**p)
    if owner and action == "decide":
        if p.get("decision") == "accept" and not p.get("expected"):
            raise ValueError("缺少待验收运行 ID")
        return company.decide(**p)
    raise ValueError("操作不在岗位权限内")


def preview_path(company, snap):
    return company.root / "previews" / (snapshot_fingerprint(snap) + ".json")


async def render_page(cli, company, session, snap):
    import math

    # Fit to visible diagram features, keeping CAD units for overlays and hit testing.
    points = [(p["x_grid"], p["y_grid"]) for p in snap["parts"]]
    for k in ("texts", "flags"):
        points.extend((p["x"], p["y"]) for p in snap["geometry"][k])
    for w in snap["geometry"]["wires"]:
        a = w["line"]
        for line in a if a and isinstance(a[0], list) else [a]:
            points.extend(zip(line[::2], line[1::2]))
    if not points:
        points = [(0, 0), (1200, 800)]
    xs, ys = zip(*points)
    pad = max(80, (max(xs) - min(xs)) * 0.07, (max(ys) - min(ys)) * 0.07)
    region = dict(
        minX=math.floor(min(xs) - pad),
        maxX=math.ceil(max(xs) + pad),
        minY=math.floor(min(ys) - pad),
        maxY=math.ceil(max(ys) + pad),
    )
    args = dict(
        project=snap["project"], document=snap["document"], region=region, width=2600
    )
    result = await cli.run_script("preview.js", args, session)
    if result.get("document") != snap["document"] or not result.get(
        "png", ""
    ).startswith("iVBOR"):
        raise ValueError("原生预览未返回目标图页 PNG")
    atomic_write_json(preview_path(company, snap), result)
    return result["title"]


async def native(company, action, data):
    cli = CliLcedaBackend()
    if action == "probe":
        return await cli.probe()
    if action == "docs":
        return await cli.inspect(data.get("area", "api"), data.get("query", ""))
    guard = native_write_guard(company, action, data.get("patch"), data.get("expected"))
    result = await operate(cli, company.workspace, action, **data, before_write=guard)
    if action == "snapshot":
        note_schematic_change(company, result)
        result["sync"] = company.put(result["type"], result)
        if result["type"] == "page":
            try:
                result["preview_title"] = await render_page(
                    cli, company, data["session"], result
                )
            except (RuntimeError, ValueError, OSError, KeyError) as exc:
                result["preview_error"] = str(exc)[:230]
    return result
