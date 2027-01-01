/* Khung chung của ba màn Tele, Sale, CSKH: Việc hôm nay, khách, lịch hẹn và các tab riêng của từng bộ phận. */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { IconPhone, IconPlus, IconSettings } from '@tabler/icons-react'
import { getViec } from '../../api/calls'
import { Body, Btn, Page } from '../../components/khung'
import { useCan, useScope } from '../../store/configStore'
import CustomerFormModal from '../customers/CustomerFormModal'
import LichHen from '../lich/LichHen'
import ChotHDModal from '../sale/modals/ChotHDModal'
import BangKhach from './BangKhach'
import ViecHomNay, { QUYEN } from './ViecHomNay'

/** laySo: hàm tải số đầu màn. soOf(số) → [{k, label, value, tone, tien}]. them: tab riêng [{key, label, badge, node}]. */
export default function ManGoi({ dept, title, ten, base, laySo, soOf, them = [], demThem }) {
  const can = useCan(), nav = useNavigate(), sc = useScope(QUYEN[dept]), lead = ['team', 'all'].includes(sc), [params, setParams] = useSearchParams()
  const [dem, setDem] = useState({ count: 0 }), [so, setSo] = useState(null), [lai, setLai] = useState(0), [hop, setHop] = useState(null)
  const taiSo = useCallback(() => { laySo().then(r => setSo(r.data)).catch(() => {}) }, [laySo]), taiDem = useCallback(() => { if (sc) getViec(dept).then(r => setDem(r.data)).catch(() => {}) }, [dept, sc])
  useEffect(() => { taiSo() }, [taiSo]); useEffect(() => { taiDem() }, [taiDem])
  const doi = () => { taiSo(); taiDem() }
  const tabs = [sc && { key: 'viec', label: 'Việc hôm nay', badge: dem.count }, { key: 'khach', label: lead || !sc ? ten[1] : ten[0] }, can('appointments.read') && { key: 'lich', label: 'Lịch hẹn' }, ...them.map(({ node, ...x }) => ({ ...x, badge: x.badge ?? demThem?.(dem)?.[x.key] }))].filter(Boolean)
  const cu = { queue: 'viec', my_work: 'viec', hangcho: 'khach', hd: 'khach' }[params.get('tab')] ?? params.get('tab'), tab = tabs.some(t => t.key === cu) ? cu : tabs[0].key
  const di = k => setParams({ tab: k })
  const actions = <>
    {can('settings.update') && ['viec', 'khach', 'khieunai'].includes(tab) && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => nav(`/cai-dat?trang=${tab === 'khieunai' ? 'khieu-nai' : 'goi-khach'}`)}><IconSettings size={16} />Cài đặt</Btn>}
    {dept === 'tele' && can('customers.create') && tab !== 'lich' && <Btn onClick={() => setHop('moi')}><IconPlus size={16} />Nhập data mới</Btn>}
    {dept !== 'tele' && can('contracts.create') && ['viec', 'khach', 'goi'].includes(tab) && <Btn onClick={() => setHop('don')}><IconPlus size={16} />Tạo hoá đơn</Btn>}
    {tab === 'khach' && dem.count > 0 && <Btn p onClick={() => di('viec')}><IconPhone size={16} />Gọi lần lượt {dem.count} khách</Btn>}</>
  return <Page title={title} groups={[{ key: dept, label: title, tabs }]} tab={tab} onTab={di} actions={actions}>
    {tab === 'viec' && <ViecHomNay key={`v${lai}`} dept={dept} onDem={x => { setDem(x); taiSo() }} />}
    {tab === 'khach' && <Body><BangKhach bp={dept} base={base} lai={lai} onDoi={doi} so={so && soOf(so, lead)} /></Body>}
    {tab === 'lich' && <LichHen bp={dept} />}
    {them.find(x => x.key === tab)?.node({ doi })}
    {hop === 'moi' && <CustomerFormModal onClose={() => setHop(null)} onSaved={() => { setLai(n => n + 1); doi() }} />}
    {hop === 'don' && <ChotHDModal onClose={() => setHop(null)} onDone={() => { setLai(n => n + 1); doi() }} />}
  </Page>
}
