import { useState, useEffect, useCallback } from 'react'
import { getAuditLog } from '../../api/cauhinh'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Head, Loading, LoadError } from './ui'

const ACTION = {
  'photo.view': 'Ảnh khách: xem kho', 'photo.download': 'Ảnh khách: tải xuống', 'photo.edit': 'Ảnh khách: sửa', 'photo.delete': 'Ảnh khách: xoá', 'photo.restore': 'Ảnh khách: khôi phục', 'photo.assign': 'Ảnh khách: gắn khách', 'photo.move': 'Ảnh khách: chuyển khách', 'photo.consent': 'Ảnh khách: ký đồng ý', 'photo.revoke': 'Ảnh khách: rút lại đồng ý', 'photo.ask': 'Ảnh khách: Marketing dùng', 'photo.publish': 'Ảnh khách: vào Kho tư liệu', 'photo.reject': 'Ảnh khách: không duyệt', 'photo.pull': 'Ảnh khách: gỡ khỏi kho', 'photo.set': 'Ảnh khách: đổi bộ góc',
  'kpi.goal': 'Đặt chỉ tiêu, mục tiêu',
  'stock.entry': 'Kho: lập phiếu', 'stock.edit': 'Kho: sửa phiếu', 'stock.undo': 'Kho: hoàn tác phiếu', 'stock.approve': 'Kho: duyệt phiếu', 'stock.reject': 'Kho: không duyệt phiếu', 'stock.withdraw': 'Kho: rút phiếu', 'stock.receive': 'Kho: nhận hàng chuyển', 'stock.file': 'Kho: đính kèm file',
  'stock.count': 'Kiểm kho: bắt đầu', 'stock.count_send': 'Kiểm kho: gửi', 'stock.count_approve': 'Kiểm kho: duyệt', 'stock.count_reject': 'Kiểm kho: yêu cầu đếm lại', 'stock.count_withdraw': 'Kiểm kho: huỷ phiếu', 'visit.material': 'Buổi khám: sửa vật tư', 'visit.make_up': 'Kho: trừ bù vật tư', 'service.material': 'Định mức vật tư',
  'product.create': 'Hàng hoá: thêm', 'product.edit': 'Hàng hoá: sửa', 'product.delete': 'Hàng hoá: xoá', 'supplier.create': 'Nhà cung cấp: thêm', 'supplier.edit': 'Nhà cung cấp: sửa', 'supplier.pay': 'Nhà cung cấp: ghi đã trả',
  'payment.edit': 'Sửa lần thu', 'deposit.edit': 'Sửa phiếu cọc', 'contract.create': 'Tạo đơn', 'contract.edit': 'Sửa đơn', 'contract.submit': 'Gửi duyệt đơn', 'contract.approve': 'Duyệt đơn', 'contract.reject': 'Từ chối đơn', 'contract.deliver': 'Giao hàng', 'contract.delete': 'Xoá đơn nháp', 'contract.cancel': 'Huỷ đơn', 'payment.void': 'Huỷ phiếu thu', 'cash_recon.recalc': 'Tính lại đối soát két', 'session.adjust': 'Đề nghị điều chỉnh buổi', 'session.adjust_approve': 'Duyệt điều chỉnh buổi', 'session.adjust_reject': 'Từ chối điều chỉnh buổi', 'appointment.create': 'Lịch hẹn: đặt', 'appointment.edit': 'Lịch hẹn: sửa', 'appointment.status': 'Lịch hẹn: đổi trạng thái', 'appointment.reopen': 'Lịch hẹn: mở lại lượt đã về', 'service.booking': 'Dịch vụ: số phút, máy, thông số', 'visit.line': 'Buổi khám: dịch vụ trong buổi', 'health.edit': 'Khách: sửa tiền sử',
  'setting.update': 'Sửa cài đặt', 'setting.reset': 'Bỏ cài riêng', 'catalog.create': 'Thêm danh mục', 'catalog.update': 'Sửa danh mục', 'catalog.delete': 'Xoá danh mục',
  'flow.update': 'Sửa luồng duyệt', 'role.update': 'Sửa phân quyền', 'role.create': 'Thêm vai', 'role.rename': 'Đổi tên vai', 'role.delete': 'Xoá vai', 'shift.update': 'Sửa ca làm', 'care_rule.update': 'Sửa nhịp chăm sóc', 'care_rule.delete': 'Bỏ nhịp riêng',
  'user.create': 'Tài khoản: tạo', 'user.update': 'Tài khoản: sửa', 'user.give': 'Tài khoản: giao vị trí', 'user.link': 'Tài khoản: tạo link', 'user.password': 'Tài khoản: đặt mật khẩu', 'user.lock': 'Tài khoản: khoá', 'user.unlock': 'Tài khoản: mở lại', 'user.delete': 'Tài khoản: xoá', 'user.blocked': 'Tài khoản: tạm chặn vì nhập sai',
  'mkt.create': 'Marketing: tạo việc', 'mkt.start': 'Marketing: bắt đầu việc', 'mkt.step': 'Marketing: chuyển bước', 'mkt.back': 'Marketing: trả lại', 'mkt.assign': 'Marketing: giao người', 'mkt.due': 'Marketing: đổi ngày đăng', 'mkt.edit': 'Marketing: sửa việc', 'mkt.version': 'Marketing: nộp bản', 'mkt.consent': 'Marketing: đồng ý dùng ảnh', 'mkt.cancel': 'Marketing: huỷ việc', 'mkt.reopen': 'Marketing: mở lại việc',
  'customer.program': 'Khách: đổi chương trình', 'mkt.program.create': 'Marketing: thêm chương trình', 'mkt.program.edit': 'Marketing: sửa chương trình', 'mkt.program.delete': 'Marketing: xoá chương trình', 'mkt.cost': 'Marketing: nhập chi phí', 'mkt.plan.create': 'Kế hoạch tháng: lập', 'mkt.plan.edit': 'Kế hoạch tháng: đặt cho chương trình', 'mkt.plan.submit': 'Kế hoạch tháng: gửi duyệt', 'mkt.plan.pull': 'Kế hoạch tháng: rút về', 'mkt.plan.approve': 'Kế hoạch tháng: duyệt', 'mkt.plan.back': 'Kế hoạch tháng: trả lại', 'mkt.plan.delete': 'Kế hoạch tháng: bỏ nháp',
  'mkt.asset.create': 'Kho tư liệu: thêm', 'mkt.asset.edit': 'Kho tư liệu: sửa', 'mkt.asset.approve': 'Kho tư liệu: duyệt câu trả lời', 'mkt.asset.delete': 'Kho tư liệu: xoá', 'mkt.seed.chat': 'Seeding: khách nhắn', 'mkt.seed.lead': 'Seeding: tạo khách', 'mkt.seed.create': 'Seeding: tạo bài', 'mkt.seed.edit': 'Seeding: sửa bài', 'mkt.seed.step': 'Seeding: chuyển bước', 'mkt.seed.delete': 'Seeding: xoá bài', 'mkt.seed.list': 'Seeding: nhóm, tài khoản', 'mkt.hire.person': 'Cộng tác viên: thông tin', 'mkt.hire.create': 'Cộng tác viên: giao việc', 'mkt.hire.edit': 'Cộng tác viên: sửa việc', 'mkt.hire.step': 'Cộng tác viên: nghiệm thu, tiền công',
  'mkt.import': 'Quảng cáo: nhập từ file', 'mkt.post.import': 'Số bài đăng: nhập từ file', 'mkt.post.undo': 'Số bài đăng: bỏ lần nhập', 'mkt.channel.number': 'Các kênh: số riêng của kênh', 'mkt.import.undo': 'Quảng cáo: bỏ lần nhập file', 'mkt.campaign.assign': 'Quảng cáo: gom chiến dịch', 'mkt.rule.create': 'Quy tắc gom: thêm', 'mkt.rule.edit': 'Quy tắc gom: sửa', 'mkt.rule.delete': 'Quy tắc gom: xoá', 'connect.add': 'Kết nối: thêm', 'connect.edit': 'Kết nối: sửa', 'connect.pause': 'Kết nối: tạm dừng', 'connect.resume': 'Kết nối: chạy lại', 'connect.off': 'Kết nối: ngắt',
  'mkt.ad.create': 'Mẫu quảng cáo: thêm', 'mkt.ad.edit': 'Mẫu quảng cáo: sửa', 'mkt.ad.delete': 'Mẫu quảng cáo: xoá', 'mkt.program.stop': 'Marketing: ngưng chương trình', 'mkt.decision.create': 'Họp tuần: thêm việc', 'mkt.decision.edit': 'Họp tuần: sửa việc', 'mkt.decision.done': 'Họp tuần: xong việc', 'mkt.decision.delete': 'Họp tuần: xoá việc', 'mkt.lesson.create': 'Bài học: thêm', 'mkt.lesson.edit': 'Bài học: sửa', 'mkt.lesson.delete': 'Bài học: xoá',
  'inbox.add': 'Trực page: thêm khách nhắn', 'inbox.edit': 'Trực page: sửa hội thoại', 'inbox.step': 'Trực page: thao tác', 'inbox.lead': 'Trực page: tạo khách', 'inbox.delete': 'Trực page: xoá hội thoại',
  'mkt.request.create': 'Yêu cầu: gửi', 'mkt.request.edit': 'Yêu cầu: sửa', 'mkt.request.withdraw': 'Yêu cầu: rút', 'mkt.request.score': 'Yêu cầu: chấm điểm', 'mkt.request.later': 'Yêu cầu: để sau', 'mkt.request.new': 'Yêu cầu: xét lại', 'mkt.request.reject': 'Yêu cầu: từ chối', 'mkt.request.accept': 'Yêu cầu: nhận',
}
export const FIELD = {
  value: 'Giá trị',
  lines: 'Hàng trong phiếu', total_cost: 'Tổng tiền', supplier: 'Nhà cung cấp', material: 'Vật tư', sku: 'Mã hàng', barcode: 'Mã vạch', unit: 'Đơn vị tính', pack_unit: 'Đơn vị lớn', pack_size: 'Quy đổi', category: 'Nhóm', sell_price: 'Giá bán', min_stock: 'Tối thiểu', min_by: 'Tối thiểu từng cơ sở', track_lot: 'Theo dõi lô', is_prescription: 'Thuốc kê đơn', tax_group: 'Nhóm thuế', tax_code: 'Mã số thuế', bank: 'Tài khoản',
  scheduled_at: 'Giờ hẹn', minutes: 'Số phút', services: 'Dịch vụ', visit_type: 'Loại lượt', room: 'Phòng tư vấn', treatment_room: 'Phòng điều trị', doctor: 'BS tư vấn', bs_dieu_tri: 'BS điều trị', ktv: 'KTV', sale: 'Sale', machines: 'Máy', params: 'Ô thông số', aftercare: 'Hướng dẫn tại nhà', notes: 'Ghi chú', treatment_course_ids: 'Gói trừ buổi',
  clinic_id: 'Cơ sở', start: 'Từ ngày', end: 'Đến ngày', service_id: 'Dịch vụ', doctor_id: 'Bác sĩ', long_term: 'Lâu dài',
  so_sach: 'Sổ sách', lech: 'Lệch két', total: 'Tổng', final_amount: 'Tổng đơn', amount: 'Số tiền', cash_amount: 'Tiền mặt', transfer_amount: 'Chuyển khoản', received_at: 'Ngày nhận', note: 'Ghi chú', reason: 'Lý do', method: 'Hình thức',
  verify_status: 'Xác nhận', verify_note: 'Ghi chú xác nhận', so_phieu: 'Số phiếu', nguoi_nhan_id: 'Người nhận', status: 'Trạng thái',
  title: 'Tên', start_time: 'Bắt đầu', end_time: 'Kết thúc', allowed_late_minutes: 'Cho phép muộn (phút)',
  need: 'Yêu cầu', sizes: 'Kích thước', pics: 'Số ảnh', length: 'Thời lượng', want: 'Muốn khách làm gì', must: 'Bắt buộc có', avoid: 'Không được có', caption: 'Chữ đăng kèm', refs: 'Bài tham khảo', shots: 'Nội dung chi tiết',
  program: 'Chương trình', brief: 'Đề bài', due: 'Ngày đăng', channels: 'Kênh', pillar: 'Trụ cột', stage: 'Giai đoạn khách', time: 'Giờ đăng', medical: 'Có chuyên môn', has_customer: 'Có ảnh khách', type: 'Loại việc', need_by: 'Cần trước', why: 'Vì sao cần', impact: 'Tác động', urgent: 'Độ gấp',
  user: 'Người phụ trách', name: 'Tên', color: 'Màu', order: 'Thứ tự', is_active: 'Đang dùng', data: 'Nội dung', care_days: 'Hỏi thăm', rebook_days: 'Nhắc đặt lịch', risk_days: 'Nguy cơ rơi',
}
const VALUE = { vay_tieu_dung: 'chờ giải ngân', the_tin_dung: 'về ngay', cho_xac_nhan: 'chờ xác nhận', da_xac_nhan: 'đã xác nhận', lech: 'lệch', done: 'Hoàn thành', confirmed: 'Đã đến', waiting_consult: 'Chờ tư vấn', waiting_treat: 'Chờ điều trị', in_progress: 'Đang điều trị', consulting: 'Đang tư vấn', pending: 'Đã đặt', cancelled: 'Đã huỷ', chua_chot: 'Chưa chốt', cash: 'tiền mặt', transfer: 'chuyển khoản', card: 'thẻ, QR', installment: 'trả góp', submitted: 'đã gửi duyệt', approved: 'đã duyệt', approved_paid: 'duyệt và thu đủ',
 none: 'không', year: 'mỗi năm', month: 'mỗi tháng', day: 'mỗi ngày', cho: 'đang chờ', phong: 'đang trong phòng', qua_gio: 'quá giờ hẹn', cam: 'chữ cam', do: 'chữ đỏ', nhay: 'đỏ nhấp nháy' }
