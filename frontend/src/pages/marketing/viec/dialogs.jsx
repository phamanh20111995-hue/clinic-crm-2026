import { useState } from 'react'
import { useCatalog, useSetting } from '../../../store/configStore'
import { Check, Field, Modal } from '../../../components/khung'
import { curStep, useMkt } from './shared'

const active = l => l.filter(i => i.is_active)

export function BackModal({ task, to, onClose }) {
  const { run } = useMkt(), errors = active(useCatalog('mkt_error'))
  const pre = task.steps.slice(0, task.current).filter(s => s.kind === 'lam')
  const [f, setF] = useState({ to: pre.some(s => s.id === to) ? to : pre.at(-1)?.id, error: '', at: '', text: '' }), set = v => setF({ ...f, ...v })
  return <Modal title={`Trả lại: ${task.title}`} submitText="Trả lại" danger ready={!!(f.to && f.error && f.text.trim())} onClose={onClose} onSubmit={() => run(task, 'back', { step: curStep(task).id, ...f }, 'Đã trả lại, báo người sửa')}>
    <div className="kh-g2">
      <Field label="Trả về bước"><select className="kh-in" value={f.to} onChange={e => set({ to: +e.target.value })}>{pre.map(s => <option key={s.id} value={s.id}>{s.name}{s.assignee_name && ` (${s.assignee_name})`}</option>)}</select></Field>
      <Field label="Loại lỗi" need><select className="kh-in" value={f.error} onChange={e => set({ error: e.target.value })}><option value="">Chọn loại lỗi</option>{errors.map(i => <option key={i.code} value={i.code}>{i.name}</option>)}</select></Field>
    </div>
    <Field label="Cần sửa gì" need><textarea autoFocus rows={3} maxLength={500} className="kh-in" value={f.text} onChange={e => set({ text: e.target.value })} /></Field>
    <Field label="Vị trí"><input className="kh-in" maxLength={80} placeholder="Giây 0:12, ảnh 2, đoạn cuối" value={f.at} onChange={e => set({ at: e.target.value })} /></Field>
  </Modal>
}

export function PublishModal({ task, onClose }) {
  const { run, channelOf } = useMkt(), checks = active(useCatalog('mkt_check')), needConsent = useSetting('mkt.need_consent', true)
  const [links, setLinks] = useState(task.links ?? {}), [ok, setOk] = useState([])
  const blocked = task.has_customer && !task.consent && needConsent
  const ready = !blocked && task.channels.every(c => /^https?:\/\/\S+\.\S+/.test((links[c] ?? '').trim())) && checks.every(c => ok.includes(c.code))
  return <Modal title={`Đăng: ${task.title}`} submitText="Đã đăng" ready={ready} onClose={onClose} onSubmit={() => run(task, 'next', { step: curStep(task).id, links, checks: ok }, 'Đã đăng xong')}>
    {blocked && <div className="kh-note wa">Bài có ảnh khách nhưng chưa xác nhận khách đồng ý. Mở chi tiết việc để xác nhận trước.</div>}
    {checks.length > 0 && <div className="kh-stk"><b>Kiểm tra trước khi đăng</b>{checks.map(c => <Check key={c.code} checked={ok.includes(c.code)} onChange={v => setOk(v ? [...ok, c.code] : ok.filter(x => x !== c.code))}>{c.name}</Check>)}</div>}
    {task.channels.map(c => <Field key={c} label={`Link bài trên ${channelOf[c]?.name ?? c}`} need><input className="kh-in" type="url" placeholder="Dán link sau khi đăng, bắt đầu bằng https://" value={links[c] ?? ''} onChange={e => setLinks({ ...links, [c]: e.target.value })} /></Field>)}
  </Modal>
}

/** Hộp cần lý do: huỷ, mở lại. */
export function ReasonModal({ ask, onClose }) {
  const { run } = useMkt(), [why, setWhy] = useState(''), cancel = ask.type === 'cancel'
  const verb = cancel ? 'Huỷ việc' : ask.task.status === 'huy' ? 'Khôi phục' : 'Mở lại'
  return <Modal title={`${verb}: ${ask.task.title}`} submitText={verb} danger={cancel} ready={!!why.trim()} onClose={onClose} onSubmit={() => run(ask.task, ask.type, { reason: why }, cancel ? 'Đã huỷ việc' : 'Đã mở lại')}>
    {!cancel && ask.task.status === 'xong' && <div className="kh-note">Việc quay lại bước cuối để đăng lại, link cũ vẫn giữ.</div>}
    <Field label="Lý do" need><textarea autoFocus rows={3} maxLength={300} className="kh-in" value={why} onChange={e => setWhy(e.target.value)} /></Field>
  </Modal>
}
