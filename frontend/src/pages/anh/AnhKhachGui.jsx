/* Khung gọi của Tele: ảnh tình trạng khách gửi trước khi đến. Xin khách qua Zalo rồi tải lên ngay tại đây, ảnh nằm trong hồ sơ khách. */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getAnh } from '../../api/anh'
import { Btn } from '../../components/khung'
import { useCan } from '../../store/configStore'
import { useTai } from '../ketoan/chung'
import { LoaiTag, tenAnh } from './chung'
import { TaiLen } from './HopAnh'
import './anh.css'

export default function AnhKhachGui({ khach }) {
  const can = useCan(), nav = useNavigate(), [d, tai, hong] = useTai(() => getAnh(khach.id).then(r => r.data), khach.id), [mo, setMo] = useState(false)
  if (!d) return hong ? <div className="kh-mu">Không tải được ảnh. <button type="button" className="kh-lnk" onClick={tai}>Thử lại</button></div> : null
  const l = d.results, xem = () => nav(`/customers/${khach.id}?tab=anh&from=tele`), them = can('customers.photos') && d.can_edit
  return <div className="an-gui"><div className="kh-fx"><b>Ảnh khách gửi</b><span className="kh-mu">{l.length ? `${l.length} ảnh, video` : 'chưa có ảnh'}</span>{them && <span className="kh-r"><Btn s p={!l.length} onClick={() => setMo(true)}>Thêm ảnh</Btn></span>}</div>
    {l.length > 0 && <div className="an-gl">{l.slice(0, 5).map(a => <button type="button" key={a.id} className="an-o" aria-label={tenAnh(a)} title={[tenAnh(a), a.by].filter(Boolean).join('. ')} onClick={xem}>{a.media === 'video' ? <i className="vd">Video</i> : <img src={a.thumb} alt="" loading="lazy" />}<span><LoaiTag a={a} /></span></button>)}{l.length > 5 && <button type="button" className="kh-lnk" onClick={xem}>Xem cả {l.length}</button>}</div>}
    {mo && <TaiLen khach={khach.id} visits={d.visits} tin onClose={() => setMo(false)} onDone={tai} />}</div>
}
