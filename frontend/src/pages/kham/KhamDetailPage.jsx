import { useState, useEffect, useCallback } from 'react'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getKham, khamCheckin, khamEnqueue, khamToTreat, khamCheckout, khamSetStatus } from '../../api/kham'
import { getCustomerNotes, createCustomerNote, deleteCustomerNote } from '../../api/customerDetail'
import IntakeQRCard from '../../components/customer/IntakeQRCard'
import BieuMauTT51Tab from '../customer-detail/tabs/BieuMauTT51Tab'
import useAuthStore from '../../store/authStore'
import { useCan } from '../../store/configStore'

const ACCENT = '#6d28d9'

const STATUS_CFG = {
  pending:         { label: 'Chờ đến',     bg: '#fef9c3', color: '#854d0e' },
  confirmed:       { label: 'Đã đến',      bg: '#dbeafe', color: '#1e40af' },
  waiting_consult: { label: 'Chờ TV',      bg: '#ede9fe', color: '#6d28d9' },
  waiting_treat:   { label: 'Chờ ĐT',      bg: '#fce7f3', color: '#9d174d' },
  consulting:      { label: 'Đang TV',     bg: '#fef3c7', color: '#92400e' },
  in_progress:     { label: 'Đang ĐT',     bg: '#dcfce7', color: '#166534' },
  done:            { label: 'Hoàn thành',  bg: '#ccfbf1', color: '#0f766e' },
  cancelled:       { label: 'Huỷ',         bg: '#fee2e2', color: '#dc2626' },
}

const TABS = [
  { key: 'tongquan',  label: 'Tổng quan' },
  { key: 'sodatri',   label: 'Sơ đồ' },
  { key: 'benhan',    label: 'Bệnh án điện tử' },
  { key: 'donthuoc',  label: 'Đơn thuốc' },
  { key: 'bieumau',   label: 'Biểu mẫu' },
  { key: 'anh',       label: 'Ảnh' },
  { key: 'goiTT',     label: 'Gói & thanh toán' },
]

function fmtApptTime(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('vi', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })
}

