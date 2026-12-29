"""Build an editable engineering DAG from measured inputs, without inventing a board."""

from .catalog import ACTIONS, digest
from .company import event, rows, tasks


def propose(company):
    """Only include actions whose canonical sources exist, or depend on those actions."""
    state = company.status()
    inputs = state["inputs"]
    jobs = []

    def emit(role, action, deps=(), source=None, title=None):
        label, default = ACTIONS[action]
        src = source or default
        if src and src not in inputs:
            return None
        needs = [n for n in deps if n is not None]
        jobs.append(
            {
                "role": role,
                "action": action,
                "source": src,
                "title": title or label,
                "after": needs,
            }
        )
        return len(jobs) - 1

    if "eda-index" in inputs:
        for doc in documents(company, inputs):
            page = doc["type"] == "page"
            emit(
                "schematic" if page else "layout",
                "page_review" if page else "pcb_review",
                source=doc["key"],
                title="快照复核 · " + doc["title"].split("/")[-1].strip(),
            )
    else:
        emit("schematic", "page_review")
        emit("layout", "pcb_review")
    emit("product", "requirements")
    emit("architect", "budget")
    if "design" in inputs:
        design = company.get("design")
        if "link" in design.get("design", design):
            emit("rf", "link")
    emit("components", "select_parts")
    emit("components", "pinout")
    emit("library", "footprint")
    emit("power", "derating")
    emit("analog", "filter")
    emit("simulation", "transient")
    sch = emit("schematic", "blueprint")
    box = emit("mechanical", "envelope")
    place = emit("layout", "place", (sch, box))
    if place is not None:
        emit("mechanical", "fit", (place,))
    emit("assembly", "alignment")
    emit("flex", "mating")
    if "bus" in inputs:
        bus = company.get("bus")
        corridor = emit("routing", "corridor") if "corridors" in bus else None
        if "group_route" in bus:
            emit("routing", "route", (corridor,))
    pins = emit("embedded", "pinmux")
    if pins is not None:
        emit("firmware", "firmware", (pins,))
    emit("sourcing", "bom")
    emit("manufacturing", "dfm")
    if jobs:
        emit("test", "testplan", range(len(jobs)))
        emit("review", "audit", range(len(jobs)))
    return {"jobs": jobs, "fingerprint": digest([inputs, jobs])}


def documents(company, inputs):
    if "eda-index" not in inputs:
        return []
    docs = company.get("eda-index").get("documents", [])
    if not isinstance(docs, list):
        return []
    return [
        d
        for d in docs
        if isinstance(d, dict)
        and isinstance(d.get("key"), str)
        and d["key"].startswith("eda-")
        and d["key"] in inputs
        and d["key"] != "eda-index"
        and d.get("type") in ("pcb", "page")
        and isinstance(d.get("title"), str)
    ]


def schedule(company, fingerprint, selected=None):
    proposal = propose(company)
    if fingerprint != proposal["fingerprint"]:
        raise ValueError("输入在计划期间已变化，请刷新计划")
    jobs = proposal["jobs"]
    if not jobs:
        raise ValueError("尚无适用的工程输入")
    indexes = list(range(len(jobs))) if selected is None else selected
    if not indexes or not all(type(i) is int and 0 <= i < len(jobs) for i in indexes):
        raise ValueError("请选择计划中的工单")
    # Include dependencies for physical handoffs, but scope fan-in checks to selected work.
    required = set(indexes)
    for i in reversed(range(len(jobs))):
        if i in required and jobs[i]["action"] not in ("testplan", "audit"):
            required.update(jobs[i]["after"])
    with company.db() as db:
        inputs = {r["id"]: r for r in rows(db, "SELECT id,sha256,revision FROM inputs")}
        if fingerprint != digest([inputs, jobs]):
            raise ValueError("工程输入已变化，请刷新计划")
        available = rows(db, "SELECT * FROM agents WHERE paused=0 ORDER BY rowid")
        existing = tasks(db)
        agents = {a["id"]: a["role"] for a in available}
        assignment, created, reused = {}, [], []
        for i in sorted(required):
            job = jobs[i]
            deps = sorted(assignment[p] for p in job["after"] if p in required)
            role, action = job["role"], job["action"]
            if action in ("audit", "testplan") and not deps:
                raise ValueError("复核或测试需要至少一张工程工单")
            match = next(
                (
                    t
                    for t in existing.values()
                    if t.get("active", True)
                    and agents.get(t["agent"]) == role
                    and (t["action"], t["source"], t["deps"])
                    == (action, job["source"], deps)
                ),
                None,
            )
            if match:
                assignment[i] = match["id"]
                reused.append(match["id"])
                continue
            candidates = [a for a, r in agents.items() if r == role]
            if not candidates:
                a = company._new(db, role)
                agents[a] = role
                candidates.append(a)
            owner = min(
                candidates,
                key=lambda a: sum(
                    t["agent"] == a and t["state"] in ("queued", "running")
                    for t in existing.values()
                ),
            )
            task = company._assign(
                db, owner, action, title=job["title"], source=job["source"], after=deps
            )
            existing[task] = {
                "id": task,
                "agent": owner,
                "action": action,
                "source": job["source"],
                "deps": deps,
                "state": "queued",
            }
            assignment[i] = task
            created.append(task)
        event(db, "plan", f"新建 {len(created)} 张 · 沿用 {len(reused)} 张")
    return {"created": created, "reused": reused}
