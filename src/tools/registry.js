/**
 * 10 个确定性工具的注册表。
 * scan/ingest/verify/query/state 纯 Node；parse/fill/check/shot/archive 调 python。
 */
import { createHash } from 'node:crypto'
import { existsSync } from 'node:fs'
import { copyFile, readFile, readdir } from 'node:fs/promises'
import { basename, join } from 'node:path'
import { archiveDirName, originalsName, reportName, safeName, sourceZipName } from '../lib/naming.js'
import { courseFields, guessCourse, readProfile, studentFields, writeProfile } from '../lib/profile.js'
import { withLock } from '../lib/lock.js'
import { runPython } from '../lib/python.js'
import {
  ensureJobDirs, jobDir, jobsRoot, listJobs, newJobId, readManifest, workspaceOf, writeManifest,
} from '../lib/job.js'

const DOC_EXT = new Set(['docx', 'doc', 'pdf', 'zip', 'png', 'jpg', 'jpeg', 'webp'])
const LAUNCHER_RE = /\.(exe|cmd|bat|ps1)$/i

function fileKind(name) {
  const lower = name.toLowerCase()
  if (lower === 'launcher.json' || LAUNCHER_RE.test(lower)) return 'launcher'
  const ext = lower.includes('.') ? lower.split('.').pop() : ''
  return DOC_EXT.has(ext) ? 'document' : 'other'
}

function block(value) {
  const text = JSON.stringify(value, null, 2)
  return [{ type: 'text', text: text.length > 4000 ? text.slice(0, 4000) + '\n…(截断)' : text }]
}

function tool(name, description, properties, required, schema, execute) {
  return {
    name,
    description,
    parameters: { type: 'object', properties, required, additionalProperties: false },
    output: { schema, render: (_args, value) => block(value) },
    execute,
  }
}

