# 变更记录

## 0.1.0 —— 2026-12-01

首个可用版本。

- 12 个确定性工具：`lab_scan`、`lab_ingest`、`lab_profile`、`lab_parse`、`lab_shot`、`lab_fill`、`lab_compose`、`lab_check`、`lab_verify`、`lab_archive`、`lab_query`、`lab_state`
- 两种触发方式：对话里发文档；文件夹 + `作业启动器.exe`（headless profile）
- `.doc` 自动转 `.docx`，素材 zip 解压到 `materials/`
- 归档重名自动加 `_2`、`_3`，不覆盖不删除；`index.jsonl` 按 job 去重
- 个人档案与课程表存 `.lab/profile.json`，与插件代码分离
- Chrome / Word / 归档按名字串行（进程内锁）
