import { useRoleLabel } from '../../store/configStore'
import { MonthFilter } from '../../components/common/TimeFilter'
import { useState, useEffect } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  IconUserCircle, IconChartBar, IconFingerprint, IconCalendarTime,
  IconCoin, IconCalendarOff, IconDeviceLaptop, IconId, IconCalendarStats,
} from '@tabler/icons-react'
import useAuthStore, { startSession } from '../../store/authStore'
import { getUserRole } from '../../utils/rolesV2'
import AppLayout from '../../components/layout/AppLayout'
import { getSalaryMonthly } from '../../api/ketoan'
import { getMe, updateMe, changePassword } from '../../api/auth'
import ChiTietCongModal from '../ketoan/modals/ChiTietCongModal'
import toast from 'react-hot-toast'

const EDITABLE = ['phone', 'dob', 'address', 'bank_account', 'bank_name', 'emergency_contact']
const editableFrom = (d) => ({ ...Object.fromEntries(EDITABLE.map(k => [k, d?.[k] || (k === 'dob' ? null : '')])), name: d?.display_name ?? '', password: '' })

const ACCENT = '#6d28d9'
const fmt = n => Number(n ?? 0).toLocaleString('vi-VN')
const now = new Date()

const TABS = [
  { k: 'kpi',        l: 'KPI & Hiệu suất',    icon: IconChartBar },
  { k: 'congcc',     l: 'Ngày công & Chấm công', icon: IconFingerprint },
  { k: 'lichca',     l: 'Lịch / Ca / Bảng tua', icon: IconCalendarTime },
  { k: 'luong',      l: 'Thu nhập & Bảng lương', icon: IconCoin, real: 1 },
  { k: 'nghiphep',   l: 'Nghỉ phép & Đề xuất', icon: IconCalendarOff },
  { k: 'taisan',     l: 'Tài sản được cấp',   icon: IconDeviceLaptop },
  { k: 'hoso',       l: 'Hồ sơ',              icon: IconId, real: 1 },
]

const STATUS = {
  draft:    { bg: '#e0f2fe', c: '#0369a1', l: 'Tạm tính (chưa chốt)' },
  approved: { bg: '#fef9c3', c: '#854d0e', l: 'Đã duyệt - chờ chi' },
  paid:     { bg: '#dcfce7', c: '#15803d', l: 'Đã thanh toán' },
}

