"""Snapshot an entire JLCEDA project from an isolated CLI session, one document at a time."""

from pathlib import Path

from edgewright_mcp.native import exclusive
from edgewright_mcp.transaction import capture_snapshot
from .catalog import digest
from .service import render_page


async def archive(company, cli, session, preview=True):
    with exclusive("session:" + session), exclusive("project:" + str(Path(company.workspace).resolve())):
        running = await cli.active()
        own = next((s for s in running if s.get("sessionId") == session), None)
        if not own or not own.get("headless") or own.get("origin") != "cli":
            raise ValueError("批量读取需指定由 CLI 打开的独立无界面会话，避免切换用户编辑中的图页")
        tree = await cli.run_script("documents.js", session_id=session)
        project = tree["project"]
        documents = tree["documents"]
        if not documents:
            raise ValueError("没有找到可读取的文档")
        result = {"project": project, "title": tree.get("title"), "documents": [], "errors": []}
        active = tree.get("active")
        try:
            for doc in documents:
                try:
                    await cli.run_script("select.js", {"project": project, "document": doc["uuid"]}, session)
                    snap = await capture_snapshot(cli, company.workspace, session_id=session, persist=False)
                    if (snap["project"], snap["document"], snap["type"]) != (
                        project,
                        doc["uuid"],
                        doc["type"],
                    ):
                        raise ValueError("目标文档发生变化")
                    key = "eda-" + digest([project, doc["uuid"]])[:20]
                    row = {**doc, "key": key, "parts": len(snap["parts"]), "hash": snap["snapshot_hash"]}
                    if preview and doc["type"] == "page":
                        try:
                            row["preview"] = await render_page(cli, company, session, snap)
                        except (ValueError, RuntimeError, OSError, KeyError) as exc:
                            row["preview_error"] = str(exc)[:300]
                    snap["title"] = doc["title"]
                    row.update(company.put(key, snap))
                    result["documents"].append(row)
                except (RuntimeError, ValueError, OSError, KeyError) as exc:
                    result["errors"].append({"title": doc["title"], "error": str(exc)[:300]})
                    if "TIMEOUT" in str(exc).upper() or "超时" in str(exc):
                        active = None  # never issue another command into an indeterminate session
                        break
        finally:
            if active and any(doc["uuid"] == active for doc in documents):
                await cli.run_script("select.js", {"project": project, "document": active}, session)
        if result["documents"]:
            company.put("eda-index", result)
        return result
