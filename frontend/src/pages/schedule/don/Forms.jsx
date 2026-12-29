import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getClinics } from '../../../api/clinics'
import { listActiveShifts, previewLeave, saveAsk, saveLeave, saveShifts } from '../../../api/don'
import { Btn, Field, Modal, dm } from '../../../components/khung'
import useAuthStore from '../../../store/authStore'
import { useCatalog } from '../../../store/configStore'
import { Chain, Notes, THU, addDay, iso, monday, num, useLate } from './chung'
import './don.css'

const today = () => iso(new Date())
export function useClinics() {
  const [list, setList] = useState([])
  useEffect(() => { let on = true; getClinics().then(r => on && setList(r.data?.results ?? r.data ?? [])).catch(() => {}); return () => { on = false } }, [])
  return list
}
export const CoSo = ({ value, onChange, list, none = 'Không gắn cơ sở' }) => <select className="kh-in" value={value ?? ''} onChange={e => onChange(e.target.value ? Number(e.target.value) : null)}><option value="">{none}</option>{list.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>

const LEAVE = [['annual', 'Phép năm'], ['sick', 'Nghỉ ốm'], ['unpaid', 'Nghỉ không lương']], DUR = [['full_day', 'Cả ngày'], ['half_morning', 'Nửa ngày sáng'], ['half_afternoon', 'Nửa ngày chiều'], ['hourly', 'Theo giờ']]

/** row: đơn đang sửa (có id) hoặc chép (id trống). */
export function NghiForm({ row, onClose, onDone }) {
  const old = row?.form, clinics = useClinics()
  const [f, setF] = useState({ leave_type: old?.leave_type ?? 'annual', duration_type: old?.duration_type ?? 'full_day', start_date: row?.id ? old.start_date : '', end_date: row?.id ? old.end_date : '', start_time: old?.start_time?.slice(0, 5) ?? '', end_time: old?.end_time?.slice(0, 5) ?? '', reason: old?.reason ?? '', clinic: old?.clinic_id ?? null })
  const set = v => setF(x => ({ ...x, ...v })), hour = f.duration_type === 'hourly', ok = f.start_date && f.end_date && f.start_date <= f.end_date
  const p = useLate(() => previewLeave({ start: f.start_date, end: f.end_date, duration: f.duration_type }), [f.start_date, f.end_date, f.duration_type])
  const save = async () => { await saveLeave(row?.id, { ...f, start_time: hour ? f.start_time : null, end_time: hour ? f.end_time : null }); toast.success(row?.id ? 'Đã sửa và gửi lại' : 'Đã gửi đơn nghỉ'); onDone() }
  return <Modal title={row?.id ? `Sửa đơn ${row.code}` : 'Đơn nghỉ phép'} submitText={row?.id ? 'Lưu và gửi' : 'Gửi đơn'} onClose={onClose} onSubmit={save} ready={!!(ok && f.reason.trim() && (!hour || (f.start_time && f.end_time && f.start_time < f.end_time)) && p?.days !== 0)}>
    {row?.reject && <Notes list={[`Bị từ chối: ${row.reject}`]} />}
    <div className="d-g2">
      <Field label="Loại nghỉ"><select className="kh-in" value={f.leave_type} onChange={e => set({ leave_type: e.target.value })}>{LEAVE.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <Field label="Nghỉ"><select className="kh-in" value={f.duration_type} onChange={e => set({ duration_type: e.target.value })}>{DUR.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <Field label="Từ ngày" need><input type="date" className="kh-in" min={today()} value={f.start_date} onChange={e => set({ start_date: e.target.value, ...((!f.end_date || f.end_date < e.target.value) && { end_date: e.target.value }) })} /></Field>
      <Field label="Đến ngày" need><input type="date" className="kh-in" min={f.start_date || today()} value={f.end_date} onChange={e => set({ end_date: e.target.value })} /></Field>
      {hour && <><Field label="Từ giờ" need><input type="time" className="kh-in" value={f.start_time} onChange={e => set({ start_time: e.target.value })} /></Field><Field label="Đến giờ" need><input type="time" className="kh-in" value={f.end_time} onChange={e => set({ end_time: e.target.value })} /></Field></>}
      <Field label="Cơ sở"><CoSo list={clinics} value={f.clinic} onChange={clinic => set({ clinic })} none="Cơ sở của tôi" /></Field>
    </div>
    <Field label="Lý do" need><textarea rows={2} className="kh-in" maxLength={1000} value={f.reason} onChange={e => set({ reason: e.target.value })} /></Field>
    {ok && p?.days != null && <div className={`kh-note${p.days ? '' : ' wa'}`}>{p.days ? <b>Tính {num(p.days)} ngày phép.</b> : <b>Những ngày này đã nghỉ sẵn, không cần gửi đơn.</b>}{p.days > 0 && p.skipped.length > 0 && ` Không tính ${p.skipped.map(([n, v]) => `${num(v)} ngày ${n}`).join(', ')} vì đã nghỉ sẵn.`}</div>}
    <Chain chain={p?.chain} />
  </Modal>
}

export function CaForm({ row, onClose, onDone }) {
  const clinics = useClinics(), [shifts, setShifts] = useState(null), items = row?.form?.items ?? []
  const [week, setWeek] = useState(() => monday(items[0]?.date ?? addDay(today(), 7))), [clinic, setClinic] = useState(row?.form?.clinic_id ?? null), [on, setOn] = useState(() => new Set(items.map(x => `${x.date}|${x.shift}`)))
  useEffect(() => { listActiveShifts().then(r => setShifts((r.data?.results ?? r.data ?? []).filter(s => s.is_active !== false))).catch(() => setShifts([])) }, [])
  const days = Array.from({ length: 7 }, (_, i) => addDay(week, i)), flip = k => setOn(s => { const n = new Set(s); if (!n.delete(k)) n.add(k); return n })
  const p = useLate(() => previewLeave({}), [])
  const save = async () => { await saveShifts({ clinic, batch: row?.id, items: [...on].map(k => { const [date, shift] = k.split('|'); return { date, shift: Number(shift) } }) }); toast.success(`Đã gửi ${on.size} ca`); onDone() }
  return <Modal width={800} title={row?.id ? `Sửa đăng ký ca ${row.code}` : 'Đăng ký ca theo tuần'} submitText={`Gửi ${on.size} ca`} ready={on.size > 0} onClose={onClose} onSubmit={save}>
    {row?.reject && <Notes list={[`Bị từ chối: ${row.reject}`]} />}
    <div className="kh-fx"><Btn aria-label="Tuần trước" onClick={() => setWeek(addDay(week, -7))}>‹</Btn><b>{dm(week)} đến {dm(addDay(week, 6))}</b><Btn aria-label="Tuần sau" onClick={() => setWeek(addDay(week, 7))}>›</Btn><span style={{ width: 200 }}><CoSo list={clinics} value={clinic} onChange={setClinic} none="Cơ sở của tôi" /></span></div>
    {!shifts ? <div className="kh-mu">Đang tải ca…</div> : !shifts.length ? <div className="kh-note wa">Chưa có ca nào. Thêm ở Cài đặt, Ca làm, tính công.</div> : <div style={{ overflowX: 'auto' }}><table className="d-cg"><thead><tr><th>Ca</th>{days.map((d, i) => <th key={d}>{THU[(i + 1) % 7]}<br />{dm(d)}</th>)}</tr></thead>
      <tbody>{shifts.map(s => <tr key={s.id}><td><b>{s.name_display}</b><div className="kh-mu kh-sm">{s.start_time.slice(0, 5)} đến {s.end_time.slice(0, 5)}</div></td>{days.map(d => <td key={d}><input type="checkbox" aria-label={`${s.name_display} ${dm(d)}`} disabled={d < today()} checked={on.has(`${d}|${s.id}`)} onChange={() => flip(`${d}|${s.id}`)} /></td>)}</tr>)}</tbody></table></div>}
    <Chain chain={p?.chain} />
  </Modal>
}

export function NhoForm({ row, onClose, onDone }) {
  const old = row?.form, clinics = useClinics(), role = useAuthStore(s => s.user?.role), depts = useCatalog('work_dept').filter(d => (d.is_active && !d.data.roles?.includes(role)) || d.code === old?.dept)
  const [f, setF] = useState({ dept: old?.dept ?? '', kind: old?.kind ?? '', title: old?.title ?? '', why: old?.why ?? '', need_by: row?.id ? old.need_by : '', hurry: old?.hurry ?? false, clinic: old?.clinic_id ?? null })
  const [docs, setDocs] = useState(row?.id ? old.docs : []), [files, setFiles] = useState([]), set = v => setF(x => ({ ...x, ...v }))
  const dept = depts.find(d => d.code === f.dept), kinds = [...new Set([...(dept?.data.types ?? []), ...(old?.dept === f.dept && old.kind ? [old.kind] : []), 'Việc khác'])]
  const save = async () => { await saveAsk(row?.id, { ...f, docs: docs.map(d => d.path) }, files); toast.success(`Đã gửi ${dept?.name}`); onDone() }
  return <Modal title={row?.id ? `Sửa ${row.code}` : 'Nhờ bộ phận khác'} submitText={row?.id ? 'Lưu và gửi' : 'Gửi'} onClose={onClose} onSubmit={save} ready={!!(f.dept && f.kind && f.title.trim() && f.why.trim() && f.need_by)}>
    {row?.reject && <Notes list={[`Bị từ chối: ${row.reject}`]} />}
    <div className="d-g2">
      <Field label="Gửi tới" need><select className="kh-in" value={f.dept} onChange={e => set({ dept: e.target.value, kind: '' })}><option value="">Chọn bộ phận</option>{depts.map(d => <option key={d.code} value={d.code}>{d.name}</option>)}</select></Field>
      <Field label="Loại việc" need><select className="kh-in" value={f.kind} disabled={!dept} onChange={e => set({ kind: e.target.value })}><option value="">{dept ? 'Chọn loại việc' : 'Chọn bộ phận trước'}</option>{dept && kinds.map(k => <option key={k} value={k}>{k}</option>)}</select></Field>
    </div>
    <Field label="Cần làm gì" need><input className="kh-in" maxLength={200} placeholder="Viết ngắn gọn trong một dòng" value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <Field label="Mô tả, lý do" need><textarea rows={3} className="kh-in" maxLength={2000} placeholder="Vì sao cần, cần như thế nào, cho khách nào" value={f.why} onChange={e => set({ why: e.target.value })} /></Field>
    <div className="d-g2">
      <Field label="Cần trước ngày" need><input type="date" className="kh-in" min={today()} value={f.need_by} onChange={e => set({ need_by: e.target.value })} /></Field>
      <Field label="Mức độ"><select className="kh-in" value={f.hurry ? '1' : ''} onChange={e => set({ hurry: !!e.target.value })}><option value="">Bình thường</option><option value="1">Gấp</option></select></Field>
      <Field label="Cơ sở"><CoSo list={clinics} value={f.clinic} onChange={clinic => set({ clinic })} /></Field>
      <div className="kh-f"><span>Đính kèm</span><div className="kh-fx"><label className="kh-btn">Tải ảnh, tệp<input type="file" multiple hidden aria-label="Tải ảnh, tệp" onChange={e => { setFiles([...files, ...e.target.files]); e.target.value = '' }} /></label>
        {docs.map(d => <span className="kh-tag" key={d.path}>{d.name}<button type="button" className="d-bo" aria-label={`Bỏ ${d.name}`} onClick={() => setDocs(docs.filter(x => x !== d))}>✕</button></span>)}
        {files.map((x, i) => <span className="kh-tag" key={`${x.name}${i}`}>{x.name}<button type="button" className="d-bo" aria-label={`Bỏ ${x.name}`} onClick={() => setFiles(files.filter(y => y !== x))}>✕</button></span>)}</div></div>
    </div>
    {dept && <div className="kh-note">{dept.name} nhận xong sẽ giao người làm. Bạn theo dõi ở Đơn của tôi.</div>}
  </Modal>
}
