// Read-only async function body for LCEDA-Pro.call → invoke.
const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc?.uuid || !doc.parentProjectUuid || ![1, 3].includes(doc.documentType)) {
    throw new Error("Open the target PCB or schematic page first.");
}
const pcb = doc.documentType === 3;
const components = pcb
    ? await eda.pcb_PrimitiveComponent.getAll()
    : await eda.sch_PrimitiveComponent.getAll("part", false);
const parts = components.map(c => {
    const props = c.getState_OtherProperty() ?? {};
    const row = {
        reference: c.getState_Designator(),
        value: String(props.Value || props.value || props["值"] || c.getState_Name() || ""),
        mpn: c.getState_ManufacturerId?.() || props.MPN || "",
        footprint: props.Footprint || c.getState_Footprint?.()?.uuid || "",
        fields: Object.fromEntries(Object.entries(props).filter(([name, value]) =>
            name.startsWith("EW.") || name === "MPN" || name === "Manufacturer Part Number" ||
            /^(radio|power|analog|mechanical|link)\./.test(name) ||
            (typeof value === "number" || (typeof value === "string" && /^[-+]?\d*\.?\d+$/.test(value)))))
    };
    if (pcb) {
        row.x_mm = c.getState_X() * 0.0254;
        row.y_mm = c.getState_Y() * 0.0254;
        row.layer = c.getState_Layer();
        row.rotation = c.getState_Rotation();
    }
    return row;
});
const current = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (doc.uuid !== current?.uuid || doc.parentProjectUuid !== current.parentProjectUuid) {
    throw new Error("Active document changed during capture.");
}
return {project: doc.parentProjectUuid, document: doc.uuid, type: pcb ? "pcb" : "page", parts};
