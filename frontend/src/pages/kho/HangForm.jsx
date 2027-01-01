/* Thêm, sửa một mặt hàng. Tạo và sửa cùng một form, đủ ô như nhau. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import api from '../../api/client'
import { saveProduct } from '../../api/inventory'
import { Check, Field, Loading, Modal, showErr } from '../../components/khung'
import { catalogOptions, useCatalog } from '../../store/configStore'
import { Tien, vnd } from '../ketoan/chung'
import { sl, useKho, useNhom } from './chung'

const MOI = { name: '', sku: '', barcode: '', unit: 'Cái', pack_unit: '', pack_size: 1, category: 'my_pham', sell_price: 0, min_stock: 0, min_by: {}, track_lot: false, is_prescription: false, tax_group: '', is_active: true }
export default function HangForm({ id, onClose, onDone }) {
  const kho = useKho(), nhom = useNhom(), dv = useCatalog('stock_unit'), thue = useCatalog('tax_group'), [f, setF] = useState(id ? null : MOI)
  useEffect(() => { if (id) api.get(`/api/inventory/products/${id}/`).then(r => setF({ ...r.data, sell_price: Number(r.data.sell_price) })).catch(e => { showErr(e); onClose() }) }, [id])
  if (!f) return <Modal title="Sửa hàng" onClose={onClose}><Loading /></Modal>
  const set = v => setF(o => ({ ...o, ...v })), o = (k, label, more) => <Field label={label} need={k === 'name'}><input className="kh-in" value={f[k]} onChange={e => set({ [k]: e.target.value })} {...more} /></Field>, dvs = v => catalogOptions(dv, v, 'name').map(x => <option key={x.value} value={x.value}>{x.label}</option>)
  const luu = async () => { const { name, sku, barcode, unit, pack_unit, pack_size, category, sell_price, min_by, min_stock, track_lot, is_prescription, tax_group, is_active } = f; await saveProduct(id, { name: name.trim(), sku: sku.trim(), barcode: barcode.trim(), unit, pack_unit, pack_size: Number(pack_size) || 1, category, sell_price, min_by: Object.fromEntries(Object.entries(min_by).filter(([, v]) => v !== '').map(([k, v]) => [k, Number(v)])), min_stock: Number(min_stock) || 0, track_lot, is_prescription, tax_group, is_active }); toast.success(id ? 'Đã lưu' : 'Đã thêm hàng'); onDone() }
  return <Modal title={id ? `Sửa ${f.name}` : 'Thêm hàng'} width={660} ready={!!f.name.trim() && !!f.unit && (!f.pack_unit || Number(f.pack_size) > 1)} onClose={onClose} onSubmit={luu}>
    <div className="kh-g2">{o('name', 'Tên hàng', { autoFocus: true, maxLength: 200 })}{o('sku', 'Mã hàng', { maxLength: 50 })}<Field label="Nhóm" need><select className="kh-in" value={f.category} onChange={e => set({ category: e.target.value, is_prescription: e.target.value === 'thuoc_ke_don' || (f.category !== 'thuoc_ke_don' && f.is_prescription) })}>{catalogOptions(nhom.l, f.category).map(x => <option key={x.value} value={x.value}>{x.label}</option>)}</select></Field>{o('barcode', 'Mã vạch', { maxLength: 50, placeholder: 'Quét hoặc gõ', onKeyDown: e => e.key === 'Enter' && e.preventDefault() })}
      <Field label="Đơn vị tính tồn" need help={id ? 'Hàng đã có nhập xuất thì không đổi được.' : ''}><select className="kh-in" value={f.unit} onChange={e => set({ unit: e.target.value })}>{dvs(f.unit)}</select></Field>
      <Field label="Đơn vị lớn khi nhập"><span className="ko-sl"><select className="kh-in" aria-label="Đơn vị lớn" value={f.pack_unit} onChange={e => set({ pack_unit: e.target.value, pack_size: e.target.value ? Math.max(2, f.pack_size) : 1 })}><option value="">Không có</option>{dvs(f.pack_unit)}</select>{f.pack_unit && <>=<input type="number" min="2" className="kh-in" aria-label="Quy đổi" value={f.pack_size} onChange={e => set({ pack_size: e.target.value })} />{f.unit.toLowerCase()}</>}</span></Field>
      <Field label="Giá bán" help="Bỏ trống thì chỉ dùng nội bộ, không bán được."><Tien value={f.sell_price} onChange={sell_price => set({ sell_price })} /></Field>
      <Field label="Nhóm thuế"><select className="kh-in" value={f.tax_group} onChange={e => set({ tax_group: e.target.value })}><option value="">Bán hàng (mặc định)</option>{catalogOptions(thue, f.tax_group).filter(x => x.value !== 'ban_hang').map(x => <option key={x.value} value={x.value}>{x.label}</option>)}</select></Field>
      {kho.all.map(c => <Field key={c.id} label={`Báo khi còn, ${c.name}`}><input type="number" min="0" className="kh-in" placeholder={f.min_stock ? sl(f.min_stock) : '0'} value={f.min_by[c.id] ?? ''} onChange={e => set({ min_by: { ...f.min_by, [c.id]: e.target.value } })} /></Field>)}</div>
    <div className="kh-fx" style={{ gap: 18 }}><Check checked={f.track_lot} onChange={track_lot => set({ track_lot })}>Theo dõi số lô, hạn dùng</Check><Check checked={f.is_prescription} onChange={is_prescription => set({ is_prescription })}>Thuốc kê đơn</Check><Check checked={f.is_active} onChange={is_active => set({ is_active })}>Đang dùng</Check></div>
    <div className="kh-note">{id ? `Đang tồn ${sl(f.stock)} ${f.unit.toLowerCase()}${f.cost_price == null ? '' : `, giá vốn ${vnd(f.cost_price)}`}. Giá vốn tự tính bình quân sau mỗi lần nhập, không sửa tay.` : 'Giá vốn và số tồn tự có khi nhập kho.'}</div></Modal>
}
