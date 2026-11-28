import { useState, useEffect, useCallback } from 'react'
import useAuthStore from '../../../store/authStore'
import { getUserRole } from '../../../utils/rolesV2'
import { getCustomerNotes, createCustomerNote, deleteCustomerNote } from '../../../api/customerDetail'

const ACCENT = '#6d28d9'

const CHANNELS = [
  { key: 'khai_thac', label: 'Khai thác' },
  { key: 'cham_soc',  label: 'Chăm sóc' },
  { key: 'dieu_tri',  label: 'Điều trị' },
  { key: 'noi_bo',    label: 'Nội bộ' },
]

function fmtDateTime(s) {
  if (!s) return '—'
  return new Date(s).toLocaleString('vi', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function NoteAvatar({ name }) {
  const initial = (name || '?')[0].toUpperCase()
  return (
    <div style={{ width: 32, height: 32, borderRadius: '50%', background: ACCENT, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 13, flexShrink: 0 }}>
      {initial}
    </div>
  )
}

export default function TuongTacTab({ customer }) {
  const currentUser = useAuthStore(s => s.user)
  const role = getUserRole(currentUser)

  // Phan quyen kenh: BS/KTV khong xem kenh Khai thac
  const visibleChannels = CHANNELS.filter(c => !(['BS', 'KTV'].includes(role) && c.key === 'khai_thac'))
  const [activeChannel, setActiveChannel] = useState(visibleChannels[0]?.key || 'cham_soc')
  const [notes, setNotes]               = useState([])
  const [loadingNotes, setLoadingNotes] = useState(false)
  const [noteText, setNoteText]         = useState('')
  const [sending, setSending]           = useState(false)

  const loadNotes = useCallback(() => {
    if (!customer?.id) return
    setLoadingNotes(true)
    getCustomerNotes(customer.id, activeChannel)
      .then(res => setNotes(res.data?.results ?? res.data ?? []))
      .catch(() => {})
      .finally(() => setLoadingNotes(false))
  }, [customer?.id, activeChannel])
  useEffect(() => { loadNotes() }, [loadNotes])

  const handleSend = async () => {
    if (!noteText.trim()) return
    setSending(true)
    try {
      await createCustomerNote({ customer: customer.id, channel: activeChannel, content: noteText.trim() })
      setNoteText(''); loadNotes()
    } catch (_) {} finally { setSending(false) }
  }
  const handleDelete = async (noteId) => {
    if (!window.confirm('Xóa ghi chú này?')) return
    try { await deleteCustomerNote(noteId); loadNotes() } catch (_) {}
  }
  const canDelete = (note) => note.author === currentUser?.id || ['QUAN_LY', 'CHU_DN'].includes(role)

  const chLabel = CHANNELS.find(c => c.key === activeChannel)?.label ?? ''

  return (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
      {/* Header + lọc kênh */}
      <div style={{ padding: '11px 16px', borderBottom: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <b style={{ fontSize: 13 }}>Tương tác đa kênh</b>
        <div style={{ display: 'flex', gap: 6, marginLeft: 'auto', flexWrap: 'wrap' }}>
          {visibleChannels.map(ch => (
            <button key={ch.key} onClick={() => setActiveChannel(ch.key)}
              style={{ padding: '5px 12px', borderRadius: 7, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', fontWeight: 600,
                border: activeChannel === ch.key ? `1px solid ${ACCENT}` : '1px solid #dde3ef',
                background: activeChannel === ch.key ? '#f5f3ff' : '#fff', color: activeChannel === ch.key ? ACCENT : '#64748b' }}>
              {ch.label}
            </button>
          ))}
        </div>
      </div>

      {/* Composer */}
      <div style={{ padding: '14px 16px', borderBottom: '1px solid #f1f5f9', background: '#fafafa' }}>
        <textarea value={noteText} onChange={e => setNoteText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) handleSend() }}
          placeholder={`Ghi tương tác kênh ${chLabel}… (Ctrl+Enter gửi)`}
          rows={3}
          style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', border: '1px solid #dde3ef', borderRadius: 7, padding: '9px 11px', fontSize: 12.5, fontFamily: 'inherit', outline: 'none', color: '#111827', background: '#fff' }} />
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 8 }}>
          <button onClick={handleSend} disabled={sending || !noteText.trim()}
            style={{ padding: '7px 20px', borderRadius: 7, border: 'none', background: sending || !noteText.trim() ? '#d1d5db' : ACCENT, color: '#fff', fontSize: 12.5, fontWeight: 700, cursor: sending || !noteText.trim() ? 'default' : 'pointer' }}>
            {sending ? 'Đang gửi…' : 'Ghi tương tác'}
          </button>
        </div>
      </div>

      {/* Danh sách */}
      <div style={{ padding: '12px 16px', display: 'flex', flexDirection: 'column', gap: 12 }}>
        {loadingNotes ? (
          <p style={{ fontSize: 12.5, color: '#9ca3af', textAlign: 'center', padding: '28px 0', margin: 0 }}>Đang tải…</p>
        ) : notes.length === 0 ? (
          <div style={{ textAlign: 'center', color: '#94a3b8', padding: '32px 0' }}>
            <div style={{ fontSize: 26, marginBottom: 6 }}>💬</div>
            <p style={{ fontSize: 12.5, margin: 0 }}>Chưa có tương tác ở kênh {chLabel}</p>
          </div>
        ) : notes.map(note => (
          <div key={note.id} style={{ display: 'flex', gap: 11, alignItems: 'flex-start' }}>
            <NoteAvatar name={note.author_name} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 4 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                  <span style={{ fontSize: 12.5, fontWeight: 700, color: '#111827' }}>{note.author_name}</span>
                  {note.appointment_label && (
                    <span style={{ fontSize: 9.5, fontWeight: 600, background: '#f1f5f9', color: '#64748b', padding: '1px 6px', borderRadius: 99, whiteSpace: 'nowrap' }}>{note.appointment_label}</span>
                  )}
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
                  <span style={{ fontSize: 10.5, color: '#9ca3af' }}>{fmtDateTime(note.created_at)}</span>
                  {canDelete(note) && (
                    <button onClick={() => handleDelete(note.id)} title="Xóa tương tác"
                      style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af', padding: 2, lineHeight: 1, fontSize: 12 }}>✕</button>
                  )}
                </div>
              </div>
              <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#374151', whiteSpace: 'pre-wrap', wordBreak: 'break-word', background: '#f8fafc', borderRadius: 6, padding: '8px 11px', borderLeft: `3px solid ${ACCENT}` }}>
                {note.content}
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
