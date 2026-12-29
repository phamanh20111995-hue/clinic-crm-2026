import { useSearchParams } from 'react-router-dom'
import { Page } from '../../components/khung'
import LichHen from '../lich/LichHen'

const TABS = [{ key: 'lich', label: 'Lịch hẹn' }, { key: 'phong', label: 'Phòng & Nhân sự' }]
/** Bác sĩ, KTV: cùng màn Lịch hẹn, máy chủ chỉ trả khách của mình; thẻ có buổi thứ mấy, dị ứng, ghi chú lần trước, không có tiền. */
export default function BacSiPage() {
  const [params, setParams] = useSearchParams(), tab = params.get('tab') === 'phong' ? 'phong' : 'lich'
  return <Page title="Bác sĩ / KTV" groups={[{ key: 'bs', label: 'Bác sĩ / KTV', tabs: TABS }]} tab={tab} onTab={k => setParams({ tab: k })}><LichHen key={tab} bp="bs" man={tab} /></Page>
}
