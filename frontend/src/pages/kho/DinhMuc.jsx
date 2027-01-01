/* Định mức: một buổi dịch vụ dùng bao nhiêu vật tư, và thực tế dùng lệch bao nhiêu. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { IconX } from '@tabler/icons-react'
import { getDinhMuc, getProducts, luuDinhMuc } from '../../api/inventory'
import { Body, Btn, Card, Check, Empty, Failed, Loading, Modal, Search } from '../../components/khung'
import { useCan, useSetting } from '../../store/configStore'
import { co, mang, phan, useTai, vnd } from '../ketoan/chung'
import { sl } from './chung'

export default function DinhMuc() {
  const can = useCan(), sua = can('inventory.manage'), gia = can('inventory.cost'), tu = useSetting('stock.auto_use', true), [q, setQ] = useState(''), [chua, setChua] = useState(false), [hop, setHop] = useState(null), [d, tai, hong] = useTai(() => getDinhMuc().then(r => r.data))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.rows.filter(s => co(q, s.name, ...s.lines.map(x => x.name)) && (!chua || !s.lines.length)).sort((a, b) => !a.lines.length - !b.lines.length), thieu = d.rows.filter(s => !s.lines.length).length
  return <Body>{!tu && <div className="kh-note wa">Cài đặt đang tắt tự trừ vật tư nên định mức chỉ để xem, kho không tự trừ khi khách về.</div>}
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm dịch vụ, vật tư" />{thieu > 0 && <Check checked={chua} onChange={setChua}>Chỉ dịch vụ chưa đặt định mức ({thieu})</Check>}</div>
    {!rows.length && <Empty title="Không có dịch vụ nào khớp" />}
    <div className="ko-ds">{rows.map(s => <Card key={s.id} title={s.name} extra={sua && <span className="kh-r"><Btn s p={!s.lines.length} onClick={() => setHop(s)}>{s.lines.length ? 'Sửa' : 'Đặt định mức'}</Btn></span>}><div className="kh-bd">{s.lines.map(x => <div key={x.product} className="ko-dm">{x.name}<b>{sl(x.qty)} {x.unit.toLowerCase()}</b></div>)}{!s.lines.length && <span className="kh-mu">Chưa đặt. Buổi này không tự trừ vật tư.</span>}{gia && s.lines.length > 0 && <div className="ko-dm t">Giá vốn vật tư một buổi<b>{vnd(s.cost)}{s.price > 0 && `, ${phan(s.cost, s.price)} giá bán`}</b></div>}</div></Card>)}</div>
    <Card title="Dùng thực tế so với định mức, 30 ngày qua"><div className="kh-bd" style={{ overflowX: 'auto' }}>{d.actual.length ? <table className="ko-p"><thead><tr><th>Dịch vụ</th><th>Vật tư</th><th className="n">Số buổi</th><th className="n">Theo định mức</th><th className="n">Thực dùng</th><th className="n">Chênh</th></tr></thead><tbody>{d.actual.map(x => { const c = x.used - x.plan; return <tr key={`${x.service}-${x.product}`}><td>{x.service__name}</td><td><b>{x.product__name}</b></td><td className="n">{sl(x.visits)}</td><td className="n">{sl(x.plan)}</td><td className="n">{sl(x.used)} {x.product__unit.toLowerCase()}</td><td className={`n ${c > x.plan * 0.2 ? 'kh-bad' : ''}`}>{c ? `${c > 0 ? '+' : '−'}${sl(Math.abs(c))}${x.plan ? ` (${phan(Math.abs(c), x.plan)})` : ''}` : '0'}</td></tr> })}</tbody></table> : <span className="kh-mu">Chưa có buổi nào trừ vật tư trong 30 ngày qua.</span>}</div></Card>
    {hop && <Form s={hop} onClose={() => setHop(null)} onDone={tai} />}</Body>
}
function Form({ s, onClose, onDone }) {
  const [hang] = useTai(() => getProducts().then(r => mang(r)).catch(() => [])), [l, setL] = useState(() => (s.lines.length ? s.lines.map(x => ({ k: x.product, product: String(x.product), qty: x.qty })) : [{ k: 0, product: '', qty: 1 }])), dong = (k, v) => setL(a => a.map(x => (x.k === k ? { ...x, ...v } : x)))
  const trung = new Set(l.map(x => x.product)).size < l.length, luu = async () => { await luuDinhMuc(s.id, l.map(x => ({ product: Number(x.product), qty: Number(x.qty) }))); toast.success('Đã lưu định mức, áp dụng từ buổi sau'); onDone() }
  return <Modal title={`Định mức: ${s.name}`} width={580} ready={l.every(x => x.product && Number(x.qty) >= 1) && !trung} onClose={onClose} onSubmit={luu}><div className="kh-mu">Mỗi buổi dùng bao nhiêu. Khách về thì tự trừ, KTV sửa được theo thực tế.</div>
    {l.map((x, i) => { const p = hang?.find(y => String(y.id) === x.product); return <div key={x.k} className="ko-sl"><select className="kh-in" style={{ flex: 1 }} aria-label={`Vật tư ${i + 1}`} value={x.product} onChange={e => dong(x.k, { product: e.target.value })}><option value="">{hang ? 'Chọn vật tư' : 'Đang tải…'}</option>{hang?.filter(y => y.is_active || String(y.id) === x.product).map(y => <option key={y.id} value={y.id}>{y.name}</option>)}</select><input type="number" min="1" className="kh-in" style={{ width: 90 }} aria-label={`Định mức ${i + 1}`} value={x.qty} onChange={e => dong(x.k, { qty: e.target.value })} /><span style={{ minWidth: 44 }}>{p?.unit.toLowerCase()}</span><button type="button" className="kh-ic" aria-label={`Bỏ dòng ${i + 1}`} onClick={() => setL(a => a.filter(y => y.k !== x.k))}><IconX size={16} /></button></div> })}
    {trung && <div className="kh-note wa">Một vật tư đang có hai dòng, gộp lại một dòng.</div>}<div><Btn s onClick={() => setL(a => [...a, { k: Math.random(), product: '', qty: 1 }])}>+ Thêm vật tư</Btn></div></Modal>
}
