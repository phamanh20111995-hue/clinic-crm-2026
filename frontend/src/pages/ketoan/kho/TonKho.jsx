/* Tồn kho: hàng đang có, sắp hết, giá vốn bình quân. Nhập, sửa hàng ngay tại đây. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { createProduct, getProducts, updateProduct } from '../../../api/inventory'
import { Body, Btn, Check, Failed, Field, HeadActions, Kpis, Loading, Menu, Modal, Pick, Search, Tag } from '../../../components/khung'
import { Bang, Tien, co, mang, phan, tien, tong, useTai, vnd } from '../chung'
import NhapKho from './NhapKho'

export const LOAI = [['my_pham', 'Mỹ phẩm'], ['thuoc_ke_don', 'Thuốc kê đơn'], ['thuoc_khong_ke_don', 'Thuốc không kê đơn']]
export default function TonKho({ onTab }) {
  const [q, setQ] = useState(''), [loai, setLoai] = useState(''), [it, setIt] = useState(false), [hop, setHop] = useState(null), [d, tai, hong] = useTai(() => getProducts().then(mang))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(x => (!loai || x.category === loai) && (!it || x.is_low_stock) && co(q, x.name, x.sku)), sap = d.filter(x => x.is_low_stock), von = x => Number(x.stock) * Number(x.cost_price || 0)
  const cot = [{ key: 'ten', label: 'Hàng', lock: true, min: 180, sort: x => x.name, render: x => <><button type="button" className="kh-lnk" onClick={() => setHop({ sua: x })}>{x.name}</button>{x.sku && <div className="kh-mu kh-sm">{x.sku}</div>}</> }, { key: 'loai', label: 'Loại', sort: x => x.category_display, render: x => x.category_display }, { key: 'dv', label: 'Đơn vị', render: x => x.unit, x: x => x.unit }, { key: 'ton', label: 'Tồn', num: true, sort: x => x.stock, render: x => <b className={x.is_low_stock ? 'kh-bad' : ''}>{x.stock}</b> }, { key: 'dm', label: 'Báo khi còn', num: true, sort: x => x.min_stock, render: x => x.min_stock }, tien('von', 'Giá vốn', x => x.cost_price), tien('ban', 'Giá bán', x => x.sell_price), tien('lai', 'Lãi một đơn vị', x => x.profit, { render: x => <>{vnd(x.profit)}<div className="kh-mu kh-sm">{phan(x.profit, Number(x.sell_price))}</div></> }), tien('gt', 'Giá trị tồn', von), { key: 'st', label: 'Tình trạng', x: x => (x.is_low_stock ? 'Sắp hết' : 'Đủ hàng'), render: x => (!x.is_active ? <Tag>Ngừng bán</Tag> : x.is_low_stock ? <Tag plain tone="rd">{x.stock > 0 ? 'Sắp hết' : 'Hết hàng'}</Tag> : <Tag plain tone="ok">Đủ hàng</Tag>) }]
  return <Body><HeadActions><Btn onClick={() => setHop('moi')}>+ Thêm hàng</Btn><Btn p onClick={() => setHop({ nhap: null })}>+ Nhập kho</Btn></HeadActions>
    <Kpis items={[{ label: 'Loại hàng', value: d.length }, { label: 'Sắp hết', value: sap.length, tone: sap.length ? 'rd' : '', sub: 'bằng hoặc dưới mức báo', onClick: () => setIt(!it) }, { label: 'Giá trị kho', value: vnd(tong(d, von)), sub: 'tính theo giá vốn bình quân' }]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm hàng, mã hàng" /><Pick all="Mọi loại" value={loai} onChange={setLoai} options={LOAI} /><Check checked={it} onChange={setIt}>Chỉ hàng sắp hết</Check></div>
    <Bang ten="ton-kho" sort="ten" columns={cot} rows={rows} empty={d.length ? 'Không có hàng nào khớp.' : 'Chưa có hàng nào.'} actions={x => <span className="kh-fx" style={{ flexWrap: 'nowrap', justifyContent: 'flex-end' }}><Btn s onClick={() => setHop({ nhap: x })}>Nhập thêm</Btn><Menu label={`Thao tác ${x.name}`} items={[['Sửa hàng', () => setHop({ sua: x })], ['Xem sổ kho', () => onTab('sokho', x.id)]]} /></span>} />
    {(hop === 'moi' || hop?.sua) && <HangForm x={hop.sua} onClose={() => setHop(null)} onDone={tai} />}
    {hop?.nhap !== undefined && hop !== 'moi' && !hop.sua && <NhapKho products={d} san={hop.nhap} onClose={() => setHop(null)} onDone={tai} />}
  </Body>
}
function HangForm({ x, onClose, onDone }) {
  const [f, setF] = useState(() => ({ name: x?.name ?? '', sku: x?.sku ?? '', unit: x?.unit ?? 'Cái', category: x?.category ?? 'my_pham', sell_price: Number(x?.sell_price ?? 0), min_stock: x?.min_stock ?? 0, is_prescription: x?.is_prescription ?? false, is_active: x?.is_active ?? true })), set = v => setF(o => ({ ...o, ...v })), o = (k, label, more) => <Field label={label} need={k === 'name'}><input className="kh-in" value={f[k]} onChange={e => set({ [k]: e.target.value })} {...more} /></Field>
  const luu = async () => { const v = { ...f, name: f.name.trim(), sku: f.sku.trim(), unit: f.unit.trim() || 'Cái', min_stock: Number(f.min_stock) || 0 }; await (x ? updateProduct(x.id, v) : createProduct(v)); toast.success(x ? 'Đã lưu' : 'Đã thêm hàng'); onDone() }
  return <Modal title={x ? `Sửa ${x.name}` : 'Thêm hàng'} width={580} ready={!!f.name.trim()} onClose={onClose} onSubmit={luu}>
    {o('name', 'Tên hàng', { autoFocus: true, maxLength: 200 })}
    <div className="kh-g2"><Field label="Loại" need><select className="kh-in" value={f.category} onChange={e => set({ category: e.target.value, is_prescription: e.target.value === 'thuoc_ke_don' })}>{LOAI.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>{o('sku', 'Mã hàng', { maxLength: 50 })}{o('unit', 'Đơn vị', { maxLength: 20, placeholder: 'Cái, hộp, tuýp' })}<Field label="Giá bán"><Tien value={f.sell_price} onChange={sell_price => set({ sell_price })} /></Field>{o('min_stock', 'Báo khi còn', { type: 'number', min: 0 })}</div>
    <div className="kh-fx" style={{ gap: 18 }}><Check checked={f.is_prescription} onChange={is_prescription => set({ is_prescription })}>Thuốc kê đơn</Check>{x && <Check checked={f.is_active} onChange={is_active => set({ is_active })}>Đang bán</Check>}</div>
    <div className="kh-note">{x ? `Đang tồn ${x.stock}, giá vốn ${vnd(x.cost_price)}. Hai số này tự tính khi nhập kho và bán hàng, không sửa tay.` : 'Giá vốn và số tồn tự có khi nhập kho.'}</div></Modal>
}
