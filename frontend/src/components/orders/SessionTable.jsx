import './order.css'
import { day } from './orderStatus'

/** Lịch sử buổi: mỗi lần cộng, trừ một dòng. Chỉ xem. */
export default function SessionTable({ entries, showOrder }) {
  if (!entries.length) return <div className="od-em">Chưa có dòng nào. Buổi vào sổ khi đơn được gửi duyệt.</div>
  return (
    <div className="od-tw"><table>
      <thead><tr><th>Ngày</th>{showOrder && <th>Đơn</th>}<th>Dịch vụ</th><th>Loại</th><th className="n">Trước</th><th className="n">Thay đổi</th><th className="n">Sau</th><th>Chứng từ</th><th>Người</th><th>Lý do</th></tr></thead>
      <tbody>{entries.map(e => (
        <tr key={e.id}>
          <td className="nw">{day(e.date)}</td>{showOrder && <td className="nw">{e.contract_no}</td>}<td>{e.service_name}</td><td className="nw">{e.kind_display}</td>
          <td className="n">{e.before}</td><td className="n" style={{ fontWeight: 700, color: e.change < 0 ? '#b91c1c' : '#15803d' }}>{e.change > 0 ? '+' : '−'}{Math.abs(e.change)}</td><td className="n">{e.after}</td>
          <td className="nw">{e.doc}</td><td>{e.actor_name}</td><td>{e.reason}</td>
        </tr>))}</tbody>
    </table></div>
  )
}
