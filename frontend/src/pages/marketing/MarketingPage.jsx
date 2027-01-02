import { useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { IconPlus, IconSettings } from '@tabler/icons-react'
import { Btn, Page, Seg } from '../../components/khung'
import useAuthStore from '../../store/authStore'
import { useCan, useCatalog, useScope } from '../../store/configStore'
import LichHen from '../lich/LichHen'
import ChuongTrinh from './quangcao/ChuongTrinh'
import ChiPhiKhac from './quangcao/ChiPhiKhac'
import DieuHanh from './quangcao/DieuHanh'
import KeHoach from './quangcao/KeHoach'
import MucTieu from './quangcao/MucTieu'
import Pheu from './quangcao/Pheu'
import QuangCao from './quangcao/QuangCao'
import NhapChiPhi from './quangcao/NhapChiPhi'
import HopTuan from './doluong/HopTuan'
import MauQuangCao from './doluong/MauQuangCao'
import NoiDung from './doluong/NoiDung'
import QuayDung from './doluong/QuayDung'
import CongSuat from './doingu/CongSuat'
import CongTacVien from './doingu/CongTacVien'
import CacKenh from './viec/CacKenh'
import CongViec from './viec/CongViec'
import LichDang from './viec/LichDang'
import KhoTuLieu from './viec/KhoTuLieu'
import LichQuay from './viec/LichQuay'
import CuaToi, { VongDuyet } from './viec/CuaToi'
import { NewTask } from './viec/TaoViec'
import { MktProvider, useMkt } from './viec/shared'
import KhoAnh from '../anh/KhoAnh'
import KhoMkt from '../anh/KhoMkt'
import TaskDrawer from './viec/TaskDrawer'
import YeuCau from './viec/YeuCau'

const OLD = { kanban: 'viec', vongduyet: 'duyet', baocao: 'tq' }          // địa chỉ cũ
const SETTING = { calendar: 'mkt-quy-dinh', kenh: 'mkt-bo-phan', lichquay: 'mkt-quy-dinh', congsuat: 'mkt-quy-dinh', kho: 'mkt-kho', freelancer: 'mkt-quang-cao', viec: 'mkt-quy-trinh', toi: 'mkt-bo-phan', duyet: 'mkt-noi-dung', yeucau: 'mkt-quy-dinh', kehoach: 'mkt-quang-cao', cd: 'mkt-quang-cao', nhap: 'mkt-quang-cao', dieuhanh: 'mkt-quang-cao', muctieu: 'mkt-quang-cao', pheu: 'khach-chuong-trinh', tq: 'khach-chuong-trinh', mau: 'mkt-cham', noidung: 'mkt-cham', media: 'mkt-cham', hop: 'mkt-cham' }

function Screen() {
  const role = useAuthStore(s => s.user?.role), inside = useCatalog('work_dept').find(d => d.code === 'mkt')?.data.roles?.includes(role)
  const m = useMkt(), can = useCan(), navigate = useNavigate(), all = ['all', 'team'].includes(useScope('mkt.read')), c = m.team.counts, boss = all && can('mkt.manage')
  const [params, setParams] = useSearchParams(), [form, setForm] = useState(null), [prog, setProg] = useState(false)
  const groups = [
    { key: 'ban', label: 'Bàn làm việc', tabs: [boss && { key: 'dieuhanh', label: 'Điều hành' }, { key: 'toi', label: 'Việc của tôi', badge: c.my }].filter(Boolean) },
    all && { key: 'kh', label: 'Kế hoạch', tabs: [can('mkt.plan') && { key: 'kehoach', label: 'Kế hoạch tháng', badge: c.plan }, can('mkt.plan') && { key: 'muctieu', label: 'Mục tiêu tháng' }, { key: 'cd', label: 'Chương trình' }, can('mkt.request') && { key: 'yeucau', label: 'Yêu cầu', badge: c.requests }].filter(Boolean) },
    { key: 'sx', label: 'Sản xuất', tabs: [all && { key: 'viec', label: 'Công việc' }, { key: 'duyet', label: 'Vòng duyệt', badge: (c.review || 0) + (c.reply || 0) + (c.ask || 0) }, { key: 'lichquay', label: 'Lịch quay' }, { key: 'kho', label: 'Kho tư liệu' }].filter(Boolean) },
    all && { key: 'pp', label: 'Phân phối', tabs: [{ key: 'calendar', label: 'Lịch đăng' }, { key: 'kenh', label: 'Các kênh' }, can('mkt.cost') && { key: 'nhap', label: 'Nhập chi phí' }].filter(Boolean) },
    all && { key: 'do', label: 'Đo lường', tabs: [{ key: 'pheu', label: 'Phễu, điểm nghẽn' }, { key: 'tq', label: 'Quảng cáo' }, { key: 'mau', label: 'Mẫu quảng cáo' }, { key: 'noidung', label: 'Nội dung' }, { key: 'media', label: 'Quay dựng, thiết kế' }, { key: 'hop', label: 'Họp tuần, bài học' }] },
    all && { key: 'dn', label: 'Đội ngũ', tabs: [{ key: 'congsuat', label: 'Công suất' }, { key: 'freelancer', label: 'Freelancer', badge: c.hire }] },
    all && { key: 'lich', label: 'Lịch hẹn', tabs: [{ key: 'appt', label: 'Lịch hẹn' }] },
  ].filter(Boolean)
  const keys = groups.flatMap(g => g.tabs.map(t => t.key)), want = OLD[params.get('tab')] ?? params.get('tab')
  const tab = keys.includes(want) ? want : boss ? 'dieuhanh' : 'toi', setTab = k => setParams({ tab: k })
  const actions = <>
    {SETTING[tab] && can('settings.update', 'mkt.settings') && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => navigate(`/cai-dat?trang=${SETTING[tab]}`)}><IconSettings size={16} />Cài đặt</Btn>}
    {tab === 'yeucau' && !inside && <Btn p onClick={() => setForm('yeucau')}><IconPlus size={16} />Nhờ Marketing</Btn>}
    {(tab === 'viec' || tab === 'calendar' || (tab === 'toi' && all)) && can('mkt.create') && <Btn p onClick={() => setForm('viec')}><IconPlus size={16} />Tạo việc</Btn>}
  </>
  const goPlan = (thang, muc) => setParams({ tab: 'kehoach', thang, ...(muc && { muc }) })
  // Nhập chi phí có ba phần: bảng theo ngày, chi phí khác, đối chiếu. Người chạy quảng cáo chỉ có phần đầu
  const part = can('mkt.plan') && ['khac', 'dc'].includes(params.get('phan')) ? params.get('phan') : ''
  const costTabs = can('mkt.plan') && <Seg label="Phần chi phí" value={part} onChange={phan => setParams({ tab: 'nhap', ...(params.get('thang') && { thang: params.get('thang') }), ...(phan && { phan }) })} options={[['', 'Quảng cáo theo ngày'], ['khac', 'Chi phí khác'], ['dc', 'Đối chiếu kế toán']]} />
  // Kho tư liệu: tư liệu Marketing, ảnh khách đã mua liệu trình, cặp trước sau khách đã cho đăng
  const khoXem = [['', 'Tư liệu'], can('photos.all') && ['khach', 'Ảnh khách'], can('photos.library', 'photos.approve') && ['cap', 'Cặp trước sau để đăng']].filter(Boolean), nhin = khoXem.some(x => x[0] === params.get('nhin')) ? params.get('nhin') : ''
  const khoTabs = khoXem.length > 1 && <div><Seg label="Xem trong kho" value={nhin} onChange={x => setParams({ tab: 'kho', ...(x && { nhin: x }) })} options={khoXem} /></div>
  if (want === 'anhkhach') return <Navigate to="/marketing?tab=kho&nhin=cap" replace />
  if (want === 'seeding') return <Navigate to="/seeding?tab=bai" replace />
  const accepting = form && typeof form === 'object'
  return (
    <Page title="Marketing" groups={groups} tab={tab} onTab={setTab} actions={actions}>
      {tab === 'kehoach' && <KeHoach />}
      {tab === 'cd' && <ChuongTrinh adding={prog} setAdding={setProg} goPlan={goPlan} />}
      {tab === 'nhap' && (part ? <ChiPhiKhac key={part} part={part} tabs={costTabs} /> : <NhapChiPhi tabs={costTabs} goPlan={can('mkt.plan') ? goPlan : undefined} />)}
      {tab === 'dieuhanh' && <DieuHanh go={setParams} />}
      {tab === 'muctieu' && <MucTieu goPlan={goPlan} />}
      {tab === 'pheu' && <Pheu />}
      {tab === 'tq' && <QuangCao />}
      {tab === 'mau' && <MauQuangCao />}
      {tab === 'noidung' && <NoiDung />}
      {tab === 'media' && <QuayDung />}
      {tab === 'hop' && <HopTuan go={setParams} />}
      {tab === 'toi' && <CuaToi />}
      {tab === 'viec' && <CongViec onNew={can('mkt.create') ? () => setForm('viec') : undefined} />}
      {tab === 'calendar' && <LichDang onNew={can('mkt.create') ? () => setForm('viec') : undefined} />}
      {tab === 'kenh' && <CacKenh />}
      {tab === 'lichquay' && <LichQuay />}
      {tab === 'kho' && (nhin === 'khach' ? <KhoAnh dau={khoTabs} /> : nhin === 'cap' ? <KhoMkt dau={khoTabs} moKho={tl => setParams({ tab: 'kho', tl })} /> : <KhoTuLieu dau={khoTabs} />)}
      {tab === 'freelancer' && <CongTacVien />}
      {tab === 'congsuat' && <CongSuat />}
      {tab === 'duyet' && <VongDuyet />}
      {tab === 'yeucau' && <YeuCau stamp={m.stamp} onOpenTask={m.show} onAccept={setForm} onChanged={m.refresh} creating={form === 'yeucau'} setCreating={v => setForm(v ? 'yeucau' : null)} />}
      {tab === 'appt' && <LichHen bp="mkt" />}
      {(form === 'viec' || accepting) && <NewTask request={accepting ? form : undefined} onClose={() => setForm(null)} />}
      {m.openId && <TaskDrawer key={m.openId} id={m.openId} onClose={() => m.show(null)} />}
    </Page>
  )
}

export default function MarketingPage() { return <MktProvider><Screen /></MktProvider> }
