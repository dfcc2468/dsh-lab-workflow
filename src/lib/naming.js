/** 命名与归档目录拼装。所有产物名只从这里出，避免各处手拼。 */

const ILLEGAL = /[\\/:*?"<>|]/g

export function safeName(s) {
  return String(s).replace(ILLEGAL, '_').trim()
}

/** <课程名>_实验N_<学号>_<姓名>.docx */
export function reportName(course, labNo, student) {
  const no = student?.no ?? student?.studentNo ?? ''
  const name = student?.name ?? ''
  return safeName(`${course}_实验${labNo}_${no}_${name}`) + '.docx'
}

/** 已完成/<作业名>/，作业名默认 <课程名>_实验N */
export function archiveDirName(course, labNo, explicit) {
  return safeName(explicit || `${course}_实验${labNo}`)
}

export function sourceZipName(course, labNo, explicit) {
  return safeName(explicit || `${course}_实验${labNo}`) + '_源码.zip'
}

export function previewName(course, labNo, explicit) {
  return safeName(explicit || `${course}_实验${labNo}`) + '_效果图.png'
}

export function originalsName(course, labNo, explicit) {
  return safeName(explicit || `${course}_实验${labNo}`) + '_原始素材'
}
