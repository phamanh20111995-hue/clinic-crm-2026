/* Các hộp thoại của Ảnh khách: tải lên, sửa, đánh dấu, xoá, chuyển khách, thùng rác, mã chụp bằng điện thoại. */
import { useEffect, useMemo, useRef, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import toast from 'react-hot-toast'
import { getAnh, getThungRac, nhieuAnh, suaAnh, taiAnh, taoMaChup } from '../../api/anh'
import { searchCustomers } from '../../api/customerDetail'
import { Btn, Empty, Failed, Field, Loading, Modal, Seg, Tag, errText, showErr } from '../../components/khung'
import { catalogOptions, useCatalog, useSetting } from '../../store/configStore'
import { dmy } from '../../utils/timeRange'
import { gio, ngay } from '../lich/chung'
import { tenVung } from '../kham/sodo'
import { LopDau, loaiOpt, nang, ngayChup, soDo, tenAnh, useCo } from './chung'

export const ACCEPT = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,video/mp4,video/quicktime,video/webm'
export const tenBuoi = b => `${b.no ? `Buổi ${b.no}, ` : ''}${b.names}, ${dmy(ngay(b.at))}`
export const useGoc = nay => { const l = useCatalog('photo_angle'); return catalogOptions(l, nay).map(o => [o.value, o.label]) }
export const O = ({ label, value, onChange, options, trong }) => <select className="kh-in" aria-label={label} value={value ?? ''} onChange={e => onChange(e.target.value)}>{trong != null && <option value="">{trong}</option>}{options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>

/** Ô kéo thả, dán, hoặc bấm chọn nhiều tệp. */
export function ChonTep({ onChon, children }) {
  const [on, setOn] = useState(false), nhan = fs => { const l = [...fs]; if (l.length) onChon(l) }, dan = useRef(nhan)
  dan.current = nhan
  useEffect(() => { const f = e => { const l = [...(e.clipboardData?.files ?? [])].filter(x => /^(image|video)\//.test(x.type)); if (l.length) { e.preventDefault(); dan.current(l) } }; document.addEventListener('paste', f); return () => document.removeEventListener('paste', f) }, [])
  return <label className={`an-tha${on ? ' on' : ''}`} onDragOver={e => { e.preventDefault(); setOn(true) }} onDragLeave={() => setOn(false)} onDrop={e => { e.preventDefault(); setOn(false); nhan(e.dataTransfer.files) }}>
    <input type="file" multiple accept={ACCEPT} aria-label="Chọn ảnh, video" onChange={e => { nhan(e.target.files); e.target.value = '' }} />{children}</label>
}

/** Tải từng tệp một. Trả các tệp hỏng để thử lại. */
export async function taiLoat(fs, them, bao) {
  const hong = []; let loi = null
  for (let i = 0; i < fs.length; i++) { bao?.(i, 0); try { await taiAnh({ file: fs[i], ...them(fs[i], i) }, e => e.total && bao?.(i, Math.round(e.loaded / e.total * 100))) } catch (e) { hong.push(fs[i]); loi = e } }
  bao?.(null)
  return [hong, loi]
}

/** tin: mở sẵn là ảnh khách gửi qua tin nhắn. buoi: gắn sẵn vào buổi này. */
export function TaiLen({ khach, buoi, visits, tin, onClose, onDone }) {
  const max = useSetting('photo.max_image', 20), maxV = useSetting('photo.max_video', 200), goc = useGoc()
  const [fs, setFs] = useState([]), [f, setF] = useState(() => ({ source: tin ? 'tin' : 'tai', image_type: tin ? 'tinh_trang' : buoi && !visits.find(b => b.id === buoi)?.no ? 'soi' : 'sau', appointment: !tin && buoi ? String(buoi) : '', angle: '', notes: '' })), [i, setI] = useState(null), [pt, setPt] = useState(0), set = v => setF(o => ({ ...o, ...v }))
  const url = useMemo(() => fs.map(x => (/^image\/(?!hei)/.test(x.type) ? URL.createObjectURL(x) : '')), [fs])
  useEffect(() => () => url.forEach(u => u && URL.revokeObjectURL(u)), [url])
  const luu = async () => {
    const n = fs.length, [hong, loi] = await taiLoat(fs, () => ({ customer: khach, ...f }), (k, p) => { setI(k); setPt(p ?? 0) })
    if (hong.length < n) { toast.success(`Đã tải ${n - hong.length} tệp`); onDone() }
    if (hong.length) { setFs(hong); throw loi }
  }
  return <Modal title="Tải ảnh, video" submitText={i != null ? `Đang tải ${i + 1}/${fs.length}, ${pt}%` : fs.length ? `Tải lên ${fs.length} tệp` : 'Tải lên'} ready={fs.length > 0} onClose={onClose} onSubmit={luu}>
    <ChonTep onChon={l => setFs(o => [...o, ...l])}>Kéo ảnh, video vào đây, dán ảnh đã chép từ Zalo, hoặc bấm để chọn<br /><small>Ảnh tối đa {max} MB, video tối đa {maxV} MB. Giữ nguyên bản gốc, không nén.</small></ChonTep>
    {fs.length > 0 && <div className="an-a ba" style={{ gridTemplateColumns: 'repeat(auto-fill,minmax(92px,1fr))' }}>{fs.map((x, k) => <div key={k} className="an-o" title={x.name}>{url[k] ? <img src={url[k]} alt={x.name} /> : <i className="vd">{/hei[cf]$/i.test(x.name) ? 'Ảnh iPhone' : 'Video'}</i>}<button type="button" className="kh-ic" style={{ position: 'absolute', right: 3, top: 3 }} aria-label={`Bỏ ${x.name}`} onClick={() => setFs(fs.filter((_, j) => j !== k))}>✕</button></div>)}</div>}
    <Field label="Ảnh có từ đâu"><Seg label="Ảnh có từ đâu" value={f.source} onChange={source => set(source === 'tin' ? { source, image_type: 'tinh_trang', appointment: '' } : { source, appointment: buoi ? String(buoi) : f.appointment })} options={[['tin', 'Khách gửi qua tin nhắn'], ['tai', 'Chụp tại cơ sở']]} /></Field>
    <div className="kh-g2"><Field label="Loại"><O label="Loại ảnh" value={f.image_type} onChange={image_type => set({ image_type })} options={loaiOpt} /></Field>
      <Field label="Góc chụp" help={fs.length > 1 ? 'Nhiều ảnh khác góc thì để trống, sửa từng ảnh sau.' : undefined}><O label="Góc chụp" value={f.angle} onChange={angle => set({ angle })} options={goc} trong="Chưa chọn" /></Field></div>
    {f.source !== 'tin' && <Field label="Gắn vào buổi"><O label="Buổi" value={f.appointment} onChange={appointment => set({ appointment })} options={visits.map(b => [b.id, tenBuoi(b)])} trong="Không gắn buổi" /></Field>}
    <Field label="Ghi chú"><input className="kh-in" maxLength={1000} value={f.notes} onChange={e => set({ notes: e.target.value })} /></Field>
  </Modal>
}

export function SuaAnh({ a, visits, onClose, onDone, onChuyen }) {
  const goc = useGoc(a.angle), [f, setF] = useState({ image_type: a.type, angle: a.angle, zone: a.zone, notes: a.notes, appointment: a.appointment ?? '' }), set = v => setF(o => ({ ...o, ...v }))
  return <Modal title="Sửa ảnh" onClose={onClose} width={640} alt={onChuyen && ['Chuyển sang khách khác', async () => { onChuyen(a) }, true]} onSubmit={async () => { await suaAnh(a.id, { ...f, appointment: f.appointment ? +f.appointment : null }); toast.success('Đã lưu'); onDone() }}>
    <div className="kh-fx" style={{ alignItems: 'flex-start', flexWrap: 'nowrap' }}><div style={{ width: 130, flex: 'none' }}><div className="an-o" style={{ cursor: 'default' }}><img src={a.thumb} alt="" hidden={a.media === 'video'} />{a.media === 'video' && <i className="vd">Video</i>}</div></div>
      <div className="kh-stk" style={{ flex: 1, minWidth: 0 }}><div className="kh-g2"><Field label="Loại"><O label="Loại" value={f.image_type} onChange={image_type => set({ image_type })} options={loaiOpt} /></Field><Field label="Góc chụp"><O label="Góc chụp" value={f.angle} onChange={angle => set({ angle })} options={goc} trong="Chưa chọn" /></Field></div>
        <Vung value={f.zone} onChange={zone => set({ zone })} />
        <Field label="Buổi"><O label="Buổi" value={f.appointment} onChange={appointment => set({ appointment })} options={visits.map(b => [b.id, tenBuoi(b)])} trong="Không gắn buổi" /></Field>
        <Field label="Ghi chú"><input className="kh-in" maxLength={1000} value={f.notes} onChange={e => set({ notes: e.target.value })} /></Field>
        <div className="kh-mu kh-sm">{a.by || 'Khách'} đưa lên {gio(a.uploaded_at)} {dmy(ngay(a.uploaded_at))}, chụp {gio(a.taken_at)} {ngayChup(a)}{a.file_name && `, tệp ${a.file_name}`}. {a.size > 0 && `Bản gốc ${nang(a.size)}${a.whole ? ', giữ nguyên' : ''}${a.drive ? ', đã có trên Google Drive' : ''}.`}</div></div></div>
  </Modal>
}
export const Vung = ({ value, onChange }) => <Field label="Vùng" help="Chọn vùng có sẵn trên sơ đồ hoặc gõ tên khác."><input className="kh-in" list="an-vung" maxLength={80} value={value} placeholder="Ví dụ: Má trái" onChange={e => onChange(e.target.value)} /><datalist id="an-vung">{tenVung.map(v => <option key={v} value={v} />)}</datalist></Field>
export function GanVung({ ids, onClose, onDone }) {
  const [z, setZ] = useState('')
  return <Modal title={`Gắn vùng cho ${ids.length} ảnh`} width={440} ready={!!z.trim()} onClose={onClose} onSubmit={async () => { await nhieuAnh(ids, 'zone', { zone: z.trim() }); toast.success('Đã gắn vùng'); onDone() }}><Vung value={z} onChange={setZ} /></Modal>
}
export function XoaAnh({ ids, onClose, onDone }) {
  const [v, setV] = useState(''), n = useSetting('photo.trash_days', 30)
  return <Modal title={`Xoá ${ids.length} ảnh?`} danger submitText="Xoá" width={460} ready={!!v.trim()} onClose={onClose} onSubmit={async () => { await nhieuAnh(ids, 'delete', { reason: v.trim() }); toast.success(`Đã chuyển ${ids.length} ảnh vào thùng rác`); onDone() }}><div className="kh-note wa">Ảnh nằm thùng rác {n} ngày rồi mới mất hẳn.</div><Field label="Lý do" need><input autoFocus className="kh-in" maxLength={255} value={v} onChange={e => setV(e.target.value)} /></Field></Modal>
}

/** Gõ tên hoặc số điện thoại, chọn một khách. */
export function TimKhach({ value, onChange }) {
  const [q, setQ] = useState(''), [l, setL] = useState([])
  useEffect(() => { if (q.trim().length < 2) { setL([]); return } let con = true; const h = setTimeout(() => searchCustomers(q.trim()).then(r => con && setL(r.data.results ?? r.data)).catch(() => con && setL([])), 250); return () => { con = false; clearTimeout(h) } }, [q])
  if (value) return <div className="kh-fx"><b>{value.full_name}</b><span className="kh-mu">{value.phone}</span><Btn s onClick={() => onChange(null)}>Chọn khách khác</Btn></div>
  return <div className="kh-stk" style={{ gap: 6 }}><input className="kh-in" aria-label="Tìm khách" placeholder="Gõ tên hoặc số điện thoại" value={q} onChange={e => setQ(e.target.value)} />{l.map(c => <button type="button" key={c.id} className="an-s kh" style={{ width: '100%' }} onClick={() => onChange(c)}><b>{c.full_name}</b><span className="kh-mu">{c.phone}</span></button>)}{q.trim().length > 1 && !l.length && <span className="kh-mu kh-sm">Không có khách khớp.</span>}</div>
}
export function ChuyenKhach({ ids, onClose, onDone }) {
  const [c, setC] = useState(null), [v, setV] = useState('')
  return <Modal title="Chuyển sang khách khác" submitText="Chuyển" width={480} ready={!!c && !!v.trim()} onClose={onClose} onSubmit={async () => { await nhieuAnh(ids, 'move', { customer: c.id, reason: v.trim() }); toast.success(`Đã chuyển sang ${c.full_name}`); onDone() }}>
    <Field label="Ảnh này của khách" need><TimKhach value={c} onChange={setC} /></Field><Field label="Lý do" need help="Việc chuyển được ghi vào nhật ký."><input className="kh-in" maxLength={255} value={v} placeholder="Ví dụ: chọn nhầm khách" onChange={e => setV(e.target.value)} /></Field></Modal>
}
export function ThungRac({ khach, onClose, onDone }) {
  const [l, setL] = useState(null), n = useSetting('photo.trash_days', 30), tai = () => getThungRac(khach).then(r => setL(r.data)).catch(() => setL(false))
  useEffect(() => { tai() }, [khach])
  return <Modal title="Thùng rác" onClose={onClose}><div className="kh-mu">Quá {n} ngày thì ảnh mất hẳn.</div>{l === false ? <Failed onRetry={tai} /> : !l ? <Loading /> : !l.length ? <Empty title="Thùng rác trống" /> : l.map(a => <div key={a.id} className="kh-row"><div style={{ width: 54, flex: 'none' }}><div className="an-o">{a.media === 'video' ? <i className="vd">Video</i> : <img src={a.thumb} alt="" />}</div></div><span className="g"><b>{tenAnh(a)}</b><div className="kh-mu kh-sm">{a.deleted_by} xoá {gio(a.deleted_at)} {dmy(ngay(a.deleted_at))}: {a.delete_reason}</div></span><Btn s onClick={() => nhieuAnh([a.id], 'restore').then(() => { toast.success('Đã khôi phục'); tai(); onDone() }).catch(showErr)}>Khôi phục</Btn></div>)}</Modal>
}

const CONG = [['khoanh', 'Khoanh vùng'], ['ghim', 'Ghim ghi chú'], ['chuan', 'Đoạn chuẩn'], ['thuoc', 'Thước đo'], ['che', 'Che']], TEN = Object.fromEntries(CONG)
/** Đánh dấu: kéo trên ảnh để vẽ, ảnh gốc giữ nguyên. */
export function DanhDau({ a, cong: c0 = 'khoanh', onClose, onDone }) {
  const [m, setM] = useState(a.marks), [cong, setCong] = useState(c0), [ve, setVe] = useState(null), svg = useRef(null), co = useCo(a), nen = { khoanh: 'Kéo trên ảnh để khoanh.', ghim: 'Bấm vào chỗ cần ghi chú.', chuan: 'Kéo dọc theo vật đã biết độ dài, ví dụ thước dán cạnh vùng da, rồi điền số mm.', thuoc: 'Kéo từ đầu này tới đầu kia. Cần có đoạn chuẩn mới ra số mm.', che: 'Kéo để che mắt hoặc chỗ không muốn lộ.' }[cong]
  const vt = e => { const r = svg.current.getBoundingClientRect(), s = Math.min(r.width / co[0], r.height / co[1]), w = co[0] * s, h = co[1] * s, k = v => Math.round(Math.max(0, Math.min(100, v)) * 100) / 100; return [k((e.clientX - r.left - (r.width - w) / 2) / w * 100), k((e.clientY - r.top - (r.height - h) / 2) / h * 100)] }
  const hinh = ([x, y], [x2, y2]) => (cong === 'khoanh' || cong === 'che' ? { k: cong, x: Math.min(x, x2), y: Math.min(y, y2), w: Math.abs(x2 - x), h: Math.abs(y2 - y), t: '' } : { k: cong, x, y, x2, y2, t: '', ...(cong === 'chuan' && { mm: 10 }) })
  const xuong = e => { if (!co) return; const p = vt(e); if (cong === 'ghim') return setM([...m, { k: 'ghim', x: p[0], y: p[1], t: '' }]); e.currentTarget.setPointerCapture(e.pointerId); setVe([p, p]) }
  const tha = () => { if (!ve) return; const n = hinh(...ve); setVe(null); if (Math.hypot(ve[1][0] - ve[0][0], ve[1][1] - ve[0][1]) < 1.5) return; setM(cong === 'chuan' ? [...m.filter(x => x.k !== 'chuan'), n] : [...m, n]) }
  const doi = (i, v) => setM(m.map((x, k) => (k === i ? { ...x, ...v } : x))), xem = ve ? [...m, hinh(...ve)] : m
  return <Modal title="Đánh dấu trên ảnh" width={980} ready={!!co && !m.some(x => x.k === 'chuan' && !(x.mm > 0))} onClose={onClose} onSubmit={async () => { await suaAnh(a.id, { marks: m }); toast.success('Đã lưu đánh dấu'); onDone() }}>
    <div className="kh-fx"><Seg label="Công cụ" value={cong} onChange={setCong} options={CONG} /><span className="kh-r"><Btn s disabled={!m.length} onClick={() => setM(m.slice(0, -1))}>Hoàn tác</Btn></span></div>
    <div className="an-dd"><div className="an-da" data-ve onPointerDown={xuong} onPointerMove={e => ve && setVe([ve[0], vt(e)])} onPointerUp={tha} onPointerCancel={() => setVe(null)}>{co ? <svg ref={svg} viewBox={`0 0 ${co[0]} ${co[1]}`}><image href={a.url} width={co[0]} height={co[1]} /><LopDau marks={xem} co={co} /></svg> : <Loading />}</div>
      <div className="kh-stk"><div className="kh-mu">{nen}</div>{m.map((x, i) => <div key={i} className="kh-stk" style={{ gap: 4 }}><div className="kh-fx"><b>{i + 1}. {TEN[x.k]}</b>{x.k === 'thuoc' && <Tag tone={soDo(x, m, co) ? 'ok' : ''}>{soDo(x, m, co) || 'chưa có đoạn chuẩn'}</Tag>}<button type="button" className="kh-ic kh-r" aria-label={`Bỏ ${TEN[x.k]} ${i + 1}`} onClick={() => setM(m.filter((_, k) => k !== i))}>✕</button></div>
        {x.k === 'chuan' ? <label className="kh-fx">Dài thật <input type="number" step="0.1" min="0.1" max="2000" className="kh-in" style={{ width: 90 }} aria-label="Độ dài thật mm" value={x.mm ?? ''} onChange={e => doi(i, { mm: e.target.value === '' ? null : +e.target.value })} /> mm</label> : x.k !== 'che' && <input className="kh-in" aria-label={`Ghi chú ${i + 1}`} maxLength={200} placeholder="Ghi chú" value={x.t} onChange={e => doi(i, { t: e.target.value })} />}</div>)}{!m.length && <span className="kh-mu">Chưa có đánh dấu nào.</span>}</div></div>
    <div className="kh-note">Ảnh gốc giữ nguyên, phần đánh dấu tắt bật được. Riêng phần che thì in hẳn vào bản đưa sang Marketing.</div>
  </Modal>
}

/** Mã mở máy chụp trên điện thoại. Hộp đang mở thì ảnh mới tự hiện. */
export function MaChup({ khach, buoi, ten, coDongY = true, onClose, onDone }) {
  const [m, setM] = useState(null), [loi, setLoi] = useState(''), [con, setCon] = useState(0), [moi, setMoi] = useState(0), dau = useRef(null), xong = useRef(onDone), may = ['localhost', '127.0.0.1'].includes(window.location.hostname)
  xong.current = onDone
  const tao = () => { setLoi(''); setM(null); taoMaChup(buoi).then(r => setM(r.data)).catch(e => setLoi(errText(e, 'Không tạo được mã'))) }
  useEffect(tao, [buoi])
  useEffect(() => { if (!m) return; const h = setInterval(() => setCon(Math.max(0, Math.round((new Date(m.expires_at) - Date.now()) / 1000))), 500); return () => clearInterval(h) }, [m])
  useEffect(() => {
    let nua = true; const xem = () => { if (document.hidden) return; getAnh(khach).then(r => { if (!nua) return; const n = r.data.results.length, truoc = dau.current?.[1] ?? n; dau.current ??= [n, n]; if (n !== truoc) { dau.current[1] = n; setMoi(Math.max(0, n - dau.current[0])); xong.current?.() } }).catch(() => {}) }
    xem(); const h = setInterval(xem, 4000); return () => { nua = false; clearInterval(h) }
  }, [khach])
  const link = m && `${window.location.origin}/chup?ma=${m.token}`
  return <Modal title={`Chụp bằng điện thoại${ten ? `: ${ten}` : ''}`} width={520} onClose={onClose}>
    {!coDongY && <div className="kh-note wa">Khách chưa ký đồng ý dùng ảnh. Vẫn chụp để theo dõi điều trị được, nên mời khách ký trước.</div>}
    {loi ? <div className="kh-err" role="alert">{loi} <Btn s onClick={tao}>Thử lại</Btn></div> : !m ? <Loading /> : <div className="kh-fx" style={{ flexWrap: 'nowrap', alignItems: 'flex-start', gap: 16 }}>
      <div style={{ flex: 'none', opacity: con ? 1 : .15 }}><QRCodeSVG value={link} size={170} level="M" /></div>
      <div className="kh-stk"><b>Quét bằng camera điện thoại</b><div className="kh-mu">Mã chỉ mở đúng buổi này. Ảnh vào thẳng hồ sơ, không lưu trong điện thoại.</div>
        <div>{con ? <Tag tone={con < 60 ? 'wa' : 'ok'}>Còn {Math.floor(con / 60)}:{String(con % 60).padStart(2, '0')}</Tag> : <Btn s p onClick={tao}>Mã đã hết hạn, lấy mã mới</Btn>}</div>
        {moi > 0 && <div><Tag tone="ok">Vừa nhận {moi} ảnh</Tag></div>}
        <div><a className="kh-lnk" href={link} target="_blank" rel="noreferrer">Đang dùng điện thoại, máy tính bảng thì mở ngay tại đây</a></div></div></div>}
    {may && <div className="kh-note">Phần mềm đang chạy thử trên máy này (localhost) nên điện thoại chưa quét được. Lên máy chủ thật là dùng được.</div>}
  </Modal>
}

