import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { quoteRefund, createRefund } from '../../api/contracts'
import OrderDialog, { errOf } from './OrderDialog'
import { money } from './orderStatus'

export const METHODS = [['transfer', 'Chuyển khoản'], ['cash', 'Tiền mặt']]
const sent = r => toast.success(r.data.status === 'approved' ? 'Đã lập phiếu hoàn, chờ chi' : `Đã gửi phiếu hoàn, chờ ${r.data.waiting} duyệt`)

export function PayWay({ method, setMethod, payee, setPayee }) {
  return <>
    <label className="od-f"><span>Trả khách bằng</span><select value={method} onChange={e => setMethod(e.target.value)}>{METHODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
    {method === 'transfer' && <label className="od-f"><span>Tài khoản nhận của khách</span><input value={payee} maxLength={200} placeholder="Ngân hàng, số tài khoản, tên" onChange={e => setPayee(e.target.value)} /></label>}
  </>
}

/** Lập phiếu hoàn cho một đơn: chọn số buổi trả lại, máy chủ tính tiền. */
export default function RefundDialog({ order, reason0, onClose, onDone }) {
  const cancelled = order.approval_status === 'cancelled'
  const lines = cancelled ? [] : order.lines.filter(l => l.left > 0)
  const [ks, setKs] = useState(() => Object.fromEntries(lines.map(l => [l.id, String(l.left)])))
  const [method, setMethod] = useState(order.refund.method)
  const [payee, setPayee] = useState('')
  const [q, setQ] = useState(null)
  const [err, setErr] = useState('')
  const bad = lines.find(l => !/^\d+$/.test(ks[l.id]) || Number(ks[l.id]) > l.left)
  const body = JSON.stringify(Object.fromEntries(lines.map(l => [l.id, Number(ks[l.id])])))
  useEffect(() => {
    setQ(null); setErr('')
    if (bad) return
    let live = true
    const t = setTimeout(() => quoteRefund(order.id, { lines: JSON.parse(body) }).then(r => live && setQ(r.data)).catch(e => live && setErr(errOf(e, 'Không tính được tiền hoàn.'))), 250)
    return () => { live = false; clearTimeout(t) }
  }, [order.id, body, bad])

  const nothing = q && q.amount <= 0 && q.value <= 0
  return (
    <OrderDialog title={`Hoàn tiền đơn ${order.contract_no}`} submitText="Gửi duyệt" reasonLabel="Lý do hoàn" reason0={reason0} ready={!!q && !nothing} onClose={onClose}
      onSubmit={reason => createRefund({ contract: order.id, lines: JSON.parse(body), method, payee: method === 'transfer' ? payee : '', reason }).then(r => { sent(r); onDone(r) })}>
      {lines.length > 0 && <div className="od-tw"><table>
        <thead><tr><th>Khách trả lại</th><th className="n">Còn</th><th className="n">Trả lại</th></tr></thead>
        <tbody>{lines.map(l => <tr key={l.id}><td>{l.name}</td><td className="n">{l.left}</td>
          <td className="n od-f"><input type="number" min={0} max={l.left} step={1} aria-label={`Số buổi ${l.name} trả lại`} value={ks[l.id]} onChange={e => setKs(v => ({ ...v, [l.id]: e.target.value }))} /></td></tr>)}</tbody>
      </table></div>}
      {bad ? <div className="od-note" style={{ margin: 0 }}>{bad.name} trả lại từ 0 đến {bad.left} buổi.</div>
        : err ? <div className="od-note" style={{ margin: 0 }}>{err}</div>
          : !q ? <div className="od-mut">Đang tính…</div> : <div className="od-card" style={{ margin: 0 }}><RefundMath q={q} /></div>}
      {q && q.amount <= 0 && q.value > 0 && <div className="od-what">Khách đang nợ nên phần trả lại chỉ bớt vào nợ, không phải trả tiền.</div>}
      {q?.amount > 0 && <PayWay {...{ method, setMethod, payee, setPayee }} />}
      <div className="od-mut">Buổi trả lại bị khoá từ lúc gửi. Số buổi, công nợ và sổ quỹ chỉ đổi khi kế toán ghi đã chi.</div>
    </OrderDialog>)
}

export function RefundMath({ q }) {
  const rows = [['Khách đã trả', q.have], [q.mode === 'list' ? 'Giá trị khách giữ lại (theo giá trước giảm)' : 'Giá trị khách giữ lại', -q.keep]]
  if (q.fee) rows.push([q.fee_pct ? `Phí hoàn ${q.fee_pct}%` : 'Phòng khám giữ lại', -q.fee])
  return <div className="od-kv">
    {rows.map(([l, v]) => <Line key={l} l={l} v={v < 0 ? `− ${money(-v)}` : money(v)} />)}
    <span className="t">Trả khách</span><b className="t">{money(q.amount)}</b>
    {q.debt > 0 && <><span className="od-mut">Khách còn nợ sau đó</span><b className="od-mut">{money(q.debt)}</b></>}
  </div>
}
const Line = ({ l, v }) => <><span>{l}</span><b>{v}</b></>

/** Lập phiếu hoàn cho một phiếu cọc đang giữ. */
export function DepositRefundDialog({ deposit, onClose, onDone }) {
  const [method, setMethod] = useState(deposit.method === 'cash' ? 'cash' : 'transfer')
  const [payee, setPayee] = useState('')
  return (
    <OrderDialog title={`Hoàn cọc ${deposit.code}`} submitText="Gửi duyệt" reasonLabel="Lý do hoàn" onClose={onClose}
      onSubmit={reason => createRefund({ deposit: deposit.id, method, payee: method === 'transfer' ? payee : '', reason }).then(r => { sent(r); onDone() })}>
      <div>Trả lại khách toàn bộ <b>{money(deposit.amount)}</b>. Duyệt xong kế toán mới chi.</div>
      <PayWay {...{ method, setMethod, payee, setPayee }} />
    </OrderDialog>)
}
