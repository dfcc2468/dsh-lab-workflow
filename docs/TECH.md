# 技术文档

`dsh-lab-workflow` 是 DeepSeek Harness 的 Host-only 插件：把老师下发的作业文档转成可归档的实验报告。插件只提供**确定性工具**，流程由 agent 编排；模型负责解题与写文字，排版、截图、回检、归档交给代码。

## 1. 分层

```
agent（总代 / 文档级子代）
   │  调用
   ▼
工具层  src/tools/registry.js      10 个 lab_* 工具，参数校验、写 manifest
   │  spawn + stdin/stdout JSON
   ▼
脚本层  python/lab_*.py            docx 解析/填充、截图、PDF 回检、归档
   │
   ▼
外部依赖  python-docx · Pillow · pymupdf · Selenium/Chrome · 本机 Word（COM 导 PDF）
```

设计原则：

- **结构不猜**。解析器只输出它能确定的东西（表头锚点、任务/章节、代码与结果锚点），识别不了进 `gaps`。
- **插入显式**。`lab_fill` 不接受“自动填写报告”，只接受带段落号的 `inserts`，调用方（agent）决定插到哪。
- **状态落盘**。每个 job 一个 `manifest.json`，任何一步中断后都能从 manifest 继续。

## 2. 目录

```
dsh-lab-plugin/
├─ index.js                  Host 插件入口，注册工具
├─ cordis.patch.yml          Loader 行与默认配置
├─ src/
│  ├─ config.js              默认配置
│  ├─ tools/registry.js      13 个工具定义与实现
│  └─ lib/
│     ├─ job.js              job 目录、manifest 读写、枚举
│     ├─ naming.js           报告/zip/效果图/素材目录命名
│     ├─ profile.js          个人档案与课程表（.lab/profile.json）
│     ├─ lock.js             进程内串行锁（Chrome/Word/归档）
│     └─ python.js           python 子进程协议
├─ python/
│  ├─ lab_common.py          JSON 协议、文字规则、字体、图片宽度
│  ├─ lab_parse.py           docx → parsed.json
│  ├─ lab_fill.py            按锚点与 inserts 写 docx
│  ├─ lab_check.py           Word 导 PDF → 页面 PNG → 排版检测
│  ├─ lab_shot.py            Chrome/窗口截图
│  ├─ lab_ingest.py          .doc → .docx、素材 zip 解压
│  ├─ lab_compose.py         多截图拼效果图
│  └─ lab_archive.py         归档、打包、索引、清理收件箱
├─ schemas/                  parsed / manifest / result / index-entry
├─ skills/lab-workflow/      流程规范（按需加载）
├─ locale/ docs/ icon.svg   插件展示资源
└─ README.md / LICENSE
```

## 3. 依赖

| 依赖 | 用途 | 缺失时 |
|---|---|---|
| Python 3.11+ | 全部 python 脚本 | 工具报错，提示配置 `pythonPath` |
| python-docx | 解析与写入 docx | `lab_parse`/`lab_fill` 失败 |
| Pillow | 图片宽度、截图裁边 | 同上 |
| pymupdf | PDF 逐页渲染 | `lab_check` 失败 |
| Selenium + Chrome | 截图 | `lab_shot` 失败 |
| 本机 Word | docx → PDF | `lab_check` 失败 |

JS 侧不引第三方依赖：`spawn`、`fs`、`path`、`crypto` 均为 Node 内置。

## 4. 技术链路

```
lab_scan ──► lab_ingest ──► lab_parse ──► [agent 前置提问]
                                │
                                ▼
                   文档级子代：解题目、跑代码、lab_shot
                                │
                                ▼
                    lab_fill ──► lab_check ──► lab_verify ──► lab_archive
                                                                  │
                                                             lab_query
```

