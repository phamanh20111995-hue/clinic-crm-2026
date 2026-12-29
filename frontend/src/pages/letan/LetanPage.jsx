import { useSearchParams } from 'react-router-dom'
import { Page } from '../../components/khung'
import LichHen from '../lich/LichHen'

const TABS = [{ key: 'homnay', label: 'Lịch hẹn' }, { key: 'phong', label: 'Phòng & Nhân sự' }]
export default function LetanPage() {
  const [params, setParams] = useSearchParams(), tab = params.get('tab') === 'phong' ? 'phong' : 'homnay'
  return <Page title="Lễ tân" groups={[{ key: 'lt', label: 'Lễ tân', tabs: TABS }]} tab={tab} onTab={k => setParams({ tab: k })}><LichHen key={tab} bp="ltan" man={tab === 'phong' ? 'phong' : 'lich'} /></Page>
}
