/* Form ghi, sửa khiếu nại hoặc góp ý. Mọi màn dùng chung một form. */
import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { anhKN, chonKN, luuKN } from '../../api/khieunai'
import { Btn, Field, Modal, O_LAI, Seg, errText } from '../../components/khung'
import { catalogOptions, useCan, useCatalog } from '../../store/configStore'
import { MUC, Nut, tenBuoi, useHanMuc } from './chung'

/** Gõ tên, số điện thoại để chọn khách; không có hồ sơ thì giữ tên đã gõ. */
function ChonKhach({ khach, ten, onKhach, onTen }) {
  const [ds, setDs] = useState([]), luot = useRef(0)
  useEffect(() => {
    const q = ten.trim(), n = ++luot.current
    if (khach || q.length < 2) { setDs([]); return }
    const t = setTimeout(() => chonKN({ q }).then(r => n === luot.current && setDs(r.data.results)).catch(() => {}), 250)
    return () => clearTimeout(t)
  }, [ten, khach])
  if (khach) return <div className="kh-fx"><b>{khach.name}</b><button type="button" className="kh-lnk kh-sm" onClick={() => onKhach(null)}>Đổi khách</button></div>
  return <><input className="kh-in" autoFocus aria-label="Khách hàng" placeholder="Gõ tên hoặc số điện thoại" maxLength={200} value={ten} onChange={e => onTen(e.target.value)} />
    {ds.length > 0 ? <div className="kh-chip">{ds.map(c => <Btn key={c.id} s onClick={() => onKhach(c)}>{c.name}{c.phone && `, ${c.phone}`}</Btn>)}</div> : ten.trim().length > 1 && <small>Chọn khách ở trên nếu có. Khách chưa có hồ sơ thì giữ nguyên tên đã gõ.</small>}</>
}

