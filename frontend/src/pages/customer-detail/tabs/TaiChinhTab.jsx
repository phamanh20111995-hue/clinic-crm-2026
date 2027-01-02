/* Đơn hàng, cọc đang giữ của khách. Bấm vào mã đơn để mở khung chi tiết. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { getDeposits } from '../../../api/deposits'
import { setDue } from '../../../api/payments'
import toast from 'react-hot-toast'
import DepositActions from '../../../components/orders/Deposits'
import OrderDrawer from '../../../components/orders/OrderDrawer'
import { orderStatus } from '../../../components/orders/orderStatus'
import { Card, Empty, Field, Modal, Tag } from '../../../components/khung'
import { useCan } from '../../../store/configStore'
import { dmy } from '../../../utils/timeRange'
import { conNgay } from '../hanGoi'
import { ngay, vnd } from '../../lich/chung'
import '../../../components/orders/order.css'

/** Ngày khách hẹn trả phần còn nợ. Bấm để đổi. */
function HenTra({ c, onDone }) {
  const can = useCan(), [mo, setMo] = useState(false), [v, setV] = useState(c.due_date ?? ''), n = c.due_date && conNgay(c.due_date)
  const luu = async () => { await setDue(c.id, v || null); toast.success(v ? `Đã hẹn trả ngày ${dmy(v)}` : 'Đã bỏ hẹn trả'); onDone?.() }
  return <>{can('payments.create') ? <button type="button" className={`kh-lnk ${n < 0 ? 'kh-bad' : ''}`} onClick={() => { setV(c.due_date ?? ''); setMo(true) }}>{c.due_date ? dmy(c.due_date) : 'Hẹn ngày'}</button> : c.due_date ? dmy(c.due_date) : 'Chưa hẹn'}{c.due_date && <div className={`kh-sm ${n < 0 ? 'kh-bad' : 'kh-mu'}`}>{n < 0 ? `quá ${-n} ngày` : n ? `còn ${n} ngày` : 'hôm nay'}</div>}
    {mo && <Modal title="Ngày hẹn trả" width={420} onClose={() => setMo(false)} onSubmit={luu}><div><b>{c.contract_no}</b>, còn nợ <b className="kh-bad">{vnd(c.con_no)}</b></div><Field label="Khách hẹn trả ngày" help="Xoá ngày thì bỏ hẹn."><input type="date" className="kh-in" autoFocus value={v} onChange={e => setV(e.target.value)} /></Field></Modal>}</>
}

const COC = { cho_xac_nhan: ['Chờ KT xác nhận', 'wa'], da_xac_nhan: ['Đã xác nhận', 'ok'], lech: ['Lệch, chờ sửa', 'rd'] }
export default function TaiChinhTab({ contracts, customer, onChanged }) {
  const [coc, setCoc] = useState([]), [mo, setMo] = useState(null), doi = useRef(false)               // đơn vừa đổi: đóng khung xong mới tải lại hồ sơ
  const dong = useCallback(() => { setMo(null); if (doi.current) { doi.current = false; onChanged?.() } }, [onChanged])
  const taiCoc = useCallback(() => { getDeposits({ customer_id: customer.id }).then(r => setCoc(Array.isArray(r.data) ? r.data : [])).catch(() => {}) }, [customer.id])
  useEffect(() => { taiCoc() }, [taiCoc])
  const giu = coc.filter(d => d.status === 'giu'), ban = contracts.filter(c => c.approval_status === 'approved'), tong = k => ban.reduce((s, c) => s + Number(c[k] ?? 0), 0)       // nháp, từ chối, đã huỷ không cộng
  const qua = ban.filter(c => Number(c.con_no ?? 0) > 0 && c.due_date && conNgay(c.due_date) < 0)
  return <>
    {qua.length > 0 && <div className="kh-note wa">Quá hẹn trả <b>{vnd(qua.reduce((s, c) => s + Number(c.con_no), 0))}</b>: {qua.map(c => c.contract_no).join(', ')}.</div>}
    {giu.length > 0 && <Card title="Cọc đang giữ của khách">{giu.map(d => { const [l, t] = COC[d.verify_status] ?? COC.cho_xac_nhan; return <div key={d.id} className="kh-row"><b>{d.code}</b><b>{vnd(d.amount)}</b><span className="kh-mu">{[d.method_label, d.reason].filter(Boolean).join(', ')}</span><Tag tone={t}>{l}</Tag><span className="kh-r"><DepositActions d={d} onChanged={() => { taiCoc(); onChanged?.() }} /></span></div> })}</Card>}
    <section className="kh-lst"><div className="kh-hd"><h3>Đơn hàng</h3><span className="kh-mu">Bấm vào mã đơn để xem chi tiết</span></div>
      <div className="kh-tw"><table><thead><tr><th>Mã đơn</th><th>Nội dung</th><th className="n">Tổng</th><th className="n">Đã thu</th><th className="n">Đã hoàn</th><th className="n">Còn nợ</th><th>Hẹn trả</th><th>Trạng thái</th><th>Ngày tạo</th></tr></thead>
        <tbody>{contracts.map(c => { const st = orderStatus(c), no = Number(c.con_no ?? 0); return <tr key={c.id}><td><button type="button" className="kh-lnk" onClick={() => setMo(c.id)}>{c.contract_no}</button></td><td>{c.item_names || (c.sale_round === 'upsale' ? 'Upsale' : 'Liệu trình')}</td><td className="n">{vnd(c.final_amount)}</td><td className="n">{vnd(c.thuc_thu)}</td>
          <td className="n">{c.refunded ? vnd(c.refunded) : '—'}{c.waiting_refund && <div className="kh-warn kh-sm">Chờ hoàn {c.waiting_refund}</div>}</td><td className={`n ${no > 0 ? 'kh-bad' : ''}`}>{vnd(no)}</td><td>{no > 0 && c.approval_status === 'approved' ? <HenTra c={c} onDone={onChanged} /> : '—'}</td><td><span className="kh-tag" style={{ background: st.bg, color: st.color }}>{st.label}</span></td><td>{dmy(ngay(c.created_at))}</td></tr> })}</tbody></table>{!contracts.length && <Empty title="Chưa có đơn hàng nào." />}</div>
      {contracts.length > 0 && <div className="kh-pag"><span className="kh-mu">{ban.length} đơn đã duyệt</span><span className="kh-r">Tổng <b>{vnd(tong('final_amount'))}</b>, đã thu <b>{vnd(tong('thuc_thu'))}</b>{tong('refunded') > 0 && <>, đã hoàn <b>{vnd(tong('refunded'))}</b></>}, còn nợ <b className={tong('con_no') > 0 ? 'kh-bad' : ''}>{vnd(tong('con_no'))}</b></span></div>}</section>
    {mo && <OrderDrawer id={mo} onClose={dong} onChanged={() => { doi.current = true }} />}
  </>
}
