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
const schNets = new Map();
if (!isPcb) {
    const list = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA"));
    if (!list.components || (list.projectId && list.projectId !== doc.parentProjectUuid)) throw Error("工程网表未就绪");
    for (const [uid, component] of Object.entries(list.components)) {
        const ref = component.props?.Designator;
        if (ref) schNets.set(uid, component.pinInfoMap ?? {});
    }
}
let unreadPins = 0;
const pinMap = {};
const pads = [];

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
        row.uid = c.getState_UniqueId?.() ?? "";
        row.subpart = c.getState_SubPartName?.() ?? "";
        row.x_grid = c.getState_X?.() ?? 0;
        row.y_grid = c.getState_Y?.() ?? 0;
        row.rotation = c.getState_Rotation?.() ?? 0;
    }
    if (typeof c.getAllPins === "function") {
        try {
            const pins = await c.getAllPins();
            for (const p of pins || []) {
                const pinNum = String((isPcb ? p.getState_PadNumber?.() ?? p.padNumber :
                    p.getState_PinNumber?.() ?? p.pinNumber) ?? "");
                const pin = !isPcb && schNets.get(row.uid)?.[pinNum];
                const netName = String(isPcb ? p.getState_Net?.() || p.net || "" : pin?.net || "");
                if (!isPcb) {
                    (row.pins ??= []).push({n:pinNum, label:p.getState_PinName?.(), net:netName,
                        x:p.getState_X(), y:p.getState_Y(), nc:!!p.getState_NoConnected?.(), mapped:!!pin});
                }
                if (isPcb) {
                    const pad = p.getState_Pad?.() ?? [];
                    const size = v => Number.isFinite(v) ? +(v * MIL_TO_MM).toFixed(5) : null;
                    pads.push({id:String(p.getState_PrimitiveId()), reference:ref, number:pinNum,
                        net:netName, layer:p.getState_Layer(), shape:pad[0], rotation:p.getState_Rotation(),
                        x_mm:size(p.getState_X()),y_mm:size(p.getState_Y()),width_mm:size(pad[1]),height_mm:size(pad[2])});
                }
                if (ref && pinNum) {
                    pinMap[`${ref}.${pinNum}`] = netName;
                }
            }
        } catch (_) { unreadPins++; }
    }
    parts.push(row);
}

const summary = {pin_read_errors:unreadPins};
const geometry = {};
const id = p => p.getState_PrimitiveId();
const mm = x => Number((x * MIL_TO_MM).toFixed(5));
const sortById = (a,b) => String(a.id).localeCompare(String(b.id));
parts.sort(sortById);
if (isPcb) {
    geometry.pads = pads.sort(sortById);
    summary.pad_count = pads.length;
    const tracks = await eda.pcb_PrimitiveLine.getAll();
    const vias = await eda.pcb_PrimitiveVia.getAll();
    const pours = await eda.pcb_PrimitivePour.getAll();
    geometry.tracks = tracks.map(p => ({id:id(p),net:p.getState_Net(),layer:p.getState_Layer(),
        x1_mm:mm(p.getState_StartX()),y1_mm:mm(p.getState_StartY()),
        x2_mm:mm(p.getState_EndX()),y2_mm:mm(p.getState_EndY()),
        width_mm:mm(p.getState_LineWidth()),locked:p.getState_PrimitiveLock()})).sort(sortById);
    geometry.vias = vias.map(p => ({id:id(p),net:p.getState_Net(),x_mm:mm(p.getState_X()),
        y_mm:mm(p.getState_Y()),hole_mm:mm(p.getState_HoleDiameter()),
        diameter_mm:mm(p.getState_Diameter()),locked:p.getState_PrimitiveLock()})).sort(sortById);
    geometry.pours = pours.map(p => ({id:id(p), net:p.getState_Net(),layer:p.getState_Layer(),
        polygon:p.getState_Polygon?.()})).sort(sortById);
    summary.track_count = tracks.length;
    summary.via_count = vias.length;
    summary.pour_count = pours.length;
    const rats = await eda.pcb_Document.getRatlines();
    summary.ratline_count = Array.isArray(rats) ? rats.length : rats.total ?? (rats.hasMore ? null : rats.items?.length ?? null);
} else {
    summary.unmapped_pins = parts.reduce((n,p)=>n+(p.pins||[]).filter(x=>!x.mapped).length,0);
    const texts = await eda.sch_PrimitiveText.getAll();
    const wires = await eda.sch_PrimitiveWire.getAll();
    const flags = [...await eda.sch_PrimitiveComponent.getAll("netflag",false),
                   ...await eda.sch_PrimitiveComponent.getAll("netport",false)];
    geometry.texts = texts.map(p => ({id:id(p),text:p.getState_Content(),x:p.getState_X(),y:p.getState_Y()})).sort(sortById);
    geometry.wires = wires.map(p => ({id:id(p),net:p.getState_Net(),line:p.getState_Line()})).sort(sortById);
    geometry.flags = flags.map(p => ({id:id(p),net:p.getState_Net(),x:p.getState_X(),y:p.getState_Y()})).sort(sortById);
    Object.assign(summary,{wire_count:wires.length,text_count:texts.length,flag_count:flags.length});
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
    geometry,
    pin_map: pinMap,
    summary,
};