| 阶段 | 工具 | 输入 | 产物 |
|---|---|---|---|
| 扫描 | `lab_scan` | 工作区 | 收件箱/已完成清单、已有 job |
| 建档 | `lab_ingest` | 文件列表 | job 目录、`originals/` 副本、manifest |
| 解析 | `lab_parse` | jobId | `parsed.json`（表头锚点、任务、锚点、gaps、brief） |
| 截图 | `lab_shot` | 目标 URL/文件/stdout 文本 | `shots/<name>.png`（2 倍图） |
| 填写 | `lab_fill` | fields + inserts | `final/<规范名>.docx` |
| 回检 | `lab_check` | 成品 docx | `final/*.pdf`、`pages/pN.png`、`issues[]` |
| 验收 | `lab_verify` | job | `ok` 与失败规则 |
| 归档 | `lab_archive` | job + 课程/实验号 | 已完成目录、zip、素材目录、`index.jsonl` |
| 查询 | `lab_query` | 课程/实验号/关键词 | 索引条目 |
| 状态 | `lab_state` | jobId + action | manifest |

流程约束（agent 侧，见 `skills/lab-workflow/SKILL.md`）：

- 所有文档的缺失信息合并成**一次**提问；
- 多文档时每份文档一个子代（不 fork），默认串行；单文档且题目少时总代自己做；
- 子代只回路径与状态，不回正文。

## 5. 接口

### 5.1 工具

完整参数与返回 schema 在 [registry.js](../src/tools/registry.js) 与 [schemas/](../schemas/) 中；这里给契约要点。

| 工具 | 必填参数 | 返回 | 备注 |
|---|---|---|---|
| `lab_scan` | — | `inbox[] done[] jobs[]` | 纯文件系统 |
| `lab_ingest` | `files[]` | `jobs[{jobId,dir,hash,normalizedPath,materialsDir}]` | 同哈希复用 job；`.doc` 自动转 `.docx`；zip 解压到 `materials/` |
| `lab_profile` | `action` | `profile` | `get` / `set`；数据在 `.lab/profile.json` |
| `lab_parse` | `jobId` | `parsedPath header problems questions gaps brief` | 写 `parsed.json`，状态转 `parsed` |
| `lab_shot` | `jobId name target` | `shotPath width height` | `target.kind`: url / file / stdout / window |
| `lab_fill` | `jobId course labNo` | `docxPath stats issues` | `inserts[]`：code / fullCode / figure / answer / replace |
| `lab_compose` | `jobId shots` | `composePath width height` | 多张截图纵排拼效果图 |
| `lab_check` | `jobId` | `pdfPath pageCount pages issues` | Word COM 导 PDF，超时 300s |
| `lab_verify` | `jobId` | `ok failures[]` | 成品、命名、题目状态、gaps、回检记录 |
| `lab_archive` | `jobId course labNo` | `dir files indexLine cleared` | 只在 `code/` 有文件时打 zip；同 job 索引去重 |
| `lab_query` | — | `entries[] total` | 只读 `index.jsonl` |
| `lab_state` | `jobId action` | `manifest` | `get` / `patch` |

错误约定：工具直接抛出 `Error`，消息为中文可读原因（例如“模板文件不存在”“缺少 parsed.json”），由 Host 转成工具错误。

### 5.1.1 个人数据与课程表

插件代码不含任何学生信息。姓名、学号、班级、专业和课程表存放在工作区 `.lab/profile.json`（可用 `config.profilePath` 改位置）：

```json
{
  "student": { "name": "张三", "no": "202400000000", "class": "1 班", "major": "2024 计算机科学与技术" },
  "courses": { "课程名": { "teacher": "指导教师", "place": "实验楼 101" } }
}
```

规则：

- `lab_profile` 读写这个文件，`set` 按字段合并；
- `lab_ingest` 用文件名匹配 `courses` 的键，预填教师、地点，并用 `student` 预填学号姓名；
- `lab_fill` 合并表头时优先级：显式 `fields` > job manifest 的 `course` > profile > 模板原值；
- `lab_parse` 的 `gaps[].default` 也从 profile 取，用户回答时能直接确认默认值。

### 5.2 python 调用协议

`src/lib/python.js`：

- 选择一个解释器：`config.pythonPath` → `DSH_LAB_PYTHON` → `py`/`python3` → `python`；
- `spawn` 脚本，JSON 写 stdin，读 stdout；
- 环境强制 `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8`；
- 输出约定：

```json
{"ok": true, "data": { ... }}
```

```json
{"ok": false, "error": "TypeError: ..."}
```

