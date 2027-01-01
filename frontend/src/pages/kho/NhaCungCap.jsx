/* Nhà cung cấp: liên hệ, tổng mua, còn nợ. Trả tiền ở Kế toán, mục Nợ nhà cung cấp. */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { getSupplierDebt, getSuppliers, saveSupplier } from '../../api/inventory'
import { Body, Btn, Check, Failed, Field, HeadActions, Loading, Menu, Modal, Search, Tag } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { Bang, co, mang, ngayVN, useTai, vnd } from '../ketoan/chung'
import { sl } from './chung'

export default function NhaCungCap() {
  const nav = useNavigate(), can = useCan(), [q, setQ] = useState(''), [het, setHet] = useState(false), [hop, setHop] = useState(null)
  const [d, tai, hong] = useTai(async () => { const [a, b] = await Promise.all([getSuppliers({ all: 1 }), getSupplierDebt()]), no = Object.fromEntries(mang(b).map(x => [x.id, x])); return mang(a).map(s => ({ ...s, no: no[s.id] })) })
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(s => (het || s.is_active) && co(q, s.name, s.phone, s.tax_code))
  const cot = [{ key: 'ten', label: 'Nhà cung cấp', lock: true, min: 190, sort: s => s.name, render: s => <><button type="button" className="kh-lnk" onClick={() => setHop({ s })}>{s.name}</button>{!s.is_active && <> <Tag>Ngưng dùng</Tag></>}{s.note && <div className="kh-mu kh-sm">{s.note}</div>}</> }, { key: 'dt', label: 'Điện thoại', render: s => s.phone || '—', x: s => s.phone }, { key: 'mst', label: 'Mã số thuế', render: s => s.tax_code || '—', x: s => s.tax_code }, { key: 'dc', label: 'Địa chỉ', hide: true, render: s => s.address || '—', x: s => s.address }, { key: 'email', label: 'Email', hide: true, render: s => s.email || '—', x: s => s.email }, { key: 'tk', label: 'Tài khoản', hide: true, render: s => s.bank || '—', x: s => s.bank },
    { key: 'phieu', label: 'Phiếu nhập', num: true, sort: s => s.no?.entries ?? 0, render: s => sl(s.no?.entries) }, { key: 'mua', label: 'Tổng mua', num: true, sort: s => s.no?.bought ?? 0, render: s => vnd(s.no?.bought) }, { key: 'no', label: 'Còn nợ', num: true, sort: s => s.no?.debt ?? 0, render: s => ((s.no?.debt ?? 0) < 0 ? <span className="kh-good">Trả dư {vnd(-s.no.debt)}</span> : <b className={s.no?.debt ? 'kh-bad' : ''}>{vnd(s.no?.debt)}</b>) }, { key: 'cuoi', label: 'Nhập gần nhất', sort: s => s.no?.last ?? '', x: s => s.no?.last ?? '', render: s => ngayVN(s.no?.last) }]
  return <Body><HeadActions><Btn p onClick={() => setHop({ s: null })}><IconPlus size={16} />Thêm nhà cung cấp</Btn></HeadActions>
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm tên, số điện thoại, mã số thuế" /><Check checked={het} onChange={setHet}>Hiện cả nơi ngưng dùng</Check></div>
    <Bang ten="nha-cung-cap" sort="ten" columns={cot} rows={rows} empty="Chưa có nhà cung cấp nào." actions={s => <Menu label={`Thao tác ${s.name}`} items={[['Sửa', () => setHop({ s })], can('screen.ketoan') && ['Xem công nợ, trả tiền', () => nav('/ketoan?tab=ncc')]]} />} />
    {hop && <Form s={hop.s} onClose={() => setHop(null)} onDone={tai} />}</Body>
}
function Form({ s, onClose, onDone }) {
  const [f, setF] = useState(() => Object.fromEntries(['name', 'phone', 'tax_code', 'email', 'address', 'bank', 'note'].map(k => [k, s?.[k] ?? '']).concat([['is_active', s?.is_active ?? true]]))), o = (k, label, max, need) => <Field label={label} need={need}><input className="kh-in" autoFocus={need} maxLength={max} value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></Field>
  return <Modal title={s ? `Sửa ${s.name}` : 'Thêm nhà cung cấp'} width={620} ready={!!f.name.trim()} onClose={onClose} onSubmit={async () => { await saveSupplier(s?.id, { ...f, name: f.name.trim() }); toast.success('Đã lưu nhà cung cấp'); onDone() }}>
    <div className="kh-g2">{o('name', 'Tên', 200, true)}{o('phone', 'Điện thoại', 20)}{o('tax_code', 'Mã số thuế', 20)}{o('email', 'Email', 120)}{o('address', 'Địa chỉ', 255)}{o('bank', 'Tài khoản nhận tiền', 160)}</div>{o('note', 'Ghi chú', 500)}{s && <Check checked={f.is_active} onChange={is_active => setF({ ...f, is_active })}>Đang dùng</Check>}</Modal>
}
