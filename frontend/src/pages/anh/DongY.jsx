/* Phiếu khách đồng ý dùng ảnh: ba mức, ký ngay trên màn hình, rút lại được. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getDongY, kyDongY, rutDongY } from '../../api/anh'
import { Btn, Failed, Field, Loading, Modal, Tag } from '../../components/khung'
import { dmy } from '../../utils/timeRange'
import { ngay } from '../lich/chung'
import { MUC, PhieuKy, duPhieu, phieuMoi } from './PhieuKy'

export const MucTag = ({ c }) => (c ? <Tag tone={c.expired ? 'rd' : MUC[c.level][1]}>{c.expired ? 'Đồng ý dùng ảnh đã hết hạn' : MUC[c.level][0]}</Tag> : <Tag tone="wa">Chưa ký đồng ý dùng ảnh</Tag>)

export default function DongY({ khach, sua, onClose, onDone }) {
  const [d, setD] = useState(null), [moi, setMoi] = useState(false), [rut, setRut] = useState(false), [ly, setLy] = useState(''), [f, setF] = useState(phieuMoi(khach.full_name)), set = v => setF(o => ({ ...o, ...v }))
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
  return <Modal title="Khách đồng ý dùng ảnh" width={600} submitText="Lưu phiếu" ready={duPhieu(f)} onClose={onClose} onSubmit={async () => { await kyDongY(khach.id, { ...f, until: f.until || null }); toast.success('Đã lưu phiếu đồng ý'); onDone() }}>
    <div className="kh-mu">{khach.full_name} tự chọn rồi ký. Ký một lần dùng cho mọi buổi, mọi ảnh và video. Đổi ý thì rút lại được.</div>
    <PhieuKy f={f} set={set} han />
  </Modal>
}
