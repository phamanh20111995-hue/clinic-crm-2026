/* Phiếu khách tự khai: tạo mã QR cho khách quét, theo dõi đã khai chưa. Nội dung khai xem ở tab Tiền sử. */
import { useCallback, useEffect, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import toast from 'react-hot-toast'
import { createIntake, listIntake } from '../../api/intake'
import { Btn, Card, Loading, Modal, Pick, Tag, showErr } from '../khung'

const NGON = [['vi', 'Tiếng Việt'], ['en', 'English'], ['ko', '한국어']]
const luc = s => new Date(s).toLocaleString('vi', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
const link = f => `${window.location.origin}/intake?token=${f.token}&lang=${f.lang || f.language || 'vi'}`

function NoiDung({ khach, onView }) {
  const [ds, setDs] = useState(null), [ngon, setNgon] = useState('vi'), [busy, setBusy] = useState(false), [hien, setHien] = useState(false)
  const tai = useCallback(() => listIntake(khach).then(r => setDs(r.data?.results ?? r.data ?? [])).catch(() => setDs(o => o || false)), [khach])
  useEffect(() => { tai() }, [tai])
  if (ds === false) return <div>Không tải được phiếu. <Btn s onClick={tai}>Tải lại</Btn></div>
  if (!ds) return <Loading />
  const f = ds[0], cho = f && f.status !== 'submitted' && !f.expired && f.token, khai = ds.find(x => x.status === 'submitted')
  const tao = async () => { setBusy(true); try { const r = await createIntake(khach, ngon); setDs([r.data, ...ds]); setHien(true) } catch (e) { showErr(e, 'Không tạo được mã') } finally { setBusy(false) } }
  const chep = () => navigator.clipboard?.writeText(link(f)).then(() => toast.success('Đã chép đường dẫn'), () => toast.error('Trình duyệt không cho chép'))
  return <div className="kh-stk">
    {khai ? <div className="kh-fx"><Tag tone="ok">Đã khai</Tag><span className="kh-mu kh-sm">{luc(khai.submitted_at)}</span>{onView && <Btn s className="kh-r" onClick={onView}>Xem phiếu</Btn>}</div> : !cho && <span className="kh-mu">{f ? 'Mã trước đã hết hạn, khách chưa khai.' : 'Tạo mã để khách quét và tự khai trên điện thoại.'}</span>}
    {cho && <><div className="kh-fx"><Tag tone="wa">Chờ khách khai</Tag><span className="kh-mu kh-sm">hạn {luc(f.expires_at)}</span><Btn s className="kh-r" onClick={() => setHien(!hien)}>{hien ? 'Ẩn mã' : 'Hiện mã'}</Btn></div>
      {hien && <><div style={{ display: 'flex', justifyContent: 'center', padding: 8 }}><QRCodeSVG value={link(f)} size={170} level="M" /></div><div className="kh-fx" style={{ flexWrap: 'nowrap' }}><input className="kh-in" readOnly aria-label="Đường dẫn phiếu" value={link(f)} onFocus={e => e.target.select()} /><Btn onClick={chep}>Chép</Btn></div></>}</>}
    <div className="kh-fx"><Pick label="Ngôn ngữ phiếu" value={ngon} onChange={setNgon} options={NGON} /><Btn p={!f} disabled={busy} onClick={tao}>{f ? 'Tạo mã mới' : 'Tạo mã QR'}</Btn></div>
  </div>
}
export default function IntakeQRCard({ customerId, asModal, onClose, onView }) {
  return asModal ? <Modal title="Phiếu khách tự khai (QR)" width={460} onClose={onClose}><NoiDung khach={customerId} onView={onView} /></Modal>
    : <Card title="Phiếu khách tự khai (QR)"><div className="kh-bd"><NoiDung khach={customerId} onView={onView} /></div></Card>
}
