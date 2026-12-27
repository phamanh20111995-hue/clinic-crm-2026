import { useCatalog, useSetting, useVisitTypes } from '../../../store/configStore'
import { useState, useEffect, useCallback, useRef } from 'react'
import { getTodayAppointments } from '../../../api/letan'

// ===== View Lich (calendar): Thang / Tuan / Ngay — khop Qub-X =====
// Xep theo GIO (khong cot resource — tranh phinh to); phong/nhan su hien trong block.
// Chi hien thi; bam block -> onOpenAppt; bam o/gio trong -> onCreateAt(iso) (optional).

const ACCENT = '#b45309'
const PXMIN = 0.8
const CAL_LS = 'letan_cal_view'

const STCOL = {
  pending:         { bg: '#fef9c3', bd: '#ca8a04', fg: '#854d0e' },
  confirmed:       { bg: '#dbeafe', bd: '#2563eb', fg: '#1e40af' },
  waiting_consult: { bg: '#ede9fe', bd: '#7c3aed', fg: '#6d28d9' },
  consulting:      { bg: '#fef3c7', bd: '#d97706', fg: '#92400e' },
  waiting_treat:   { bg: '#fce7f3', bd: '#db2777', fg: '#9d174d' },
  in_progress:     { bg: '#dcfce7', bd: '#16a34a', fg: '#166534' },
  done:            { bg: '#ccfbf1', bd: '#0d9488', fg: '#0f766e' },
  cancelled:       { bg: '#fee2e2', bd: '#dc2626', fg: '#b91c1c' },
  chua_chot:       { bg: '#ffedd5', bd: '#ea580c', fg: '#9a3412' },  // khach da tu van, chua mua — van hien tren lich (khong an)
}

const nn = (x) => String(x).padStart(2, '0')
const pad = (d) => `${d.getFullYear()}-${nn(d.getMonth() + 1)}-${nn(d.getDate())}`
const parseD = (s) => { const d = new Date((s || '') + 'T00:00:00'); return isNaN(d) ? new Date() : d }
const startOfWeek = (d) => { const x = new Date(d); const g = (x.getDay() + 6) % 7; x.setDate(x.getDate() - g); x.setHours(0, 0, 0, 0); return x }
const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
const WD_FULL = ['Chủ Nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy']

const apptMin = (a) => { const d = new Date(a.scheduled_at); return d.getHours() * 60 + d.getMinutes() }
const apptHM = (a) => { const d = new Date(a.scheduled_at); return `${nn(d.getHours())}:${nn(d.getMinutes())}` }
const roomOf = (a) => a.treatment_room_name || a.room_name || ''

function overlapCols(evs, durOf) {
  const s = evs.map(e => ({ e, start: apptMin(e), end: apptMin(e) + durOf(e) })).sort((a, b) => a.start - b.start)
  let cl = [], out = []
  const flush = () => {
    const cols = []
    cl.forEach(it => { let c = 0; while (cols[c] && cols[c] > it.start) c++; it.col = c; cols[c] = it.end })
    const n = Math.max(...cl.map(i => i.col)) + 1
    cl.forEach(i => { i.cols = n }); out.push(...cl); cl = []
  }
  s.forEach(it => { if (cl.length && it.start >= Math.max(...cl.map(c => c.end))) flush(); cl.push(it) })
  if (cl.length) flush()
  return out
}