业务日志走 stderr；stdout 只有最终 JSON。脚本也接受 `argv[1]` 指向的 JSON 文件，方便手工调试。

### 5.3 数据契约

**`parsed.json`**（[schema](../schemas/parsed.schema.json)）

```json
{
  "version": 1,
  "header": { "fields": [
    { "key": "studentNo", "label": "学号", "value": "",
      "anchor": { "paragraph": 3, "run": 1, "mode": "underline-run" } }
  ] },
  "sections": [{ "heading": "求解过程", "paragraph": 17 }],
  "outline": [{ "kind": "task|section|anchor", "paragraph": 21, "text": "任务一：…" }],
  "problems": [{ "no": 1, "title": "任务一：…", "kind": "text",
    "anchors": { "code": [], "result": [], "fullCode": [], "figure": [] } }],
  "questions": [{ "no": 1, "text": "…？", "paragraph": 438 }],
  "gaps": [{ "key": "header.teacher", "question": "请补充指导教师", "default": "" }],
  "brief": "…给子代的紧凑摘要…"
}
```

段落号指 `doc.paragraphs` 的顶层索引，解析与填写必须使用**同一个模板文件**。

**`manifest.json`**（[schema](../schemas/manifest.schema.json)）

```json
{
  "version": 1,
  "jobId": "20261201-1905-45",
  "status": "parsed",
  "doc": { "path": "待完成/x.docx", "hash": "1d23…", "normalizedPath": "…/originals/x.docx" },
  "course": { "name": "人工智能基础", "labNo": 8, "studentNo": "…", "studentName": "…" },
  "problems": [{ "no": 1, "status": "pending" }],
  "gaps": [{ "key": "header.teacher", "question": "…", "asked": false }],
  "artifacts": { "docx": "…/final/x.docx" },
  "stages": [{ "name": "parse", "status": "done", "at": "…" }],
  "archive": { "dir": "…", "indexLine": { } }
}
```

**`result.json`**（[schema](../schemas/result.schema.json)）是文档级子代返回给总代的契约：`jobId`、`docStatus`、`finalDocx`、`problems[]`、`gaps[]`、`issues[]`，不含正文。

**`已完成/index.jsonl`**（[schema](../schemas/index-entry.schema.json)）一行一条，`lab_query` 只读它。

### 5.4 段落号约定（关键）

python-docx 的 `doc.paragraphs` 在插入后会重新编号，所以：

1. `lab_parse` 记录**模板**的段落号；
2. `lab_fill` 先按字段锚点写表头（不改变段落数），再一次性把 `inserts` 的锚点段落 XML 元素取出来；
3. 之后所有插入都在这些元素上 `addnext`，同一锚点用游标保证顺序。

因此 `inserts.anchor` 必须是 parse 输出的段落号，不能是插入后再数的号。

## 6. 状态机

```
new → parsed → filled → checked → verified → archived
                                   ↘ failed
```

`lab_verify` 不写状态，只返回 `ok`；`lab_archive` 写 `archived`。`lab_state patch` 可人工改 `problems[].status`（子代每做完一题更新一次），这是断点续跑的依据。

`lab_check` 会把摘要写进 `manifest.check`（`pageCount/errorCount/warnCount`），`lab_verify` 要求它存在、页数大于 0、`errorCount` 为 0——没回检过的 job 不能归档。

## 7. 并发与资源

| 资源 | 风险 | 处理 |
|---|---|---|
| Chrome | 同 profile 并发启动冲突 | `withLock('chrome')` 串行，每次新建 driver |
| Word | 单实例 COM，残留进程锁文件 | `withLock('word')` 串行，导出后 `Quit` |
| 已完成目录 | 并发写同名文件 | `withLock('archive')` 串行 |
| job 目录 | 同名 job | 时间戳 jobId，冲突加后缀 |

`maxParallel` 仍是编排建议值；插件内部对共享资源已经按名字排队。

## 8. token 与缓存

- 子代不 fork 父上下文，只收 `brief`（`parsed.json` 的裁剪视图）。
- 题目在一个子代内循环，不按题开新 agent。
- 子代返回走 `result.schema.json`，正文用路径引用。
- 所有文档共用同一套工具与系统提示，只换 brief；不要按文档改 persona 或工具集（改前缀会让 DeepSeek 前缀缓存失效）。

