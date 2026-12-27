import { useState, useEffect, useCallback } from 'react'
import { createPortal } from 'react-dom'
import toast from 'react-hot-toast'
import { getOrder, submitContract, deleteContract, cancelOrder, voidPayment } from '../../api/contracts'
import { useCan } from '../../store/configStore'
import './order.css'
import { orderStatus, money, day } from './orderStatus'
import SessionTable from './SessionTable'
import EditOrder from './EditOrder'
import OrderDialog from './OrderDialog'
import RefundDialog from './RefundDialog'
import RefundTable from './RefundTable'

const TABS = [['tq', 'Tổng quan'], ['tien', 'Dòng tiền'], ['buoi', 'Buổi'], ['ls', 'Lịch sử']]
const VERIFY = { cho_xac_nhan: ['Chờ xác nhận', '#fef9c3', '#854d0e'], da_xac_nhan: ['Đã xác nhận', '#dcfce7', '#15803d'], lech: ['Lệch, chờ sửa', '#fef2f2', '#b91c1c'] }
const DELIVERY = { da_tra: 'đã trả lại', huy: 'không giao', da_giao: 'đã giao', cho_giao: 'chờ giao', dat_truoc: 'đặt trước' }

function how(p) {
  return [[p.cash_amount, 'Tiền mặt'], [p.transfer_amount, 'Chuyển khoản'], [p.card_amount, 'Thẻ'], [p.installment_amount, 'Trả góp']]
    .filter(([a]) => Number(a) > 0).map(([a, l], _, all) => (all.length > 1 ? `${l} ${money(a)}` : l)).join(', ')
}

