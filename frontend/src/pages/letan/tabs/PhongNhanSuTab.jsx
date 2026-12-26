import { useState, useEffect, useCallback } from 'react'
import { getTodayAppointments, getUsers } from '../../../api/letan'
import api from '../../../api/client'
import { useCatalog } from '../../../store/configStore'
import { waitAlert } from '../../../utils/waitAlert'

const ACCENT = '#b45309'
const C = {
  tv:   { bg: '#fef3c7', tx: '#92400e', bd: '#fde68a' },  // tư vấn
  dt:   { bg: '#dcfce7', tx: '#166534', bd: '#bbf7d0' },  // điều trị
  free: { bg: '#f0fdf4', tx: '#15803d', bd: '#bbf7d0' },
}

function todayStr() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
function minsSince(iso) { if (!iso) return null; return Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000)) }

function Kpi({ n, sub, label, color }) {
  return (
    <div style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 10, padding: '10px 14px' }}>
      <b style={{ fontSize: 22, fontWeight: 800, lineHeight: 1, color }}>{n}{sub != null && <span style={{ fontSize: 13, color: '#94a3b8' }}>/{sub}</span>}</b>
      <span style={{ display: 'block', fontSize: 11, color: '#64748b', marginTop: 4 }}>{label}</span>
    </div>
  )
}

