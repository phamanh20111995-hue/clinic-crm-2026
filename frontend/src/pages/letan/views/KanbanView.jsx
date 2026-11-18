import { useState } from 'react'

const STATUS_CFG = {
  pending:         { label: 'Chưa đến',   bg: '#fef9c3', color: '#854d0e' },
  confirmed:       { label: 'Đã đến',     bg: '#dbeafe', color: '#1e40af' },
  waiting_consult: { label: 'Chờ TV',     bg: '#ede9fe', color: '#6d28d9' },
  waiting_treat:   { label: 'Chờ ĐT',     bg: '#fce7f3', color: '#9d174d' },
  consulting:      { label: 'Đang TV',    bg: '#fef3c7', color: '#92400e' },
  in_progress:     { label: 'Đang ĐT',    bg: '#dcfce7', color: '#166534' },
  done:            { label: 'Đã về',      bg: '#ccfbf1', color: '#0f766e' },
  cancelled:       { label: 'Đã hủy',    bg: '#fee2e2', color: '#dc2626' },
}

function fmtTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  const h = String(d.getHours()).padStart(2, '0')
  const m = String(d.getMinutes()).padStart(2, '0')
  return `${h}:${m}`
}

// Avatar màu nền theo chữ cái đầu (nhẹ nhàng, ổn định)
const AVATAR_PALETTE = [
  { bg: '#e0e7ff', color: '#4338ca' },
  { bg: '#dcfce7', color: '#15803d' },
  { bg: '#fef3c7', color: '#92400e' },
  { bg: '#fce7f3', color: '#9d174d' },
  { bg: '#dbeafe', color: '#1e40af' },
  { bg: '#ede9fe', color: '#6d28d9' },
  { bg: '#ccfbf1', color: '#0f766e' },
]
function avatarOf(name) {
  const ch = (name || '?').trim().charAt(0).toUpperCase() || '?'
  const idx = ch.charCodeAt(0) % AVATAR_PALETTE.length
  return { ch, ...AVATAR_PALETTE[idx] }
}

const LANES = [
  { key: 'cho_den',    title: 'Đã đặt',        statuses: ['pending'] },
  { key: 'da_den',     title: 'Tư vấn',        statuses: ['confirmed', 'waiting_consult', 'consulting'] },
  { key: 'dieu_tri',   title: 'Đang điều trị', statuses: ['waiting_treat', 'in_progress'] },
  { key: 'hoan_thanh', title: 'Hoàn thành',    statuses: ['done'] },
]

const LANE_HEADER_COLOR = {
  cho_den:    { bg: '#fef9c3', color: '#854d0e' },
  da_den:     { bg: '#ede9fe', color: '#6d28d9' },
  dieu_tri:   { bg: '#dcfce7', color: '#166534' },
  hoan_thanh: { bg: '#ccfbf1', color: '#0f766e' },
}

