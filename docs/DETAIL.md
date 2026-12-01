# 实验作业流程

把老师下发的文档变成可归档的实验报告。插件只提供确定性工具，流程由 agent 编排。

## 做什么

- `lab_scan` / `lab_ingest`：扫描收件箱，为每份文档建 job；`.doc` 自动转 `.docx`，素材 zip 解压到 `materials/`。
- `lab_profile`：个人档案与课程表，存 `.lab/profile.json`，与插件代码分离。
- `lab_parse`：解析模板 docx，抽出表头字段、题目、代码/结果/完整代码锚点、思考题，输出 `parsed.json` 与子代 brief。
- `lab_shot`：统一截图（网页、本地文件、控制台输出、窗口），2 倍图、裁白边。
- `lab_fill`：按锚点把代码块、图片、图注、答案确定性写入模板（插入或替换）。
- `lab_compose`：多张截图拼成一张带标签的效果图。
- `lab_check`：Word 导出 PDF 并逐页渲染，检测空白页、图片超页、代码块孤行、表头折行、图注分离。
- `lab_verify`：归档前验收命名、目录结构、zip 内层与内容完整度。
- `lab_archive` / `lab_query`：归档到 `已完成/`，追加 `index.jsonl`（同 job 去重），按课程/实验号/关键词查询。

## 怎么用

两种触发方式：

- **对话里**：把文档拖进对话并发送，agent 按 `lab-workflow` 自动走完；文件夹里的文件不会自动触发。
- **不开 GUI**：文档放进 `待完成/`，双击 `作业启动器.exe` 点“开始处理”，用 headless profile 跑同一套工具。

## 限制

- 依赖 Python + python-docx + Pillow + pymupdf + Selenium + 本机 Word（导出 PDF）。
- Word 与 Chrome 是共享资源，插件内部串行排队。
- 窗口截图要求目标窗口可见、标题精确匹配。
- 模板差异由锚点识别，识别失败的段落会进 `gaps`，不会猜。
