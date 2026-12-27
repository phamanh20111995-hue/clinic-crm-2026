import { IconArrowBackUp, IconAlertTriangle, IconCalendarCog, IconCalendarStats, IconClock, IconCoins, IconCreditCard, IconReceiptRefund, IconWalk } from '@tabler/icons-react'

export const LICH_HEN = [
  { title: 'Giờ mở cửa', Icon: IconClock, rows: [
    ['appt.hours', 'Mở cửa từ', 'Màn Lịch vẽ theo khung giờ này. Lịch đặt ngoài giờ vẫn hiện.', 'hours'],
  ] },
  { title: 'Khi cho khách về', Icon: IconCalendarCog, rows: [
    ['appt.session_usable', 'Buổi trong gói dùng được khi hợp đồng', 'Hợp đồng nháp, bị từ chối hoặc đã xoá thì không bao giờ trừ buổi được.',
      [['submitted', 'Đã gửi duyệt hoặc đã duyệt'], ['approved', 'Đã duyệt'], ['approved_paid', 'Đã duyệt và thu đủ tiền']]],
    ['appt.need_operator', 'Buổi điều trị phải chọn KTV hoặc BS', 'Tắt thì vẫn cho về và trừ buổi được khi chưa chọn người làm.'],
    ['appt.require_payment', 'Bắt buộc có thu tiền mới cho khách về', 'Áp cho buổi có trừ gói. Hợp đồng đã thu một phần là đủ.'],
  ] },
  { title: 'Khách vãng lai', Icon: IconWalk, rows: [
    ['appt.walkin_confirmed', 'Vào thẳng trạng thái "Đã đến"', 'Tắt thì lịch mới ở trạng thái "Đã đặt", lễ tân bấm khi khách đến.'],
    ['appt.walkin_edit_only', 'Lễ tân chỉ đổi giờ được lịch khách vãng lai', 'Lịch do Tele hoặc CSKH đặt thì bộ phận đó tự đổi.'],
  ] },
]

export const TINH_CONG = [
  { title: 'Tính công', Icon: IconCalendarStats, rows: [
    ['salary.hours_per_day', 'Một ngày công', 'Dùng để đổi đơn nghỉ theo giờ ra công. Nghỉ nửa ngày luôn tính nửa công.', { min: 1, max: 24, unit: 'giờ' }],
    ['salary.days_off', 'Ngày nghỉ trong tuần', 'Chỉ dùng cho người chưa xếp ca. Người đã xếp ca thì công chuẩn là số ngày có ca được duyệt.', 'weekdays'],
  ] },
]

export const DI_MUON = [
  { title: 'Trừ lương khi đi muộn', Icon: IconAlertTriangle, rows: [
    ['salary.late_mode', 'Cách trừ', 'Cách nào thì số phút muộn vẫn được ghi. Mức riêng đặt ở Kế toán, bảng lương cứng từng người.',
      [['off', 'Không trừ ai'], ['personal', 'Chỉ trừ người có mức riêng'], ['all', 'Trừ mọi người theo bảng, ai có mức riêng thì theo mức riêng']]],
  ] },
]

export const HOA_HONG = [
  { title: 'Hoa hồng và tua', Icon: IconCoins, rows: [
    ['comm.tele_first_only', 'Tele chỉ hưởng hợp đồng đầu tiên của khách', 'Tắt thì Tele hưởng mọi hợp đồng của khách do mình đặt lịch.'],
    ['comm.sale_tua', 'Sale được hưởng tiền tua', 'Bật thì Sale nhận tua theo mức của dịch vụ, tính cho tua chia từ lúc bật.'],
  ] },
]

export const HUY_HOAN = [
  { title: 'Huỷ đơn', Icon: IconArrowBackUp, rows: [
    ['sell.cancel_unused', 'Chỉ huỷ được đơn khi khách chưa làm buổi nào', 'Tắt thì huỷ được cả đơn đã làm vài buổi, buổi còn lại bị thu hồi. Đơn đã giao hàng thì khách phải trả lại hàng.'],
  ] },
  { title: 'Hoàn tiền', Icon: IconReceiptRefund, rows: [
    ['sell.refund_price', 'Buổi khách đã làm tính theo', 'Giá trước giảm thì buổi đã làm không được hưởng ưu đãi nữa, tiền hoàn ít hơn.',
      [['order', 'Giá trong đơn, đã giảm'], ['list', 'Giá trước giảm của đơn']]],
    ['sell.refund_fee', 'Phí hoàn tiền', 'Trừ vào số tiền trả khách. Không áp cho hoàn cọc.', { min: 0, max: 50, unit: '%' }],
    ['sell.refund_adjust', 'Người duyệt được giảm số tiền hoàn', 'Chỉ giảm, không tăng, và phải ghi lý do.'],
  ] },
]

export const HINH_THUC = [
  { title: 'Hình thức thanh toán', Icon: IconCreditCard, rows: [
    ['pay.methods', 'Đang nhận tiền bằng', 'Hình thức tắt thì không chọn được khi tạo hợp đồng, thu nợ và nhận cọc. Hợp đồng cũ không đổi.',
      { many: [['cash', 'Tiền mặt'], ['transfer', 'Chuyển khoản'], ['card', 'Thẻ, QR'], ['installment', 'Trả góp']] }],
  ] },
]
