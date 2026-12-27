import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { applyDeposit, settleDeposit, deleteDeposit, getDepositContracts } from '../../api/deposits'
import { useCan } from '../../store/configStore'
import useAuthStore from '../../store/authStore'
import OrderDialog from './OrderDialog'
import { DepositRefundDialog } from './RefundDialog'
import { money } from './orderStatus'

/** Nút xử lý một phiếu cọc đang giữ: trừ vào đơn, hoàn, mất, xoá. */
export default function DepositActions({ d, onChanged }) {
  const can = useCan()
  const me = useAuthStore(s => s.user?.id)
  const [ask, setAsk] = useState('')
  if (d.status !== 'giu') return null
  if (d.waiting_refund) return <span className="od-mut">Đang chờ hoàn, phiếu {d.waiting_refund}</span>
  const sure = d.verify_status === 'da_xac_nhan'
  const canDelete = sure ? can('payments.void') : d.received_by_id === me || can('deposits.manage')
  const close = () => setAsk(''), done = text => { toast.success(text); onChanged() }
  return <>
    <span style={{ display: 'inline-flex', gap: 6, flexWrap: 'wrap' }}>
      {sure && can('deposits.confirm') && <button className="od-x s" onClick={() => setAsk('apply')}>Trừ vào đơn</button>}
      {sure && can('refunds.create') && <button className="od-x s" onClick={() => setAsk('refund')}>Hoàn cọc</button>}
      {sure && can('deposits.confirm') && <button className="od-x s" onClick={() => setAsk('mat')}>Khách mất cọc</button>}
      {canDelete && <button className="od-x s" onClick={() => setAsk('del')}>Xoá phiếu</button>}
    </span>
    {ask === 'apply' && <ApplyDialog d={d} onClose={close} done={done} />}
    {ask === 'refund' && <DepositRefundDialog deposit={d} onClose={close} onDone={onChanged} />}
    {ask === 'mat' && <OrderDialog title={`Khách mất cọc ${d.code}`} submitText="Ghi mất cọc" danger onClose={close}
      onSubmit={note => settleDeposit(d.id, { action: 'mat', note }).then(() => done('Đã ghi mất cọc'))}>
      <div className="od-what">Phòng khám giữ luôn {money(d.amount)}, ghi là thu nhập khác, không phải doanh thu. Không đổi lại được.</div></OrderDialog>}
    {ask === 'del' && <OrderDialog title={`Xoá phiếu cọc ${d.code}`} submitText="Xoá phiếu" danger onClose={close}
      onSubmit={reason => deleteDeposit(d.id, { reason }).then(() => done('Đã xoá phiếu cọc'))}>
      <div className="od-what">Chỉ dùng khi ghi nhầm. {money(d.amount)} không còn tính trong sổ quỹ. Khách nhận lại tiền thật thì dùng Hoàn cọc.</div></OrderDialog>}
  </>
}

function ApplyDialog({ d, onClose, done }) {
  const [orders, setOrders] = useState(null)
  const [pick, setPick] = useState(0)
  useEffect(() => { getDepositContracts(d.customer_id).then(r => { setOrders(r.data); setPick(r.data[0]?.id ?? 0) }).catch(() => setOrders(false)) }, [d.customer_id])
  const o = orders && orders.find(x => x.id === pick)
  return (
    <OrderDialog title={`Trừ cọc ${d.code} vào đơn`} submitText="Trừ vào đơn" needReason={false} ready={!!o} onClose={onClose}
      onSubmit={() => applyDeposit(d.id, { contract_id: pick }).then(() => done('Đã trừ cọc vào đơn'))}>
      {orders === null ? <div className="od-mut">Đang tải…</div> : orders === false ? <div>Không tải được danh sách đơn. Đóng rồi mở lại.</div>
        : !orders.length ? <div>Khách chưa có đơn nào đã duyệt.</div> : <>
          <label className="od-f"><span>Đơn</span><select value={pick} onChange={e => setPick(Number(e.target.value))}>{orders.map(x => <option key={x.id} value={x.id}>{x.contract_no}, còn nợ {money(Math.max(0, x.con_no))}</option>)}</select></label>
          {o && <div className="od-mut">{o.con_no >= d.amount ? `Trừ xong khách còn nợ ${money(o.con_no - d.amount)}.` : `Cọc nhiều hơn số nợ ${money(d.amount - Math.max(0, o.con_no))}. Phần dư nằm trong đơn, trả lại bằng nút Hoàn tiền của đơn.`}</div>}
        </>}
    </OrderDialog>)
}
