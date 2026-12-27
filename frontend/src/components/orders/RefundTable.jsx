import { useState } from 'react'
import toast from 'react-hot-toast'
import { actRefund } from '../../api/contracts'
import OrderDialog, { errOf } from './OrderDialog'
import OrderNo from './OrderNo'
import { METHODS } from './RefundDialog'
import ApprovalSteps from '../common/ApprovalSteps'
import { day, money } from './orderStatus'

const LOOK = { pending: ['#fef9c3', '#854d0e'], approved: ['#dbeafe', '#1e40af'], paid: ['#dcfce7', '#15803d'], rejected: ['#fef2f2', '#b91c1c'], withdrawn: ['#f3f4f6', '#4b5563'] }
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }

/** Bảng phiếu hoàn: duyệt, từ chối, rút, ghi đã chi ngay tại dòng. inOrder: đang xem trong khung của chính đơn đó. */
export default function RefundTable({ rows, onChanged, inOrder }) {
  const [ask, setAsk] = useState(null)      // {what, r}
  const [busy, setBusy] = useState(0)
  const close = () => setAsk(null)
  const done = text => { toast.success(text); onChanged() }
  const withdraw = r => { setBusy(r.id); actRefund(r.id, 'withdraw').then(() => done('Đã rút phiếu')).catch(e => toast.error(errOf(e))).finally(() => setBusy(0)) }
  return <>
    <div className="od-tw"><table>
      <thead><tr><th>Mã</th>{!inOrder && <><th>Khách</th><th>Đơn, cọc</th></>}<th>Trả lại</th><th className="n">Tiền hoàn</th><th>Hình thức</th><th>Lý do</th><th>Người gửi</th><th>Các bước duyệt</th><th>Trạng thái</th><th /></tr></thead>
      <tbody>{rows.map(r => {
        const [bg, color] = LOOK[r.status]
        return <tr key={r.id}>
          <td className="nw"><b>{r.code}</b><div className="od-mut">{day(r.created_at)}</div></td>
          {!inOrder && <><td>{r.customer_name}</td><td className="nw">{r.contract_id ? <OrderNo id={r.contract_id} no={r.contract_no} onChanged={onChanged} /> : <>Cọc {r.contract_no}</>}</td></>}
          <td>{r.kind === 'deposit' ? 'Tiền cọc' : r.items.length ? r.items.map(i => <div key={i.course}>{i.k} buổi {i.name}</div>) : 'Tiền của đơn đã huỷ'}</td>
          <td className="n"><b>{money(r.amount)}</b>{r.fee > 0 && <div className="od-mut">Giữ lại {money(r.fee)}</div>}</td>
          <td>{r.method_display}{r.payee && <div className="od-mut">{r.payee}</div>}</td>
          <td>{r.reason}{r.close_note && <div className="od-mut">{r.close_note}</div>}</td><td>{r.user_name}</td><td><ApprovalSteps steps={r.steps} fallback="Không cần duyệt" /></td>
          <td><span className="od-tag" style={{ background: bg, color }}>{r.status_display}</span>{r.paid_at && <div className="od-mut">{r.paid_by_name}, {day(r.paid_at)}</div>}{r.pay_block && <div className="od-mut">{r.pay_block}</div>}</td>
          <td className="nw">
            {r.can_approve && <><button className="od-x s" onClick={() => setAsk({ what: 'approve', r })}>Duyệt</button> <button className="od-x s" onClick={() => setAsk({ what: 'reject', r })}>Từ chối</button> </>}
            {r.can_pay && <><button className="od-x s" onClick={() => setAsk({ what: 'pay', r })}>Ghi đã chi</button> <button className="od-x s" onClick={() => setAsk({ what: 'reject', r })}>Trả lại phiếu</button> </>}
            {r.can_withdraw && <button className="od-x s" disabled={busy === r.id} onClick={() => withdraw(r)}>Rút lại</button>}
          </td>
        </tr>
      })}</tbody>
    </table></div>
    {ask?.what === 'reject' && <OrderDialog title={`Từ chối ${ask.r.code}`} submitText="Từ chối" danger onClose={close}
      onSubmit={reason => actRefund(ask.r.id, 'reject', { reason }).then(() => done('Đã từ chối'))}>
      <div>{ask.r.customer_name}, {money(ask.r.amount)}. Buổi đang khoá được mở lại, muốn hoàn thì lập phiếu mới.</div></OrderDialog>}
    {ask?.what === 'approve' && <ApproveDialog r={ask.r} onClose={close} done={done} />}
    {ask?.what === 'pay' && <PayDialog r={ask.r} onClose={close} done={done} />}
  </>
}

function ApproveDialog({ r, onClose, done }) {
  const [amount, setAmount] = useState(String(r.amount))
  const n = Number(amount), lower = n < r.amount, ok = amount !== '' && Number.isInteger(n) && n >= 0 && n <= r.amount
  return (
    <OrderDialog title={`Duyệt ${r.code}`} submitText="Duyệt" needReason={lower} reasonLabel="Lý do giảm" ready={ok} onClose={onClose}
      onSubmit={reason => actRefund(r.id, 'approve', lower ? { amount: n, reason } : {}).then(x => done(x.data.status === 'approved' ? 'Đã duyệt, chờ kế toán chi' : `Đã duyệt, chờ ${x.data.waiting}`))}>
      <div>{r.customer_name}: {r.reason}</div>
      {r.can_lower ? <label className="od-f"><span>Số tiền hoàn</span><input type="number" min={0} max={r.amount} step={1} value={amount} onChange={e => setAmount(e.target.value)} /></label>
        : <div>Số tiền hoàn: <b>{money(r.amount)}</b></div>}
      {r.can_lower && <div className="od-mut">{ok || amount === '' ? 'Chỉ giảm được, không tăng. Phần giảm phòng khám giữ lại.' : `Nhập từ 0 đến ${money(r.amount)}.`}</div>}
    </OrderDialog>)
}

function PayDialog({ r, onClose, done }) {
  const [method, setMethod] = useState(r.method)
  const [at, setAt] = useState(today)
  return (
    <OrderDialog title={`Ghi đã chi ${r.code}`} submitText="Ghi đã chi" needReason={false} ready={!!at && at <= today()} onClose={onClose}
      onSubmit={() => actRefund(r.id, 'pay', { method, paid_at: at }).then(() => done('Đã ghi chi tiền hoàn'))}>
      <div>Đã trả <b>{money(r.amount)}</b> cho {r.customer_name}{r.payee && `, ${r.payee}`}.</div>
      <label className="od-f"><span>Trả bằng</span><select value={method} onChange={e => setMethod(e.target.value)}>{METHODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
      <label className="od-f"><span>Ngày chi</span><input type="date" max={today()} value={at} onChange={e => setAt(e.target.value)} /></label>
      <div className="od-what">Ghi xong không sửa lại được:<ul>
        {r.items.map(i => <li key={i.course}>Thu hồi {i.k} buổi {i.name}.</li>)}
        {r.kind === 'deposit' && <li>Phiếu cọc chuyển sang Đã hoàn.</li>}
        {r.value > 0 && <li>Giá trị đơn bớt {money(r.value)}.</li>}
        {method === 'cash' && r.amount > 0 && <li>Sổ quỹ tiền mặt ghi ra {money(r.amount)}.</li>}
      </ul></div>
    </OrderDialog>)
}
