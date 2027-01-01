import { Navigate, useSearchParams } from 'react-router-dom'
import { getPageStats } from '../../api/tele'
import { useCan } from '../../store/configStore'
import HoanSo from '../goi/HoanSo'
import LichSuGoi from '../goi/LichSuGoi'
import ManGoi from '../goi/ManGoi'
import { vnd } from '../lich/chung'

const BASE = {}
const so = s => [{ k: '', label: 'Tổng data', value: s.total }, { k: 'chua', label: 'Chưa gọi', value: s.chua_goi, tone: 'bl' }, { k: 'nong', label: 'Data nóng', value: s.nong, tone: 'rd' }, { k: 'hen', label: 'Đang hẹn gọi lại', value: s.dang_hen, tone: 'wa' }, { k: 'dat', label: 'Đã đặt lịch', value: s.da_dat, tone: 'ok' },
  ...(s.round1_value == null ? [] : [{ label: 'Đơn vòng 1', value: vnd(s.round1_value), tien: true }, { label: 'Đã thu vòng 1', value: vnd(s.round1_paid), tone: 'ok', tien: true }, { label: 'Còn nợ vòng 1', value: vnd(s.round1_debt), tone: s.round1_debt > 0 ? 'wa' : '', tien: true }])]

export default function TelePage() {
  const can = useCan(), [params] = useSearchParams()
  if (can('screen.truc') && (!can('screen.tele') || params.get('mode') === 'truc')) return <Navigate to="/truc-page" replace />      // Trực page đã là màn riêng
  const them = [can('leads.call') && { key: 'goi', label: 'Lịch sử gọi', node: () => <LichSuGoi dept="tele" /> }, can('leads.return') && { key: 'hoan', label: 'Hoàn số', node: ({ doi }) => <HoanSo onDem={doi} /> }].filter(Boolean)
  return <ManGoi dept="tele" title="Tele" ten={['Data của tôi', 'Tất cả data']} base={BASE} laySo={getPageStats} soOf={so} them={them} demThem={d => ({ hoan: d.returns })} />
}
