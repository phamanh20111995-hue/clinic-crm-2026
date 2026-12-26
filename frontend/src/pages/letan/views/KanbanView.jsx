import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import { IconSearch, IconRefresh, IconFilter, IconX, IconSettings, IconAdjustmentsHorizontal } from '@tabler/icons-react'
import { useCan, useCatalog, useSetting } from '../../../store/configStore'
import { waitAlert, waitMinutes } from '../../../utils/waitAlert'
import { endText } from '../../../utils/endReason'

const ACCENT = '#b45309'

const STATUS_CFG = {
  pending:         { label: 'Đã đặt',     bg: '#fef9c3', color: '#854d0e' },
  confirmed:       { label: 'Đã đến',     bg: '#dbeafe', color: '#1e40af' },
  waiting_consult: { label: 'Chờ TV',     bg: '#ede9fe', color: '#6d28d9' },
  waiting_treat:   { label: 'Chờ ĐT',     bg: '#fce7f3', color: '#9d174d' },
  consulting:      { label: 'Đang TV',    bg: '#fef3c7', color: '#92400e' },
  in_progress:     { label: 'Đang ĐT',    bg: '#dcfce7', color: '#166534' },
  done:            { label: 'Đã về',      bg: '#ccfbf1', color: '#0f766e' },
  cancelled:       { label: 'Đã hủy',    bg: '#fee2e2', color: '#dc2626' },
  chua_chot:       { label: 'Chưa chốt',  bg: '#ffedd5', color: '#9a3412' },
}
const CANCEL_LABEL = { huy: 'Đã huỷ', khong_den: 'Không đến' }
const VISIT_CFG = {
  tu_van:    { label: 'Tư vấn',    border: '#1d4ed8' },
  dieu_tri:  { label: 'Điều trị',  border: '#15803d' },
  tai_kham:  { label: 'Tái khám',  border: '#6d28d9' },
  khieu_nai: { label: 'Khiếu nại', border: '#991b1b' },
}
const AVATAR_PALETTE = [
  { bg: '#e0e7ff', color: '#4338ca' }, { bg: '#dcfce7', color: '#15803d' },
  { bg: '#fef3c7', color: '#92400e' }, { bg: '#fce7f3', color: '#9d174d' },
  { bg: '#dbeafe', color: '#1e40af' }, { bg: '#ede9fe', color: '#6d28d9' },
  { bg: '#ccfbf1', color: '#0f766e' },
]
function avatarOf(name) {
  const ch = (name || '?').trim().charAt(0).toUpperCase() || '?'
  return { ch, ...AVATAR_PALETTE[ch.charCodeAt(0) % AVATAR_PALETTE.length] }
}
function fmtTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
function clockInfo(appt, now, rules) {
  const mins = waitMinutes(appt, now)
  if (mins == null) return null
  const s = appt.status
  const alert = waitAlert(appt, now, rules)
  const on = (text, bg, color) => (alert
    ? { text, bg: alert.level === 'cam' ? '#fffbeb' : '#fef2f2', color: alert.color, blink: alert.level === 'nhay', tip: [alert.name, alert.message].filter(Boolean).join(': ') }
    : { text, bg, color })
  if (s === 'pending') return alert && on(`⏱ Quá giờ ${mins}′`)
  if (s === 'confirmed' || s === 'waiting_consult' || s === 'waiting_treat') {
    return on(`⏱ Chờ ${mins}′${alert ? ' trễ' : ''}`, '#fff7ed', '#b45309')
  }
  if (s === 'consulting')  return on(`⏱ Tư vấn ${mins}′`, '#fef3c7', '#92400e')
  if (s === 'in_progress') return on(`⏱ Làm ${mins}′`, '#dcfce7', '#15803d')
  return null
}

// ===== Lich su cong don theo chang (tren the) =====
const STAGE_LEVEL = { pending: 0, confirmed: 1, waiting_consult: 1, consulting: 1, waiting_treat: 2, in_progress: 2, done: 3, cancelled: 3 }
// Sale theo LOAI LUOT (chot anh beu 2026-11-19):
//   - Tu van (khach moi): Sale phan cho buoi (appt.sale); chua co thi lay sale chu ho so.
//   - Dieu tri / Tai kham / Khieu nai (khach cu): Sale CHU tren ho so khach (auto, khong chia lai).
export function resolveSaleName(appt) {
  const cdSale = appt.customer_detail?.sale_name || ''
  return appt.visit_type === 'tu_van'
    ? (appt.sale_name || cdSale)
    : (cdSale || appt.sale_name || '')
}
function buildStages(appt) {
  const lvl = STAGE_LEVEL[appt.status] ?? 0
  const tv = {
    reached: lvl >= 1, done: lvl >= 2,
    room: appt.room_name, floor: appt.room_floor,
    people: [['Sale', resolveSaleName(appt)], ['BS', appt.doctor_name]].filter(p => p[1]),
    machines: [],
  }
  const dt = {
    reached: lvl >= 2, done: lvl >= 3,
    room: appt.treatment_room_name, floor: appt.treatment_room_floor,
    people: [['BS', appt.bs_dieu_tri_name], ['KTV', appt.ktv_name]].filter(p => p[1]),
    machines: appt.machine_names || [],
  }
  return { lvl, tv, dt }
}
const LI = { fontSize: 10.5, color: '#475569', display: 'flex', gap: 5, lineHeight: 1.5 }
const LI_IC = { width: 13, flexShrink: 0, textAlign: 'center' }
const MCH = { background: '#eef2ff', color: '#4338ca', borderRadius: 4, padding: '0 6px', fontSize: 10, marginRight: 3, display: 'inline-block' }

