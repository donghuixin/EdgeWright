// Full non-destructive snapshot for LCEDA-Pro.call -> invoke.
const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc?.uuid || !doc.parentProjectUuid || ![1, 3].includes(doc.documentType)) {
    throw new Error("Open the target schematic page or PCB document in LCEDA Pro first.");
}
const isPcb = doc.documentType === 3;
const MIL_TO_MM = 0.0254;

const rawComponents = isPcb
    ? await eda.pcb_PrimitiveComponent.getAll()
    : await eda.sch_PrimitiveComponent.getAll("part", false);

const parts = [];
const pinMap = {};

for (const c of rawComponents) {
    const props = c.getState_OtherProperty?.() ?? {};
    const ref = String(c.getState_Designator?.() || "");
    const row = {
        id: String(c.getState_PrimitiveId?.() || ""),
        reference: ref,
        value: String(props.Value || props.value || props["值"] || c.getState_Name?.() || ""),
        mpn: String(c.getState_ManufacturerId?.() || props.MPN || props["Manufacturer Part Number"] || ""),
        lcsc: String(props["Supplier Part"] || props.LCSC || props["立创商城编号"] || ""),
        footprint: String(props.Footprint || c.getState_Footprint?.()?.uuid || ""),
        dnp: Boolean(props.DNP || props.dnp || c.getState_AddIntoBom?.() === false),
        locked: Boolean(c.getState_PrimitiveLock?.() || false),
        fields: Object.fromEntries(
            Object.entries(props).filter(([name, value]) =>
                name.startsWith("EW.") ||
                name === "MPN" ||
                name === "Manufacturer Part Number" ||
                name === "Supplier Part" ||
                /^(radio|power|analog|mechanical|link)\./.test(name) ||
                typeof value === "number" ||
                (typeof value === "string" && /^[-+]?\d*\.?\d+$/.test(value))
            )
        ),
    };
    if (isPcb) {
        row.x_mm = Number((c.getState_X() * MIL_TO_MM).toFixed(4));
        row.y_mm = Number((c.getState_Y() * MIL_TO_MM).toFixed(4));
        row.layer = c.getState_Layer();
        row.rotation = c.getState_Rotation();
    } else {
        row.x_grid = c.getState_X?.() ?? 0;
        row.y_grid = c.getState_Y?.() ?? 0;
        row.rotation = c.getState_Rotation?.() ?? 0;
    }
    if (typeof c.getAllPins === "function") {
        try {
            const pins = await c.getAllPins();
            for (const p of pins || []) {
                const pinNum = String(p.getState_PinNumber?.() || p.pinNumber || "");
                const netName = String(p.getState_Net?.() || p.net || "");
                if (ref && pinNum) {
                    pinMap[`${ref}.${pinNum}`] = netName;
                }
            }
        } catch (_) {}
    }
    parts.push(row);
}

const summary = {};
if (isPcb) {
    try {
        const tracks = (await eda.pcb_PrimitiveLine?.getAll?.()) || [];
        const vias = (await eda.pcb_PrimitiveVia?.getAll?.()) || [];
        const pours = (await eda.pcb_PrimitivePour?.getAll?.()) || [];
        const ratlines = (await eda.pcb_Drc?.getRatlines?.()) || [];
        summary.track_count = tracks.length;
        summary.via_count = vias.length;
        summary.pour_count = pours.length;
        summary.ratline_count = Array.isArray(ratlines) ? ratlines.length : 0;
    } catch (_) {}
}

const after = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (doc.uuid !== after?.uuid || doc.parentProjectUuid !== after?.parentProjectUuid) {
    throw new Error("Active LCEDA document changed during snapshot capture.");
}

return {
    project: doc.parentProjectUuid,
    document: doc.uuid,
    title: String(doc.name || doc.title || ""),
    type: isPcb ? "pcb" : "page",
    parts,
    pin_map: pinMap,
    summary,
};