function Payslip({ rec, onCong }) {
  if (!rec) return (
    <div style={{ textAlign: 'center', color: '#94a3b8', padding: 48 }}>
      Chưa có phiếu lương tháng này. Bảng lương sẽ hiện khi kế toán/HCNS đã tính.
    </div>
  )
  const p2 = Number(rec.competency || 0) + Number(rec.allowance || 0)
  const p3 = Number(rec.commission || 0) + Number(rec.tua_income || 0) + Number(rec.bonus || 0)
  const st = STATUS[rec.status] || STATUS.draft
  const row = (label, val, opt = {}) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px dashed #eef1f6', fontSize: 13, ...opt.rowStyle }}>
      <span style={{ color: opt.muted ? '#64748b' : '#334155' }}>{label}</span>
      <span style={{ fontWeight: opt.bold ? 700 : 500, color: opt.color || '#0f2044' }}>{opt.minus && Number(val) > 0 ? '−' : ''}{fmt(val)}đ</span>
    </div>
  )
  return (
    <div style={{ maxWidth: 560 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
        <span style={{ fontSize: 15, fontWeight: 800, color: '#0f2044' }}>Phiếu lương tháng {rec.month}/{rec.year}</span>
        <span style={{ background: st.bg, color: st.c, padding: '2px 10px', borderRadius: 99, fontSize: 11, fontWeight: 600 }}>{st.l}</span>
      </div>
      <div style={{ background: '#fff', border: '1px solid #eef1f6', borderRadius: 12, padding: 18 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
          <span style={{ fontSize: 12, color: '#64748b' }}>Công tháng: <b style={{ color: '#0f2044' }}>{rec.actual_days}/{rec.working_days}</b></span>
          <button onClick={onCong} style={{ display: 'inline-flex', alignItems: 'center', gap: 5, border: '1px solid #ddd6fe', background: '#faf5ff', color: '#6d28d9', borderRadius: 7, padding: '5px 11px', fontSize: 12, fontWeight: 600, cursor: 'pointer', fontFamily: 'inherit' }}>
            <IconCalendarStats size={14} /> Chi tiết công
          </button>
        </div>
        {row('P1 · Lương vị trí', rec.base)}
        {row('P2 · Năng lực + phụ cấp', p2)}
        {row('P3 · Hiệu suất (hoa hồng/tua/thưởng)', p3, { color: '#6d28d9' })}
        {row('Khấu trừ kỷ luật (muộn/vắng)', rec.deductions, { minus: true, muted: true, color: rec.deductions > 0 ? '#dc2626' : '#94a3b8' })}
        {row('Bảo hiểm', rec.bh_deduct, { minus: true, muted: true, color: rec.bh_deduct > 0 ? '#dc2626' : '#94a3b8' })}
        {row('Thuế TNCN', rec.tncn_deduct, { minus: true, muted: true, color: rec.tncn_deduct > 0 ? '#dc2626' : '#94a3b8' })}
        {row('Thực nhận (sau BH, thuế)', rec.total, { bold: true })}
        {row('Tạm ứng đã trừ', rec.advance_deduct, { minus: true, muted: true, color: rec.advance_deduct > 0 ? '#dc2626' : '#94a3b8' })}
        <div style={{ display: 'flex', justifyContent: 'space-between', padding: '12px 0 2px', fontSize: 15 }}>
          <span style={{ fontWeight: 700, color: '#0f2044' }}>THỰC LÃNH</span>
          <span style={{ fontWeight: 800, color: '#15803d' }}>{fmt(rec.thuc_lanh ?? rec.total)}đ</span>
        </div>
      </div>
      <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 10 }}>* Phiếu lương chỉ hiển thị cho chính bạn. "Tạm tính" = đang tính, chưa chốt; "Đã thanh toán" = kế toán đã chi.</div>
    </div>
  )
}

function Shell({ label, note }) {
  return (
    <div style={{ background: '#fff', border: '1px solid #eef1f6', borderRadius: 12, padding: 18, maxWidth: 560 }}>
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, padding: '40px 20px', textAlign: 'center' }}>
        <div style={{ fontSize: 30 }}>🧩</div>
        <div style={{ fontSize: 15, fontWeight: 700, color: '#334155' }}>{label}</div>
        <div style={{ fontSize: 12.5, color: '#64748b' }}>{note || 'Đang phát triển — sẽ nối dữ liệu của bạn.'}</div>
        <div style={{ marginTop: 6, fontSize: 11.5, background: '#f1f5f9', color: '#475569', borderRadius: 7, padding: '5px 11px' }}>Sắp có</div>
      </div>
    </div>
  )
}

