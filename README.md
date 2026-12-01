# dsh-lab-workflow

DeepSeek Harness 插件：把老师下发的作业文档变成可归档的实验报告。

插件只提供**确定性工具**（扫描、解析、截图、填写、回检、归档），流程由 agent 按技能 `lab-workflow` 执行：文档级子代内部循环题目，最后统一验收归档。

> 版本 0.1.0 · 许可证 MIT

##作者的话
这东西主要的拿去搞定大学老师下发的烦人的电子版作业。我除了提出结构外，基本都是vibe——coding，所以可能写到很烂。我让AI加了个文档来着，可以看见技术链路，有想法的可以读一下。

## 特性

- 收件区扫描、`.doc` 自动转 `.docx`、素材 zip 解压
- 模板 docx 解析：表头锚点、题目/任务、代码/结果锚点、思考题、缺失项
- 统一截图（网页 / 文件 / 控制台 / 窗口），2 倍图、裁白边
- 按锚点确定性填报告（插入代码、图片、图注、答案，或替换占位段）
- 多张截图拼效果图
- Word 导出 PDF 逐页渲染，自动检测空白页、图片超页、页底留白、图注分离
- 归档到 `已完成/`，追加 `index.jsonl`，重名自动加 `_2`、`_3`，不覆盖不删除
- 个人档案与课程表与代码分离（`.lab/profile.json`）

## 工具

| 工具 | 作用 |
|---|---|
| `lab_scan` | 扫描收件箱与已完成目录 |
| `lab_ingest` | 建 job、`.doc` 转 `.docx`、解压素材 zip |
| `lab_profile` | 个人档案与课程表（`.lab/profile.json`） |
| `lab_parse` | 解析模板 docx → `parsed.json` |
| `lab_shot` | 统一截图（网页/文件/控制台/窗口，2 倍图） |
| `lab_fill` | 按锚点填 docx（插入/替换） |
| `lab_compose` | 多张截图拼效果图 |
| `lab_check` | 导出 PDF、逐页渲染、自动检测排版问题 |
| `lab_verify` | 归档前验收 |
| `lab_archive` | 归档 + `index.jsonl`（同 job 去重） |
| `lab_query` | 查归档索引 |
| `lab_state` | 读写 job manifest（断点续跑） |

## 安装

**方式一：本地目录**——把本目录放到任意位置，在 DSH 的 **插件 → 添加插件** 里选择它。

**方式二：让 agent 装**——让 DSH 用 `plugin_manager` 的 `install_bundle` 指向本目录。

装完在**新会话**里生效（工具与 `lab-workflow` 技能会出现）。

配置在 `cordis.patch.yml` 的 `config`：工作区、收件/归档目录、`jobsDir`、`pythonPath`、`profilePath`、`maxParallel`。

### 依赖

- DeepSeek Harness
- Python 3.11+：`python-docx`、`Pillow`、`pymupdf`、`selenium`
- Chrome（Selenium Manager 自动取驱动）
- 本机 Word（仅 `lab_check` 导出 PDF 用）

## 用法

### 在对话里

把文档拖进 DSH 对话并发送（或明确说“处理收件区”），agent 自动走完：

```
lab_profile → lab_scan → lab_ingest → lab_parse
→ 逐题写代码、运行、lab_shot 截图
→ lab_fill 填报告 → lab_check 回检
→ lab_verify 验收 → lab_archive 归档
```

文件夹里出现文件**不会**自动开工，必须由消息触发。

### 不开 GUI：文件夹 + exe

1. 把文档放进 `待完成/`
2. 双击 `作业启动器.exe`，点“开始处理”

启动器走 headless profile，日志在 `_work/launcher.log`。它读取同目录 `launcher.json`：

```json
{
  "dshExe": "…/DeepSeek Harness.exe",
  "bin": "…/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js",
  "workspace": "…/作业",
  "task": "按 lab-workflow 技能处理 待完成 目录…"
}
```

API key 取自 `~/.dsh/.credentials.yaml` 的 `refs.DEEPSEEK_API_KEY`；headless profile 需先装一次插件：

```powershell
dsh plugin --profile headless add <插件目录>
```

源码在 [launcher/Launcher.cs](launcher/Launcher.cs)，用 [launcher/build.ps1](launcher/build.ps1) 重新编译。

## 个人信息

不在插件代码里。工作区根 `.lab/profile.json`：

```json
{
  "student": { "name": "张三", "no": "202400000000", "class": "1 班", "major": "2024 计算机科学与技术" },
  "courses": { "课程名": { "teacher": "指导教师", "place": "实验楼 101" } }
}
```

`lab_fill` 合并表头时按 `显式 fields > job manifest > profile > 模板原值` 取值。

## 归档结构

```
已完成/
  <作业名>/                 源码
  <作业名>_源码.zip
  <作业名>_效果图.png
  <作业名>_原始素材/
  课程_实验N_学号_姓名.docx
  index.jsonl
```

## 结构

```
index.js                 Host 插件入口（工具 + 技能 + 常驻指令）
cordis.patch.yml         Loader 行与默认配置
src/tools/registry.js    12 个工具定义
src/lib/                 job / naming / profile / lock / python
python/                  lab_*.py 脚本
schemas/                 parsed / manifest / result / index-entry
skills/lab-workflow/     流程规范
launcher/                启动器源码与构建脚本
docs/TECH.md             接口与技术链路
docs/DETAIL.md           插件详情页
```

## 限制

- `lab_check` 依赖本机 Word；
- 窗口截图要求目标窗口可见、标题精确匹配；
- 启动器（headless）不会中途提问，缺信息时按默认值走或失败，建议先放一份小文档试。

## 开发

```powershell
# 语法检查
node --check index.js
python -m py_compile python/*.py
```

## 许可

MIT
