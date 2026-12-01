# 使用说明

文档放进去，点一下，自动完成实验报告并归档。

## 两个入口

**入口一：在 DSH 里**
把文档拖进对话，按发送（或说一句“处理这个”）。agent 会自动建档、解题、截图、填报告、回检、归档。

**入口二：不开 DSH，在文件夹里**
1. 把文档放进 `待完成/`
2. 双击 `待完成/作业启动器.exe`
3. 点“开始处理”

启动器用无界面模式跑，日志在 `_work/launcher.log`。

## 个人信息写在哪

在 `.lab/profile.json`（工作区根目录），不在插件代码里：

```json
{
  "student": {
    "name": "你的姓名",
    "no": "你的学号",
    "class": "你的班级",
    "major": "你的年级专业"
  },
  "courses": {
    "课程名": { "teacher": "指导教师", "place": "实验地点" }
  }
}
```

- `student`：姓名、学号、班级、专业，填表头时自动用；
- `courses`：每门课的教师和地点，按课程名匹配；
- 也可以让 agent 用 `lab_profile` 工具读取/修改。

## 启动器配置

`launcher.json`（与启动器同目录）：

| 字段 | 作用 |
|---|---|
| `dshExe` | DSH 可执行文件路径 |
| `bin` | dsh CLI 入口（app.asar 里的 `lib/bin.js`） |
| `workspace` | 作业工作区路径 |
| `task` | 启动时交给 agent 的任务描述 |

## 它会做什么

```
lab_profile → lab_scan → lab_ingest → lab_parse
→ 逐题写代码、运行、lab_shot 截图
→ lab_fill 填报告 → lab_check 生成 PDF 逐页检查
→ lab_verify 验收 → lab_archive 归档
```

归档结果：

```
已完成/
  <作业名>/                 源码
  <作业名>_源码.zip
  <作业名>_效果图.png
  <作业名>_原始素材/
  <课程>_实验N_学号_姓名.docx
  index.jsonl              索引
```

## 注意

- `待完成/` 里的 `作业启动器.exe` 和 `launcher.json` 不是作业，不会被处理。
- 重复报告**不会删除**：归档重名时自动加 `_2`、`_3`。
- 启动器用的是无界面模式，**不会中途问你**：缺信息时按默认值走或失败。第一次建议先放一份小文档试。
- 需要本机装有 Word（导出 PDF 检查）和 Python 依赖（python-docx / Pillow / pymupdf / selenium）。
