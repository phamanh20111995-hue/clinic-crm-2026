/* Vật tư đã dùng của một dịch vụ trong buổi: điền sẵn theo định mức, người làm sửa số thật. Không hiện giá vốn. */
import { useEffect, useState } from 'react'
import { getProducts } from '../../api/inventory'
import { suaVatTu } from '../../api/kham'
import { Btn, Field, Modal, Tag, showErr } from '../../components/khung'
import { dmy } from '../../utils/timeRange'
import { mang, useTai } from '../ketoan/chung'

const so = n => Number(n || 0).toLocaleString('vi-VN')
export default function VatTu({ l, v, sua, tai }) {
  const [them, setThem] = useState(false), ds = l.materials ?? [], xong = v.status === 'done'
  if (['cancelled', 'chua_chot'].includes(v.status) || (!ds.length && !sua) || (xong && !l.done)) return null
  const ghi = async (product, qty) => { try { await suaVatTu(v.id, { service: l.service, product, qty }); await tai(); return true } catch (e) { showErr(e); await tai() } }
  return <div className="hs-vt"><div className="kh-fx kh-sm"><b>Vật tư</b><span className="kh-mu">{xong ? 'đã trừ kho' : ds.length ? 'điền sẵn theo định mức, khách về thì trừ kho' : 'chưa đặt định mức'}</span>{sua && <span className="kh-r"><Btn s onClick={() => setThem(true)}>+ Thêm vật tư</Btn></span>}</div>
    {ds.map(x => <div key={x.product} className="hs-vtd"><span><b>{x.name}</b><small>{[x.lot?.code && `lô ${x.lot.code}`, x.lot?.expiry && `hạn ${dmy(x.lot.expiry)}`, `còn ${so(x.have)} ${x.unit.toLowerCase()}`].filter(Boolean).join(', ')}</small></span>
      {sua ? <OSoLuong key={`${x.product}-${x.qty}`} v={x.qty} ten={x.name} luu={q => ghi(x.product, q)} /> : <b>{so(x.qty)}</b>}<span className="dv">{x.unit.toLowerCase()}</span>{x.qty !== x.plan && <Tag plain tone="wa">{x.plan ? `định mức ${so(x.plan)}` : 'ngoài định mức'}</Tag>}{xong ? x.taken < x.qty && <Tag plain tone="rd">kho thiếu {so(x.qty - x.taken)}</Tag> : x.qty > x.have && <Tag plain tone="rd">kho không đủ</Tag>}</div>)}
    {them && <Them co={ds.map(x => x.product)} onClose={() => setThem(false)} luu={ghi} />}</div>
}
function OSoLuong({ v, ten, luu }) {
  const [x, setX] = useState(String(v)), [ban, setBan] = useState(false)
  useEffect(() => setX(String(v)), [v])
  const xong = async () => { const n = Number(x); if (x === '' || !Number.isInteger(n) || n < 0) return setX(String(v)); if (n !== v) { setBan(true); await luu(n); setBan(false) } }
  return <input type="number" min="0" className="kh-in" aria-label={`Số lượng ${ten}`} disabled={ban} value={x} onChange={e => setX(e.target.value)} onBlur={xong} onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') setX(String(v)) }} />
}
function Them({ co, onClose, luu }) {
  const [hang] = useTai(() => getProducts().then(mang).catch(() => [])), [f, setF] = useState({ product: '', qty: 1 }), p = hang?.find(x => String(x.id) === f.product)
  return <Modal title="Thêm vật tư đã dùng" width={480} ready={!!f.product && Number(f.qty) >= 1} onClose={onClose} onSubmit={async () => { await luu(Number(f.product), Number(f.qty)) }}><div className="kh-g2"><Field label="Vật tư" need><select className="kh-in" value={f.product} onChange={e => setF({ ...f, product: e.target.value })}><option value="">{hang ? 'Chọn vật tư' : 'Đang tải…'}</option>{(hang ?? []).filter(x => x.is_active && !co.includes(x.id)).map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><Field label={`Số lượng${p ? ` (${p.unit.toLowerCase()})` : ''}`} need><input type="number" min="1" className="kh-in" value={f.qty} onChange={e => setF({ ...f, qty: e.target.value })} /></Field></div></Modal>
}
