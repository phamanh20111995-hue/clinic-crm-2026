import { useState, useEffect, useRef } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import useAuthStore from '../../store/authStore'
import { getNavGroups } from '../../utils/rolesV2'
import { useCan, useRoleLabel } from '../../store/configStore'
import { useDonCount } from '../../store/donStore'
import { logout as apiLogout } from '../../api/auth'

// ── Sidebar v2 — nhóm + menu "Công việc theo bộ phận" xổ + hồ sơ ở đáy ──
export default function SidebarV2() {
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()
  const location = useLocation()
  const roleLabel = useRoleLabel()
  const wait = useDonCount().count
  const groups = getNavGroups(useCan())
  const [openDept, setOpenDept] = useState(true)
  const [menuOpen, setMenuOpen] = useState(false)
  const pfRef = useRef(null)
  useEffect(() => {
    if (!menuOpen) return
    const onDoc = (e) => { if (pfRef.current && !pfRef.current.contains(e.target)) setMenuOpen(false) }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [menuOpen])
  const go = (path) => { setMenuOpen(false); navigate(path) }

  const MenuItem = ({ ic, label, onClick, danger }) => (
    <button onClick={onClick}
      style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', border: 'none', background: 'transparent', color: danger ? '#fca5a5' : '#cbd5e1', fontSize: 12.5, cursor: 'pointer', padding: '9px 10px', borderRadius: 8, textAlign: 'left', fontFamily: 'inherit' }}
      onMouseEnter={e => { e.currentTarget.style.background = danger ? 'rgba(239,68,68,.16)' : 'rgba(255,255,255,.07)'; e.currentTarget.style.color = '#fff' }}
      onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = danger ? '#fca5a5' : '#cbd5e1' }}>
      <span style={{ width: 18, textAlign: 'center', flexShrink: 0 }}>{ic}</span>{label}
    </button>
  )

  const isActive = (path) =>
    path === '/' ? location.pathname === '/' : location.pathname === path || location.pathname.startsWith(path + '/')

  const handleLogout = async () => {
    try { await apiLogout() } catch {}
    logout()
    navigate('/login', { replace: true })
  }

  const initials = (name) => (name ?? 'Tôi').trim().split(' ').slice(-2).map(w => w[0]).join('').toUpperCase()

  // ── styles ──
  const headerStyle = { fontSize: 9.5, fontWeight: 700, letterSpacing: '.7px', color: '#5b6b86', textTransform: 'uppercase', padding: '9px 16px 3px' }
  const itemBase = { display: 'flex', alignItems: 'center', gap: 10, padding: '5px 12px', margin: '1px 8px', borderRadius: 8, cursor: 'pointer', fontSize: 12.5, color: '#cbd5e1', border: 'none', background: 'transparent', width: 'calc(100% - 16px)', textAlign: 'left', fontFamily: 'inherit', textDecoration: 'none' }
  const activeStyle = { background: 'var(--violet)', color: '#fff', fontWeight: 600 }

  const RightTag = ({ it }) => {
    if (it.badge) return <span style={{ marginLeft: 'auto', background: '#dc2626', color: '#fff', fontSize: 9, fontWeight: 700, borderRadius: 99, padding: '1px 6px' }}>{it.badge}</span>
    if (it.beta)  return <span style={{ marginLeft: 'auto', background: '#1e293b', color: '#a5b4fc', fontSize: 8.5, fontWeight: 700, border: '1px solid #4f46e5', borderRadius: 99, padding: '1px 6px' }}>Beta</span>
    return null
  }

  const NavItem = ({ it }) => {
    const active = isActive(it.path)
    const Icon = it.Icon
    return (
      <button
        onClick={() => navigate(it.path)}
        title={it.label}
        style={{ ...itemBase, ...(active ? activeStyle : {}) }}
        onMouseEnter={e => { if (!active) e.currentTarget.style.background = 'rgba(255,255,255,.06)' }}
        onMouseLeave={e => { if (!active) e.currentTarget.style.background = 'transparent' }}
      >
        {Icon && <Icon size={18} stroke={1.6} style={{ flexShrink: 0, opacity: .9 }} />}
        <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{it.label}</span>
        <RightTag it={it} />
      </button>
    )
  }

  // mục con bộ phận (thụt lề + chấm)
  const SubItem = ({ it }) => {
    const active = isActive(it.path)
    return (
      <button
        onClick={() => navigate(it.path)}
        title={it.label}
        style={{ ...itemBase, paddingLeft: 28, fontSize: 12.5, ...(active ? activeStyle : {}) }}
        onMouseEnter={e => { if (!active) e.currentTarget.style.background = 'rgba(255,255,255,.06)' }}
        onMouseLeave={e => { if (!active) e.currentTarget.style.background = 'transparent' }}
      >
        <span style={{ width: 6, height: 6, borderRadius: '50%', background: active ? '#fff' : '#475569', flexShrink: 0 }} />
        <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{it.label}</span>
      </button>
    )
  }

  return (
    <aside className="sidebar-v2" style={{ alignItems: 'stretch', overflow: 'hidden', background: 'linear-gradient(180deg,#0f2044,#0b1731)' }}>
      {/* Brand */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '11px 14px 10px', borderBottom: '1px solid rgba(255,255,255,.08)' }}>
        <div style={{ width: 32, height: 32, borderRadius: 9, background: 'var(--violet)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 16, flexShrink: 0 }}>🪷</div>
        <div style={{ lineHeight: 1.2 }}>
          <div style={{ fontWeight: 800, color: '#fff', fontSize: 15, letterSpacing: '.3px' }}>RIO CRM</div>
          <div style={{ fontSize: 9.5, color: '#8294b4', fontWeight: 500 }}>Phòng Khám Da liễu</div>
        </div>
      </div>

      {/* Nav */}
      <nav style={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', padding: '4px 0 10px' }}>
        {groups.map((g, gi) => (
          <div key={gi}>
            {g.header && <div style={headerStyle}>{g.header}</div>}
            {g.expand ? (
              <>
                <button
                  onClick={() => setOpenDept(o => !o)}
                  style={{ ...itemBase }}
                  onMouseEnter={e => e.currentTarget.style.background = 'rgba(255,255,255,.06)'}
                  onMouseLeave={e => e.currentTarget.style.background = 'transparent'}
                >
                  {g.expand.Icon && <g.expand.Icon size={18} stroke={1.6} style={{ flexShrink: 0, opacity: .9 }} />}
                  <span style={{ whiteSpace: 'nowrap' }}>{g.expand.label}</span>
                  <span style={{ marginLeft: 'auto', transition: 'transform .15s', transform: openDept ? 'rotate(90deg)' : 'none', opacity: .7 }}>▸</span>
                </button>
                <div style={{ overflow: 'hidden', maxHeight: openDept ? 600 : 0, transition: 'max-height .22s ease' }}>
                  {g.expand.items.map(it => <SubItem key={it.key} it={it} />)}
                </div>
              </>
            ) : (
              g.items.map(it => <NavItem key={it.key} it={it.key === 'lichdx' && wait ? { ...it, badge: wait > 99 ? '99+' : wait } : it} />)
            )}
          </div>
        ))}
      </nav>

      {/* Hồ sơ ở đáy — bấm bật menu (kiểu Windows Start) */}
      <div ref={pfRef} style={{ position: 'relative', borderTop: '1px solid rgba(255,255,255,.08)', padding: 8 }}>
        {menuOpen && (
          <div style={{ position: 'absolute', left: 8, right: 8, bottom: '100%', marginBottom: 6, background: '#131f38', border: '1px solid rgba(255,255,255,.1)', borderRadius: 11, boxShadow: '0 -10px 30px rgba(0,0,0,.4)', padding: 6, zIndex: 60 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9, padding: '8px 10px 10px', borderBottom: '1px solid rgba(255,255,255,.08)', marginBottom: 4 }}>
              <div style={{ width: 30, height: 30, borderRadius: '50%', background: '#5b4b9e', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 12, flexShrink: 0 }}>{initials(user?.display_name)}</div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 12.5, fontWeight: 700, color: '#fff', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{user?.display_name ?? 'Tôi'}</div>
                <div style={{ fontSize: 10, color: '#8294b4' }}>{roleLabel}</div>
              </div>
            </div>
            <MenuItem ic="👤" label="Thông tin của tôi" onClick={() => go('/me')} />
            <MenuItem ic="✎" label="Chỉnh sửa hồ sơ" onClick={() => go('/me?tab=hoso')} />
            <MenuItem ic="🧾" label="Phiếu lương của tôi" onClick={() => go('/me?tab=luong')} />
            <MenuItem ic="🔑" label="Đổi mật khẩu" onClick={() => go('/me?tab=hoso')} />
            <div style={{ height: 1, background: 'rgba(255,255,255,.08)', margin: '5px 6px' }} />
            <MenuItem ic="⎋" label="Đăng xuất" danger onClick={() => { setMenuOpen(false); handleLogout() }} />
          </div>
        )}
        <button onClick={() => setMenuOpen(o => !o)} title="Tài khoản"
          style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', border: 'none', background: (menuOpen || isActive('/me')) ? 'rgba(255,255,255,.08)' : 'transparent', borderRadius: 9, padding: 8, cursor: 'pointer', textAlign: 'left', fontFamily: 'inherit' }}
          onMouseEnter={e => { if (!menuOpen && !isActive('/me')) e.currentTarget.style.background = 'rgba(255,255,255,.06)' }}
          onMouseLeave={e => { if (!menuOpen && !isActive('/me')) e.currentTarget.style.background = 'transparent' }}>
          <div style={{ position: 'relative', width: 34, height: 34, borderRadius: '50%', background: '#5b4b9e', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 12.5, flexShrink: 0 }}>
            {initials(user?.display_name)}
            <span style={{ position: 'absolute', right: -1, bottom: -1, width: 10, height: 10, borderRadius: '50%', background: '#22c55e', border: '2px solid #0b1731' }} />
          </div>
          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: '#fff', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{user?.display_name ?? 'Tôi'}</div>
            <div style={{ fontSize: 10.5, color: '#8294b4', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{roleLabel}</div>
          </div>
          <span style={{ color: '#8294b4', flexShrink: 0, transition: 'transform .15s', transform: menuOpen ? 'rotate(180deg)' : 'none' }}>▴</span>
        </button>
      </div>
    </aside>
  )
}
