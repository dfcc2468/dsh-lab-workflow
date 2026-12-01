/** 调用 python/ 脚本：stdin 传 JSON，stdout 取 JSON。 */
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const PKG_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const SCRIPTS = {
  parse: 'lab_parse.py',
  fill: 'lab_fill.py',
  check: 'lab_check.py',
  shot: 'lab_shot.py',
  archive: 'lab_archive.py',
  ingest: 'lab_ingest.py',
  compose: 'lab_compose.py',
}

export function packageRoot() {
  return PKG_ROOT
}

function candidates(cfg) {
  const list = []
  if (cfg.pythonPath) list.push(cfg.pythonPath)
  if (process.env.DSH_LAB_PYTHON) list.push(process.env.DSH_LAB_PYTHON)
  list.push(process.platform === 'win32' ? 'py' : 'python3', 'python')
  return [...new Set(list)]
}

function spawnOnce(python, script, payload, { timeoutMs, signal }) {
  return new Promise((resolve, reject) => {
    const child = spawn(python, [script], {
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
      windowsHide: true,
    })
    let out = ''
    let err = ''
    let settled = false
    const finish = (fn, value) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      signal?.removeEventListener('abort', onAbort)
      fn(value)
    }
    const onAbort = () => {
      child.kill()
      finish(reject, new Error('python 调用已取消'))
    }
    const timer = setTimeout(() => {
      child.kill()
      finish(reject, new Error(`python 超时（${timeoutMs}ms）：${script}`))
    }, timeoutMs)

    signal?.addEventListener('abort', onAbort)
    child.on('error', (e) => {
      if (e.code === 'ENOENT') finish(reject, Object.assign(new Error(`找不到解释器：${python}`), { code: 'ENOENT' }))
      else finish(reject, e)
    })
    child.stdout.on('data', (d) => { out += d.toString('utf8') })
    child.stderr.on('data', (d) => { err += d.toString('utf8') })
    child.on('close', (code) => finish(resolve, { code, out, err }))
    child.stdin.end(JSON.stringify(payload))
  })
}

export async function runPython(cfg, name, payload, options = {}) {
  const file = SCRIPTS[name]
  if (!file) throw new Error(`未知 python 脚本：${name}`)
  const script = join(PKG_ROOT, 'python', file)
  const timeoutMs = options.timeoutMs ?? 120000
  let lastError = null
  for (const python of candidates(cfg)) {
    try {
      const { code, out, err } = await spawnOnce(python, script, payload, { timeoutMs, signal: options.signal })
      let parsed
      try {
        parsed = JSON.parse(out.replace(/^\uFEFF/, ''))
      } catch {
        throw new Error(`${file} 输出不是 JSON（退出码 ${code}）：${(err || out).slice(0, 500)}`)
      }
      if (!parsed.ok) throw new Error(`${file}: ${parsed.error}`)
      return parsed.data
    } catch (e) {
      lastError = e
      if (e.code !== 'ENOENT') throw e
    }
  }
  throw lastError ?? new Error('没有可用的 python 解释器，请配置 pythonPath')
}
