// Native ERC/DRC check, ratline readback, and manufacturing output check.
const args = typeof __EW_ARGS__ === "object" && __EW_ARGS__ ? __EW_ARGS__ : {};
const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc?.uuid || !doc.parentProjectUuid || ![1, 3].includes(doc.documentType)) {
    throw new Error("Open the target schematic or PCB document before running checks.");
}

const isPcb = doc.documentType === 3;
if (!isPcb) {
    const ok = eda.sch_Drc?.check ? await eda.sch_Drc.check(false, false) : null;
    return {
        project: doc.parentProjectUuid,
        document: doc.uuid,
        type: "page",
        native_erc_passed: ok,
    };
}

let drcResult = null;
if (eda.pcb_Drc?.checkDetailed) {
    drcResult = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
} else if (eda.pcb_Drc?.check) {
    drcResult = await eda.pcb_Drc.check(false, false);
}

if (eda.pcb_Drc?.startCalculatingRatline) {
    try { await eda.pcb_Drc.startCalculatingRatline(); } catch (_) {}
}
const ratlines = (await eda.pcb_Drc?.getRatlines?.()) || [];

return {
    project: doc.parentProjectUuid,
    document: doc.uuid,
    type: "pcb",
    drc: drcResult,
    ratline_count: Array.isArray(ratlines) ? ratlines.length : 0,
    ratlines: Array.isArray(ratlines) ? ratlines.slice(0, 50) : [],
    export_requested: Boolean(args.exportFiles),
};
