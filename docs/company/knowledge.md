# 工程知识库与岗位分配

EdgeWright 可选用工作台本地的资料库辅助工单研判。启动时使用 `python -m edgewright serve -w ./lab --open --view knowledge`。未发布索引时隐藏入口，原有工单照常执行。

## 一次领取

1. 在「工程团队」选择成员的「岗位知识」。按岗位浏览适用卡片，检索器件、网络或工程问题。知识卡给出适用条件、处理动作、验证证据和来源。点页码打开本地 PDF，只有在线来源时查看原站。
2. 指派工单时把关键网络名、接口模式、器件型号及问题写入标题，或用输入对象的 `focus`、`net`、`interface`、`part`、`question` 字段描述。检索器也参考返工反馈及同一工单近期的负责人消息。检索范围有限，不能代替解析完整网表。
3. 领取时先按工作台、项目、实际职责筛选。自定义岗位沿基础岗位继承，兼任研发工单以本工单职责为准。按卡片主题、标签、正文和参考文献原文页排序，取最多四张。无相关内容时可不附卡。库不可读时在包内标示 unavailable，禁止假设已通过检查。
4. 模型看到的 `packet.knowledge` 包含版本、岗位、卡片和页码。原文定位 `page_hits` 只是检索线索。建议交付时列明采用了哪条卡、文档号、页序、适用性、尚缺数据和可复测条件。模型、MCP、远程节点沿用原本的权限与配额。若使用外部模型，随工作包发送的卡片可能含本项目资料。
5. 工单详情的「知识依据」区分历史包与现版建议。工作包是按次存档的，回查时先校验摘要。未带快照的历史记录不作追认。知识卡不会改变确定性工具的计算逻辑和放行条件。

## MCP 查询

在已配置的项目调用 `ew_company`，`workdir` 是当前工程的工作目录。使用 `knowledge.index` 读取岗位范围及书目。使用 `knowledge.search` 检索，参数示例如下。

```json
{"role":"routing","query":"时钟跨缝回流"}
```

也可使用 `{"agent":"routing","query":"差分对换层"}` 指定已存在的成员，或用 `{"task":11,"attempt":1}` 查看具体工单的历史领取与现版建议。只读查询不会派单。PDF 原件下载限本机已认证的工作台页面，查询工具仅提供书目信息、短片段及页码。

## 发布私有资料库

源资料由工作台维护者在仓库之外保管。运行时需要 Python 自带 SQLite 支持 FTS5，索引构建端另需 PyMuPDF。用已初始化的工作台和已复核书架运行以下命令。

```bash
python scripts/build_knowledge.py --shelf ../my-shelf -w ./lab
```

- `catalog.json` 为书目数组。各条包含唯一 code、title、https 来源 url。本地 PDF 另给相对路径 path、物理页数 pages 和 sha256，放在书架 pdf 目录下。
- `rag/signal.json`、`rag/chips.json`、`rag/power.json` 是复核后的卡片数组。每张卡填写 id、title、roles、tags、when、action、verify 和 sources。来源形如 `[{"code":"DOC-A","pages":[6,7]}]`。编号形如 SIG-01。页码从 1 开始。先按原件核对证据，所有本地全文资料至少关联一张卡，三个数组合计覆盖当前 20 类硬件岗位。
- 可用 `--project-manifest ../sensor/private-knowledge.json` 追加私有项目的案例卡、图纸和岗位优先级。清单和原件放在应用仓库之外，路径相对于清单所在目录。每项资料和案例卡都指定适用的 `projects`，使用工程目录名。项目资料随卡片提供原件和页码，构建器只将通用资料正文写入全文检索。
- 发布结果存入工作台 `.edgewright/company/knowledge`。同工作台直接子项目继承索引，自有索引优先。库更新采用临时文件校验后替换。历史卡保留文字和文档号，回溯原件时需核对相应版本的归档。不要把私人工程、工作台数据库或未获再分发许可的 PDF 提交到公开仓库。

可选清单使用以下 JSON 结构。为本地 PDF 填写实际 SHA-256。线上资料填写 HTTPS 来源 URL，省略本地路径和摘要。`routes` 可省略，也可指向包含 `{"sensor":{"routing":["CASE-01"]}}` 的岗位优先级表。

```json
{
  "documents": [
    {
      "code": "PROJECT-SCH",
      "title": "传感板原理图",
      "projects": ["sensor"],
      "path": "Schematic.pdf",
      "sha256": "<实际 SHA-256>"
    }
  ],
  "cards": "project-cards.json",
  "routes": "project-routes.json"
}
```
