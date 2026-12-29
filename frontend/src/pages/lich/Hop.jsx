/* Hộp thoại của lịch hẹn: xếp phòng và người, kết thúc lượt, lùi lại. Khách về: xem ../kham/HoanThanh. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { suaLich } from '../../api/lich'
import { Field, Modal } from '../../components/khung'
import { useCatalog, useSetting, useVisitTypes } from '../../store/configStore'
import { Chon, LUI, Nut, TT, Trung, chonNguoi, chonPhong, maTT, ngay, useKho, useXet } from './chung'

/** sang: 'consulting' | 'in_progress' khi bấm bước tiếp theo; trống thì chỉ xếp. rows: lịch đang xem, để ghi ai đang bận. */
export function XepPhong({ a, sang, rows, onClose, onDone }) {
  const kho = useKho(), v = useVisitTypes(), dt = sang ? sang === 'in_progress' : ['waiting_treat', 'in_progress'].includes(a.status) || (a.status !== 'consulting' && v.isTreat(a.visit_type))
  const s = x => String(x ?? '')
  const [f, setF] = useState(() => {
    const mine = kho.machines.filter(m => a.services.some(id => kho.services.find(x => x.id === id)?.machines?.includes(m.id)))
    return { room: s(a.room), doctor: s(a.doctor), sale: s(a.sale || (a.visit_type === 'tu_van' ? a.customer_detail?.sale : '')), treatment_room: s(a.treatment_room), bs_dieu_tri: s(a.bs_dieu_tri), ktv: s(a.ktv), machines: a.machines.length ? a.machines : dt ? mine.filter(m => !a.treatment_room || m.room === a.treatment_room).map(m => m.id) : [] }
  })
  const set = x => setF(o => ({ ...o, ...x })), nay = ngay(a.scheduled_at) === ngay(Date.now())
  const run = nay ? rows.filter(x => x.id !== a.id && ['consulting', 'in_progress'].includes(x.status)) : []
  const ban = id => run.some(x => (x.status === 'consulting' ? [x.doctor, x.sale] : [x.bs_dieu_tri, x.ktv]).map(String).includes(id))
  const nguoi = (l, id, n) => chonNguoi(l, id, n).map(([k, t]) => [k, nay ? `${t}${ban(k) ? ', đang bận' : ', rảnh'}` : t])
  const phong = l => l.map(([k, t]) => { const n = run.filter(x => s(x.status === 'consulting' ? x.room : x.treatment_room) === k).length, bed = kho.rooms.find(r => s(r.id) === k)?.capacity || 1; return [k, nay ? `${t}${n >= bed ? ', đã đủ khách' : bed > 1 ? `, trống ${bed - n} giường` : ', trống'}` : t] })
  const may = kho.machines.filter(m => kho.rooms.some(r => r.id === m.room && (!a.clinic || r.clinic === a.clinic)) && (!f.treatment_room || s(m.room) === f.treatment_room || f.machines.includes(m.id)))
  const fields = dt ? { treatment_room: f.treatment_room, bs_dieu_tri: f.bs_dieu_tri, ktv: f.ktv, machines: f.machines } : { room: f.room, doctor: f.doctor, sale: f.sale }
  const type = dt && !v.isTreat(a.visit_type) ? 'dieu_tri' : a.visit_type
  const x = useXet({ id: a.id, customer: a.customer, visit_type: type, minutes: a.minutes, ...(sang || a.status !== 'pending' ? { now: true } : { scheduled_at: a.scheduled_at }), ...fields })
  const save = async () => {
    const body = Object.fromEntries(Object.entries(fields).map(([k, y]) => [k, k === 'machines' ? y : y ? +y : null]))
    if (!dt && body.sale === null && !a.sale) delete body.sale
    const r = await suaLich(a.id, { ...body, ...(sang && { status: sang }), ...(sang && type !== a.visit_type && { visit_type: type }) })
    toast.success(sang ? `${a.customer_name}: ${TT[sang][0].toLowerCase()}` : 'Đã xếp phòng, người')
    onDone(r.data)
  }
  return <Modal title={`${sang ? (dt ? 'Vào điều trị' : 'Vào tư vấn') : 'Xếp phòng, người'}: ${a.customer_name}`} width={640} submitText={sang ? (dt ? 'Vào điều trị' : 'Vào tư vấn') : 'Lưu'} ready={x?.can_save !== false} onClose={onClose} onSubmit={save}>
    <div className="lh-3">{dt ? <>
      <Field label="Phòng điều trị"><Chon label="Phòng điều trị" value={f.treatment_room} onChange={y => set({ treatment_room: y, machines: f.machines.filter(m => !y || s(kho.machines.find(k => k.id === m)?.room) === y) })} options={phong(chonPhong(kho.rooms, a.clinic, true, a.treatment_room, a.treatment_room_name))} /></Field>
      <Field label="BS điều trị"><Chon label="BS điều trị" value={f.bs_dieu_tri} onChange={y => set({ bs_dieu_tri: y })} options={nguoi(kho.bs, a.bs_dieu_tri, a.bs_dieu_tri_name)} /></Field>
      <Field label="KTV điều trị"><Chon label="KTV điều trị" value={f.ktv} onChange={y => set({ ktv: y })} options={nguoi(kho.ktv, a.ktv, a.ktv_name)} /></Field></> : <>
      <Field label="Phòng tư vấn"><Chon label="Phòng tư vấn" value={f.room} onChange={y => set({ room: y })} options={phong(chonPhong(kho.rooms, a.clinic, false, a.room, a.room_name))} /></Field>
      <Field label="BS tư vấn"><Chon label="BS tư vấn" value={f.doctor} onChange={y => set({ doctor: y })} options={nguoi(kho.bs, a.doctor, a.doctor_name)} /></Field>
      <Field label="Sale"><Chon label="Sale" value={f.sale} onChange={y => set({ sale: y })} options={nguoi(kho.sale, a.sale, a.sale_name)} /></Field></>}</div>
    {dt && may.length > 0 && <div className="kh-f"><span>Máy</span><div className="kh-chip">{may.map(m => <Nut key={m.id} on={f.machines.includes(m.id)} onClick={() => set({ machines: f.machines.includes(m.id) ? f.machines.filter(i => i !== m.id) : [...f.machines, m.id] })}>{m.name}{run.some(r => r.machines?.includes(m.id)) ? ', đang dùng' : ''}</Nut>)}</div></div>}
    <Trung x={x} />
    {sang && <div className="kh-mu kh-sm">Người được xếp nhận chuông và xác nhận tua.</div>}
  </Modal>
}