function fmtDateTime(s) {
  if (!s) return '—'
  return new Date(s).toLocaleString('vi', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function StatusBadge({ status, status_display }) {
  const cfg = STATUS_CFG[status]
  if (cfg) return <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 10px', borderRadius: 99, background: cfg.bg, color: cfg.color }}>{cfg.label}</span>
  return <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 10px', borderRadius: 99, background: '#f1f5f9', color: '#475569' }}>{status_display || status}</span>
}

const PUSH_PERM = { pending: 'appointments.reception', confirmed: 'appointments.reception', consulting: 'appointments.to_treatment', in_progress: 'appointments.checkout' }
function PushStatusBtn({ appt, onPush }) {
  const can = useCan()
  const { status } = appt
  if (!can(PUSH_PERM[status] || 'appointments.update')) return null
  if (status === 'pending')
    return <button onClick={() => onPush(khamCheckin)} style={btnStyle('#1e40af')}>Khách đã đến</button>
  if (status === 'confirmed')
    return <button onClick={() => onPush(id => khamEnqueue(id, appt.visit_type || 'tu_van'))} style={btnStyle('#6d28d9')}>Vào hàng chờ</button>
  if (status === 'waiting_consult')
    return <button onClick={() => onPush(id => khamSetStatus(id, 'consulting'))} style={btnStyle('#6d28d9')}>Bắt đầu tư vấn</button>
  if (status === 'consulting')
    return <button onClick={() => onPush(khamToTreat)} style={btnStyle('#15803d')}>Chuyển sang điều trị</button>
  if (status === 'waiting_treat')
    return <button onClick={() => onPush(id => khamSetStatus(id, 'in_progress'))} style={btnStyle('#15803d')}>Bắt đầu điều trị</button>
  if (status === 'in_progress')
    return <button onClick={() => onPush(khamCheckout)} style={btnStyle('#0f766e')}>Khách về</button>
  return null
}

function btnStyle(bg) {
  return { padding: '7px 16px', borderRadius: 7, border: 'none', background: bg, color: '#fff', fontSize: 12, fontWeight: 700, cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }
}

function NoteAvatar({ name }) {
  const initial = (name || '?')[0].toUpperCase()
  return <div style={{ width: 30, height: 30, borderRadius: '50%', background: ACCENT, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 12, flexShrink: 0 }}>{initial}</div>
}

function NoteBox({ custId, apptId, channel, title, hint, readOnly }) {
  const currentUser = useAuthStore(s => s.user)
  const can = useCan()
  const [notes, setNotes] = useState([])
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)

  const load = useCallback(() => {
    getCustomerNotes(custId, channel)
      .then(r => setNotes(r.data?.results ?? r.data ?? []))
      .catch(() => {})
  }, [custId, channel])

  useEffect(() => { load() }, [load])

  const send = async () => {
    if (!text.trim() || sending) return
    setSending(true)
    try {
      await createCustomerNote({ customer: custId, channel, content: text.trim(), appointment: Number(apptId) })
      setText('')
      load()
      toast.success('Đã ghi')
    } catch { toast.error('Lỗi ghi chú') } finally { setSending(false) }
  }

  const canDelete = (n) => n.author === currentUser?.id || can('notes.manage')

  return (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden', marginBottom: 12 }}>
      <div style={{ padding: '10px 12px', borderBottom: '1px solid #f1f5f9', background: '#fafafa' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 6, marginBottom: 8 }}>
          <span style={{ fontSize: 12.5, fontWeight: 700, color: '#0f2044' }}>{title}</span>
          <span style={{ fontSize: 10.5, color: '#94a3b8' }}>{hint}</span>
        </div>
        {!readOnly && <><textarea
          value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) send() }}
          placeholder="Ghi… (Ctrl+Enter gửi)"
          rows={2}
          style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', border: '1px solid #dde3ef', borderRadius: 7, padding: '8px 10px', fontSize: 12.5, fontFamily: 'inherit', outline: 'none', background: '#fff' }}
        />
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 6 }}>
          <button onClick={send} disabled={!text.trim() || sending}
            style={{ padding: '5px 16px', borderRadius: 7, border: 'none', background: !text.trim() || sending ? '#d1d5db' : ACCENT, color: '#fff', fontSize: 12, fontWeight: 700, cursor: 'pointer', fontFamily: 'inherit' }}>
            {sending ? 'Đang gửi…' : 'Ghi'}
          </button>
        </div></>}
      </div>
      <div style={{ padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 10 }}>
        {notes.length === 0 ? (
          <p style={{ fontSize: 12, color: '#94a3b8', textAlign: 'center', padding: '12px 0', margin: 0 }}>Chưa có ghi chú</p>
        ) : notes.map(note => (
          <div key={note.id} style={{ display: 'flex', gap: 9, alignItems: 'flex-start' }}>
            <NoteAvatar name={note.author_name} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 4 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ fontSize: 12, fontWeight: 700 }}>{note.author_name}</span>
                  {note.appointment === Number(apptId) && (
                    <span style={{ fontSize: 9.5, fontWeight: 700, background: '#ede9fe', color: '#6d28d9', padding: '1px 6px', borderRadius: 99 }}>● buổi này</span>
                  )}
                  {note.appointment && note.appointment !== Number(apptId) && note.appointment_label && (
                    <span style={{ fontSize: 9.5, fontWeight: 600, background: '#f1f5f9', color: '#64748b', padding: '1px 6px', borderRadius: 99 }}>{note.appointment_label}</span>
                  )}
                </div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                  <span style={{ fontSize: 10, color: '#9ca3af' }}>{fmtDateTime(note.created_at)}</span>
                  {canDelete(note) && (
                    <button onClick={() => deleteCustomerNote(note.id).then(load)}
                      style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af', fontSize: 12, padding: 0 }}>✕</button>
                  )}
                </div>
              </div>
              <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#374151', whiteSpace: 'pre-wrap', background: '#f8fafc', borderRadius: 6, padding: '7px 10px', borderLeft: `3px solid ${ACCENT}` }}>{note.content}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function TongQuanTab({ appt, readOnly }) {
  const id = String(appt.id)
  const custId = appt.customer
  const staff = appt.bs_dieu_tri_name || appt.doctor_name || appt.ktv_name || '—'
  const services = appt.service_names || []
  const courses  = appt.treatment_course_names || []

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '300px 1fr 300px', gap: 16, alignItems: 'flex-start' }}>
      {/* CỘT TRÁI — 3 ô ghi chú */}
      <div>
        <NoteBox custId={custId} apptId={id} channel="dieu_tri" title="🩺 Ghi chú bác sĩ" hint="→ kênh Điều trị · cả ekip xem" readOnly={readOnly} />
        <NoteBox custId={custId} apptId={id} channel="cham_soc" title="💬 Ghi chú tư vấn" hint="→ kênh Chăm sóc" readOnly={readOnly} />
        <NoteBox custId={custId} apptId={id} channel="noi_bo"   title="🗨 Bình luận"       hint="→ kênh Nội bộ" readOnly={readOnly} />
      </div>

      {/* CỘT GIỮA — Buổi khám này */}
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '12px 14px' }}>
        <p style={{ fontWeight: 700, fontSize: 13, color: '#0f2044', margin: '0 0 10px' }}>Buổi khám này</p>
        <div style={{ fontSize: 12, color: '#374151', marginBottom: 10 }}>
          <div style={{ marginBottom: 4 }}><span style={{ color: '#64748b' }}>Giờ hẹn: </span><b>{fmtDateTime(appt.scheduled_at)}</b></div>
          <div style={{ marginBottom: 4 }}><span style={{ color: '#64748b' }}>Mã: </span><b>LH-{id}</b></div>
          {(appt.treatment_room_name || appt.room_name) && (
            <div style={{ marginBottom: 4 }}><span style={{ color: '#64748b' }}>Phòng: </span>{appt.treatment_room_name || appt.room_name}</div>
          )}
          <div style={{ marginBottom: 8 }}><span style={{ color: '#64748b' }}>Phụ trách: </span>{staff}</div>
        </div>

        <p style={{ fontSize: 11, fontWeight: 600, color: '#64748b', margin: '0 0 6px' }}>DỊCH VỤ TRONG BUỔI</p>
        {services.length === 0 ? (
          <p style={{ fontSize: 12, color: '#94a3b8', margin: '0 0 12px' }}>Chưa gắn dịch vụ</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5, marginBottom: 12 }}>
            {services.map((svc, i) => (
              <div key={i} style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '6px 10px', background: '#f8fafc', borderRadius: 7, border: '1px solid #dde3ef', fontSize: 12 }}>
                <span style={{ color: '#94a3b8', fontSize: 10, fontWeight: 700, minWidth: 16 }}>{i + 1}</span>
                <span style={{ color: '#0f2044', fontWeight: 600 }}>{svc}</span>
              </div>
            ))}
          </div>
        )}

        <p style={{ fontSize: 11, color: '#94a3b8', margin: 0, lineHeight: 1.6 }}>
          Lịch sử các buổi trước &amp; gói — hiện đầy đủ ở Đợt E sau (tạm xem ở hồ sơ 360 › Lịch hẹn).
        </p>
      </div>

      {/* CỘT PHẢI — Dịch vụ */}
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '12px 14px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
          <p style={{ fontWeight: 700, fontSize: 13, color: '#0f2044', margin: 0 }}>Dịch vụ</p>
          <span style={{ fontSize: 11, background: '#ede9fe', color: '#6d28d9', padding: '1px 8px', borderRadius: 99, fontWeight: 700 }}>{services.length} mục</span>
        </div>

        {services.length === 0 ? (
          <p style={{ fontSize: 12, color: '#94a3b8', margin: '0 0 12px' }}>Chưa gắn dịch vụ</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12 }}>
            {services.map((svc, i) => (
              <div key={i} style={{ padding: '8px 10px', background: '#f8fafc', borderRadius: 8, border: '1px solid #dde3ef' }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: '#0f2044' }}>{svc}</div>
                {appt.visit_type_display && (
                  <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>{appt.visit_type_display}</div>
                )}
              </div>
            ))}
          </div>
        )}

        <p style={{ fontSize: 11, color: '#64748b', margin: '0 0 4px', fontWeight: 600 }}>GÓI ĐANG THEO</p>
        <p style={{ fontSize: 12, color: '#374151', margin: 0 }}>
          {courses.length > 0 ? courses.join(', ') : 'Không có gói'}
        </p>
      </div>
    </div>
  )
}

