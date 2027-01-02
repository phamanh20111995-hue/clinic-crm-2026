/* Lấy từ kho: chọn tư liệu có hình, lọc, biết từng dùng ở bài nào. Không có thì xin chụp, quay mới. */
import { useState } from 'react'
import { createPortal } from 'react-dom'
import toast from 'react-hot-toast'
import { createRequest } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Btn, Empty, Failed, Field, Loading, Modal } from '../../../components/khung'
import { Consent, DaDung, Hinh, LOC0, Loc, NoiLuu, XemThem, useKho } from './khoChung'
import { addDays, today } from './shared'

export default function LayTuKho({ have, title, due, onClose, onPick }) {
  const kinds = useCatalog('mkt_asset'), [f, setF] = useState(LOC0), [pick, setPick] = useState([]), [xin, setXin] = useState(false), [xem, setXem] = useState(null), set = v => setF(o => ({ ...o, ...v })), [d, load, hong, more, ban] = useKho(f, true)
  const kind = c => kinds.find(k => k.code === c)?.name ?? c, co = id => pick.some(a => a.id === id)
  return createPortal(<><Modal title="Lấy từ kho" width={1080} ready={pick.length > 0} submitText={pick.length ? `Lấy ${pick.length} tư liệu` : 'Lấy'} extra={<Btn onClick={() => setXin(true)} style={{ marginRight: 'auto' }}>Xin chụp, quay mới</Btn>} onClose={onClose} onSubmit={() => onPick(pick)}>
    {!d ? hong ? <Failed onRetry={() => load()} /> : <Loading /> : <><Loc f={f} set={set} d={d} pick />
      {!d.results.length ? <Empty title="Không có tư liệu khớp"><span>Bấm Xin chụp, quay mới để gửi yêu cầu cho Lead Marketing.</span></Empty> : <div className="kho chon">{d.results.map(a => { const cu = have.includes(a.id); return <article key={a.id} className={co(a.id) ? 'on' : a.block || cu ? 'off' : ''}><Hinh a={a} kind={kind(a.kind)} onClick={() => setXem(a)} />
        <div className="b"><b style={{ overflowWrap: 'anywhere' }}>{a.name}</b><span className="kh-mu kh-sm">{a.service_name || 'Dùng chung'}</span><NoiLuu a={a} />{a.consent && <b className="kh-sm"><Consent a={a} /></b>}{a.block && !a.consent && <b className="kh-sm kh-bad">{a.block}</b>}<DaDung a={a} />
          <span><Btn s p={!co(a.id)} disabled={cu || (!!a.block && !co(a.id))} title={cu ? undefined : a.block || undefined} onClick={() => setPick(co(a.id) ? pick.filter(x => x.id !== a.id) : [...pick, a])}>{cu ? 'Đã có trong việc' : co(a.id) ? 'Bỏ chọn' : 'Chọn'}</Btn></span></div></article> })}</div>}
      <XemThem d={d} more={more} ban={ban} /></>}
  </Modal>
    {xem && <Modal title={xem.name} width={820} onClose={() => setXem(null)}><XemFile a={xem} /></Modal>}
    {xin && <Xin title={title} due={due} onClose={() => setXin(false)} />}</>, document.body)
}
export function XemFile({ a }) {
  if (a.gone) return <div className="kh-bd kh-bad">File đã bị xoá hoặc chuyển khỏi thư mục trên Drive.</div>
  if (a.preview === 'video') return <video src={a.url} poster={a.thumb || undefined} controls preload="metadata" style={{ display: 'block', width: '100%', maxHeight: 440, background: '#000' }} />
  if (a.preview === 'image') return <a href={a.url} target="_blank" rel="noreferrer"><img src={a.drive && a.thumb && !/\.(jpe?g|png|webp|gif)$/i.test(a.drive.name) ? a.thumb : a.url} alt={a.name} style={{ display: 'block', maxWidth: '100%', maxHeight: 440, margin: '0 auto' }} /></a>
  return <div className="kh-bd"><a href={a.url} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}>{a.file_name}</a></div>
}
function Xin({ title, due, onClose }) {
  const [f, setF] = useState({ what: '', need_by: due && addDays(due, -1) >= today() ? addDays(due, -1) : addDays(today(), 2) })
  return <Modal title="Xin chụp, quay mới" submitText="Gửi yêu cầu" ready={!!(f.what.trim() && f.need_by)} onClose={onClose} onSubmit={async () => { await createRequest({ title: `Chụp, quay: ${f.what.trim()}`.slice(0, 200), why: title ? `Cần cho bài "${title}". Kho chưa có tư liệu hợp.` : 'Kho chưa có tư liệu hợp.', need_by: f.need_by }); toast.success('Đã gửi, xem ở mục Yêu cầu') }}>
    <Field label="Cần gì" need><textarea autoFocus rows={3} maxLength={180} className="kh-in" placeholder="Ví dụ: Ảnh da sẹo rỗ mức nhẹ, chụp thẳng" value={f.what} onChange={e => setF({ ...f, what: e.target.value })} /></Field>
    <Field label="Cần trước ngày" need><input type="date" className="kh-in" style={{ width: 180 }} min={today()} value={f.need_by} onChange={e => setF({ ...f, need_by: e.target.value })} /></Field>
    <div className="kh-mu kh-sm">Vào mục Yêu cầu của Lead Marketing. Làm xong thì báo lại người xin.</div></Modal>
}