export default function MeProfilePage() {
  const user = useAuthStore(s => s.user)
  const role = getUserRole(user)
  const roleLabel = useRoleLabel()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const VALID = TABS.map(t => t.k)
  const tab = VALID.includes(searchParams.get('tab')) ? searchParams.get('tab') : 'luong'
  const setTab = (k) => setSearchParams({ tab: k }, { replace: true })
  const [month, setMonth] = useState(now.getMonth() + 1)
  const [year, setYear] = useState(now.getFullYear())
  const [rec, setRec] = useState(null)
  const [congOpen, setCongOpen] = useState(false)
  const [profile, setProfile] = useState(null)
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({})
  const [saving, setSaving] = useState(false)
  const [pwOpen, setPwOpen] = useState(false)
  const [pw, setPw] = useState({ old_password: '', new_password: '', new_password_confirm: '' })
  const [savingPw, setSavingPw] = useState(false)

  useEffect(() => { getMe().then(r => { setProfile(r.data); setForm(editableFrom(r.data)) }).catch(() => {}) }, [])

  const phoneChanged = (form.phone ?? '').replace(/\D/g, '') !== (profile?.phone ?? '').replace(/\D/g, '')
  const saveProfile = () => {
    const { name, password, ...rest } = form
    if (!name.trim()) return toast.error('Nhập họ và tên')
    if (phoneChanged && !password) return toast.error('Nhập mật khẩu của bạn để đổi số điện thoại')
    setSaving(true)
    updateMe({ ...rest, dob: rest.dob || null, ...(name.trim() !== profile?.display_name ? { first_name: name.trim().replace(/\s+/g, ' '), last_name: '' } : {}), ...(phoneChanged ? { password } : {}) }).then(r => { setProfile(r.data); setForm(editableFrom(r.data)); setEditing(false); toast.success('Đã cập nhật hồ sơ') })
      .catch(e => toast.error([e.response?.data?.detail].flat()[0] || 'Không lưu được hồ sơ, kiểm tra lại các ô'))
      .finally(() => setSaving(false))
  }
  const savePw = () => {
    if (!pw.old_password || !pw.new_password) return toast.error('Nhập đủ mật khẩu')
    if (pw.new_password !== pw.new_password_confirm) return toast.error('Mật khẩu mới không khớp')
    setSavingPw(true)
    changePassword(pw).then(r => { startSession(r.data); toast.success('Đã đổi mật khẩu, các máy khác bị thoát ra'); setPwOpen(false); setPw({ old_password: '', new_password: '', new_password_confirm: '' }) })
      .catch(e => { toast.error([e.response?.data?.detail].flat()[0] || 'Không đổi được mật khẩu') })
      .finally(() => setSavingPw(false))
  }

  useEffect(() => {
    getSalaryMonthly({ year, month }).then(r => {
      const d = r.data || {}
      const recs = d.records ?? (Array.isArray(d) ? d : [])
      setRec(recs.find(x => x.user === user?.id) || recs[0] || null)
    }).catch(() => setRec(null))
  }, [year, month, user?.id])

  const myRow = rec || (user ? { user: user.id, user_name: user.display_name, working_days: 0, actual_days: 0, late_minutes_total: 0, absent_days: 0, base: 0, competency: 0, allowance: 0, deductions: 0 } : null)

  const field = (label, val) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '9px 0', borderBottom: '1px solid #f1f5f9', fontSize: 13 }}>
      <span style={{ color: '#64748b' }}>{label}</span><span style={{ fontWeight: 600, color: '#0f2044' }}>{val || '—'}</span>
    </div>
  )
  const efield = (label, key, type = 'text') => (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '9px 0', borderBottom: '1px solid #f1f5f9', fontSize: 13, gap: 12 }}>
      <span style={{ color: '#64748b', whiteSpace: 'nowrap' }}>{label}</span>
      {editing
        ? <input type={type} value={form[key] ?? ''} onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))}
            style={{ border: '1px solid #dde3ef', borderRadius: 7, padding: '7px 10px', fontSize: 13, fontFamily: 'inherit', textAlign: 'right', width: 240, maxWidth: '60%', outline: 'none' }} />
        : <span style={{ fontWeight: 600, color: '#0f2044', textAlign: 'right' }}>{profile?.[key === 'name' ? 'display_name' : key] || '—'}</span>}
    </div>
  )

  return (
    <AppLayout title="Thông tin của tôi" bare>
    <div style={{ flex: 1, minHeight: 0, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Subnav */}
      <div className="subnav-scroll" style={{ height: 40, background: '#fff', borderBottom: '1px solid #dde3ef', display: 'flex', alignItems: 'center', paddingLeft: 8, paddingRight: 8, gap: 2, flexShrink: 0, overflowX: 'auto', overflowY: 'hidden' }}>
        {TABS.map(t => {
          const Icon = t.icon; const active = tab === t.k
          return (
            <button key={t.k} onClick={() => (t.k === 'nghiphep' ? navigate('/lich-lam-viec?tab=don') : setTab(t.k))}
              style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '5px 10px', border: 'none', borderBottom: `2px solid ${active ? ACCENT : 'transparent'}`, background: 'transparent', color: active ? ACCENT : '#64748b', fontWeight: active ? 700 : 400, fontSize: 11, cursor: 'pointer', whiteSpace: 'nowrap', flexShrink: 0, fontFamily: 'inherit', height: 40 }}>
              <Icon size={13} /> {t.l}
            </button>
          )
        })}
      </div>

      {/* Content */}
      <div style={{ flex: 1, minHeight: 0, minWidth: 0, overflowY: 'auto', padding: 20 }}>
        {(tab === 'luong' || tab === 'congcc') && (
          <div style={{ display: 'flex', gap: 8, marginBottom: 16, alignItems: 'center' }}>
            <MonthFilter year={year} month={month} onChange={(y, m) => { setYear(y); setMonth(m) }} />
          </div>
        )}

        {tab === 'luong' && <Payslip rec={rec} onCong={() => myRow && setCongOpen(true)} />}

        {tab === 'congcc' && (
          <div style={{ background: '#fff', border: '1px solid #eef1f6', borderRadius: 12, padding: 18, maxWidth: 560 }}>
            <div style={{ fontSize: 14, fontWeight: 700, color: '#0f2044', marginBottom: 6 }}>Ngày công tháng {month}/{year}</div>
            {rec ? (
              <>
                <div style={{ fontSize: 13, color: '#334155' }}>Công tháng: <b>{rec.actual_days}/{rec.working_days}</b> · Tổng phút muộn: <b>{rec.late_minutes_total || 0}</b> · Vắng: <b>{rec.absent_days || 0}</b></div>
                <button onClick={() => setCongOpen(true)} style={{ marginTop: 12, display: 'inline-flex', alignItems: 'center', gap: 5, border: '1px solid #ddd6fe', background: '#faf5ff', color: '#6d28d9', borderRadius: 7, padding: '7px 13px', fontSize: 12.5, fontWeight: 600, cursor: 'pointer', fontFamily: 'inherit' }}>
                  <IconCalendarStats size={15} /> Xem bảng chấm công theo ngày
                </button>
              </>
            ) : <div style={{ color: '#94a3b8', fontSize: 13 }}>Chưa có dữ liệu công tháng này.</div>}
          </div>
        )}

        {tab === 'hoso' && (
          <div style={{ background: '#fff', border: '1px solid #eef1f6', borderRadius: 12, padding: 18, maxWidth: 600 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14 }}>
              <div style={{ width: 56, height: 56, borderRadius: '50%', background: '#ede9fe', color: '#6d28d9', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 800, fontSize: 20 }}>
                {(profile?.display_name || user?.display_name || '?').trim().split(' ').slice(-2).map(w => w[0]).join('').toUpperCase()}
              </div>
              <div>
                <div style={{ fontSize: 17, fontWeight: 800, color: '#0f2044' }}>{profile?.display_name || user?.display_name || 'Tôi'}</div>
                <div style={{ fontSize: 12.5, color: '#64748b' }}>{roleLabel}</div>
              </div>
              <div style={{ marginLeft: 'auto' }}>
                {!editing
                  ? <button onClick={() => setEditing(true)} style={{ display: 'inline-flex', alignItems: 'center', gap: 5, border: '1px solid #dde3ef', background: '#fff', color: '#334155', borderRadius: 8, padding: '8px 13px', fontSize: 12.5, fontWeight: 700, cursor: 'pointer', fontFamily: 'inherit' }}>✎ Chỉnh sửa</button>
                  : <div style={{ display: 'flex', gap: 6 }}>
                      <button onClick={() => { setEditing(false); setForm(editableFrom(profile)) }} style={{ border: '1px solid #dde3ef', background: '#fff', color: '#64748b', borderRadius: 8, padding: '8px 12px', fontSize: 12.5, fontWeight: 700, cursor: 'pointer', fontFamily: 'inherit' }}>Hủy</button>
                      <button onClick={saveProfile} disabled={saving} style={{ border: 'none', background: '#15803d', color: '#fff', borderRadius: 8, padding: '8px 14px', fontSize: 12.5, fontWeight: 700, cursor: saving ? 'wait' : 'pointer', fontFamily: 'inherit', opacity: saving ? .6 : 1 }}>💾 Lưu</button>
                    </div>}
              </div>
            </div>

            {/* HCNS quản lý — khóa */}
            <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.4px', color: '#64748b', textTransform: 'uppercase', margin: '14px 0 4px', display: 'flex', alignItems: 'center', gap: 7 }}>
              Thông tin do HCNS quản lý <span style={{ fontSize: 10, fontWeight: 600, background: '#f1f5f9', color: '#94a3b8', borderRadius: 99, padding: '1px 7px', textTransform: 'none' }}>🔒 khóa</span>
            </div>
            {field('Vai trò / Chức danh', roleLabel)}
            {field('Email', profile?.email || user?.email)}
            {field('Mã nhân viên', profile?.id || user?.id)}
            {field('Ngày vào làm', profile?.date_joined ? new Date(profile.date_joined).toLocaleDateString('vi-VN') : '—')}

            {/* Cá nhân — tự cập nhật */}
            <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.4px', color: '#64748b', textTransform: 'uppercase', margin: '16px 0 4px', display: 'flex', alignItems: 'center', gap: 7 }}>
              Thông tin cá nhân <span style={{ fontSize: 10, fontWeight: 600, background: '#ede9fe', color: '#6d28d9', borderRadius: 99, padding: '1px 7px', textTransform: 'none' }}>bạn tự cập nhật</span>
            </div>
            {efield('Họ và tên', 'name')}
            {efield('Số điện thoại', 'phone')}
            {editing && phoneChanged && efield('Mật khẩu của bạn, để đổi số đăng nhập', 'password', 'password')}
            {efield('Ngày sinh', 'dob', 'date')}
            {efield('Địa chỉ', 'address')}
            {efield('STK nhận lương', 'bank_account')}
            {efield('Ngân hàng', 'bank_name')}
            {efield('Liên hệ khẩn cấp', 'emergency_contact')}

            {/* Đổi mật khẩu */}
            <div style={{ marginTop: 16, borderTop: '1px solid #f1f5f9', paddingTop: 14 }}>
              {!pwOpen
                ? <button onClick={() => setPwOpen(true)} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, border: '1px solid #dde3ef', background: '#fff', color: '#6d28d9', borderRadius: 8, padding: '8px 14px', fontSize: 12.5, fontWeight: 700, cursor: 'pointer', fontFamily: 'inherit' }}>🔑 Đổi mật khẩu</button>
                : <div style={{ background: '#faf5ff', border: '1px solid #e9d5ff', borderRadius: 10, padding: 14 }}>
                    <div style={{ fontSize: 13, fontWeight: 700, color: '#4c1d95', marginBottom: 10 }}>Đổi mật khẩu</div>
                    {[['old_password', 'Mật khẩu hiện tại'], ['new_password', 'Mật khẩu mới'], ['new_password_confirm', 'Nhập lại mật khẩu mới']].map(([k, ph]) => (
                      <input key={k} type="password" placeholder={ph} value={pw[k]} onChange={e => setPw(p => ({ ...p, [k]: e.target.value }))}
                        style={{ display: 'block', width: '100%', border: '1px solid #dde3ef', borderRadius: 7, padding: '8px 11px', fontSize: 13, fontFamily: 'inherit', marginBottom: 8, outline: 'none', boxSizing: 'border-box' }} />
                    ))}
                    <div style={{ display: 'flex', gap: 6, justifyContent: 'flex-end' }}>
                      <button onClick={() => { setPwOpen(false); setPw({ old_password: '', new_password: '', new_password_confirm: '' }) }} style={{ border: '1px solid #dde3ef', background: '#fff', color: '#64748b', borderRadius: 8, padding: '7px 13px', fontSize: 12.5, fontWeight: 700, cursor: 'pointer', fontFamily: 'inherit' }}>Hủy</button>
                      <button onClick={savePw} disabled={savingPw} style={{ border: 'none', background: '#6d28d9', color: '#fff', borderRadius: 8, padding: '7px 14px', fontSize: 12.5, fontWeight: 700, cursor: savingPw ? 'wait' : 'pointer', fontFamily: 'inherit', opacity: savingPw ? .6 : 1 }}>Đổi mật khẩu</button>
                    </div>
                  </div>}
            </div>
            <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 12 }}>Khối “HCNS quản lý” do nhân sự quản lý, bạn không sửa được. Khối “cá nhân” bạn tự cập nhật (STK nhận lương, SĐT, địa chỉ, liên hệ khẩn cấp).</div>
          </div>
        )}

        {tab === 'kpi' && <div style={{ background: '#fff', border: '1px solid #eef1f6', borderRadius: 12, padding: 18, maxWidth: 560, color: '#334155' }}>Việc hôm nay, kết quả và chỉ tiêu của bạn nằm ở màn Tổng quan. <Link to="/kpi" style={{ color: '#6d28d9', fontWeight: 700 }}>Mở Tổng quan</Link></div>}
        {tab === 'lichca' && <Shell label="Lịch / Ca / Bảng tua" note="Sẽ nối ca của tôi + bảng tua (/api/salary/tua-allocations/?mine=1)." />}
        {tab === 'nghiphep' && <Shell label="Nghỉ phép & Đề xuất của tôi" note="Sẽ nối đơn nghỉ + đề xuất chi của chính bạn (self)." />}
        {tab === 'taisan' && <Shell label="Tài sản được cấp" note="Cần model bàn giao tài sản (laptop/điện thoại/thiết bị) — chưa có backend." />}
      </div>
    </div>
    {congOpen && myRow && <ChiTietCongModal row={myRow} month={month} year={year} onClose={() => setCongOpen(false)} />}
    </AppLayout>
  )
}