export function createTools(ctx, cfg) {
  const workingDirectory = typeof ctx?.get === 'function' ? ctx.get('workingDirectory') : undefined

  async function resolveWs(args, run) {
    if (args?.workspace) return args.workspace
    if (cfg.workspace) return cfg.workspace
    if (workingDirectory && run?.agent) {
      try {
        return await workingDirectory.ensure(run.agent)
      } catch {
        /* 服务不可用时回退到进程目录 */
      }
    }
    return process.cwd()
  }

  async function requireJob(ws, jobId) {
    const manifest = await readManifest(cfg, ws, jobId)
    if (!manifest) throw new Error(`job 不存在：${jobId}`)
    return manifest
  }

  function stage(manifest, name, status = 'done', note) {
    return [...(manifest.stages || []), { name, status, at: new Date().toISOString(), ...(note ? { note } : {}) }]
  }

  return [
    tool(
      'lab_scan',
      '扫描收件目录与已完成目录，返回文件清单、类型和已有 job。不判断内容、不调用模型。',
      { workspace: { type: 'string', description: '工作区绝对路径，缺省用会话工作目录' } },
      [],
      { type: 'object', properties: { workspace: { type: 'string' }, inbox: { type: 'array' }, done: { type: 'array' }, jobs: { type: 'array' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const inboxDir = join(ws, cfg.inboxDir)
        const doneDir = join(ws, cfg.doneDir)
        const simple = async (dir) => {
          if (!existsSync(dir)) return []
          const names = await readdir(dir, { withFileTypes: true })
          return names.filter((d) => !d.name.startsWith('.')).map((d) => ({
            name: d.name,
            path: join(dir, d.name),
            dir: d.isDirectory(),
            kind: d.isDirectory() ? 'directory' : fileKind(d.name),
          }))
        }
        return {
          workspace: ws,
          inbox: await simple(inboxDir),
          done: await simple(doneDir),
          jobs: (await listJobs(cfg, ws)).map((m) => ({ jobId: m.jobId, status: m.status, doc: m.doc?.path })),
        }
      },
    ),

    tool(
      'lab_ingest',
      '为每份文档建立 job：复制原件到 job/originals、写 manifest。同一文档哈希复用已有 job。',
      {
        files: { type: 'array', items: { type: 'string' }, description: '待处理文档绝对路径（.docx/.pdf/.zip/图片）' },
        labNo: { type: 'number', description: '实验号，可省' },
        workspace: { type: 'string' },
      },
      ['files'],
      { type: 'object', properties: { jobs: { type: 'array' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const existing = await listJobs(cfg, ws)
        const profile = await readProfile(cfg, ws)
        const jobs = []
        for (const file of args.files || []) {
          if (!existsSync(file)) throw new Error(`文件不存在：${file}`)
          if (fileKind(basename(file)) !== 'document') {
            throw new Error(`不是作业文档（跳过启动器/其他文件）：${file}`)
          }
          const hash = createHash('sha256').update(await readFile(file)).digest('hex').slice(0, 16)
          const dup = existing.find((m) => m.doc?.hash === hash)
          if (dup) {
            jobs.push({ jobId: dup.jobId, reused: true, docPath: dup.doc?.path })
            continue
          }
          let jobId = newJobId()
          let n = 1
          while (existsSync(jobDir(cfg, ws, jobId))) jobId = `${newJobId()}-${n++}`
          const dir = await ensureJobDirs(cfg, ws, jobId)
          const copyPath = join(dir, 'originals', basename(file))
          await copyFile(file, copyPath)
          const converted = await withLock('word', () => runPython(cfg, 'ingest', { file, jobDir: dir }, {
            signal: run?.signal,
            timeoutMs: 200000,
          }))
          const courseName = guessCourse(profile, basename(file))
          const sf = studentFields(profile)
          const manifest = {
            jobId,
            created: new Date().toISOString(),
            status: 'new',
            doc: {
              path: file,
              hash,
              originalName: basename(file),
              normalizedPath: converted.convertedPath || copyPath,
              materialsDir: converted.materialsDir || '',
            },
            course: {
              ...(courseName ? { name: courseName } : {}),
              ...(args.labNo ? { labNo: args.labNo } : {}),
              ...courseFields(profile, courseName || ''),
              ...(sf.studentNo ? { studentNo: sf.studentNo } : {}),
              ...(sf.name ? { studentName: sf.name } : {}),
              ...(sf.class ? { className: sf.class } : {}),
              ...(sf.major ? { major: sf.major } : {}),
            },
            problems: [],
            gaps: [],
            stages: stage({}, 'ingest'),
          }
          await writeManifest(cfg, ws, jobId, manifest)
          jobs.push({ jobId, dir, docPath: file, hash, normalizedPath: converted.convertedPath || copyPath, materialsDir: converted.materialsDir || '', extracted: (converted.extracted || []).length })
        }
        return { jobs }
      },
    ),

    tool(
      'lab_profile',
      '读取或更新个人档案（姓名/学号/班级/专业）与课程表（教师/地点）。数据存工作区 .lab/profile.json，与插件代码分离。',
      {
        action: { type: 'string', enum: ['get', 'set'] },
        patch: {
          type: 'object',
          description: 'set 时合并写入：{student:{name,no,class,major}, courses:{"课程名":{teacher,place}}}',
        },
        workspace: { type: 'string' },
      },
      ['action'],
      { type: 'object', properties: { exists: { type: 'boolean' }, profile: { type: 'object' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        if (args.action === 'get') {
          const profile = await readProfile(cfg, ws)
          return { exists: Boolean(profile), profile: profile || {} }
        }
        return { exists: true, profile: await writeProfile(cfg, ws, args.patch || {}) }
      },
    ),

    tool(
      'lab_parse',
      '解析模板 docx：表头字段、题目/任务、代码/结果锚点、思考题、缺失项。输出 parsed.json 和子代 brief。',
      {
        jobId: { type: 'string' },
        labNo: { type: 'number', description: '实验号，缺省从文件名推断' },
        workspace: { type: 'string' },
      },
      ['jobId'],
      { type: 'object', properties: { parsedPath: { type: 'string' }, header: { type: 'object' }, problems: { type: 'array' }, questions: { type: 'array' }, gaps: { type: 'array' }, brief: { type: 'string' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const manifest = await requireJob(ws, args.jobId)
        const dir = jobDir(cfg, ws, args.jobId)
        const docxPath = manifest.doc?.normalizedPath || manifest.doc?.path
        if (!docxPath || !existsSync(docxPath)) throw new Error(`模板文件不存在：${docxPath}`)
        const profile = await readProfile(cfg, ws)
        const data = await runPython(cfg, 'parse', {
          docxPath,
          jobDir: dir,
          docHash: manifest.doc?.hash,
          labNo: args.labNo,
          defaults: {
            ...studentFields(profile),
            ...courseFields(profile, manifest.course?.name || ''),
          },
        }, { signal: run?.signal, timeoutMs: 120000 })
        await writeManifest(cfg, ws, args.jobId, {
          ...manifest,
          status: 'parsed',
          problems: (data.problems || []).map((p) => ({ no: p.no, title: p.title, status: 'pending' })),
          gaps: (data.gaps || []).map((g) => ({ ...g, asked: false })),
          stages: stage(manifest, 'parse'),
        })
        return data
      },
    ),

    tool(
      'lab_shot',
      '统一截图：网页/本地文件/控制台输出/窗口，2 倍图、按内容高度、裁白边。',
      {
        jobId: { type: 'string' },
        name: { type: 'string', description: '截图名，如 4-8_运行结果' },
        target: {
          type: 'object',
          properties: {
            kind: { type: 'string', enum: ['url', 'file', 'stdout', 'window'] },
            value: { type: 'string', description: 'url/file/stdout 文本或文件；window 时为窗口标题' },
            width: { type: 'number' },
            waitMs: { type: 'number' },
            script: { type: 'string', description: '截图前执行的 JS' },
          },
          required: ['kind', 'value'],
        },
        outDir: { type: 'string', description: '输出目录，缺省 job/shots' },
        workspace: { type: 'string' },
      },
      ['jobId', 'name', 'target'],
      { type: 'object', properties: { shotPath: { type: 'string' }, width: { type: 'number' }, height: { type: 'number' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const manifest = await requireJob(ws, args.jobId)
        const dir = jobDir(cfg, ws, args.jobId)
        const data = await withLock('chrome', () => runPython(cfg, 'shot', {
          jobDir: dir,
          name: args.name,
          target: args.target,
          outDir: args.outDir,
        }, { signal: run?.signal, timeoutMs: 120000 }))
        await writeManifest(cfg, ws, args.jobId, {
          ...manifest,
          stages: stage(manifest, `shot:${args.name}`),
        })
        return data
      },
    ),

    tool(
      'lab_compose',
      '把多张截图拼成一张带标签的效果图（纵排、等宽、白底），用于网页作业的效果图交付。',
      {
        jobId: { type: 'string' },
        name: { type: 'string', description: '效果图名，缺省“效果图”' },
        shots: {
          type: 'array',
          description: '按顺序拼接：{path, label}',
          items: { type: 'object' },
        },
        maxWidth: { type: 'number', description: '单张最大宽度，缺省 1400' },
        outDir: { type: 'string' },
        workspace: { type: 'string' },
      },
      ['jobId', 'shots'],
      { type: 'object', properties: { composePath: { type: 'string' }, width: { type: 'number' }, height: { type: 'number' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        await requireJob(ws, args.jobId)
        const dir = jobDir(cfg, ws, args.jobId)
        return runPython(cfg, 'compose', {
          jobDir: dir,
          name: args.name || '效果图',
          shots: args.shots,
          maxWidth: args.maxWidth,
          outDir: args.outDir,
        }, { signal: run?.signal, timeoutMs: 120000 })
      },
    ),

    tool(
      'lab_fill',
      '按 parsed.json 的表头锚点和显式 inserts（代码/图片/答案 + 段落号）确定性写入 docx。',
      {
        jobId: { type: 'string' },
        course: { type: 'string' },
        labNo: { type: 'number' },
        fields: { type: 'object', description: '表头字段覆盖，如 {studentNo, name, date}' },
        inserts: {
          type: 'array',
          description: '插入指令：{kind: code|fullCode|figure|answer, anchor: 段号, text|codeFile|path, caption}',
          items: { type: 'object' },
        },
        templatePath: { type: 'string', description: '模板路径，缺省取 manifest.doc' },
        outPath: { type: 'string', description: '成品路径，缺省 job/final/<课程>_实验N_<学号>_<姓名>.docx' },
        workspace: { type: 'string' },
      },
      ['jobId', 'course', 'labNo'],
      { type: 'object', properties: { docxPath: { type: 'string' }, stats: { type: 'object' }, issues: { type: 'array' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const manifest = await requireJob(ws, args.jobId)
        const dir = jobDir(cfg, ws, args.jobId)
        const templatePath = args.templatePath || manifest.doc?.normalizedPath || manifest.doc?.path
        const parsedPath = join(dir, 'parsed.json')
        if (!existsSync(parsedPath)) throw new Error('缺少 parsed.json，先运行 lab_parse')
        const profile = await readProfile(cfg, ws)
        const mc = manifest.course || {}
        const merged = {
          ...studentFields(profile),
          ...courseFields(profile, args.course),
          ...(mc.studentNo ? { studentNo: mc.studentNo } : {}),
          ...(mc.studentName ? { name: mc.studentName } : {}),
          ...(mc.className ? { class: mc.className } : {}),
          ...(mc.major ? { major: mc.major } : {}),
          ...(mc.teacher ? { teacher: mc.teacher } : {}),
          ...(mc.place ? { place: mc.place } : {}),
          ...(mc.date ? { date: mc.date } : {}),
          ...(args.fields || {}),
        }
        const student = { no: manifest.course?.studentNo, name: manifest.course?.studentName }
        const fallback = `${safeName(args.course)}_实验${args.labNo}.docx`
        const outPath = args.outPath || join(dir, 'final', student.no && student.name ? reportName(args.course, args.labNo, student) : fallback)
        const data = await runPython(cfg, 'fill', {
          templatePath,
          parsedPath,
          outPath,
          fields: merged,
          inserts: args.inserts ?? [],
        }, { signal: run?.signal, timeoutMs: 120000 })
        await writeManifest(cfg, ws, args.jobId, {
          ...manifest,
          status: 'filled',
          artifacts: { ...(manifest.artifacts || {}), docx: data.docxPath },
          stages: stage(manifest, 'fill'),
        })
        return data
      },
    ),

    tool(
      'lab_check',
      'Word 导出 PDF 后逐页渲染 PNG，自动检测空白页、图片超页、页底留白、图注分离。',
      {
        jobId: { type: 'string' },
        docxPath: { type: 'string', description: '缺省取 manifest.artifacts.docx' },
        dpi: { type: 'number' },
        workspace: { type: 'string' },
      },
      ['jobId'],
      { type: 'object', properties: { pdfPath: { type: 'string' }, pageCount: { type: 'number' }, pages: { type: 'array' }, issues: { type: 'array' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const manifest = await requireJob(ws, args.jobId)
        const dir = jobDir(cfg, ws, args.jobId)
        const docxPath = args.docxPath || manifest.artifacts?.docx
        if (!docxPath || !existsSync(docxPath)) throw new Error(`成品不存在：${docxPath}`)
        const data = await withLock('word', () => runPython(cfg, 'check', {
          docxPath,
          jobDir: dir,
          dpi: args.dpi ?? cfg.checkDpi,
        }, { signal: run?.signal, timeoutMs: 300000 }))
        const errors = (data.issues || []).filter((i) => i.severity === 'error').length
        const warns = (data.issues || []).filter((i) => i.severity === 'warn').length
        await writeManifest(cfg, ws, args.jobId, {
          ...manifest,
          status: 'checked',
          check: { pageCount: data.pageCount, errorCount: errors, warnCount: warns, at: new Date().toISOString() },
          stages: stage(manifest, 'check'),
        })
        return data
      },
    ),

    tool(
      'lab_verify',
      '归档前验收：成品存在、命名合规、题目全部完成、gaps 已答。',
      { jobId: { type: 'string' }, workspace: { type: 'string' } },
      ['jobId'],
      { type: 'object', properties: { ok: { type: 'boolean' }, failures: { type: 'array' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const manifest = await requireJob(ws, args.jobId)
        const failures = []
        const docx = manifest.artifacts?.docx
        if (!docx || !existsSync(docx)) {
          failures.push({ rule: 'docx-missing', detail: '成品 docx 不存在，先 lab_fill' })
        } else {
          const name = basename(docx)
          const studentNo = manifest.course?.studentNo
          const studentName = manifest.course?.studentName
          if (studentNo && !name.includes(studentNo)) failures.push({ rule: 'naming-studentNo', detail: `文件名缺学号：${name}` })
          if (studentName && !name.includes(studentName)) failures.push({ rule: 'naming-studentName', detail: `文件名缺姓名：${name}` })
          if (!/_实验\d+_/.test(name)) failures.push({ rule: 'naming-labNo', detail: `文件名缺实验号：${name}` })
        }
        for (const prob of manifest.problems || []) {
          if (prob.status !== 'done') failures.push({ rule: 'problem-pending', detail: `题 ${prob.no} 状态 ${prob.status}` })
        }
        const check = manifest.check
        if (!check) {
          failures.push({ rule: 'check-missing', detail: '尚未回检，先运行 lab_check' })
        } else {
          if ((check.pageCount || 0) <= 0) failures.push({ rule: 'page-count', detail: '页数为 0' })
          if ((check.errorCount || 0) > 0) failures.push({ rule: 'check-errors', detail: `回检有 ${check.errorCount} 个严重问题` })
        }
        for (const gap of manifest.gaps || []) {
          if (gap.asked && !gap.answer) failures.push({ rule: 'gap-unanswered', detail: gap.question })
        }
        return { ok: failures.length === 0, failures }
      },
    ),

    tool(
      'lab_archive',
      '归档成品：docx、源码 zip、效果图、原始素材入已完成目录，追加 index.jsonl，清空收件箱原文件。',
      {
        jobId: { type: 'string' },
        course: { type: 'string' },
        labNo: { type: 'number' },
        jobName: { type: 'string', description: '归档目录名，缺省 <课程名>_实验N' },
        preview: { type: 'string', description: '效果图路径，可省' },
        workspace: { type: 'string' },
      },
      ['jobId', 'course', 'labNo'],
      { type: 'object', properties: { dir: { type: 'string' }, files: { type: 'object' }, indexLine: { type: 'object' }, cleared: { type: 'array' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const manifest = await requireJob(ws, args.jobId)
        const dir = jobDir(cfg, ws, args.jobId)
        const jobName = archiveDirName(args.course, args.labNo, args.jobName)
        const inboxDir = join(ws, cfg.inboxDir)
        const inboxFiles = [manifest.doc?.path].filter((p) => p && p.startsWith(inboxDir))
        const data = await withLock('archive', () => runPython(cfg, 'archive', {
          jobDir: dir,
          workspace: ws,
          doneDir: join(ws, cfg.doneDir),
          jobName,
          course: args.course,
          labNo: args.labNo,
          jobId: args.jobId,
          docxPath: manifest.artifacts?.docx,
          previewPath: args.preview,
          zipName: sourceZipName(args.course, args.labNo, args.jobName),
          originalsName: originalsName(args.course, args.labNo, args.jobName),
          inboxFiles,
          problems: (manifest.problems || []).length,
        }, { signal: run?.signal, timeoutMs: 120000 }))
        await writeManifest(cfg, ws, args.jobId, {
          ...manifest,
          status: 'archived',
          archive: { dir: data.dir, indexLine: data.indexLine, archivedAt: new Date().toISOString() },
          stages: stage(manifest, 'archive'),
        })
        return data
      },
    ),

    tool(
      'lab_query',
      '只读查询已完成索引：按课程、实验号或关键词，不扫目录。',
      {
        course: { type: 'string' },
        labNo: { type: 'number' },
        keyword: { type: 'string' },
        limit: { type: 'number' },
        workspace: { type: 'string' },
      },
      [],
      { type: 'object', properties: { entries: { type: 'array' }, total: { type: 'number' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        const indexFile = join(ws, cfg.doneDir, 'index.jsonl')
        if (!existsSync(indexFile)) return { entries: [], total: 0 }
        const lines = (await readFile(indexFile, 'utf8')).split('\n').filter(Boolean)
        let entries = lines.map((l) => JSON.parse(l))
        if (args.course) entries = entries.filter((e) => e.course === args.course)
        if (args.labNo != null) entries = entries.filter((e) => e.labNo === args.labNo)
        if (args.keyword) {
          const k = String(args.keyword)
          entries = entries.filter((e) => JSON.stringify(e).includes(k))
        }
        const limit = args.limit ?? 50
        return { entries: entries.slice(-limit), total: entries.length }
      },
    ),

    tool(
      'lab_state',
      '读写 job manifest：get 返回当前状态（断点续跑入口），patch 合并更新。',
      {
        jobId: { type: 'string' },
        action: { type: 'string', enum: ['get', 'patch'] },
        patch: { type: 'object' },
        workspace: { type: 'string' },
      },
      ['jobId', 'action'],
      { type: 'object', properties: { found: { type: 'boolean' }, manifest: { type: 'object' } } },
      async (args, run) => {
        const ws = await resolveWs(args, run)
        if (args.action === 'get') {
          const manifest = await readManifest(cfg, ws, args.jobId)
          return { found: Boolean(manifest), manifest: manifest || {} }
        }
        const current = (await readManifest(cfg, ws, args.jobId)) ?? {
          jobId: args.jobId,
          created: new Date().toISOString(),
          status: 'new',
          problems: [],
          gaps: [],
          stages: [],
        }
        const merged = { ...current, ...args.patch }
        return { found: true, manifest: await writeManifest(cfg, ws, args.jobId, merged) }
      },
    ),
  ]
}

export { ensureJobDirs, jobDir, jobsRoot, newJobId, workspaceOf }
