// 后端以 UTC 存储时间（容器时区 UTC），前端统一按北京时间（UTC+8）显示。
// 兼容后端返回的 "2026-12-06T02:23:31" 与 "2026-12-06 02:23:31" 两种格式。
export function fmtBeijingTime(v?: string): string {
  if (!v) return ''
  // 无时区标记的 naive 时间按 UTC 解析，再加 8 小时
  const normalized = v.replace(' ', 'T')
  const utcIso = /[Zz]|[+-]\d{2}:\d{2}$/.test(normalized)
    ? normalized
    : `${normalized}Z`
  const d = new Date(utcIso)
  if (isNaN(d.getTime())) return ''
  const beijing = new Date(d.getTime() + 8 * 60 * 60 * 1000)
  const hh = String(beijing.getUTCHours()).padStart(2, '0')
  const mm = String(beijing.getUTCMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}
