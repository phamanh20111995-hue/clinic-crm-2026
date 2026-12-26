import { useState } from 'react'
import { IconX } from '@tabler/icons-react'
import { useCatalog, useSetting } from '../../../store/configStore'

const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 120, padding: 16 }

// reason: 'huy' | 'khong_den' | 'chua_chot'. Danh sach ly do + co bat buoc hay khong: Cai dat > Ly do ket thuc luot.
const CFG = {
  huy:       { title: 'Huỷ lịch hẹn',       prompt: 'Vì sao huỷ lịch hẹn này? Lý do được lưu vào hồ sơ.',                       confirm: 'Huỷ lịch hẹn',       btn: '#dc2626', btnOff: '#f1c7c7' },
  khong_den: { title: 'Đánh dấu không đến', prompt: 'Vì sao khách không đến? Lý do được lưu vào hồ sơ.',                        confirm: 'Xác nhận không đến', btn: '#dc2626', btnOff: '#f1c7c7' },
  chua_chot: { title: 'Đánh dấu chưa chốt', prompt: 'Khách tư vấn xong chưa chốt? Ghi lý do để Sale chăm lại (giá, về bàn người nhà, so sánh nơi khác...).', confirm: 'Xác nhận chưa chốt', btn: '#ea580c', btnOff: '#f6c9a3' },
}

export default function CancelApptModal({ appt, reason = 'huy', onClose, onConfirm }) {
  const [note, setNote] = useState('')
  const [reasonId, setReasonId] = useState(null)
  const reasons = useCatalog(`end_${CFG[reason] ? reason : 'huy'}`).filter(r => r.is_active)
  const required = useSetting(`end.require_${CFG[reason] ? reason : 'huy'}`, true)
  const [saving, setSaving] = useState(false)
  const cfg = CFG[reason] || CFG.huy
  const canConfirm = (!required || !!reasonId || note.trim().length > 0) && !saving

  const handleConfirm = async () => {
    if (!canConfirm) return
    setSaving(true)
    try { await onConfirm?.(note.trim(), reasonId); onClose?.() }
    finally { setSaving(false) }
  }

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 420, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '16px 20px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <p style={{ fontWeight: 700, fontSize: 15, margin: 0 }}>{cfg.title}</p>
            <p style={{ fontSize: 12, color: '#6b7280', margin: 0 }}>{appt.customer_name}{appt.customer_phone ? ` · ${appt.customer_phone}` : ''}</p>
          </div>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '16px 20px' }}>
          <p style={{ fontSize: 13, color: '#374151', margin: '0 0 10px' }}>{cfg.prompt}</p>
          {reasons.length > 0 && (
            <div role="radiogroup" aria-label="Lý do" style={{ display: 'flex', flexWrap: 'wrap', gap: 7, marginBottom: 10 }}>
              {reasons.map(r => {
                const on = r.id === reasonId
                return <button key={r.id} type="button" role="radio" aria-checked={on} onClick={() => setReasonId(on ? null : r.id)}
                  style={{ padding: '6px 12px', borderRadius: 8, fontSize: 12.5, cursor: 'pointer', fontFamily: 'inherit', border: `1px solid ${on ? '#6d28d9' : '#dde3ef'}`, background: on ? '#ede9fe' : '#fff', color: on ? '#5b21b6' : '#374151', fontWeight: on ? 600 : 400 }}>{r.name}</button>
              })}
            </div>
          )}
          <textarea autoFocus={!reasons.length} value={note} maxLength={500} onChange={e => setNote(e.target.value)} placeholder={reasons.length ? 'Ghi chú thêm (không bắt buộc nếu đã chọn lý do)' : 'Lý do...'}
            style={{ width: '100%', minHeight: 90, border: '1px solid #dde3ef', borderRadius: 8, padding: '10px 12px', fontSize: 13, fontFamily: 'inherit', outline: 'none', boxSizing: 'border-box', resize: 'vertical' }} />
          <div style={{ textAlign: 'right', fontSize: 11, color: '#9ca3af', marginTop: 4 }}>{note.length}/500</div>

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', paddingTop: 8 }}>
            <button onClick={onClose} style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>Đóng</button>
            <button onClick={handleConfirm} disabled={!canConfirm}
              style={{ padding: '8px 20px', borderRadius: 7, border: 'none', background: canConfirm ? cfg.btn : cfg.btnOff, color: '#fff', fontSize: 13, fontWeight: 600, cursor: canConfirm ? 'pointer' : 'not-allowed', fontFamily: 'inherit' }}>
              {saving ? 'Đang lưu...' : cfg.confirm}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
