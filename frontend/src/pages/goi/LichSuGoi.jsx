/* Lịch sử gọi của một bộ phận và số liệu trong khoảng. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getLichSuGoi, getNguoi } from '../../api/calls'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, DataTable, Failed, Kpis, Loading, Pick, Search, Tag } from '../../components/khung'
import { useCatalog, useScope, useSetting } from '../../store/configStore'
import { lucGi } from './GhiGoi'
import { QUYEN } from './ViecHomNay'

/** Số phút trong giờ gọi, không đổi ra ngày vì một ngày gọi không phải 24 giờ. */
const cho = n => (n < 60 ? `${n} phút` : `${Math.round(n / 60)} giờ`)
const TONE = { talk: 'ok', miss: 'wa', wrong: 'rd', issue: 'rd' }
export default function LichSuGoi({ dept }) {
  const nav = useNavigate(), lead = ['team', 'all'].includes(useScope(QUYEN[dept])), t = useTimeRange(`goi-${dept}`, { def: 'today' }), han = useSetting('lead.first_minutes', 10)
  const kq = useCatalog('call_result').filter(x => x.data.depts?.includes(dept)), [ds, setDs] = useState([]), [d, setD] = useState(null)
  const [f, setF] = useState({ q: '', nguoi: '', kq: '', page: 1, size: 50 }), [tim, setTim] = useState(''), luot = useRef(0), set = x => setF(o => ({ ...o, page: 1, ...x }))
  useEffect(() => { if (lead) getNguoi(dept).then(r => setDs(r.data)).catch(() => {}) }, [dept, lead])
  useEffect(() => { const h = setTimeout(() => tim !== f.q && set({ q: tim }), 350); return () => clearTimeout(h) }, [tim, f.q])
  const kh = JSON.stringify(t.params), tai = useCallback(() => { const n = ++luot.current; getLichSuGoi({ dept, ...JSON.parse(kh), q: f.q || undefined, nguoi: f.nguoi || undefined, kq: f.kq || undefined, page: f.page, page_size: f.size }).then(r => n === luot.current && setD(r.data)).catch(e => { if (n !== luot.current) return; if (e?.response?.status === 404 && f.page > 1) set({}); else setD(false) }) }, [dept, kh, f])
  useEffect(() => { tai() }, [tai])
  const n = d?.numbers, pt = x => (n?.total ? ` (${Math.round(x / n.total * 100)}%)` : '')
  const cot = [
    { key: 'at', label: 'Lúc', render: c => <span style={{ whiteSpace: 'nowrap' }}>{lucGi(c.at)}</span> }, { key: 'kh', label: 'Khách hàng', render: c => <><button type="button" className="kh-lnk" onClick={() => nav(`/customers/${c.customer}?from=${dept}`)}>{c.name}</button><div className="kh-mu kh-sm">{c.phone}</div></> },
    { key: 'lan', label: 'Lần', num: true, render: c => c.number }, { key: 'kq', label: 'Kết quả', render: c => <Tag plain tone={TONE[c.kind] ?? ''}>{c.result}</Tag> }, { key: 'b', label: 'Bước tiếp theo', render: c => [c.next, c.reason].filter(Boolean).join(', ') || '—' },
    { key: 'gc', label: 'Ghi chú', min: 200, render: c => c.notes || '—' }, ...(dept === 'tele' ? [{ key: 'cho', label: 'Gọi sau', render: c => (c.wait == null ? '—' : <span className={c.wait > han ? 'kh-bad' : ''}>{cho(c.wait)}</span>) }] : []), ...(lead ? [{ key: 'ai', label: 'Người gọi', render: c => c.who || '—' }] : [])]
  return <Body>
    {n && <Kpis items={[{ label: 'Cuộc gọi', value: n.total }, { label: 'Nghe máy', value: `${n.talk}${pt(n.talk)}`, tone: n.talk ? 'ok' : '' }, { label: 'Đặt được lịch', value: `${n.book}${pt(n.book)}`, tone: n.book ? 'bl' : '' }, ...(dept === 'tele' ? [{ label: 'Gọi data mới sau', value: n.wait == null ? '—' : cho(n.wait), sub: `Mục tiêu dưới ${han} phút`, tone: n.wait > han ? 'rd' : '' }] : [])]} />}
    <div className="kh-fx"><Search value={tim} onChange={setTim} placeholder="Tìm tên, SĐT" />{lead && ds.length > 0 && <Pick all="Mọi người" value={f.nguoi} onChange={nguoi => set({ nguoi })} options={ds.map(p => [String(p.id), p.name])} />}<Pick all="Mọi kết quả" value={f.kq} onChange={x => set({ kq: x })} options={kq.map(x => [x.code, x.name])} /><TimeFilter t={t} searching={!!f.q} /></div>
    {d === false ? <Failed onRetry={tai} /> : !d ? <Loading /> : <DataTable columns={cot} rows={d.results} empty="Chưa có cuộc gọi nào." server={{ page: f.page, size: f.size, count: d.count, onPage: page => setF(o => ({ ...o, page })), onSize: size => set({ size }) }} />}
  </Body>
}
