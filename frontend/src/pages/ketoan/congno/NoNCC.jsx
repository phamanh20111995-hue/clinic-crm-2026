/* Phòng khám còn nợ nhà cung cấp. Trả tiền đi qua Đề xuất chi, chi xong thì nợ tự giảm. */
import { useState } from 'react'
import { getStockEntries, getSupplierDebt, getSupplierPayments } from '../../../api/inventory'
import { Body, Btn, Check, Drawer, Failed, Kpis, Loading, Search, Tag } from '../../../components/khung'
import { Bang, co, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'
import ChiModal from '../modals/ChiModal'

export default function NoNCC() {
  const [q, setQ] = useState(''), [het, setHet] = useState(false), [xem, setXem] = useState(null), [tra, setTra] = useState(null), [d, tai, hong] = useTai(() => getSupplierDebt().then(mang))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const no = d.filter(s => s.debt > 0), rows = d.filter(s => (het || s.debt !== 0) && co(q, s.name, s.phone)), cho = no.flatMap(s => s.waiting)
  const cot = [{ key: 'ten', label: 'Nhà cung cấp', lock: true, sort: s => s.name, render: s => <><button type="button" className="kh-lnk" onClick={() => setXem(s)}>{s.name}</button>{s.phone && <div className="kh-mu kh-sm">{s.phone}</div>}</> }, { key: 'phieu', label: 'Phiếu nhập', num: true, sort: s => s.entries, render: s => s.entries }, tien('nhap', 'Đã nhập', s => s.bought, { render: s => <>{vnd(s.bought)}{s.returned > 0 && <div className="kh-mu kh-sm">trả lại {vnd(s.returned)}</div>}</> }), tien('tra', 'Đã trả', s => s.paid), tien('no', 'Còn phải trả', s => s.debt, { render: s => (s.debt < 0 ? <span className="kh-good">Trả dư {vnd(-s.debt)}</span> : <b className={s.debt ? 'kh-bad' : ''}>{vnd(s.debt)}</b>) }), { key: 'cuoi', label: 'Lần nhập gần nhất', sort: s => s.last, x: s => ngayVN(s.last), render: s => <>{ngayVN(s.last)}<div className="kh-mu kh-sm">{s.last_no}</div></> },
    { key: 'cho', label: 'Đang chờ chi', x: s => s.waiting.map(w => `${w.code} ${w.amount}`).join(', '), render: s => (s.waiting.length ? s.waiting.map(w => <div key={w.code}><Tag plain tone="wa">{w.code}, {vnd(w.amount)}</Tag></div>) : '—') }]
  return <Body>
    <Kpis items={[{ label: 'Còn phải trả', value: vnd(tong(no, 'debt')), sub: `${no.length} nhà cung cấp`, tone: no.length ? 'wa' : '' }, { label: 'Đã lập đề xuất, chờ chi', value: vnd(tong(cho, 'amount')), sub: `${cho.length} đề xuất` }, { label: 'Đã trả từ trước tới nay', value: vnd(tong(d, 'paid')), tone: 'ok' }]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm nhà cung cấp" /><Check checked={het} onChange={setHet}>Hiện cả nơi đã trả hết</Check></div>
    <Bang ten="no-nha-cung-cap" sort="no:desc" columns={cot} rows={rows} empty="Không còn nợ nhà cung cấp nào." actions={s => s.debt > 0 && <Btn s p onClick={() => setTra(s)}>Trả tiền</Btn>} />
    {tra && <ChiModal copy={{ supplier: tra.id, supplier_name: tra.name, title: `Trả tiền hàng ${tra.name}`, amount: Math.max(0, tra.debt - tong(tra.waiting, 'amount')), category: 'vat_tu', payment_method: 'transfer', payee_name: tra.name, payee_phone: tra.phone }} onClose={() => setTra(null)} onDone={() => { setTra(null); tai() }} />}
    {xem && <LichSu s={xem} onClose={() => setXem(null)} />}
  </Body>
}
function LichSu({ s, onClose }) {
  const [d, tai, hong] = useTai(async () => { const [a, b] = await Promise.all([getStockEntries({ supplier: s.id }), getSupplierPayments({ supplier: s.id })]); return { nhap: mang(a).filter(x => x.supplier === s.id), tra: mang(b).filter(x => x.supplier === s.id) } }, s.id)
  return <div className="kh"><Drawer label={`Công nợ ${s.name}`} head={<><h2>{s.name}</h2><Tag plain tone={s.debt > 0 ? 'wa' : 'ok'}>{s.debt > 0 ? `Còn phải trả ${vnd(s.debt)}` : 'Đã trả hết'}</Tag><span className="kh-r" /></>} onClose={onClose}>{hong ? <Failed onRetry={tai} /> : !d ? <Loading /> : <div className="kh-stk">
    <section className="kh-card"><div className="kh-hd"><h3>Phiếu nhập, trả hàng</h3></div><div className="kh-bd"><table className="kt-b"><thead><tr><th>Mã phiếu</th><th>Ngày</th><th>Mặt hàng</th><th>Tổng tiền</th><th>Lúc nhập</th></tr></thead><tbody>{d.nhap.map(e => <tr key={e.id}><td>{e.entry_no}</td><td>{ngayVN(e.date ?? e.created_at)}</td><td>{e.lines.map(x => `${x.product_name ?? ''} × ${x.qty ?? x.quantity ?? ''}`).join(', ')}</td><td>{e.kind === 'tra' ? '−' : ''}{vnd(e.total_cost)}</td><td>{e.kind === 'tra' ? 'Trả hàng lại' : e.payment_status_display}</td></tr>)}</tbody></table></div></section>
    <section className="kh-card"><div className="kh-hd"><h3>Các lần trả sau</h3></div><div className="kh-bd">{d.tra.length ? <table className="kt-b"><thead><tr><th>Ngày</th><th>Hình thức</th><th>Ghi chú</th><th>Số tiền</th></tr></thead><tbody>{d.tra.map(p => <tr key={p.id}><td>{ngayVN(p.date ?? p.created_at)}</td><td>{p.method === 'cash' ? 'Tiền mặt' : 'Chuyển khoản'}</td><td>{p.note || '—'}</td><td>{vnd(p.amount)}</td></tr>)}</tbody></table> : <span className="kh-mu">Chưa trả lần nào sau lúc nhập.</span>}</div></section></div>}</Drawer></div>
}