/** p: phiếu đang sửa. san: {khach: {id, name}, buoi, kenh, nd}. onDone(phiếu đã lưu). */
export default function GhiKhieuNai({ p, san = {}, onClose, onDone }) {
  const can = useCan(), han = useHanMuc(), lead = can('complaints.assign'), loai = useCatalog('complaint_type'), kenh = useCatalog('complaint_channel')
  const [f, setF] = useState(() => (p ? { kind: p.kind, khach: p.customer, ten: p.contact, buoi: p.visit?.id ?? '', types: p.type_codes, level: p.level, kenh: p.channel, nd: p.content, pt: '' }
    : { kind: 'khieu_nai', khach: san.khach ?? null, ten: '', buoi: san.buoi ?? '', types: [], level: 'vua', kenh: san.kenh ?? 'quay', nd: san.nd ?? '', pt: '' }))
  const [o, setO] = useState(null), [nguoi, setNguoi] = useState([]), [anh, setAnh] = useState([]), set = v => setF(x => ({ ...x, ...v })), kn = f.kind === 'khieu_nai', id = f.khach?.id, daLuu = useRef(null)
  useEffect(() => { setO(null); if (id) chonKN({ customer: id }).then(r => setO(r.data)).catch(() => setO({ visits: [], open: [] })) }, [id])
  useEffect(() => { if (lead && !p) chonKN().then(r => setNguoi(r.data.people)).catch(() => {}) }, [lead, p])
  const urls = useRef(new Map()), url = x => { if (!urls.current.has(x)) urls.current.set(x, URL.createObjectURL(x)); return urls.current.get(x) }
  useEffect(() => { const m = urls.current; return () => m.forEach(u => URL.revokeObjectURL(u)) }, [])
  const chonLoai = l => { const them = l.find(x => !f.types.includes(x)); set({ types: l, ...(them && loai.find(x => x.code === them)?.data.severe && { level: 'nang' }) }) }
  const yk = kn && f.types.some(t => loai.find(x => x.code === t)?.data.doctor), buoi = o?.visits ?? [], dangMo = (o?.open ?? []).filter(x => x.id !== p?.id)
  const luu = async () => {
    const d = { kind: f.kind, customer: id ?? null, contact: id ? '' : f.ten.trim(), appointment: id && f.buoi ? +f.buoi : null, types: kn ? f.types : [], level: f.level, channel: f.kenh, content: f.nd.trim(), ...(f.pt && { assignee: +f.pt }) }
    let r = (await luuKN(daLuu.current ?? p?.id, d)).data
    daLuu.current = r.id
    const con = []
    let loi = ''
    for (const x of anh) { try { r = (await anhKN(r.id, x)).data } catch (e) { con.push(x); loi = errText(e, 'Ảnh không lưu được') } }
    if (con.length) { setAnh(con); toast.error(`Phiếu đã lưu, còn ${con.length} ảnh chưa lên: ${loi}`, { duration: 7000 }); return O_LAI }
    toast.success(p ? 'Đã lưu' : !kn ? `Đã ghi góp ý ${r.code}` : f.level === 'nang' ? `Đã ghi ${r.code}, báo Lead CSKH, Quản lý, Chủ doanh nghiệp` : `Đã ghi ${r.code}, báo Lead CSKH`)
    onDone?.(r)
  }
  return <Modal title={p ? `Sửa ${p.code}` : kn ? 'Ghi khiếu nại' : 'Ghi góp ý'} width={680} onClose={() => { if (daLuu.current && !p) onDone?.({ id: daLuu.current }); onClose() }} onSubmit={luu} ready={!!((id || f.ten.trim()) && f.nd.trim() && (!kn || f.types.length))}>
    {!p?.offers?.length && <Seg label="Khiếu nại hay góp ý" value={f.kind} onChange={kind => set({ kind })} options={[['khieu_nai', 'Khiếu nại'], ['gop_y', 'Góp ý']]} />}
    <div className="kh-g2"><div className="kh-f"><span>Khách hàng<em> *</em></span><ChonKhach khach={f.khach} ten={f.ten} onTen={ten => set({ ten })} onKhach={khach => set({ khach, buoi: '' })} /></div>
      <Field label="Buổi liên quan"><select className="kh-in" value={f.buoi} disabled={!id} onChange={e => set({ buoi: e.target.value })}><option value="">Không gắn buổi</option>{f.buoi && !buoi.some(v => v.id === +f.buoi) && <option value={f.buoi}>{p?.visit ? tenBuoi(p.visit) : 'Đang tải…'}</option>}{buoi.map(v => <option key={v.id} value={v.id}>{tenBuoi(v)}{v.people.length > 0 && `, ${v.people.join(', ')}`}</option>)}</select></Field></div>
    {dangMo.length > 0 && <div className="kh-note wa">Khách đang có phiếu chưa xong: {dangMo.map(x => x.code).join(', ')}. Cùng một việc thì ghi tiếp vào phiếu đó.</div>}
    {kn && <><div className="kh-f"><span>Loại, chọn được nhiều<em> *</em></span><Nut many label="Loại khiếu nại" value={f.types} onChange={chonLoai} options={loai.filter(x => x.is_active || f.types.includes(x.code)).map(x => [x.code, x.name])} /></div>
      <div className="kh-f"><span>Mức độ<em> *</em></span><Seg label="Mức độ" value={f.level} onChange={level => set({ level })} options={Object.entries(MUC).map(([k, x]) => [k, x[0]])} /><small>Hạn xử lý {han[f.level]} ngày{f.level === 'nang' ? ', báo Chủ doanh nghiệp và Quản lý ngay' : ''}.</small></div></>}
    <Field label="Khách nói gì" need><textarea className="kh-in" rows={3} maxLength={4000} value={f.nd} onChange={e => set({ nd: e.target.value })} /></Field>
    <div className="kh-g2"><Field label="Kênh tiếp nhận"><select className="kh-in" value={f.kenh} onChange={e => set({ kenh: e.target.value })}><option value="">Chưa rõ</option>{catalogOptions(kenh, f.kenh).map(x => <option key={x.value} value={x.value}>{x.label}</option>)}</select></Field>
      {kn && !p && lead && <Field label="Phụ trách"><select className="kh-in" value={f.pt} onChange={e => set({ pt: e.target.value })}><option value="">Giao sau</option>{nguoi.map(u => <option key={u.id} value={u.id}>{u.name}, đang giữ {u.held}</option>)}</select></Field>}</div>
    {id && <div className="kh-f"><span>Ảnh khách gửi</span><div className="kn-a">{anh.map((x, i) => <span key={`${x.name}${i}`}><img src={url(x)} alt={x.name} /><button type="button" aria-label={`Bỏ ${x.name}`} onClick={() => setAnh(anh.filter(y => y !== x))}>✕</button></span>)}
      <label className="kh-btn">Thêm ảnh<input type="file" accept="image/*,.heic" multiple hidden aria-label="Thêm ảnh" onChange={e => { setAnh([...anh, ...e.target.files]); e.target.value = '' }} /></label></div><small>Ảnh vào luôn hồ sơ khách, gắn buổi đã chọn.</small></div>}
    {yk && <div className="kh-note">Loại này thuộc chuyên môn nên tự xin ý kiến bác sĩ điều trị.</div>}
    {kn && !lead && !p && <div className="kh-mu">Lưu xong Lead CSKH nhận và giao người xử lý.</div>}
  </Modal>
}
