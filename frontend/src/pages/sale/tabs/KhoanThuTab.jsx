/* Các khoản thu do mình ghi, chờ kế toán xác nhận; khoản bị báo lệch thì sửa tại đây. */
import { useCallback, useEffect, useState } from 'react'
import { getPaymentsMine } from '../../../api/payments'
import TimeFilter, { Compare } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, DataTable, Failed, Kpis, Loading, Pick, Search, Seg, Tag } from '../../../components/khung'
import { vnd } from '../../lich/chung'
import SuaThuModal from '../modals/SuaThuModal'
import { plain } from './CongNoTab'

const TT = { cho_xac_nhan: ['Chờ xác nhận', 'wa'], da_xac_nhan: ['Đã xác nhận', 'ok'], lech: ['Lệch, cần sửa', 'rd'] }
const HT = { tm: ['Tiền mặt', 'cash_amount'], ck: ['Chuyển khoản', 'transfer_amount'], the: ['Thẻ', 'card_amount'], tg: ['Trả góp', 'installment_amount'] }
export default function KhoanThuTab() {
  const [d, setD] = useState(null), [q, setQ] = useState(''), [tt, setTt] = useState(''), [ht, setHt] = useState(''), [sua, setSua] = useState(null), t = useTimeRange('khoanthu', { def: 'today' })
  const tai = useCallback(() => getPaymentsMine().then(r => setD(r.data?.results ?? r.data ?? [])).catch(() => setD(o => o || false)), [])
  useEffect(() => { tai() }, [tai])
  if (d === false) return <Body><Failed onRetry={() => { setD(null); tai() }} /></Body>
  if (!d) return <Body><Loading /></Body>
  const s = plain(q.trim()), dem = k => d.filter(r => r.verify_status === k).length, cong = l => l.reduce((n, r) => n + Number(r.total || 0), 0), trong = d.filter(r => t.has(r.received_at)), mo = ['cho_xac_nhan', 'lech'].includes(tt)      // việc còn chờ thì không giới hạn thời gian
  const l = d.filter(r => (!tt || r.verify_status === tt) && (!ht || Number(r[HT[ht][1]]) > 0) && (s ? plain(r.customer_name).includes(s) || plain(r.contract_no).includes(s) : mo || t.has(r.received_at)))
  const cot = [{ key: 'kh', label: 'Khách hàng', render: r => <><b>{r.customer_name}</b><div className="kh-mu kh-sm">{r.contract_no}</div></> }, { key: 'ngay', label: 'Ngày thu', render: r => (r.received_at || '').slice(0, 10).split('-').reverse().join('/') }, { key: 'tien', label: 'Số tiền', num: true, render: r => <b>{vnd(r.total)}</b> },
    { key: 'ct', label: 'Hình thức', render: r => Object.values(HT).filter(([, k]) => Number(r[k]) > 0).map(([n, k]) => `${n} ${vnd(r[k])}${k === 'card_amount' && Number(r.card_fee) > 0 ? ` (phí ${vnd(r.card_fee)})` : ''}`).join(', ') }, { key: 'tt', label: 'Kế toán', render: r => <><Tag tone={TT[r.verify_status]?.[1]}>{TT[r.verify_status]?.[0] ?? r.verify_status}</Tag>{r.verify_status === 'lech' && r.verify_note && <div className="kh-bad kh-sm">{r.verify_note}</div>}</> }]
  return <Body>
    <Kpis items={[{ label: `Đã ghi thu, ${t.name.toLowerCase()}`, value: vnd(cong(trong)), sub: <Compare t={t} now={cong(trong)} prev={cong(d.filter(r => t.hadPrev(r.received_at)))} fmt={vnd} /> }, { label: 'Chờ xác nhận', value: dem('cho_xac_nhan'), tone: dem('cho_xac_nhan') ? 'wa' : '' }, { label: 'Lệch, cần sửa', value: dem('lech'), tone: dem('lech') ? 'rd' : '' }]} />
    <div className="kh-fx"><Seg label="Trạng thái" value={tt} onChange={setTt} options={[['', 'Tất cả'], ...Object.entries(TT).map(([k, x]) => [k, x[0]])]} /><Search value={q} onChange={setQ} placeholder="Tìm khách, mã đơn" /><Pick all="Mọi hình thức" value={ht} onChange={setHt} options={Object.entries(HT).map(([k, x]) => [k, x[0]])} /><TimeFilter t={t} compare searching={!!s || mo} /></div>
    <DataTable columns={cot} rows={l} perPage={50} empty="Không có khoản thu nào." actions={r => r.verify_status === 'lech' && <Btn s p onClick={() => setSua(r)}>Sửa</Btn>} />
    {sua && <SuaThuModal payment={sua} onClose={() => setSua(null)} onDone={() => { setSua(null); tai() }} />}
  </Body>
}
