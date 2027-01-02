import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconSearch, IconX, IconUser, IconPhone } from '@tabler/icons-react'
import { getCustomers } from '../../api/customers'
import { getKhoKhach } from '../../api/anh'
import { useCan } from '../../store/configStore'

/**
 * Tìm kiếm nhanh (command palette) — v1: tìm KHÁCH HÀNG theo tên/SĐT.
 * Backend tự lọc theo quyền của người đang đăng nhập (mỗi người chỉ thấy KH được phép).
 * Mở bằng nút 🔍 trên topbar hoặc Ctrl/⌘ + K. Điều hướng: ↑/↓ chọn, Enter mở, Esc đóng.
 */
export default function SearchModal({ onClose }) {
  const navigate = useNavigate(), khoAnh = useCan()('photos.all')
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [sel, setSel] = useState(0)
  const inputRef = useRef(null)
  const reqId = useRef(0)

  useEffect(() => { inputRef.current?.focus() }, [])

  // Tìm (debounce 280ms)
  useEffect(() => {
    const term = q.trim()
    if (term.length < 1) { setResults([]); setLoading(false); return }
    setLoading(true)
    const myId = ++reqId.current
    const t = setTimeout(async () => {
      try {
        const [res, kho] = await Promise.all([getCustomers({ search: term, page_size: 8 }).catch(e => { if (khoAnh) return { data: [] }; throw e }), khoAnh ? getKhoKhach({ q: term }).then(r => r.data.results, () => []) : []])
        if (myId !== reqId.current) return   // bỏ kết quả cũ (race)
        const data = res.data?.results ?? res.data ?? []
        const l = Array.isArray(data) ? data.slice(0, 8) : []
        setResults([...l, ...kho.filter(k => !l.some(c => c.id === k.id)).slice(0, 6).map(k => ({ id: k.id, full_name: k.name || k.code, chiAnh: !k.mine }))])   // khách của người khác: chỉ mở được kho ảnh
        setSel(0)
      } catch {
        if (myId === reqId.current) setResults([])
      } finally {
        if (myId === reqId.current) setLoading(false)
      }
    }, 280)
    return () => clearTimeout(t)
  }, [q, khoAnh])

  const openItem = useCallback((item) => {
    if (!item) return
    navigate(`/customers/${item.id}${item.chiAnh ? '?tab=anh' : ''}`)
    onClose()
  }, [navigate, onClose])

  const onKeyDown = (e) => {
    if (e.key === 'Escape') { onClose(); return }
    if (e.key === 'ArrowDown') { e.preventDefault(); setSel((s) => Math.min(s + 1, results.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); openItem(results[sel]) }
  }

  return (
    <div
      onMouseDown={onClose}
      style={{ position: 'fixed', inset: 0, zIndex: 9000, background: 'rgba(15,23,42,.45)', display: 'flex', alignItems: 'flex-start', justifyContent: 'center', paddingTop: '12vh' }}
    >
      <div
        onMouseDown={(e) => e.stopPropagation()}
        style={{ width: 'min(560px,94vw)', background: '#fff', borderRadius: 14, boxShadow: '0 24px 64px rgba(0,0,0,.28)', overflow: 'hidden' }}
      >
        {/* Ô nhập */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '14px 16px', borderBottom: '1px solid #f1f5f9' }}>
          <IconSearch size={18} stroke={1.9} color="#94a3b8" />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Tìm khách hàng theo tên hoặc số điện thoại…"
            style={{ flex: 1, border: 'none', outline: 'none', fontSize: 14.5, color: '#0f2044', background: 'transparent', fontFamily: 'inherit' }}
          />
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#94a3b8', display: 'flex' }}><IconX size={18} /></button>
        </div>

        {/* Kết quả */}
        <div style={{ maxHeight: 360, overflowY: 'auto' }}>
          {q.trim().length < 1 ? (
            <div style={{ padding: 28, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>
              Gõ tên hoặc số điện thoại để tìm khách hàng.
            </div>
          ) : loading ? (
            <div style={{ padding: 28, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>Đang tìm…</div>
          ) : results.length === 0 ? (
            <div style={{ padding: 28, textAlign: 'center', color: '#94a3b8', fontSize: 12.5 }}>Không tìm thấy khách hàng phù hợp.</div>
          ) : (
            results.map((c, i) => (
              <div
                key={c.id}
                onMouseEnter={() => setSel(i)}
                onClick={() => openItem(c)}
                style={{
                  display: 'flex', alignItems: 'center', gap: 12, padding: '10px 16px', cursor: 'pointer',
                  background: i === sel ? '#f3e8ff' : '#fff',
                }}
              >
                <div style={{ width: 32, height: 32, borderRadius: '50%', background: '#ede9fe', color: '#6d28d9', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                  <IconUser size={16} stroke={1.9} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 13.5, fontWeight: 600, color: '#0f2044', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {c.full_name || '(Chưa có tên)'}
                  </div>
                  {c.phone && (
                    <div style={{ fontSize: 12, color: '#64748b', display: 'flex', alignItems: 'center', gap: 4 }}>
                      <IconPhone size={12} /> {c.phone}
                    </div>
                  )}
                </div>
                {c.chiAnh && <span style={{ fontSize: 10.5, color: '#6d28d9', background: '#f1ebfd', borderRadius: 99, padding: '2px 8px', whiteSpace: 'nowrap' }}>Chỉ xem ảnh</span>}
                {c.status && (
                  <span style={{ fontSize: 10.5, color: '#64748b', background: '#f1f5f9', borderRadius: 99, padding: '2px 8px', whiteSpace: 'nowrap' }}>{c.status}</span>
                )}
              </div>
            ))
          )}
        </div>

        {/* Chân */}
        <div style={{ padding: '8px 16px', borderTop: '1px solid #f1f5f9', display: 'flex', gap: 14, fontSize: 10.5, color: '#94a3b8' }}>
          <span><b>↑↓</b> chọn</span>
          <span><b>Enter</b> mở hồ sơ</span>
          <span><b>Esc</b> đóng</span>
        </div>
      </div>
    </div>
  )
}
