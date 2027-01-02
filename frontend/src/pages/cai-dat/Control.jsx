import { Switch } from './ui'

export const DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']

/** Một ô cài đặt. kind: bỏ trống = công tắc, mảng [giá trị, nhãn] = ô chọn, {min, max, unit} = ô số, {many: [[giá trị, nhãn]]} = chọn nhiều, 'weekdays' = chọn thứ, 'hours' = [giờ mở, giờ đóng], 'span' = [từ, đến] có phút, 'week' = giờ riêng từng thứ, 'time' = một giờ. */
export default function Control({ kind, label, value, disabled, onChange }) {
  if (!kind) return <Switch label={label} checked={value} disabled={disabled} onChange={onChange} />
  if (Array.isArray(kind)) return <select className="cd-in" aria-label={label} disabled={disabled} value={value} onChange={e => onChange(kind.find(([v]) => String(v) === e.target.value)[0])}>{kind.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
  const many = kind === 'weekdays' ? DAYS.map((d, i) => [i, d]) : kind.many
  if (many) return (
    <div className="cd-days" role="group" aria-label={label}>{many.map(([v, l]) => {
      const on = value.includes(v)
      return <button key={v} type="button" aria-pressed={on} className={on ? 'on' : ''} disabled={disabled} onClick={() => onChange(many.map(m => m[0]).filter(x => (x === v ? !on : value.includes(x))))}>{l}</button>
    })}</div>
  )
  if (kind === 'week') return (
    <div style={{ display: 'grid', gap: 6 }}>{DAYS.map((d, i) => {
      const mode = !(i in value) ? 'chung' : value[i] ? 'rieng' : 'nghi', put = x => { const n = { ...value }; delete n[i]; onChange(x === undefined ? n : { ...n, [i]: x }) }
      return <span key={d} className="cd-unit"><span style={{ width: 26 }}>{d}</span><select className="cd-in" style={{ width: 'auto' }} aria-label={`${label}, ${d}`} disabled={disabled} value={mode} onChange={e => put({ chung: undefined, rieng: ['08:00', '17:30'], nghi: null }[e.target.value])}><option value="chung">Theo giờ mở cửa</option><option value="rieng">Giờ riêng</option><option value="nghi">Không nhận lịch</option></select>
        {mode === 'rieng' && ['từ', 'đến'].map((l, k) => <input key={l} type="time" className="cd-in" style={{ width: 'auto' }} aria-label={`${d}, ${l}`} disabled={disabled} value={value[i][k]} onChange={e => e.target.value && put(value[i].map((x, j) => (j === k ? e.target.value : x)))} />)}</span>
    })}</div>)
  if (kind === 'time') return <input type="time" className="cd-in" style={{ width: 'auto' }} aria-label={label} disabled={disabled} value={value} onChange={e => e.target.value && onChange(e.target.value)} />
  if (kind === 'span') return <span className="cd-unit">{['từ', 'đến'].map((l, i) => <span key={l}>{l} <input type="time" className="cd-in" style={{ width: 'auto' }} aria-label={`${label}, ${l}`} disabled={disabled} value={value[i]} onChange={e => e.target.value && onChange(value.map((x, k) => (k === i ? e.target.value : x)))} /> </span>)}</span>
  if (kind === 'hours') {
    const pick = (i, name, from, to) => <select className="cd-in" style={{ width: 'auto' }} aria-label={name} disabled={disabled} value={value[i]} onChange={e => onChange(value.map((h, k) => (k === i ? Number(e.target.value) : h)))}>
      {Array.from({ length: to - from + 1 }, (_, h) => <option key={h} value={h + from}>{String(h + from).padStart(2, '0')}:00</option>)}</select>
    return <span className="cd-unit">{pick(0, 'Giờ mở cửa', 0, 23)} đến {pick(1, 'Giờ đóng cửa', 1, 24)}</span>
  }
  return <span className="cd-unit"><input type="number" style={kind.max >= 1e6 ? { width: 130 } : undefined} min={kind.min} max={kind.max} className="cd-in num" aria-label={label} disabled={disabled} value={value} onChange={e => onChange(e.target.value === '' ? '' : Number(e.target.value))} />{kind.unit}</span>
}
