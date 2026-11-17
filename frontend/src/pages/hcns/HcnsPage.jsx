import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  IconLayoutDashboard, IconUsers, IconFingerprint, IconCalendarTime, IconCalendarOff,
  IconChartBar, IconCoin, IconFileText, IconUserPlus, IconSchool, IconDeviceLaptop,
  IconReportAnalytics, IconRobot,
} from '@tabler/icons-react'
import useAuthStore from '../../store/authStore'
import { getUserRole } from '../../utils/rolesV2'
import AppLayout from '../../components/layout/AppLayout'
// Tái dùng component có sẵn (không duplicate) — HCNS = admin view của cùng dữ liệu
import ChamCongTab from '../ketoan/tabs/ChamCongTab'
import Luong3PTab from '../ketoan/tabs/Luong3PTab'
import NghiPhepTab from '../schedule/tabs/NghiPhepTab'
import CaLamViecTab from '../schedule/tabs/CaLamViecTab'
import LichBoPhanTab from '../schedule/tabs/LichBoPhanTab'

const ACCENT = '#0891b2'
const ALLOWED = ['HCNS', 'QUAN_LY', 'CHU_DN']

const TABS = [
  { k: 'tongquan', l: 'Tổng quan',        icon: IconLayoutDashboard },
  { k: 'nhansu',   l: 'Nhân sự',          icon: IconUsers },
  { k: 'chamcong', l: 'Chấm công',        icon: IconFingerprint,   reuse: 1 },
  { k: 'lichca',   l: 'Lịch & Ca',        icon: IconCalendarTime,  reuse: 1 },
  { k: 'phepvang', l: 'Phép & Vắng mặt',  icon: IconCalendarOff,   reuse: 1 },
  { k: 'kpi',      l: 'KPI & Đánh giá',   icon: IconChartBar },
  { k: 'luong',    l: 'Lương & Chính sách', icon: IconCoin,        reuse: 1 },
  { k: 'hdld',     l: 'Hợp đồng lao động', icon: IconFileText },
  { k: 'tuyendung', l: 'Tuyển dụng',      icon: IconUserPlus },
  { k: 'daotao',   l: 'Đào tạo',          icon: IconSchool },
  { k: 'taisan',   l: 'Tài sản & Thiết bị', icon: IconDeviceLaptop },
  { k: 'baocao',   l: 'Báo cáo',          icon: IconReportAnalytics },
  { k: 'hcnsai',   l: 'HCNS AI',          icon: IconRobot },
]
const REUSE = ['chamcong', 'lichca', 'phepvang', 'luong']
const scrollWrap = { flex: 1, minHeight: 0, minWidth: 0, overflowX: 'hidden', overflowY: 'auto' }

