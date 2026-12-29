const args=__EW_ARGS__;
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!doc || doc.documentType!==1 || args.project!==doc.parentProjectUuid || args.document!==doc.uuid) {
    throw Error("请在同步的原理图页中生成原生预览");
}
const sheets=await eda.dmt_Schematic.getAllSchematicsInfo();
const sheet=sheets.find(s=>s.page?.some(p=>p.uuid===doc.uuid));
const page=sheet?.page?.find(p=>p.uuid===doc.uuid);
if (!page?.name || !sheet?.name) throw Error("当前图页缺少标题");
const result=await eda.sch_Document.renderRegion({projectId:args.project,schematicName:sheet.name,
    pageName:page.name,region:args.region,format:"png",width:args.width});
if (!result.ok) throw Error("原生渲染失败 "+JSON.stringify(result.error));
const bytes=new Uint8Array(await result.value.arrayBuffer());
let text="";
for(let i=0;i<bytes.length;i+=16384) text+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {project:args.project,document:args.document,title:page.name,region:args.region,png:btoa(text)};
