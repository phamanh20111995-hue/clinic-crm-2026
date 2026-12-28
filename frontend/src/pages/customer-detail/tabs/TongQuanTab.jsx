import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getCustomerCourses } from '../../../api/customerDetail'
import { useCatalog } from '../../../store/configStore'
import IntakeQRCard from '../../../components/customer/IntakeQRCard'

const ACCENT = '#6d28d9'  // violet — đồng bộ design system

function InfoRow({ label, value }) {
  return (
    <div style={{ display: 'flex', gap: 8, padding: '7px 0', borderBottom: '1px solid #f1f5f9', alignItems: 'flex-start' }}>
      <span style={{ fontSize: 12, color: '#6b7280', minWidth: 128, flexShrink: 0 }}>{label}</span>
      <span style={{ fontSize: 12.5, color: value ? '#111827' : '#94a3b8', fontWeight: value ? 500 : 400 }}>{value || '—'}</span>
    </div>
  )
}

// Badge trạng thái LỊCH HẸN cho timeline
const APPT_BADGE = {
  pending:         { label: 'Chưa đến',  bg: '#fef9c3', c: '#854d0e' },
  confirmed:       { label: 'Đã đến',    bg: '#dbeafe', c: '#1e40af' },
  waiting_consult: { label: 'Chờ TV',    bg: '#ede9fe', c: '#6d28d9' },
  waiting_treat:   { label: 'Chờ ĐT',    bg: '#fce7f3', c: '#9d174d' },
  consulting:      { label: 'Đang TV',   bg: '#fef3c7', c: '#92400e' },
  in_progress:     { label: 'Đang ĐT',   bg: '#dcfce7', c: '#166534' },
  done:            { label: 'Đã về',     bg: '#ccfbf1', c: '#0f766e' },
  chua_chot:       { label: 'Chưa chốt', bg: '#ffedd5', c: '#9a3412' },
  cancelled:       { label: 'Đã huỷ',    bg: '#fee2e2', c: '#dc2626' },
}
function apptBadge(a) {
  if (a.status === 'cancelled' && a.cancel_reason === 'khong_den') return { label: 'Không đến', bg: '#fee2e2', c: '#dc2626' }
  return APPT_BADGE[a.status] ?? { label: a.status_display ?? a.status, bg: '#f1f5f9', c: '#64748b' }
}

const APPT_FILTERS = [
  { key: 'all',    label: 'Tất cả' },
  { key: 'upcoming', label: 'Sắp tới' },
  { key: 'past',   label: 'Đã qua' },
  { key: 'cancel', label: 'Không đến · huỷ' },
]

function fmtDate(s) {
  if (!s) return '—'
  return new Date(s).toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
}
function dmHM(s) {
  if (!s) return { d: '—', t: '' }
  const dt = new Date(s)
  return {
    d: dt.toLocaleDateString('vi', { day: '2-digit', month: '2-digit' }),
    t: dt.toLocaleTimeString('vi', { hour: '2-digit', minute: '2-digit' }),
  }
}

