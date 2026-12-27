import { useState } from 'react'
import toast from 'react-hot-toast'
import { createAdjustment, actAdjustment } from '../../api/contracts'
import OrderDialog, { errOf } from './OrderDialog'
import ApprovalSteps from '../common/ApprovalSteps'
import { day } from './orderStatus'

const LOOK = { pending: ['#fef9c3', '#854d0e'], approved: ['#dcfce7', '#15803d'], rejected: ['#fef2f2', '#b91c1c'], withdrawn: ['#f3f4f6', '#4b5563'] }
const signed = n => (n > 0 ? '+' : '−') + Math.abs(n)

/** Bảng yêu cầu điều chỉnh buổi, duyệt ngay tại dòng. */
export function AdjustmentTable({ rows, onChanged, showCustomer }) {
  const [rejecting, setRejecting] = useState(null)
  const [busy, setBusy] = useState(0)
  const act = (r, what, text) => {
    setBusy(r.id)
    actAdjustment(r.id, what).then(() => { toast.success(text); onChanged() }).catch(e => toast.error(errOf(e))).finally(() => setBusy(0))
  }
  return <>
    <div className="od-tw"><table>
      <thead><tr><th>Mã</th>{showCustomer && <th>Khách</th>}<th>Gói</th><th className="n">Thay đổi</th><th className="n">Đang còn</th><th>Lý do</th><th>Người gửi</th><th>Các bước duyệt</th><th>Trạng thái</th><th /></tr></thead>
      <tbody>{rows.map(r => {
        const [bg, color] = LOOK[r.status]
        return <tr key={r.id}>
          <td className="nw"><b>{r.code}</b><div className="od-mut">{day(r.created_at)}</div></td>{showCustomer && <td>{r.customer_name}</td>}
          <td>{r.service_name}<div className="od-mut">{r.contract_no}</div></td>
          <td className="n"><b style={{ color: r.change < 0 ? '#b91c1c' : '#15803d' }}>{signed(r.change)}</b></td><td className="n">{r.left}</td>
          <td>{r.reason}{r.close_note && <div className="od-mut">{r.close_note}</div>}</td><td>{r.user_name}</td><td><ApprovalSteps steps={r.steps} fallback="Không cần duyệt" /></td>
          <td><span className="od-tag" style={{ background: bg, color }}>{r.status_display}</span></td>
          <td className="nw">{r.can_approve && <><button className="od-x s" disabled={busy === r.id} onClick={() => act(r, 'approve', 'Đã duyệt')}>Duyệt</button> <button className="od-x s" onClick={() => setRejecting(r)}>Từ chối</button></>}
            {r.can_withdraw && <button className="od-x s" disabled={busy === r.id} onClick={() => act(r, 'withdraw', 'Đã rút yêu cầu')}>Rút lại</button>}</td>
        </tr>
      })}</tbody>
    </table></div>
    {rejecting && <OrderDialog title={`Từ chối ${rejecting.code}`} submitText="Từ chối" danger onClose={() => setRejecting(null)}
      onSubmit={reason => actAdjustment(rejecting.id, 'reject', { reason }).then(() => { toast.success('Đã từ chối'); onChanged() })}>
      <div>{rejecting.customer_name}, {rejecting.service_name}: {signed(rejecting.change)} buổi. Số buổi của khách giữ nguyên.</div></OrderDialog>}
  </>
}

/** Gửi yêu cầu cộng hoặc trừ buổi. */
export function AdjustDialog({ courses, onClose, onDone }) {
  const [course, setCourse] = useState(courses[0].id)
  const [change, setChange] = useState('')
  const n = Number(change), left = courses.find(c => c.id === course).buoi_con_lai
  const valid = change !== '' && Number.isInteger(n) && n !== 0 && Math.abs(n) <= 100 && left + n >= 0
  return (
    <OrderDialog title="Điều chỉnh buổi" submitText="Gửi duyệt" ready={valid} onClose={onClose}
      onSubmit={reason => createAdjustment({ course, change: n, reason }).then(r => { toast.success(r.data.status === 'approved' ? 'Đã điều chỉnh buổi' : `Đã gửi, chờ ${r.data.waiting} duyệt`); onDone() })}>
      <label className="od-f"><span>Gói</span><select value={course} onChange={e => setCourse(Number(e.target.value))}>{courses.map(c => <option key={c.id} value={c.id}>{c.service_name}, còn {c.buoi_con_lai} buổi</option>)}</select></label>
      <label className="od-f"><span>Số buổi cộng hoặc trừ</span><input type="number" step={1} placeholder="Ví dụ 1 hoặc -1" value={change} onChange={e => setChange(e.target.value)} /></label>
      <div className="od-mut">{valid ? `Duyệt xong khách còn ${left + n} buổi.` : change !== '' && left + n < 0 ? `Gói chỉ còn ${left} buổi.` : 'Dùng khi ghi nhầm hoặc bù buổi cho khách. Duyệt xong số buổi mới đổi.'}</div>
    </OrderDialog>)
}
