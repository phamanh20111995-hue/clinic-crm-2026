import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { actConversation, addConversation, createInboxLead, findInboxCustomers, saveConversation } from '../../api/trucpage'
import ProgramPick, { OriginPick } from '../../components/common/ProgramPick'
import { Btn, Field, Modal, Search, dm } from '../../components/khung'
import { useCatalog, useSetting } from '../../store/configStore'
import { phoneText } from '../cai-dat/nhansu/chung'
import { addDays, today } from '../marketing/viec/shared'
import { goodPhone, nameOf, phoneOf, useChoices, useOld, useTruc } from './chung'

const PageSelect = ({ value, onChange, disabled }) => { const { base } = useTruc(); return <select className="kh-in" disabled={disabled} value={value} onChange={e => onChange(e.target.value)}><option value="">Chọn trang</option>{base.pages.filter(p => p.is_active || p.code === value).map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select> }
const firstPage = base => { const l = base.pages.filter(p => p.is_active); return l.length === 1 ? l[0].code : '' }
const F = { className: 'kh-in', labelClass: 'tp-lb' }
/** Chương trình và bài, mẫu quảng cáo; chọn mẫu thì biết luôn chương trình. */
function From({ page, f, set, name, originName }) {
  const choices = useChoices(page)
  return <div className="kh-g2 w">
    <ProgramPick choices={choices} value={f.program} name={name} onChange={program => set({ program, ...(f.origin.startsWith('ad:') && { origin: '' }) })} {...F} />
    <OriginPick choices={choices} program={f.program} value={f.origin} name={originName} onChange={(origin, p) => set({ origin, ...(p && { program: p }) })} {...F} />
  </div>
}

export function ChatForm({ c, onClose, onSaved }) {
  const { base, refresh } = useTruc(), [f, setF] = useState({ name: c?.name ?? '', page: c?.page ?? firstPage(base), text: '', link: c?.link ?? '', program: c?.program ?? '', origin: c?.origin ?? '' }), set = v => setF(o => ({ ...o, ...v }))
  const save = async () => {
    const { text, program, origin, ...d } = f, from = c?.customer ? {} : { program: program || null, origin }
    const r = c ? await saveConversation(c.id, { ...d, ...from }) : await addConversation({ ...d, ...from, text })
    toast.success(c ? 'Đã lưu' : 'Đã thêm khách nhắn'); refresh(); onSaved?.(r.data)
  }
  return <Modal title={c ? `Sửa: ${nameOf(c)}` : 'Thêm khách nhắn'} width={660} ready={!!(f.name.trim() && f.page && (c || f.text.trim()))} onClose={onClose} onSubmit={save}>
    <div className="kh-g2"><Field label="Tên khách trên trang" need><input autoFocus className="kh-in" maxLength={150} value={f.name} onChange={e => set({ name: e.target.value })} /></Field><Field label="Nhắn vào trang" need><PageSelect value={f.page} disabled={c && !c.manual} onChange={page => set({ page, program: '', origin: '' })} /></Field></div>
    {!c && <Field label="Khách hỏi gì" need help="Có số điện thoại trong tin thì phần mềm tự nhận ra."><textarea rows={3} className="kh-in" maxLength={5000} value={f.text} onChange={e => set({ text: e.target.value })} /></Field>}
    {c?.customer ? <div className="kh-note">Khách đã có hồ sơ, đổi chương trình thì sửa ở hồ sơ khách.</div> : f.page && <From page={f.page} f={f} set={set} name={c?.program_name} originName={c?.origin_name} />}
    <Field label="Link hội thoại" help="Để mở nhanh đoạn chat bên Facebook, Pancake."><input className="kh-in" type="url" placeholder="https://" value={f.link} onChange={e => set({ link: e.target.value })} /></Field>
  </Modal>
}

/** Ghi vào hồ sơ và báo kết quả bằng một câu. */
export async function makeLead(d) {
  const { data: r } = await createInboxLead(d)
  toast.success(r.new ? (r.tele ? `Đã tạo khách, báo Tele ${r.tele}` : 'Đã tạo khách, báo Lead Tele chia') : `Đã gắn vào khách cũ${r.moved ? `, từ nay tính cho ${r.program}` : ''}`)
  return r
}
export const OldNote = ({ old }) => <div className="kh-note wa">Số này đã có hồ sơ: <b>{old.name}</b>, tạo ngày {dm(old.at)}, {old.status.toLowerCase()}{old.tele && `, Tele ${old.tele}`}{old.program && `, chương trình ${old.program}`}. Gắn vào khách cũ, không tạo trùng.</div>

export function LeadForm({ onClose }) {
  const { base, refresh } = useTruc(), need = useSetting('inbox.need_photo', false)
  const [f, setF] = useState({ name: '', phone: '', page: firstPage(base), program: '', origin: '', service: '', tele: '', note: '' }), [files, setFiles] = useState([]), set = v => setF(o => ({ ...o, ...v }))
  const phone = phoneOf(f.phone), old = useOld(phone), choices = useChoices(f.page), noPhoto = need && !old && !files.length
  return <Modal title="Tạo khách có số ngay" width={700} submitText={old ? 'Gắn vào khách cũ' : 'Tạo khách, giao Tele'} ready={!!(f.name.trim() && goodPhone(phone) && f.page && !noPhoto && (old || !choices.need || f.program))} onClose={onClose} onSubmit={async () => { await makeLead({ ...f, name: f.name.trim(), phone, images: files }); refresh() }}>
    <div className="kh-g2 w"><Field label="Họ tên" need><input autoFocus className="kh-in" maxLength={200} value={f.name} onChange={e => set({ name: e.target.value })} /></Field><Field label="Số điện thoại" need help={f.phone && !goodPhone(phone) ? 'Đủ 10 số, bắt đầu bằng 0.' : undefined}><input className="kh-in" inputMode="tel" value={f.phone} onChange={e => set({ phone: e.target.value })} /></Field></div>
    {old && <OldNote old={old} />}
    <div className="kh-g2 w"><Field label="Nhắn vào trang" need><PageSelect value={f.page} onChange={page => set({ page, program: '', origin: '' })} /></Field><Field label="Dịch vụ quan tâm"><select className="kh-in" value={f.service} onChange={e => set({ service: e.target.value })}><option value="">Chưa rõ</option>{base.services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field></div>
    {f.page && <From page={f.page} f={f} set={set} />}
    {base.teles.length > 0 && <Field label="Giao Tele"><select className="kh-in" value={f.tele} onChange={e => set({ tele: e.target.value })}><option value="">Lead Tele chia</option>{base.teles.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>}
    <Field label="Ảnh tình trạng" need={need} help={noPhoto ? 'Phải có ảnh mới giao Tele được.' : 'Tối đa 6 ảnh. Có ảnh thì Tele tư vấn dễ hơn.'}><input type="file" accept=".jpg,.jpeg,.png,.webp" multiple onChange={e => setFiles([...e.target.files])} /></Field>
    <Field label="Ghi chú cho Tele"><textarea rows={2} className="kh-in" maxLength={1000} value={f.note} onChange={e => set({ note: e.target.value })} /></Field>
  </Modal>
}

/** Gắn khách đã có hồ sơ. */
export function LinkForm({ c, onClose, onDone }) {
  const [q, setQ] = useState(c.phone || c.name), [rows, setRows] = useState(null)
  useEffect(() => { let on = true; const t = setTimeout(() => findInboxCustomers(q).then(r => on && setRows(r.data)).catch(() => on && setRows([])), 300); return () => { on = false; clearTimeout(t) } }, [q])
  const link = async k => { try { onDone((await actConversation(c.id, 'link', { customer: k.id })).data, `Đã gắn khách ${k.name}`); onClose() } catch (e) { toast.error(e.response?.data?.detail ?? 'Chưa gắn được') } }
  return <Modal title="Gắn khách có sẵn" onClose={onClose}>
    <Search value={q} onChange={setQ} placeholder="Tìm tên, số điện thoại" />
    <div>{rows?.map(k => <div key={k.id} className="kh-row" style={{ padding: '9px 0' }}><span className="g"><b>{k.name}</b><div className="kh-mu kh-sm">{phoneText(k.phone)}, {k.status.toLowerCase()}{k.tele && `, Tele ${k.tele}`}</div></span><Btn s p onClick={() => link(k)}>Gắn</Btn></div>)}
      {rows && !rows.length && <div className="kh-mu">{q.trim().length < 2 ? 'Gõ từ 2 ký tự.' : 'Không tìm thấy khách.'}</div>}</div>
  </Modal>
}

export function BookForm({ c, onClose, onDone }) {
  const { base } = useTruc(), types = useCatalog('visit_type').filter(t => t.is_active), a = c.card.ahead, at0 = a && new Date(a.at), p = n => String(n).padStart(2, '0')
  const [f, setF] = useState({ day: at0 ? `${at0.getFullYear()}-${p(at0.getMonth() + 1)}-${p(at0.getDate())}` : '', time: at0 ? `${p(at0.getHours())}:${p(at0.getMinutes())}` : '09:00', clinic: base.clinics.find(x => x.name === a?.clinic)?.id ?? base.home ?? base.clinics[0]?.id ?? '', type: c.card.courses.length ? 'dieu_tri' : 'tu_van', note: '' }), set = v => setF(o => ({ ...o, ...v }))
  const at = f.day && f.time ? new Date(`${f.day}T${f.time}:00`) : null
  return <Modal title={`${a ? 'Đổi lịch' : 'Đặt lịch'}: ${nameOf(c)}`} submitText={a ? 'Đổi lịch' : 'Đặt lịch'} ready={!!(at && at > new Date() && f.clinic && f.type)} onClose={onClose} onSubmit={async () => onDone((await actConversation(c.id, 'book', { at: at.toISOString(), clinic: +f.clinic, type: f.type, note: f.note })).data, a ? 'Đã đổi lịch' : 'Đã đặt lịch, hiện ở màn Lễ tân')}>
    {a && <div className="kh-note">Khách đang có một lịch sắp tới, lưu thì dời lịch đó sang giờ mới.</div>}
    <div className="kh-g2"><Field label="Ngày" need><input autoFocus type="date" className="kh-in" min={today()} value={f.day} onChange={e => set({ day: e.target.value })} /></Field><Field label="Giờ" need><input type="time" step={900} className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field>
      <Field label="Cơ sở" need><select className="kh-in" value={f.clinic} onChange={e => set({ clinic: e.target.value })}>{base.clinics.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><Field label="Loại lượt" need><select className="kh-in" value={f.type} onChange={e => set({ type: e.target.value })}>{types.map(t => <option key={t.code} value={t.code}>{t.name}</option>)}</select></Field></div>
    {!a && <Field label="Ghi chú"><textarea rows={2} className="kh-in" maxLength={500} value={f.note} onChange={e => set({ note: e.target.value })} /></Field>}
  </Modal>
}

export function DropForm({ c, onClose, onDone }) {
  const list = useCatalog('inbox_drop').filter(i => i.is_active), [reason, setReason] = useState('')
  return <Modal title={`Không tiềm năng: ${nameOf(c)}`} danger ready={!!reason} onClose={onClose} onSubmit={async () => onDone((await actConversation(c.id, 'drop', { reason })).data, 'Đã chuyển sang Không tiềm năng')}>
    <Field label="Lý do" need help="Khách nhắn lại thì hội thoại tự mở ra."><select autoFocus className="kh-in" value={reason} onChange={e => setReason(e.target.value)}><option value="">Chọn lý do</option>{list.map(r => <option key={r.code} value={r.code}>{r.name}</option>)}</select></Field>
  </Modal>
}

export function HoldForm({ c, onClose, onDone }) {
  const after = useSetting('inbox.follow', 2), [f, setF] = useState({ day: addDays(today(), after), time: '09:00' }), at = f.day && f.time ? new Date(`${f.day}T${f.time}:00`) : null
  const hold = async d => onDone((await actConversation(c.id, 'hold', d)).data, d.at ? 'Đã hẹn nhắn lại' : 'Đã tạm giữ')
  return <Modal title={`Tạm giữ: ${nameOf(c)}`} submitText="Hẹn nhắn lại" ready={!!at && at > new Date()} alt={['Giữ, không hẹn giờ', () => hold({}), true]} onClose={onClose} onSubmit={() => hold({ at: at.toISOString() })}>
    <div className="kh-g2"><Field label="Nhắn lại ngày" need><input type="date" className="kh-in" min={today()} value={f.day} onChange={e => setF({ ...f, day: e.target.value })} /></Field><Field label="Giờ" need><input type="time" className="kh-in" value={f.time} onChange={e => setF({ ...f, time: e.target.value })} /></Field></div>
    <div className="kh-mu kh-sm">Đang giữ thì không tính là khách chờ. Tới giờ thì hội thoại lên đầu danh sách. Khách nhắn trước thì tự mở lại.</div>
  </Modal>
}

export function CareForm({ c, onClose, onDone }) {
  const [note, setNote] = useState('')
  return <Modal title={`Khách có vấn đề: ${nameOf(c)}`} submitText="Báo CSKH" ready={!!note.trim()} onClose={onClose} onSubmit={async () => onDone((await actConversation(c.id, 'care', { result: 'van_de', note: note.trim() })).data, 'Đã ghi vào hồ sơ, báo CSKH')}>
    <Field label="Khách nói gì" need><textarea autoFocus rows={3} className="kh-in" maxLength={500} value={note} onChange={e => setNote(e.target.value)} /></Field>
  </Modal>
}