// GON: 1 dong — chang hien tai
function GonAssign({ stages }) {
  const cur = stages.dt.reached ? { ...stages.dt, key: 'ĐT' } : (stages.tv.reached ? { ...stages.tv, key: 'TV' } : null)
  if (!cur) return null
  const seg = { display: 'inline-flex', gap: 4, alignItems: 'center' }
  const muted = { color: '#cbd5e1' }
  return (
    <div style={{ marginTop: 7, fontSize: 11, color: '#475569', display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
      <span style={{ ...seg, ...(cur.room ? {} : muted) }}>🚪 {cur.room ? cur.room + (cur.floor ? '·' + cur.floor : '') : 'chưa phân'}</span>
      {cur.people.length > 0
        ? <span style={seg}>👤 {cur.people.map(p => p[1]).join('·')}</span>
        : <span style={{ ...seg, ...muted }}>👤 chưa phân</span>}
      {cur.key === 'ĐT' && cur.machines.length > 0 && <span style={seg}>🔧 {cur.machines.length} máy</span>}
    </div>
  )
}

// DAY DU: timeline cong don
function DayAssign({ stages }) {
  const nodes = []
  if (stages.tv.reached) nodes.push({ key: 'TV', label: 'TƯ VẤN', color: '#4338ca', dot: '#2563eb', ring: '#dbeafe', ...stages.tv })
  if (stages.dt.reached) nodes.push({ key: 'ĐT', label: 'ĐIỀU TRỊ', color: '#15803d', dot: '#16a34a', ring: '#dcfce7', ...stages.dt })
  if (nodes.length === 0) return null
  return (
    <div style={{ marginTop: 8 }}>
      {nodes.map((n, i) => {
        const last = i === nodes.length - 1
        return (
          <div key={n.key} style={{ position: 'relative', paddingLeft: 16, paddingBottom: last ? 0 : 7 }}>
            {!last && <span style={{ position: 'absolute', left: 3, top: 3, bottom: -3, width: 2, background: '#e5e9f2' }} />}
            <span style={{ position: 'absolute', left: 0, top: 3, width: 9, height: 9, borderRadius: '50%', background: n.done ? '#16a34a' : n.dot, boxShadow: n.done ? 'none' : `0 0 0 3px ${n.ring}` }} />
            <div style={{ fontSize: 10, fontWeight: 800, color: n.color, marginBottom: 2 }}>{n.done ? '✓' : '●'} {n.label}</div>
            {n.room
              ? <div style={LI}><span style={LI_IC}>🚪</span><span>{n.room}{n.floor ? <span style={{ color: '#94a3b8' }}> ·{n.floor}</span> : null}</span></div>
              : <div style={{ ...LI, color: '#cbd5e1' }}><span style={LI_IC}>🚪</span>chưa phân phòng</div>}
            {n.people.length > 0 && <div style={LI}><span style={LI_IC}>👤</span><span>{n.people.map((p, j) => <span key={j}><span style={{ color: '#94a3b8' }}>{p[0]}</span> {p[1]}{j < n.people.length - 1 ? ' · ' : ''}</span>)}</span></div>}
            {n.key === 'ĐT' && n.machines.length > 0 && <div style={LI}><span style={LI_IC}>🔧</span><span>{n.machines.map((m, j) => <span key={j} style={MCH}>{m}</span>)}</span></div>}
          </div>
        )
      })}
    </div>
  )
}

function ProgChips({ stages }) {
  const chips = []
  if (stages.tv.reached) chips.push(['TV', stages.tv.done])
  if (stages.dt.reached) chips.push(['ĐT', stages.dt.done])
  if (chips.length === 0) return null
  return (
    <span style={{ display: 'inline-flex', gap: 4 }}>
      {chips.map(([k, done]) => (
        <span key={k} style={{ fontSize: 8.5, fontWeight: 800, padding: '1px 5px', borderRadius: 4, letterSpacing: .2, background: done ? '#dcfce7' : '#dbeafe', color: done ? '#15803d' : '#1d4ed8' }}>{k}{done ? '✓' : '●'}</span>
      ))}
    </span>
  )
}

// 4 cot mac dinh
const BASE_LANES = [
  { key: 'cho_den',    title: 'Đã đặt',        statuses: ['pending'] },
  { key: 'da_den',     title: 'Tư vấn',        statuses: ['confirmed', 'waiting_consult', 'consulting'] },
  { key: 'dieu_tri',   title: 'Đang điều trị', statuses: ['waiting_treat', 'in_progress'] },
  { key: 'hoan_thanh', title: 'Hoàn thành',    statuses: ['done'] },
]
// 3 cot tuy chon — bat trong ⚙️ (luu theo tai khoan). da_huy/khong_den loc theo cancel_reason; chua_chot loc theo status.
const CANCEL_LANES = {
  da_huy:    { key: 'da_huy',    title: 'Đã huỷ',    cancelReason: 'huy' },
  khong_den: { key: 'khong_den', title: 'Không đến', cancelReason: 'khong_den' },
  chua_chot: { key: 'chua_chot', title: 'Chưa chốt', status: 'chua_chot' },
}
const LANE_HEADER_COLOR = {
  cho_den:    { bg: '#fef9c3', color: '#854d0e' },
  da_den:     { bg: '#ede9fe', color: '#6d28d9' },
  dieu_tri:   { bg: '#dcfce7', color: '#166534' },
  hoan_thanh: { bg: '#ccfbf1', color: '#0f766e' },
  da_huy:     { bg: '#fee2e2', color: '#b91c1c' },
  khong_den:  { bg: '#e2e8f0', color: '#475569' },
  chua_chot:  { bg: '#ffedd5', color: '#9a3412' },
}
const REFRESH_OPTS = [[0, 'Tắt'], [10, 'Mỗi 10 giây'], [30, 'Mỗi 30 giây'], [60, 'Mỗi 60 giây']]
const STATUS_FILTER_OPTIONS = [{ value: '', label: 'Tất cả trạng thái' }, ...Object.entries(STATUS_CFG).map(([k, c]) => ({ value: k, label: c.label }))]
const VISIT_FILTER_OPTIONS = [
  { value: '', label: 'Tất cả loại lượt' },
  { value: 'tu_van', label: 'Tư vấn' }, { value: 'dieu_tri', label: 'Điều trị' },
  { value: 'tai_kham', label: 'Tái khám' }, { value: 'khieu_nai', label: 'Khiếu nại' },
]
// Sap xep (dung chung voi Danh sach)
export const SORT_OPTS = [
  ['scheduled', '🕐 Giờ bắt đầu'],
  ['customer',  '👤 Khách hàng (A→Z)'],
  ['status',    '◉ Trạng thái'],
  ['updated',   '🔄 Cập nhật gần nhất'],
]
export function sortAppts(list, by, dir) {
  const mul = dir === 'desc' ? -1 : 1
  const t = a => new Date(a.scheduled_at || 0).getTime()
  return [...list].sort((a, b) => {
    let r = 0
    if (by === 'customer') r = (a.customer_name || '').localeCompare(b.customer_name || '', 'vi')
    else if (by === 'status') r = (a.status || '').localeCompare(b.status || '')
    else if (by === 'updated') r = (new Date(a.status_changed_at || a.created_at || 0)) - (new Date(b.status_changed_at || b.created_at || 0))
    else r = t(a) - t(b)
    if (r === 0) r = t(a) - t(b)
    return r * mul
  })
}

// Mục menu cần quyền; mục không có ở đây thì cần quyền sửa lịch
const MENU_PERM = { den: 'appointments.reception', hoanthanh: 'appointments.checkout', datlai: 'appointments.create' }
const canMenu = (can) => ([k]) => ['view', 'copy'].includes(k) || can(MENU_PERM[k] || 'appointments.update')

function menuItems(appt, walkinOnly, can) {
  const all = allMenuItems(appt, walkinOnly)
  return Object.fromEntries(Object.entries(all).map(([k, items]) => [k, items.filter(canMenu(can))]))
}

function allMenuItems(appt, walkinOnly) {
  const s = appt.status
  const isCC = s === 'chua_chot'
  const common = [['view', '🔍  Xem hồ sơ khách'], ['copy', '📋  Sao chép SĐT']]
  const active = s !== 'done' && s !== 'cancelled' && s !== 'chua_chot'   // chua_chot = da ket thuc
  if (active) common.push(['phanlai', '✎  Phân phòng · nhân sự'])
  if (isCC) common.push(['datlai', '📅  Đặt lịch quay lại'])     // khach hen quay lai → tao lich MOI
  if ((appt.is_walkin || !walkinOnly) && !isCC) common.push(['edit', '✎  Sửa / đổi giờ'])  // chua_chot: khach ve roi, khong sua gio luot cu
  if (!active) return { common, forward: [], lui: [], term: [] }
  let forward = []
  if (s === 'pending') forward = [['den', 'Khách đã đến'], ['tuvan', 'Bắt đầu tư vấn'], ['dieutri', 'Bắt đầu điều trị'], ['hoanthanh', 'Hoàn thành']]
  else if (s === 'confirmed' || s === 'waiting_consult') forward = [['tuvan', 'Bắt đầu tư vấn'], ['dieutri', 'Bắt đầu điều trị'], ['hoanthanh', 'Hoàn thành']]
  else if (s === 'consulting') forward = [['dieutri', 'Bắt đầu điều trị'], ['hoanthanh', 'Hoàn thành']]
  else if (s === 'waiting_treat') forward = [['dieutri', 'Bắt đầu điều trị'], ['hoanthanh', 'Hoàn thành']]
  else if (s === 'in_progress') forward = [['hoanthanh', 'Hoàn thành']]
  let lui = []
  if (['confirmed', 'waiting_consult', 'consulting'].includes(s)) lui = [['ve_dat', '↩  Về trạng thái Đã đặt']]
  else if (['waiting_treat', 'in_progress'].includes(s)) lui = [['ve_tuvan', '↩  Về Tư vấn']]
  const term = [['chuachot', '○  Đánh dấu chưa chốt'], ['huy', '✕  Huỷ lịch hẹn'], ['khongden', '⊘  Đánh dấu không đến']]
  return { common, forward, lui, term }
}

const navBtnStyle = { border: '1px solid #dde3ef', borderRadius: 7, padding: '6px 10px', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' }
const selectStyle = { padding: '7px 10px', border: '1px solid #dde3ef', borderRadius: 7, fontSize: 12, outline: 'none', fontFamily: 'inherit', background: '#fff' }

export default function KanbanView({ appointments = [], loading = false, onMoveCard, onCardClick, onAction, viewDate, onDateChange, onPrevDate, onNextDate, onTodayDate, isToday, onReload, onOpenDayNote, hasNote, boardCols = {}, onToggleCol, refreshSec = 10, onChangeRefresh }) {
  const [dragId, setDragId] = useState(null)
  const [isDragging, setIsDragging] = useState(false)
  const [overLane, setOverLane] = useState(null)
  const [now, setNow] = useState(Date.now())
  const [menuAppt, setMenuAppt] = useState(null)
  const [menuPos, setMenuPos] = useState({ top: 0, left: 0 })
  // Bo loc — y het Danh sach
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [visitFilter, setVisitFilter] = useState('')
  const [showFilterPanel, setShowFilterPanel] = useState(false)
  const waitRules = useCatalog('wait_rule')
  const groups = useCatalog('group')
  const can = useCan()
  const walkinOnly = useSetting('appt.walkin_edit_only', true) && !can('appointments.reschedule')
  const [sourceF, setSourceF] = useState('')
  const [groupF, setGroupF] = useState('')
  const [dataTypeF, setDataTypeF] = useState('')
  const [staffF, setStaffF] = useState('')
  const [saleF, setSaleF] = useState('')
  const [serviceF, setServiceF] = useState('')
  // Cot tuy chon (⚙️) — luu theo tai khoan (ui_prefs), controlled tu HoMnayTab
  const showHuy = !!boardCols.huy
  const showKhongDen = !!boardCols.khongDen
  const showChuaChot = boardCols.chuaChot !== false  // mac dinh BAT
  const [showColsMenu, setShowColsMenu] = useState(false)
  const [sortBy, setSortBy] = useState('scheduled')
  const [sortDir, setSortDir] = useState('asc')
  // Che do the: 'gon' (mac dinh) | 'day' (day du timeline). Bam tung the de bung rieng.
  const [detailMode, setDetailMode] = useState(() => { try { return localStorage.getItem('letan_kanban_detail') === 'day' ? 'day' : 'gon' } catch { return 'gon' } })
  const [expandedIds, setExpandedIds] = useState(() => new Set())
  const toggleExpand = (id) => setExpandedIds(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30000)
    return () => clearInterval(t)
  }, [])
  useEffect(() => {
    try { localStorage.setItem('letan_kanban_detail', detailMode) } catch { /* ignore */ }
  }, [detailMode])

  const khieuNai = appointments.filter(a => a.visit_type === 'khieu_nai' && a.status !== 'cancelled')
  const distinctSources   = [...new Set(appointments.map(a => a.customer_detail?.source_display).filter(Boolean))]
  const distinctGroups    = [...new Set(appointments.map(a => a.customer_detail?.customer_group).filter(Boolean))]
  const distinctDataTypes = [...new Set(appointments.map(a => a.customer_detail?.data_type_display).filter(Boolean))]
  const distinctStaff     = [...new Set([...appointments.map(a => a.doctor_name), ...appointments.map(a => a.bs_dieu_tri_name), ...appointments.map(a => a.ktv_name)].filter(Boolean))]
  const distinctSales     = [...new Set(appointments.map(a => a.customer_detail?.sale_name).filter(Boolean))]
  const distinctServices  = [...new Set(appointments.map(a => a.service_name).filter(Boolean))]
  const hasAdvancedFilter = sourceF || groupF || dataTypeF || staffF || saleF || serviceF
  const clearAdvanced = () => { setSourceF(''); setGroupF(''); setDataTypeF(''); setStaffF(''); setSaleF(''); setServiceF('') }

  const filtered = appointments.filter(a => {
    const cd = a.customer_detail || {}
    if (statusFilter && a.status !== statusFilter) return false
    if (visitFilter && a.visit_type !== visitFilter) return false
    if (sourceF && cd.source_display !== sourceF) return false
    if (groupF && cd.customer_group !== groupF) return false
    if (dataTypeF && cd.data_type_display !== dataTypeF) return false
    if (staffF && a.doctor_name !== staffF && a.bs_dieu_tri_name !== staffF && a.ktv_name !== staffF) return false
    if (saleF && cd.sale_name !== saleF) return false
    if (serviceF && a.service_name !== serviceF) return false
    if (search) {
      const q = search.toLowerCase()
      if (!(a.customer_name || '').toLowerCase().includes(q) && !(a.customer_phone || '').includes(q) && !(cd.phone || '').includes(q)) return false
    }
    return true
  })

  const visibleLanes = [...BASE_LANES]
  if (showChuaChot) visibleLanes.push(CANCEL_LANES.chua_chot)
  if (showHuy) visibleLanes.push(CANCEL_LANES.da_huy)
  if (showKhongDen) visibleLanes.push(CANCEL_LANES.khong_den)

  const laneMap = {}
  for (const lane of visibleLanes) {
    let cards
    if (lane.status) cards = filtered.filter(a => a.status === lane.status)               // chua_chot loc theo status
    else if (lane.cancelReason) cards = filtered.filter(a => a.status === 'cancelled' && (a.cancel_reason || 'huy') === lane.cancelReason)
    else cards = filtered.filter(a => lane.statuses.includes(a.status))
    laneMap[lane.key] = sortAppts(cards, sortBy, sortDir)
  }
  const findLaneOfAppt = (appt) => {
    if (appt.status === 'chua_chot') return 'chua_chot'
    if (appt.status === 'cancelled') return (appt.cancel_reason === 'khong_den') ? 'khong_den' : 'da_huy'
    for (const lane of BASE_LANES) if (lane.statuses.includes(appt.status)) return lane.key
    return null
  }

  const handleDragStart = (e, appt) => { setDragId(appt.id); setIsDragging(true); e.dataTransfer.setData('text/plain', String(appt.id)); e.dataTransfer.effectAllowed = 'move' }
  const handleDragEnd = () => { setDragId(null); setIsDragging(false); setOverLane(null) }
  const handleDragOver = (e, laneKey) => { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; setOverLane(laneKey) }
  const handleDragLeave = (e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOverLane(null) }
  const handleDrop = (e, laneKey) => {
    e.preventDefault(); setOverLane(null)
    const id = Number(e.dataTransfer.getData('text/plain'))
    const appt = appointments.find(a => a.id === id)
    if (appt && findLaneOfAppt(appt) !== laneKey) onMoveCard?.(appt, laneKey)
    setDragId(null); setIsDragging(false)
  }
  const handleCardClick = (appt) => { if (!isDragging) onCardClick?.(appt) }

  const openMenu = (e, appt) => {
    e.stopPropagation()
    const r = e.currentTarget.getBoundingClientRect()
    setMenuPos({ top: r.bottom + 4, left: Math.max(8, r.right - 214) })
    setMenuAppt(appt)
  }
  // Thẻ nằm thấp: đẩy menu lên cho lọt màn hình
  const menuRef = useRef(null)
  useLayoutEffect(() => {
    const h = menuRef.current?.offsetHeight
    if (h) setMenuPos(p => { const top = Math.max(8, Math.min(p.top, window.innerHeight - h - 8)); return top === p.top ? p : { ...p, top } })
  }, [menuAppt])
  const closeMenu = () => setMenuAppt(null)
  const runAction = (key) => { const a = menuAppt; closeMenu(); onAction?.(a, key) }

  const mi = menuAppt ? menuItems(menuAppt, walkinOnly, can) : null
  const miStyle = { display: 'flex', alignItems: 'center', gap: 2, padding: '7px 10px', borderRadius: 7, color: '#334155', cursor: 'pointer', fontSize: 12.5, whiteSpace: 'nowrap' }
  const sep = <div style={{ height: 1, background: '#f1f5f9', margin: '4px 2px' }} />

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      {/* Thanh lọc — y hệt Danh sách, khiếu nại ở cuối */}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', flexShrink: 0 }}>
        {viewDate !== undefined && (
          <>
            <button onClick={onPrevDate} style={navBtnStyle}>←</button>
            <input type="date" value={viewDate} onChange={e => onDateChange?.(e.target.value)}
              style={{ border: '1px solid #dde3ef', borderRadius: 7, padding: '6px 10px', fontSize: 12, outline: 'none', fontFamily: 'inherit', cursor: 'pointer' }} />
            <button onClick={onNextDate} style={navBtnStyle}>→</button>
            <button onClick={onTodayDate} disabled={isToday}
              style={{ ...navBtnStyle, opacity: isToday ? 0.4 : 1, cursor: isToday ? 'default' : 'pointer', fontWeight: 600, color: ACCENT, borderColor: isToday ? '#dde3ef' : ACCENT }}>Hôm nay</button>
          </>
        )}
        <div style={{ position: 'relative', width: 220 }}>
          <IconSearch size={13} style={{ position: 'absolute', left: 9, top: '50%', transform: 'translateY(-50%)', color: '#94a3b8', pointerEvents: 'none' }} />
          <input placeholder="Tìm tên, SĐT..." value={search} onChange={e => setSearch(e.target.value)}
            style={{ width: '100%', paddingLeft: 28, paddingRight: 10, paddingTop: 7, paddingBottom: 7, border: '1px solid #dde3ef', borderRadius: 7, fontSize: 12, outline: 'none', fontFamily: 'inherit', boxSizing: 'border-box' }} />
        </div>
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} style={selectStyle}>
          {STATUS_FILTER_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <select value={visitFilter} onChange={e => setVisitFilter(e.target.value)} style={selectStyle}>
          {VISIT_FILTER_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <button onClick={() => setShowFilterPanel(v => !v)}
          style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '7px 12px', borderRadius: 7, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', position: 'relative',
            border: showFilterPanel ? '1px solid #6d28d9' : '1px solid #dde3ef', background: showFilterPanel ? '#ede9fe' : '#fff', color: showFilterPanel ? '#6d28d9' : 'inherit', fontWeight: showFilterPanel ? 600 : 400 }}>
          <IconFilter size={13} stroke={2} /> Bộ lọc
          {hasAdvancedFilter && <span style={{ position: 'absolute', top: -4, right: -4, width: 8, height: 8, borderRadius: '50%', background: '#6d28d9' }} />}
        </button>
        {onReload && (
          <button onClick={onReload} style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '7px 12px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' }}>
            <IconRefresh size={13} stroke={2} /> Làm mới
          </button>
        )}
        {/* 🎚 Hiển thị: Sắp xếp + Cột */}
        {(() => {
          const gearActive = showHuy || showKhongDen || !showChuaChot || refreshSec !== 10 || sortBy !== 'scheduled' || sortDir !== 'asc' || detailMode !== 'gon'
          return (
            <div style={{ position: 'relative' }}>
              <button onClick={() => setShowColsMenu(v => !v)} title="Hiển thị: sắp xếp & cột"
                style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '7px 10px', borderRadius: 7, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit',
                  border: gearActive ? '1px solid #6d28d9' : '1px solid #dde3ef', background: gearActive ? '#ede9fe' : '#fff', color: gearActive ? '#6d28d9' : 'inherit' }}>
                <IconAdjustmentsHorizontal size={14} stroke={2} />
              </button>
              {showColsMenu && (
                <>
                  <div onClick={() => setShowColsMenu(false)} style={{ position: 'fixed', inset: 0, zIndex: 40 }} />
                  <div style={{ position: 'absolute', top: '110%', right: 0, width: 224, background: '#fff', border: '1px solid #e2e8f0', borderRadius: 10, boxShadow: '0 12px 28px rgba(15,23,42,.16)', padding: 10, zIndex: 41 }}>
                    <div style={{ fontSize: 10.5, fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: .4, marginBottom: 6 }}>Sắp xếp theo</div>
                    {SORT_OPTS.map(([v, label]) => (
                      <div key={v} onClick={() => setSortBy(v)} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 6px', borderRadius: 7, cursor: 'pointer', fontSize: 12.5, color: sortBy === v ? '#6d28d9' : '#334155', background: sortBy === v ? '#f5f3ff' : 'transparent', fontWeight: sortBy === v ? 600 : 400 }}>
                        {label}{sortBy === v && <span style={{ marginLeft: 'auto', fontWeight: 700 }}>✓</span>}
                      </div>
                    ))}
                    <div style={{ display: 'flex', gap: 6, margin: '6px 4px 2px' }}>
                      <button onClick={() => setSortDir('asc')} style={{ flex: 1, padding: '5px 0', borderRadius: 6, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', border: sortDir === 'asc' ? '1px solid #6d28d9' : '1px solid #dde3ef', background: sortDir === 'asc' ? '#ede9fe' : '#fff', color: sortDir === 'asc' ? '#6d28d9' : '#64748b' }}>↑ Tăng</button>
                      <button onClick={() => setSortDir('desc')} style={{ flex: 1, padding: '5px 0', borderRadius: 6, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', border: sortDir === 'desc' ? '1px solid #6d28d9' : '1px solid #dde3ef', background: sortDir === 'desc' ? '#ede9fe' : '#fff', color: sortDir === 'desc' ? '#6d28d9' : '#64748b' }}>↓ Giảm</button>
                    </div>
                    <div style={{ height: 1, background: '#f1f5f9', margin: '8px 2px' }} />
                    <div style={{ fontSize: 10.5, fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: .4, marginBottom: 4 }}>Hiển thị thẻ</div>
                    <div style={{ display: 'flex', gap: 6, margin: '2px 4px 2px' }}>
                      <button onClick={() => setDetailMode('gon')} style={{ flex: 1, padding: '5px 0', borderRadius: 6, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', border: detailMode === 'gon' ? '1px solid #6d28d9' : '1px solid #dde3ef', background: detailMode === 'gon' ? '#ede9fe' : '#fff', color: detailMode === 'gon' ? '#6d28d9' : '#64748b' }}>Gọn</button>
                      <button onClick={() => setDetailMode('day')} style={{ flex: 1, padding: '5px 0', borderRadius: 6, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', border: detailMode === 'day' ? '1px solid #6d28d9' : '1px solid #dde3ef', background: detailMode === 'day' ? '#ede9fe' : '#fff', color: detailMode === 'day' ? '#6d28d9' : '#64748b' }}>Đầy đủ</button>
                    </div>
                    <div style={{ fontSize: 10, color: '#94a3b8', padding: '0 4px 4px' }}>Gọn = 1 dòng chặng hiện tại; Đầy đủ = cả lịch sử. Bấm ▾ trên thẻ để bung riêng.</div>
                    <div style={{ height: 1, background: '#f1f5f9', margin: '8px 2px' }} />
                    <div style={{ fontSize: 10.5, fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: .4, marginBottom: 4 }}>Cột tuỳ chọn</div>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 4px', cursor: 'pointer', fontSize: 13, color: '#334155' }}>
                      <input type="checkbox" checked={showChuaChot} onChange={e => onToggleCol?.('chuaChot', e.target.checked)} /> Cột “Chưa chốt”
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 4px', cursor: 'pointer', fontSize: 13, color: '#334155' }}>
                      <input type="checkbox" checked={showHuy} onChange={e => onToggleCol?.('huy', e.target.checked)} /> Cột “Đã huỷ”
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 4px', cursor: 'pointer', fontSize: 13, color: '#334155' }}>
                      <input type="checkbox" checked={showKhongDen} onChange={e => onToggleCol?.('khongDen', e.target.checked)} /> Cột “Không đến”
                    </label>
                    <div style={{ height: 1, background: '#f1f5f9', margin: '8px 2px' }} />
                    <div style={{ fontSize: 10.5, fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: .4, marginBottom: 4 }}>Tự động làm mới</div>
                    <select value={refreshSec} onChange={e => onChangeRefresh?.(Number(e.target.value))}
                      style={{ width: '100%', padding: '6px 8px', border: '1px solid #dde3ef', borderRadius: 7, fontSize: 12.5, outline: 'none', fontFamily: 'inherit', background: '#fff', cursor: 'pointer' }}>
                      {REFRESH_OPTS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                    </select>
                  </div>
                </>
              )}
            </div>
          )
        })()}
        {onOpenDayNote && (
          <button onClick={onOpenDayNote} title="Ghi chú ngày"
            style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '7px 12px', borderRadius: 7, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit',
              border: hasNote ? '1px solid #6d28d9' : '1px solid #dde3ef', background: hasNote ? '#f5f3ff' : '#fff', color: hasNote ? '#6d28d9' : '#334155', fontWeight: hasNote ? 600 : 400 }}>
            📝 Ghi chú ngày
            {hasNote && <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#dc2626' }} />}
          </button>
        )}
        {khieuNai.length > 0 && (
          <span onClick={() => setVisitFilter('khieu_nai')} title="Lọc khiếu nại"
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6, background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', borderRadius: 7, padding: '6px 11px', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
            ⚑ Khiếu nại
            <span style={{ background: '#dc2626', color: '#fff', borderRadius: 99, padding: '0 7px', fontSize: 11 }}>{khieuNai.length}</span>
          </span>
        )}
      </div>

      {/* Panel lọc nâng cao */}
      {showFilterPanel && (
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: 16, marginTop: 8, flexShrink: 0 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
            <select value={sourceF} onChange={e => setSourceF(e.target.value)} style={selectStyle}><option value="">Tất cả nguồn</option>{distinctSources.map(v => <option key={v} value={v}>{v}</option>)}</select>
            <select value={groupF} onChange={e => setGroupF(e.target.value)} style={selectStyle}><option value="">Tất cả nhóm KH</option>{distinctGroups.map(v => <option key={v} value={v}>{v}</option>)}</select>
            <select value={dataTypeF} onChange={e => setDataTypeF(e.target.value)} style={selectStyle}><option value="">Tất cả loại data</option>{distinctDataTypes.map(v => <option key={v} value={v}>{v}</option>)}</select>
            <select value={staffF} onChange={e => setStaffF(e.target.value)} style={selectStyle}><option value="">Tất cả BS / KTV</option>{distinctStaff.map(v => <option key={v} value={v}>{v}</option>)}</select>
            <select value={saleF} onChange={e => setSaleF(e.target.value)} style={selectStyle}><option value="">Tất cả Sale</option>{distinctSales.map(v => <option key={v} value={v}>{v}</option>)}</select>
            <select value={serviceF} onChange={e => setServiceF(e.target.value)} style={selectStyle}><option value="">Tất cả dịch vụ</option>{distinctServices.map(v => <option key={v} value={v}>{v}</option>)}</select>
          </div>
          {hasAdvancedFilter && (
            <div style={{ marginTop: 10, textAlign: 'right' }}>
              <button onClick={clearAdvanced} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 11, color: '#dc2626', cursor: 'pointer', fontFamily: 'inherit' }}>
                <IconX size={12} /> Xóa lọc
              </button>
            </div>
          )}
        </div>
      )}

      {loading ? (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 40, color: '#9ca3af', fontSize: 13 }}>Đang tải...</div>
      ) : (
        <div style={{ display: 'flex', gap: 12, flex: 1, minHeight: 0, overflowX: 'auto', marginTop: 12 }}>
          {visibleLanes.map(lane => {
            const cards = laneMap[lane.key] || []
            const hc = LANE_HEADER_COLOR[lane.key]
            const isOver = overLane === lane.key
            return (
              <div key={lane.key}
                style={{ flex: '1 1 250px', minWidth: 250, background: isOver ? '#eef2ff' : '#f1f5f9', borderRadius: 12, border: `1px solid ${isOver ? '#6d28d9' : '#e2e8f0'}`, display: 'flex', flexDirection: 'column', minHeight: 0 }}
                onDragOver={(e) => handleDragOver(e, lane.key)} onDragLeave={handleDragLeave} onDrop={(e) => handleDrop(e, lane.key)}>
                <div style={{ padding: '10px 12px', display: 'flex', alignItems: 'center', gap: 8, borderRadius: '12px 12px 0 0', background: hc.bg, flexShrink: 0 }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: hc.color, flex: 1 }}>{lane.title}</span>
                  <span style={{ fontSize: 11, fontWeight: 700, background: 'rgba(0,0,0,.09)', color: hc.color, padding: '1px 8px', borderRadius: 99 }}>{cards.length}</span>
                </div>
                <div style={{ padding: 8, display: 'flex', flexDirection: 'column', gap: 8, flex: 1, minHeight: 0, overflowY: 'auto' }}>
                  {cards.length === 0 ? (
                    <div style={{ padding: '24px 0', textAlign: 'center', color: '#cbd5e1', fontSize: 12 }}>—</div>
                  ) : cards.map((appt, idx) => {
                    const isCancelled = appt.status === 'cancelled'
                    const isChuaChot = appt.status === 'chua_chot'
                    const isTerminal = isCancelled || isChuaChot
                    const st = STATUS_CFG[appt.status] || { label: appt.status, bg: '#f1f5f9', color: '#64748b' }
                    const badgeLabel = isCancelled ? (CANCEL_LABEL[appt.cancel_reason] || 'Đã huỷ') : st.label
                    const vt = VISIT_CFG[appt.visit_type]
                    const av = avatarOf(appt.customer_name)
                    const cd = appt.customer_detail || {}
                    const phone = appt.customer_phone || cd.phone
                    const grp = cd.customer_group
                    const gColor = groups.find(g => g.name === grp)?.color || '#475569'
                    const clk = clockInfo(appt, now, waitRules)
                    const stages = buildStages(appt)
                    const expanded = detailMode === 'day' || expandedIds.has(appt.id)
                    const hasStage = stages.tv.reached || stages.dt.reached
                    const beingDragged = dragId === appt.id
                    return (
                      <div key={appt.id} draggable={can('appointments.update')}
                        onDragStart={(e) => handleDragStart(e, appt)} onDragEnd={handleDragEnd} onClick={() => handleCardClick(appt)}
                        style={{ position: 'relative', background: beingDragged ? '#f8fafc' : '#fff', border: '1px solid #e2e8f0', borderLeft: `4px solid ${vt?.border || '#e2e8f0'}`, borderRadius: 10, padding: '10px 12px', cursor: 'pointer', opacity: beingDragged ? 0.5 : (isTerminal ? 0.85 : 1), boxShadow: '0 1px 2px rgba(15,23,42,.06)', userSelect: 'none', flexShrink: 0 }}>
                        <button onClick={(e) => openMenu(e, appt)}
                          style={{ position: 'absolute', top: 7, right: 7, width: 22, height: 20, border: 'none', background: 'transparent', color: '#94a3b8', fontWeight: 700, fontSize: 16, lineHeight: 1, cursor: 'pointer' }}>⋯</button>
                        {/* Hàng 1: STT + giờ + đồng hồ (pill) */}
                        <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 8, paddingRight: 24 }}>
                          <span style={{ fontSize: 10, fontWeight: 700, color: '#fff', background: '#1e293b', borderRadius: 5, padding: '1px 6px' }}>{idx + 1}</span>
                          <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044' }}>{fmtTime(appt.scheduled_at)}</span>
                          {clk && <span title={clk.tip} className={clk.blink ? 'wait-blink' : undefined} style={{ marginLeft: 'auto', fontSize: 10.5, fontWeight: 700, padding: '2px 8px', borderRadius: 99, background: clk.bg, color: clk.color }}>{clk.text}</span>}
                        </div>
                        {/* Hàng 2: avatar + tên + nhóm KH + SĐT */}
                        <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                          <span style={{ width: 30, height: 30, borderRadius: '50%', background: av.bg, color: av.color, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 700, flexShrink: 0 }}>{av.ch}</span>
                          <div style={{ minWidth: 0, flex: 1 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                              <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 140 }}>{appt.customer_name}</span>
                              {grp && <span style={{ fontSize: 9, fontWeight: 700, padding: '1px 6px', borderRadius: 4, background: gColor + '1a', color: gColor }}>{grp}</span>}
                              {appt.is_walkin && <span style={{ fontSize: 9, fontWeight: 700, padding: '1px 5px', borderRadius: 4, background: '#ffedd5', color: '#b45309' }}>Walk-in</span>}
                            </div>
                            {phone && <div style={{ fontSize: 11, color: '#94a3b8', fontFamily: 'monospace', marginTop: 1 }}>{phone}</div>}
                          </div>
                        </div>
                        <div style={{ height: 1, background: '#f1f5f9', margin: '8px 0' }} />
                        {appt.service_name && <div style={{ fontSize: 11.5, color: '#334155', fontWeight: 600, display: 'flex', gap: 6 }}><span>💉</span><span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{appt.service_name}</span></div>}
                        {cd.services_interest_names?.length > 0 && <div style={{ fontSize: 10.5, color: '#6d28d9', marginTop: 4, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>💡 {cd.services_interest_names.join(', ')}</div>}
                        {(cd.source_display || cd.province) && <div style={{ fontSize: 10.5, color: '#64748b', marginTop: 4 }}>📍 {[cd.source_display, cd.province].filter(Boolean).join(' · ')}</div>}
                        {isCancelled && endText(appt) && <div title={endText(appt)} style={{ fontSize: 10.5, color: '#b91c1c', marginTop: 5, background: '#fef2f2', borderRadius: 6, padding: '3px 7px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>✕ {endText(appt)}</div>}
                        {isChuaChot && endText(appt) && <div title={endText(appt)} style={{ fontSize: 10.5, color: '#9a3412', marginTop: 5, background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: 6, padding: '3px 7px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>○ {endText(appt)}</div>}
                        {/* Phòng · nhân sự · máy — lịch sử cộng dồn theo chặng */}
                        {!isTerminal && (expanded ? <DayAssign stages={stages} /> : <GonAssign stages={stages} />)}
                        {/* Footer: tiến độ chặng + bung + trạng thái */}
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 9 }}>
                          {!isTerminal && !expanded && <ProgChips stages={stages} />}
                          {!isTerminal && detailMode === 'gon' && hasStage && (
                            <button onClick={(e) => { e.stopPropagation(); toggleExpand(appt.id) }}
                              title={expanded ? 'Thu gọn' : 'Xem lịch sử các chặng'}
                              style={{ border: 'none', background: 'transparent', color: '#94a3b8', cursor: 'pointer', fontSize: 11, padding: '0 2px', lineHeight: 1 }}>{expanded ? '▴' : '▾'}</button>
                          )}
                          <span style={{ marginLeft: 'auto', fontSize: 10, fontWeight: 700, background: st.bg, color: st.color, padding: '2px 8px', borderRadius: 99 }}>{badgeLabel}</span>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Menu "..." */}
      {menuAppt && mi && (
        <>
          <div onClick={closeMenu} style={{ position: 'fixed', inset: 0, zIndex: 40 }} />
          <div ref={menuRef} style={{ position: 'fixed', top: menuPos.top, left: menuPos.left, width: 214, maxHeight: 'calc(100vh - 16px)', overflowY: 'auto', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 10, boxShadow: '0 12px 28px rgba(15,23,42,.18)', padding: 5, zIndex: 41 }}>
            {mi.common.map(([k, label]) => <div key={k} onClick={() => runAction(k)} style={k === 'phanlai' ? { ...miStyle, background: '#f5f3ff', color: '#6d28d9', fontWeight: 600 } : miStyle}>{label}</div>)}
            {mi.forward.length > 0 && sep}
            {mi.forward.map(([k, label]) => <div key={k} onClick={() => runAction(k)} style={miStyle}>▶  {label}</div>)}
            {mi.lui.length > 0 && <><div style={{ fontSize: 10, color: '#94a3b8', padding: '4px 10px 2px', textTransform: 'uppercase', letterSpacing: .3 }}>Lùi lại</div>{mi.lui.map(([k, label]) => <div key={k} onClick={() => runAction(k)} style={miStyle}>{label}</div>)}</>}
            {mi.term.length > 0 && sep}
            {mi.term.map(([k, label]) => <div key={k} onClick={() => runAction(k)} style={{ ...miStyle, color: '#dc2626' }}>{label}</div>)}
          </div>
        </>
      )}
    </div>
  )
}
