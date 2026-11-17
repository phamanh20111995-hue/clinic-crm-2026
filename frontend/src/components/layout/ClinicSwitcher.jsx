import { useState, useEffect, useRef } from 'react'
import { IconBuildingStore, IconChevronDown, IconCheck } from '@tabler/icons-react'
import api from '../../api/client'

// Dot 3B — nut chuyen co so (🏢) tren topbar. Luu co so dang xem vao localStorage('active_clinic');
// client.js gan header X-Active-Clinic moi request; doi co so -> reload de toan bo man re-scope.
const LS_KEY = 'active_clinic'

function Row({ onClick, active, label }) {
  return (
    <button onClick={onClick}
      style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', gap: 8,
        padding: '8px 10px', border: 'none', background: active ? '#f5f3ff' : '#fff',
        color: active ? '#6d28d9' : '#334155', fontSize: 13, fontWeight: active ? 600 : 500,
        borderRadius: 7, cursor: 'pointer', textAlign: 'left' }}
      onMouseEnter={(e) => { if (!active) e.currentTarget.style.background = '#f8fafc' }}
      onMouseLeave={(e) => { if (!active) e.currentTarget.style.background = '#fff' }}>
      <span style={{ whiteSpace: 'nowrap' }}>{label}</span>
      {active && <IconCheck size={15} stroke={2.2} />}
    </button>
  )
}

export default function ClinicSwitcher() {
  const [clinics, setClinics] = useState([])
  const [isAll, setIsAll] = useState(false)
  const [active, setActive] = useState(() => localStorage.getItem(LS_KEY) || '')
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    let alive = true
    api.get('/api/auth/me/').then(({ data }) => {
      if (!alive) return
      const list = data.my_clinics || []
      setClinics(list)
      setIsAll(!!data.is_all_clinics)
      let cur = localStorage.getItem(LS_KEY)
      const valid = cur === 'all' || list.some((c) => String(c.id) === cur)
      if (!valid) {
        cur = data.home_clinic ? String(data.home_clinic) : (list[0] ? String(list[0].id) : '')
        if (cur) localStorage.setItem(LS_KEY, cur)
      }
      setActive(cur || '')
    }).catch(() => {})
    return () => { alive = false }
  }, [])

  useEffect(() => {
    const onDoc = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [])

  const choose = (val) => {
    localStorage.setItem(LS_KEY, val)
    setActive(val)
    setOpen(false)
    window.location.reload()
  }

  if (!clinics.length) return null
  const label = active === 'all'
    ? 'Tất cả cơ sở'
    : (clinics.find((c) => String(c.id) === active)?.name || '—')
  const canSwitch = isAll || clinics.length > 1

  const boxStyle = {
    display: 'flex', alignItems: 'center', gap: 6, height: 32, padding: '0 10px',
    borderRadius: 8, border: '1px solid #dde3ef', background: '#fff', color: '#334155',
    fontSize: 12.5, fontWeight: 600, flexShrink: 0,
  }

  if (!canSwitch) {
    return (
      <div title="Cơ sở" style={boxStyle}>
        <IconBuildingStore size={16} stroke={1.9} color="#6d28d9" />
        <span style={{ whiteSpace: 'nowrap' }}>{label}</span>
      </div>
    )
  }

  return (
    <div ref={ref} style={{ position: 'relative', flexShrink: 0 }}>
      <button onClick={() => setOpen((o) => !o)} title="Đổi cơ sở"
        style={{ ...boxStyle, cursor: 'pointer' }}
        onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
        onMouseLeave={(e) => (e.currentTarget.style.background = '#fff')}>
        <IconBuildingStore size={16} stroke={1.9} color="#6d28d9" />
        <span style={{ whiteSpace: 'nowrap', maxWidth: 140, overflow: 'hidden', textOverflow: 'ellipsis' }}>{label}</span>
        <IconChevronDown size={14} color="#94a3b8" />
      </button>
      {open && (
        <div style={{ position: 'absolute', top: 38, right: 0, minWidth: 200, background: '#fff',
          border: '1px solid #dde3ef', borderRadius: 10, boxShadow: '0 8px 24px rgba(15,32,68,.12)',
          padding: 6, zIndex: 1000 }}>
          {isAll && <Row onClick={() => choose('all')} active={active === 'all'} label="Tất cả cơ sở" />}
          {clinics.map((c) => (
            <Row key={c.id} onClick={() => choose(String(c.id))} active={active === String(c.id)}
              label={c.name + (c.is_main ? ' · Chính' : '')} />
          ))}
        </div>
      )}
    </div>
  )
}
