import { useState, useEffect } from 'react'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { IconChevronLeft, IconRefresh, IconPencil, IconDots } from '@tabler/icons-react'
import toast from 'react-hot-toast'
import AppLayout from '../../components/layout/AppLayout'
import useAuthStore from '../../store/authStore'
import { getUserRole } from '../../utils/rolesV2'
import { getCustomerDetail, getCustomerContracts, getCustomerAppts } from '../../api/customerDetail'
import CustomerFormModal from '../customers/CustomerFormModal'
import DatLichModal  from '../letan/modals/DatLichModal'
import GhiNhanhModal from './modals/GhiNhanhModal'
import MergeModal from './modals/MergeModal'
import CustomerHeader from './CustomerHeader'
import TongQuanTab  from './tabs/TongQuanTab'
import HanhTrinhTab from './tabs/HanhTrinhTab'
import TaiChinhTab  from './tabs/TaiChinhTab'
import LieuTrinhTab from './tabs/LieuTrinhTab'
import GoiTheTab    from './tabs/GoiTheTab'
import AnhTab       from './tabs/AnhTab'
import TuongTacTab  from './tabs/TuongTacTab'
import BieuMauTT51Tab from './tabs/BieuMauTT51Tab'

const ACCENT = '#1e40af'

// ─── KPI 360 (giống Qub-X) ───────────────────────────────────────────────────
const MONEY_ROLES = ['QUAN_LY', 'CHU_DN', 'KE_TOAN', 'LEAD_SALE', 'LEAD_TELE', 'CSKH', 'LEAD_CSKH', 'SALE']
function fmtMoney(n) {
  if (n == null) return '—'
  return Number(n).toLocaleString('vi') + ' ₫'
}
function fmtDMY(s) {
  if (!s) return '—'
  return new Date(s).toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
}
function fmtRel(s) {
  if (!s) return '—'
  const days = Math.floor((Date.now() - new Date(s).getTime()) / 86400000)
  if (days <= 0) return 'hôm nay'
  if (days === 1) return 'hôm qua'
  return `${days} ngày trước`
}
function Kpi({ label, value, sub, color, tone }) {
  const bg = tone === 'amber' ? '#fffbeb' : tone === 'green' ? '#f0fdf4' : '#fff'
  const bd = tone === 'amber' ? '#fde68a' : tone === 'green' ? '#bbf7d0' : '#dde3ef'
  return (
    <div style={{ background: bg, border: `1px solid ${bd}`, borderRadius: 12, padding: '12px 14px' }}>
      <div style={{ fontSize: 11, color: '#64748b', fontWeight: 600 }}>{label}</div>
      <div style={{ fontSize: 20, fontWeight: 800, lineHeight: 1.1, marginTop: 5, color: color ?? '#0f2044' }}>{value}</div>
      {sub && <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 3 }}>{sub}</div>}
    </div>
  )
}
function KpiRow({ customer, contracts, canMoney }) {
  const debt = Number(customer.total_debt ?? 0)
  const luot = customer.luot_den || {}
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, marginBottom: 14 }}>
      {canMoney && <Kpi label="Chi tiêu trọn đời" value={fmtMoney(customer.total_paid)} sub={`${contracts.length} đơn hàng`} />}
      {canMoney && <Kpi label="Công nợ" tone="amber" color={debt > 0 ? '#b45309' : '#64748b'} value={fmtMoney(customer.total_debt)} sub={debt > 0 ? 'còn nợ' : '0 đơn chưa thu'} />}
      <Kpi label="Buổi còn lại" tone="green" color="#15803d" value={customer.buoi_con_lai ?? 0} sub="buổi còn dùng" />
      <Kpi label="Lượt đến" value={luot.count ?? 0} sub={luot.last_date ? `lần cuối ${fmtDMY(luot.last_date)}` : 'chưa đến'} />
      <Kpi label="Lần liên hệ gần nhất" value={customer.last_care_date ? fmtRel(customer.last_care_date) : '—'} sub={customer.last_care_date ? fmtDMY(customer.last_care_date) : 'chưa liên hệ'} />
    </div>
  )
}

