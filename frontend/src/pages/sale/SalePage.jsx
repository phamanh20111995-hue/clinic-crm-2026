import { getSaleStats } from '../../api/sale'
import { useCan } from '../../store/configStore'
import LichSuGoi from '../goi/LichSuGoi'
import ManGoi from '../goi/ManGoi'
import { vnd } from '../lich/chung'
import CongNoTab from './tabs/CongNoTab'
import KhoanThuTab from './tabs/KhoanThuTab'

const BASE = { man: 'sale' }
const so = (s, lead) => [{ k: '', label: lead ? 'Tổng khách' : 'Khách của tôi', value: s.total }, { k: 'cho', label: 'Sắp tư vấn', value: s.cho, tone: 'bl' }, { k: 'cc', label: 'Chưa chốt', value: s.cc, tone: 'wa' }, { k: 'don', label: 'Đơn chưa duyệt', value: s.don, tone: 'vi' }, { k: 'mua', label: 'Đã mua', value: s.mua, tone: 'ok' },
  ...(s.revenue_month == null ? [] : [{ label: 'Doanh thu tháng', value: vnd(s.revenue_month), tien: true }, { label: 'Đã thu', value: vnd(s.paid), tone: 'ok', tien: true }, { label: 'Còn nợ', value: vnd(s.debt), tone: s.debt > 0 ? 'wa' : '', tien: true }])]

export default function SalePage() {
  const can = useCan()
  const them = [can('customers.view_debt') && { key: 'congno', label: 'Công nợ, thu nợ', node: ({ doi }) => <CongNoTab onDoi={doi} /> }, can('payments.create') && { key: 'khoanthu', label: 'Khoản thu của tôi', node: () => <KhoanThuTab /> }, can('sale.call') && { key: 'goi', label: 'Lịch sử gọi', node: () => <LichSuGoi dept="sale" /> }].filter(Boolean)
  return <ManGoi dept="sale" title="Sale" ten={['Khách của tôi', 'Tất cả khách']} base={BASE} laySo={getSaleStats} soOf={so} them={them} />
}
