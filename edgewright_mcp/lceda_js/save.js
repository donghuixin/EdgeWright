const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc || doc.parentProjectUuid !== __EW_ARGS__.project || doc.uuid !== __EW_ARGS__.document) {
    throw Error("工程或文档已变化");
}
const saved = doc.documentType === 3 ? await eda.pcb_Document.save() :
              doc.documentType === 1 && await eda.sch_Document.save();
if (saved !== true) throw Error("编辑器未确认保存");
return {project:doc.parentProjectUuid, document:doc.uuid, saved};