export default function KanbanView({ appointments = [], loading = false, onMoveCard, onCardClick }) {
  const [dragId, setDragId] = useState(null)
  const [isDragging, setIsDragging] = useState(false)
  const [overLane, setOverLane] = useState(null)

  const laneMap = {}
  for (const lane of LANES) {
    laneMap[lane.key] = appointments
      .filter(a => lane.statuses.includes(a.status))
      .sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at))
  }

  const findLaneOfAppt = (appt) => {
    for (const lane of LANES) {
      if (lane.statuses.includes(appt.status)) return lane.key
    }
    return null
  }

  const handleDragStart = (e, appt) => {
    setDragId(appt.id)
    setIsDragging(true)
    e.dataTransfer.setData('text/plain', String(appt.id))
    e.dataTransfer.effectAllowed = 'move'
  }

  const handleDragEnd = () => {
    setDragId(null)
    setIsDragging(false)
    setOverLane(null)
  }

  const handleDragOver = (e, laneKey) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    setOverLane(laneKey)
  }

  const handleDragLeave = (e) => {
    if (!e.currentTarget.contains(e.relatedTarget)) {
      setOverLane(null)
    }
  }

  const handleDrop = (e, laneKey) => {
    e.preventDefault()
    setOverLane(null)
    const id = Number(e.dataTransfer.getData('text/plain'))
    const appt = appointments.find(a => a.id === id)
    if (!appt) return
    const currentLane = findLaneOfAppt(appt)
    if (currentLane !== laneKey) {
      onMoveCard?.(appt, laneKey)
    }
    setDragId(null)
    setIsDragging(false)
  }

  const handleCardClick = (appt) => {
    if (!isDragging) {
      onCardClick?.(appt)
    }
  }

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 40, color: '#9ca3af', fontSize: 13 }}>
        Đang tải...
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', gap: 12, overflowX: 'auto', padding: '4px 2px 12px', alignItems: 'flex-start' }}>
      {LANES.map(lane => {
        const cards = laneMap[lane.key] || []
        const hc = LANE_HEADER_COLOR[lane.key]
        const isOver = overLane === lane.key

        return (
          <div
            key={lane.key}
            style={{ flex: '1 1 240px', minWidth: 240, background: isOver ? '#eef2ff' : '#f1f5f9', borderRadius: 12, border: `1px solid ${isOver ? '#6d28d9' : '#e2e8f0'}`, display: 'flex', flexDirection: 'column', transition: 'background 0.15s, border-color 0.15s' }}
            onDragOver={(e) => handleDragOver(e, lane.key)}
            onDragLeave={handleDragLeave}
            onDrop={(e) => handleDrop(e, lane.key)}
          >
            {/* Lane header */}
            <div style={{ padding: '10px 12px', display: 'flex', alignItems: 'center', gap: 8, borderRadius: '12px 12px 0 0', background: hc.bg }}>
              <span style={{ fontSize: 12, fontWeight: 700, color: hc.color, flex: 1 }}>{lane.title}</span>
              <span style={{ fontSize: 11, fontWeight: 700, background: 'rgba(0,0,0,.09)', color: hc.color, padding: '1px 8px', borderRadius: 99 }}>{cards.length}</span>
            </div>

            {/* Cards */}
            <div style={{ padding: 8, display: 'flex', flexDirection: 'column', gap: 8, minHeight: 200, overflowY: 'auto', maxHeight: 'calc(100vh - 300px)' }}>
              {cards.length === 0 ? (
                <div style={{ padding: '24px 0', textAlign: 'center', color: '#cbd5e1', fontSize: 12 }}>—</div>
              ) : cards.map((appt, idx) => {
                const st = STATUS_CFG[appt.status] || { label: appt.status, bg: '#f1f5f9', color: '#64748b' }
                const staffParts = [appt.doctor_name, appt.bs_dieu_tri_name, appt.ktv_name].filter(Boolean)
                const isBeingDragged = dragId === appt.id
                const av = avatarOf(appt.customer_name)
                const phone = appt.customer_phone || appt.customer_detail?.phone
                const isNew = appt.customer_detail?.customer_group === 'Khách mới'

                return (
                  <div
                    key={appt.id}
                    draggable
                    onDragStart={(e) => handleDragStart(e, appt)}
                    onDragEnd={handleDragEnd}
                    onClick={() => handleCardClick(appt)}
                    style={{
                      background: isBeingDragged ? '#f8fafc' : '#fff',
                      border: '1px solid #e2e8f0',
                      borderRadius: 10,
                      padding: '9px 11px',
                      cursor: 'pointer',
                      opacity: isBeingDragged ? 0.5 : 1,
                      boxShadow: '0 1px 2px rgba(15,23,42,.06)',
                      userSelect: 'none',
                    }}
                  >
                    {/* Row 1: STT + giờ + badge trạng thái */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>
                      <span style={{ fontSize: 10, fontWeight: 700, color: '#fff', background: '#1e293b', borderRadius: 5, padding: '1px 6px', minWidth: 18, textAlign: 'center' }}>{idx + 1}</span>
                      <span style={{ fontSize: 12, fontWeight: 700, color: '#b45309' }}>{fmtTime(appt.scheduled_at)}</span>
                      <span style={{ flex: 1 }} />
                      <span style={{ fontSize: 10, fontWeight: 700, background: st.bg, color: st.color, padding: '1px 7px', borderRadius: 99 }}>{st.label}</span>
                    </div>

                    {/* Row 2: avatar + tên KH + MỚI + SĐT */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span style={{ width: 28, height: 28, borderRadius: '50%', background: av.bg, color: av.color, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 700, flexShrink: 0 }}>{av.ch}</span>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                          <span style={{ fontSize: 12.5, fontWeight: 700, color: '#0f2044', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{appt.customer_name}</span>
                          {isNew && (
                            <span style={{ fontSize: 8.5, fontWeight: 700, background: '#fee2e2', color: '#b91c1c', padding: '1px 5px', borderRadius: 4, flexShrink: 0 }}>MỚI</span>
                          )}
                          {appt.is_walkin && (
                            <span style={{ fontSize: 8.5, fontWeight: 700, background: '#ffedd5', color: '#b45309', padding: '1px 5px', borderRadius: 4, flexShrink: 0 }}>Walk-in</span>
                          )}
                        </div>
                        {phone && (
                          <div style={{ fontSize: 10.5, color: '#94a3b8', fontFamily: 'monospace', marginTop: 1 }}>{phone}</div>
                        )}
                      </div>
                    </div>

                    {/* Row 3: dịch vụ */}
                    {appt.service_name && (
                      <div style={{ fontSize: 11, color: '#475569', marginTop: 6, display: 'flex', alignItems: 'center', gap: 5 }}>
                        <span style={{ color: '#cbd5e1' }}>○</span>
                        <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{appt.service_name}</span>
                      </div>
                    )}

                    {/* Row 4: nhân viên */}
                    {staffParts.length > 0 && (
                      <div style={{ fontSize: 10.5, color: '#64748b', marginTop: 4 }}>
                        {staffParts.join(' · ')}
                      </div>
                    )}

                    {/* Row phụ: cơ sở */}
                    {appt.clinic_name && (
                      <div style={{ fontSize: 10, color: '#94a3b8', marginTop: 3 }}>{appt.clinic_name}</div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        )
      })}
    </div>
  )
}