## 9. 归档规则

```
已完成/
  <作业名>/                     源码（job/code 有文件时）
  <作业名>_源码.zip             内层直接是文件，不套目录
  <作业名>_效果图.png           传入 preview 时
  <作业名>_原始素材/            老师原文件
  课程_实验N_学号_姓名.docx
  index.jsonl
```

命名只从 [naming.js](../src/lib/naming.js) 出：`<课程名>_实验N_<学号>_<姓名>.docx`、`<作业名>_源码.zip`、`<作业名>_原始素材`。

目标已存在时**不覆盖、不删除**，`lab_archive` 在扩展名前自动加计数：`..._2.docx`、`..._3.docx`，目录同理（`<作业名>_2`、`<作业名>_源码_2.zip`）。

`lab_archive` 只删除位于 `待完成/` 下的原文件（`inboxFiles` 前缀校验），不会动已完成目录。

## 10. 验证

V0.2 在真实模板上跑通全链路（14 页报告）：

```
lab_profile set → lab_ingest(.doc + zip) → lab_parse(3 题/4 问)
→ lab_fill(profile 自动补 6 字段 + replace/answer) → lab_compose(2 图)
→ lab_check(14 页，无 issues) → lab_verify(ok)
→ lab_archive ×2 → lab_query（索引只有 1 行）
```

覆盖点：`.doc` 经 Word 转 `.docx` 后解析正常、zip 解到 `materials/`、profile 自动补表头、`replace` 覆盖原答案段、效果图拼接、索引去重。

回归脚本在仓库外用于本地验证（`_work/e2e-v2.mjs` 等），依赖真实 docx；发布版把 `tests/` 留给后续的合成模板。

手工调试单个脚本：

```powershell
$env:PYTHONUTF8='1'
& python python/lab_parse.py request.json
```

`request.json` 内容就是工具发给脚本的参数对象。

## 12. 两种触发方式

### 12.1 对话触发（GUI）

用户把文档拖进对话并发送，或明确要求处理收件区。插件注册两样东西：

- `skills` 服务里的 `lab-workflow`（模型可加载的完整流程）；
- `systemPrompt.section` 的常驻短指令（按阶段走、不逐步确认、缺失信息一次问）。

常驻指令明确写了**不要因为文件夹里出现文件就自动开工**——收件区只是落盘位置，开工由用户消息触发。

### 12.2 文件夹 + exe（不开 GUI）

`作业启动器.exe` 是 C# WinForms 程序（源码 [launcher/Launcher.cs](../launcher/Launcher.cs)），流程：

```
双击 → 读 launcher.json → 统计 待完成 文件数
     → 点“开始处理” → 启动 dsh --profile headless <task>
     → 日志写 _work/launcher.log → 结束提示
```

实现要点：

- 启动参数：`ELECTRON_RUN_AS_NODE=1` + `DshExe <bin.js> headless --permission-mode danger-full-access --approval-policy never "<task>"`；
- API key：从 `~/.dsh/.credentials.yaml` 的 `refs.DEEPSEEK_API_KEY` 读出，注入子进程环境变量（不写入日志）；
- `--run` 静默模式：只检查收件区并执行一次，用于脚本和测试；
- 找不到 DSH 或 CLI 时给出明确提示，不静默失败。

前置条件：

- headless profile 需安装插件：`dsh plugin --profile headless add <插件目录>`（与 desktop profile 分开装）；
- headless profile 用 API key 认证（账户登录只对 desktop 生效），所以凭据里必须有 `DEEPSEEK_API_KEY`。

## 13. 已知限制

- `lab_check` 依赖本机 Word；无 Word 时只能跳过回检（`lab_verify` 会拦下没有回检记录的 job）。
- 模板的语义差异靠 `outline` + `gaps` 暴露，不做自动“理解报告结构”。
- 窗口截图（`lab_shot` 的 `window`）要求目标窗口可见、标题精确匹配；最小化或隐藏的窗口截不到。
- 代码块孤行、表头折行这类“观感”问题没有自动检测，靠页面图人工看。
- 插件本体没有 GUI；桌面触发靠 `作业启动器.exe`。
