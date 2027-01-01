/* Sổ kho: mỗi lần hàng vào, ra là một dòng, có lô, chứng từ, tồn sau. Chỉ xem. */
import { useNavigate } from 'react-router-dom'
import { getProducts, getSoKho } from '../../api/inventory'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, Failed, Loading, Pick, Search, useUrlState } from '../../components/khung'
import OrderNo from '../../components/orders/OrderNo'
import { useCan } from '../../store/configStore'
import { Bang, co, lucVN, mang, ngayVN, useTai } from '../ketoan/chung'
import { sl } from './chung'
import { ChonKho } from './Ton'

export default function SoKho({ onTab }) {
  const nav = useNavigate(), can = useCan(), [s, set] = useUrlState({ cs: '', hang: '', viec: '', q: '' }), t = useTimeRange('kho-so', { def: 'mo' }), [ds] = useTai(() => getProducts().then(mang).catch(() => []))
  const [d, tai, hong] = useTai(() => getSoKho({ ...t.params, product: s.hang || undefined, clinic: s.cs || undefined }).then(mang), JSON.stringify([t.params, s.hang, s.cs]))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(m => (!s.viec || m.reason_name === s.viec) && co(s.q, m.product_name, m.doc, m.customer, m.lot, m.who, m.note))
  const ct = m => (m.ref_type === 'contract' && m.doc && can('contracts.read') ? <OrderNo id={m.ref_id} no={m.doc} /> : m.ref_type === 'stock_entry' && m.doc ? <button type="button" className="kh-lnk" onClick={() => onTab('phieu', { phieu: String(m.ref_id) })}>{m.doc}</button> : m.ref_type === 'stock_count' && m.doc ? <button type="button" className="kh-lnk" onClick={() => onTab('kiem', { phieu: String(m.ref_id) })}>{m.doc}</button> : m.ref_type === 'appointment' && m.doc ? <button type="button" className="kh-lnk" onClick={() => nav(`/kham/${m.ref_id}`)}>{m.doc}</button> : m.doc || '—')
  const cot = [{ key: 'luc', label: 'Lúc', lock: true, sort: m => m.at, x: m => lucVN(m.at), render: m => lucVN(m.at) }, { key: 'hang', label: 'Hàng', min: 170, sort: m => m.product_name, render: m => <b>{m.product_name}</b> }, { key: 'viec', label: 'Việc', sort: m => m.reason_name, render: m => m.reason_name }, { key: 'ct', label: 'Chứng từ', min: 160, x: m => [m.doc, m.customer].filter(Boolean).join(', '), render: m => <>{ct(m)}{m.customer && <div className="kh-mu kh-sm">{m.customer}</div>}</> },
    { key: 'lo', label: 'Số lô', sort: m => m.lot, render: m => m.lot || '—' }, { key: 'han', label: 'Hạn dùng', hide: true, x: m => (m.expiry ? ngayVN(m.expiry) : ''), render: m => (m.expiry ? ngayVN(m.expiry) : '—') }, { key: 'cs', label: 'Cơ sở', sort: m => m.clinic_name, render: m => m.clinic_name || '—' }, { key: 'doi', label: 'Thay đổi', num: true, sort: m => m.change, render: m => <b className={m.change < 0 ? 'kh-bad' : 'kh-good'}>{m.change > 0 ? '+' : '−'}{sl(Math.abs(m.change))}</b> },
    { key: 'sau', label: 'Tồn sau', num: true, x: m => m.after ?? '', render: m => (m.after == null ? <span className="kh-mu" title="Ghi từ bản cũ, chưa có số tồn sau">—</span> : `${sl(m.after)} ${m.unit.toLowerCase()}`) }, { key: 'ai', label: 'Người ghi', sort: m => m.who, render: m => m.who || '—' }, { key: 'gc', label: 'Ghi chú', hide: true, x: m => m.note, render: m => m.note || '—' }]
  return <Body><div className="kh-fx"><ChonKho value={s.cs} onChange={cs => set({ cs })} /><TimeFilter t={t} /><Search value={s.q} onChange={q => set({ q })} placeholder="Tìm hàng, lô, chứng từ, khách" /><Pick all="Mọi mặt hàng" value={s.hang} onChange={hang => set({ hang })} options={(ds ?? []).map(p => [String(p.id), p.name])} /><Pick all="Mọi việc" value={s.viec} onChange={viec => set({ viec })} options={[...new Set(d.map(m => m.reason_name))].map(x => [x, x])} /></div>
    <Bang ten="so-kho" columns={cot} rows={rows} empty="Không có lần nhập, xuất nào trong khoảng này." /></Body>
}