const navBtn = { border: '1px solid #dde3ef', borderRadius: 7, padding: '6px 10px', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' }

export default function CalendarView({ viewDate, onDateChange, onOpenAppt, onCreateAt }) {
  const visits = useVisitTypes()
  const durOf = (a) => visits.of(a.visit_type)?.minutes || 45
  const [open, close] = useSetting('appt.hours', [7, 20])
  const newGroup = useCatalog('group').find(g => g.code === 'khach_moi')?.name
  const isNew = (a) => !!newGroup && a.customer_detail?.customer_group === newGroup
  const [calView, setCalView] = useState(() => { try { return localStorage.getItem(CAL_LS) || 'day' } catch { return 'day' } })
  const [appts, setAppts] = useState([])
  const [loading, setLoading] = useState(false)
  const [now, setNow] = useState(Date.now())
  const scrollRef = useRef(null)
  const refDate = parseD(viewDate)
  const today = new Date()

  useEffect(() => { try { localStorage.setItem(CAL_LS, calView) } catch { /* ignore */ } }, [calView])
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 60000); return () => clearInterval(t) }, [])

  // Khoang ngay can lay theo view
  const range = useCallback(() => {
    const d = parseD(viewDate)
    if (calView === 'day') return [pad(d), pad(d)]
    if (calView === 'week') { const m = startOfWeek(d); const e = new Date(m); e.setDate(m.getDate() + 6); return [pad(m), pad(e)] }
    const first = new Date(d.getFullYear(), d.getMonth(), 1)
    const gs = startOfWeek(first); const ge = new Date(gs); ge.setDate(gs.getDate() + 41)
    return [pad(gs), pad(ge)]
  }, [calView, viewDate])

  useEffect(() => {
    let alive = true
    const [from, to] = range()
    setLoading(true)
    getTodayAppointments({ from, to })
      .then(r => { if (alive) setAppts(r.data?.results ?? r.data ?? []) })
      .catch(() => { if (alive) setAppts([]) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [range])

  const shift = (dir) => {
    const d = parseD(viewDate)
    if (calView === 'day') d.setDate(d.getDate() + dir)
    else if (calView === 'week') d.setDate(d.getDate() + 7 * dir)
    else d.setMonth(d.getMonth() + dir)
    onDateChange?.(pad(d))
  }
  const goToday = () => onDateChange?.(pad(new Date()))

  // dem hien thi / an (huy, khong den)
  const shown = appts.filter(a => a.status !== 'cancelled')
  const hidden = appts.length - shown.length
  const label = calView === 'day'
    ? `${WD_FULL[refDate.getDay()]}, ${refDate.getDate()}/${refDate.getMonth() + 1}/${refDate.getFullYear()}`
    : calView === 'week'
      ? (() => { const m = startOfWeek(refDate); const e = new Date(m); e.setDate(m.getDate() + 6); return `${m.getDate()}/${m.getMonth() + 1} – ${e.getDate()}/${e.getMonth() + 1}/${e.getFullYear()}` })()
      : `Tháng ${refDate.getMonth() + 1} năm ${refDate.getFullYear()}`

  // Khung giờ = giờ mở cửa, nới ra nếu có lịch nằm ngoài để không lịch nào bị khuất
  const DAY_START = Math.min(open, ...shown.map(a => Math.floor(apptMin(a) / 60)))
  const DAY_END = Math.max(close, ...shown.map(a => Math.min(24, Math.ceil((apptMin(a) + durOf(a)) / 60))))
  const openTop = (open - DAY_START) * 60 * PXMIN
  useEffect(() => { scrollRef.current?.scrollTo({ top: Math.max(0, openTop - 8) }) }, [openTop, calView, loading])
  const gridH = (DAY_END - DAY_START) * 60 * PXMIN

  const Block = (a, { left, width, top, height, compact }) => {
    const c = STCOL[a.status] || STCOL.pending
    return (
      <div key={a.id} onClick={(e) => { e.stopPropagation(); onOpenAppt?.(a) }}
        title={`${apptHM(a)} · ${a.customer_name}${a.service_name ? ' · ' + a.service_name : ''}`}
        style={{ position: 'absolute', top, height, left, width, background: c.bg, borderLeft: `3px solid ${c.bd}`, color: c.fg, borderRadius: 6, padding: compact ? '1px 4px' : '3px 7px', overflow: 'hidden', cursor: 'pointer', boxShadow: '0 1px 2px rgba(15,23,42,.08)', fontSize: compact ? 9 : 11, lineHeight: 1.3 }}>
        <div style={{ fontWeight: 700, fontSize: compact ? 9 : 10 }}>{apptHM(a)}</div>
        <div style={{ fontWeight: 700, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
          {compact ? (a.customer_name || '').split(' ').slice(-2).join(' ') : a.customer_name}
          {isNew(a) && <span style={{ fontSize: 8, fontWeight: 800, background: '#dbeafe', color: '#1d4ed8', borderRadius: 3, padding: '0 3px', marginLeft: 3 }}>{compact ? 'M' : 'MỚI'}</span>}
        </div>
        {!compact && height > 34 && a.service_name && <div style={{ color: '#475569', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>💉 {a.service_name}</div>}
        {!compact && height > 50 && roomOf(a) && <div style={{ fontSize: 10, color: '#64748b', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>🚪 {roomOf(a)}</div>}
      </div>
    )
  }

  // ------- DAY -------
  const renderDay = () => {
    const rows = []
    for (let h = DAY_START; h < DAY_END; h++) rows.push(h)
    const dayAppts = shown.filter(a => sameDay(new Date(a.scheduled_at), refDate))
    const placed = overlapCols(dayAppts, durOf)
    const nowD = new Date(now)
    const showNow = sameDay(nowD, today) && sameDay(refDate, today)
    const nowTop = (nowD.getHours() * 60 + nowD.getMinutes() - DAY_START * 60) * PXMIN
    return (
      <>
        <div style={{ padding: '8px 12px', borderBottom: '1px solid #e2e8f0', background: '#f8fafc', fontWeight: 700, fontSize: 12.5 }}>{label}</div>
        <div ref={scrollRef} style={{ display: 'flex', maxHeight: 560, overflowY: 'auto' }}>
          <div style={{ width: 52, flexShrink: 0 }}>
            {rows.map(h => <div key={h} style={{ height: 60 * PXMIN, borderTop: '1px solid #eef2f7', position: 'relative' }}><span style={{ position: 'absolute', top: -7, right: 6, fontSize: 10, color: '#94a3b8', background: '#fff', padding: '0 2px' }}>{nn(h)}:00</span></div>)}
          </div>
          <div style={{ flex: 1, position: 'relative', height: gridH }} onClick={() => onCreateAt?.(pad(refDate))}>
            {rows.map(h => <div key={h} style={{ height: 60 * PXMIN, borderTop: '1px solid #eef2f7' }} />)}
            <div style={{ position: 'absolute', inset: 0 }}>
              {placed.map(it => { const top = (it.start - DAY_START * 60) * PXMIN, height = durOf(it.e) * PXMIN - 2, w = 100 / it.cols
                return Block(it.e, { top, height, left: `calc(${it.col * w}% + 2px)`, width: `calc(${w}% - 4px)`, compact: false }) })}
              {showNow && nowTop >= 0 && nowTop <= gridH && <div style={{ position: 'absolute', left: 0, right: 0, top: nowTop, height: 2, background: '#ef4444', zIndex: 5 }}><span style={{ position: 'absolute', left: -4, top: -3, width: 8, height: 8, borderRadius: '50%', background: '#ef4444' }} /></div>}
            </div>
          </div>
        </div>
      </>
    )
  }

  // ------- WEEK -------
  const renderWeek = () => {
    const mon = startOfWeek(refDate)
    const rows = []
    for (let h = DAY_START; h < DAY_END; h++) rows.push(h)
    const WD = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']
    const days = Array.from({ length: 7 }, (_, i) => { const d = new Date(mon); d.setDate(mon.getDate() + i); return d })
    return (
      <>
        <div style={{ display: 'grid', gridTemplateColumns: '52px repeat(7,1fr)', background: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
          <div />
          {days.map((d, i) => { const tod = sameDay(d, today)
            return <div key={i} style={{ padding: '6px 4px', textAlign: 'center', fontSize: 11, fontWeight: 700, borderLeft: '1px solid #eef2f7', color: tod ? '#6d28d9' : '#475569' }}>{WD[i]}<span style={{ fontSize: 14, marginLeft: 4, color: tod ? '#fff' : '#0f2044', background: tod ? '#16a34a' : 'transparent', borderRadius: 6, padding: tod ? '0 6px' : 0 }}>{d.getDate()}</span></div> })}
        </div>
        <div ref={scrollRef} style={{ display: 'grid', gridTemplateColumns: '52px repeat(7,1fr)', maxHeight: 560, overflowY: 'auto' }}>
          <div>{rows.map(h => <div key={h} style={{ height: 60 * PXMIN, borderTop: '1px solid #eef2f7', position: 'relative' }}><span style={{ position: 'absolute', top: -7, right: 6, fontSize: 10, color: '#94a3b8', background: '#fff', padding: '0 2px' }}>{nn(h)}</span></div>)}</div>
          {days.map((d, i) => {
            const dayAppts = shown.filter(a => sameDay(new Date(a.scheduled_at), d))
            const placed = overlapCols(dayAppts, durOf)
            return (
              <div key={i} style={{ position: 'relative', borderLeft: '1px solid #eef2f7', height: gridH }} onClick={() => onCreateAt?.(pad(d))}>
                {rows.map(h => <div key={h} style={{ height: 60 * PXMIN, borderTop: '1px solid #eef2f7' }} />)}
                <div style={{ position: 'absolute', inset: 0 }}>
                  {placed.map(it => { const top = (it.start - DAY_START * 60) * PXMIN, height = Math.max(15, durOf(it.e) * PXMIN - 2), w = 100 / it.cols
                    return Block(it.e, { top, height, left: `calc(${it.col * w}% + 2px)`, width: `calc(${w}% - 4px)`, compact: true }) })}
                </div>
              </div>
            )
          })}
        </div>
      </>
    )
  }

  // ------- MONTH -------
  const renderMonth = () => {
    const first = new Date(refDate.getFullYear(), refDate.getMonth(), 1)
    const gs = startOfWeek(first)
    const cells = Array.from({ length: 42 }, (_, i) => { const d = new Date(gs); d.setDate(gs.getDate() + i); return d })
    const head = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'CN']
    return (
      <>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7,1fr)', background: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
          {head.map(h => <div key={h} style={{ padding: '7px 0', textAlign: 'center', fontSize: 11, fontWeight: 700, color: '#64748b' }}>{h}</div>)}
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7,1fr)', maxHeight: 560, overflowY: 'auto' }}>
          {cells.map((d, i) => {
            const out = d.getMonth() !== refDate.getMonth()
            const tod = sameDay(d, today)
            const list = shown.filter(a => sameDay(new Date(a.scheduled_at), d)).sort((a, b) => apptMin(a) - apptMin(b))
            const top3 = list.slice(0, 3)
            return (
              <div key={i} onClick={() => onCreateAt?.(pad(d))}
                style={{ minHeight: 100, borderLeft: i % 7 === 0 ? 'none' : '1px solid #eef2f7', borderTop: '1px solid #eef2f7', padding: '4px 5px', background: out ? '#fafbfc' : '#fff', cursor: 'pointer' }}>
                <div style={{ fontSize: 11, fontWeight: 600, textAlign: 'right', color: out ? '#cbd5e1' : (tod ? '#fff' : '#334155'), background: tod ? '#16a34a' : 'transparent', borderRadius: 6, padding: tod ? '0 6px' : 0, display: tod ? 'inline-block' : 'block', float: tod ? 'right' : 'none' }}>{d.getDate()}</div>
                <div style={{ clear: 'both' }}>
                  {top3.map(a => { const c = STCOL[a.status] || STCOL.pending
                    return <div key={a.id} onClick={(e) => { e.stopPropagation(); onOpenAppt?.(a) }} style={{ fontSize: 10, marginTop: 2, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', color: c.fg, cursor: 'pointer' }}><span style={{ fontWeight: 700 }}>{apptHM(a)}</span> {a.customer_name}{isNew(a) && <span style={{ fontSize: 8, fontWeight: 800, background: '#dbeafe', color: '#1d4ed8', borderRadius: 3, padding: '0 3px', marginLeft: 2 }}>M</span>}</div> })}
                  {list.length > 3 && <div style={{ fontSize: 10, color: '#6d28d9', marginTop: 2, fontWeight: 600 }}>+{list.length - 3} lịch khác</div>}
                </div>
              </div>
            )
          })}
        </div>
      </>
    )
  }

  const segBtn = (key, text) => (
    <button onClick={() => setCalView(key)} style={{ border: 'none', background: calView === key ? '#dcfce7' : '#fff', color: calView === key ? '#166534' : '#64748b', fontWeight: calView === key ? 700 : 400, padding: '6px 14px', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' }}>{text}</button>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 10, flexShrink: 0 }}>
        <span style={{ display: 'inline-flex', border: '1px solid #dde3ef', borderRadius: 8, overflow: 'hidden' }}>
          {segBtn('month', 'Tháng')}{segBtn('week', 'Tuần')}{segBtn('day', 'Ngày')}
        </span>
        <button onClick={() => shift(-1)} style={navBtn}>←</button>
        <span style={{ fontWeight: 700, fontSize: 13, minWidth: 170, textAlign: 'center' }}>{label}</span>
        <button onClick={() => shift(1)} style={navBtn}>→</button>
        <button onClick={goToday} style={{ ...navBtn, color: ACCENT, borderColor: ACCENT, fontWeight: 600 }}>Hôm nay</button>
        <span style={{ marginLeft: 'auto', fontSize: 11.5, color: '#64748b' }}>
          {loading ? 'Đang tải…' : <>{shown.length} hiển thị{hidden > 0 ? ` · ${hidden} đã ẩn (huỷ/không đến)` : ''}</>}
        </span>
      </div>
      <div style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, overflow: 'hidden', flex: 1, minHeight: 0 }}>
        {calView === 'day' ? renderDay() : calView === 'week' ? renderWeek() : renderMonth()}
      </div>
    </div>
  )
}
