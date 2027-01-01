/* Danh mục hàng hoá. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { deleteProduct, getProducts } from '../../api/inventory'
import { Body, Btn, Check, Failed, HeadActions, Loading, Menu, Modal, Pick, Search, Tag } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { Bang, co, mang, useTai, vnd } from '../ketoan/chung'
import { Gia, sl, useKho, useNhom } from './chung'
import HangForm from './HangForm'

export default function Hang({ onTab }) {
  const can = useCan(), kho = useKho(), nhom = useNhom(), sua = can('inventory.manage'), [q, setQ] = useState(''), [nh, setNh] = useState(''), [het, setHet] = useState(false), [hop, setHop] = useState(null), [d, tai, hong] = useTai(() => getProducts().then(mang))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(p => (het || p.is_active) && (!nh || p.category === nh) && co(q, p.name, p.sku, p.barcode)), min = p => kho.all.map(c => p.min_by[c.id] ?? p.min_stock)
  const cot = [{ key: 'ten', label: 'Hàng', lock: true, min: 190, sort: p => p.name, render: p => <>{sua ? <button type="button" className="kh-lnk" onClick={() => setHop({ sua: p.id })}>{p.name}</button> : <b>{p.name}</b>}{!p.is_active && <> <Tag>Ngưng dùng</Tag></>}{p.sku && <div className="kh-mu kh-sm">{p.sku}</div>}</> }, { key: 'nhom', label: 'Nhóm', sort: p => p.category_display, render: p => p.category_display }, { key: 'dv', label: 'Đơn vị', render: p => p.unit, x: p => p.unit }, { key: 'qd', label: 'Quy đổi', x: p => (p.pack_unit ? `1 ${p.pack_unit} = ${p.pack_size} ${p.unit}` : ''), render: p => (p.pack_unit ? `1 ${p.pack_unit.toLowerCase()} = ${sl(p.pack_size)} ${p.unit.toLowerCase()}` : '—') },
    { key: 'von', label: 'Giá vốn', num: true, sort: p => Number(p.cost_price), render: p => <Gia v={p.cost_price} /> }, { key: 'ban', label: 'Giá bán', num: true, sort: p => Number(p.sell_price), render: p => (Number(p.sell_price) ? vnd(p.sell_price) : <span className="kh-mu">Nội bộ</span>) }, { key: 'lo', label: 'Theo lô', x: p => (p.track_lot ? 'Có' : 'Không'), render: p => (p.track_lot ? 'Có' : 'Không') }, { key: 'min', label: `Tối thiểu ${kho.all.length > 1 ? kho.all.map(c => c.name).join(', ') : ''}`, num: true, x: p => min(p).join(', '), render: p => min(p).map(sl).join(', ') }, { key: 'mv', label: 'Mã vạch', hide: true, render: p => p.barcode || '—', x: p => p.barcode }]
  return <Body><HeadActions>{sua && <Btn p onClick={() => setHop({ sua: null })}><IconPlus size={16} />Thêm hàng</Btn>}</HeadActions>
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm tên, mã, mã vạch" /><Pick all="Mọi nhóm" value={nh} onChange={setNh} options={nhom.l.map(x => [x.code, x.name])} /><Check checked={het} onChange={setHet}>Hiện cả hàng ngưng dùng</Check></div>
    <Bang ten="hang-hoa" sort="ten" columns={cot} rows={rows} empty={d.length ? 'Không có hàng nào khớp.' : 'Chưa có hàng nào.'} actions={p => <Menu label={`Thao tác ${p.name}`} items={[sua && ['Sửa hàng', () => setHop({ sua: p.id })], ['Xem sổ kho', () => onTab('so', { hang: String(p.id) })], sua && ['Xoá hàng', () => setHop({ xoa: p })]]} />} />
    {hop && 'sua' in hop && <HangForm id={hop.sua} onClose={() => setHop(null)} onDone={tai} />}
    {hop?.xoa && <Modal title={`Xoá ${hop.xoa.name}?`} danger submitText="Xoá" width={440} onClose={() => setHop(null)} onSubmit={async () => { await deleteProduct(hop.xoa.id); toast.success('Đã xoá'); tai() }}><div>Chỉ xoá được hàng chưa từng nhập xuất. Hàng đã có nhập xuất thì vào Sửa hàng, tắt Đang dùng.</div></Modal>}
  </Body>
}
