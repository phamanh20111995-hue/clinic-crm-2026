/* Dùng chung cho các mục Kế toán: tải số, bảng có Xuất Excel và chọn cột, ô chọn cơ sở, tên khách. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconDownload } from '@tabler/icons-react'
import { Btn, DataTable, Field, Modal, Pick, xepCot } from '../../components/khung'
import { dmy } from '../../utils/timeRange'
import { toExcel } from '../../utils/toExcel'

export const vnd = n => `${Number(n || 0).toLocaleString('vi-VN')}đ`
export const plain = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
export const co = (q, ...o) => { const s = plain(q.trim()), so = q.replace(/\s/g, ''); return !s || o.some(x => plain(x).includes(s) || (so && String(x ?? '').includes(so))) }
export const tong = (l, f) => l.reduce((n, x) => n + Number((typeof f === 'function' ? f(x) : x[f]) || 0), 0)
const p2 = n => String(n).padStart(2, '0')
export const homNay = () => { const d = new Date(); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}` }
export const ngayVN = v => { if (!v) return '—'; const s = String(v); if (s.length === 10) return dmy(s); const d = new Date(s); return `${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()}` }
export const lucVN = v => { if (!v) return '—'; const d = new Date(v); return `${p2(d.getHours())}:${p2(d.getMinutes())} ${p2(d.getDate())}/${p2(d.getMonth() + 1)}` }
export const cachNgay = v => Math.round((new Date(`${v}T00:00:00`) - new Date(`${homNay()}T00:00:00`)) / 864e5)
export const phan = (a, b) => (b ? `${Math.round(a / b * 100)}%` : '0%')
export const mang = r => r.data?.results ?? (Array.isArray(r.data) ? r.data : [])

/** Tải theo khoá: đổi khoá nhanh thì chỉ nhận lần cuối. [số liệu, tải lại, hỏng]. Số cũ giữ nguyên trong lúc tải lại. */
export function useTai(fn, khoa) {
  const [d, setD] = useState(null), [hong, setHong] = useState(false), luot = useRef(0), f = useRef(fn)
  f.current = fn
  const tai = useCallback(() => { const n = ++luot.current; return Promise.resolve(f.current()).then(x => { if (n === luot.current) { setD(x); setHong(false) } }).catch(() => { if (n === luot.current) setHong(true) }) }, [])
  useEffect(() => { tai() }, [tai, khoa])
  return [d, tai, hong && !d]
}

const nho = k => { try { return JSON.parse(localStorage.getItem(`kt_cot_${k}`)) || {} } catch { return {} } }
/** Bảng chuẩn của Kế toán. Cột: {.., x(row): giá trị khi xuất Excel}. ten: tên file và khoá nhớ cột. */
export function Bang({ ten, columns, rows, sort: s0 = '', xuat, ...rest }) {
  const [c, setC] = useState(() => nho(ten)), [sort, setSort] = useState(s0), an = c.an ?? columns.filter(x => x.hide).map(x => x.key)
  const ghi = v => setC(o => { const n = { ...o, ...v }; try { localStorage.setItem(`kt_cot_${ten}`, JSON.stringify(n)) } catch { /* máy chặn lưu thì thôi */ } return n })
  const tai = () => { const cs = xepCot(columns, c.thuTu).filter(x => !an.includes(x.key)); toExcel(ten, cs.map(x => x.label), rows.map(r => cs.map(x => { const v = (x.x ?? x.sort)?.(r); return v ?? '' }))) }
  return <DataTable pin perPage={50} columns={columns} rows={rows} sort={sort} onSort={setSort} hidden={an} onHidden={x => ghi({ an: x })} order={c.thuTu} onOrder={x => ghi({ thuTu: x })}
    foot={<Btn s disabled={!rows.length} onClick={xuat ?? tai}><IconDownload size={15} />Xuất Excel</Btn>} {...rest} />
}

export function Khach({ id, ten, phu, tab = 'thanhtoan' }) {
  const nav = useNavigate()
  return <>{id ? <button type="button" className="kh-lnk" onClick={() => nav(`/customers/${id}?from=ketoan&tab=${tab}`)}>{ten}</button> : <b>{ten}</b>}{phu && <div className="kh-mu kh-sm">{phu}</div>}</>
}
export const cotKhach = (tab) => ({ key: 'kh', label: 'Khách hàng', min: 150, sort: r => r.customer_name, render: r => <Khach id={r.customer_id ?? (typeof r.customer === 'number' ? r.customer : null)} ten={r.customer_name} phu={r.customer_phone} tab={tab} /> })
export const tien = (key, label, f = r => r[key], more = {}) => ({ key, label, num: true, sort: r => Number(f(r) || 0), render: r => vnd(f(r)), ...more })

/** Ô chọn cơ sở, chỉ hiện khi có từ hai cơ sở. batBuoc: két phải chọn đúng một cơ sở. */
export const CoSoPick = ({ list, value, onChange, batBuoc }) => (list.length > 1 ? <Pick all={batBuoc ? undefined : 'Tất cả cơ sở'} label="Cơ sở" value={String(value ?? '')} onChange={v => onChange(v ? Number(v) : null)} options={list.map(c => [String(c.id), c.name])} /> : null)
export const Tien = ({ value, onChange, ...rest }) => <input className="kh-in" inputMode="numeric" placeholder="0" value={value ? Number(value).toLocaleString('vi-VN') : ''} onChange={e => onChange(Number(e.target.value.replace(/\D/g, '').slice(0, 12)))} {...rest} />

/** Hỏi lý do rồi làm. onSubmit(lý do). */
export function LyDo({ title, note, label = 'Lý do', submitText, danger, onSubmit, onClose }) {
  const [v, setV] = useState('')
  return <Modal title={title} submitText={submitText} danger={danger} width={480} ready={!!v.trim()} onClose={onClose} onSubmit={() => onSubmit(v.trim())}>{note && <div className="kh-note">{note}</div>}<Field label={label} need><textarea autoFocus rows={2} maxLength={255} className="kh-in" value={v} onChange={e => setV(e.target.value)} /></Field></Modal>
}
