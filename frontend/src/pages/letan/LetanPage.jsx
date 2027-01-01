import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Btn, Page } from '../../components/khung'
import { useCan } from '../../store/configStore'
import HomNay from '../anh/HomNay'
import GhiKhieuNai from '../khieunai/GhiKhieuNai'
import LichHen from '../lich/LichHen'

const TABS = [{ key: 'homnay', label: 'Lịch hẹn' }, { key: 'phong', label: 'Phòng & Nhân sự' }], ANH = { key: 'anh', label: 'Ảnh hôm nay' }
export default function LetanPage() {
  const [params, setParams] = useSearchParams(), can = useCan(), [ghi, setGhi] = useState(false), anh = can('customers.photos'), t = params.get('tab'), tab = t === 'phong' || (t === 'anh' && anh) ? t : 'homnay'
  return <Page title="Lễ tân" groups={[{ key: 'lt', label: 'Lễ tân', tabs: anh ? [...TABS, ANH] : TABS }]} tab={tab} onTab={k => setParams({ tab: k })} actions={can('complaints.create') && <Btn onClick={() => setGhi(true)}>Ghi khiếu nại</Btn>}>{tab === 'anh' ? <HomNay tu="ltan" canXoa={can('photos.delete')} /> : <LichHen key={tab} bp="ltan" man={tab === 'phong' ? 'phong' : 'lich'} />}{ghi && <GhiKhieuNai onClose={() => setGhi(false)} />}</Page>
}
