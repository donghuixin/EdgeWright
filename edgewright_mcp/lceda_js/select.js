const args = __EW_ARGS__;
const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!args.project || project?.uuid !== args.project || !args.document) throw Error("目标工程已变化");
const boards = await eda.dmt_Board.getAllBoardsInfo();
const loose = [...await eda.dmt_Pcb.getAllPcbsInfo(), ...await eda.dmt_Schematic.getAllSchematicPagesInfo()];
if (!loose.some(p=>p.uuid===args.document) &&
    !boards.some(b => b.pcb?.uuid === args.document || b.schematic?.page?.some(p => p.uuid === args.document))) {
    throw Error("文档不属于所选工程");
}
const tab = await eda.dmt_EditorControl.openDocument(args.document);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 30000)) throw Error("文档尚未就绪");
const active = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (active?.uuid !== args.document || active?.parentProjectUuid !== args.project) throw Error("未成功激活所选文档");
return {project:args.project, document:active.uuid, type:active.documentType === 3 ? "pcb":"page"};
