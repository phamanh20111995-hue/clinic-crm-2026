import { useState } from 'react'
import toast from 'react-hot-toast'
import { createUser, giveSlot, updateUser } from '../../../api/auth'
import { useCatalog } from '../../../store/configStore'
import { Dialog, Field } from '../ui'
import { Chips, Group, MKT, Need, STATUS, deptsFor, digits, errText, when } from './chung'

/** Thêm, sửa, hoặc giao vị trí cho người thật. mode: 'new' | 'edit' | 'give' */
export default function PersonForm({ mode, person, preRole, preDepts, users, roles, clinics, isOwner, onClose, onSaved }) {
  const depts = useCatalog('mkt_dept'), channels = useCatalog('mkt_channel').filter(c => c.is_active)
  const auto = (role, old = []) => { const ok = deptsFor(depts, role).map(d => d.code), kept = old.filter(c => ok.includes(c)); return kept.length ? kept : role === 'LEAD_MKT' && ok.includes('lead') ? ['lead'] : [] }
  const baseOf = r => roles.find(x => x.value === r)?.base ?? r
  const [s, setS] = useState(() => person
    ? { name: mode === 'give' ? '' : person.name, phone: person.phone, email: person.email, role: person.role_key, clinics: person.assigned_clinics.map(c => c.id), home: person.home_clinic, depts: MKT.includes(person.role) ? person.depts : [], channels: person.channels, it: person.is_tech_support, slot: false, password: '' }
    : { name: '', phone: '', email: '', role: preRole ?? '', clinics: clinics.length === 1 || !clinics.some(c => c.is_main) ? clinics.slice(0, 1).map(c => c.id) : clinics.filter(c => c.is_main).map(c => c.id), home: null, depts: preDepts ?? (preRole ? auto(baseOf(preRole)) : []), channels: [], it: false, slot: false, password: '' })
  const [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const set = v => { setErr(''); setS(x => ({ ...x, ...v })) }
  const slot = mode === 'new' ? s.slot : mode === 'edit' && person.status === 'cho'
  const role = baseOf(s.role), mkt = MKT.includes(role), mot = role === 'THU_NGAN', home = s.clinics.includes(s.home) ? s.home : s.clinics[0] ?? null
  const loginChanged = mode === 'edit' && person.status === 'on' && ((person.phone && digits(s.phone) !== digits(person.phone)) || s.email.trim().toLowerCase() !== person.email.toLowerCase())
  const moved = s.channels.map(c => [channels.find(x => x.code === c), users.find(u => u.id !== person?.id && u.channels.includes(c))]).filter(([c, u]) => c && u)

  const check = () => {
    if (!s.name.trim()) return slot ? 'Nhập tên vị trí.' : 'Nhập họ và tên.'
    if (!slot && !(mode === 'edit' && !person.phone && !s.phone.trim()) && !/^0\d{9}$/.test(digits(s.phone))) return 'Số điện thoại phải đủ 10 số, bắt đầu bằng 0.'
    if (!s.role) return 'Chọn vai trò.'
    if (role !== 'CHU_DN' && !s.clinics.length) return 'Chọn ít nhất một cơ sở.'
    if (mkt && !slot && !s.depts.length) return 'Chọn bộ phận Marketing.'
    if (loginChanged && !s.password) return 'Nhập mật khẩu của bạn để đổi thông tin đăng nhập.'
  }
  const save = async () => {
    const e = check()
    if (e) return setErr(e)
    setBusy(true)
    const body = {
      name: s.name, role: s.role, is_tech_support: s.it, ...(role === 'CHU_DN' ? {} : { clinic_ids: s.clinics, home_clinic: home }),
      ...(slot ? {} : { phone: s.phone, email: s.email }), ...(mkt && s.depts.length ? { depts: s.depts } : {}), ...(mkt ? { channels: s.channels } : {}),
      ...(loginChanged ? { password: s.password } : {}), ...(mode === 'new' && slot ? { is_slot: true } : {}),
    }
    try {
      const { data } = await (mode === 'new' ? createUser(body) : mode === 'give' ? giveSlot(person.id, body) : updateUser(person.id, body))
      if (!data.link) toast.success(mode === 'new' ? `Đã tạo vị trí ${data.name}` : 'Đã lưu')
      onSaved(data, data.link)
    } catch (x) { setErr(errText(x)); setBusy(false) }
  }
  const title = mode === 'new' ? 'Thêm nhân viên' : mode === 'give' ? `Giao ${person.name} cho nhân viên` : `Sửa: ${person.name}`

  return (
    <Dialog title={title} width={680} keep busy={busy} error={err} onClose={onClose} onSubmit={save} submitText={mode === 'edit' ? 'Lưu' : slot ? 'Tạo vị trí' : 'Tạo và lấy link mời'}
      left={mode === 'edit' && <span className="cd-mut cd-sm">{STATUS[person.status][0]}{person.last_login && `, đăng nhập ${when(person.last_login).toLowerCase()}`}</span>}>
      <h3 className="tk-h">Thông tin đăng nhập</h3>
      {mode === 'new' && <label className="tk-ck"><input type="checkbox" checked={s.slot} onChange={e => set({ slot: e.target.checked })} />Chưa có người, tạo sẵn vị trí trước</label>}
      {mode === 'give' && <div className="cd-note">Mật khẩu dùng thử bị xoá, máy đang mở thử bị thoát ra.</div>}
      <Field label={<Need>{slot ? 'Tên vị trí' : 'Họ và tên'}</Need>} help={slot ? 'Chưa ai đăng nhập được. Khi có người thì bấm ⋯, chọn Giao cho nhân viên.' : undefined}><input className="cd-in" autoFocus maxLength={100} placeholder={slot ? 'Ví dụ: Lễ tân 1' : ''} value={s.name} onChange={e => set({ name: e.target.value })} /></Field>
      {!slot && <div className="cd-two">
        <Field label={mode === 'edit' && !person.phone ? 'Điện thoại' : <Need>Điện thoại</Need>} help="Dùng để đăng nhập và nhận link qua Zalo."><input className="cd-in" inputMode="tel" value={s.phone} onChange={e => set({ phone: e.target.value })} /></Field>
        <Field label="Email" help="Nên có, để tự lấy lại mật khẩu khi quên."><input className="cd-in" type="email" value={s.email} onChange={e => set({ email: e.target.value })} /></Field>
      </div>}
      {loginChanged && <Field label={<Need>Mật khẩu của bạn</Need>} help={person.me ? 'Bạn đang đổi thông tin đăng nhập của mình.' : `Đang đổi thông tin đăng nhập của ${person.name}. Người này sẽ được báo.`}><input className="cd-in" type="password" autoComplete="current-password" value={s.password} onChange={e => set({ password: e.target.value })} /></Field>}
      <h3 className="tk-h">Công việc</h3>
      <Field label={<Need>Vai trò</Need>} help={person?.me ? 'Không tự đổi vai trò của chính mình.' : mode === 'edit' && s.role !== person.role_key ? 'Đổi vai trò thì người này phải đăng nhập lại.' : 'Xem được gì, sửa được gì là theo vai trò. Chỉnh quyền của vai ở trang Phân quyền.'}>
        <select className="cd-in" value={s.role} disabled={person?.me} onChange={e => { const r = baseOf(e.target.value); set({ role: e.target.value, ...(r === 'THU_NGAN' && { clinics: s.clinics.slice(0, 1) }), depts: MKT.includes(r) ? auto(r, s.depts) : [], channels: MKT.includes(r) ? s.channels : [] }) }}>
          <option value="">Chọn vai trò</option>{roles.filter(r => isOwner || !r.owner_only || r.value === s.role).map(r => <option key={r.value} value={r.value}>{r.label}</option>)}
        </select>
      </Field>
      {role === 'CHU_DN' ? <div className="cd-note">Chủ doanh nghiệp thấy mọi cơ sở, không cần chọn.</div> : <div className="cd-two">
        <Group label={<Need>Cơ sở được phép</Need>} help={mot ? 'Thu ngân gắn với quầy của một cơ sở. Chỉ thấy tiền và kho của cơ sở đó.' : 'Chỉ thấy lịch, khách, tiền của cơ sở được chọn.'}><Chips options={clinics.map(c => [c.id, c.name])} value={s.clinics} onChange={v => set({ clinics: mot ? v.slice(-1) : v })} /></Group>
        <Field label="Cơ sở chính"><select className="cd-in" value={home ?? ''} onChange={e => set({ home: Number(e.target.value) })}>{s.clinics.length ? clinics.filter(c => s.clinics.includes(c.id)).map(c => <option key={c.id} value={c.id}>{c.name}</option>) : <option value="">Chọn cơ sở trước</option>}</select></Field>
      </div>}
      {mkt && <>
        <h3 className="tk-h">Marketing</h3>
        <Group label={slot ? 'Bộ phận' : <Need>Bộ phận</Need>} help="Quyết định người này được giao bước nào trong quy trình. Chọn được nhiều."><Chips options={deptsFor(depts, role).map(d => [d.code, d.name])} value={s.depts} onChange={v => set({ depts: v })} /></Group>
        <Group label="Kênh phụ trách" help={moved.length ? moved.map(([c, u]) => `${c.name} đang do ${u.name} phụ trách, lưu là chuyển sang người này.`).join(' ') : 'Không bắt buộc. Mỗi kênh một người phụ trách.'}><Chips options={channels.map(c => [c.code, c.name])} value={s.channels} onChange={v => set({ channels: v })} /></Group>
      </>}
      {role === 'BS' && <div className="cd-note">Bác sĩ tự vào danh sách duyệt chuyên môn và quay video của Marketing.</div>}
      <label className="tk-ck"><input type="checkbox" checked={s.it} onChange={e => set({ it: e.target.checked })} />Nhận báo cáo sự cố phần mềm của mọi người</label>
    </Dialog>
  )
}
