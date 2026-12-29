const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project?.uuid) throw Error("请先打开工程");
if(!await eda.dmt_Project.waitForReady(project.uuid,30000)) throw Error("请等待工程树加载后重试");
const boards = await eda.dmt_Board.getAllBoardsInfo();
const documents = [];
for (const board of boards) {
    const sch = board.schematic;
    for (const page of sch?.page || []) {
        documents.push({type:"page", uuid:page.uuid, title:[board.name,sch.name,page.name].join(" / ")});
    }
    if (board.pcb?.uuid) documents.push({type:"pcb", uuid:board.pcb.uuid, title:board.name+" / "+board.pcb.name});
}
// Imported eprj3 designs may have standalone PCBs/pages with no Board node.
for (const [type, entries] of [["pcb",await eda.dmt_Pcb.getAllPcbsInfo()],
                                ["page",await eda.dmt_Schematic.getAllSchematicPagesInfo()]]) {
    for (const item of entries) {
        if (item.uuid && !documents.some(d=>d.uuid===item.uuid)) {
            documents.push({type,uuid:item.uuid,title:item.name});
        }
    }
}
const active = await eda.dmt_SelectControl.getCurrentDocumentInfo();
return {project:project.uuid, title:project.friendlyName, documents, active:active?.uuid};
