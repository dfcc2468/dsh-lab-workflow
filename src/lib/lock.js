/** 进程内串行队列：Chrome、Word、归档目录是共享资源，按名字串行。 */
const queues = new Map()

export function withLock(name, task) {
  const prev = queues.get(name) || Promise.resolve()
  const next = prev.then(task, task)
  queues.set(name, next.catch(() => {}))
  return next
}
