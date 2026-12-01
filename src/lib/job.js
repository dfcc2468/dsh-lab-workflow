/** 一个文档对应一个 job 目录：_work/jobs/<jobId>/ */
import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { join } from 'node:path'

export const MANIFEST_VERSION = 1

export function workspaceOf(cfg, exec) {
  return cfg.workspace || process.cwd()
}

export function jobsRoot(cfg, workspace) {
  return join(workspace, cfg.jobsDir)
}

export function jobDir(cfg, workspace, jobId) {
  return join(jobsRoot(cfg, workspace), jobId)
}

export function newJobId(now = new Date()) {
  const p = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}${p(now.getMonth() + 1)}${p(now.getDate())}-${p(now.getHours())}${p(now.getMinutes())}-${p(now.getSeconds())}`
}

export async function ensureJobDirs(cfg, workspace, jobId) {
  const dir = jobDir(cfg, workspace, jobId)
  for (const sub of ['code', 'out', 'shots', 'final', 'pages', 'originals']) {
    await mkdir(join(dir, sub), { recursive: true })
  }
  return dir
}

export async function readManifest(cfg, workspace, jobId) {
  const file = join(jobDir(cfg, workspace, jobId), 'manifest.json')
  if (!existsSync(file)) return null
  return JSON.parse(await readFile(file, 'utf8'))
}

export async function writeManifest(cfg, workspace, jobId, manifest) {
  manifest.version = MANIFEST_VERSION
  manifest.updated = new Date().toISOString()
  const dir = jobDir(cfg, workspace, jobId)
  await mkdir(dir, { recursive: true })
  await writeFile(join(dir, 'manifest.json'), JSON.stringify(manifest, null, 2), 'utf8')
  return manifest
}

export async function listJobs(cfg, workspace) {
  const root = jobsRoot(cfg, workspace)
  if (!existsSync(root)) return []
  const names = (await readdir(root)).filter((n) => !n.startsWith('.'))
  const jobs = []
  for (const name of names) {
    const manifest = await readManifest(cfg, workspace, name).catch(() => null)
    if (manifest) jobs.push(manifest)
  }
  return jobs.sort((a, b) => String(a.created).localeCompare(String(b.created)))
}
