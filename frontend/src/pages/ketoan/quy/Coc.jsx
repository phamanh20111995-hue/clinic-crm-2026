/* Tiền khách trả trước: phiếu cọc đang giữ, và phần tiền buổi khách đã trả mà chưa làm. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { applyDeposit, deleteDeposit, getDepositContracts, getDeposits, settleDeposit } from '../../../api/deposits'
import { getUnearned } from '../../../api/payments'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Failed, HeadActions, Kpis, Loading, Menu, Modal, Search, Seg, Tag, showErr } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { DepositRefundDialog } from '../../../components/orders/RefundDialog'
import { useCan } from '../../../store/configStore'
import ChotHDModal from '../../sale/modals/ChotHDModal'
import { Bang, CoSoPick, LyDo, cachNgay, co, cotKhach, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'

const TT = { giu: ['Đang giữ', 'bl'], da_dung: ['Đã trừ vào đơn', 'ok'], hoan: ['Đã hoàn', ''], mat: ['Khách bỏ cọc', ''] }, XN = { cho_xac_nhan: ['Chờ xác nhận', 'wa'], lech: ['Lệch, chờ sửa', 'rd'] }
const HT = d => (d.method === 'combined' ? `Tiền mặt ${vnd(d.cash_amount)}, chuyển khoản ${vnd(d.transfer_amount)}` : d.method === 'cash' ? 'Tiền mặt' : 'Chuyển khoản')
export default function Coc({ clinics, onDoi }) {
  const can = useCan(), quan = can('deposits.confirm'), t = useTimeRange('kt-coc', { def: 'all' }), [st, setSt] = useState('giu'), [q, setQ] = useState(''), [cs, setCs] = useState(null), [hop, setHop] = useState(null)
  const [d, tai0, hong] = useTai(() => getDeposits(t.params).then(mang), JSON.stringify(t.params)), [buoi] = useTai(() => getUnearned().then(r => r.data).catch(() => null)), tai = () => { tai0(); onDoi?.() }
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const goc = d.filter(x => (!cs || x.clinic_id === cs) && co(q, x.code, x.customer_name, x.customer_phone, x.reason)), giu = goc.filter(x => x.status === 'giu'), cho = giu.filter(x => x.verify_status !== 'da_xac_nhan'), chac = giu.filter(x => x.verify_status === 'da_xac_nhan'), lau = chac.filter(x => x.received_at && cachNgay(x.received_at) < -30), rows = st === 'giu' ? giu : st === 'cho' ? cho : st ? goc.filter(x => x.status === st) : goc
  const cot = [{ key: 'ma', label: 'Mã cọc', lock: true, sort: x => x.code, render: x => <b>{x.code}</b> }, cotKhach(), { key: 'ly', label: 'Giữ chỗ', min: 150, x: x => x.reason, render: x => x.reason || '—' }, tien('tien', 'Số tiền', x => x.amount), { key: 'ht', label: 'Hình thức', x: HT, render: HT }, { key: 'ngay', label: 'Ngày nhận', sort: x => x.received_at, x: x => ngayVN(x.received_at), render: x => <>{ngayVN(x.received_at)}{x.status === 'giu' && x.received_at && cachNgay(x.received_at) < -30 && <div className="kh-sm kh-warn">Giữ {-cachNgay(x.received_at)} ngày</div>}</> }, { key: 'nn', label: 'Người nhận', sort: x => x.nguoi_nhan_name || x.received_by_name, render: x => x.nguoi_nhan_name || x.received_by_name }, { key: 'phieu', label: 'Số phiếu', hide: true, x: x => x.so_phieu, render: x => x.so_phieu || '—' },
    { key: 'st', label: 'Trạng thái', x: x => (x.status === 'giu' && XN[x.verify_status] ? XN[x.verify_status][0] : TT[x.status]?.[0]), render: x => { const [l, o] = x.status === 'giu' && XN[x.verify_status] ? XN[x.verify_status] : TT[x.status] ?? [x.status, '']; return <><Tag plain tone={o}>{l}</Tag>{x.waiting_refund && <div className="kh-sm kh-warn">Đang chờ hoàn, {x.waiting_refund}</div>}{x.verify_status === 'lech' && x.verify_note && <div className="kh-sm kh-bad">{x.verify_note}</div>}</> } }, { key: 'kq', label: 'Kết quả', x: x => x.applied_contract_no || x.settle_note, render: x => (x.applied_contract_id ? <OrderNo id={x.applied_contract_id} no={x.applied_contract_no} onChanged={tai} /> : x.settle_note || '—') }]
  const nut = x => { const ok = x.verify_status === 'da_xac_nhan' && !x.waiting_refund; if (x.status !== 'giu') return null; const viec = [ok && can('refunds.create') && ['Trả lại khách, lập phiếu hoàn', () => setHop({ hoan: x })], ok && quan && ['Khách bỏ cọc', () => setHop({ mat: x })], x.verify_status !== 'da_xac_nhan' && ['Xoá phiếu ghi nhầm', () => setHop({ xoa: x })]].filter(Boolean); return <span className="kh-fx" style={{ flexWrap: 'nowrap', justifyContent: 'flex-end' }}>{ok && quan && <Btn s p onClick={() => setHop({ tru: x })}>Trừ vào đơn</Btn>}{viec.length > 0 && <Menu label={`Thao tác ${x.code}`} items={viec} />}</span> }
  return <Body>{can('deposits.create') && <HeadActions><Btn p onClick={() => setHop('moi')}>+ Nhận cọc</Btn></HeadActions>}
    <Kpis items={[{ label: 'Cọc đang giữ', value: vnd(tong(chac, 'amount')), sub: `${chac.length} phiếu`, tone: chac.length ? 'bl' : '', onClick: () => setSt('giu') }, { label: 'Chờ xác nhận', value: vnd(tong(cho, 'amount')), sub: `${cho.length} phiếu`, tone: cho.length ? 'wa' : '', onClick: () => setSt('cho') }, { label: 'Giữ quá 30 ngày', value: lau.length, sub: vnd(tong(lau, 'amount')), tone: lau.length ? 'rd' : '' }, ...(buoi ? [{ label: 'Buổi khách đã trả, chưa làm', value: vnd(buoi.value), sub: `${buoi.sessions} buổi của ${buoi.customers} khách`, tone: 'vi' }] : [])]} />
    <div className="kh-fx"><Seg label="Trạng thái" value={st} onChange={setSt} options={[['giu', 'Đang giữ'], ['cho', 'Chờ xác nhận'], ['da_dung', 'Đã trừ vào đơn'], ['hoan', 'Đã hoàn'], ['mat', 'Bỏ cọc'], ['', 'Tất cả']]} /><Search value={q} onChange={setQ} placeholder="Tìm mã cọc, tên, SĐT" /><TimeFilter t={t} /><CoSoPick list={clinics} value={cs} onChange={setCs} /></div>
    <Bang ten="tien-khach-tra-truoc" sort="ngay:desc" columns={cot} rows={rows} empty="Không có phiếu cọc nào khớp." actions={nut} />
    {hop === 'moi' && <ChotHDModal defaultMode="coc" onClose={() => setHop(null)} onDone={() => { setHop(null); tai() }} />}
    {hop?.tru && <Tru x={hop.tru} onClose={() => setHop(null)} onDone={tai} />}
    {hop?.hoan && <DepositRefundDialog deposit={hop.hoan} onClose={() => setHop(null)} onDone={tai} />}
    {hop?.mat && <LyDo title={`Khách bỏ cọc ${hop.mat.code}`} submitText="Ghi khách bỏ cọc" danger note={`${hop.mat.customer_name} không lấy lại ${vnd(hop.mat.amount)}. Phòng khám giữ khoản này, không tính vào doanh thu dịch vụ.`} onClose={() => setHop(null)} onSubmit={async note => { await settleDeposit(hop.mat.id, { action: 'mat', note }); toast.success('Đã ghi khách bỏ cọc'); tai() }} />}
    {hop?.xoa && <LyDo title={`Xoá phiếu cọc ${hop.xoa.code}`} submitText="Xoá phiếu" danger note={`${hop.xoa.customer_name}, ${vnd(hop.xoa.amount)}. Chỉ xoá phiếu ghi nhầm, khách chưa đưa tiền.`} onClose={() => setHop(null)} onSubmit={async reason => { await deleteDeposit(hop.xoa.id, { reason }); toast.success('Đã xoá phiếu'); tai() }} />}
  </Body>
}
function Tru({ x, onClose, onDone }) {
  const [l, , hong] = useTai(() => getDepositContracts(x.customer_id).then(mang), x.customer_id), [ban, setBan] = useState(0), tru = async c => { setBan(c.id); try { await applyDeposit(x.id, { contract_id: c.id }); toast.success(`Đã trừ cọc vào ${c.contract_no}`); onDone(); onClose() } catch (e) { showErr(e); setBan(0) } }
  return <Modal title={`Trừ cọc ${vnd(x.amount)} vào đơn`} onClose={onClose}><div className="kh-mu">{x.customer_name}, chọn đơn để trừ.</div>{hong ? <div className="kh-err">Không tải được đơn của khách.</div> : !l ? <Loading /> : !l.length ? <div className="kh-note">Khách chưa có đơn đã duyệt nào. Tạo đơn, duyệt xong rồi quay lại trừ cọc.</div> : l.map(c => <div key={c.id} className="kh-fx"><b>{c.contract_no}</b><span className="kh-mu">tổng {vnd(c.final_amount)}, còn nợ <b className={c.con_no > 0 ? 'kh-bad' : ''}>{vnd(c.con_no)}</b></span><span className="kh-r"><Btn s p disabled={!!ban} onClick={() => tru(c)}>Trừ vào đơn này</Btn></span></div>)}</Modal>
}
