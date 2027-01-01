/* Đơn đã duyệt còn nợ của Sale, thu nợ ngay tại bảng. */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getCongNo } from '../../../api/payments'
import TimeFilter, { OutsideNote } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, DataTable, Failed, Kpis, Loading, Search } from '../../../components/khung'
import { useCan } from '../../../store/configStore'
import ThuNoKTModal from '../../ketoan/modals/ThuNoKTModal'
import { vnd } from '../../lich/chung'

export const plain = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
export default function CongNoTab({ onDoi }) {
  const can = useCan(), nav = useNavigate(), [d, setD] = useState(null), [q, setQ] = useState(''), [sort, setSort] = useState('no:desc'), [thu, setThu] = useState(null), t = useTimeRange('congno', { def: 'all' })
  const tai = useCallback(() => getCongNo().then(r => setD((r.data ?? []).map(x => ({ ...x, id: x.contract_id })))).catch(() => setD(o => o || false)), [])
  useEffect(() => { tai() }, [tai])
  if (d === false) return <Body><Failed onRetry={() => { setD(null); tai() }} /></Body>
  if (!d) return <Body><Loading /></Body>
  const s = plain(q.trim()), so = q.replace(/\s/g, ''), l = d.filter(c => (s ? plain(c.customer_name).includes(s) || c.customer_phone?.includes(so) || plain(c.contract_no).includes(s) : t.has(c.created_at))), tong = k => l.reduce((n, c) => n + Number(c[k] || 0), 0)
  const cot = [{ key: 'kh', label: 'Khách hàng', sort: c => c.customer_name, render: c => <><button type="button" className="kh-lnk" onClick={() => nav(`/customers/${c.customer_id}?from=sale&tab=thanhtoan`)}>{c.customer_name}</button><div className="kh-mu kh-sm">{c.customer_phone}</div></> }, { key: 'ma', label: 'Mã đơn', render: c => c.contract_no },
    { key: 'ngay', label: 'Ngày đơn', sort: c => c.created_at, render: c => new Date(c.created_at).toLocaleDateString('vi-VN') }, { key: 'tong', label: 'Tổng đơn', num: true, sort: c => Number(c.final_amount), render: c => vnd(c.final_amount) }, { key: 'thu', label: 'Đã thu', num: true, render: c => vnd(c.paid) }, { key: 'no', label: 'Còn nợ', num: true, sort: c => Number(c.remaining), render: c => <b className="kh-bad">{vnd(c.remaining)}</b> }]
  return <Body>
    <Kpis items={[{ label: 'Tổng còn nợ', value: vnd(tong('remaining')), tone: l.length ? 'wa' : '' }, { label: 'Đơn còn nợ', value: l.length }, { label: 'Đã thu của các đơn này', value: vnd(tong('paid')) }]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm tên, SĐT, mã đơn" /><TimeFilter t={t} searching={!!q.trim()} /></div>
    {!s && <OutsideNote n={d.length - l.length} what="đơn còn nợ" onShow={t.showAll} />}
    <DataTable pin columns={cot} rows={l} sort={sort} onSort={setSort} perPage={50} empty="Không có đơn nào còn nợ." actions={can('payments.create') ? c => <Btn s p onClick={() => setThu(c)}>Thu</Btn> : undefined} />
    {thu && <ThuNoKTModal contract={thu} onClose={() => setThu(null)} onDone={() => { setThu(null); tai(); onDoi?.() }} />}
  </Body>
}
