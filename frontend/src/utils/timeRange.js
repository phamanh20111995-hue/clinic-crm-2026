// Khoảng thời gian dùng chung cho mọi màn. Ngày là chuỗi YYYY-MM-DD theo giờ máy, hai đầu đều tính.
const pad = n => String(n).padStart(2, '0')
const utc = s => new Date(s + 'T00:00:00Z')
const iso = d => d.toISOString().slice(0, 10)
const endOf = (y, m) => iso(new Date(Date.UTC(y, m, 0)))
const YMD = /^\d{4}-\d\d-\d\d$/

export const localDay = v => {
  if (!v) return ''
  if (typeof v === 'string' && YMD.test(v)) return v
  const d = new Date(v)
  return isNaN(d) ? '' : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
export const today = () => localDay(new Date())
export const addDays = (s, n) => { const d = utc(s); d.setUTCDate(d.getUTCDate() + n); return iso(d) }
export const monthRange = (y, m) => [`${y}-${pad(m)}-01`, endOf(y, m)]
export const quarterRange = (y, q) => [`${y}-${pad(q * 3 - 2)}-01`, endOf(y, q * 3)]
export const yearRange = y => [`${y}-01-01`, `${y}-12-31`]
const shiftMonth = (s, n) => { const d = utc(s.slice(0, 8) + '01'); d.setUTCMonth(d.getUTCMonth() + n); return [d.getUTCFullYear(), d.getUTCMonth() + 1] }
const days = (a, b) => Math.round((utc(b) - utc(a)) / 864e5)

export const PAST = [['today', 'Hôm nay'], ['yest', 'Hôm qua'], ['d7', '7 ngày qua'], ['d30', '30 ngày qua'], ['wk', 'Tuần này'], ['lwk', 'Tuần trước'], ['mo', 'Tháng này'], ['lmo', 'Tháng trước'], ['qu', 'Quý này'], ['lqu', 'Quý trước'], ['yr', 'Năm nay'], ['lyr', 'Năm trước'], ['all', 'Tất cả']]
export const FUTURE = [['tom', 'Ngày mai'], ['n7', '7 ngày tới'], ['nwk', 'Tuần sau'], ['nmo', 'Tháng sau']]

/** Khoảng của một mục chọn nhanh; 'all' trả ['', '']. Mã lạ trả null. */
export function presetRange(key, now = today()) {
  const y = +now.slice(0, 4), m = +now.slice(5, 7), q = Math.ceil(m / 3), mon = addDays(now, -((utc(now).getUTCDay() + 6) % 7))
  switch (key) {
    case 'today': return [now, now]
    case 'yest': return [addDays(now, -1), addDays(now, -1)]
    case 'd7': return [addDays(now, -6), now]
    case 'd30': return [addDays(now, -29), now]
    case 'wk': return [mon, addDays(mon, 6)]
    case 'lwk': return [addDays(mon, -7), addDays(mon, -1)]
    case 'mo': return monthRange(y, m)
    case 'lmo': return monthRange(...shiftMonth(now, -1))
    case 'qu': return quarterRange(y, q)
    case 'lqu': return q > 1 ? quarterRange(y, q - 1) : quarterRange(y - 1, 4)
    case 'yr': return yearRange(y)
    case 'lyr': return yearRange(y - 1)
    case 'tom': return [addDays(now, 1), addDays(now, 1)]
    case 'n7': return [addDays(now, 1), addDays(now, 7)]
    case 'nwk': return [addDays(mon, 7), addDays(mon, 13)]
    case 'nmo': return monthRange(...shiftMonth(now, 1))
    case 'all': return ['', '']
    default: return null
  }
}

/** Khoảng tròn tháng, quý, năm hay số ngày bất kỳ: để lùi, tới và so kỳ trước cho đúng. */
export function kindOf([a, b]) {
  if (!a || !b) return 'all'
  const y = +a.slice(0, 4), m = +a.slice(5, 7)
  if (a.endsWith('-01-01') && b === `${y}-12-31`) return 'y'
  if (a.endsWith('-01') && b === endOf(y, m)) return 'm'
  if (a.endsWith('-01') && m % 3 === 1 && b === endOf(y, m + 2)) return 'q'
  return 'd'
}

export function stepRange([a, b], n) {
  const k = kindOf([a, b])
  if (k === 'all') return [a, b]
  if (k === 'y') return yearRange(+a.slice(0, 4) + n)
  if (k === 'm') return monthRange(...shiftMonth(a, n))
  if (k === 'q') { const [y, m] = shiftMonth(a, 3 * n); return quarterRange(y, (m + 2) / 3) }
  const len = days(a, b) + 1
  return [addDays(a, len * n), addDays(b, len * n)]
}

/** Kỳ trước để so. Kỳ đang chạy dở thì chỉ so đúng số ngày đã qua. */
export function previousRange([a, b], now = today()) {
  const p = stepRange([a, b], -1)
  if (a <= now && b > now && kindOf([a, b]) !== 'd') {
    const end = addDays(p[0], days(a, now))
    return [p[0], end < p[1] ? end : p[1]]
  }
  return p
}

export const dmy = s => `${s.slice(8)}/${s.slice(5, 7)}/${s.slice(0, 4)}`
export const rangeText = ([a, b]) => !a ? 'mọi ngày' : a === b ? dmy(a) : `${dmy(a)} đến ${dmy(b)}`
export function rangeName([a, b], now = today()) {
  const hit = [...PAST, ...FUTURE].find(([k]) => presetRange(k, now).join() === [a, b].join())
  if (hit) return hit[1]
  const y = a.slice(0, 4), m = +a.slice(5, 7)
  return { m: `Tháng ${m}/${y}`, q: `Quý ${(m + 2) / 3}/${y}`, y: `Năm ${y}`, d: 'Tuỳ chọn' }[kindOf([a, b])]
}
export const isDay = s => YMD.test(s || '') && !isNaN(utc(s)) && iso(utc(s)) === s