// ─── Role permission matrix ──────────────────────────────────────────────────
const FULL_ROLES   = ['QUAN_LY', 'CHU_DN', 'KE_TOAN', 'LEAD_SALE', 'LEAD_TELE']
const CSKH_ROLES   = ['CSKH', 'LEAD_CSKH']
const LIMITED_ROLES = ['TELE', 'LE_TAN', 'MKT']
// BS/KTV: chỉ xem hồ sơ khách có lịch với mình, không sửa / đặt lịch / gộp, không thấy tiền
const CLINICAL_ROLES = ['BS', 'KTV']
// SALE handled separately (own customers only)

// Cấu trúc 8 tab giống Qub-X. Tab "soon" = chờ module (nhãn mờ, placeholder).
function getTabsForRole(role, from) {
  const hideFinance = from === 'truc'
  const tabs = [
    { key: 'tongquan',  label: 'Tổng quan' },
    { key: 'anh',       label: 'Ảnh' },
    { key: 'goi',       label: 'Gói & thẻ trả trước' },
  ]
  // Thanh toán & công nợ: chỉ vai tiền (FULL + CSKH + SALE), và không ở chế độ Trực page
  if (!hideFinance && MONEY_ROLES.includes(role)) {
    tabs.push({ key: 'thanhtoan', label: 'Thanh toán & công nợ' })
  }
  tabs.push(
    { key: 'chamsoc',  label: 'Chăm sóc & khiếu nại', soon: true },
    { key: 'bieumau',  label: 'Biểu mẫu' },
    { key: 'benhan',   label: 'Bệnh án điện tử', soon: true },
    { key: 'tuongtac', label: 'Tương tác' },
  )
  return tabs
}

// Placeholder cho tab chờ module (không vẽ rỗng — nêu rõ chờ gì)
const SOON_CFG = {
  chamsoc: { ic: '🩹', title: 'Chăm sóc & khiếu nại', desc: 'Mốc chăm sóc sau điều trị + danh sách khiếu nại của khách. Chờ module Chăm sóc + Khiếu nại.' },
  bieumau: { ic: '📋', title: 'Biểu mẫu (phiếu TT51)', desc: 'Phiếu TT51: khai thác tiền sử, đồng ý điều trị/chụp ảnh + ký điện tử. Thuộc Đợt E5. (QR tự khai đã chuyển sang tab Tổng quan.)' },
  benhan:  { ic: '🧾', title: 'Bệnh án điện tử + Đơn thuốc', desc: 'Lượt khám có bệnh án + đơn thuốc trọn đời. Thuộc phase EMR.' },
}
function ChoModuleTab({ tab }) {
  const c = SOON_CFG[tab] ?? { ic: '🔜', title: 'Sắp có', desc: 'Tính năng đang chờ module.' }
  return (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '48px 20px', textAlign: 'center', color: '#94a3b8' }}>
      <div style={{ fontSize: 30 }}>{c.ic}</div>
      <h3 style={{ margin: '10px 0 4px', fontSize: 15, color: '#0f2044' }}>{c.title}</h3>
      <p style={{ margin: '0 auto', maxWidth: 460, fontSize: 12.5, lineHeight: 1.6 }}>{c.desc}</p>
      <span style={{ display: 'inline-block', marginTop: 12, fontSize: 11, fontWeight: 700, color: '#92400e', background: '#fef3c7', border: '1px solid #fde68a', borderRadius: 7, padding: '4px 11px' }}>⏳ Chờ module</span>
    </div>
  )
}

function canUploadPhoto(role) {
  return ['LE_TAN', 'QUAN_LY', 'CHU_DN', 'CSKH', 'LEAD_CSKH', 'TRUC_PAGE'].includes(role)
}

// ─── Sub-nav tabs (inline, not using AppLayout tabs because we need colors) ──
function TabBar({ tabs, active, onChange }) {
  return (
    <div style={{ display: 'flex', gap: 0, borderBottom: '2px solid #e5e7eb', overflowX: 'auto' }}>
      {tabs.map(t => (
        <button key={t.key} onClick={() => onChange(t.key)}
          style={{
            padding: '10px 16px', fontSize: 13, fontWeight: 600, cursor: 'pointer',
            border: 'none', background: 'none', whiteSpace: 'nowrap',
            display: 'flex', alignItems: 'center', gap: 6,
            color: active === t.key ? ACCENT : (t.soon ? '#94a3b8' : '#6b7280'),
            borderBottom: active === t.key ? `2px solid ${ACCENT}` : '2px solid transparent',
            marginBottom: -2, transition: 'color .12s',
          }}>
          {t.label}
          {t.soon && <span style={{ fontSize: 9, fontWeight: 700, color: '#92400e', background: '#fef3c7', border: '1px solid #fde68a', borderRadius: 5, padding: '0 5px' }}>chờ</span>}
        </button>
      ))}
    </div>
  )
}