export default function HcnsPage() {
  const user = useAuthStore(s => s.user)
  const role = getUserRole(user)
  const VALID = TABS.map(t => t.k)
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = VALID.includes(searchParams.get('tab')) ? searchParams.get('tab') : 'tongquan'
  const setTab = (k) => setSearchParams({ tab: k }, { replace: true })
  const [lichSub, setLichSub] = useState('ca')

  if (!ALLOWED.includes(role)) {
    return (
      <AppLayout title="HCNS">
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '50vh', gap: 8 }}>
          <div style={{ fontSize: 32 }}>🔒</div>
          <div style={{ fontSize: 14, fontWeight: 700, color: '#0f2044' }}>Bạn không có quyền truy cập workspace HCNS</div>
          <div style={{ fontSize: 12, color: '#64748b' }}>Liên hệ quản lý để được cấp quyền</div>
        </div>
      </AppLayout>
    )
  }

  const cur = TABS.find(t => t.k === tab)
  const isReuse = REUSE.includes(tab)
  const subBtn = (active) => ({ display: 'flex', alignItems: 'center', gap: 5, padding: '6px 12px', borderRadius: 7, border: `1px solid ${active ? ACCENT : '#dde3ef'}`, background: active ? '#ecfeff' : '#fff', color: active ? '#0e7490' : '#64748b', fontWeight: active ? 700 : 500, fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' })

  return (
    <AppLayout title="HCNS — Hành chính · Nhân sự" bare>
    <div style={{ flex: 1, minHeight: 0, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Subnav */}
      <div className="subnav-scroll" style={{ height: 40, background: '#fff', borderBottom: '1px solid #dde3ef', display: 'flex', alignItems: 'center', paddingLeft: 8, paddingRight: 8, gap: 2, flexShrink: 0, overflowX: 'auto', overflowY: 'hidden' }}>
        {TABS.map(t => {
          const Icon = t.icon
          const active = tab === t.k
          return (
            <button key={t.k} onClick={() => setTab(t.k)}
              style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '5px 10px', border: 'none', borderBottom: `2px solid ${active ? ACCENT : 'transparent'}`, background: 'transparent', color: active ? ACCENT : '#64748b', fontWeight: active ? 700 : 400, fontSize: 11, cursor: 'pointer', whiteSpace: 'nowrap', flexShrink: 0, fontFamily: 'inherit', height: 40 }}>
              <Icon size={13} />
              {t.l}
            </button>
          )
        })}
      </div>

      {/* Content */}
      {isReuse ? (
        <div style={{ flex: 1, minHeight: 0, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          {tab === 'chamcong' && <div style={scrollWrap}><ChamCongTab /></div>}
          {tab === 'phepvang' && <NghiPhepTab />}
          {tab === 'luong' && <Luong3PTab />}
          {tab === 'lichca' && (
            <>
              <div style={{ display: 'flex', gap: 8, padding: '8px 12px', borderBottom: '1px solid #eef1f6', flexShrink: 0 }}>
                <button onClick={() => setLichSub('ca')} style={subBtn(lichSub === 'ca')}><IconCalendarTime size={13} /> Ca làm việc</button>
                <button onClick={() => setLichSub('bophan')} style={subBtn(lichSub === 'bophan')}><IconCalendarTime size={13} /> Lịch bộ phận</button>
                <span style={{ fontSize: 10.5, color: '#94a3b8', alignSelf: 'center' }}>Admin view — xem toàn công ty. Nhân viên tự đăng ký ở màn Lịch &amp; Đề xuất.</span>
              </div>
              <div style={{ flex: 1, minHeight: 0, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
                {lichSub === 'bophan' ? <LichBoPhanTab /> : <CaLamViecTab />}
              </div>
            </>
          )}
        </div>
      ) : (
        <div style={{ flex: 1, minHeight: 0, minWidth: 0, overflowY: 'auto', padding: 20 }}>
          <div style={{ background: '#ecfeff', border: '1px solid #a5f3fc', borderRadius: 10, padding: '10px 14px', fontSize: 12, color: '#155e63', marginBottom: 16 }}>
            <b>HCNS quản lý con người.</b> HCNS lập <b>bảng lương dự thảo</b> (công + KPI + chính sách) → người có quyền duyệt → <b>Kế toán</b> kiểm tra số &amp; chi trả. HCNS không thực hiện thanh toán.
          </div>
          <div style={{ background: '#fff', border: '1px solid #eef1f6', borderRadius: 12, padding: 18 }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 8, padding: '40px 20px', textAlign: 'center' }}>
              <div style={{ fontSize: 30 }}>🧩</div>
              <div style={{ fontSize: 15, fontWeight: 700, color: '#334155' }}>Tab “{cur?.l}”</div>
              <div style={{ fontSize: 12.5, color: '#64748b' }}>UI shell — chưa có backend. Dựng khung trước, nối dữ liệu sau.</div>
              <div style={{ marginTop: 6, fontSize: 11.5, background: '#f1f5f9', color: '#475569', borderRadius: 7, padding: '5px 11px' }}>Trạng thái: placeholder</div>
            </div>
          </div>
        </div>
      )}
    </div>
    </AppLayout>
  )
}