export default function KhamDetailPage() {
  const { id } = useParams()
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const activeTab = sp.get('tab') || 'tongquan'

  const [appt, setAppt]       = useState(null)
  const [loading, setLoading] = useState(true)
  const [err, setErr]         = useState(false)
  const [showQR, setShowQR]   = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    setErr(false)
    getKham(id)
      .then(r => setAppt(r.data))
      .catch(() => setErr(true))
      .finally(() => setLoading(false))
  }, [id])

  useEffect(() => { load() }, [load])

  const pushStatus = async (fn) => {
    try {
      await fn(id)
      toast.success('Đã cập nhật')
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail ?? 'Không đổi được trạng thái')
    }
  }

  if (loading) return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#64748b', fontSize: 14 }}>
      Đang tải lượt khám…
    </div>
  )

  if (err || !appt) return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24 }}>
      <div style={{ background: '#fff', borderRadius: 12, padding: 28, maxWidth: 360, width: '100%', textAlign: 'center', border: '1px solid #dde3ef' }}>
        <div style={{ fontSize: 32, marginBottom: 10 }}>⚠️</div>
        <p style={{ fontWeight: 700, fontSize: 15, margin: '0 0 8px', color: '#0f2044' }}>Không tải được lượt khám</p>
        <button onClick={() => nav(-1)} style={{ padding: '8px 20px', borderRadius: 7, border: 'none', background: ACCENT, color: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit', marginTop: 8 }}>Quay lại</button>
      </div>
    </div>
  )

  const staff = appt.bs_dieu_tri_name || appt.doctor_name || appt.ktv_name
  const readOnly = !appt.can_edit      // máy chủ trả: buổi ngoài phạm vi của mình thì chỉ xem

  return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', fontFamily: 'inherit' }}>
      <div style={{ maxWidth: 1200, margin: '0 auto', padding: '12px 14px' }}>

        {/* HEADER */}
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '12px 16px', marginBottom: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <button onClick={() => nav(-1)} style={{ border: '1px solid #dde3ef', background: '#fff', borderRadius: 7, padding: '5px 10px', cursor: 'pointer', fontSize: 12, color: '#374151', fontFamily: 'inherit' }}>‹ Quay lại</button>
            <span style={{ fontSize: 10, fontWeight: 600, color: '#94a3b8', letterSpacing: 1 }}>LỊCH HẸN</span>
            <span style={{ fontSize: 13, fontWeight: 800, color: '#0f2044' }}>LH-{id}</span>
            <StatusBadge status={appt.status} status_display={appt.status_display} />
            <button onClick={() => nav('/customers/' + appt.customer)}
              style={{ fontSize: 14, fontWeight: 700, color: ACCENT, border: 'none', background: 'none', cursor: 'pointer', padding: 0, fontFamily: 'inherit' }}>
              {appt.customer_name}
            </button>
            {appt.customer_phone && (
              <span style={{ fontSize: 12, color: '#64748b' }}>📞 {appt.customer_phone}</span>
            )}
            <span style={{ fontSize: 12, background: '#fef9c3', color: '#854d0e', padding: '2px 8px', borderRadius: 7, fontWeight: 600 }}>
              {fmtApptTime(appt.scheduled_at)}
            </span>
            {(appt.service_names?.length > 0) && (
              <span style={{ fontSize: 12, color: '#64748b' }}>Dịch vụ: {appt.service_names.join(', ')}</span>
            )}
            <div style={{ marginLeft: 'auto', display: 'flex', gap: 8, alignItems: 'center' }}>
              {readOnly && <span style={{ fontSize: 11.5, fontWeight: 700, background: '#f1f5f9', color: '#475569', padding: '4px 10px', borderRadius: 99, whiteSpace: 'nowrap' }}>👁 Buổi của người khác, chỉ xem</span>}
              {!readOnly && <button onClick={() => setShowQR(true)} style={{ border: '1px solid #dde3ef', background: '#fff', borderRadius: 7, padding: '6px 11px', cursor: 'pointer', fontSize: 12, color: '#374151', fontFamily: 'inherit', whiteSpace: 'nowrap' }}>▣ QR tự khai</button>}
              {!readOnly && <PushStatusBtn appt={appt} onPush={pushStatus} />}
            </div>
          </div>

          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginTop: 10, paddingTop: 10, borderTop: '1px solid #f1f5f9', fontSize: 12, color: '#64748b' }}>
            {staff && <span><b>Nhân viên:</b> {staff}</span>}
            <span><b>Loại:</b> {appt.visit_type_display || '—'}</span>
            <span><b>Phòng:</b> {appt.treatment_room_name || appt.room_name || '—'}</span>
          </div>
        </div>

        {/* TAB BAR */}
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '0 12px', marginBottom: 14, overflowX: 'auto', display: 'flex', gap: 0 }}>
          {TABS.map(tab => {
            const active = activeTab === tab.key
            return (
              <button key={tab.key} onClick={() => setSp({ tab: tab.key })}
                style={{ padding: '12px 14px', border: 'none', background: 'none', cursor: 'pointer', fontFamily: 'inherit', fontSize: 12.5, fontWeight: active ? 700 : 400, color: active ? ACCENT : '#64748b', borderBottom: active ? `2px solid ${ACCENT}` : '2px solid transparent', whiteSpace: 'nowrap', display: 'flex', alignItems: 'center', gap: 5 }}>
                {tab.label}
                {tab.key !== 'tongquan' && tab.key !== 'bieumau' && (
                  <span style={{ fontSize: 9, background: '#fef3c7', color: '#92400e', padding: '1px 5px', borderRadius: 99, fontWeight: 700 }}>chờ</span>
                )}
              </button>
            )
          })}
        </div>

        {/* TAB CONTENT */}
        {activeTab === 'tongquan' ? (
          <TongQuanTab appt={appt} readOnly={readOnly} />
        ) : activeTab === 'bieumau' ? (
          <BieuMauTT51Tab
            customer={{ id: appt.customer, full_name: appt.customer_name, phone: appt.customer_phone }}
            appointmentId={id}
            viewOnly={readOnly}
          />
        ) : (
          <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '40px 24px', textAlign: 'center', color: '#64748b' }}>
            <div style={{ fontSize: 28, marginBottom: 10 }}>⏳</div>
            <p style={{ fontSize: 14, fontWeight: 600, margin: '0 0 6px', color: '#0f2044' }}>
              {TABS.find(t => t.key === activeTab)?.label}
            </p>
            <p style={{ fontSize: 13, margin: 0, color: '#94a3b8' }}>Thuộc Đợt E tiếp theo, sắp làm.</p>
          </div>
        )}

        {showQR && <IntakeQRCard customerId={appt.customer} asModal onClose={() => setShowQR(false)} />}
      </div>
    </div>
  )
}
