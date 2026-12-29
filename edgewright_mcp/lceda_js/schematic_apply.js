// Schematic block annotation, wire/net-label placement, and immediate readback.
// Expects __EW_ARGS__ injected above this script body.
const args = typeof __EW_ARGS__ === "object" && __EW_ARGS__ ? __EW_ARGS__ : {};
const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc?.uuid || !doc.parentProjectUuid || doc.documentType !== 1) {
    throw new Error("Target document must be an open schematic page in LCEDA Pro.");
}
if (args.expectedProject && doc.parentProjectUuid !== args.expectedProject) {
    throw new Error(`Project mismatch: expected ${args.expectedProject}, active is ${doc.parentProjectUuid}`);
}
if (args.expectedDocument && doc.uuid !== args.expectedDocument) {
    throw new Error(`Document mismatch: expected ${args.expectedDocument}, active is ${doc.uuid}`);
}

const applied = { wires_added: 0, texts_added: 0, net_flags_added: 0 };

for (const note of args.annotations || []) {
    if (eda.sch_PrimitiveText?.create) {
        if (!await eda.sch_PrimitiveText.create(note.x ?? 100, note.y ?? 100, String(note.text || ""))) throw Error("注释写入失败");
        applied.texts_added += 1;
    }
}

for (const wire of args.wires || []) {
    if (eda.sch_PrimitiveWire?.create) {
        const line = Array.isArray(wire.points[0]) && wire.points.every(p=>p.length===2) ? wire.points.flat() : wire.points;
        if (!await eda.sch_PrimitiveWire.create(line, wire.net || undefined)) throw Error("导线写入失败");
        applied.wires_added += 1;
    }
}

for (const flag of args.netFlags || []) {
    const result = !flag.kind || flag.kind === "NetPort"
        ? await eda.sch_PrimitiveComponent.createNetPort(flag.direction || "BI", flag.net, flag.x, flag.y, flag.rotation || 0)
        : await eda.sch_PrimitiveComponent.createNetFlag(flag.kind, flag.net, flag.x, flag.y, flag.rotation || 0);
    if (!result) throw Error("网络标识写入失败");
    applied.net_flags_added += 1;
}

const components = await eda.sch_PrimitiveComponent.getAll("part", false);
const pinMap = {};
for (const c of components) {
    const ref = String(c.getState_Designator?.() || "");
    if (typeof c.getAllPins === "function") {
        try {
            const pins = await c.getAllPins();
            for (const p of pins || []) {
                const pinNum = String(p.getState_PinNumber?.() || p.pinNumber || "");
                const netName = String(p.getState_Net?.() || p.net || "");
                if (ref && pinNum) pinMap[`${ref}.${pinNum}`] = netName;
            }
        } catch (_) {}
    }
}

return {
    project: doc.parentProjectUuid,
    document: doc.uuid,
    applied,
    component_count: components.length,
    pin_map: pinMap,
};
