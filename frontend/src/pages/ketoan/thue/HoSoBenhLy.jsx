/* Đơn có dịch vụ chữa bệnh: đủ giấy tờ thì mới được xếp vào nhóm không chịu thuế khi thuế kiểm tra. */
import { useState } from 'react'
import { getMedicalFiles } from '../../../api/payments'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Failed, Kpis, Loading, Search, Seg, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { Bang, Khach, co, mang, ngayVN, useTai } from '../chung'

const MUC = [['cccd', 'CCCD'], ['photos', 'Ảnh trước, sau'], ['signed', 'Phiếu đã ký'], ['invoice', 'Hoá đơn']], dem = r => MUC.filter(([k]) => r[k]).length
export default function HoSoBenhLy() {
  const t = useTimeRange('kt-hoso', { def: 'mo' }), [st, setSt] = useState(''), [q, setQ] = useState(''), [d, tai, hong] = useTai(() => getMedicalFiles(t.params).then(mang), JSON.stringify(t.params))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const du = d.filter(r => dem(r) === 4), rows = (st === 'du' ? du : st === 'thieu' ? d.filter(r => dem(r) < 4) : d).filter(r => co(q, r.customer_name, r.contract_no, r.names))
  const cot = [{ key: 'kh', label: 'Khách hàng', lock: true, sort: r => r.customer_name, render: r => <Khach id={r.customer_id} ten={r.customer_name} tab="tongquan" /> }, { key: 'ma', label: 'Mã đơn', sort: r => r.contract_no, render: r => <OrderNo id={r.id} no={r.contract_no} /> }, { key: 'ngay', label: 'Ngày duyệt', sort: r => r.date, x: r => ngayVN(r.date), render: r => ngayVN(r.date) }, { key: 'dv', label: 'Dịch vụ chữa bệnh', min: 180, x: r => r.names, render: r => r.names }, ...MUC.map(([k, l]) => ({ key: k, label: l, sort: r => (r[k] ? 1 : 0), x: r => (r[k] ? 'Có' : 'Thiếu'), render: r => <Tag plain tone={r[k] ? 'ok' : 'rd'}>{r[k] ? 'Có' : 'Thiếu'}</Tag> })), { key: 'st', label: 'Tình trạng', sort: dem, x: r => `${dem(r)}/4`, render: r => (dem(r) === 4 ? <Tag tone="ok">Đủ</Tag> : `Có ${dem(r)} trên 4`) }]
  return <Body>
    <Kpis items={[{ label: 'Đơn chữa bệnh', value: d.length, onClick: () => setSt('') }, { label: 'Đủ hồ sơ', value: du.length, tone: du.length ? 'ok' : '', onClick: () => setSt('du') }, { label: 'Còn thiếu', value: d.length - du.length, tone: d.length > du.length ? 'rd' : '', onClick: () => setSt('thieu') }]} />
    <div className="kh-fx"><Seg label="Tình trạng" value={st} onChange={setSt} options={[['', 'Tất cả'], ['thieu', 'Còn thiếu'], ['du', 'Đủ']]} /><Search value={q} onChange={setQ} placeholder="Tìm khách, mã đơn, dịch vụ" /><TimeFilter t={t} /></div>
    <Bang ten="ho-so-benh-ly" sort="st" columns={cot} rows={rows} empty={d.length ? 'Không có đơn nào khớp.' : 'Không có đơn nào thuộc nhóm Chữa bệnh. Xếp nhóm cho dịch vụ ở Cài đặt, Thuế, nhóm thuế.'} />
  </Body>
}
