# 实验作业流程（lab-workflow）

只在用户要求处理作业文档时使用。所有“笨活”交给 lab_* 工具，模型只负责解题、写文字、判读。

## 阶段与工具

1. **档案**：`lab_profile`。没有 `.lab/profile.json` 时，第一次先把姓名/学号/班级/专业和课程表问清写入，之后不再重复问。
2. **扫描**：`lab_scan` 看 `待完成/` 与已有 job。
3. **建档**：`lab_ingest`，每份文档一个 job（同哈希复用）。`.doc` 自动转 `.docx`，素材 zip 解压到 `materials/`。
4. **解析**：`lab_parse`，得到表头锚点、任务/章节、代码/结果锚点、思考题、`outline`、`gaps`（`gaps[].default` 已带 profile 值）。
5. **前置提问**：把所有文档的 `gaps` 合并成**一次** `ask_user_question`，答案写回 manifest 的 `course`。
6. **判定**：单文档且题目 ≤ 2 → 总代自己做；多文档 → 每份文档一个文档级子代（`subagent`，不 fork，默认串行）。
7. **子代工作**：逐题写代码 → 运行 → `lab_shot` 截图 → `lab_state patch` 把该题标 `done`；完成后 `lab_fill` → `lab_check`。
8. **返回**：只回 `result.schema.json` 结构（路径 + 每题状态 + gaps + issues），不回正文。
9. **汇总**：剩余 `gaps` 二次一次性提问，再补 `lab_fill`。
10. **验收**：`lab_verify` 通过才归档（要求有 `lab_check` 记录且无严重问题）。
11. **归档**：`lab_archive`，然后 `lab_query` 复核索引。

## lab_fill 的用法

只接受显式指令，不自动理解结构：

```json
{
  "jobId": "…", "course": "人工智能基础", "labNo": 8,
  "fields": { "date": "2026.12.01" },
  "inserts": [
    { "kind": "code",    "anchor": 21,  "text": "…或 codeFile" },
    { "kind": "figure",  "anchor": 423, "path": "…png", "caption": "图1 …" },
    { "kind": "replace", "anchor": 439, "text": "答：…" },
    { "kind": "answer",  "anchor": 440, "text": "答：…" }
  ]
}
```

`replace` 会清空该段原有 run 再写新内容，用来覆盖模板里的“答：”占位段；`answer` 是在该段后新插一段。

`anchor` 是 `lab_parse` 输出的段落号（模板坐标），不是插入后的号。表头字段不用全传：`lab_fill` 会按 `fields > manifest.course > .lab/profile.json > 模板原值` 合并。

## 硬规则

- 子代不 fork 父上下文；只给 brief，正文用路径引用。
- 题目在一个子代内循环，不按题开新 agent。
- Chrome、Word、归档目录是共享资源：串行调用（默认 `maxParallel: 1`）。
- 同一套工具与系统提示对全部文档，只换 brief（保缓存）。
- 需要用户补充时不中断：记 `gaps`，做完统一问。
- 归档名只从 `src/lib/naming.js` 出，不手拼。
- 重复文档**不要删**：进收件区的文档即使和已有报告相同，也照常建档、归档；目标重名时 `lab_archive` 自动加 `_2`、`_3`，不要手工删除或覆盖。
- 收件区里的 `作业启动器.exe`、`launcher.json` 是启动器，不是作业；`lab_scan` 会把它们标成 `launcher`，处理时跳过。
- `已完成/index.jsonl` 只由 `lab_archive` 追加，`lab_query` 只读。

## 归档结构

```
已完成/
  <作业名>/                    源码
  <作业名>_源码.zip            内层直接是 index.html、css/ 等
  <作业名>_效果图.png
  <作业名>_原始素材/
  index.jsonl
```