const SCOPE = { mine: 'của mình', team: 'nhóm mình', all: 'tất cả' }
const SUB = { detail: 'nội dung chi tiết', size_anh: 'cỡ ảnh', size_canh: 'cỡ video', sources: 'nguồn khách', need: 'bắt buộc', cols: 'cột nhập', steps: 'quy trình', members: 'người', default: 'giao mặc định', roles: 'vai', target: 'chỉ tiêu', aud: 'đối tượng', pain: 'điều khách lo', msg: 'thông điệp', proof: 'bằng chứng', cta: 'lời mời', bank: 'ngân hàng', number: 'số tài khoản', owner: 'chủ tài khoản', prefix: 'tiền tố', date: 'thời gian', reset: 'đếm lại', digits: 'chữ số', from: 'tính khi', minutes: 'phút', level: 'mức', message: 'lời nhắc', clinic: 'cơ sở', treat: 'là lượt điều trị', queue: 'còn phải gọi', type: 'tiền về', days: 'số ngày chờ', skip: 'ngày không chuyển',
  self: 'giảm trừ bản thân', dependent: 'người phụ thuộc', brackets: 'biểu thuế', bhxh: 'BHXH', bhyt: 'BHYT', bhtn: 'BHTN', cap: 'trần BHXH, BHYT', cap_bhtn: 'trần BHTN', law: 'văn bản' }
const DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']

export function show(v, key) {
  if (key === 'salary.late_mode') return { off: 'không trừ', personal: 'chỉ mức riêng', all: 'trừ mọi người' }[v]
  if (key === 'appt.hours' || key === 'inbox.hours') return `${v[0]}:00 đến ${v[1]}:00`
  if (key === 'appt.week') return DAYS.flatMap((d, i) => (i in v ? [`${d} ${v[i] ? v[i].join(' đến ') : 'không nhận'}`] : [])).join(', ') || 'theo giờ mở cửa'
  if (key === 'appt.conflict') return { warn: 'chỉ cảnh báo', block: 'không cho lưu', manager: 'chỉ Quản lý lưu' }[v]
  if (key === 'appt.capacity') return { auto: 'theo giường, người trực', fixed: 'số cố định', none: 'không giới hạn' }[v]
  if (key === 'mkt.work_am' || key === 'mkt.work_pm') return v.join(' đến ')
  if (key === 'salary.days_off' || key === 'skip' || key === 'mkt.work_off') return v.length ? v.map(d => DAYS[d]).join(', ') : 'không có'
  if (key === 'steps') return v.map(x => `${x.name} (${show(x.time ?? x.days)} ${x.unit === 'gio' ? 'giờ' : 'ngày'}${x.src ? ', cần tư liệu gốc' : ''})`).join(', ')
  if (key === 'default') return v ? 'đã chọn' : 'không'
  if (key === 'members') return v.length ? `${v.length} người` : 'theo vai'
  if (v === null || v === undefined || v === '') return '(trống)'
  if (v === true) return 'bật'
  if (v in SCOPE) return SCOPE[v]
  if (v === false) return 'tắt'
  if (typeof v === 'number') return v.toLocaleString('vi-VN')
  if (Array.isArray(v)) return v.length ? v.map(x => (Array.isArray(x) ? `${x[0] === null ? 'còn lại' : `đến ${show(x[0])}`}: ${show(x[1])}` : show(x))).join('; ') : 'theo mặc định'
  if (typeof v === 'object') return Object.entries(v).filter(([, x]) => x !== null && x !== '').map(([k, x]) => `${SUB[k] ?? k} ${show(x, k)}`).join(', ')
  return VALUE[v] ?? v
}

