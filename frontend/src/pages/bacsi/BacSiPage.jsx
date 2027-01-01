import { useSearchParams } from 'react-router-dom'
import { Page } from '../../components/khung'
import { useCan } from '../../store/configStore'
import HomNay from '../anh/HomNay'
import LichHen from '../lich/LichHen'

const TABS = [{ key: 'lich', label: 'Lịch hẹn' }, { key: 'phong', label: 'Phòng & Nhân sự' }], ANH = { key: 'anh', label: 'Ảnh hôm nay' }
/** Bác sĩ, KTV: cùng màn Lịch hẹn, máy chủ chỉ trả khách của mình; thẻ có buổi thứ mấy, dị ứng, ghi chú lần trước, không có tiền. */
export default function BacSiPage() {
  const [params, setParams] = useSearchParams(), can = useCan(), anh = can('customers.photos'), t = params.get('tab'), tab = t === 'phong' || (t === 'anh' && anh) ? t : 'lich'
  return <Page title="Bác sĩ / KTV" groups={[{ key: 'bs', label: 'Bác sĩ / KTV', tabs: anh ? [...TABS, ANH] : TABS }]} tab={tab} onTab={k => setParams({ tab: k })}>{tab === 'anh' ? <HomNay tu="bs" canXoa={can('photos.delete')} /> : <LichHen key={tab} bp="bs" man={tab} />}</Page>
}
