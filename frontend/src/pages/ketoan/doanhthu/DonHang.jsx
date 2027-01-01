/* Mọi đơn của phòng khám. Bộ lọc "Kiểm tra đơn" lôi ra đơn cần xem lại, không kết luận là sai. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { submitContract } from '../../../api/contracts'
import { getAllContracts } from '../../../api/ketoan'
import { getBankTxns, getPendingPayments } from '../../../api/payments'
import TimeFilter, { OutsideNote } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Failed, Kpis, Loading, Menu, Pick, Search, Tag, showErr } from '../../../components/khung'
import OrderDrawer from '../../../components/orders/OrderDrawer'
import OrderNo from '../../../components/orders/OrderNo'
import { orderStatus } from '../../../components/orders/orderStatus'
import { useCan, useSetting } from '../../../store/configStore'
import { Bang, CoSoPick, co, cotKhach, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'
import ThuNoKTModal from '../modals/ThuNoKTModal'

const TT = [['draft', 'Nháp'], ['pending_kt', 'Chờ duyệt'], ['approved', 'Đã duyệt'], ['rejected', 'Bị trả lại'], ['cancelled', 'Đã huỷ']], MO = ['draft', 'pending_kt'], TONE = { draft: '', pending_kt: 'wa', rejected: 'rd', cancelled: '' }
const giamPt = c => { const g = Number(c.discount_amount) || 0, t = g + Number(c.final_amount); return t ? g / t * 100 : 0 }
const nguoi = c => c.nguoi_ban_name || c.created_by_name

export default function DonHang({ clinics }) {
  const can = useCan(), xemTong = can('reports.revenue') /* Thu ngân thấy từng đơn, không thấy tổng doanh số */, giam = useSetting('pay.discount_flag', 30), t = useTimeRange('kt-don', { def: 'mo' }), [q, setQ] = useState(''), [st, setSt] = useState(''), [ban, setBan] = useState(''), [cs, setCs] = useState(null), [kt, setKt] = useState(''), [xem, setXem] = useState(null), [thu, setThu] = useState(null)
  const tim = !!q.trim(), [d, tai, hong] = useTai(async () => { const l = await Promise.all(tim || t.all ? [getAllContracts()] : [getAllContracts(t.params), ...MO.map(approval_status => getAllContracts({ approval_status }))]); return [...new Map(l.flat().map(c => [c.id, c])).values()] }, JSON.stringify([tim, t.params]))
  const soKe = can('cashbook.manage'), xacNhan = can('payments.verify')
  const [lech] = useTai(async () => { if (kt !== 'lech') return null; const [a, b] = await Promise.all([xacNhan ? getPendingPayments().then(mang) : [], soKe ? getBankTxns().then(mang) : []]); return new Set([...a.filter(p => p.verify_status === 'lech').map(p => p.contract), ...b.filter(x => ['du', 'lech'].includes(x.group)).map(x => x.contract_id)]) }, kt)
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const KT = { giam: [`Giảm quá ${giam}%`, c => giamPt(c) > giam], lech: ['Tiền về lệch hoặc dư', c => !!lech?.has(c.id)], nhieu: ['Thu bằng nhiều hình thức', c => (c.httt_thuc_te || '').includes('+')], hd: ['Đã trả đủ, chưa có hoá đơn', c => c.approval_status === 'approved' && Number(c.con_no) <= 0 && !c.invoice_no], tm: ['Thu toàn tiền mặt, có giảm giá', c => (c.httt_thuc_te || '') === 'Tiền mặt' && Number(c.discount_amount) > 0] }
  const goc = d.filter(c => (!cs || c.clinic === cs) && (!ban || nguoi(c) === ban) && co(q, c.contract_no, c.customer_name, c.customer_phone)), trong = tim ? goc : goc.filter(c => t.has(c.created_at)), cua = k => (MO.includes(k) ? goc : trong).filter(c => c.approval_status === k)
  const rows = (st ? cua(st) : trong).filter(c => !kt || KT[kt][1](c)), ngoai = goc.filter(c => MO.includes(c.approval_status)).length - trong.filter(c => MO.includes(c.approval_status)).length
  const the = (k, label, tone) => ({ label, value: cua(k).length, sub: xemTong ? vnd(tong(cua(k), 'final_amount')) : undefined, tone: cua(k).length ? tone : '', onClick: () => setSt(st === k ? '' : k) })
  const gui = c => submitContract(c.id).then(() => { toast.success('Đã gửi duyệt'); tai() }).catch(showErr)
  const cot = [{ key: 'ma', label: 'Mã đơn', lock: true, sort: c => c.contract_no, render: c => <OrderNo id={c.id} no={c.contract_no} onChanged={tai} /> }, { key: 'ngay', label: 'Ngày', sort: c => c.created_at, x: c => ngayVN(c.created_at), render: c => ngayVN(c.created_at) }, cotKhach(),
    { key: 'dv', label: 'Dịch vụ, hàng', min: 180, x: c => c.item_names, render: c => c.item_names || '—' }, tien('tong', 'Tổng', c => c.final_amount, { render: c => <>{vnd(c.final_amount)}{giamPt(c) >= 1 && <div className={`kh-sm ${giamPt(c) > giam ? 'kh-bad' : 'kh-mu'}`}>đã giảm {Math.round(giamPt(c))}%</div>}</> }), tien('giam', 'Giảm', c => c.discount_amount, { hide: true, render: c => (Number(c.discount_amount) ? <span className={giamPt(c) > giam ? 'kh-bad' : ''}>{vnd(c.discount_amount)}</span> : '—') }), tien('thu', 'Đã thu', c => c.thuc_thu), tien('no', 'Còn nợ', c => c.con_no, { render: c => (Number(c.con_no) > 0 ? <span className="kh-bad">{vnd(c.con_no)}</span> : '0đ') }),
    { key: 'ht', label: 'Hình thức', hide: true, x: c => c.httt_thuc_te, render: c => c.httt_thuc_te || '—' }, { key: 'cs', label: 'Cơ sở', hide: true, sort: c => c.clinic_name, render: c => c.clinic_name || '—' }, { key: 'hen', label: 'Hẹn trả', hide: true, sort: c => c.due_date, render: c => ngayVN(c.due_date) }, { key: 'hd', label: 'Hoá đơn', hide: true, x: c => c.invoice_no, render: c => c.invoice_no || '—' },
    { key: 'ban', label: 'Người bán', sort: nguoi, render: c => nguoi(c) || '—' }, { key: 'st', label: 'Trạng thái', sort: c => c.approval_status_display, render: c => { const s = orderStatus(c); return <Tag plain tone={c.approval_status === 'approved' ? (Number(c.con_no) > 0 ? 'wa' : 'ok') : TONE[c.approval_status]} title={c.reject_reason || undefined}>{s.label}</Tag> } }]
  return <Body>
    <Kpis items={[{ label: 'Đơn trong kỳ', value: trong.length, sub: xemTong ? vnd(tong(trong, 'final_amount')) : undefined, onClick: () => setSt('') }, the('pending_kt', 'Chờ duyệt', 'wa'), the('draft', 'Nháp chưa gửi', ''), the('rejected', 'Bị trả lại', 'rd'), the('approved', 'Đã duyệt', 'ok')]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm mã đơn, tên, SĐT" /><TimeFilter t={t} searching={tim} /><Pick all="Mọi trạng thái" value={st} onChange={setSt} options={TT} /><Pick all="Mọi người bán" value={ban} onChange={setBan} options={[...new Set(d.map(nguoi).filter(Boolean))].sort().map(x => [x, x])} /><CoSoPick list={clinics} value={cs} onChange={setCs} /><Pick all="Kiểm tra đơn" value={kt} onChange={setKt} options={Object.entries(KT).filter(([k]) => k !== 'lech' || soKe || xacNhan).map(([k, [l]]) => [k, l])} /></div>
    {kt && <div className="kh-note wa">{KT[kt][0]}: {rows.length} đơn cần xem lại, chưa kết luận là sai.</div>}
    {!tim && !st && <OutsideNote n={ngoai} what="đơn nháp, chờ duyệt" onShow={t.showAll} />}
    <Bang ten="don-hang" sort="ngay:desc" columns={cot} rows={rows} empty="Không có đơn nào khớp." actions={c => <Menu label={`Thao tác đơn ${c.contract_no}`} items={[['Xem đơn, huỷ, hoàn tiền', () => setXem(c.id)], can('payments.create') && c.approval_status === 'approved' && Number(c.con_no) > 0 && ['Thu tiền', () => setThu({ ...c, remaining: c.con_no })], can('contracts.create') && c.approval_status === 'draft' && ['Gửi duyệt', () => gui(c)]]} />} />
    {xem && <OrderDrawer id={xem} onClose={() => setXem(null)} onChanged={tai} />}
    {thu && <ThuNoKTModal contract={thu} onClose={() => setThu(null)} onDone={() => { setThu(null); tai() }} />}
  </Body>
}
