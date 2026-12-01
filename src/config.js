/** 插件默认配置与用户配置合并。 */
export const DEFAULTS = {
  workspace: '',
  inboxDir: '待完成',
  doneDir: '已完成',
  jobsDir: '_work/jobs',
  pythonPath: '',
  profilePath: '',
  maxParallel: 1,
  shotWidth: 1000,
  shotScale: 2,
  checkDpi: 110,
}

export function resolveConfig(config = {}) {
  return { ...DEFAULTS, ...config }
}
