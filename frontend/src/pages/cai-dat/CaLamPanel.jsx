import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { IconClock, IconPencil, IconPlus } from '@tabler/icons-react'
import { listShifts, saveShift } from '../../api/attendance'
import { Dialog, Field, Loading, LoadError, showErr, Switch } from './ui'

const hm = (t) => t.slice(0, 5)

export default function CaLamPanel() {
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [form, setForm] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => { setFailed(false); listShifts().then(r => setRows(r.data.results ?? r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load() }, [load])
  const save = async (id, data, msg) => {
    setBusy(true)
    try { await saveShift(id, data); setForm(null); toast.success(msg); load() } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const submit = () => {
    if (!form.label.trim() || !form.start_time || !form.end_time) { toast.error('Nhập đủ tên ca, giờ bắt đầu và giờ kết thúc.'); return }
    save(form.id, { label: form.label.trim(), start_time: form.start_time, end_time: form.end_time, allowed_late_minutes: Number(form.allowed_late_minutes) }, 'Đã lưu ca làm')
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  if (failed) return <LoadError onRetry={load} />
  if (!rows) return <Loading />
  return (
    <section className="cd-card">
      <div className="cd-ct"><span className="cd-ci"><IconClock size={17} /></span>Ca làm
        <button className="cd-btn s cd-r" onClick={() => setForm({ label: '', start_time: '', end_time: '', allowed_late_minutes: 5 })}><IconPlus size={15} />Thêm ca</button></div>
      {!rows.length ? <div className="cd-em">Chưa có ca nào. Thêm ca để nhân viên đăng ký được lịch làm.</div> : (
        <div style={{ overflow: 'auto' }}><table>
          <thead><tr><th>Tên ca</th><th>Giờ làm</th><th className="n">Cho phép muộn</th><th>Đang dùng</th><th aria-label="Thao tác" /></tr></thead>
          <tbody>{rows.map(s => (
            <tr key={s.id} className={s.is_active ? '' : 'off'}><td>{s.name_display}</td><td>{hm(s.start_time)} đến {hm(s.end_time)}</td><td className="n">{s.allowed_late_minutes} phút</td>
              <td className="keep"><Switch label={`Dùng ca ${s.name_display}`} checked={s.is_active} disabled={busy} onChange={v => save(s.id, { is_active: v }, v ? 'Đã dùng lại ca' : 'Đã ngưng ca')} /></td>
              <td className="n keep"><button className="cd-ib" aria-label={`Sửa ca ${s.name_display}`} onClick={() => setForm({ ...s, label: s.name_display, start_time: hm(s.start_time), end_time: hm(s.end_time) })}><IconPencil size={16} /></button></td></tr>
          ))}</tbody>
        </table></div>
      )}
      {form && (
        <Dialog title={form.id ? 'Sửa ca làm' : 'Thêm ca làm'} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          <Field label="Tên ca"><input autoFocus maxLength={50} className="cd-in" value={form.label} onChange={set('label')} /></Field>
          <Field label="Bắt đầu"><input type="time" className="cd-in" value={form.start_time} onChange={set('start_time')} /></Field>
          <Field label="Kết thúc"><input type="time" className="cd-in" value={form.end_time} onChange={set('end_time')} /></Field>
          <Field label="Cho phép muộn (phút)" help="Trong số phút này thì không tính là đi muộn."><input type="number" min={0} max={240} className="cd-in num" value={form.allowed_late_minutes} onChange={set('allowed_late_minutes')} /></Field>
        </Dialog>
      )}
    </section>
  )
}
