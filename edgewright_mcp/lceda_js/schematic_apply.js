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
        await eda.sch_PrimitiveText.create(note.x || 100, note.y || 100, String(note.text || ""));
        applied.texts_added += 1;
    }
}

for (const wire of args.wires || []) {
    if (eda.sch_PrimitiveWire?.create) {
        await eda.sch_PrimitiveWire.create(wire.points, wire.net || undefined);
        applied.wires_added += 1;
    }
}

for (const flag of args.netFlags || []) {
    if (eda.sch_PrimitiveNetFlag?.create) {
        await eda.sch_PrimitiveNetFlag.create(flag.kind || "NetPort", flag.net, flag.x, flag.y, flag.rotation || 0);
        applied.net_flags_added += 1;
    }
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
