import { useState, useEffect } from 'react'
import { IconX, IconSearch, IconAlertTriangle } from '@tabler/icons-react'
import toast from 'react-hot-toast'
import { searchCustomers, mergeCustomer } from '../../../api/customerDetail'

const ACCENT = '#6d28d9'
const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 130, padding: 16 }

// Gộp khách B (source) VÀO khách đang xem (target). Dữ liệu của B chuyển sang target, B bị ẩn.
export default function MergeModal({ customer, onClose, onMerged }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [picked, setPicked]   = useState(null)   // khách B được chọn
  const [merging, setMerging] = useState(false)

  useEffect(() => {
    if (q.trim().length < 2) { setResults([]); return }
    setLoading(true)
    const t = setTimeout(() => {
      searchCustomers(q.trim())
        .then(r => setResults((r.data?.results ?? r.data ?? []).filter(c => c.id !== customer.id)))
        .catch(() => setResults([]))
        .finally(() => setLoading(false))
    }, 350)
    return () => clearTimeout(t)
  }, [q, customer.id])

  const doMerge = async () => {
    if (!picked) return
    setMerging(true)
    try {
      const { data } = await mergeCustomer(customer.id, picked.id)
      toast.success(data?.detail ?? 'Đã gộp khách')
      onMerged?.()
    } catch (err) {
      toast.error(err.response?.data?.detail ?? 'Lỗi gộp khách')
    } finally { setMerging(false) }
  }

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && !merging && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 480, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
          <div>
            <p style={{ fontWeight: 700, fontSize: 15, margin: 0 }}>🔀 Gộp với khách khác</p>
            <p style={{ fontSize: 12, color: '#6b7280', margin: 0 }}>Giữ lại: {customer.full_name}{customer.phone ? ` · ${customer.phone}` : ''}</p>
          </div>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '14px 18px' }}>
          {!picked ? (
            <>
              <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#374151', marginBottom: 6 }}>Tìm khách cần gộp (sẽ bị ẩn sau khi gộp)</label>
              <div style={{ position: 'relative' }}>
                <IconSearch size={15} style={{ position: 'absolute', left: 10, top: 10, color: '#9ca3af' }} />
                <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Tên hoặc số điện thoại…"
                  style={{ width: '100%', boxSizing: 'border-box', border: '1px solid #dde3ef', borderRadius: 8, padding: '9px 11px 9px 32px', fontSize: 13, fontFamily: 'inherit', outline: 'none' }} />
              </div>
              <div style={{ marginTop: 10, maxHeight: 280, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
                {loading ? (
                  <p style={{ fontSize: 12.5, color: '#9ca3af', textAlign: 'center', padding: '18px 0', margin: 0 }}>Đang tìm…</p>
                ) : q.trim().length < 2 ? (
                  <p style={{ fontSize: 12.5, color: '#cbd5e1', textAlign: 'center', padding: '18px 0', margin: 0 }}>Nhập ≥ 2 ký tự để tìm</p>
                ) : results.length === 0 ? (
                  <p style={{ fontSize: 12.5, color: '#9ca3af', textAlign: 'center', padding: '18px 0', margin: 0 }}>Không tìm thấy khách khác</p>
                ) : results.map(c => (
                  <button key={c.id} onClick={() => setPicked(c)}
                    style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, textAlign: 'left', border: '1px solid #dde3ef', background: '#fff', borderRadius: 8, padding: '9px 12px', cursor: 'pointer', fontFamily: 'inherit' }}
                    onMouseEnter={e => e.currentTarget.style.background = '#f5f3ff'} onMouseLeave={e => e.currentTarget.style.background = '#fff'}>
                    <span style={{ fontSize: 13, fontWeight: 600, color: '#0f2044' }}>{c.full_name}</span>
                    <span style={{ fontSize: 12, color: '#64748b' }}>{c.phone}</span>
                  </button>
                ))}
              </div>
            </>
          ) : (
            <>
              <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 10, padding: '12px 14px' }}>
                <IconAlertTriangle size={18} style={{ color: '#b45309', flexShrink: 0, marginTop: 1 }} />
                <div style={{ fontSize: 12.5, color: '#92400e', lineHeight: 1.55 }}>
                  Gộp <b>{picked.full_name}</b> ({picked.phone}) vào <b>{customer.full_name}</b>.<br />
                  Toàn bộ lịch hẹn, hợp đồng, gói, cọc, ảnh, ghi chú của <b>{picked.full_name}</b> sẽ chuyển sang <b>{customer.full_name}</b>, rồi <b>{picked.full_name}</b> bị ẩn khỏi danh sách. Thao tác này không tự hoàn tác.
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'space-between', paddingTop: 16 }}>
                <button onClick={() => setPicked(null)} disabled={merging}
                  style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>← Chọn lại</button>
                <button onClick={doMerge} disabled={merging}
                  style={{ padding: '8px 18px', borderRadius: 7, border: 'none', background: merging ? '#c4b5fd' : ACCENT, color: '#fff', fontSize: 13, fontWeight: 700, cursor: merging ? 'default' : 'pointer', fontFamily: 'inherit' }}>
                  {merging ? 'Đang gộp…' : 'Gộp khách'}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
