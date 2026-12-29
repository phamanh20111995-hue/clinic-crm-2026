/* Ảnh của khách theo ngày chụp. Dùng ở Hồ sơ khách và Buổi khám. */
import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { IconUpload } from '@tabler/icons-react'
import { uploadCustomerImage } from '../../../api/customerDetail'
import { Btn, Card, Empty, Modal, Seg } from '../../../components/khung'
import { dmy } from '../../../utils/timeRange'
import { ngay } from '../../lich/chung'

const LOAI = { truoc: 'Trước', trong: 'Trong lúc làm', sau: 'Sau', tinh_trang: 'Tình trạng' }
export default function AnhTab({ customer, images, canUpload, onChanged }) {
  const [loai, setLoai] = useState('all'), [mo, setMo] = useState(null), [tai, setTai] = useState(false), l = images.filter(a => loai === 'all' || a.image_type === loai)
  const nhom = useMemo(() => Object.entries(l.reduce((o, a) => { (o[ngay(a.uploaded_at)] ??= []).push(a); return o }, {})).sort((a, b) => b[0].localeCompare(a[0])), [images, loai])
  useEffect(() => { if (mo == null) return; const h = e => { if (e.key === 'Escape') setMo(null); if (e.key === 'ArrowRight') setMo(i => Math.min(l.length - 1, i + 1)); if (e.key === 'ArrowLeft') setMo(i => Math.max(0, i - 1)) }; document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h) }, [mo, l.length])
  return <>
    <div className="kh-fx"><Seg label="Loại ảnh" value={loai} onChange={setLoai} options={[['all', `Tất cả ${images.length || ''}`], ...Object.entries(LOAI)]} />{canUpload && <Btn p className="kh-r" onClick={() => setTai(true)}><IconUpload size={16} />Tải ảnh lên</Btn>}</div>
    {nhom.map(([d, a]) => <Card key={d} title={dmy(d)} extra={<span className="kh-mu">{a.length} ảnh</span>}><div className="kh-bd hs-ag">{a.map(x => <button type="button" className="hs-an" key={x.id} aria-label={`Xem ảnh ${LOAI[x.image_type] ?? ''} ${dmy(d)}`} title={x.uploaded_by_name} onClick={() => setMo(l.indexOf(x))}><img src={x.image} alt="" loading="lazy" /><span>{LOAI[x.image_type] ?? 'Ảnh'}</span></button>)}</div></Card>)}
    {!l.length && <div className="kh-card"><Empty title={images.length ? 'Không có ảnh loại này.' : 'Chưa có ảnh nào.'} /></div>}
    {mo != null && l[mo] && <div className="hs-anh" role="dialog" aria-modal="true" aria-label="Xem ảnh" onClick={() => setMo(null)}><img src={l[mo].image} alt={LOAI[l[mo].image_type] ?? 'Ảnh'} /></div>}
    {tai && <TaiAnh customer={customer} onClose={() => setTai(false)} onChanged={onChanged} />}
  </>
}
function TaiAnh({ customer, onClose, onChanged }) {
  const [loai, setLoai] = useState('truoc'), [fs, setFs] = useState([]), url = useMemo(() => fs.map(f => URL.createObjectURL(f)), [fs])
  useEffect(() => () => url.forEach(u => URL.revokeObjectURL(u)), [url])
  const luu = async () => {
    const r = await Promise.allSettled(fs.map(f => { const d = new FormData(); d.append('image', f); d.append('image_type', loai); return uploadCustomerImage(customer.id, d) })), hong = fs.filter((_, i) => r[i].status === 'rejected')
    if (hong.length < fs.length) { toast.success(`Đã tải ${fs.length - hong.length} ảnh`); onChanged?.() }
    if (hong.length) { setFs(hong); throw r.find(x => x.status === 'rejected').reason }
  }
  return <Modal title="Tải ảnh lên" submitText={fs.length ? `Tải lên ${fs.length} ảnh` : 'Tải lên'} ready={fs.length > 0} onClose={onClose} onSubmit={luu}>
    <div className="kh-f"><span>Loại ảnh</span><Seg label="Loại ảnh tải lên" value={loai} onChange={setLoai} options={Object.entries(LOAI)} /></div>
    <label className="kh-f"><span>Chọn ảnh</span><input type="file" accept="image/*" multiple className="kh-in" style={{ height: 'auto', padding: 8 }} onChange={e => { const x = [...e.target.files]; e.target.value = ''; setFs(o => [...o, ...x]) }} /></label>
    {fs.length > 0 && <div className="hs-ag">{fs.map((f, i) => <div key={i} className="hs-an"><img src={url[i]} alt={f.name} /><button type="button" className="kh-ic" aria-label={`Bỏ ${f.name}`} onClick={e => { e.preventDefault(); setFs(fs.filter((_, k) => k !== i)) }}>✕</button></div>)}</div>}
  </Modal>
}
