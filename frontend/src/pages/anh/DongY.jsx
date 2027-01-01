/* Phiếu khách đồng ý dùng ảnh: ba mức, ký ngay trên màn hình, rút lại được. */
import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { getDongY, kyDongY, rutDongY } from '../../api/anh'
import { Btn, Failed, Field, Loading, Modal, Tag } from '../../components/khung'
import { dmy } from '../../utils/timeRange'
import { ngay } from '../lich/chung'
import { O } from './HopAnh'

export const MUC = { dieu_tri: ['Chỉ lưu hồ sơ điều trị', '', 'Chỉ người đang chăm sóc khách xem được.'], noi_bo: ['Cho khách khác xem khi tư vấn tại phòng khám', 'bl', 'Không đăng lên mạng, không gửi ra ngoài.'], quang_cao: ['Cho dùng quảng cáo', 'ok', 'Marketing được xin dùng ảnh trước sau. Không kèm tên, số điện thoại.'] }
export const MucTag = ({ c }) => (c ? <Tag tone={c.expired ? 'rd' : MUC[c.level][1]}>{c.expired ? 'Đồng ý dùng ảnh đã hết hạn' : MUC[c.level][0]}</Tag> : <Tag tone="wa">Chưa ký đồng ý dùng ảnh</Tag>)

export function OKy({ onKy }) {
  const o = useRef(null), ve = useRef(false), [co, setCo] = useState(false)
  useEffect(() => { const c = o.current, r = c.getBoundingClientRect(); c.width = Math.min(900, r.width * 1.5); c.height = c.width * r.height / r.width }, [])
  const vt = e => { const c = o.current, r = c.getBoundingClientRect(); return [(e.clientX - r.left) * c.width / r.width, (e.clientY - r.top) * c.height / r.height] }
  const net = e => { if (!ve.current) return; const x = o.current.getContext('2d'); x.lineTo(...vt(e)); x.stroke() }
  return <div className="kh-f"><span>Chữ ký <em>*</em></span><canvas ref={o} className="an-ky" aria-label="Ô ký tên" onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); const x = o.current.getContext('2d'); x.lineWidth = o.current.width / 220; x.lineCap = x.lineJoin = 'round'; x.strokeStyle = '#17213a'; x.beginPath(); x.moveTo(...vt(e)); ve.current = true }} onPointerMove={net} onPointerUp={() => { if (!ve.current) return; ve.current = false; setCo(true); onKy(o.current.toDataURL('image/png')) }} onPointerCancel={() => { ve.current = false }} />
    <small>{co ? <button type="button" className="kh-lnk" onClick={() => { o.current.getContext('2d').clearRect(0, 0, o.current.width, o.current.height); setCo(false); onKy('') }}>Ký lại</button> : 'Khách ký bằng ngón tay, bút hoặc chuột.'}</small></div>
}

export default function DongY({ khach, sua, onClose, onDone }) {
  const [d, setD] = useState(null), [moi, setMoi] = useState(false), [rut, setRut] = useState(false), [ly, setLy] = useState(''), [f, setF] = useState({ level: 'noi_bo', face: 'che', until: '', signature: '', signer_name: khach.full_name }), set = v => setF(o => ({ ...o, ...v }))
  const tai = () => getDongY(khach.id).then(r => { setD(r.data); if (r.data.months) { const x = new Date(); x.setMonth(x.getMonth() + r.data.months); set({ until: ngay(x) }) } }).catch(() => setD(false))
  useEffect(() => { tai() }, [khach.id])
  const c = d?.current
  if (rut) return <Modal title="Khách rút lại đồng ý" danger submitText="Rút lại" width={480} onClose={() => setRut(false)} onSubmit={async () => { await rutDongY(khach.id, ly.trim()); toast.success('Đã rút lại'); onDone(); await tai() }}>
    <div className="kh-note wa">Ảnh tự gỡ khỏi Kho tư liệu của Marketing, người đang dùng được báo để gỡ bài. Ảnh trong hồ sơ điều trị giữ nguyên.</div><Field label="Lý do"><input className="kh-in" maxLength={255} value={ly} placeholder="Khách yêu cầu" onChange={e => setLy(e.target.value)} /></Field></Modal>
  if (!d || (c && !moi) || !sua) return <Modal title="Khách đồng ý dùng ảnh" width={560} onClose={onClose} extra={c && sua && <><Btn d onClick={() => setRut(true)}>Khách rút lại</Btn><Btn p onClick={() => setMoi(true)}>Ký phiếu mới</Btn></>}>
    {d === false ? <Failed onRetry={tai} /> : !d ? <Loading /> : !c ? <div>Khách chưa ký.</div> : <>
      <div className="kh-fx"><MucTag c={c} />{c.level === 'quang_cao' && <Tag plain>{c.face_label}</Tag>}</div>
      <div>{c.signer_name} ký ngày {dmy(ngay(c.signed_at))}{c.witness_name && `, ${c.witness_name} chứng kiến`}. {c.level === 'quang_cao' && (c.until ? `Dùng đến ${dmy(c.until)}.` : 'Không thời hạn, khách rút lại lúc nào cũng được.')}</div>
      <img src={c.signature} alt={`Chữ ký ${c.signer_name}`} style={{ maxWidth: 260, border: '1px solid var(--ln)', borderRadius: 8 }} />
      {d.history.length > 1 && <div className="kh-stk" style={{ gap: 4 }}><b>Các lần trước</b>{d.history.slice(1).map(h => <div key={h.id} className="kh-mu">{dmy(ngay(h.signed_at))}: {h.label}{h.revoked_at && `, rút lại ${dmy(ngay(h.revoked_at))} (${h.revoke_reason})`}</div>)}</div>}</>}
  </Modal>
  return <Modal title="Khách đồng ý dùng ảnh" width={600} submitText="Lưu phiếu" ready={!!f.signature && !!f.signer_name.trim()} onClose={onClose} onSubmit={async () => { await kyDongY(khach.id, { ...f, until: f.until || null }); toast.success('Đã lưu phiếu đồng ý'); onDone() }}>
    <div className="kh-mu">{khach.full_name} tự chọn rồi ký. Ký một lần dùng cho mọi buổi, đổi ý thì rút lại được.</div>
    <div role="radiogroup" aria-label="Mức đồng ý">{Object.entries(MUC).map(([k, [t, , h]]) => <label key={k} className="kh-row" style={{ cursor: 'pointer' }}><input type="radio" name="muc-anh" checked={f.level === k} onChange={() => set({ level: k })} /><span className="g"><b>{t}</b><div className="kh-mu kh-sm">{h}</div></span></label>)}</div>
    {f.level === 'quang_cao' && <div className="kh-g2"><Field label="Khuôn mặt"><O label="Khuôn mặt" value={f.face} onChange={face => set({ face })} options={[['che', 'Phải che mắt'], ['ro', 'Được để rõ mặt']]} /></Field><Field label="Cho dùng đến" help="Để trống là không thời hạn."><input type="date" className="kh-in" value={f.until} onChange={e => set({ until: e.target.value })} /></Field></div>}
    <Field label="Người ký" need help="Khách chưa đủ 18 tuổi thì ghi tên bố, mẹ hoặc người giám hộ."><input className="kh-in" maxLength={200} value={f.signer_name} onChange={e => set({ signer_name: e.target.value })} /></Field>
    <OKy onKy={signature => set({ signature })} />
  </Modal>
}
