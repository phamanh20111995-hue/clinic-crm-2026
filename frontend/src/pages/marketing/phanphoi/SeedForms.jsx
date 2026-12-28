import { useState } from 'react'
import { actSeed, saveSeed, saveSeedItem } from '../../../api/marketing2'
import { Check, Field, Modal, dm } from '../../../components/khung'
import { NumIn, vnd } from '../ads'
import { useSeed } from '../../seeding/ctx'
import { addDays, today } from '../viec/shared'

export const ProgramSelect = ({ value, onChange }) => { const { base } = useSeed(); return <select className="kh-in" value={value ?? ''} onChange={e => onChange(e.target.value ? +e.target.value : null)}><option value="">Chưa rõ</option>{base.programs.filter(p => p.is_active || p.id === value).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select> }

const days = (a, b) => Math.round((new Date(`${b}T00:00`) - new Date(`${a}T00:00`)) / 864e5)
const HELD = ['duyet', 'cho', 'hien', 'xong']
/** Cảnh báo ngay khi chọn nhóm, ngày; máy chủ kiểm tra lại lúc gửi. */
function warnOf(d, g, date, isReply, id) {
  if (!g || !date || isReply) return ''
  if (!g.allow_ads) return 'Nhóm không cho quảng cáo. Chỉ trả lời khi có người hỏi: tích ô "Trả lời câu hỏi" ở dưới.'
  const near = [...d.posts.filter(p => p.group === g.id && p.id !== id && !p.is_reply && HELD.includes(p.status)).map(p => p.date), g.last].filter(Boolean).filter(x => Math.abs(days(x, date)) < g.gap).sort().at(-1)
  return near ? `Nhóm có bài ngày ${dm(near)}, hai bài phải cách nhau ít nhất ${g.gap} ngày. Từ ${dm(addDays(near, g.gap))} đăng được.` : ''
}

export function SeedForm({ d, x, copy, place, onClose, onDone }) {
  const src = x ?? copy
  const [f, setF] = useState(() => ({ title: src?.title ?? '', text: src?.text ?? '', group: x?.group ?? null, account: src?.account ?? null, program: src?.program ?? null, task: src?.task ?? null, date: x?.date ?? today(), is_reply: x?.is_reply ?? false, fee: x?.fee ?? 0 }))
  const set = v => setF(o => ({ ...o, ...v })), g = d.groups.find(i => i.id === f.group), warn = warnOf(d, g, f.date, f.is_reply, x?.id), locked = x && x.status !== 'viet'
  const ready = !!(f.title.trim() && f.group && f.account && f.date), draft = !x || x.status === 'viet'
  const take = id => { const s = d.sources.find(i => i.id === id); set({ task: id, ...(s && !f.title.trim() && { title: s.title }), ...(s?.program && !f.program && { program: s.program }) }) }
  const save = async send => {
    const r = await saveSeed(x?.id, { ...f, title: f.title.trim(), ...(!x && { send }) })
    if (x && send) await actSeed(r.data.id, 'send', { status: r.data.status })
    await onDone(send ? (d.need_approve ? 'Đã gửi, báo Lead duyệt' : 'Đã chuyển sang Chờ nhóm duyệt') : x ? 'Đã lưu' : 'Đã lưu, bài ở cột Soạn bài')
  }
  return <Modal title={x ? `Sửa bài seeding ${x.code}` : 'Tạo bài seeding'} width={720} submitText={draft ? (d.need_approve ? 'Gửi duyệt' : 'Lưu, gửi nhóm') : 'Lưu'} ready={ready && !warn} onClose={onClose} onSubmit={() => save(draft)} alt={draft && ['Lưu, chưa gửi', () => save(false), ready]}>
    {d.sources.length > 0 && <Field label="Lấy lại bài đã đăng" help="Dùng lại bài đã qua duyệt trên kênh của mình."><select className="kh-in" value={f.task ?? ''} onChange={e => take(e.target.value ? +e.target.value : null)}><option value="">Viết bài mới</option>{f.task && !d.sources.some(s => s.id === f.task) && <option value={f.task}>{src.task_title}</option>}{d.sources.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}</select></Field>}
    <Field label="Tên bài" need><input autoFocus className="kh-in" maxLength={200} value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <Field label="Nội dung"><textarea rows={5} className="kh-in" maxLength={5000} value={f.text} onChange={e => set({ text: e.target.value })} /></Field>
    <div className="kh-g2 w">
      <Field label="Nhóm" need><select className="kh-in" value={f.group ?? ''} onChange={e => { const n = d.groups.find(i => i.id === +e.target.value); set({ group: n?.id ?? null, fee: n?.fee ?? 0 }) }}><option value="">Chọn nhóm</option>{d.groups.filter(i => i.is_active || i.id === f.group).map(i => <option key={i.id} value={i.id}>{i.name}, {place(i.platform)}</option>)}</select></Field>
      <Field label="Đăng bằng" need><select className="kh-in" value={f.account ?? ''} onChange={e => set({ account: e.target.value ? +e.target.value : null })}><option value="">Chọn tài khoản</option>{d.accounts.filter(i => i.is_active || i.id === f.account).map(i => <option key={i.id} value={i.id}>{i.name}, {i.platform_name}</option>)}</select></Field>
    </div>
    {g && <div className={`kh-note${warn ? ' wa' : ''}`}>{g.rule && <div><b>Quy định nhóm:</b> {g.rule}</div>}{warn || (!g.rule && 'Nhóm chưa ghi quy định.')}</div>}
    <Check checked={f.is_reply} onChange={v => set({ is_reply: v })}>Trả lời câu hỏi có sẵn trong nhóm, không phải đăng bài mới</Check>
    <div className="kh-g2 w">
      <Field label="Chương trình"><ProgramSelect value={f.program} onChange={program => set({ program })} /></Field>
      <Field label="Ngày đăng" need><input type="date" className="kh-in" min={locked ? undefined : today()} value={f.date} onChange={e => set({ date: e.target.value })} /></Field>
      <Field label="Phí nhóm" help="Lấy sẵn theo nhóm, sửa được."><NumIn label="Phí nhóm" width="100%" value={f.fee} onChange={fee => set({ fee })} /></Field>
    </div>
    {(!d.groups.length || !d.accounts.length) && <div className="kh-note wa">Chưa có {!d.groups.length ? 'nhóm' : 'nick đăng'} nào. Thêm ở màn Nhóm, nick, trang trước.</div>}
  </Modal>
}

export function GroupForm({ x, places, gap, onClose, onDone }) {
  const list = places.filter(p => p.is_active || p.code === x?.platform)
  const [f, setF] = useState({ name: x?.name ?? '', platform: x?.platform ?? list[0]?.code ?? '', link: x?.link ?? '', members: x?.members ?? 0, rule: x?.rule ?? '', allow_ads: x?.allow_ads ?? true, fee: x?.fee ?? 0, gap_days: x?.gap_days ?? '' }), set = v => setF({ ...f, ...v })
  return <Modal title={x ? `Sửa nhóm: ${x.name}` : 'Thêm nhóm'} width={640} ready={!!(f.name.trim() && f.platform)} onClose={onClose} onSubmit={async () => { await saveSeedItem('groups', x?.id, { ...f, members: f.members || null, gap_days: f.gap_days === '' ? null : +f.gap_days }); await onDone(x ? 'Đã lưu' : 'Đã thêm nhóm') }}>
    <Field label="Tên nhóm" need><input autoFocus className="kh-in" maxLength={150} value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
    <div className="kh-g2 w"><Field label="Nền tảng" need><select className="kh-in" value={f.platform} onChange={e => set({ platform: e.target.value })}>{list.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></Field>
      <Field label="Link nhóm"><input className="kh-in" type="url" placeholder="https://" value={f.link} onChange={e => set({ link: e.target.value })} /></Field>
      <Field label="Thành viên"><NumIn label="Thành viên" width="100%" value={f.members} onChange={members => set({ members })} /></Field>
      <Field label="Phí mỗi bài" help="Trống là không mất phí."><NumIn label="Phí mỗi bài" width="100%" value={f.fee} onChange={fee => set({ fee })} /></Field></div>
    <Field label="Quy định của nhóm"><textarea rows={2} className="kh-in" maxLength={300} placeholder="Ví dụ: cho đăng thứ 3, thứ 6, phải ghi rõ là phòng khám" value={f.rule} onChange={e => set({ rule: e.target.value })} /></Field>
    <Check checked={f.allow_ads} onChange={v => set({ allow_ads: v })}>Nhóm cho đăng quảng cáo. Bỏ tích thì chỉ được trả lời khi có người hỏi.</Check>
    <Field label="Hai bài cách nhau ít nhất (ngày)" help={`Trống thì theo Cài đặt, đang là ${gap} ngày.`}><input type="number" min={0} max={365} className="kh-in" style={{ width: 120 }} value={f.gap_days} onChange={e => set({ gap_days: e.target.value })} /></Field>
  </Modal>
}

export function AccountForm({ x, kinds, onClose, onDone }) {
  const { base } = useSeed(), pf = base.platforms.filter(p => p.is_active || p.code === x?.platform)
  const [f, setF] = useState({ name: x?.name ?? '', platform: x?.platform ?? pf[0]?.code ?? '', kind: x?.kind ?? kinds[0].code, owner: x?.owner ?? null, link: x?.link ?? '' }), set = v => setF({ ...f, ...v })
  const moved = x && x.open > 0 && f.owner !== x.owner
  return <Modal title={x ? `Sửa nick: ${x.name}` : 'Thêm nick, trang'} width={640} ready={!!(f.name.trim() && f.platform)} onClose={onClose} onSubmit={async () => { await saveSeedItem('accounts', x?.id, f); await onDone(x ? 'Đã lưu' : 'Đã thêm nick') }}>
    <div className="kh-g2 w"><Field label="Tên hiện trên nick" need><input autoFocus className="kh-in" maxLength={100} value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
      <Field label="Nền tảng" need help="Khách nhắn vào nick này mang nguồn đó."><select className="kh-in" value={f.platform} onChange={e => set({ platform: e.target.value })}>{pf.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></Field>
      <Field label="Loại" need><select className="kh-in" value={f.kind} onChange={e => set({ kind: e.target.value })}>{kinds.map(k => <option key={k.code} value={k.code}>{k.name}</option>)}</select></Field>
      <Field label="Người phụ trách" help="Khách nhắn vào nick thì giao cho người này."><select className="kh-in" value={f.owner ?? ''} onChange={e => set({ owner: e.target.value ? +e.target.value : null })}><option value="">Chưa giao</option>{base.people.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
    <Field label="Link nick, trang"><input className="kh-in" type="url" placeholder="https://" value={f.link} onChange={e => set({ link: e.target.value })} /></Field>
    {moved && <div className="kh-note wa">{x.open} khách đang nói chuyện sẽ chuyển sang người mới. Khách đã có số vẫn tính cho người đã xin số.</div>}
    <div className="kh-note">Nick bác sĩ cần bác sĩ đồng ý cho dùng. Không nhập mật khẩu ở đây, không dùng nick đóng vai khách hàng.</div>
  </Modal>
}

export function LiveModal({ x, act, onClose }) {
  const [link, setLink] = useState(''), [date, setDate] = useState(today())
  return <Modal title={`Đã lên nhóm: ${x.title}`} submitText="Đang hiện trên nhóm" ready={/^https?:\/\/\S+\.\S+/.test(link.trim()) && !!date} onClose={onClose} onSubmit={() => act(x, 'live', { link, date }, 'Bài đang hiện trên nhóm')}>
    <Field label="Link bài trong nhóm" need><input autoFocus className="kh-in" type="url" placeholder="https://" value={link} onChange={e => setLink(e.target.value)} /></Field>
    <Field label="Ngày lên nhóm" need><input type="date" className="kh-in" max={today()} value={date} onChange={e => setDate(e.target.value)} /></Field></Modal>
}

export function ResultModal({ x, end, act, onClose }) {
  const [f, setF] = useState({ comments: x.comments })
  const box = (k, label) => <Field label={label}><NumIn label={label} width="100%" value={f[k]} onChange={v => setF(o => ({ ...o, [k]: v }))} /></Field>
  return <Modal title={`${end ? 'Kết thúc' : 'Kết quả'}: ${x.title}`} submitText={end ? 'Kết thúc bài' : 'Lưu'} onClose={onClose} onSubmit={() => act(x, end ? 'end' : 'result', f, end ? 'Đã kết thúc bài' : 'Đã lưu kết quả')}>
    {box('comments', 'Bình luận')}
    <div className="kh-mu kh-sm">Số cộng dồn từ lúc bài lên nhóm. Khách nhắn nick và SĐT máy tự đếm: {x.messages} khách nhắn, {x.leads} SĐT.</div></Modal>
}

export function NoteModal({ x, type, act, onClose }) {
  const [note, setNote] = useState(''), back = type === 'back'
  return <Modal title={`${back ? 'Trả lại' : x.status === 'cho' ? 'Nhóm từ chối' : 'Bị gỡ'}: ${x.title}`} submitText={back ? 'Trả lại' : 'Lưu'} danger ready={!!note.trim()} onClose={onClose} onSubmit={() => act(x, type, { note: note.trim() }, back ? 'Đã trả lại, báo người soạn' : 'Đã chuyển sang Bị gỡ, từ chối')}>
    <Field label={back ? 'Cần sửa gì' : 'Lý do'} need><textarea autoFocus rows={3} className="kh-in" maxLength={300} value={note} onChange={e => setNote(e.target.value)} /></Field></Modal>
}

export function ExpenseModal({ x, act, onClose }) {
  const [amount, setAmount] = useState(x.fee)
  return <Modal title="Tạo đề xuất chi phí nhóm" submitText="Tạo đề xuất chi" ready={amount > 0} onClose={onClose} onSubmit={() => act(x, 'expense', { amount }, 'Đã tạo đề xuất chi')}>
    <div>{x.group_name}, bài {x.code}. Số tiền đi theo Luồng duyệt chung rồi kế toán chi.</div>
    <Field label="Số tiền" need help={x.fee !== amount ? `Phí của nhóm đang ghi ${vnd(x.fee)}` : undefined}><NumIn label="Số tiền" width="100%" value={amount} onChange={setAmount} /></Field></Modal>
}
