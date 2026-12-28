import { useState } from 'react'
import { MonthFilter } from '../../components/common/TimeFilter'
import { useCatalog } from '../../store/configStore'

export const nf = n => Number(n || 0).toLocaleString('vi-VN')
export const vnd = n => `${nf(Math.round(n || 0))}đ`
export const short = n => (n == null ? '—' : n >= 1e6 ? `${(n / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 2 })}tr` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : nf(n))
/** '850k' -> 850000 · '1,2tr' -> 1200000 · '1.250.000' -> 1250000 · '' -> null · chữ khác -> NaN */
export function parseNum(raw) {
  const s = String(raw ?? '').trim().toLowerCase().replace(/đ$/, '').replace(/\s/g, '')
  if (!s) return null
  const m = s.match(/^(\d+(?:[.,]\d+)?)(k|tr)$/)
  if (m) return Math.round(parseFloat(m[1].replace(',', '.')) * (m[2] === 'k' ? 1e3 : 1e6))
  return /^\d{1,3}([.,]\d{3})+$|^\d+$/.test(s) ? Number(s.replace(/[.,]/g, '')) : NaN
}

/** Ô số: gõ được 850k, 1,2tr; rời ô thì hiện có dấu chấm. Trống = 0. */
export function NumIn({ value, onChange, label, width = 120, max, ...rest }) {
  const [text, setText] = useState(null), n = text === null ? value : parseNum(text), bad = Number.isNaN(n) || (max != null && n > max)
  return <input className="kh-in n" inputMode="numeric" aria-label={label} aria-invalid={bad || undefined} title={bad ? (max != null ? `Nhập số, tối đa ${nf(max)}` : 'Nhập số, ví dụ 850k hoặc 1,2tr') : undefined}
    style={{ width, height: 30, textAlign: 'right', ...(bad && { borderColor: 'var(--rd)' }) }} value={text ?? (value ? nf(value) : '')} placeholder="0"
    onChange={e => { setText(e.target.value); const v = parseNum(e.target.value); if (!Number.isNaN(v) && (max == null || (v ?? 0) <= max)) onChange(v ?? 0) }} onBlur={() => setText(null)} onFocus={e => e.target.select()} {...rest} />
}

export const thisMonth = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}` }
export const addMonth = (m, n) => { const [y, k] = m.split('-').map(Number), d = new Date(y, k - 1 + n, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}` }
export const monthName = m => `tháng ${+m.slice(5)}/${m.slice(0, 4)}`
export const Month = ({ value, onChange }) => <MonthFilter year={+value.slice(0, 4)} month={+value.slice(5)} onChange={(y, m) => onChange(`${y}-${String(m).padStart(2, '0')}`)} />

export function usePlatforms() {
  const items = useCatalog('mkt_platform'), of = Object.fromEntries(items.map(i => [i.code, i]))
  return { items, of, active: items.filter(i => i.is_active), name: c => of[c]?.name ?? c, cols: c => of[c]?.data.cols ?? [] }
}
export function Platform({ code }) {
  const { of } = usePlatforms()
  return <span style={{ display: 'inline-flex', gap: 7, alignItems: 'center', whiteSpace: 'nowrap' }}><i style={{ width: 10, height: 10, borderRadius: 3, background: of[code]?.color ?? '#94a3b8', flex: 'none' }} />{of[code]?.name ?? code}</span>
}
