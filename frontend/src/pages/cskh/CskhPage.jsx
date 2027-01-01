import { getCskhStats } from '../../api/cskh'
import { useCan } from '../../store/configStore'
import LichSuGoi from '../goi/LichSuGoi'
import ManGoi from '../goi/ManGoi'

const BASE = { is_customer: true }
const so = (s, lead) => [{ k: '', label: lead ? 'Tổng khách' : 'Khách của tôi', value: s.total }, { k: 'can', label: 'Cần liên hệ', value: s.can, tone: 'wa' }, { k: 'theo', label: 'Đang theo liệu trình', value: s.dang_theo, tone: 'bl' }, { k: 'kn', label: 'Khiếu nại', value: s.khieu_nai, tone: 'rd' }, { k: 'het', label: 'Sắp hết gói', value: s.sap_het, tone: 'wa' },
  { label: 'Lịch hẹn hôm nay', value: s.cham_soc_today }]

export default function CskhPage() {
  const can = useCan()
  return <ManGoi dept="cskh" title="CSKH" ten={['Khách của tôi', 'Tất cả khách']} base={BASE} laySo={getCskhStats} soOf={so} them={[can('care.call') && { key: 'goi', label: 'Lịch sử gọi', node: () => <LichSuGoi dept="cskh" /> }].filter(Boolean)} />
}
