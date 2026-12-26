// Cảnh báo khách chờ — quy tắc lấy từ Cài đặt > Cảnh báo khách chờ, không viết số phút trong màn.
const STAGE = {
  cho: ['confirmed', 'waiting_consult', 'waiting_treat'],
  phong: ['consulting', 'in_progress'],
  qua_gio: ['pending'],
}
const RANK = { cam: 1, do: 2, nhay: 3 }
export const ALERT_COLOR = { cam: '#d97706', do: '#dc2626', nhay: '#dc2626' }

/** Số phút ở trạng thái hiện tại; lượt chưa đến thì là số phút quá giờ hẹn (null nếu chưa quá). */
export function waitMinutes(appt, now) {
  const from = appt.status === 'pending' ? appt.scheduled_at : (appt.status_changed_at || appt.created_at)
  if (!from) return null
  const mins = Math.floor((now - new Date(from).getTime()) / 60000)
  return appt.status === 'pending' && mins <= 0 ? null : Math.max(0, mins)
}

/** Quy tắc nặng nhất đang chạm, hoặc null. */
export function waitAlert(appt, now, rules) {
  const mins = waitMinutes(appt, now)
  if (mins == null) return null
  return rules
    .filter(r => r.is_active && STAGE[r.data.from]?.includes(appt.status) && mins > r.data.minutes
      && (r.data.clinic == null || r.data.clinic === appt.clinic))
    .map(r => ({ level: r.data.level, color: ALERT_COLOR[r.data.level], name: r.name, message: r.data.message, mins }))
    .sort((a, b) => RANK[b.level] - RANK[a.level])[0] ?? null
}
