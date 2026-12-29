/* Gói đã mua, yêu cầu điều chỉnh buổi, lịch sử buổi. */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getAdjustments, getSessionEntries } from '../../../api/contracts'
import { getCustomerCourses } from '../../../api/customerDetail'
import { AdjustDialog, AdjustmentTable } from '../../../components/orders/Adjustments'
import { Btn, Card, Empty, Failed, Loading, Tag } from '../../../components/khung'
import { useCan, useVisitTypes } from '../../../store/configStore'
import { dmy } from '../../../utils/timeRange'
import { ngay } from '../../lich/chung'
import DatLichCho from '../../lich/DatLichCho'

/** onDon(dòng): mở form lên đơn. onChanged: báo trang ngoài số buổi đã đổi. */
export default function GoiTheTab({ customer, contracts = [], canBook, canMoney, onDon, onChanged }) {
  const can = useCan(), vt = useVisitTypes(), nav = useNavigate(), id = customer.id
  const [goi, setGoi] = useState(null), [adj, setAdj] = useState([]), [so, setSo] = useState(null), [hop, setHop] = useState(null)
  const tai = useCallback(() => {
    getCustomerCourses(id).then(r => setGoi(r.data?.results ?? r.data ?? [])).catch(() => setGoi(o => o || false))
    getSessionEntries(id).then(r => setSo(r.data?.results ?? r.data ?? [])).catch(() => setSo(o => o || false))
    getAdjustments({ customer: id }).then(r => setAdj(r.data)).catch(() => {})
  }, [id])
  useEffect(tai, [tai])
  if (goi === false) return <Failed onRetry={tai} />
  if (!goi) return <Loading />
  const don = Object.fromEntries(contracts.map(c => [c.id, c])), dung = goi.filter(c => ['approved', 'pending_kt'].includes(c.contract_status)), con = c => Number(c.buoi_con_lai ?? 0), xong = () => { tai(); onChanged?.() }
  return <>
    <section className="kh-lst"><div className="kh-hd"><h3>Gói và lượt dịch vụ</h3><span className="kh-mu">{goi.reduce((s, c) => s + con(c), 0)} buổi còn dùng được</span>{can('sessions.adjust') && dung.length > 0 && <Btn s className="kh-r" onClick={() => setHop({ k: 'adj' })}>Điều chỉnh buổi</Btn>}</div>
      <div className="kh-tw"><table><thead><tr><th>Gói, dịch vụ</th><th>Đơn mua</th><th>Buổi</th><th>Hết hạn</th>{canMoney && <th>Thanh toán</th>}<th>Trạng thái</th><th>Ngày mua</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{goi.map(c => { const d = don[c.contract], het = con(c) <= 0, huy = c.contract_status === 'cancelled'; return <tr key={c.id}><td><b>{c.service_name}</b></td><td>{c.contract_no || d?.contract_no || `#${c.contract}`}</td>
          <td style={{ whiteSpace: 'nowrap' }}>{Number(c.so_buoi_da_dung ?? 0)}/{Number(c.so_buoi ?? 0)} <span className="kh-mu">còn {con(c)}{c.adjusted ? `, điều chỉnh ${c.adjusted > 0 ? '+' : ''}${c.adjusted}` : ''}</span></td><td>Không hết hạn</td>
          {canMoney && <td>{d ? <Tag tone={Number(d.con_no ?? 0) > 0 ? 'wa' : 'ok'} plain>{Number(d.con_no ?? 0) > 0 ? 'Còn nợ' : 'Đã thu đủ'}</Tag> : '—'}</td>}
          <td>{huy ? <Tag>Đã huỷ</Tag> : het ? <Tag>Hết buổi</Tag> : <Tag tone={c.contract_status === 'approved' ? 'ok' : 'wa'} plain>{c.contract_status === 'approved' ? 'Đang dùng' : c.contract_status === 'pending_kt' ? 'Đơn chờ duyệt' : 'Đơn chưa duyệt'}</Tag>}</td><td>{dmy(ngay(c.created_at))}</td>
          <td className="n">{!het && !huy && canBook ? <Btn s onClick={() => setHop({ k: 'dat', c })}>Đặt lịch</Btn> : het && !huy && onDon && can('contracts.create') && <Btn s onClick={() => onDon([{ service_id: c.service, name: c.service_name, sessions: Number(c.so_buoi) || 1 }])}>Mua lại</Btn>}</td></tr> })}</tbody></table>{!goi.length && <Empty title="Khách chưa mua gói nào." />}</div></section>
    {adj.length > 0 && <Card title="Yêu cầu điều chỉnh buổi"><AdjustmentTable rows={adj} onChanged={xong} /></Card>}
    <section className="kh-lst"><div className="kh-hd"><h3>Lịch sử buổi</h3><span className="kh-mu">Mỗi lần cộng, trừ là một dòng, không ai sửa được</span></div>
      {so === false ? <Failed onRetry={tai} /> : !so ? <Loading /> : <div className="kh-tw"><table><thead><tr><th>Ngày</th><th>Đơn</th><th>Dịch vụ</th><th>Loại</th><th className="n">Trước</th><th className="n">Thay đổi</th><th className="n">Sau</th><th>Chứng từ</th><th>Người ghi</th><th>Lý do</th></tr></thead>
        <tbody>{so.map(e => <tr key={e.id}><td>{dmy(ngay(e.date))}</td><td>{e.contract_no}</td><td>{e.service_name}</td><td>{e.kind_display}</td><td className="n">{e.before}</td><td className={`n ${e.change < 0 ? 'kh-bad' : 'kh-good'}`}><b>{e.change > 0 ? '+' : '−'}{Math.abs(e.change)}</b></td><td className="n">{e.after}</td><td>{e.appointment ? <button type="button" className="kh-lnk" onClick={() => nav(`/kham/${e.appointment}`)}>{e.doc}</button> : e.doc}</td><td>{e.actor_name}</td><td>{e.reason}</td></tr>)}</tbody></table>{!so.length && <Empty title="Chưa có dòng nào.">Buổi vào sổ khi đơn được gửi duyệt.</Empty>}</div>}</section>
    {hop?.k === 'adj' && <AdjustDialog courses={dung} onClose={() => setHop(null)} onDone={xong} />}
    {hop?.k === 'dat' && <DatLichCho khach={{ id, name: customer.full_name, phone: customer.phone }} moi={{ visit_type: vt.active.find(v => v.data?.treat)?.code, services: [hop.c.service], courses: [hop.c.id] }} onClose={() => setHop(null)} />}
  </>
}
