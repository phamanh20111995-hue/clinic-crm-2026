import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  IconLayoutDashboard, IconUsers, IconFingerprint, IconCalendarTime,
  IconChartBar, IconCoin, IconFileText, IconUserPlus, IconSchool, IconDeviceLaptop,
  IconReportAnalytics, IconRobot,
} from '@tabler/icons-react'
import { useCan } from '../../store/configStore'
import AppLayout from '../../components/layout/AppLayout'
// Tái dùng component có sẵn (không duplicate) — HCNS = admin view của cùng dữ liệu
import ChamCongTab from '../ketoan/tabs/ChamCongTab'
import { Seg } from '../../components/khung'
import BangLuong from '../ketoan/nhansu/BangLuong'
import BangTua from '../ketoan/nhansu/BangTua'
import MucLuong from '../ketoan/nhansu/MucLuong'
import '../ketoan/ketoan.css'
import Lich from '../schedule/don/Lich'

const ACCENT = '#0891b2'

const TABS = [
  { k: 'tongquan', l: 'Tổng quan',        icon: IconLayoutDashboard },
  { k: 'nhansu',   l: 'Nhân sự',          icon: IconUsers },
  { k: 'chamcong', l: 'Chấm công',        icon: IconFingerprint,   reuse: 1, perm: 'attendance.manage' },
  { k: 'lich',     l: 'Lịch & phép',      icon: IconCalendarTime,  reuse: 1 },
  { k: 'kpi',      l: 'KPI & Đánh giá',   icon: IconChartBar },
  { k: 'luong',    l: 'Lương & Chính sách', icon: IconCoin,        reuse: 1, perm: 'salary.manage' },
  { k: 'hdld',     l: 'Hợp đồng lao động', icon: IconFileText },
  { k: 'tuyendung', l: 'Tuyển dụng',      icon: IconUserPlus },
  { k: 'daotao',   l: 'Đào tạo',          icon: IconSchool },
  { k: 'taisan',   l: 'Tài sản & Thiết bị', icon: IconDeviceLaptop },
  { k: 'baocao',   l: 'Báo cáo',          icon: IconReportAnalytics },
  { k: 'hcnsai',   l: 'HCNS AI',          icon: IconRobot },
]
const REUSE = ['chamcong', 'lich', 'luong'], OLD = { lichca: 'lich', phepvang: 'lich' }          // địa chỉ cũ
const scrollWrap = { flex: 1, minHeight: 0, minWidth: 0, overflowX: 'hidden', overflowY: 'auto' }

const LUONG = [['luong', 'Bảng lương', BangLuong], ['tua', 'Bảng tua', BangTua], ['muc', 'Mức lương, hoa hồng', MucLuong]]
/** Dùng chung màn với Kế toán. */
function Luong() {
  const [k, setK] = useState('luong'), Man = LUONG.find(x => x[0] === k)[2]
  return <div className="kh kh-page"><div style={{ padding: '10px 16px 0' }}><Seg label="Mục lương" value={k} onChange={setK} options={LUONG.map(([a, b]) => [a, b])} /></div><Man /></div>
}

export default function HcnsPage() {
  const can = useCan()
  const tabs = TABS.filter(t => !t.perm || can(t.perm))
  const VALID = tabs.map(t => t.k)
  const [searchParams, setSearchParams] = useSearchParams()
  const want = OLD[searchParams.get('tab')] ?? searchParams.get('tab'), tab = VALID.includes(want) ? want : 'tongquan'
  const setTab = (k) => setSearchParams({ tab: k }, { replace: true })

  const cur = TABS.find(t => t.k === tab)
  const isReuse = REUSE.includes(tab)

  return (
    <AppLayout title="HCNS — Hành chính · Nhân sự" bare>
    <div style={{ flex: 1, minHeight: 0, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Subnav */}
      <div className="subnav-scroll" style={{ height: 40, background: '#fff', borderBottom: '1px solid #dde3ef', display: 'flex', alignItems: 'center', paddingLeft: 8, paddingRight: 8, gap: 2, flexShrink: 0, overflowX: 'auto', overflowY: 'hidden' }}>
        {tabs.map(t => {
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
          {tab === 'luong' && <Luong />}
          {tab === 'lich' && <div className="kh kh-page"><Lich all /></div>}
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
