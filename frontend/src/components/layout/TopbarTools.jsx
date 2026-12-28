import { useState, useEffect } from 'react'
import { IconSearch, IconLock } from '@tabler/icons-react'
import NotifBell from '../notifications/NotifBell'
import HelpMenu from './HelpMenu'
import SearchModal from './SearchModal'
import CauTraLoi from './CauTraLoi'
import { useLock } from './LockProvider'
import ClinicSwitcher from './ClinicSwitcher'

/**
 * Cụm công cụ góc phải topbar (gói Topbar v1):
 *   [ô tìm kiếm] · [🔒 khóa] · [❓ trợ giúp] · [🔔 chuông]
 * Ngôn ngữ KHÔNG đặt ở đây → nằm trong Cài đặt. Thẻ avatar/tên trùng đã gỡ (đã có ở sidebar).
 */
export default function TopbarTools() {
  const lockCtx = useLock()
  const [searchOpen, setSearchOpen] = useState(false)

  // Phím tắt mở tìm kiếm: Ctrl/⌘ + K
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) {
        e.preventDefault(); setSearchOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      {/* Chuyen co so (Dot 3B) */}
      <ClinicSwitcher />
      {/* Ô tìm kiếm */}
      <button
        className="topbar-search"
        title="Tìm kiếm (Ctrl/⌘+K)"
        onClick={() => setSearchOpen(true)}
      >
        <IconSearch size={15} stroke={1.9} color="#94a3b8" />
        <span style={{ flex: 1, textAlign: 'left' }}>Tìm khách hàng…</span>
        <kbd style={{ fontSize: 10, fontWeight: 600, color: '#94a3b8', background: '#fff', border: '1px solid #dde3ef', borderRadius: 5, padding: '1px 6px' }}>⌘K</kbd>
      </button>

      {/* Nút tìm kiếm thu gọn cho màn nhỏ (<1024px) */}
      <button
        onClick={() => setSearchOpen(true)}
        title="Tìm kiếm (Ctrl/⌘+K)"
        aria-label="Tìm kiếm"
        className="topbar-search-icon"
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          width: 32, height: 32, borderRadius: 8, border: '1px solid #dde3ef',
          background: '#fff', cursor: 'pointer', flexShrink: 0,
        }}
      >
        <IconSearch size={16} stroke={1.9} color="#64748b" />
      </button>

      {/* Khóa màn hình — ẩn khi công tắc khóa đang TẮT (lúc dev) */}
      {lockCtx?.enabled && (
        <button
          onClick={() => lockCtx?.lock()}
          title="Khóa màn hình (Ctrl/⌘+Shift+L)"
          aria-label="Khóa màn hình"
          style={{
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            width: 32, height: 32, borderRadius: 8, border: '1px solid #dde3ef',
            background: '#fff', cursor: 'pointer', flexShrink: 0,
          }}
          onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
          onMouseLeave={(e) => (e.currentTarget.style.background = '#fff')}
        >
          <IconLock size={16} stroke={1.9} color="#64748b" />
        </button>
      )}

      <CauTraLoi />

      {/* Trợ giúp */}
      <HelpMenu />

      {/* Thông báo (giữ nguyên) */}
      <NotifBell />

      {searchOpen && <SearchModal onClose={() => setSearchOpen(false)} />}
    </div>
  )
}