const KIEU = { cancelled: ['huy', 'Khách huỷ', 'Huỷ lịch'], khong_den: ['khong_den', 'Không đến', 'Không đến'], chua_chot: ['chua_chot', 'Chưa chốt', 'Chưa chốt'] }
export function KetThuc({ a, sang, onClose, onDone, onNext }) {
  const [kind, title, ok] = KIEU[sang], ds = useCatalog(`end_${kind}`).filter(r => r.is_active), need = useSetting(`end.require_${kind}`, true)
  const [id, setId] = useState(null), [note, setNote] = useState(''), ready = !need || !!id || !!note.trim()
  const save = async () => { const r = await suaLich(a.id, { status: kind === 'chua_chot' ? 'chua_chot' : 'cancelled', cancel_reason: kind === 'chua_chot' ? '' : kind, cancel_note: note.trim(), end_reason: id }); toast.success(`${a.customer_name}: ${title.toLowerCase()}`); onDone(r.data); return r.data }
  return <Modal title={`${title}: ${a.customer_name}`} width={520} submitText={ok} danger={kind !== 'chua_chot'} ready={ready} onClose={onClose} onSubmit={save} alt={kind === 'chua_chot' && onNext && ['Lưu, đặt lịch quay lại', async () => onNext(await save()), ready]}>
    {ds.length > 0 && <div className="kh-f"><span>Lý do{need && <em> *</em>}</span><div className="kh-chip">{ds.map(r => <Nut key={r.id} on={r.id === id} onClick={() => setId(r.id === id ? null : r.id)}>{r.name}</Nut>)}</div></div>}
    <Field label={ds.length ? 'Ghi thêm' : 'Lý do'} need={!ds.length && need}><textarea rows={2} className="kh-in" maxLength={500} value={note} onChange={e => setNote(e.target.value)} /></Field>
    {kind === 'chua_chot' && <div className="kh-note">Khách vẫn thuộc Sale đã tư vấn để chăm tiếp.</div>}
  </Modal>
}

export function LuiLai({ a, onClose, onDone }) {
  const v = useVisitTypes(), ve = a.status === 'done' ? (v.isTreat(a.visit_type) ? 'in_progress' : 'consulting') : LUI(a), [why, setWhy] = useState('')
  const save = async () => { const r = await suaLich(a.id, { status: ve, move_note: why.trim() }); toast.success(`Đã đưa về ${TT[ve][0].toLowerCase()}`); onDone(r.data) }
  return <Modal title={`${['done', 'cancelled', 'chua_chot'].includes(a.status) ? 'Mở lại' : 'Lùi lại'}: ${a.customer_name}`} width={480} submitText="Đưa về" ready={!!why.trim()} onClose={onClose} onSubmit={save}>
    <div>Từ {TT[maTT(a)][0].toLowerCase()} về <b>{TT[ve][0].toLowerCase()}</b>.{a.status === 'done' && ' Buổi đã trừ được trả lại gói.'}</div>
    <Field label="Lý do" need><input className="kh-in" autoFocus maxLength={300} value={why} onChange={e => setWhy(e.target.value)} /></Field>
  </Modal>
}
