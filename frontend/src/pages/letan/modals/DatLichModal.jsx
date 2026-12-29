import { useVisitTypes } from '../../../store/configStore'
import { useState, useEffect } from 'react'
import { IconX } from '@tabler/icons-react'
import { createAppointment, getServices } from '../../../api/letan'
import ClosedNote from '../../../components/common/ClosedNote'
import toast from 'react-hot-toast'

const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 120, padding: 16 }
const fl = { display: 'block', fontSize: 12, fontWeight: 600, color: '#374151', margin: '12px 0 5px' }
const inp = { width: '100%', border: '1px solid #dde3ef', borderRadius: 8, padding: '9px 11px', fontSize: 13, fontFamily: 'inherit', outline: 'none', boxSizing: 'border-box', background: '#fff' }

function addDays(n) {
  const d = new Date(); d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

// Dat 1 lich hen MOI (ngay tuong lai) cho khach — vd khach chua chot nhung hen quay lai.
// Luot cu (chua_chot) GIU NGUYEN; day la lich moi trang thai 'Da dat'.
export default function DatLichModal({ appt, onClose, onDone }) {
  const cid = appt.customer ?? appt.customer_detail?.id
  const [services, setServices] = useState([])
  const [date, setDate]         = useState(addDays(1))
  const [time, setTime]         = useState('09:00')
  const visits = useVisitTypes()
  const [picked, setVisit]   = useState('tai_kham')
  const visitType = visits.active.some(v => v.code === picked) ? picked : 'tu_van'
  const [serviceId, setService] = useState(appt.service ? String(appt.service) : '')
  const [notes, setNotes]       = useState('')
  const [saving, setSaving]     = useState(false)

  useEffect(() => {
    getServices().then(r => setServices(r.data?.results ?? r.data ?? [])).catch(() => {})
  }, [])

  const canSave = cid && date && time && !saving

  const submit = async () => {
    if (!canSave) return
    setSaving(true)
    try {
      const { data } = await createAppointment({
        customer: cid,
        scheduled_at: `${date}T${time}:00`,
        visit_type: visitType,
        service: serviceId ? Number(serviceId) : undefined,
        notes,
      })
      toast.success(`Đã đặt lịch quay lại · ${date} ${time}`)
      onDone?.(data); onClose()
    } catch (err) {
      const d = err.response?.data
      toast.error(d?.detail ?? d?.scheduled_at?.[0] ?? d?.customer?.[0] ?? 'Lỗi đặt lịch')
    } finally { setSaving(false) }
  }

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 400, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <p style={{ fontWeight: 700, fontSize: 15, margin: 0 }}>📅 Đặt lịch quay lại</p>
            <p style={{ fontSize: 12, color: '#6b7280', margin: 0 }}>{appt.customer_name}{appt.customer_phone ? ` · ${appt.customer_phone}` : ''}</p>
          </div>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '14px 18px' }}>
          <div style={{ display: 'flex', gap: 10 }}>
            <div style={{ flex: 1 }}>
              <label style={{ ...fl, marginTop: 0 }}>Ngày quay lại *</label>
              <input type="date" value={date} min={addDays(0)} onChange={e => setDate(e.target.value)} style={inp} />
            </div>
            <div style={{ width: 110 }}>
              <label style={{ ...fl, marginTop: 0 }}>Giờ *</label>
              <input type="time" value={time} onChange={e => setTime(e.target.value)} style={inp} />
            </div>
          </div>

          <ClosedNote date={date} time={time} onPick={setDate} style={{ marginTop: 10 }} />
          <label style={fl}>Loại lượt</label>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {visits.active.map(({ code: v, name: label }) => (
              <button key={v} onClick={() => setVisit(v)}
                style={{ flex: '1 0 auto', padding: '7px 10px', borderRadius: 7, fontSize: 12.5, cursor: 'pointer', fontFamily: 'inherit',
                  border: visitType === v ? '1px solid #b45309' : '1px solid #dde3ef', background: visitType === v ? '#fff7ed' : '#fff', color: visitType === v ? '#b45309' : '#64748b', fontWeight: visitType === v ? 600 : 400 }}>
                {label}
              </button>
            ))}
          </div>

          <label style={fl}>Dịch vụ (điền sẵn từ lượt trước)</label>
          <select value={serviceId} onChange={e => setService(e.target.value)} style={inp}>
            <option value="">— Chưa chọn —</option>
            {services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>

          <label style={fl}>Ghi chú</label>
          <textarea value={notes} maxLength={500} onChange={e => setNotes(e.target.value)} placeholder="VD: khách hẹn quay lại xem thêm sau khi bàn với gia đình"
            style={{ ...inp, minHeight: 56, resize: 'vertical' }} />

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', paddingTop: 14 }}>
            <button onClick={onClose} style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>Đóng</button>
            <button onClick={submit} disabled={!canSave}
              style={{ padding: '8px 18px', borderRadius: 7, border: 'none', background: canSave ? '#b45309' : '#e7c9a3', color: '#fff', fontSize: 13, fontWeight: 600, cursor: canSave ? 'pointer' : 'not-allowed', fontFamily: 'inherit' }}>
              {saving ? 'Đang đặt...' : 'Tạo lịch quay lại'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
