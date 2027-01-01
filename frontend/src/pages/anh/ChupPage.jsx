/* Trang chụp ảnh trên điện thoại, mở bằng mã QR của đúng một buổi. Không cần đăng nhập, không lưu ảnh trong máy. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getMaChup, guiAnhChup } from '../../api/anh'
import { errText } from '../../components/khung'
import { KhungNgam } from './chung'
import './anh.css'

const LOAI = [['truoc', 'Trước'], ['trong', 'Trong lúc làm'], ['sau', 'Sau']]
const coCamera = () => window.isSecureContext && !!navigator.mediaDevices?.getUserMedia
export default function ChupPage() {
  const [sp] = useSearchParams(), ma = sp.get('ma') || '', [d, setD] = useState(null), [loi, setLoi] = useState(''), [loai, setLoai] = useState('truoc'), [goc, setGoc] = useState(''), [mo, setMo] = useState(true), [xem, setXem] = useState(null), [truoc, setTruoc] = useState(false)
  const [cam, setCam] = useState(coCamera), [cho, setCho] = useState([]), [mat, setMat] = useState(false), [dem, setDem] = useState(0), [xong, setXong] = useState(false), v = useRef(null), dang = useRef(false), hang = useRef([])
  const can = useCallback((need, ph) => need.find(n => n.phase === ph)?.angles ?? [], [])
  const nhan = useCallback(() => getMaChup(ma).then(r => { const x = r.data, n = x.need.find(y => y.due && y.angles.some(a => !a.done)) ?? x.need.at(-1), ph = n?.phase ?? 'truoc'; setD(x); setLoi(''); setLoai(ph); setGoc((n?.angles.find(a => !a.done) ?? n?.angles[0] ?? x.angles[0])?.code ?? '') }).catch(e => setLoi(e.response ? errText(e, 'Mã không dùng được') : 'Mất mạng, chưa mở được. Kiểm tra wifi rồi thử lại.')), [ma])
  useEffect(() => { document.title = 'Chụp ảnh'; nhan() }, [nhan])
  const mo1 = !!d && cam && !xong, dai = useRef(null)
  useEffect(() => { dai.current?.querySelector('[aria-pressed=true]')?.scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'smooth' }) }, [goc, loai, xong, !!d])
  useEffect(() => {
    if (!mo1) return
    let luong = null, con = true
    navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: truoc ? 'user' : 'environment', width: { ideal: 2560 }, height: { ideal: 1920 } } }).then(s => { if (!con) return s.getTracks().forEach(t => t.stop()); luong = s; if (v.current) { v.current.srcObject = s; v.current.play().catch(() => {}) } }).catch(() => con && setCam(false))
    return () => { con = false; luong?.getTracks().forEach(t => t.stop()) }
  }, [mo1, truoc])

  // gửi lần lượt; mất mạng thì giữ lại, có mạng tự gửi tiếp
  const guiDan = async () => {
    if (dang.current) return
    dang.current = true
    while (hang.current.length) {
      const x = hang.current[0]
      try { const r = await guiAnhChup(ma, { file: x.file, image_type: x.loai, angle: x.goc }); setD(o => ({ ...o, need: r.data.need })); setMat(false); setDem(n => n + 1) } catch (e) {
        if (!e.response || e.response.status >= 500) { setMat(true); await new Promise(r => setTimeout(r, 4000)); continue }
        if (e.response.status === 410) { setLoi(errText(e)); break }
        toast.error(errText(e, 'Ảnh không gửi được'))
      }
      hang.current.shift(); setCho([...hang.current])
    }
    dang.current = false
  }
  useEffect(() => { if (!cho.length) return; const h = e => { e.preventDefault(); e.returnValue = '' }; window.addEventListener('beforeunload', h); return () => window.removeEventListener('beforeunload', h) }, [cho.length])
  useEffect(() => () => xem && URL.revokeObjectURL(xem.url), [xem])

  if (loi) return <div className="an-m"><div className="an-mx"><b style={{ fontSize: 18 }}>{loi}</b>{cho.length > 0 && <span>Còn {cho.length} ảnh chưa gửi được.</span>}<button type="button" onClick={nhan}>Thử lại</button></div></div>
  if (!d) return <div className="an-m"><div className="an-mx">Đang mở…</div></div>
  const bo = can(d.need, loai), l = [...bo.map(a => ({ ...a, trongBo: true })), ...d.angles.filter(a => !bo.some(b => b.code === a.code))], nay = l.find(a => a.code === goc) ?? l[0], ma2 = mo && d.ghosts[goc], daCo = a => a.done || cho.some(x => x.goc === a.code && x.loai === loai)
  const doiLoai = k => { setLoai(k); const g = can(d.need, k); if (g.length) setGoc((g.find(a => !a.done) ?? g[0]).code) }
  const tiep = () => { const sau = [...bo.slice(bo.findIndex(a => a.code === goc) + 1), ...bo].find(a => a.code !== goc && !daCo(a)); if (sau) setGoc(sau.code); else if (bo.some(a => a.code === goc)) setXong(true) }
  const gui = blob => { hang.current.push({ file: new File([blob], `${loai}-${goc}.jpg`, { type: blob.type || 'image/jpeg' }), loai, goc }); setCho([...hang.current]); guiDan(); navigator.vibrate?.(30); tiep() }
  const chup = () => { const x = v.current; if (!x?.videoWidth) return toast.error('Camera chưa sẵn sàng'); const c = document.createElement('canvas'); c.width = x.videoWidth; c.height = x.videoHeight; c.getContext('2d').drawImage(x, 0, 0); c.toBlob(b => b && gui(b), 'image/jpeg', .93) }
  return <div className="an-m">
    <header><div><b>{d.customer_name}</b><span>{d.services || 'Buổi khám'}</span></div><span>{cho.length ? `Đang gửi ${cho.length}` : dem ? `Đã gửi ${dem}` : ''}</span></header>
    {mat && <div className="an-mn" role="status">Mất mạng. Ảnh đang giữ tạm, có mạng sẽ tự gửi. Đừng đóng trang này.</div>}
    {!d.consent && <div className="an-mn">Khách chưa ký đồng ý dùng ảnh. Mời khách ký trên máy tính trước khi chụp.</div>}
    {xong ? <div className="an-mx"><b style={{ fontSize: 19 }}>Đủ {bo.length} góc, ảnh {LOAI.find(x => x[0] === loai)[1].toLowerCase()}</b><span>{cho.length ? `Đang gửi nốt ${cho.length} ảnh, chờ một chút.` : 'Ảnh đã vào hồ sơ, không lưu trong máy này.'}</span><button type="button" onClick={() => setXong(false)}>Chụp thêm</button></div> : <>
      <div className="an-mt" role="group" aria-label="Loại ảnh">{LOAI.map(([k, t]) => <button type="button" key={k} aria-pressed={loai === k} onClick={() => doiLoai(k)}>{t}</button>)}</div>
      <div ref={dai} className="an-mt" role="group" aria-label="Góc chụp" style={{ paddingBottom: 9 }}>{l.map(a => <button type="button" key={a.code} aria-pressed={goc === a.code} className={daCo(a) ? 'ok' : ''} style={a.trongBo ? undefined : { opacity: .65 }} onClick={() => setGoc(a.code)}>{a.name}{daCo(a) && ' ✓'}</button>)}</div>
      <div className="an-mv">{xem ? <img src={xem.url} alt="Ảnh vừa chụp" /> : cam && <video ref={v} playsInline muted autoPlay style={truoc ? { transform: 'scaleX(-1)' } : undefined} />}{ma2 && <img className="mo" src={ma2} alt="" style={!xem && !cam ? { opacity: .8 } : undefined} />}{(cam || xem) && <KhungNgam guide={nay?.guide} />}{!cam && !xem && !ma2 && <div className="kh-emp" style={{ color: '#fff', height: '100%' }}>Bấm nút tròn để mở camera</div>}<b>{nay?.name}</b></div>
      <div className="an-mb">{xem ? <><button type="button" onClick={() => setXem(null)}>Chụp lại</button><button type="button" style={{ background: '#6d28d9' }} onClick={() => { const b = xem.file; setXem(null); gui(b) }}>Dùng ảnh này</button></> : <>
        <button type="button" disabled={!d.ghosts[goc]} aria-pressed={!!ma2} onClick={() => setMo(!mo)}>{d.ghosts[goc] ? mo ? 'Tắt ảnh mờ' : 'Bật ảnh mờ' : 'Chưa có ảnh cũ'}</button>
        {cam ? <button type="button" className="chup" aria-label="Chụp" onClick={chup} /> : <label className="chup" aria-label="Mở camera"><input type="file" accept="image/*" capture="environment" onChange={e => { const f = e.target.files[0]; e.target.value = ''; if (f) setXem({ file: f, url: URL.createObjectURL(f) }) }} /></label>}
        <span style={{ display: 'flex', gap: 7 }}>{cam && <button type="button" onClick={() => setTruoc(!truoc)}>Đổi camera</button>}<button type="button" onClick={tiep}>Bỏ qua</button></span></>}</div></>}
  </div>
}
