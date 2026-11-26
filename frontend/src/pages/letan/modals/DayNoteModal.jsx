import { useState, useEffect } from 'react'
import { IconX, IconCheck } from '@tabler/icons-react'
import { getDayNote, saveDayNote } from '../../../api/letan'
import toast from 'react-hot-toast'

const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 120, padding: 16 }

// Ghi chu ngay (ban gon): THONG BAO/QUY DINH trong ngay + tom tat read-only (nhan vien nghi).
// Noi dung thong bao giu sang hom sau toi khi sua — giong Qub-X.
export default function DayNoteModal({ date, onClose, onSaved }) {
  const [thongBao, setThongBao] = useState('')
  const [summary, setSummary] = useState({ nhan_vien_nghi: [] })
  const [carriedFrom, setCarriedFrom] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let alive = true
    getDayNote(date)
      .then(r => {
        if (!alive) return
        const d = r.data || {}
        setThongBao(d.thong_bao || '')
        setSummary(d.summary || { nhan_vien_nghi: [] })
        setCarriedFrom(d.carried_from || null)
      })
      .catch(() => {})
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [date])

  const handleSave = async () => {
    setSaving(true)
    try {
      await saveDayNote(date, { thong_bao: thongBao })
      toast.success('Đã lưu thông báo')
      onSaved?.(thongBao)
      onClose?.()
    } catch {
      toast.error('Lỗi lưu thông báo')
    } finally {
      setSaving(false)
    }
  }

  const fmtDate = (s) => { try { const [y, m, d] = s.split('-'); return `${d}/${m}/${y}` } catch { return s } }
  const nghi = summary?.nhan_vien_nghi || []

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 560, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', padding: '16px 18px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <p style={{ fontWeight: 700, fontSize: 16, margin: 0 }}>Ghi chú ngày</p>
            <p style={{ fontSize: 12, color: '#6b7280', margin: '2px 0 0' }}>Ngày {fmtDate(date)}</p>
          </div>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '16px 18px' }}>
          {loading ? (
            <div style={{ padding: 24, textAlign: 'center', color: '#9ca3af', fontSize: 13 }}>Đang tải...</div>
          ) : (
            <>
              <div style={{ fontSize: 12, fontWeight: 700, color: '#334155', display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>📢 Thông báo / Quy định trong ngày</div>
              <textarea value={thongBao} maxLength={2000} onChange={e => setThongBao(e.target.value)}
                placeholder="VD: 16h cả phòng nghỉ liên hoan. Hôm nay chạy KM peel giảm 20%. Khách VIP chị Hà 14h — ưu tiên phòng 2."
                style={{ width: '100%', minHeight: 92, border: '1px solid #dde3ef', borderRadius: 9, padding: '10px 12px', fontSize: 13, fontFamily: 'inherit', outline: 'none', boxSizing: 'border-box', resize: 'vertical' }} />
              <div style={{ textAlign: 'right', fontSize: 11, color: '#9ca3af', marginTop: 3 }}>
                {thongBao.length}/2000{carriedFrom ? ` · giữ từ ngày ${fmtDate(carriedFrom)}` : ''}
              </div>

              {/* Tóm tắt read-only */}
              <div style={{ marginTop: 16, background: '#f8fafc', border: '1px solid #eef1f6', borderRadius: 10, padding: '12px 14px' }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: .4, marginBottom: 10 }}>📋 Tình hình hôm nay · tự tổng hợp</div>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 9, fontSize: 12.5 }}>
                  <span style={{ width: 20 }}>👤</span>
                  <span style={{ color: '#64748b', width: 120, flexShrink: 0 }}>Nhân viên nghỉ</span>
                  <span style={{ flex: 1 }}>
                    {nghi.length === 0
                      ? <span style={{ color: '#94a3b8' }}>Không có ai nghỉ phép hôm nay</span>
                      : nghi.map((n, i) => (
                          <span key={i} title={`${n.type} · ${n.duration}`} style={{ display: 'inline-block', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 6, padding: '1px 7px', margin: '0 3px 3px 0', fontSize: 11.5, fontWeight: 600 }}>{n.name}</span>
                        ))}
                  </span>
                </div>
                <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 8, fontStyle: 'italic' }}>
                  Nhân viên nghỉ lấy từ Lịch ca (nghỉ phép đã duyệt). Máy / giường bảo trì sẽ hiện ở đây khi có màn Phòng realtime.
                </div>
              </div>
            </>
          )}

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', paddingTop: 14 }}>
            <button onClick={onClose} style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>Đóng</button>
            <button onClick={handleSave} disabled={saving || loading}
              style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '8px 20px', borderRadius: 7, border: 'none', background: (saving || loading) ? '#d1d5db' : '#6d28d9', color: '#fff', fontSize: 13, fontWeight: 600, cursor: (saving || loading) ? 'default' : 'pointer', fontFamily: 'inherit' }}>
              <IconCheck size={15} stroke={2.5} /> {saving ? 'Đang lưu...' : 'Lưu thông báo'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
