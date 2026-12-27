import { useCan, useCatalog, useVisitTypes } from '../../../store/configStore'
import { waitAlert } from '../../../utils/waitAlert'
import { useState, useEffect, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { getTodayAppointments, getRooms, getUsers, checkinAppointment, toTreatment, getSaleUsers, assignSale, updateAppointment, enqueueAppointment, checkoutAppointment, getDayNote, getUiPrefs, saveUiPrefs } from '../../../api/letan'
import AppointmentTableView from '../views/AppointmentTableView'
import KanbanView from '../views/KanbanView'
import CalendarView from '../views/CalendarView'
import AssignRoomModal from '../modals/AssignRoomModal'
import CheckOutModal from '../modals/CheckOutModal'
import EnqueueModal from '../modals/EnqueueModal'
import EditApptModal from '../modals/EditApptModal'
import CancelApptModal from '../modals/CancelApptModal'
import DatLichModal from '../modals/DatLichModal'
import DayNoteModal from '../modals/DayNoteModal'
import StageAssignModal from '../modals/StageAssignModal'
import toast from 'react-hot-toast'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { isDay } from '../../../utils/timeRange'

// Vai duoc xem doanh thu tren man le tan (le tan CHI xem cong no, KHONG doanh thu)

const ACCENT = '#b45309'

function StatCard({ label, value, accent }) {
  return (
    <div style={{ background: '#fff', borderRadius: 10, border: '1px solid #dde3ef', padding: '12px 16px', boxShadow: '0 1px 4px rgba(0,0,0,.06)' }}>
      <p style={{ fontSize: 22, fontWeight: 700, color: accent, lineHeight: 1.1, margin: 0 }}>{value ?? 0}</p>
      <p style={{ fontSize: 11, color: '#6b7280', marginTop: 4, margin: '4px 0 0' }}>{label}</p>
    </div>
  )
}

export default function HoMnayTab({ onWalkIn, reloadSignal, newWalkIn }) {
  const waitRules = useCatalog('wait_rule')
  const visits = useVisitTypes()
  const navigate = useNavigate()
  const canSeeRevenue = useCan()('reports.revenue')
  const [appts, setAppts]         = useState([])
  const [rooms, setRooms]         = useState([])
  const [bsList, setBsList]       = useState([])
  const [ktvList, setKtvList]     = useState([])
  const [saleUsers, setSaleUsers] = useState([])
  const [loading, setLoading]     = useState(true)
  const [modal, setModal]         = useState(null)
  const [modalAppt, setModalAppt] = useState(null)
  const [cancelReason, setCancelReason] = useState('huy')
  const [showDayNote, setShowDayNote] = useState(false)
  const [hasNote, setHasNote] = useState(false)
  const [stageModal, setStageModal] = useState(null) // { appt, stage, fromDrag }
  // Đường dẫn cũ ?date=... vẫn mở đúng ngày
  const [oldDate] = useState(() => new URLSearchParams(window.location.search).get('date'))
  const t = useTimeRange('lichhen', { def: 'today', initial: isDay(oldDate) ? `${oldDate}_${oldDate}` : undefined })
  const multiDay = t.a !== t.b || t.all
  const viewDate = !multiDay ? t.a : t.has(t.now) ? t.now : t.a      // ngày của Lịch và ghi chú ngày khi đang xem cả khoảng
  const setViewDate = useCallback(d => t.setRange([d, d]), [t])
  const [total, setTotal] = useState(0)                              // tổng lịch trong khoảng, có thể nhiều hơn số tải về
  const [view, setView]           = useState(() => {      // nho view dang lam qua reload
    try { return localStorage.getItem('letan_homnay_view') || 'danhsach' } catch { return 'danhsach' }
  }) // 'danhsach' | 'kanban' | 'lich'
  useEffect(() => { try { localStorage.setItem('letan_homnay_view', view) } catch { /* ignore */ } }, [view])
  const [now, setNow]             = useState(Date.now())
  // Cai dat Bang theo TAI KHOAN (cot hien/an + muc tu dong lam moi) — luu qua ui_prefs
  const [boardPrefs, setBoardPrefs] = useState({ cols: { chuaChot: true, huy: false, khongDen: false }, refresh_sec: 10 })

  const reloadDayNote = useCallback(() => {
    getDayNote(viewDate).then(r => setHasNote(!!(r.data?.thong_bao))).catch(() => {})
  }, [viewDate])
  useEffect(() => { reloadDayNote() }, [reloadDayNote])

  const isToday = !multiDay && viewDate === t.now
  const liveRefresh = t.has(t.now) && appts.length <= 200              // khoảng dài thì bấm Làm mới, không tự tải liên tục

  // Nap cai dat Bang theo tai khoan 1 lan
  useEffect(() => {
    getUiPrefs().then(r => {
      const b = (r.data ?? r)?.letan_board || {}
      setBoardPrefs(prev => ({
        cols: { ...prev.cols, ...(b.cols || {}) },
        refresh_sec: typeof b.refresh_sec === 'number' ? b.refresh_sec : prev.refresh_sec,
      }))
    }).catch(() => {})
  }, [])
  const updateBoardCols = useCallback((key, val) => {
    setBoardPrefs(prev => {
      const cols = { ...prev.cols, [key]: val }
      saveUiPrefs({ letan_board: { cols } }).catch(() => {})   // gui CA cum cols → khong mat key khac khi backend gop
      return { ...prev, cols }
    })
  }, [])
  const updateRefreshSec = useCallback((sec) => {
    setBoardPrefs(prev => ({ ...prev, refresh_sec: sec }))
    saveUiPrefs({ letan_board: { refresh_sec: sec } }).catch(() => {})
  }, [])

  const patchAppt = useCallback((updated) => {
    setAppts(prev => prev.map(a => a.id === updated.id ? updated : a))
  }, [])

  const loadSeq = useRef(0)            // đổi ngày nhanh thì chỉ nhận kết quả của lần cuối
  const loadAppts = useCallback(async () => {
    const seq = ++loadSeq.current
    try {
      const res = await getTodayAppointments(!multiDay ? { date: t.a } : t.all ? { from: '2000-01-01' } : t.params)
      if (seq !== loadSeq.current) return
      setAppts(res.data?.results ?? res.data ?? [])
      setTotal(res.data?.count ?? 0)
    } catch { /* giữ danh sách đang có */ }
  }, [t, multiDay])

  const loadStatic = useCallback(async () => {
    // Load ĐỘC LẬP — 1 endpoint lỗi không làm rỗng các list khác (tránh mất inline)
    const safe = (p, set) => p.then(r => set(r.data?.results ?? r.data ?? [])).catch(() => {})
    await Promise.all([
      safe(getRooms(), setRooms),
      safe(getSaleUsers(), setSaleUsers),
      safe(getUsers({ role: 'BS' }), setBsList),
      safe(getUsers({ role: 'KTV' }), setKtvList),
    ])
  }, [])

  const loadAll = useCallback(async () => {
    setLoading(true)
    await Promise.all([loadAppts(), loadStatic()])
    setLoading(false)
  }, [loadAppts, loadStatic])

  useEffect(() => { loadAll() }, [loadAll])
  // Reload khi vua tao walk-in (tin hieu tu LetanPage)
  useEffect(() => { if (reloadSignal) loadAppts() }, [reloadSignal]) // eslint-disable-line react-hooks/exhaustive-deps
  // Walk-in vua tao → chen NGAY vao dau danh sach (optimistic, khong cho refetch) — nhanh nhu Qub-X
  useEffect(() => {
    if (!newWalkIn?.id) return
    const d = (newWalkIn.scheduled_at || '').slice(0, 10)
    if (d && !t.has(d)) return   // khac ngay dang xem → de refetch lo
    setAppts(prev => prev.some(a => a.id === newWalkIn.id) ? prev : [newWalkIn, ...prev])
  }, [newWalkIn]) // eslint-disable-line react-hooks/exhaustive-deps

  // Auto-refresh theo mức cài đặt (mặc định 10s, như Qub-X) — chỉ khi xem hôm nay; 0 = Tắt
  useEffect(() => {
    if (!liveRefresh || !boardPrefs.refresh_sec) return
    const t = setInterval(loadAppts, boardPrefs.refresh_sec * 1000)
    return () => clearInterval(t)
  }, [loadAppts, liveRefresh, boardPrefs.refresh_sec])

  // Tick 30s cho đồng hồ chờ / Đang trễ đếm live
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30000)
    return () => clearInterval(t)
  }, [])

  // KPI stats
  const booked     = appts.filter(a => a.status !== 'cancelled').length  // "Lịch hôm nay" không tính huỷ/không đến
  const daDen      = appts.filter(a => !['pending', 'cancelled'].includes(a.status)).length
  const dangDT     = appts.filter(a => a.status === 'in_progress').length
  const hoanThanh  = appts.filter(a => a.status === 'done').length
  const dangTre    = appts.filter(a => !['consulting', 'in_progress'].includes(a.status) && waitAlert(a, now, waitRules)).length
  const daThu      = '0 ₫'

  // Waiting (dùng cho badge)
  const waitingAll = appts.filter(a => a.status === 'waiting_consult' || a.status === 'waiting_treat').length

  // Actions
  const handleCheckin = async (appt) => {
    const prev = appt
    patchAppt({ ...appt, status: 'confirmed', status_display: 'Xác nhận đến' })
    try {
      const res = await checkinAppointment(appt.id)
      patchAppt(res.data)
      toast.success(`Check-in ${appt.customer_name}`)
    } catch (err) {
      patchAppt(prev)
      toast.error(err.response?.data?.detail ?? 'Lỗi check-in')
    }
  }

  const handleToTreatment = async (appt) => {
    const prev = appt
    patchAppt({ ...appt, status: 'waiting_treat', visit_type: visits.isTreat(appt.visit_type) ? appt.visit_type : 'dieu_tri', room: null, room_name: null, status_display: 'Chờ điều trị' })
    try {
      const res = await toTreatment(appt.id)
      patchAppt(res.data)
      toast.success(`${appt.customer_name} → chờ điều trị`)
    } catch (err) {
      patchAppt(prev)
      toast.error(err.response?.data?.detail ?? 'Lỗi chuyển điều trị')
    }
  }

  const handleEnqueue = async (appt, visitType) => {
    const prev = appt
    patchAppt({ ...appt, status: visits.isTreat(visitType) ? 'waiting_treat' : 'waiting_consult', visit_type: visitType })
    try {
      const res = await enqueueAppointment(appt.id, visitType)
      patchAppt(res.data)
      toast.success(`${appt.customer_name} → chờ ${visits.isTreat(visitType) ? 'điều trị' : 'tư vấn'}`)
    } catch (err) {
      patchAppt(prev)
      toast.error(err.response?.data?.detail ?? 'Lỗi chuyển hàng chờ')
    }
  }

  const handleAssignSale = async (appt, saleId, saleName) => {
    if (!saleId) return
    const prev = appt
    patchAppt({ ...appt, sale: saleId, sale_name: saleName ?? appt.sale_name, customer_detail: { ...(appt.customer_detail ?? {}), sale_name: saleName ?? appt.customer_detail?.sale_name } })
    try {
      const res = await assignSale(appt.id, saleId)
      patchAppt(res.data)
      toast.success(`Đã chỉ định Sale cho ${appt.customer_name}`)
    } catch (err) {
      patchAppt(prev)
      toast.error(err.response?.data?.detail ?? 'Lỗi chỉ định Sale')
      throw err
    }
  }

  const handleUpdateField = useCallback(async (appt, field, value, extra = {}) => {
    const prev = appt
    const val = value === '' ? null : value
    patchAppt({ ...appt, [field]: val, ...extra })
    try {
      // "Đã về" phải qua checkout: trừ buổi + chia tua + nhả phòng
      const res = field === 'status' && val === 'done'
        ? await checkoutAppointment(appt.id)
        : await updateAppointment(appt.id, { [field]: val })
      patchAppt(res.data)
      toast.success('Đã cập nhật')
    } catch (err) {
      patchAppt(prev)
      throw err
    }
  }, [patchAppt])

  const openEnqueue  = (appt) => { setModalAppt(appt); setModal('enqueue') }
  const openAssign   = (appt) => { setModalAppt(appt); setModal('assign') }
  const openCheckout = (appt) => { setModalAppt(appt); setModal('checkout') }
  const openEdit     = (appt) => { setModalAppt(appt); setModal('edit') }
  const openCancel   = (appt, reason) => { setModalAppt(appt); setCancelReason(reason); setModal('cancel') }
  const closeModal   = () => setModal(null)

  // Phan phong · nhan su THEO CHANG (tu van != dieu tri)
  const stageOfStatus = (s) => (['waiting_treat', 'in_progress'].includes(s) ? 'dieu_tri' : 'tu_van')
  const openStage  = (appt, stage, fromDrag) => setStageModal({ appt, stage, fromDrag })
  const closeStage = () => setStageModal(null)

  // Luu nhieu truong 1 lan (co the kem advance trang thai khi keo-tha)
  const handleAssignStage = async (appt, fields, extras, advanceTo) => {
    const payload = { ...fields }
    if (advanceTo) payload.status = advanceTo
    const prev = appt
    patchAppt({ ...appt, ...fields, ...extras, ...(advanceTo ? { status: advanceTo } : {}) })
    closeStage()
    try {
      const res = await updateAppointment(appt.id, payload)
      patchAppt(res.data)
      toast.success('Đã phân phòng · nhân sự')
    } catch (err) {
      patchAppt(prev)
      toast.error(err.response?.data?.detail ?? 'Lỗi cập nhật')
    }
  }

  // Bat buoc co ly do (cancel_note) — giong Qub-X. reason: 'huy' | 'khong_den' | 'chua_chot'
  // chua_chot KHONG phai huy: status rieng 'chua_chot', khach da tu van nhung chua mua (van hien tren lich/danh sach)
  const handleCancel = async (appt, reason, note = '', reasonId = null) => {
    const prev = appt
    const isCC = reason === 'chua_chot'
    const payload = isCC
      ? { status: 'chua_chot', cancel_note: note, end_reason: reasonId }
      : { status: 'cancelled', cancel_reason: reason, cancel_note: note, end_reason: reasonId }
    patchAppt({ ...appt, ...payload })
    try {
      const res = await updateAppointment(appt.id, payload)
      patchAppt(res.data)
      toast.success(isCC ? `${appt.customer_name}: đánh dấu chưa chốt`
        : reason === 'khong_den' ? `${appt.customer_name}: đánh dấu không đến`
        : `Đã huỷ lịch ${appt.customer_name}`)
    } catch (err) {
      patchAppt(prev)
      toast.error(err.response?.data?.detail ?? 'Lỗi cập nhật')
      throw err
    }
  }

  const handleCopyPhone = (appt) => {
    const p = appt.customer_phone || appt.customer_detail?.phone || ''
    if (!p) { toast('Không có SĐT'); return }
    try { navigator.clipboard?.writeText(p); toast.success('Đã sao chép SĐT') } catch { toast.error('Không sao chép được') }
  }

  // Đổi trạng thái từ menu / kéo thả: lỗi thì báo đúng lý do máy chủ trả về
  const setStatus = (appt, status) =>
    handleUpdateField(appt, 'status', status).catch(err => toast.error(err.response?.data?.detail ?? 'Lỗi cập nhật'))

  // Menu "..." trên card
  const handleAction = (appt, key) => {
    switch (key) {
      case 'view':      { const cid = appt.customer ?? appt.customer_detail?.id; if (cid) navigate('/customers/' + cid + '?from=letan'); break }
      case 'copy':      handleCopyPhone(appt); break
      case 'phanlai':   openStage(appt, stageOfStatus(appt.status), false); break
      case 'edit':      openEdit(appt); break
      case 'den':       handleCheckin(appt); break
      case 'tuvan':     setStatus(appt, 'consulting'); break
      case 'dieutri':   setStatus(appt, 'in_progress'); break
      case 'hoanthanh': handleCheckoutDirect(appt); break
      case 've_dat':    setStatus(appt, 'pending'); break
      case 've_tuvan':  setStatus(appt, 'consulting'); break
      case 'chuachot':  openCancel(appt, 'chua_chot'); break
      case 'datlai':    { setModalAppt(appt); setModal('datlich'); break }
      case 'huy':       openCancel(appt, 'huy'); break
      case 'khongden':  openCancel(appt, 'khong_den'); break
      default: break
    }
  }

  // Hoàn thành trực tiếp (checkout: trừ buổi + chia tua + nhả phòng) — không cần mở modal
  const handleCheckoutDirect = async (appt) => {
    try {
      const res = await checkoutAppointment(appt.id)
      patchAppt(res.data)
      toast.success(`${appt.customer_name} đã hoàn thành`)
    } catch (err) {
      toast.error(err.response?.data?.detail ?? 'Lỗi hoàn thành')
    }
  }

  // Kéo-thả: đổi trạng thái thẳng sang cột đích, tự bỏ qua bước chờ (đồng hồ đã thể hiện thời gian chờ)
  const handleMoveCard = (appt, laneKey) => {
    const s = appt.status
    if (laneKey === 'cho_den') {
      if (s !== 'pending') setStatus(appt, 'pending')
    } else if (laneKey === 'da_den') {          // Tư vấn → mở form phân phòng·Sale·BS tư vấn (Lưu/Bỏ qua đều chuyển sang Đang tư vấn)
      openStage(appt, 'tu_van', true)
    } else if (laneKey === 'dieu_tri') {        // Điều trị → mở form phân phòng ĐT·BS ĐT·KTV·Máy
      openStage(appt, 'dieu_tri', true)
    } else if (laneKey === 'hoan_thanh') {      // Hoàn thành
      if (s === 'consulting' || s === 'in_progress') handleCheckoutDirect(appt)
      else toast('Kéo lần lượt qua các bước trước khi hoàn thành')
    } else if (laneKey === 'chua_chot') {       // Kéo vào cột Chưa chốt → hỏi lý do
      openCancel(appt, 'chua_chot')
    } else if (laneKey === 'da_huy') {          // Kéo vào cột Đã huỷ → hỏi lý do
      openCancel(appt, 'huy')
    } else if (laneKey === 'khong_den') {       // Kéo vào cột Không đến → hỏi lý do
      openCancel(appt, 'khong_den')
    }
  }

  const VIEW_TABS = [
    { key: 'danhsach', label: 'Danh sách' },
    { key: 'kanban',   label: 'Bảng' },
    { key: 'lich',     label: 'Lịch' },
  ]

  const timeFilter = <TimeFilter t={t} future todayButton />

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      {/* Waiting badge */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 14, flexShrink: 0 }}>
        {waitingAll > 0 && (
          <span style={{ fontSize: 11, background: '#ede9fe', color: '#6d28d9', padding: '2px 8px', borderRadius: 99, fontWeight: 700 }}>
            ⏳ {waitingAll} KH đang chờ phân phòng
          </span>
        )}
      </div>

      {/* KPI tiles — 6 ô */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 10, marginBottom: 14, flexShrink: 0 }}>
        <StatCard label={isToday ? 'Lịch hôm nay' : 'Lịch hẹn'} value={booked}     accent={ACCENT} />
        <StatCard label="Đã đến"             value={daDen}     accent="#1e40af" />
        <StatCard label="Đang điều trị"      value={dangDT}    accent="#15803d" />
        <StatCard label="Hoàn thành"         value={hoanThanh} accent="#0f766e" />
        <StatCard label="Đang trễ"           value={dangTre}   accent="#dc2626" />
        {canSeeRevenue && <StatCard label="Đã thu hôm nay" value={daThu} accent="#6d28d9" />}
      </div>

      {/* View toggle */}
      <div style={{ display: 'flex', gap: 4, marginBottom: 12, flexShrink: 0, alignItems: 'center' }}>
        {VIEW_TABS.map(tab => (
          <button
            key={tab.key}
            onClick={() => setView(tab.key)}
            style={{
              padding: '5px 14px',
              border: `1px solid ${view === tab.key ? '#6d28d9' : '#dde3ef'}`,
              borderRadius: 7,
              background: view === tab.key ? '#6d28d9' : '#fff',
              color: view === tab.key ? '#fff' : '#64748b',
              fontSize: 12,
              fontWeight: view === tab.key ? 700 : 400,
              cursor: 'pointer',
              fontFamily: 'inherit',
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {view !== 'lich' && total > appts.length && multiDay && (
        <div className="tf-out" style={{ marginBottom: 10 }}>Khoảng này có {total.toLocaleString('vi-VN')} lịch, đang hiện {appts.length.toLocaleString('vi-VN')} lịch muộn nhất. Chọn khoảng ngắn hơn để xem đủ.</div>
      )}

      {/* View content */}
      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
        {view === 'danhsach' && (
          <AppointmentTableView
            appointments={appts}
            saleUsers={saleUsers}
            loading={loading}
            onCheckin={handleCheckin}
            onEnqueue={openEnqueue}
            onAssignRoom={openAssign}
            onCheckout={openCheckout}
            onAssignSale={handleAssignSale}
            onRowClick={(appt) => { const cid = appt.customer ?? appt.customer_detail?.id; if (cid) navigate('/customers/' + cid + '?from=letan') }}
            onReload={loadAll}
            timeFilter={timeFilter}
            multiDay={multiDay}
            rooms={rooms}
            bsList={bsList}
            ktvList={ktvList}
            onUpdateField={handleUpdateField}
            onOpenDayNote={() => setShowDayNote(true)}
            hasNote={hasNote}
            onOpenCancel={openCancel}
          />
        )}
        {view === 'kanban' && (
          <KanbanView
            appointments={appts}
            rooms={rooms}
            bsList={bsList}
            ktvList={ktvList}
            saleUsers={saleUsers}
            onOpenDayNote={() => setShowDayNote(true)}
            hasNote={hasNote}
            loading={loading}
            onMoveCard={handleMoveCard}
            onAction={handleAction}
            timeFilter={timeFilter}
            multiDay={multiDay}
            onReload={loadAll}
            boardCols={boardPrefs.cols}
            onToggleCol={updateBoardCols}
            refreshSec={boardPrefs.refresh_sec}
            onChangeRefresh={updateRefreshSec}
            onCardClick={(appt) => { const cid = appt.customer ?? appt.customer_detail?.id; if (cid) navigate('/customers/' + cid + '?from=letan') }}
          />
        )}
        {view === 'lich' && (
          <CalendarView
            viewDate={viewDate}
            onDateChange={setViewDate}
            onOpenAppt={(appt) => { const cid = appt.customer ?? appt.customer_detail?.id; if (cid) navigate('/customers/' + cid + '?from=letan') }}
            onCreateAt={onWalkIn}
          />
        )}
      </div>

      {/* Modals */}
      {modal === 'enqueue' && modalAppt && (
        <EnqueueModal appt={modalAppt} onClose={closeModal} onDone={patchAppt} />
      )}
      {modal === 'assign' && modalAppt && (
        <AssignRoomModal appt={modalAppt} onClose={closeModal} onDone={patchAppt} />
      )}
      {modal === 'checkout' && modalAppt && (
        <CheckOutModal appt={modalAppt} onClose={closeModal} onDone={patchAppt} />
      )}
      {modal === 'edit' && modalAppt && (
        <EditApptModal appt={modalAppt} onClose={closeModal} onDone={patchAppt} />
      )}
      {modal === 'cancel' && modalAppt && (
        <CancelApptModal appt={modalAppt} reason={cancelReason} onClose={closeModal}
          onConfirm={(note, reasonId) => handleCancel(modalAppt, cancelReason, note, reasonId)} />
      )}
      {modal === 'datlich' && modalAppt && (
        <DatLichModal appt={modalAppt} onClose={closeModal} onDone={() => { closeModal(); loadAppts() }} />
      )}
      {showDayNote && (
        <DayNoteModal date={viewDate} onClose={() => setShowDayNote(false)} onSaved={reloadDayNote} />
      )}
      {stageModal && (
        <StageAssignModal
          appt={stageModal.appt}
          stage={stageModal.stage}
          fromDrag={stageModal.fromDrag}
          rooms={rooms}
          bsList={bsList}
          ktvList={ktvList}
          saleUsers={saleUsers}
          onClose={closeStage}
          onSubmit={(fields, extras) => handleAssignStage(
            stageModal.appt, fields, extras,
            stageModal.fromDrag ? (stageModal.stage === 'tu_van' ? 'consulting' : 'in_progress') : null,
          )}
          onSkip={() => {
            const to = stageModal.stage === 'tu_van' ? 'consulting' : 'in_progress'
            if (stageModal.appt.status !== to) setStatus(stageModal.appt, to)
            closeStage()
          }}
        />
      )}
    </div>
  )
}
