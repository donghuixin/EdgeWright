"""Small shared boundary for the desktop UI and hosted MCP tools."""
from .planning import demo, suggest, wish
from edgewright_mcp.native import CliLcedaBackend, operate


def request(company, action, data=None, *, owner=False):
    p = data or {}
    if action == "status":
        return company.status()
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
    if action == "suggest":
        return {"roles": suggest(p["text"])}
    if action == "wish":
        return wish(company, **p)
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
    if owner and action == "decide":
        if p.get("decision") == "accept" and not p.get("expected"):
            raise ValueError("缺少待验收运行 ID")
        return company.decide(**p)
    raise ValueError("操作不在岗位权限内")


async def native(company, action, data):
    cli = CliLcedaBackend()
    if action == "probe":
        return await cli.probe()
    if action == "docs":
        return await cli.inspect(data.get("area", "api"), data.get("query", ""))
    result = await operate(cli, company.workspace, action, **data)
    if action == "snapshot":
        result["sync"] = company.put(result["type"], result)
    return result