function RoomCard({ r, occ, machs, busyIds, rules }) {
  const isTv = occ && occ.status === 'consulting'
  const col = occ ? (isTv ? C.tv : C.dt) : C.free
  const mins = occ ? minsSince(occ.status_changed_at || occ.created_at) : null
  const late = !!occ && !!waitAlert(occ, Date.now(), rules)
  const who = occ ? [occ.doctor_name, occ.bs_dieu_tri_name, occ.ktv_name].filter(Boolean).join(' · ') : ''
  return (
    <div style={{ borderRadius: 10, border: `1px solid ${col.bd}`, background: col.bg, padding: '9px 11px', position: 'relative', minHeight: 76 }}>
      {occ && (
        <span style={{ position: 'absolute', top: 8, right: 9, fontSize: 10, fontWeight: 800, padding: '2px 7px', borderRadius: 99, background: '#fff', color: late ? '#dc2626' : col.tx, border: `1px solid ${late ? '#fecaca' : col.bd}` }}>
          ⏱ {mins}′{late ? ' lâu' : ''}
        </span>
      )}
      <div style={{ fontSize: 12.5, fontWeight: 800, color: occ ? '#0f2044' : col.tx }}>{r.name}</div>
      <div style={{ fontSize: 10, color: '#94a3b8', fontWeight: 600 }}>{r.room_type_display}</div>
      {occ ? (
        <div style={{ marginTop: 6 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: '#0f2044' }}>{occ.customer_name}</div>
          {occ.service_name && <div style={{ fontSize: 10.5, color: '#475569', marginTop: 1 }}>💉 {occ.service_name}</div>}
          <div style={{ fontSize: 10.5, color: '#334155', marginTop: 3 }}>👤 {who || '—'}</div>
        </div>
      ) : (
        <div style={{ marginTop: 6 }}><span style={{ fontSize: 11, fontWeight: 700, color: C.free.tx }}>🟢 Trống</span></div>
      )}
      {machs.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 7, paddingTop: 6, borderTop: '1px dashed rgba(100,116,139,.25)' }}>
          <span style={{ fontSize: 9, color: '#94a3b8', fontWeight: 700, alignSelf: 'center' }}>🔧</span>
          {machs.map(m => {
            const busy = busyIds.has(m.id)
            return (
              <span key={m.id} style={{ fontSize: 9.5, fontWeight: 700, padding: '1px 6px', borderRadius: 5, border: `1px solid ${busy ? '#fecaca' : '#bbf7d0'}`, background: busy ? '#fee2e2' : '#fff', color: busy ? '#dc2626' : '#15803d' }}>
                {m.name} · {busy ? 'đang dùng' : 'rảnh'}
              </span>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function PhongNhanSuTab() {
  const waitRules = useCatalog('wait_rule')
  const [rooms, setRooms]       = useState([])
  const [machines, setMachines] = useState([])
  const [appts, setAppts]       = useState([])
  const [staff, setStaff]       = useState([])
  const [, setTick]             = useState(0)

  const load = useCallback(async () => {
    try {
      const [r, m, a, bs, ktv, sale] = await Promise.all([
        api.get('/api/rooms/', { params: { page_size: 200 } }),
        api.get('/api/rooms/machines/', { params: { page_size: 500 } }),
        getTodayAppointments({ date: todayStr() }),
        getUsers({ role: 'BS' }),
        getUsers({ role: 'KTV' }),
        getUsers({ role: 'SALE' }),
      ])
      setRooms(r.data?.results ?? r.data ?? [])
      setMachines(m.data?.results ?? m.data ?? [])
      setAppts(a.data?.results ?? a.data ?? [])
      // Nhân sự = BS + KTV + Sale (Sale tiếp tua chặng tư vấn). Gộp, bỏ trùng theo id.
      const merged = [
        ...(bs.data?.results ?? bs.data ?? []),
        ...(ktv.data?.results ?? ktv.data ?? []),
        ...(sale.data?.results ?? sale.data ?? []),
      ]
      const seen = new Set(), uniq = []
      for (const u of merged) { if (!seen.has(u.id)) { seen.add(u.id); uniq.push(u) } }
      setStaff(uniq)
    } catch { /* ignore */ }
  }, [])

  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t) }, [load])
  useEffect(() => { const t = setInterval(() => setTick(n => n + 1), 30000); return () => clearInterval(t) }, [])

  // Phòng bận THEO CHẶNG: phòng tư vấn bận khi Đang TV; phòng điều trị bận khi Đang ĐT.
  // Hoàn thành / chưa chốt / huỷ / không đến -> phòng rảnh.
  const roomOcc = (r) => appts.find(a =>
    (String(a.room) === String(r.id) && a.status === 'consulting') ||
    (String(a.treatment_room) === String(r.id) && a.status === 'in_progress')
  )
  const busyIds = new Set()
  appts.forEach(a => { if (a.status === 'in_progress') (a.machines || []).forEach(id => busyIds.add(id)) })
  const machinesOf = (r) => machines.filter(m => String(m.room) === String(r.id))

  // Gom theo tầng
  const floorMap = {}
  rooms.forEach(r => { const f = r.floor_name || 'Chưa gán tầng'; (floorMap[f] = floorMap[f] || []).push(r) })
  const floorNames = Object.keys(floorMap)

  // Khách chờ phân phòng
  const waiting = appts.filter(a => a.status === 'waiting_consult' || a.status === 'waiting_treat')

  // Nhân sự bận THEO CHẶNG (dựa vào tên có trong trường chia + trạng thái lượt):
  //  - Đang TV (consulting): BS tư vấn (doctor) + Sale (tiếp tua) bận.
  //  - Đang ĐT (in_progress): BS điều trị + KTV bận (BS tư vấn + Sale đã RẢNH khi sang điều trị).
  //  - Hoàn thành / chưa chốt / huỷ / không đến -> rảnh hết.
  const enStaff = staff.map(u => {
    const cur = appts.find(a =>
      (a.status === 'consulting' && (a.doctor === u.id || a.sale === u.id)) ||
      (a.status === 'in_progress' && (a.bs_dieu_tri === u.id || a.ktv === u.id))
    )
    return { ...u, cur }
  }).sort((a, b) => (a.cur ? 0 : 1) - (b.cur ? 0 : 1))
  const idleN = enStaff.filter(u => !u.cur).length

  // KPI
  const occRooms = rooms.filter(r => roomOcc(r)).length
  const avatar = (n) => (n || '?').trim().charAt(0).toUpperCase() || '?'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {/* KPI */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 10 }}>
        <Kpi n={occRooms} label="Phòng đang bận" color="#dc2626" />
        <Kpi n={rooms.length - occRooms} label="Phòng trống" color="#15803d" />
        <Kpi n={idleN} label="Nhân sự đang rảnh" color="#15803d" />
        <Kpi n={waiting.length} label="Khách chờ phân phòng" color={ACCENT} />
        <Kpi n={busyIds.size} sub={machines.length} label="Máy đang dùng" color="#dc2626" />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 300px', gap: 12 }}>
        {/* Sơ đồ phòng theo tầng */}
        <div style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
          <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9', fontSize: 13, fontWeight: 700, display: 'flex', justifyContent: 'space-between' }}>
            <span>Sơ đồ phòng</span>
            <span style={{ fontSize: 11, color: '#64748b', fontWeight: 700 }}>{occRooms} bận · {rooms.length - occRooms} trống</span>
          </div>
          {rooms.length === 0 ? (
            <div style={{ padding: 30, textAlign: 'center', color: '#9ca3af', fontSize: 12 }}>Chưa có phòng</div>
          ) : floorNames.map(f => (
            <div key={f}>
              <div style={{ padding: '6px 14px 2px', fontSize: 10.5, fontWeight: 800, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: .5 }}>{f}</div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: 9, padding: '4px 12px 12px' }}>
                {floorMap[f].map(r => <RoomCard key={r.id} r={r} occ={roomOcc(r)} machs={machinesOf(r)} busyIds={busyIds} rules={waitRules} />)}
              </div>
            </div>
          ))}
        </div>

        {/* Cột phải */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {/* Khách chờ phân phòng */}
          <div style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9', fontSize: 13, fontWeight: 700, display: 'flex', justifyContent: 'space-between' }}>
              <span>Khách chờ phân phòng</span><span style={{ fontSize: 11, color: '#64748b', fontWeight: 700 }}>{waiting.length}</span>
            </div>
            <div style={{ padding: 10 }}>
              {waiting.length === 0 ? (
                <div style={{ textAlign: 'center', color: '#cbd5e1', fontSize: 12, padding: '10px 0' }}>— không có —</div>
              ) : waiting.map(a => {
                const isTv = a.status === 'waiting_consult'
                const col = isTv ? C.tv : C.dt
                const mins = minsSince(a.status_changed_at || a.created_at)
                const late = !!waitAlert(a, Date.now(), waitRules)
                return (
                  <div key={a.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 9px', border: '1px solid #fde68a', background: '#fffbeb', borderRadius: 9, marginBottom: 7 }}>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div><span style={{ fontSize: 9, fontWeight: 800, padding: '1px 6px', borderRadius: 5, marginRight: 6, background: col.bg, color: col.tx }}>{isTv ? 'CHỜ TƯ VẤN' : 'CHỜ ĐIỀU TRỊ'}</span><b style={{ fontSize: 12 }}>{a.customer_name}</b></div>
                      <div style={{ fontSize: 10.5, color: '#64748b', marginTop: 2 }}>
                        {a.service_name ? `💉 ${a.service_name} · ` : ''}<span style={{ color: late ? '#dc2626' : '#b45309', fontWeight: 700 }}>⏱ chờ {mins}′{late ? ' trễ' : ''}</span>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Nhân sự */}
          <div style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden' }}>
            <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9', fontSize: 13, fontWeight: 700, display: 'flex', justifyContent: 'space-between' }}>
              <span>Nhân sự</span><span style={{ fontSize: 11, color: '#64748b', fontWeight: 700 }}>{idleN} rảnh · {enStaff.length - idleN} bận</span>
            </div>
            <div style={{ padding: '4px 12px' }}>
              {enStaff.length === 0 ? (
                <div style={{ textAlign: 'center', color: '#cbd5e1', fontSize: 12, padding: '10px 0' }}>Chưa có nhân sự</div>
              ) : enStaff.map(u => {
                const busy = !!u.cur
                const mins = busy ? minsSince(u.cur.status_changed_at || u.cur.created_at) : null
                const room = busy ? (u.cur.status === 'consulting' ? u.cur.room_name : (u.cur.treatment_room_name || u.cur.room_name)) : null
                return (
                  <div key={u.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '7px 4px', borderBottom: '1px solid #f6f7f9' }}>
                    <span style={{ width: 26, height: 26, borderRadius: '50%', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 800, flexShrink: 0, background: busy ? '#fee2e2' : '#dcfce7', color: busy ? '#dc2626' : '#15803d' }}>{avatar(u.display_name)}</span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 12, fontWeight: 700 }}>{u.display_name}</div>
                      <div style={{ fontSize: 10.5, marginTop: 1, color: busy ? '#dc2626' : '#15803d' }}>
                        {busy ? `${u.cur.status === 'consulting' ? 'Đang TV' : 'Đang ĐT'}${room ? ' · ' + room : ''}` : 'Rảnh'}
                      </div>
                    </div>
                    {busy
                      ? <span style={{ fontSize: 9.5, fontWeight: 800, padding: '1px 7px', borderRadius: 99, background: '#fee2e2', color: '#dc2626', flexShrink: 0 }}>⏱ {mins}′</span>
                      : <span style={{ fontSize: 9.5, fontWeight: 800, padding: '1px 7px', borderRadius: 99, background: '#dcfce7', color: '#15803d', flexShrink: 0 }}>● rảnh</span>}
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
