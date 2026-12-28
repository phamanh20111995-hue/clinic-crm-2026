import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { IconCalendarOff, IconClock, IconUsers, IconReceipt2, IconSpeakerphone } from '@tabler/icons-react'
import AppLayout from '../../components/layout/AppLayout'
import NghiPhepTab from './tabs/NghiPhepTab'
import CaLamViecTab from './tabs/CaLamViecTab'
import LichBoPhanTab from './tabs/LichBoPhanTab'
import DeXuatChiTab from './tabs/DeXuatChiTab'
import YeuCau from '../marketing/viec/YeuCau'
import { useCan } from '../../store/configStore'

const TABS = [
  { key: 'nghiphep', label: 'Nghỉ phép', icon: IconCalendarOff },
  { key: 'calam', label: 'Ca làm việc', icon: IconClock },
  { key: 'lichbophan', label: 'Lịch bộ phận', icon: IconUsers },
  { key: 'dexuat', label: 'Đề xuất chi', icon: IconReceipt2 },
  { key: 'yeucau', label: 'Yêu cầu Marketing', icon: IconSpeakerphone, perm: 'mkt.request' },
]

export default function SchedulePage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const can = useCan()
  const [asking, setAsking] = useState(false)
  const tabs = TABS.filter(t => !t.perm || can(t.perm))
  const rawTab = searchParams.get('tab')
  const tab = tabs.some(t => t.key === rawTab) ? rawTab : 'nghiphep'
  const setTab = (k) => setSearchParams({ tab: k }, { replace: true })

  return (
    <AppLayout title="Lịch & Đề xuất" bare>
      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
        {/* Subnav */}
        <div style={{ height: 40, background: '#fff', borderBottom: '1px solid #dde3ef', display: 'flex', alignItems: 'center', paddingLeft: 8, paddingRight: 8, gap: 2, flexShrink: 0, overflowX: 'auto' }}>
          {tabs.map(t => {
            const Icon = t.icon
            const active = tab === t.k || tab === t.key
            return (
              <button key={t.key} onClick={() => setTab(t.key)}
                style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '5px 10px', border: 'none', borderBottom: `2px solid ${active ? '#0369a1' : 'transparent'}`, background: 'transparent', color: active ? '#0369a1' : '#64748b', fontWeight: active ? 700 : 400, fontSize: 11, cursor: 'pointer', whiteSpace: 'nowrap', transition: 'all .12s', flexShrink: 0, fontFamily: 'inherit', height: 40 }}>
                <Icon size={13} />
                {t.label}
              </button>
            )
          })}
        </div>

        {/* Tab content */}
        <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
          {tab === 'nghiphep' && <NghiPhepTab />}
          {tab === 'calam' && <CaLamViecTab />}
          {tab === 'lichbophan' && <LichBoPhanTab />}
          {tab === 'dexuat' && <DeXuatChiTab />}
          {tab === 'yeucau' && <div className="kh kh-page"><YeuCau own creating={asking} setCreating={setAsking} /></div>}
        </div>
      </div>
    </AppLayout>
  )
}
