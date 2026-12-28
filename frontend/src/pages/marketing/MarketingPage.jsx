import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { IconPlus, IconSettings } from '@tabler/icons-react'
import { Btn, Page } from '../../components/khung'
import SampleNote from '../../components/common/SampleNote'
import { useCan, useScope } from '../../store/configStore'
import AppointmentsTab from '../shared/AppointmentsTab'
import BaoCaoTab from './tabs/BaoCaoTab'
import ChienDichTab from './tabs/ChienDichTab'
import ContentCalendarTab from './tabs/ContentCalendarTab'
import FreelancerTab from './tabs/FreelancerTab'
import NhapChiPhiTab from './tabs/NhapChiPhiTab'
import TongQuanTab from './tabs/TongQuanTab'
import CongViec from './viec/CongViec'
import CuaToi, { VongDuyet } from './viec/CuaToi'
import { NewTask } from './viec/dialogs'
import { MktProvider, useMkt } from './viec/shared'
import TaskDrawer from './viec/TaskDrawer'
import YeuCau from './viec/YeuCau'

// sample: màn còn số mẫu, thay dần ở phần B, C
const SAMPLE = {
  cd: m => <ChienDichTab month={m} />, calendar: () => <ContentCalendarTab />, tq: (m, go) => <TongQuanTab month={m} onGoNhap={go} />,
  nhap: (m, _, pf) => <NhapChiPhiTab month={m} initPlatform={pf} />, baocao: () => <BaoCaoTab />, freelancer: () => <FreelancerTab />,
}
const SETTING = { viec: 'mkt-quy-trinh', toi: 'mkt-bo-phan', duyet: 'mkt-noi-dung', yeucau: 'mkt-quy-dinh' }

function Screen() {
  const m = useMkt(), can = useCan(), navigate = useNavigate(), all = ['all', 'team'].includes(useScope('mkt.read')), c = m.team.counts
  const [params, setParams] = useSearchParams(), [form, setForm] = useState(null), [platform, setPlatform] = useState('fb')
  const groups = [
    { key: 'ban', label: 'Bàn làm việc', tabs: [{ key: 'toi', label: 'Việc của tôi', badge: c.my }] },
    all && { key: 'kh', label: 'Kế hoạch', tabs: [can('mkt.request') && { key: 'yeucau', label: 'Yêu cầu', badge: c.requests }, { key: 'cd', label: 'Chiến dịch' }].filter(Boolean) },
    { key: 'sx', label: 'Sản xuất', tabs: [all && { key: 'viec', label: 'Công việc' }, { key: 'duyet', label: 'Vòng duyệt', badge: c.review }].filter(Boolean) },
    all && { key: 'pp', label: 'Phân phối', tabs: [{ key: 'calendar', label: 'Lịch đăng' }, { key: 'nhap', label: 'Nhập chi phí' }] },
    all && { key: 'do', label: 'Đo lường', tabs: [{ key: 'tq', label: 'Tổng quan' }, { key: 'baocao', label: 'Báo cáo' }] },
    all && { key: 'dn', label: 'Đội ngũ', tabs: [{ key: 'freelancer', label: 'Freelancer' }] },
    all && { key: 'lich', label: 'Lịch hẹn', tabs: [{ key: 'appt', label: 'Lịch hẹn' }] },
  ].filter(Boolean)
  const keys = groups.flatMap(g => g.tabs.map(t => t.key)), want = { kanban: 'viec', vongduyet: 'duyet' }[params.get('tab')] ?? params.get('tab')
  const tab = keys.includes(want) ? want : 'toi', setTab = k => setParams({ tab: k })
  const now = new Date(), month = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
  const actions = <>
    {SETTING[tab] && can('settings.update', 'mkt.settings') && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => navigate(`/cai-dat?trang=${SETTING[tab]}`)}><IconSettings size={16} />Cài đặt</Btn>}
    {tab === 'yeucau' && <Btn p onClick={() => setForm('yeucau')}><IconPlus size={16} />Gửi yêu cầu</Btn>}
    {(tab === 'viec' || (tab === 'toi' && all)) && can('mkt.create') && <Btn p onClick={() => setForm('viec')}><IconPlus size={16} />Tạo việc</Btn>}
  </>
  const accepting = form && typeof form === 'object'
  return (
    <Page title="Marketing" groups={groups} tab={tab} onTab={setTab} actions={actions} note={SAMPLE[tab] && <div style={{ marginTop: 8 }}><SampleNote /></div>}>
      {tab === 'toi' && <CuaToi />}
      {tab === 'viec' && <CongViec onNew={can('mkt.create') ? () => setForm('viec') : undefined} />}
      {tab === 'duyet' && <VongDuyet />}
      {tab === 'yeucau' && <YeuCau stamp={m.stamp} onOpenTask={m.show} onAccept={setForm} onChanged={m.refresh} creating={form === 'yeucau'} setCreating={v => setForm(v ? 'yeucau' : null)} />}
      {tab === 'appt' && <div style={{ flex: 1, minHeight: 0, overflow: 'auto', display: 'flex', flexDirection: 'column' }}><AppointmentsTab accent="#6d28d9" /></div>}
      {SAMPLE[tab] && <div style={{ flex: 1, minHeight: 0, overflow: 'auto', display: 'flex', flexDirection: 'column' }}>{SAMPLE[tab](month, p => { setPlatform(p); setTab('nhap') }, platform)}</div>}
      {(form === 'viec' || accepting) && <NewTask request={accepting ? form : undefined} onClose={() => setForm(null)} />}
      {m.openId && <TaskDrawer key={m.openId} id={m.openId} onClose={() => m.show(null)} />}
    </Page>
  )
}

export default function MarketingPage() { return <MktProvider><Screen /></MktProvider> }
