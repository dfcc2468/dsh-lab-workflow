/**
 * Host 插件入口：注册工具、流程技能和一段常驻指令。
 * 用户把文档放进收件区或直接发来文档时，agent 按 lab-workflow 技能一次走完。
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolveConfig } from './src/config.js'
import { createTools } from './src/tools/registry.js'

export const inject = ['tools']

const SKILL_FILE = fileURLToPath(new URL('./skills/lab-workflow/SKILL.md', import.meta.url))

export function apply(ctx, config) {
  const cfg = resolveConfig(config)
  for (const definition of createTools(ctx, cfg)) {
    ctx.effect(() => ctx.tools.register(definition))
  }

  const skills = typeof ctx.get === 'function' ? ctx.get('skills') : undefined
  if (skills) {
    const content = readFileSync(SKILL_FILE, 'utf8')
    ctx.effect(() => skills.register({
      name: 'lab-workflow',
      description: '处理作业文档：扫描收件区、解析模板、填写报告、回检、归档。',
      whenToUse: '用户把文档放进收件区或发来作业文档，要求完成、整理或填写实验报告时。',
      content,
      source: 'custom',
      invocation: { modelInvocable: true, userInvocable: true },
    }))
  }

  const systemPrompt = typeof ctx.get === 'function' ? ctx.get('systemPrompt') : undefined
  if (systemPrompt) {
    ctx.effect(() => systemPrompt.section({
      name: 'lab-workflow',
      order: 500,
      text: `处理作业文档时，先加载 lab-workflow 技能，按阶段一次走完：lab_profile → lab_scan → lab_ingest → lab_parse → lab_fill / lab_shot / lab_compose → lab_check → lab_verify → lab_archive。用户在对话里发来作业文档、或明确要求处理收件区时才开始；不要因为文件夹里出现文件就自动开工。缺失信息合并成一次提问。`,
    }))
  }
}
