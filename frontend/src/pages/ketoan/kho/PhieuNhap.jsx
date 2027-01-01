/* Các phiếu nhập kho đã ghi. */
import { useState } from 'react'
import { getProducts, getStockEntries } from '../../../api/inventory'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Failed, HeadActions, Kpis, Loading, Modal, Pick, Search, Tag } from '../../../components/khung'
import { Bang, co, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'
import NhapKho from './NhapKho'

const TT = { paid: 'ok', debt: 'wa', partial: 'bl' }
export default function PhieuNhap() {
  const t = useTimeRange('kt-nhap', { def: 'mo' }), [q, setQ] = useState(''), [ncc, setNcc] = useState(''), [xem, setXem] = useState(null), [nhap, setNhap] = useState(null), [d, tai, hong] = useTai(() => getStockEntries(t.params).then(mang), JSON.stringify(t.params))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(e => (!ncc || (e.supplier_name || '') === ncc) && co(q, e.entry_no, e.supplier_name, e.note, ...e.lines.map(x => x.product_name)))
  const cot = [{ key: 'ma', label: 'Mã phiếu', lock: true, sort: e => e.entry_no, render: e => <button type="button" className="kh-lnk" onClick={() => setXem(e)}>{e.entry_no}</button> }, { key: 'ngay', label: 'Ngày nhập', sort: e => e.date ?? e.created_at, x: e => ngayVN(e.date), render: e => ngayVN(e.date) }, { key: 'ncc', label: 'Nhà cung cấp', sort: e => e.supplier_name, render: e => e.supplier_name || '—' }, { key: 'hang', label: 'Mặt hàng', min: 200, x: e => e.lines.map(x => `${x.product_name} × ${x.qty}`).join(', '), render: e => e.lines.map(x => `${x.product_name} × ${x.qty}`).join(', ') }, tien('tong', 'Tổng tiền', e => e.total_cost), { key: 'tra', label: 'Lúc nhập', sort: e => e.payment_status_display, render: e => <Tag plain tone={TT[e.payment_status]}>{e.payment_status_display}</Tag> }, { key: 'ai', label: 'Người nhập', sort: e => e.created_by_name, render: e => e.created_by_name || '—' }, { key: 'gc', label: 'Ghi chú', hide: true, x: e => e.note, render: e => e.note || '—' }]
  return <Body><HeadActions><Btn p onClick={() => getProducts().then(r => setNhap(mang(r)))}>+ Nhập kho</Btn></HeadActions>
    <Kpis items={[{ label: 'Phiếu nhập trong kỳ', value: rows.length }, { label: 'Tiền hàng', value: vnd(tong(rows, 'total_cost')) }, { label: 'Còn nợ lúc nhập', value: vnd(tong(rows.filter(e => e.payment_status !== 'paid'), 'total_cost')), sub: 'xem số còn nợ thật ở Nợ nhà cung cấp', tone: 'wa' }]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm mã phiếu, hàng" /><TimeFilter t={t} /><Pick all="Mọi nhà cung cấp" value={ncc} onChange={setNcc} options={[...new Set(d.map(e => e.supplier_name).filter(Boolean))].map(x => [x, x])} /></div>
    <Bang ten="phieu-nhap" sort="ngay:desc" columns={cot} rows={rows} empty="Không có phiếu nhập nào trong khoảng này." />
    {nhap && <NhapKho products={nhap} onClose={() => setNhap(null)} onDone={tai} />}
    {xem && <Modal title={`Phiếu nhập ${xem.entry_no}`} width={640} onClose={() => setXem(null)}><div className="kt-o"><span>Ngày nhập<b>{ngayVN(xem.date)}</b></span><span>Nhà cung cấp<b>{xem.supplier_name || '—'}</b></span><span>Người nhập<b>{xem.created_by_name || '—'}</b></span><span>Lúc nhập<b>{xem.payment_status_display}</b></span></div><table className="kt-b"><thead><tr><th>Hàng</th><th>Số lượng</th><th>Giá nhập</th><th>Thành tiền</th></tr></thead><tbody>{xem.lines.map(x => <tr key={x.id}><td>{x.product_name}{x.is_gift && <> <Tag>Tặng</Tag></>}</td><td>{x.qty}</td><td>{vnd(x.cost_price)}</td><td>{vnd(x.is_gift ? 0 : x.qty * x.cost_price)}</td></tr>)}<tr><td colSpan={3}><b>Tổng</b></td><td><b>{vnd(xem.total_cost)}</b></td></tr></tbody></table>{xem.note && <div className="kh-note">{xem.note}</div>}</Modal>}
  </Body>
}