function SectionCard({ title, right, children, pad = true }) {
  return (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
      <div style={{ padding: '10px 16px', borderBottom: '1px solid #f1f5f9', background: '#f8fafc', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <span style={{ fontSize: 12.5, fontWeight: 700, color: '#334155' }}>{title}</span>
        {right}
      </div>
      <div style={{ padding: pad ? '4px 16px' : 0 }}>{children}</div>
    </div>
  )
}

export default function TongQuanTab({ customer, contracts, appointments = [] }) {
  const navigate = useNavigate()
  const status = useCatalog('lead_status').find(s => s.code === customer.status)
  const st = { bg: `${status?.color ?? '#475569'}1f`, color: status?.color ?? '#374151', label: status?.name ?? customer.status_display ?? customer.status }

  const initial = (customer.full_name || '?')[0].toUpperCase()
  const genderLabel = customer.gender === 'M' ? 'Nam' : customer.gender === 'F' ? 'Nữ' : 'Không xác định'
  const diaChi = [customer.so_nha, customer.duong, customer.phuong_xa, customer.province].filter(Boolean).join(', ') || customer.address

  // ── Gói & buổi còn lại ──
  const [courses, setCourses] = useState([])
  useEffect(() => {
    if (!customer?.id) return
    getCustomerCourses(customer.id)
      .then(res => setCourses(res.data?.results ?? res.data ?? []))
      .catch(() => {})
  }, [customer?.id])

  // ── Lịch hẹn: filter + no-show% ──
  const [apptFilter, setApptFilter] = useState('all')
  const today = new Date(); today.setHours(0, 0, 0, 0)
  const arrived = appointments.filter(a => !['pending', 'cancelled'].includes(a.status)).length
  const noShow = appointments.filter(a => a.status === 'cancelled' && a.cancel_reason === 'khong_den').length
  const noShowPct = (arrived + noShow) > 0 ? Math.round((noShow / (arrived + noShow)) * 100) : 0
  const doneCount = appointments.filter(a => a.status === 'done').length
  const cnt = {
    all: appointments.length,
    upcoming: appointments.filter(a => a.status !== 'cancelled' && a.scheduled_at && new Date(a.scheduled_at) >= today).length,
    past: appointments.filter(a => a.status !== 'cancelled' && a.scheduled_at && new Date(a.scheduled_at) < today).length,
    cancel: appointments.filter(a => a.status === 'cancelled').length,
  }
  const visibleAppts = [...appointments]
    .filter(a => {
      const d = a.scheduled_at ? new Date(a.scheduled_at) : null
      if (apptFilter === 'upcoming') return a.status !== 'cancelled' && d && d >= today
      if (apptFilter === 'past')     return a.status !== 'cancelled' && d && d < today
      if (apptFilter === 'cancel')   return a.status === 'cancelled'
      return true
    })
    .sort((a, b) => new Date(b.scheduled_at ?? b.created_at ?? 0) - new Date(a.scheduled_at ?? a.created_at ?? 0))

  return (
    <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', alignItems: 'flex-start' }}>
      {/* ===== CỘT TRÁI: KH + Lịch hẹn & ghi chú ===== */}
      <div style={{ flex: '1.3 1 360px', display: 'flex', flexDirection: 'column', gap: 14, minWidth: 320 }}>
        {/* Lịch hẹn & ghi chú — timeline */}
        <SectionCard
          title="Lịch hẹn & ghi chú"
          right={
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <select value={apptFilter} onChange={e => setApptFilter(e.target.value)}
                style={{ border: '1px solid #dde3ef', borderRadius: 7, padding: '5px 8px', fontSize: 11.5, fontFamily: 'inherit', color: '#374151', background: '#fff', cursor: 'pointer' }}>
                <option value="all">Trạng thái: Tất cả {cnt.all}</option>
                <option value="upcoming">Sắp tới {cnt.upcoming}</option>
                <option value="past">Đã qua {cnt.past}</option>
                <option value="cancel">Không đến · huỷ {cnt.cancel}</option>
              </select>
              <span title="Chưa đến: đã đặt, chưa tới. Đã đến / Đã về: đã tới / xong. Đang TV / Đang ĐT: đang tư vấn / điều trị. Không đến · huỷ: khách không đến hoặc lịch bị huỷ."
                style={{ fontSize: 11, color: '#94a3b8', cursor: 'help', whiteSpace: 'nowrap' }}>Giải thích các trạng thái ⓘ</span>
              <button onClick={() => toast('Sơ đồ vùng điều trị — thuộc Đợt E (hồ sơ khám), sắp làm.', { icon: '🗺️' })}
                style={{ display: 'flex', alignItems: 'center', gap: 5, border: '1px solid #dde3ef', background: '#fff', borderRadius: 7, padding: '5px 10px', fontSize: 11.5, fontWeight: 600, color: '#64748b', cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }}>
                🗺️ Sơ đồ · 0
              </button>
            </div>
          }
        >
          <div style={{ paddingBottom: 8 }}>
            {visibleAppts.length === 0 ? (
              <div style={{ textAlign: 'center', color: '#cbd5e1', fontSize: 12.5, padding: '22px 0' }}>Không có lịch hẹn</div>
            ) : visibleAppts.map(a => {
              const bd = apptBadge(a)
              const { d, t } = dmHM(a.scheduled_at)
              const nguoi = [a.doctor_name && `BS ${a.doctor_name}`, a.ktv_name && `KTV ${a.ktv_name}`].filter(Boolean).join(' · ')
              return (
                <div key={a.id} style={{ display: 'flex', gap: 12, padding: '10px 2px', borderBottom: '1px solid #f1f5f9' }}>
                  <div style={{ width: 46, flexShrink: 0, textAlign: 'right' }}>
                    <div style={{ fontSize: 12.5, fontWeight: 700, color: '#0f2044' }}>{d}</div>
                    <div style={{ fontSize: 11, color: '#94a3b8' }}>{t}</div>
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#0f2044' }}>{a.service_name || a.visit_type_display || 'Lịch hẹn'}</span>
                      <span style={{ fontSize: 10, fontWeight: 700, borderRadius: 99, padding: '1px 8px', background: bd.bg, color: bd.c }}>{bd.label}</span>
                    </div>
                    {nguoi && <div style={{ fontSize: 11.5, color: '#475569', marginTop: 2 }}>👤 {nguoi}</div>}
                    {a.notes && <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 2 }}>📝 {a.notes}</div>}
                  </div>
                  <button onClick={() => navigate('/kham/' + a.id)}
                    style={{ flexShrink: 0, alignSelf: 'center', display: 'flex', alignItems: 'center', gap: 4, border: '1px solid #dde3ef', background: '#fff', borderRadius: 7, padding: '4px 10px', fontSize: 11.5, fontWeight: 600, color: ACCENT, cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }}>
                    👁️ Xem
                  </button>
                </div>
              )
            })}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 2px 2px', borderTop: '1px solid #f1f5f9', fontSize: 11, color: '#64748b' }}>
            <span>{visibleAppts.length}/{appointments.length} lịch hẹn</span>
            <span>Hoàn tất <b style={{ color: '#15803d' }}>{doneCount}</b> · Không đến <b style={{ color: noShow > 0 ? '#dc2626' : '#64748b' }}>{noShow}</b></span>
          </div>
        </SectionCard>

        {/* Gói & buổi còn lại */}
        <SectionCard
          title="Gói & buổi còn lại"
          right={<span style={{ fontSize: 11, color: '#94a3b8', fontWeight: 600 }}>{customer.buoi_con_lai ?? 0} buổi · {courses.length} gói</span>}
        >
          {courses.length === 0 ? (
            <div style={{ textAlign: 'center', color: '#cbd5e1', fontSize: 12.5, padding: '18px 0' }}>Chưa có gói liệu trình</div>
          ) : courses.map(c => {
            const done = Number(c.so_buoi_da_dung ?? 0), total = Number(c.so_buoi ?? 0)
            const pct = total > 0 ? Math.round((done / total) * 100) : 0
            const het = total > 0 && done >= total
            return (
              <div key={c.id} style={{ padding: '9px 0', borderBottom: '1px solid #f1f5f9' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, fontWeight: 600 }}>
                  <span style={{ color: '#0f2044' }}>{c.service_name}</span>
                  <span style={{ color: het ? '#dc2626' : '#64748b' }}>{het ? 'Hết buổi' : `${done}/${total}`}</span>
                </div>
                <div style={{ height: 6, borderRadius: 99, background: '#eef2f6', marginTop: 6, overflow: 'hidden' }}>
                  <div style={{ height: '100%', width: `${pct}%`, borderRadius: 99, background: het ? '#cbd5e1' : ACCENT }} />
                </div>
              </div>
            )
          })}
        </SectionCard>

        {/* Phiếu tự khai (QR) — cột chính dưới Gói & buổi (giống Qub-X) */}
        <IntakeQRCard customerId={customer.id} />
      </div>

      {/* ===== CỘT PHẢI: Liên hệ / Gói ===== */}
      <div style={{ flex: '1 1 340px', minWidth: 320, display: 'flex', flexDirection: 'column', gap: 14 }}>
        {/* Thông tin liên hệ */}
        <SectionCard title="Thông tin liên hệ">
          <InfoRow label="Điện thoại"   value={customer.phone} />
          <InfoRow label="Email"        value={customer.email} />
          <InfoRow label="Ngày sinh"    value={customer.dob ? fmtDate(customer.dob) : null} />
          <InfoRow label="Giới tính"    value={genderLabel} />
          <InfoRow label="Địa chỉ"      value={diaChi} />
          <InfoRow label="Nguồn"        value={customer.source_display} />
          <InfoRow label="Chương trình" value={customer.program_name} />
          {customer.origin?.name && <InfoRow label="Đến từ" value={customer.origin.name} />}
          {customer.touches?.length > 0 && <InfoRow label="Nhắn lại" value={`${customer.touches.length} lần, gần nhất ${fmtDate(customer.touches[0].at)}${customer.touches[0].program ? `, hỏi ${customer.touches[0].program}` : ''}`} />}
          <InfoRow label="Ghi chú (memo)" value={customer.notes} />
        </SectionCard>

        {/* Thông tin chi tiết */}
        <SectionCard title="Thông tin chi tiết">
          <InfoRow label="Số CCCD/hộ chiếu" value={customer.so_giay_to} />
          <InfoRow label="Quốc tịch"    value={customer.quoc_tich} />
          <InfoRow label="Dân tộc"      value={customer.dan_toc} />
          <InfoRow label="Nghề nghiệp"  value={customer.nghe_nghiep} />
          <InfoRow label="Nơi làm việc" value={customer.noi_lam_viec} />
          <InfoRow label="Dịch vụ quan tâm" value={(customer.services_interest_names?.length) ? customer.services_interest_names.join(', ') : null} />
          <InfoRow label="Sale phụ trách" value={customer.sale_name} />
          <InfoRow label="Tele phụ trách" value={customer.tele_name} />
          <InfoRow label="CSKH phụ trách" value={customer.cskh_name} />
          <InfoRow label="Ads phụ trách"  value={customer.ads_name} />
          <InfoRow label="BS gần nhất"    value={customer.last_bs_name} />
          <InfoRow label="KTV gần nhất"   value={customer.last_ktv_name} />
        </SectionCard>
      </div>
    </div>
  )
}
