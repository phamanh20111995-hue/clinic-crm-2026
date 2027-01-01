/* Sổ kho: mỗi lần nhập, bán, trả, tặng là một dòng, có số trước và sau. */
import { useState } from 'react'
import { getProducts, getStockMovements } from '../../../api/inventory'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Failed, Loading, Pick, Search } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { Bang, co, lucVN, mang, useTai } from '../chung'

export default function SoKho({ hang: h0 }) {
  const t = useTimeRange('kt-sokho', { def: h0 ? 'all' : 'mo' }), [hang, setHang] = useState(h0 ? String(h0) : ''), [viec, setViec] = useState(''), [q, setQ] = useState(''), [ds] = useTai(() => getProducts().then(mang).catch(() => [])), [d, tai, hong] = useTai(() => getStockMovements({ ...t.params, product: hang || undefined }).then(mang), JSON.stringify([t.params, hang]))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const ten = m => m.reason_display, rows = d.filter(m => (!viec || ten(m) === viec) && co(q, m.product_name, m.doc, m.created_by_name, m.note))
  const cot = [{ key: 'luc', label: 'Lúc', lock: true, sort: m => m.created_at, x: m => lucVN(m.created_at), render: m => lucVN(m.created_at) }, { key: 'hang', label: 'Hàng', min: 170, sort: m => m.product_name, render: m => <b>{m.product_name}</b> }, { key: 'viec', label: 'Việc', sort: ten, render: ten }, { key: 'truoc', label: 'Trước', num: true, x: m => m.after - m.change, render: m => m.after - m.change }, { key: 'doi', label: 'Thay đổi', num: true, sort: m => m.change, render: m => <b className={m.change < 0 ? 'kh-bad' : 'kh-good'}>{m.change > 0 ? '+' : '−'}{Math.abs(m.change)}</b> }, { key: 'sau', label: 'Sau', num: true, x: m => m.after, render: m => m.after }, { key: 'ct', label: 'Chứng từ', x: m => m.doc, render: m => (m.ref_type === 'contract' && m.doc ? <OrderNo id={m.ref_id} no={m.doc} /> : m.doc || '—') }, { key: 'ai', label: 'Người ghi', sort: m => m.created_by_name, render: m => m.created_by_name || '—' }, { key: 'gc', label: 'Ghi chú', hide: true, x: m => m.note, render: m => m.note || '—' }]
  return <Body>
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm hàng, chứng từ, người" /><TimeFilter t={t} /><Pick all="Mọi mặt hàng" value={hang} onChange={setHang} options={(ds ?? []).map(p => [String(p.id), p.name])} /><Pick all="Mọi việc" value={viec} onChange={setViec} options={[...new Set(d.map(ten))].map(x => [x, x])} /></div>
    <Bang ten="so-kho" columns={cot} rows={rows} empty="Không có lần nhập, xuất nào trong khoảng này." />
  </Body>
}
