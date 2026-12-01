/** 个人档案与课程表：与插件代码分离，存放在工作区 .lab/profile.json。 */
import { existsSync } from 'node:fs'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'

export const PROFILE_VERSION = 1

export function profilePath(cfg, workspace) {
  return cfg.profilePath || join(workspace, '.lab', 'profile.json')
}

export async function readProfile(cfg, workspace) {
  const file = profilePath(cfg, workspace)
  if (!existsSync(file)) return null
  try {
    return JSON.parse(await readFile(file, 'utf8'))
  } catch {
    return null
  }
}

export async function writeProfile(cfg, workspace, patch) {
  const file = profilePath(cfg, workspace)
  const current = (await readProfile(cfg, workspace)) || { version: PROFILE_VERSION }
  const merged = {
    ...current,
    ...patch,
    version: PROFILE_VERSION,
    student: { ...(current.student || {}), ...(patch.student || {}) },
    courses: { ...(current.courses || {}), ...(patch.courses || {}) },
    updated: new Date().toISOString(),
  }
  await mkdir(dirname(file), { recursive: true })
  await writeFile(file, JSON.stringify(merged, null, 2), 'utf8')
  return merged
}

/** profile → 表头字段（键与 parsed.header.fields 的 key 一致）。 */
export function studentFields(profile) {
  const s = profile?.student || {}
  const out = {}
  if (s.no) out.studentNo = s.no
  if (s.name) out.name = s.name
  if (s.class) out.class = s.class
  if (s.major) out.major = s.major
  return out
}

export function courseFields(profile, courseName) {
  const c = profile?.courses?.[courseName]
  if (!c) return {}
  const out = {}
  if (c.teacher) out.teacher = c.teacher
  if (c.place) out.place = c.place
  return out
}

/** 从文件名里找课程名（profile.courses 的 key 包含在文件名中，取最长匹配）。 */
export function guessCourse(profile, filename) {
  const names = Object.keys(profile?.courses || {})
  const hit = names.filter((n) => filename.includes(n)).sort((a, b) => b.length - a.length)[0]
  return hit || null
}
