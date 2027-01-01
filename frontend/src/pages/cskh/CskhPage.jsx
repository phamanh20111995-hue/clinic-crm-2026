import { getCskhStats } from '../../api/cskh'
import { useEffect, useState } from 'react'
import { getDsKN } from '../../api/khieunai'
import { useCan, useScope } from '../../store/configStore'
import KhieuNai from '../khieunai/KhieuNai'
import ThongKe from '../khieunai/ThongKe'
import LichSuGoi from '../goi/LichSuGoi'
import ManGoi from '../goi/ManGoi'

const BASE = { is_customer: true }
const so = (s, lead) => [{ k: '', label: lead ? 'Tổng khách' : 'Khách của tôi', value: s.total }, { k: 'can', label: 'Cần liên hệ', value: s.can, tone: 'wa' }, { k: 'theo', label: 'Đang theo liệu trình', value: s.dang_theo, tone: 'bl' }, { k: 'kn', label: 'Khiếu nại', value: s.khieu_nai, tone: 'rd' }, { k: 'het', label: 'Sắp hết gói', value: s.sap_het, tone: 'wa' },
  { label: 'Lịch hẹn hôm nay', value: s.cham_soc_today }]

export default function CskhPage() {
  const can = useCan(), xem = !!useScope('complaints.read'), [kn, setKn] = useState(0), dem = c => setKn(c.moi + c.dang)
  useEffect(() => { if (xem) getDsKN({ status: 'moi', from: '2000-01-01', to: '2000-01-01' }).then(r => dem(r.data.counts)).catch(() => {}) }, [xem])
  return <ManGoi dept="cskh" title="CSKH" ten={['Khách của tôi', 'Tất cả khách']} base={BASE} laySo={getCskhStats} soOf={so} them={[xem && { key: 'khieunai', label: 'Khiếu nại', badge: kn, node: () => <KhieuNai onDem={dem} /> }, can('complaints.stats') && { key: 'thongke', label: 'Thống kê khiếu nại', node: () => <ThongKe /> }, can('care.call') && { key: 'goi', label: 'Lịch sử gọi', node: () => <LichSuGoi dept="cskh" /> }].filter(Boolean)} />
}
