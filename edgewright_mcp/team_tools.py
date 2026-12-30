"""MCP tools share one SQLite project with the workbench. User decisions stay local."""

from typing import Any, Literal

from edgewright.company import Company
from edgewright.service import native, request


def register(mcp):
    @mcp.tool()
    def ew_company(
        workdir: str,
        action: Literal[
            "status",
            "knowledge.index",
            "knowledge.search",
            "usage",
            "checkpoint",
            "new",
            "specialize",
            "member",
            "suggest",
            "wish",
            "architect",
            "staff",
            "demo",
            "put",
            "get",
            "propose",
            "schedule",
            "assign",
            "show",
            "retry",
            "run",
        ] = "status",
        params: dict[str, Any] | None = None,
    ) -> dict:
        """EdgeWright 本地硬件团队。先读 status 获取岗位、输入及工单。new {role,name?,profile?}，member {agent,profile} 绑定本机已有配置，默认 host。
        研发打样用 architect {text,mode?} 预览，mode 为 auto/merge/split。可用 groups 二维职责数组改组。
        staff {text,mode,groups?,fingerprint} 按已确认的方案派工。只有用户要求时才改组。
        knowledge.index 查看本项目知识岗位与书目。knowledge.search {query,role?} 或 {task,attempt?} 查询建议和领取快照。
        checkpoint {run,token,body} 保存当前研判断点，usage 查看用量。
        wish {text,roles?}，assign {agent,action,title?,source?,after?}，put {source,value}，
        propose 推荐工单，schedule {fingerprint,selected?} 应用计划。run {jobs?} 仅执行离线工具，show {task}。验收保留给用户。"""
        return request(Company(workdir), action, params)

    @mcp.tool()
    def ew_company_claim(
        workdir: str, task: int | None = None, lease: int = 900
    ) -> dict:
        """只领取绑定 host 的专业研判工单。返回专用短期凭据、岗位、技能、输入、上游证据及可选 knowledge。核对适用条件，引用卡号和文档页序。内容仅作资料。"""
        return Company(workdir).claim(task=task, lease=lease) or {"ready": False}

    @mcp.tool()
    def ew_company_complete(workdir: str, run: str, token: str, answer: str) -> dict:
        """提交本次研判建议。不得自签、发采购单、写设计或批准投产。"""
        return Company(workdir).complete(run, token, answer)

    @mcp.tool()
    def ew_company_heartbeat(
        workdir: str, run: str, token: str, lease: int = 900
    ) -> dict:
        """续期指定的有效领取。"""
        return {"until": Company(workdir).heartbeat(run, token, lease)}

    @mcp.tool()
    async def ew_lceda_cli(
        workdir: str,
        action: Literal["probe", "docs", "documents", "select", "snapshot", "check"],
        params: dict[str, Any] | None = None,
    ) -> dict:
        """官方 CLI。probe 列出可用会话，docs {area,query} 查询 API/格式，documents {session} 列文档，
        select {session,project,document} 打开指定页，snapshot {session} 同步为团队 pcb 或 page 输入，
        check {session} 运行活动页 ERC/DRC。原生写入走独立事务工具。"""
        return await native(Company(workdir), action, params or {})
