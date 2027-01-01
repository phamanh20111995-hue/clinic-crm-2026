/* Phiếu hoàn tiền: duyệt, chi trả khách. Bảng dùng chung với khung đơn. */
import { useState } from 'react'
import { getRefunds } from '../../../api/contracts'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Empty, Failed, Kpis, Loading, Search, Seg } from '../../../components/khung'
import RefundTable from '../../../components/orders/RefundTable'
import { toExcel } from '../../../utils/toExcel'
import { CoSoPick, co, mang, ngayVN, tong, useTai, vnd } from '../chung'

const TT = [['toi', 'Việc của bạn'], ['pending', 'Chờ duyệt'], ['approved', 'Chờ chi'], ['paid', 'Đã hoàn'], ['dong', 'Từ chối, đã rút'], ['', 'Tất cả']], MO = ['toi', 'pending', 'approved']
const khop = { toi: r => r.can_approve || r.can_pay, pending: r => r.status === 'pending', approved: r => r.status === 'approved', paid: r => r.status === 'paid', dong: r => ['rejected', 'withdrawn'].includes(r.status), '': () => true }
export default function Hoan({ clinics, onDoi }) {
  const t = useTimeRange('hoantien', { def: 'mo' }), [chon, setChon] = useState(null), [q, setQ] = useState(''), [cs, setCs] = useState(null), [d, tai0, hong] = useTai(() => getRefunds(t.params).then(mang), JSON.stringify(t.params)), tai = () => { tai0(); onDoi?.() }
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const goc = d.filter(r => (!cs || r.clinic_id === cs) && co(q, r.code, r.customer_name, r.contract_no)), st = chon ?? (goc.some(khop.toi) ? 'toi' : ''), lay = k => goc.filter(r => khop[k](r) && (MO.includes(k) || ['pending', 'approved'].includes(r.status) || t.has(r.paid_at || r.created_at))), rows = lay(st)
  const xuat = () => toExcel('hoan-tien', ['Mã', 'Ngày gửi', 'Khách', 'Đơn, cọc', 'Tiền hoàn', 'Giữ lại', 'Hình thức', 'Lý do', 'Người gửi', 'Trạng thái', 'Ngày chi'], rows.map(r => [r.code, ngayVN(r.created_at), r.customer_name, r.contract_no, r.amount, r.fee, r.method_display, r.reason, r.user_name, r.status_display, r.paid_at ? ngayVN(r.paid_at) : '']))
  const the = (k, label, tone) => ({ label, value: vnd(tong(lay(k), 'amount')), sub: `${lay(k).length} phiếu`, tone: lay(k).length ? tone : '', onClick: () => setChon(k) })
  return <Body>
    <Kpis items={[the('pending', 'Chờ duyệt', 'wa'), the('approved', 'Đã duyệt, chờ chi', 'bl'), the('paid', 'Đã hoàn trong kỳ', 'ok')]} />
    <div className="kh-fx"><Seg label="Trạng thái" value={st} onChange={setChon} options={TT.map(([k, l]) => [k, `${l} ${lay(k).length}`])} /><Search value={q} onChange={setQ} placeholder="Tìm mã, khách, đơn" /><TimeFilter t={t} /><CoSoPick list={clinics} value={cs} onChange={setCs} /><span className="kh-r"><Btn disabled={!rows.length} onClick={xuat}>Xuất Excel</Btn></span></div>
    <section className="kh-card kh-fill" style={{ overflow: 'auto' }}>{rows.length ? <RefundTable rows={rows} onChanged={tai} /> : <Empty title="Không có phiếu hoàn nào ở mục này"><span>Lập phiếu bằng nút Hoàn tiền trong đơn của khách.</span></Empty>}</section>
  </Body>
}
