import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { IconPlus, IconSettings } from '@tabler/icons-react'
import { Btn, Page } from '../../components/khung'
import SampleNote from '../../components/common/SampleNote'
import { useCan, useScope } from '../../store/configStore'
import AppointmentsTab from '../shared/AppointmentsTab'
import BaoCaoTab from './tabs/BaoCaoTab'
import ContentCalendarTab from './tabs/ContentCalendarTab'
import FreelancerTab from './tabs/FreelancerTab'
import TongQuanTab from './tabs/TongQuanTab'
import ChuongTrinh from './quangcao/ChuongTrinh'
import KeHoach from './quangcao/KeHoach'
import NhapChiPhi from './quangcao/NhapChiPhi'
import CongViec from './viec/CongViec'
import CuaToi, { VongDuyet } from './viec/CuaToi'
import { NewTask } from './viec/dialogs'
import { MktProvider, useMkt } from './viec/shared'
import TaskDrawer from './viec/TaskDrawer'
import YeuCau from './viec/YeuCau'

// Màn còn số mẫu, thay dần ở gói B2 và phần C
const SAMPLE = {
  calendar: () => <ContentCalendarTab />, tq: (m, go) => <TongQuanTab month={m} onGoNhap={go} />,
  baocao: () => <BaoCaoTab />, freelancer: () => <FreelancerTab />,
}
const SETTING = { viec: 'mkt-quy-trinh', toi: 'mkt-bo-phan', duyet: 'mkt-noi-dung', yeucau: 'mkt-quy-dinh', kehoach: 'mkt-quang-cao', cd: 'mkt-quang-cao', nhap: 'mkt-quang-cao' }

function Screen() {
  const m = useMkt(), can = useCan(), navigate = useNavigate(), all = ['all', 'team'].includes(useScope('mkt.read')), c = m.team.counts
  const [params, setParams] = useSearchParams(), [form, setForm] = useState(null), [prog, setProg] = useState(false)
  const groups = [
    { key: 'ban', label: 'Bàn làm việc', tabs: [{ key: 'toi', label: 'Việc của tôi', badge: c.my }] },
    all && { key: 'kh', label: 'Kế hoạch', tabs: [can('mkt.plan') && { key: 'kehoach', label: 'Kế hoạch tháng', badge: c.plan }, { key: 'cd', label: 'Chương trình' }, can('mkt.request') && { key: 'yeucau', label: 'Yêu cầu', badge: c.requests }].filter(Boolean) },
    { key: 'sx', label: 'Sản xuất', tabs: [all && { key: 'viec', label: 'Công việc' }, { key: 'duyet', label: 'Vòng duyệt', badge: c.review }].filter(Boolean) },
    all && { key: 'pp', label: 'Phân phối', tabs: [{ key: 'calendar', label: 'Lịch đăng' }, can('mkt.cost') && { key: 'nhap', label: 'Nhập chi phí' }].filter(Boolean) },
    all && { key: 'do', label: 'Đo lường', tabs: [{ key: 'tq', label: 'Tổng quan' }, { key: 'baocao', label: 'Báo cáo' }] },
    all && { key: 'dn', label: 'Đội ngũ', tabs: [{ key: 'freelancer', label: 'Freelancer' }] },
    all && { key: 'lich', label: 'Lịch hẹn', tabs: [{ key: 'appt', label: 'Lịch hẹn' }] },
  ].filter(Boolean)
  const keys = groups.flatMap(g => g.tabs.map(t => t.key)), want = { kanban: 'viec', vongduyet: 'duyet' }[params.get('tab')] ?? params.get('tab')
  const tab = keys.includes(want) ? want : 'toi', setTab = k => setParams({ tab: k })
  const now = new Date(), month = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
  const actions = <>
    {SETTING[tab] && can('settings.update', 'mkt.settings') && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => navigate(`/cai-dat?trang=${SETTING[tab]}`)}><IconSettings size={16} />Cài đặt</Btn>}
    {tab === 'cd' && m.manage && <Btn p onClick={() => setProg(true)}><IconPlus size={16} />Thêm chương trình</Btn>}
    {tab === 'yeucau' && <Btn p onClick={() => setForm('yeucau')}><IconPlus size={16} />Gửi yêu cầu</Btn>}
    {(tab === 'viec' || (tab === 'toi' && all)) && can('mkt.create') && <Btn p onClick={() => setForm('viec')}><IconPlus size={16} />Tạo việc</Btn>}
  </>
  const goPlan = thang => setParams({ tab: 'kehoach', thang })
  const accepting = form && typeof form === 'object'
  return (
    <Page title="Marketing" groups={groups} tab={tab} onTab={setTab} actions={actions} note={SAMPLE[tab] && <div style={{ marginTop: 8 }}><SampleNote /></div>}>
      {tab === 'kehoach' && <KeHoach />}
      {tab === 'cd' && <ChuongTrinh adding={prog} setAdding={setProg} goPlan={goPlan} />}
      {tab === 'nhap' && <NhapChiPhi goPlan={can('mkt.plan') ? goPlan : undefined} />}
      {tab === 'toi' && <CuaToi />}
      {tab === 'viec' && <CongViec onNew={can('mkt.create') ? () => setForm('viec') : undefined} />}
      {tab === 'duyet' && <VongDuyet />}
      {tab === 'yeucau' && <YeuCau stamp={m.stamp} onOpenTask={m.show} onAccept={setForm} onChanged={m.refresh} creating={form === 'yeucau'} setCreating={v => setForm(v ? 'yeucau' : null)} />}
      {tab === 'appt' && <div style={{ flex: 1, minHeight: 0, overflow: 'auto', display: 'flex', flexDirection: 'column' }}><AppointmentsTab accent="#6d28d9" /></div>}
      {SAMPLE[tab] && <div style={{ flex: 1, minHeight: 0, overflow: 'auto', display: 'flex', flexDirection: 'column' }}>{SAMPLE[tab](month, () => setTab('nhap'))}</div>}
      {(form === 'viec' || accepting) && <NewTask request={accepting ? form : undefined} onClose={() => setForm(null)} />}
      {m.openId && <TaskDrawer key={m.openId} id={m.openId} onClose={() => m.show(null)} />}
    </Page>
  )
}

export default function MarketingPage() { return <MktProvider><Screen /></MktProvider> }
