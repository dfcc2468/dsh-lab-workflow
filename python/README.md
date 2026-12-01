# python 侧脚本

JS 工具只做编排、锁、状态；重活在这里，用 `stdin` 传 JSON 参数、`stdout` 回 JSON 结果，UTF-8。

| 脚本 | 对应工具 | 职责 |
|---|---|---|
| `lab_parse.py` | `lab_parse` | python-docx 解析模板，输出 `parsed.json` |
| `lab_fill.py` | `lab_fill` | 按锚点插代码块、图片、图注、答案，输出成品 docx |
| `lab_shot.py` | `lab_shot` | Selenium + Chrome headless，2 倍图、裁白边 |
| `lab_check.py` | `lab_check` | Word COM 导出 PDF → pymupdf 渲染 → 自动检测 |
| `lab_verify.py` | `lab_verify` | 归档前结构验收 |
| `lab_archive.py` | `lab_archive` | 复制/打包/写索引 |
| `lab_common.py` | — | 编码、路径、docx 段落工具 |

约定：

- 入参 `{"jobDir": "...", ...}`，出参 `{"ok": true, "data": {...}}` 或 `{"ok": false, "error": "..."}`。
- 路径一律绝对路径；中文按 UTF-8 处理。
- 退出码 0 表示业务成功，错误信息在 JSON 里。

V0 仅占位，实现从 `lab_parse.py` 开始。
