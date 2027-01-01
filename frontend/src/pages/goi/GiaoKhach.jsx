/* Giao, thu hồi rồi chia đều khách cho người trong bộ phận. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getNguoi, giaoKhach } from '../../api/calls'
import { Btn, Failed, Loading, Modal } from '../../components/khung'
import { TEN_BP } from './GhiGoi'

/** khach: [{id, owner}]. owner là id người đang giữ, để không chia lại cho chính họ. */
export default function GiaoKhach({ dept, khach, thuHoi, onClose, onDone }) {
  const [l, setL] = useState(null), [chon, setChon] = useState([]), n = khach.length
  const tai = () => { setL(null); getNguoi(dept).then(r => setL(r.data)).catch(() => setL(false)) }
  useEffect(tai, [dept])
  const giu = l ? Object.entries(khach.reduce((o, k) => (k.owner ? { ...o, [k.owner]: (o[k.owner] || 0) + 1 } : o), {})).map(([i, x]) => `${l.find(p => p.id === +i)?.name ?? 'người khác'} ${x}`) : []
  const ket = chon.length === 1 ? khach.filter(k => k.owner === chon[0]).length : 0
  const luu = async () => { const { data: d } = await giaoKhach({ dept, ids: khach.map(k => k.id), users: chon }); toast.success(d.moved ? `Đã giao ${d.people.map(p => `${p.name} ${p.count}`).join(', ')}` : 'Khách đã ở đúng người này rồi'); onDone(d) }
  return <Modal title={`${thuHoi ? 'Thu hồi, chia lại' : 'Giao'} ${n} khách`} submitText={thuHoi ? 'Thu hồi, chia lại' : 'Giao'} onClose={onClose} onSubmit={luu} ready={chon.length > 0 && ket < n}>
    {l === false ? <Failed onRetry={tai} /> : !l ? <Loading /> : <>
      {giu.length > 0 && <div className="kh-note">Đang giữ: {giu.join(', ')}.</div>}
      <div className="kh-f"><span>Giao cho</span><div className="kh-chip" role="group" aria-label={`Chọn ${TEN_BP[dept]}`}>{l.map(p => <Btn key={p.id} s className={chon.includes(p.id) ? 'on' : ''} aria-pressed={chon.includes(p.id)} onClick={() => setChon(o => (o.includes(p.id) ? o.filter(x => x !== p.id) : [...o, p.id]))}>{p.name}{dept === 'tele' ? `, ${p.fresh} chưa gọi` : `, đang giữ ${p.held}`}</Btn>)}</div>
        {!l.length ? <small className="kh-bad">Bộ phận chưa có tài khoản nào đang làm việc.</small> : <small>Chọn nhiều người thì chia đều, data nóng chia trước. Khách không giao lại cho người đang giữ.</small>}</div>
      {ket > 0 && <div className="kh-note wa">{ket === n ? 'Người này đang giữ hết số khách đã chọn. Chọn người khác.' : `${ket} khách đã ở người này rồi nên giữ nguyên.`}</div>}
    </>}
  </Modal>
}
