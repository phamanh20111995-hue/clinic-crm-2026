import { useState } from 'react'
import { IconX } from '@tabler/icons-react'
import toast from 'react-hot-toast'
import { useCan } from '../../../store/configStore'
import { createCustomerNote } from '../../../api/customerDetail'

const ACCENT = '#6d28d9'
const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 130, padding: 16 }

const CHANNELS = [
  { key: 'khai_thac', label: 'Khai thác' },
  { key: 'cham_soc',  label: 'Chăm sóc' },
  { key: 'dieu_tri',  label: 'Điều trị' },
  { key: 'noi_bo',    label: 'Nội bộ' },
]

// Ghi nhanh 1 tương tác cho khách (menu "..."). Lưu vào CustomerNote theo kênh.
export default function GhiNhanhModal({ customer, onClose, onDone }) {
  const can = useCan()
  const channels = CHANNELS.filter(c => c.key !== 'khai_thac' || can('notes.consult'))
  const [channel, setChannel] = useState('cham_soc')
  const [content, setContent] = useState('')
  const [saving, setSaving]   = useState(false)

  const save = async () => {
    if (!content.trim()) return
    setSaving(true)
    try {
      await createCustomerNote({ customer: customer.id, channel, content: content.trim() })
      toast.success('Đã ghi nhanh')
      onDone?.(); onClose()
    } catch (_) {
      toast.error('Lỗi ghi nhanh')
    } finally { setSaving(false) }
  }

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 440, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <p style={{ fontWeight: 700, fontSize: 15, margin: 0 }}>📝 Ghi nhanh</p>
            <p style={{ fontSize: 12, color: '#6b7280', margin: 0 }}>{customer.full_name}{customer.phone ? ` · ${customer.phone}` : ''}</p>
          </div>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '14px 18px' }}>
          <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#374151', marginBottom: 6 }}>Kênh</label>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {channels.map(ch => (
              <button key={ch.key} onClick={() => setChannel(ch.key)}
                style={{ padding: '6px 12px', borderRadius: 7, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', fontWeight: 600,
                  border: channel === ch.key ? `1px solid ${ACCENT}` : '1px solid #dde3ef',
                  background: channel === ch.key ? '#f5f3ff' : '#fff', color: channel === ch.key ? ACCENT : '#64748b' }}>
                {ch.label}
              </button>
            ))}
          </div>

          <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#374151', margin: '14px 0 6px' }}>Nội dung</label>
          <textarea value={content} onChange={e => setContent(e.target.value)} autoFocus
            onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) save() }}
            placeholder="Ghi nhanh một tương tác/ghi chú… (Ctrl+Enter lưu)" rows={4}
            style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', border: '1px solid #dde3ef', borderRadius: 8, padding: '9px 11px', fontSize: 13, fontFamily: 'inherit', outline: 'none', color: '#111827', background: '#fff' }} />

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', paddingTop: 14 }}>
            <button onClick={onClose} style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>Đóng</button>
            <button onClick={save} disabled={saving || !content.trim()}
              style={{ padding: '8px 18px', borderRadius: 7, border: 'none', background: saving || !content.trim() ? '#c4b5fd' : ACCENT, color: '#fff', fontSize: 13, fontWeight: 700, cursor: saving || !content.trim() ? 'default' : 'pointer', fontFamily: 'inherit' }}>
              {saving ? 'Đang lưu…' : 'Lưu'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
