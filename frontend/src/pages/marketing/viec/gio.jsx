import { useEffect, useState } from 'react'
import { useSetting } from '../../../store/configStore'

/* Giờ làm việc và cách hiện thời gian. Mọi phép tính hạn nằm ở máy chủ (apps/marketing/clock.py), ở đây chỉ đổi đơn vị và ghi ra chữ. */
const AM = ['08:30', '12:00'], PM = ['13:30', '17:30'], OFF = [6], TH = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']
const min = t => { const [h, m] = t.split(':').map(Number); return h * 60 + m }, p2 = n => String(n).padStart(2, '0')
const num = (n, d = 1) => String(Math.round(n * 10 ** d) / 10 ** d).replace('.', ',')

export function useWork() {
  const [a, b] = [useSetting('mkt.work_am', AM), useSetting('mkt.work_pm', PM)].sort((x, y) => (x[0] < y[0] ? -1 : 1)), off = useSetting('mkt.work_off', OFF)
  const over = Math.max(0, Math.min(min(a[1]), min(b[1])) - min(b[0])), day = min(a[1]) - min(a[0]) + min(b[1]) - min(b[0]) - over
  return { day, text: `${a.join(' đến ')}, ${b.join(' đến ')}, ${TH.filter((_, i) => !off.includes(i)).join(', ')}` }
}
/** Phút làm việc ra chữ: 5,5 giờ, 1,5 ngày. */
export const dur = (m, day) => (m >= day ? `${num(m / day)} ngày` : m >= 60 || !m ? `${num(m / 60)} giờ` : `${m} phút`)
/** 16:30 T3 12/01 */
export const dg = v => { if (!v) return '—'; const d = new Date(v); return `${p2(d.getHours())}:${p2(d.getMinutes())} ${TH[(d.getDay() + 6) % 7]} ${p2(d.getDate())}/${p2(d.getMonth() + 1)}` }
const local = v => { const d = new Date(v); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}` }
/** Thời gian mặc định của một bước trong Quy trình, ra phút. */
export const stepMinutes = (s, day) => Math.round(s.time * (s.unit === 'ngay' ? day : 60))

/** Ô nhập thời gian làm: số kèm đơn vị giờ hoặc ngày. value, onChange tính bằng phút. */
export function Dur({ value, onChange, label, changed, disabled }) {
  const { day } = useWork(), best = v => (v >= day && v * 2 % day === 0 ? 'ngay' : 'gio'), [unit, setUnit] = useState(() => best(value)), [text, setText] = useState('')
  const mult = unit === 'ngay' ? day : 60, read = t => { const n = Number(String(t).replace(',', '.')); return t !== '' && n >= 0 ? Math.round(n * mult) : null }
  // số đổi từ bên ngoài (về mặc định, dời theo hạn) thì chọn lại đơn vị cho dễ đọc
  useEffect(() => { if (read(text) === value) return; const u = best(value); setUnit(u); setText(num(value / (u === 'ngay' ? day : 60), 2)) }, [value, day])
  const pick = u => { const n = read(text) / mult; setUnit(u); if (n >= 0) onChange(Math.round(n * (u === 'ngay' ? day : 60))) }
  return <span className="tv-d"><input className={`kh-in${changed ? ' ed' : ''}`} inputMode="decimal" aria-label={`Thời gian ${label}`} disabled={disabled} value={text}
    onChange={e => { setText(e.target.value); const n = read(e.target.value); if (n !== null && n <= 30000) onChange(n) }} onBlur={() => read(text) === null && setText(num(value / mult, 2))} />
    <select className="kh-in" aria-label={`Đơn vị ${label}`} disabled={disabled} value={unit} onChange={e => pick(e.target.value)}><option value="gio">giờ</option><option value="ngay">ngày</option></select></span>
}
/** Ô chọn hạn. Chỉ báo khi rời ô, vì đang gõ dở thì ngày chưa đúng. */
export function EndInput({ value, onChange, label, late, disabled, title }) {
  const [v, setV] = useState(local(value))
  useEffect(() => setV(local(value)), [value])
  const done = () => (v && v !== local(value) ? onChange(new Date(v).toISOString(), () => setV(local(value))) : setV(local(value)))
  return <input type="datetime-local" className={`kh-in${late ? ' tv-bad' : ''}`} aria-label={`Hạn ${label}`} disabled={disabled} title={title} value={v} onChange={e => setV(e.target.value)} onBlur={done} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); done() } }} />
}
