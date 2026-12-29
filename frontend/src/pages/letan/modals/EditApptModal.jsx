import { useState, useEffect } from 'react'
import { IconX, IconCheck } from '@tabler/icons-react'
import { updateAppointment, getServices } from '../../../api/letan'
import ClosedNote from '../../../components/common/ClosedNote'
import toast from 'react-hot-toast'

const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 120, padding: 16 }
const inp = { width: '100%', border: '1px solid #dde3ef', borderRadius: 7, padding: '8px 10px', fontSize: 13, fontFamily: 'inherit', outline: 'none', boxSizing: 'border-box' }
const lbl = { fontSize: 11, fontWeight: 600, color: '#374151', display: 'block', marginBottom: 4 }

function pad(n) { return String(n).padStart(2, '0') }

// Chi cho sua lich hen WALK-IN (le tan tao). Khach do CSKH/Tele dat lich thi ho tu sua.
export default function EditApptModal({ appt, onClose, onDone }) {
  const d0 = appt.scheduled_at ? new Date(appt.scheduled_at) : new Date()
  const [date, setDate] = useState(`${d0.getFullYear()}-${pad(d0.getMonth() + 1)}-${pad(d0.getDate())}`)
  const [time, setTime] = useState(`${pad(d0.getHours())}:${pad(d0.getMinutes())}`)
  const [service, setService] = useState(appt.service ?? '')
  const [services, setServices] = useState([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getServices().then(r => setServices(r.data?.results ?? r.data ?? [])).catch(() => {})
  }, [])

  const handleSave = async () => {
    setSaving(true)
    try {
      const payload = { scheduled_at: `${date}T${time}:00` }
      if (service !== '') payload.service = service
      const res = await updateAppointment(appt.id, payload)
      toast.success('Đã cập nhật lịch hẹn')
      onDone?.(res.data)
      onClose()
    } catch (err) {
      toast.error(err.response?.data?.detail ?? 'Lỗi cập nhật')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 400, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '16px 20px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <p style={{ fontWeight: 700, fontSize: 15, margin: 0 }}>Sửa / đổi giờ</p>
            <p style={{ fontSize: 12, color: '#6b7280', margin: 0 }}>{appt.customer_name} · Walk-in</p>
          </div>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div><label style={lbl}>Ngày</label><input type="date" style={inp} value={date} onChange={e => setDate(e.target.value)} /></div>
            <div><label style={lbl}>Giờ</label><input type="time" style={inp} value={time} onChange={e => setTime(e.target.value)} /></div>
          </div>
          <ClosedNote clinic={appt.clinic} date={date} time={time} onPick={setDate} />
          <div>
            <label style={lbl}>Dịch vụ</label>
            <select style={inp} value={service} onChange={e => setService(e.target.value)}>
              <option value="">— Chưa chọn —</option>
              {services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', paddingTop: 4 }}>
            <button onClick={onClose} style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer' }}>Hủy</button>
            <button onClick={handleSave} disabled={saving}
              style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '8px 20px', borderRadius: 7, border: 'none', background: saving ? '#d1d5db' : '#6d28d9', color: '#fff', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
              <IconCheck size={15} stroke={2.5} /> {saving ? 'Đang lưu...' : 'Lưu'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