export default function NhatKyPage() {
  const [filter, setFilter] = useState({ action: '' })
  const t = useTimeRange('nhatky', { def: 'd7' })
  const [page, setPage] = useState(1)
  useEffect(() => setPage(1), [t])
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const load = useCallback(() => {
    setFailed(false)
    const params = Object.fromEntries(Object.entries({ ...filter, ...t.params, page }).filter(([, v]) => v))
    getAuditLog(params).then(r => setData(r.data)).catch(() => setFailed(true))
  }, [filter, page, t])
  useEffect(load, [load])
  const change = (p) => { setPage(1); setFilter(f => ({ ...f, ...p })) }
  const pages = data ? Math.max(1, Math.ceil(data.count / 20)) : 1

  return (
    <>
      <Head title="Nhật ký thao tác" />
      <div className="cd-bar">
        <select className="cd-in" aria-label="Loại việc" value={filter.action} onChange={e => change({ action: e.target.value })}><option value="">Mọi việc</option>{Object.entries(ACTION).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <TimeFilter t={t} />
      </div>
      {failed ? <LoadError onRetry={load} /> : !data ? <Loading /> : <>
        <div className="cd-tw"><table>
          <thead><tr><th>Lúc</th><th>Người làm</th><th>Việc</th><th>Chi tiết</th></tr></thead>
          <tbody>{data.results.map(r => (
            <tr key={r.id}>
              <td style={{ whiteSpace: 'nowrap' }}>{new Date(r.created_at).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })}</td>
              <td>{r.actor_name || 'Hệ thống'}</td><td style={{ whiteSpace: 'nowrap' }}>{ACTION[r.action] ?? r.action}</td>
              <td>{r.summary}{Object.entries(r.changes).map(([k, [a, b]]) => <div key={k} className="cd-sm"><span className="cd-mut">{FIELD[k] ? `${FIELD[k]}: ` : (k.includes(': ') || r.action.startsWith('user.') || /^\d\d\/\d\d /.test(k)) ? `${k}: ` : ''}{show(a, k)} → </span>{show(b, k)}</div>)}</td>
            </tr>))}</tbody>
        </table>{!data.results.length && <div className="cd-em">Chưa có thao tác nào khớp.</div>}</div>
        <div className="cd-save" style={{ marginTop: 10, boxShadow: 'none' }}><span className="cd-mut">{data.count} dòng</span>
          <button className="cd-btn s cd-r" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>Trước</button><span>Trang {page} / {pages}</span>
          <button className="cd-btn s" disabled={page >= pages} onClick={() => setPage(p => p + 1)}>Tiếp</button></div>
      </>}
    </>
  )
}
