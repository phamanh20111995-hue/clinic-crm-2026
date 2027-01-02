/* Phần khách chọn và ký của phiếu đồng ý dùng ảnh. Dùng trên máy tính (DongY) và ngay trên điện thoại lúc chụp (ChupPage). */
import { useEffect, useRef, useState } from 'react'
import { Field } from '../../components/khung'

export const MUC = {
  quang_cao: ['Đồng ý cho dùng làm tư liệu và quảng cáo', 'ok', 'Phòng khám được đăng ảnh, video quá trình điều trị của tôi lên Facebook, TikTok, website. Không kèm tên, số điện thoại. Tôi rút lại lúc nào cũng được.'],
  noi_bo: ['Chỉ cho khách khác xem khi tư vấn tại phòng khám', 'bl', 'Không đăng lên mạng, không gửi ra ngoài.'],
  dieu_tri: ['Chỉ lưu để theo dõi điều trị', '', 'Không cho đăng, không cho khách khác xem.'],
}

export function OKy({ onKy }) {
  const o = useRef(null), ve = useRef(false), [co, setCo] = useState(false)
  useEffect(() => { const c = o.current, r = c.getBoundingClientRect(); c.width = Math.min(900, r.width * 1.5); c.height = c.width * r.height / r.width }, [])
  const vt = e => { const c = o.current, r = c.getBoundingClientRect(); return [(e.clientX - r.left) * c.width / r.width, (e.clientY - r.top) * c.height / r.height] }
  const net = e => { if (!ve.current) return; const x = o.current.getContext('2d'); x.lineTo(...vt(e)); x.stroke() }
  return <div className="kh-f"><span>Chữ ký <em>*</em></span><canvas ref={o} className="an-ky" aria-label="Ô ký tên" onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); const x = o.current.getContext('2d'); x.lineWidth = o.current.width / 220; x.lineCap = x.lineJoin = 'round'; x.strokeStyle = '#17213a'; x.beginPath(); x.moveTo(...vt(e)); ve.current = true }} onPointerMove={net} onPointerUp={() => { if (!ve.current) return; ve.current = false; setCo(true); onKy(o.current.toDataURL('image/png')) }} onPointerCancel={() => { ve.current = false }} />
    <small>{co ? <button type="button" className="kh-lnk" onClick={() => { o.current.getContext('2d').clearRect(0, 0, o.current.width, o.current.height); setCo(false); onKy('') }}>Ký lại</button> : 'Khách ký bằng ngón tay, bút hoặc chuột.'}</small></div>
}

export const phieuMoi = ten => ({ level: '', face: 'che', until: '', signature: '', signer_name: ten })
export const duPhieu = f => !!f.level && !!f.signature && !!f.signer_name.trim()
/** han: hiện ô hạn dùng (chỉ trên máy tính). Khách phải tự chọn, không chọn sẵn mức nào. */
export function PhieuKy({ f, set, han }) {
  return <>
    <div role="radiogroup" aria-label="Mức đồng ý">{Object.entries(MUC).map(([k, [t, , h]]) => <label key={k} className="kh-row" style={{ cursor: 'pointer' }}><input type="radio" name="muc-anh" checked={f.level === k} onChange={() => set({ level: k })} /><span className="g"><b>{t}</b><div className="kh-mu kh-sm">{h}</div></span></label>)}</div>
    {f.level === 'quang_cao' && <div className={han ? 'kh-g2' : ''}><Field label="Khuôn mặt"><select className="kh-in" aria-label="Khuôn mặt" value={f.face} onChange={e => set({ face: e.target.value })}><option value="che">Phải che mặt</option><option value="ro">Được để rõ mặt</option></select></Field>{han && <Field label="Cho dùng đến" help="Để trống là không thời hạn."><input type="date" className="kh-in" value={f.until} onChange={e => set({ until: e.target.value })} /></Field>}</div>}
    <Field label="Người ký" need help="Khách chưa đủ 18 tuổi thì ghi tên bố, mẹ hoặc người giám hộ."><input className="kh-in" maxLength={200} value={f.signer_name} onChange={e => set({ signer_name: e.target.value })} /></Field>
    <OKy onKy={signature => set({ signature })} /></>
}