/** Khung xem một đơn, mở từ mọi màn. onChanged gọi khi đơn vừa đổi, để bảng bên dưới tải lại. */
export default function OrderDrawer({ id, onClose, onChanged }) {
  const can = useCan()
  const [editing, setEditing] = useState(false)
  const [ask, setAsk] = useState(null)          // 'cancel' | phiếu thu đang định huỷ
  const [goods, setGoods] = useState(false)
  const [busy, setBusy] = useState(false)
  const [order, setOrder] = useState(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState('tq')
  const load = useCallback(() => {
    setError('')
    getOrder(id).then(r => setOrder(r.data)).catch(e => setError(e.response ? e.response.data?.detail || 'Không tải được đơn.' : 'Mất kết nối máy chủ, thử lại sau.'))
  }, [id])
  useEffect(load, [load])
  useEffect(() => {
    const esc = e => { if (e.key === 'Escape' && !editing && !ask) onClose() }
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [onClose, editing, ask])

  const changed = () => { load(); onChanged?.() }
  const run = (call, done, close) => {
    setBusy(true)
    call(id).then(() => { toast.success(done); if (close) { onChanged?.(); onClose() } else changed() })
      .catch(e => toast.error(e.response ? e.response.data?.detail || 'Không lưu được.' : 'Mất kết nối máy chủ, thử lại sau.')).finally(() => setBusy(false))
  }
  const st = order && orderStatus(order)
  const cancelled = order?.approval_status === 'cancelled', sold = order?.approval_status === 'approved'
  const mine = order && can('contracts.create'), draft = order?.approval_status === 'draft', rejected = order?.approval_status === 'rejected'
  return createPortal(
    <div className="od-ov" onMouseDown={e => e.target === e.currentTarget && onClose()} onClick={e => e.stopPropagation()}>
      <section className="od" role="dialog" aria-modal="true" aria-label="Chi tiết đơn">
        <header>
          <h2>{order?.contract_no ?? 'Đơn hàng'}</h2>
          {st && <span className="od-tag" style={{ background: st.bg, color: st.color }}>{st.label}</span>}
          {order && <span className="od-mut">{order.customer_name}</span>}
          <span className="od-act">
            {mine && draft && <button className="od-x d" disabled={busy} onClick={() => window.confirm(`Xoá đơn nháp ${order.contract_no}?`) && run(deleteContract, 'Đã xoá đơn nháp', true)}>Xoá nháp</button>}
            {mine && (draft || rejected) && <button className="od-x" disabled={busy} onClick={() => setEditing(true)}>Sửa đơn</button>}
            {mine && draft && <button className="od-x p" disabled={busy} onClick={() => run(submitContract, 'Đã gửi kế toán duyệt')}>Gửi duyệt</button>}
            {order?.refund && (sold || order.held_amount > 0) && <button className={`od-x${cancelled && !order.refund.block ? ' p' : ''}`} disabled={!!order.refund.block} title={order.refund.block || undefined} onClick={() => setAsk('refund')}>Hoàn tiền</button>}
            {order?.cancel && order.approval_status === 'approved' && <button className="od-x d" disabled={!!order.cancel.block} title={order.cancel.block || undefined} onClick={() => { setGoods(false); setAsk('cancel') }}>Huỷ đơn</button>}
            <button className="od-x" onClick={onClose}>Đóng</button>
          </span>
        </header>
        <div className="od-in">
          {error ? <div className="od-card od-em">{error} <button className="od-link" onClick={load}>Tải lại</button></div>
            : !order ? <div className="od-card od-em">Đang tải…</div> : <>
              {rejected && <div className="od-note">Đơn bị từ chối: {order.reject_reason || 'không ghi lý do'}.{mine && ' Bấm Sửa đơn, sửa xong gửi duyệt lại.'}</div>}
              {order.approval_status === 'cancelled' && <div className="od-warn">Đơn đã huỷ: {order.cancel_reason}.{order.held_amount > 0 && ` Phòng khám còn giữ ${money(order.held_amount)} của khách, cần trả lại.`}</div>}
              {order.waiting_refund && <div className="od-warn">Đang có phiếu hoàn tiền {order.waiting_refund} chưa xong. Buổi trong phiếu bị khoá, đơn tạm không thu thêm được.</div>}
              {order.approval_status === 'approved' && !order.waiting_refund && order.cancel?.block && <div className="od-mut" style={{ marginBottom: 10 }}>Chưa huỷ được: {order.cancel.block}</div>}
              <div className="od-tabs">{TABS.map(([k, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
              {tab === 'tq' && <Overview o={order} />}
              {tab === 'tien' && <><Money o={order} onVoid={setAsk} />{order.refunds.length > 0 && <div className="od-card"><RefundTable rows={order.refunds} onChanged={changed} inOrder /></div>}</>}
              {tab === 'buoi' && <div className="od-card"><SessionTable entries={order.entries} /></div>}
              {tab === 'ls' && <History rows={order.history} />}
            </>}
        </div>
      </section>
      {ask === 'refund' && <RefundDialog order={order} onClose={() => setAsk(null)} onDone={() => { changed(); setTab('tien') }} />}
      {ask === 'cancel' && (
        <OrderDialog title={`Huỷ đơn ${order.contract_no}`} submitText="Huỷ đơn" danger ready={!order.cancel.goods.length || goods} onClose={() => setAsk(null)}
          onSubmit={reason => cancelOrder(id, { reason, goods_returned: goods }).then(() => { toast.success(order.held_amount > 0 ? 'Đã huỷ đơn. Còn phải trả tiền cho khách.' : 'Đã huỷ đơn'); changed() })}>
          <div className="od-what">Chuyện sẽ xảy ra:<ul>
            {order.lines.filter(l => l.left > 0).map(l => <li key={l.id}>Thu hồi {l.left} buổi {l.name}.</li>)}
            <li>{order.held_amount > 0 ? `Đang giữ ${money(order.held_amount)} của khách. Huỷ đơn không tự trả tiền.` : 'Chưa giữ tiền của khách nên không phải trả lại.'}</li>
            <li>Đơn không tính vào doanh thu và công nợ nữa. Không mở lại được.</li>
          </ul></div>
          {order.cancel.goods.length > 0 && <label className="od-ck"><input type="checkbox" checked={goods} onChange={e => setGoods(e.target.checked)} /><span>Khách đã trả lại hàng: {order.cancel.goods.join(', ')}. Hàng nhập lại kho.</span></label>}
        </OrderDialog>)}
      {ask?.id && (
        <OrderDialog title={`Huỷ phiếu thu ${money(ask.total)}`} submitText="Huỷ phiếu" danger onClose={() => setAsk(null)}
          onSubmit={reason => voidPayment(ask.id, { reason }).then(() => { toast.success('Đã huỷ phiếu thu'); changed() })}>
          <div className="od-what">Chỉ dùng khi ghi nhầm. Phiếu bị gạch ngang nhưng vẫn xem lại được, công nợ của khách và sổ quỹ tính lại. Khách nhận lại tiền thật thì dùng nút Hoàn tiền.</div>
        </OrderDialog>)}
      {editing && <div onMouseDown={e => e.stopPropagation()}><EditOrder order={order} onClose={() => setEditing(false)} onDone={changed} /></div>}
    </div>, document.body)
}

function Overview({ o }) {
  const off = o.approval_status === 'cancelled', sold = off || o.approval_status === 'approved', paid = Number(o.thuc_thu) + Number(o.cho_giai_ngan)
  const kept = o.refunds.filter(r => r.status === 'paid').reduce((s, r) => s + r.fee, 0)
  const back = l => o.refunds.filter(r => r.status === 'paid').flatMap(r => r.items).reduce((s, i) => s + (i.line === l.id ? i.k : 0), 0)
  const discount = o.lines.reduce((s, l) => s + (l.is_gift ? 0 : Number(l.discount)), 0)
  const info = [['Ngày tạo', day(o.created_at)], ['Người bán', o.nguoi_ban_name || o.created_by_name || '—'], ['Cơ sở', o.clinic_name || '—'],
    [o.approval_status === 'rejected' ? 'Người từ chối' : 'Người duyệt', o.approved_by_name ? `${o.approved_by_name}, ${day(o.approved_at)}` : '—']]
  return <>
    <div className="od-card"><div className="od-tw"><table>
      <thead><tr><th>Dịch vụ, sản phẩm</th><th className="n">Số lượng</th><th className="n">Đã dùng</th><th className="n">Còn</th><th className="n">Giảm</th><th className="n">Thành tiền</th></tr></thead>
      <tbody>{o.lines.length ? o.lines.map(l => (
        <tr key={l.id}>
          <td><b>{l.name}</b>{l.is_gift && <span className="od-tag" style={{ marginLeft: 6, background: '#ede9fe', color: '#5b21b6' }}>Tặng</span>}</td>
          <td className="n">{l.qty}{l.kind === 'service' ? ' buổi' : ''}</td>
          <td className="n">{l.kind === 'service' ? l.used ?? '—' : DELIVERY[l.delivery] ?? '—'}</td>
          <td className="n">{l.left ?? '—'}{l.locked > 0 && <div className="od-mut">{l.locked} chờ hoàn</div>}{back(l) > 0 && <div className="od-mut">{back(l)} đã trả lại</div>}</td>
          <td className="n">{Number(l.discount) ? money(l.discount) : '—'}</td>
          <td className="n"><b>{money(l.amount)}</b></td>
        </tr>)) : <tr><td colSpan={6} className="od-mut">Đơn này không ghi dòng dịch vụ nào.</td></tr>}</tbody>
    </table></div></div>
    <div className="od-card"><div className="od-kv">
      {discount > 0 && <><span>Đã giảm trên các dòng</span><b>{money(discount)}</b></>}
      <span>Tổng đơn</span><b>{money(o.final_amount)}</b>
      {sold || paid > 0 ? <><span>Khách đã trả{o.deposits.length ? ' (gồm cọc đã trừ)' : ''}</span><b>{money(paid)}</b></> : <><span>Khách trả khi tạo đơn (chưa duyệt)</span><b>{money(o.declared)}</b></>}
      {o.returned_value > 0 && <><span>Khách trả lại buổi</span><b>− {money(o.returned_value)}</b></>}
      {Number(o.cho_giai_ngan) > 0 && <><span className="od-mut">Trong đó trả góp chờ tiền về</span><b className="od-mut">{money(o.cho_giai_ngan)}</b></>}
      {o.refunded > 0 && <><span>Đã hoàn cho khách</span><b>− {money(o.refunded)}</b></>}
      {kept > 0 && <><span>Phí hoàn, phòng khám giữ</span><b>{money(kept)}</b></>}
      {(sold || paid > 0) && <><span className="t">Còn nợ</span><b className="t" style={{ color: Number(o.con_no) > 0 ? '#b91c1c' : undefined }}>{money(Math.max(0, o.con_no))}</b></>}
    </div></div>
    <div className="od-card"><div className="od-kv">{info.map(([l, v]) => <Pair key={l} l={l} v={v} />)}</div>
      {o.notes && <div style={{ padding: '0 14px 12px', whiteSpace: 'pre-wrap' }}><span className="od-mut">Ghi chú: </span>{o.notes}</div>}</div>
  </>
}
const Pair = ({ l, v }) => <><span className="od-mut">{l}</span><b style={{ fontWeight: 500 }}>{v}</b></>

function Money({ o, onVoid }) {
  const canVoid = useCan()('payments.void')
  const waiting = o.approval_status === 'draft' || o.approval_status === 'pending_kt'
  return <div className="od-card">{o.payments.length || o.deposits.length ? <div className="od-tw"><table>
    <thead><tr><th>Ngày</th><th>Loại</th><th>Hình thức</th><th className="n">Số tiền</th><th>Người ghi</th><th>Xác nhận</th><th /></tr></thead>
    <tbody>
      {o.payments.map(p => {
        const v = VERIFY[p.verify_status] ?? VERIFY.cho_xac_nhan
        return <tr key={p.id} className={p.void_at ? 'void' : ''}><td className="nw">{day(p.received_at)}</td><td>Thu</td><td>{how(p)}{p.note && <div className="od-mut">{p.note}</div>}</td><td className="n"><b>{money(p.total)}</b></td><td>{p.received_by_name}</td>
          <td><span className="od-tag" style={{ background: v[1], color: v[2] }}>{v[0]}</span>{p.verified_by_name && <div className="od-mut">{p.verified_by_name}</div>}</td>
          <td className="keep">{p.void_at ? <><b>Đã huỷ</b><div className="od-mut">{p.void_by_name}, {day(p.void_at)}: {p.void_reason}</div></>
            : canVoid && <button className="od-x s" disabled={!!p.void_block} title={p.void_block || undefined} onClick={() => onVoid(p)}>Huỷ phiếu</button>}</td></tr>
      })}
      {o.deposits.map(d => <tr key={'c' + d.id}><td>—</td><td>Trừ cọc</td><td>{d.code}</td><td className="n"><b>{money(d.amount)}</b></td><td /><td /><td /></tr>)}
    </tbody></table></div>
    : <div className="od-em">{waiting ? `Khách trả ${money(o.declared)} khi tạo đơn. Phiếu thu được lập lúc kế toán duyệt đơn.` : 'Chưa thu lần nào.'}</div>}</div>
}

function History({ rows }) {
  return <div className="od-card"><div className="od-tw"><table>
    <thead><tr><th>Lúc</th><th>Người</th><th>Việc</th></tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}><td className="nw">{new Date(r.at).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })}</td><td>{r.who}</td><td>{r.what}{r.reason && <div className="od-mut">{r.reason}</div>}</td></tr>)}</tbody>
  </table></div></div>
}