// ─── Main page ────────────────────────────────────────────────────────────────
export default function CustomerDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const from = searchParams.get('from')
  const { user } = useAuthStore()
  const role = getUserRole(user)

  const [customer,  setCustomer]  = useState(null)
  const [contracts, setContracts] = useState([])
  const [appts,     setAppts]     = useState([])
  const [loading,   setLoading]   = useState(true)
  const [error,     setError]     = useState(null)
  const [activeTab, setActiveTab] = useState('tongquan')
  const [showEdit, setShowEdit] = useState(false)
  const [showDatLich, setShowDatLich] = useState(false)
  const [showMore, setShowMore] = useState(false)
  const [showGhiNhanh, setShowGhiNhanh] = useState(false)
  const [showMerge, setShowMerge] = useState(false)

  const tabs = getTabsForRole(role, from)
  const viewOnly = CLINICAL_ROLES.includes(role)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const [custRes, contractRes, apptRes] = await Promise.all([
        getCustomerDetail(id),
        getCustomerContracts(id),
        getCustomerAppts(id),
      ])
      setCustomer(custRes.data)
      setContracts(contractRes.data?.results ?? contractRes.data ?? [])
      setAppts(apptRes.data?.results ?? apptRes.data ?? [])
    } catch (err) {
      if (err.response?.status === 403 || err.response?.status === 404) {
        setError('403')
      } else {
        setError('general')
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [id])

  // Ensure active tab is in allowed tabs
  useEffect(() => {
    if (tabs.length && !tabs.find(t => t.key === activeTab)) {
      setActiveTab(tabs[0].key)
    }
  }, [role])

  const datLichBtn = (
    <button onClick={() => setShowDatLich(true)}
      style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '6px 12px', borderRadius: 7, border: 'none', background: ACCENT, color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
      ➕ Đặt lịch
    </button>
  )

  const editBtn = (
    <button onClick={() => setShowEdit(true)}
      style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer' }}>
      <IconPencil size={14} /> Sửa
    </button>
  )

  const moreMenuItem = { display: 'flex', alignItems: 'center', gap: 8, width: '100%', textAlign: 'left', padding: '9px 14px', border: 'none', background: '#fff', fontSize: 12.5, color: '#374151', cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }
  const moreBtn = (
    <div style={{ position: 'relative' }}>
      <button onClick={() => setShowMore(v => !v)}
        style={{ display: 'flex', alignItems: 'center', padding: '5px 9px', borderRadius: 7, border: '1px solid #dde3ef', background: showMore ? '#f5f3ff' : '#fff', fontSize: 12, cursor: 'pointer' }}>
        <IconDots size={16} />
      </button>
      {showMore && (
        <>
          <div onClick={() => setShowMore(false)} style={{ position: 'fixed', inset: 0, zIndex: 40 }} />
          <div style={{ position: 'absolute', right: 0, top: 'calc(100% + 4px)', zIndex: 50, background: '#fff', border: '1px solid #dde3ef', borderRadius: 8, boxShadow: '0 8px 24px rgba(0,0,0,.12)', minWidth: 200, overflow: 'hidden' }}>
            <button onClick={() => { setShowMore(false); setShowGhiNhanh(true) }} style={moreMenuItem}
              onMouseEnter={e => e.currentTarget.style.background = '#f5f3ff'} onMouseLeave={e => e.currentTarget.style.background = '#fff'}>📝 Ghi nhanh</button>
            <button onClick={() => { setShowMore(false); setShowMerge(true) }} style={moreMenuItem}
              onMouseEnter={e => e.currentTarget.style.background = '#f5f3ff'} onMouseLeave={e => e.currentTarget.style.background = '#fff'}>🔀 Gộp với khách khác</button>
          </div>
        </>
      )}
    </div>
  )

  const backBtn = (
    <button onClick={() => navigate(-1)}
      style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer' }}>
      <IconChevronLeft size={14} /> Quay lại
    </button>
  )

  const refreshBtn = (
    <button onClick={load}
      style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer' }}>
      <IconRefresh size={14} /> Làm mới
    </button>
  )

  return (
    <AppLayout
      title="Hồ sơ khách hàng"
      actions={<div style={{ display: 'flex', gap: 6 }}>{!viewOnly && <>{datLichBtn}{editBtn}{moreBtn}</>}{backBtn}{refreshBtn}</div>}
    >
      {loading ? (
        <div style={{ padding: 60, textAlign: 'center', color: '#9ca3af' }}>
          <p style={{ fontSize: 28, margin: '0 0 8px' }}>⏳</p>
          <p>Đang tải hồ sơ...</p>
        </div>
      ) : error === '403' ? (
        <div style={{ padding: 60, textAlign: 'center', color: '#9ca3af' }}>
          <p style={{ fontSize: 40, margin: '0 0 8px' }}>🚫</p>
          <p style={{ fontSize: 16, fontWeight: 700, color: '#374151', margin: '0 0 6px' }}>Không có quyền xem hồ sơ này</p>
          <p style={{ fontSize: 13 }}>{viewOnly ? 'Bạn chỉ được xem hồ sơ khách có lịch hẹn với mình.' : 'Bạn chỉ được xem hồ sơ khách hàng do mình phụ trách.'}</p>
        </div>
      ) : error ? (
        <div style={{ padding: 60, textAlign: 'center', color: '#9ca3af' }}>
          <p style={{ fontSize: 28, margin: '0 0 8px' }}>⚠️</p>
          <p>Không tải được hồ sơ. <button onClick={load} style={{ color: ACCENT, textDecoration: 'underline', background: 'none', border: 'none', cursor: 'pointer' }}>Thử lại</button></p>
        </div>
      ) : customer ? (
        <div>
          {/* Header danh tính — luôn hiện (giống Qub-X) */}
          <CustomerHeader customer={customer} />

          {/* Dải 5 KPI 360 (giống Qub-X) */}
          <KpiRow customer={customer} contracts={contracts} canMoney={MONEY_ROLES.includes(role)} />

          {/* Tab bar */}
          <div style={{ background: '#fff', borderRadius: 10, border: '1px solid #dde3ef', marginBottom: 14, overflow: 'hidden' }}>
            <TabBar tabs={tabs} active={activeTab} onChange={setActiveTab} />
          </div>

          {/* Tab content */}
          {activeTab === 'tongquan'  && <TongQuanTab  customer={customer} contracts={contracts} appointments={appts} />}
          {activeTab === 'anh'       && <AnhTab customer={customer} images={customer.images ?? []} canUpload={canUploadPhoto(role)} />}
          {activeTab === 'goi'       && <GoiTheTab customer={customer} contracts={contracts} viewOnly={viewOnly} />}
          {activeTab === 'thanhtoan' && <TaiChinhTab  contracts={contracts} customer={customer} onChanged={load} />}
          {activeTab === 'tuongtac'  && <TuongTacTab customer={customer} />}
          {activeTab === 'bieumau'   && <BieuMauTT51Tab customer={customer} />}
          {['chamsoc', 'benhan'].includes(activeTab) && <ChoModuleTab tab={activeTab} />}
        </div>
      ) : null}

      {showEdit && customer && (
        <CustomerFormModal
          customer={customer}
          onClose={() => setShowEdit(false)}
          onSaved={() => load()}
        />
      )}

      {showDatLich && customer && (
        <DatLichModal
          appt={{ customer: customer.id, customer_name: customer.full_name, customer_phone: customer.phone }}
          onClose={() => setShowDatLich(false)}
          onDone={() => { setShowDatLich(false); load() }}
        />
      )}

      {showGhiNhanh && customer && (
        <GhiNhanhModal customer={customer} onClose={() => setShowGhiNhanh(false)} onDone={load} />
      )}

      {showMerge && customer && (
        <MergeModal customer={customer} onClose={() => setShowMerge(false)}
          onMerged={() => { setShowMerge(false); load() }} />
      )}
    </AppLayout>
  )
}
