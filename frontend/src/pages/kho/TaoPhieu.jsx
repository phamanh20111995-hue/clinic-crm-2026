/* Lập phiếu: nhập, xuất dùng, chuyển kho, huỷ, trả nhà cung cấp. Sửa phiếu nhập mở đúng form này. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconX } from '@tabler/icons-react'
import { getDeNghiMua, getProducts, getSuppliers, getTon, kemFile, lamPhieu, lapPhieu, saveSupplier } from '../../api/inventory'
import { Btn, Check, Field, Modal, errText } from '../../components/khung'
import { catalogOptions, useCan, useCatalog, useSetting } from '../../store/configStore'
import { Tien, homNay, mang, ngayVN, vnd } from '../ketoan/chung'
import { LOAI, sl, useKho } from './chung'

const NUT = { nhap: 'Nhập kho', xuat: 'Xuất kho', chuyen: 'Gửi hàng đi', huy: 'Gửi duyệt', tra: 'Gửi duyệt' }
const dongMoi = v => ({ k: Math.random(), product: '', qty: '', pack: false, lot: '', expiry: '', cost: 0, gift: false, pick: '', ...v })

/** loai. san: {clinic, lines: [{product, qty}], request, supplier}. cu: phiếu nhập đang sửa. */
export default function TaoPhieu({ loai, san = {}, cu, onClose, onDone }) {
  const kho = useKho(), can = useCan(), vao = loai === 'nhap' || loai === 'dau', chonLo = !useSetting('stock.fefo', true) || loai === 'huy' || loai === 'tra', phaiDuyet = useSetting('stock.approve_out', true)
  const lyDo = useCatalog(loai === 'xuat' ? 'stock_use' : 'stock_scrap'), [hang, setHang] = useState(null), [ton, setTon] = useState({}), [ncc, setNcc] = useState([]), [dn, setDn] = useState([]), [files, setFiles] = useState([]), [hong, setHong] = useState('')
  const [f, setF] = useState(() => ({ clinic: cu?.clinic ?? san.clinic ?? kho.home ?? '', to: '', supplier: String(cu?.supplier ?? san.supplier ?? ''), moi: '', request: san.request ?? '', reason: '', tra: cu?.pay || 'debt', paid: 0, cach: 'transfer', date: cu?.date ?? homNay(), note: cu?.note ?? san.note ?? '', why: '' }))
  const [l, setL] = useState(() => (cu ? cu.lines.map(x => dongMoi({ product: x.product, qty: x.qty, lot: x.lot, expiry: x.expiry ?? '', cost: x.cost ?? 0, gift: x.gift })) : san.lines?.map(x => dongMoi(x)) ?? [dongMoi()]))
  const set = v => setF(o => ({ ...o, ...v })), dong = (k, v) => setL(a => a.map(x => (x.k === k ? { ...x, ...v } : x)))
  useEffect(() => { getProducts().then(r => setHang(mang(r))).catch(e => setHong(errText(e, 'Không tải được danh sách hàng'))); getSuppliers().then(r => setNcc(mang(r))).catch(() => {}) }, [])
  useEffect(() => { if (f.clinic && !vao) getTon({ clinic: f.clinic }).then(r => setTon(Object.fromEntries(r.data.rows.map(x => [x.id, x])))).catch(() => {}) }, [f.clinic, vao])
  useEffect(() => { if (loai === 'nhap' && !cu && f.clinic) getDeNghiMua({ clinic: f.clinic }).then(r => setDn(r.data.filter(x => x.status !== 'cho_duyet'))).catch(() => {}) }, [f.clinic, loai, cu])
  const sp = id => hang?.find(p => String(p.id) === String(id)), he = x => (x.pack ? sp(x.product)?.pack_size ?? 1 : 1)
  // huỷ, trả thì lấy được cả lô quá hạn; xuất dùng, chuyển kho thì không
  const con = x => { const t = ton[x.product]; if (!t) return 0; const lo = t.lots.find(y => String(y.id) === x.pick); return lo ? lo.qty : loai === 'huy' || loai === 'tra' ? t.qty : t.good }
  const canLo = x => vao && sp(x.product)?.track_lot && !(x.lot.trim() && x.expiry)
  const cung = id => l.filter(x => String(x.product) === String(id) && !x.pick).reduce((n, x) => n + Number(x.qty || 0) * he(x), 0)
  const qua = x => !vao && x.product && (x.pick ? Number(x.qty) : cung(x.product)) * (x.pick ? he(x) : 1) > con(x)
  const tong = l.reduce((n, x) => n + (x.gift ? 0 : Number(x.qty || 0) * x.cost), 0), du = l.length > 0 && l.every(x => x.product && Number(x.qty) > 0 && !canLo(x) && !qua(x))
  const coNcc = f.supplier && (f.supplier !== 'moi' || f.moi.trim())
  const ok = !!hang && du && f.clinic && (vao ? loai === 'dau' || ((f.tra === 'paid' || coNcc) && f.date && f.date <= homNay()) : loai === 'chuyen' ? f.to : f.reason) && (loai !== 'tra' || coNcc) && (f.supplier !== 'moi' || f.moi.trim()) && (cu || f.tra !== 'partial' || (f.paid > 0 && f.paid < tong)) && (!cu || f.why.trim())
  const chonDN = id => { const d = dn.find(x => String(x.id) === id); set({ request: id, ...(d?.supplier && { supplier: String(d.supplier) }) }); if (d) setL(d.lines.map(x => dongMoi({ product: x.product, qty: x.qty, cost: Number(sp(x.product)?.cost_price ?? 0) }))) }
  const luu = async () => {
    let supplier = f.supplier && f.supplier !== 'moi' ? Number(f.supplier) : null
    if (f.supplier === 'moi') { supplier = (await saveSupplier(null, { name: f.moi.trim() })).data.id; setNcc(a => [...a, { id: supplier, name: f.moi.trim() }]); set({ supplier: String(supplier) }) }
    const lines = l.map(x => { const t = !vao && ton[x.product]?.lots.find(y => String(y.id) === x.pick); return { product: Number(x.product), qty: Number(x.qty), pack: x.pack, ...(vao ? { lot: x.lot.trim(), expiry: x.expiry || null, cost_price: x.gift ? 0 : x.cost, is_gift: x.gift } : t ? { lot: t.code, expiry: t.expiry } : {}) } })
    const data = { kind: loai, clinic: Number(f.clinic), supplier, lines, note: f.note.trim(), ...(vao && { date: f.date, payment_status: f.tra, request: f.request ? Number(f.request) : undefined, paid: f.paid, pay_method: f.cach }), ...(loai === 'chuyen' && { to_clinic: Number(f.to) }), ...(f.reason && { reason: f.reason }) }
    const r = cu ? await lamPhieu(cu.id, 'edit', { ...data, why: f.why.trim() }) : await lapPhieu(data)
    toast.success({ done: cu ? 'Đã sửa phiếu, kho đổi theo phần chênh' : `Đã lưu ${r.data.code}`, moving: 'Hàng đang đi đường, đã báo kho nhận', pending: 'Đã gửi duyệt. Duyệt xong mới trừ kho' }[r.data.status] ?? 'Đã lưu')
    if (files.length) await kemFile(r.data.id, files).catch(e => toast.error(`${r.data.code} đã lưu, nhưng chưa đính kèm được file: ${errText(e)}`, { duration: 7000 }))
    onDone(r.data)
  }
  return <Modal title={cu ? `Sửa ${cu.code}` : LOAI[loai][0]} width={vao ? 1040 : 780} submitText={cu ? 'Lưu' : (loai === 'huy' || loai === 'tra') && !phaiDuyet ? 'Lưu, trừ kho' : NUT[loai] ?? 'Lưu'} ready={!!ok} onClose={onClose} onSubmit={luu}>
    {hong && <div className="kh-note wa">{hong}</div>}
    <div className="kh-g2"><Field label="Kho" need><select className="kh-in" disabled={!!cu || kho.clinics.length < 2} value={f.clinic} onChange={e => set({ clinic: e.target.value, request: '' })}>{kho.clinics.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
      {(loai === 'nhap' || loai === 'tra') && <Field label="Nhà cung cấp" need={loai === 'tra' || f.tra !== 'paid'}><select className="kh-in" value={f.supplier} onChange={e => set({ supplier: e.target.value })}><option value="">Chọn nhà cung cấp</option>{ncc.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}{loai === 'nhap' && can('inventory.manage') && <option value="moi">+ Nhà cung cấp mới</option>}</select></Field>}
      {f.supplier === 'moi' && <Field label="Tên nhà cung cấp mới" need><input className="kh-in" maxLength={200} value={f.moi} onChange={e => set({ moi: e.target.value })} /></Field>}
      {loai === 'chuyen' && <Field label="Chuyển tới" need><select className="kh-in" value={f.to} onChange={e => set({ to: e.target.value })}><option value="">Chọn cơ sở nhận</option>{kho.all.filter(c => String(c.id) !== String(f.clinic)).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>}
      {!vao && loai !== 'chuyen' && <Field label="Lý do" need><select className="kh-in" value={f.reason} onChange={e => set({ reason: e.target.value })}><option value="">Chọn lý do</option>{catalogOptions(lyDo).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Field>}
      {vao && <Field label="Ngày" need><input type="date" className="kh-in" max={homNay()} value={f.date} onChange={e => set({ date: e.target.value })} /></Field>}
      {dn.length > 0 && <Field label="Theo đề nghị mua" help="Chọn thì hàng và số lượng điền sẵn."><select className="kh-in" value={f.request} onChange={e => chonDN(e.target.value)}><option value="">Không theo đề nghị nào</option>{dn.map(d => <option key={d.id} value={d.id}>{d.code}, {d.title}</option>)}</select></Field>}</div>
    <div style={{ overflowX: 'auto' }}><table className="ko-p" style={{ minWidth: vao ? 900 : 560 }}><thead><tr><th>Hàng</th><th>Số lượng</th>{vao ? <><th>Số lô</th><th>Hạn dùng</th><th>Giá nhập</th><th>Tặng</th><th className="n">Thành tiền</th></> : <>{chonLo && <th>Lô</th>}<th>Trong kho</th></>}<th /></tr></thead>
      <tbody>{l.map((x, i) => { const p = sp(x.product), n = `dòng ${i + 1}`, t = ton[x.product]; return <tr key={x.k}>
        <td style={{ minWidth: 200 }}><select className="kh-in" aria-label={`Hàng ${n}`} value={x.product} onChange={e => { const q = sp(e.target.value); dong(x.k, { product: e.target.value, pack: false, pick: '', cost: Number(q?.cost_price ?? 0) }) }}><option value="">{hang ? 'Chọn hàng' : 'Đang tải…'}</option>{hang?.filter(q => q.is_active || String(q.id) === String(x.product)).map(q => <option key={q.id} value={q.id}>{q.name}{q.sku && ` (${q.sku})`}</option>)}</select></td>
        <td><div className="ko-sl"><input type="number" min="1" className="kh-in" aria-label={`Số lượng ${n}`} value={x.qty} onChange={e => dong(x.k, { qty: e.target.value })} />{p?.pack_unit ? <select className="kh-in w0" aria-label={`Đơn vị ${n}`} value={x.pack ? 1 : 0} onChange={e => { const g = e.target.value === '1'; dong(x.k, { pack: g, cost: Math.round(g ? x.cost * p.pack_size : x.cost / p.pack_size) }) }}><option value={0}>{p.unit}</option><option value={1}>{p.pack_unit} ({sl(p.pack_size)} {p.unit.toLowerCase()})</option></select> : p?.unit}</div></td>
        {vao ? <><td><input className="kh-in" style={{ width: 110 }} maxLength={40} aria-label={`Số lô ${n}`} placeholder={p?.track_lot ? 'bắt buộc' : ''} value={x.lot} onChange={e => dong(x.k, { lot: e.target.value })} /></td><td><input type="date" className="kh-in" aria-label={`Hạn dùng ${n}`} value={x.expiry} onChange={e => dong(x.k, { expiry: e.target.value })} />{x.expiry && x.expiry < homNay() && <div className="kh-bad kh-sm">đã quá hạn</div>}</td>
          <td style={{ width: 130 }}><Tien aria-label={`Giá nhập ${n}`} disabled={x.gift} value={x.gift ? 0 : x.cost} onChange={cost => dong(x.k, { cost })} /></td><td><Check checked={x.gift} onChange={gift => dong(x.k, { gift })}><span className="sr-only">Hàng tặng {n}</span></Check></td><td className="n">{vnd(x.gift ? 0 : Number(x.qty || 0) * x.cost)}</td></>
          : <>{chonLo && <td><select className="kh-in" aria-label={`Lô ${n}`} value={x.pick} onChange={e => dong(x.k, { pick: e.target.value })}><option value="">{loai === 'huy' || loai === 'tra' ? 'Lô hết hạn trước' : 'Lô nhập trước'}</option>{t?.lots.map(y => <option key={y.id} value={y.id}>{y.code || 'Không có lô'}{y.expiry && `, hạn ${ngayVN(y.expiry)}`}, còn {sl(y.qty)}</option>)}</select></td>}<td className={qua(x) ? 'kh-bad' : 'kh-mu'}>{x.product ? `còn ${sl(con(x))} ${p?.unit?.toLowerCase() ?? ''}${!chonLo ? ', lô gần hết hạn ra trước' : ''}` : ''}</td></>}
        <td><button type="button" className="kh-ic" aria-label={`Bỏ ${n}`} disabled={l.length < 2} onClick={() => setL(a => a.filter(y => y.k !== x.k))}><IconX size={16} /></button></td></tr> })}</tbody></table></div>
    <div className="kh-fx"><Btn s onClick={() => setL(a => [...a, dongMoi()])}>+ Thêm dòng</Btn>{vao && <span className="kh-r">Tổng tiền hàng <b>{vnd(tong)}</b></span>}</div>
    <div className="kh-g2">{loai === 'nhap' && <Field label="Trả tiền"><select className="kh-in" value={f.tra} onChange={e => set({ tra: e.target.value })}><option value="debt">Còn nợ nhà cung cấp</option><option value="partial">Đã trả một phần</option><option value="paid">Đã trả đủ</option></select></Field>}
      {loai === 'nhap' && !cu && f.tra === 'partial' && <><Field label="Đã trả" need><Tien value={f.paid} onChange={paid => set({ paid })} /></Field><Field label="Trả bằng"><select className="kh-in" value={f.cach} onChange={e => set({ cach: e.target.value })}><option value="transfer">Chuyển khoản</option><option value="cash">Tiền mặt</option></select></Field></>}
      <Field label="Ghi chú"><input className="kh-in" maxLength={1000} value={f.note} onChange={e => set({ note: e.target.value })} /></Field>
      {cu && <Field label="Vì sao sửa" need><input className="kh-in" maxLength={255} value={f.why} onChange={e => set({ why: e.target.value })} /></Field>}
      <Field label="Ảnh, file" help={vao ? 'Hoá đơn, biên bản giao hàng.' : 'Ảnh hàng, biên bản.'}><input type="file" multiple className="kh-in" accept="image/*,.pdf,.xlsx,.xls,.docx,.doc" onChange={e => setFiles([...e.target.files])} /></Field></div>
    {(loai === 'huy' || loai === 'tra') && phaiDuyet && <div className="kh-note">Người duyệt đồng ý thì mới trừ kho.{loai === 'tra' && ' Công nợ nhà cung cấp giảm theo giá đã nhập.'}</div>}
    {loai === 'chuyen' && <div className="kh-note">Lưu là hàng rời kho gửi, trạng thái Đang đi đường. Kho nhận đếm rồi bấm Nhận hàng thì mới cộng vào kho nhận.</div>}
    {cu && <div className="kh-note">Kho chỉ đổi phần chênh. Số cũ vẫn xem được trong lịch sử phiếu.</div>}
  </Modal>
}
