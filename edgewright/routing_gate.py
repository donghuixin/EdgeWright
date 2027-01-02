"""Check the current upstream evidence before dispatching a routing job."""

import json


def review_only_reason(sources):
    index = sources.get("eda-index")
    if not index or "body" not in index:
        return ""
    manifest = json.loads(index["body"])
    if manifest.get("review_only") is True:
        return "仅供复核，布局和布线未放行。" + str(manifest.get("review_note") or "")
    return ""


def needs_check(records, label, *, reviewed=False, verify=None):
    for t in sorted(records, key=lambda row: row["id"]):
        tag = f"{label} #{t['id']}"
        if not t.get("active", True) or t["state"] == "superseded":
            return f"{tag} 的基线已更新"
        if t["state"] == "failed" or t["verdict"] == "block":
            return f"{tag} 未通过"
        if t["state"] != "done":
            return f"等待{tag}"
        accepted = reviewed and t["verdict"] == "review" and t["decision"] == "accepted"
        if not t["run"] or (t["verdict"] != "pass" and not accepted):
            return f"{tag} 待签收" if reviewed else f"{tag} 尚未通过"
        if verify is not None:
            try:
                verify(t)
            except (OSError, ValueError) as exc:
                return f"{tag} · {exc}"
    return ""


def native_review_wait(graph, sources, *, dependencies=None, pcb_hash=None, pcb=None, verify=None):
    reason = review_only_reason(sources)
    if reason:
        return reason
    index = sources.get("eda-index")
    if not index:
        return "缺少同版嘉立创工程归档"
    manifest = json.loads(index["body"])
    docs = manifest.get("documents", [])
    pages = [d for d in docs if d.get("type") == "page"]
    if manifest.get("schematic_changed"):
        return "原理图已修改，需重新归档并复核"
    if manifest.get("errors") or not manifest.get("project") or not pages:
        return "原理图归档不完整，需补齐全项目图页"
    pcbs = [d for d in docs if d.get("type") == "pcb"]
    if pcb is not None:
        if pcb.get("project") != manifest["project"] or pcb.get("type") != "pcb":
            return "当前 PCB 与原理图归档不属于同一工程"
        pcbs = [d for d in pcbs if d.get("uuid") == pcb.get("document")]
    elif pcb_hash is not None:
        pcbs = [d for d in pcbs if pcb_hash and d.get("hash") == pcb_hash]
    if (pcb is not None or pcb_hash is not None) and len(pcbs) != 1:
        return "当前 PCB 基线与原理图归档不一致，请归档当前工程"

    def review_documents(documents, action, label):
        reviews = {t["source"]: t for t in graph.values()
                   if t["action"] == action and t.get("active", True)
                   and t["state"] != "superseded"}
        required = []
        for doc in documents:
            key = doc.get("key")
            row = sources.get(key)
            if not row:
                return f"{label}缺少文档快照"
            snap = json.loads(row["body"])
            if not doc.get("hash") or not doc.get("uuid") or (
                snap.get("project"), snap.get("document"), snap.get("snapshot_hash")
            ) != (manifest["project"], doc["uuid"], doc["hash"]):
                return f"{label}的归档已变化，需同步并复核新版"
            if action == "placement_review" and pcb is not None:
                from .engineering import inspect_native_placement, native_placement_fingerprint

                live = inspect_native_placement(pcb)["data"]["placement_fingerprint"]
                if not live or live != native_placement_fingerprint(snap):
                    return "器件布局或焊盘已变化，需重新归档并复核布局"
            review = reviews.get(key)
            if not review:
                return f"缺少{label}工单 " + (doc.get("title") or key)
            if dependencies is not None and review["id"] not in dependencies:
                return f"布线须关联当前{label} #{review['id']}"
            required.append(review)
        return needs_check(required, label, reviewed=True, verify=verify)

    reason = review_documents(pages, "page_review", "原理图复核")
    if reason:
        return reason
    if not pcbs:
        return "缺少同版嘉立创 PCB 布局归档"
    return review_documents(pcbs, "placement_review", "布局复核")


def routing_wait(task, graph, sources, *, verify=None):
    if task["action"] in ("place", "route"):
        reason = review_only_reason(sources)
        if reason:
            return reason
    if task["action"] != "route":
        return ""

    upstream = {}
    todo = list(task["deps"])
    while todo:
        tid = todo.pop()
        if tid not in upstream:
            upstream[tid] = graph[tid]
            todo.extend(graph[tid]["deps"])

    def prerequisites(*actions):
        return [t for t in upstream.values() if t["action"] in actions]

    blueprints = prerequisites("blueprint")
    reason = needs_check(blueprints, "原理图复核", verify=verify)
    if reason:
        return reason

    if "eda-index" in sources:
        reason = native_review_wait(graph, sources, dependencies=upstream, verify=verify)
        if reason:
            return reason
    elif not blueprints:
        return "缺少同版原理图复核"

    layout = prerequisites("place")
    if blueprints:
        layout = [t for t in layout if t["source"] in {s["source"] for s in blueprints}]
    if not layout:
        return "缺少同版布局工单"
    reason = needs_check([*layout, *prerequisites("fit")], "布局复核", verify=verify)
    if reason:
        return reason

    for t in sorted(upstream.values(), key=lambda row: row["id"]):
        if not t.get("active", True) or t["state"] != "done" or t["verdict"] == "block" or t.get("needs_revision"):
            return f"前置工单 #{t['id']} 尚未满足布线条件"
    return ""
