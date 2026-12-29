// Transactional PCB patch executor for LCEDA-Pro.call -> invoke.
// Expects __EW_ARGS__ injected above this script body.
const args = typeof __EW_ARGS__ === "object" && __EW_ARGS__ ? __EW_ARGS__ : {};
const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc?.uuid || !doc.parentProjectUuid || doc.documentType !== 3) {
    throw new Error("Target document must be an open PCB in LCEDA Pro.");
}
if (args.expectedProject && doc.parentProjectUuid !== args.expectedProject) {
    throw new Error(`Project mismatch: expected ${args.expectedProject}, active is ${doc.parentProjectUuid}`);
}
if (args.expectedDocument && doc.uuid !== args.expectedDocument) {
    throw new Error(`Document mismatch: expected ${args.expectedDocument}, active is ${doc.uuid}`);
}

const MM_TO_MIL = 1 / 0.0254;
const MIL_TO_MM = 0.0254;
const lockedSet = new Set(Array.isArray(args.lockedRefs) ? args.lockedRefs : []);

const allComps = await eda.pcb_PrimitiveComponent.getAll();
const byRef = new Map();
for (const c of allComps) {
    const ref = String(c.getState_Designator?.() || "");
    if (ref) byRef.set(ref, c);
}

// Pre-validate locked components before opening any command group.
for (const mv of args.moveParts || []) {
    const comp = byRef.get(mv.reference);
    if (!comp) {
        throw new Error(`Component ${mv.reference} not found on active PCB.`);
    }
    const editorLocked = Boolean(comp.getState_PrimitiveLock?.() || false);
    if (editorLocked || lockedSet.has(mv.reference)) {
        throw new Error(`Refusing to move locked component ${mv.reference}. Unlock explicitly and re-verify mechanical clearances.`);
    }
}

const hasGroupTx = Boolean(eda.pcb_Document?.beginCommandGroup);
if (hasGroupTx) {
    await eda.pcb_Document.beginCommandGroup("EdgeWright PCB Transaction");
}

const applied = { moved: [], tracks_added: 0, vias_added: 0, pours_rebuilt: false };
try {
    for (const mv of args.moveParts || []) {
        const comp = byRef.get(mv.reference);
        const update = {
            x: mv.x_mm * MM_TO_MIL,
            y: mv.y_mm * MM_TO_MIL,
        };
        if (typeof mv.rotation === "number") update.rotation = mv.rotation;
        if (typeof mv.layer === "number") update.layer = mv.layer;
        await eda.pcb_PrimitiveComponent.modify(comp.getState_PrimitiveId(), update);
        applied.moved.push(mv.reference);
    }

    for (const tr of args.addTracks || []) {
        await eda.pcb_PrimitiveLine.create(
            tr.net || "",
            tr.layer || 1,
            tr.x1_mm * MM_TO_MIL,
            tr.y1_mm * MM_TO_MIL,
            tr.x2_mm * MM_TO_MIL,
            tr.y2_mm * MM_TO_MIL,
            (tr.width_mm || 0.2) * MM_TO_MIL,
            false
        );
        applied.tracks_added += 1;
    }

    for (const v of args.addVias || []) {
        await eda.pcb_PrimitiveVia.create(
            v.net || "",
            v.x_mm * MM_TO_MIL,
            v.y_mm * MM_TO_MIL,
            (v.hole_mm || 0.3) * MM_TO_MIL,
            (v.diameter_mm || 0.6) * MM_TO_MIL
        );
        applied.vias_added += 1;
    }

    if (args.rebuildCopper && eda.pcb_PrimitivePour?.rebuildAllCopperRegions) {
        await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
        applied.pours_rebuilt = true;
    }

    if (hasGroupTx && eda.pcb_Document?.commitCommandGroup) {
        await eda.pcb_Document.commitCommandGroup();
    }
} catch (err) {
    if (hasGroupTx && eda.pcb_Document?.rollbackCommandGroup) {
        try { await eda.pcb_Document.rollbackCommandGroup(); } catch (_) {}
    }
    throw err;
}

// Immediate readback in the same invocation.
const refreshed = await eda.pcb_PrimitiveComponent.getAll();
const readbackParts = {};
for (const c of refreshed) {
    const ref = String(c.getState_Designator?.() || "");
    if (ref) {
        readbackParts[ref] = {
            x_mm: Number((c.getState_X() * MIL_TO_MM).toFixed(4)),
            y_mm: Number((c.getState_Y() * MIL_TO_MM).toFixed(4)),
            layer: c.getState_Layer(),
            rotation: c.getState_Rotation(),
            locked: Boolean(c.getState_PrimitiveLock?.() || false),
        };
    }
}

return {
    project: doc.parentProjectUuid,
    document: doc.uuid,
    applied,
    readback_parts: readbackParts,
};
