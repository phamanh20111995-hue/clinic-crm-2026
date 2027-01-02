import { IconBuildingBank, IconCashBanknote, IconFileInvoice, IconArrowBackUp, IconAlertTriangle, IconCalendarCog, IconCalendarStats, IconClock, IconCoins, IconCreditCard, IconListCheck, IconReceiptRefund, IconSpeakerphone, IconWalk } from '@tabler/icons-react'

export const LICH_HEN = [
  { title: 'Giờ mở cửa', Icon: IconClock, rows: [
    ['appt.hours', 'Mở cửa từ', 'Màn Lịch vẽ theo khung giờ này. Lịch đặt ngoài giờ vẫn hiện.', 'hours'],
    ['appt.week', 'Giờ nhận lịch từng thứ', 'Dùng khi tìm giờ trống. Ngày nghỉ chung khai ở mục Ngày nghỉ.', 'week'],
    ['appt.step', 'Tìm giờ trống, cách nhau', 'Khoảng cách giữa hai giờ gợi ý.', [[15, '15 phút'], [30, '30 phút'], [60, '60 phút']]],
  ] },
  { title: 'Trùng lịch và sức chứa', Icon: IconCalendarCog, rows: [
    ['appt.conflict', 'Khi trùng phòng, người, máy hoặc hết chỗ', 'Áp cả khi đặt ngoài giờ nhận lịch. Phòng nhiều giường chỉ báo trùng khi hết giường.', [['warn', 'Cảnh báo, vẫn cho lưu'], ['manager', 'Chỉ Quản lý được lưu'], ['block', 'Không cho lưu']]],
    ['appt.capacity', 'Số khách nhận cùng lúc', 'Tính theo giường và người có ca được duyệt của từng cơ sở. Khai số giường ở mục Thương hiệu, cơ sở, phòng.', [['auto', 'Tính theo giường, người trực'], ['fixed', 'Đặt một số cố định'], ['none', 'Không giới hạn']]],
    ['appt.capacity_fixed', 'Số cố định', 'Chỉ dùng khi chọn đặt một số cố định.', { min: 1, max: 200, unit: 'khách' }],
    ['appt.overbook', 'Nhận thêm', 'Bù cho khách hẹn mà không đến. Để 0 thì không nhận thêm.', { min: 0, max: 50, unit: '%' }],
  ] },
  { title: 'Khách vãng lai', Icon: IconWalk, rows: [
    ['appt.walkin_confirmed', 'Vào thẳng trạng thái "Đã đến"', 'Tắt thì lịch mới ở trạng thái "Đã đặt", lễ tân bấm khi khách đến.'],
    ['appt.walkin_edit_only', 'Lễ tân chỉ đổi giờ được lịch khách vãng lai', 'Lịch do Tele hoặc CSKH đặt thì bộ phận đó tự đổi.'],
  ] },
]

export const BUOI_KHAM = [
  { title: 'Khi cho khách về', Icon: IconCalendarCog, rows: [
    ['appt.session_usable', 'Buổi trong gói dùng được khi hợp đồng', 'Hợp đồng nháp, bị từ chối hoặc đã xoá thì không bao giờ trừ buổi được.',
      [['submitted', 'Đã gửi duyệt hoặc đã duyệt'], ['approved', 'Đã duyệt'], ['approved_paid', 'Đã duyệt và thu đủ tiền']]],
    ['appt.need_operator', 'Dịch vụ đã làm phải có người làm', 'Tắt thì vẫn cho về và trừ buổi được khi chưa chọn người làm.'],
    ['appt.session_reason', 'Không trừ buổi phải ghi lý do', 'Áp cho lượt điều trị khi khách về mà không làm gì, hoặc làm dịch vụ không trừ gói.'],
    ['appt.need_params', 'Phải điền đủ thông số máy', 'Các ô khai theo từng dịch vụ ở dưới. Tắt thì để trống vẫn cho khách về được.'],
    ['appt.require_payment', 'Bắt buộc có thu tiền mới cho khách về', 'Áp cho buổi có trừ gói. Hợp đồng đã thu một phần là đủ.'],
  ] },
]

export const NGAY_NGHI = [
  { title: 'Ngày nghỉ, nghỉ phép', Icon: IconCalendarCog, rows: [
    ['work.notice_days', 'Báo người được nghỉ trước', 'Báo qua chuông. Để 0 thì không báo.', { min: 0, max: 30, unit: 'ngày' }],
    ['work.leave_off', 'Tính cả đơn nghỉ phép đã duyệt', 'Người có đơn được duyệt thì hạn việc cũng tránh ngày đó. Tắt thì chỉ tránh ngày nghỉ chung.'],
    ['mkt.holiday', 'Hạn việc Marketing bỏ qua ngày nghỉ của người làm', 'Tắt thì hạn chỉ tính theo giờ làm chung.'],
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

export const HAN_GOI = { title: 'Hạn dùng gói', Icon: IconCoins, rows: [
  ['pack.from', 'Hạn dùng tính từ', 'Áp cho đơn duyệt từ lúc đổi trở đi.', [['mua', 'Ngày duyệt đơn'], ['dau', 'Buổi làm đầu tiên']]],
  ['pack.expired', 'Gói hết hạn mà khách còn buổi', 'Chặn thì phải gia hạn mới đặt lịch, trừ buổi được. Buổi của khách không mất.', [['chan', 'Chặn, phải gia hạn'], ['nhac', 'Chỉ nhắc, vẫn làm được']]],
  ['pack.warn', 'Báo sắp hết hạn trước', 'Khách lên danh sách gọi của CSKH. Để 0 thì không báo.', { min: 0, max: 180, unit: 'ngày' }],
] }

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

export const KE_TOAN = [
  { title: 'Công nợ, duyệt đơn', Icon: IconFileInvoice, rows: [
    ['pay.due_days', 'Hẹn trả phần còn nợ, điền sẵn sau', 'Tính từ ngày duyệt đơn, sửa được từng đơn ở Khách nợ. Để 0 thì không tự hẹn.', { min: 0, max: 365, unit: 'ngày' }],
    ['pay.discount_flag', 'Đơn giảm quá mức này thì tô đỏ lúc duyệt', 'Chỉ nhắc để xem kỹ, không chặn.', { min: 0, max: 100, unit: '%' }],
    ['pay.need_seen', 'Phải tích đã nhận tiền mới duyệt, xác nhận được', 'Áp cho đơn mới, lần thu và phiếu cọc ở mục Cần xử lý.'],
  ] },
  { title: 'Két tiền mặt', Icon: IconCashBanknote, rows: [
    ['cash.limit', 'Két giữ tối đa', 'Vượt thì nhắc nộp ngân hàng. Mỗi cơ sở đặt riêng được. Để 0 thì không nhắc.', { min: 0, max: 10000000000, unit: 'đ' }],
  ] },
]

export const THUE_GTGT = [
  { title: 'Loại hình nộp thuế', Icon: IconBuildingBank, rows: [
    ['tax.regime', 'Phòng khám nộp thuế theo', 'Chọn riêng từng cơ sở được: đổi ô Áp dụng ở đầu trang. Sổ doanh thu tính theo loại hình của cơ sở lập đơn.', [['company', 'Công ty, phương pháp khấu trừ'], ['household', 'Hộ kinh doanh, tỷ lệ trên doanh thu']]],
  ] },
]

export const HINH_THUC = [
  { title: 'Hình thức thanh toán', Icon: IconCreditCard, rows: [
    ['pay.methods', 'Đang nhận tiền bằng', 'Hình thức tắt thì không chọn được khi tạo hợp đồng, thu nợ và nhận cọc. Hợp đồng cũ không đổi.',
      { many: [['cash', 'Tiền mặt'], ['transfer', 'Chuyển khoản'], ['card', 'Thẻ, QR'], ['installment', 'Trả góp']] }],
  ] },
]

export const CHAM = [
  { title: 'Mẫu quảng cáo', Icon: IconSpeakerphone, rows: [
    ['mkt.ad_min_cost', 'Chi từ bao nhiêu mới kết luận', 'Chưa đủ thì ghi Chưa đủ số. Đắt hay rẻ so với kế hoạch tháng, mức cho phép đặt ở trang Nền tảng, kế hoạch, chi phí.', { min: 0, max: 100000000, unit: 'đ' }],
    ['mkt.ad_freq', 'Đã nhàm khi một người gặp lại quá', 'Nhiều hơn thì nên làm bản mới.', { min: 1, max: 50, unit: 'lần' }],
    ['mkt.ad_hook', 'Mở đầu yếu khi dừng xem 3 giây dưới', 'Dùng cho cả video quảng cáo và video đăng trên kênh.', { min: 0, max: 100, unit: '%' }],
  ] },
  { title: 'Bài đăng', Icon: IconListCheck, rows: [
    ['mkt.post_days', 'Chấm khi bài đăng đủ', 'Bài mới đăng số chưa ổn định nên chưa kết luận.', { min: 0, max: 60, unit: 'ngày' }],
    ['mkt.post_good', 'Tốt khi đạt từ', 'So với mức giữa của các bài cùng kênh, cùng loại. Bài chấm theo lượt xem, quan tâm hay tin nhắn thì đặt ở Yêu cầu, lỗi, kiểm tra, mục Giai đoạn khách.', { min: 100, max: 1000, unit: '% mức giữa' }],
    ['mkt.post_bad', 'Kém khi dưới', '', { min: 0, max: 100, unit: '% mức giữa' }],
    ['mkt.post_min', 'Cần ít nhất', 'Ít bài quá thì ghi Ít bài để so.', { min: 1, max: 50, unit: 'bài khác để so' }],
    ['mkt.post_window', 'So với các bài đăng trong', '', { min: 30, max: 730, unit: 'ngày gần nhất' }],
  ] },
  { title: 'Quay dựng, thiết kế', Icon: IconCalendarStats, rows: [
    ['mkt.video_keep', 'Tụt giữa video khi xem hết dưới', '', { min: 0, max: 100, unit: '%' }],
    ['mkt.point_video', 'Điểm sản lượng một video', 'Để so khối lượng làm được. Loại việc nào tính là video, ảnh thì đặt ở Quy trình, kanban.', { min: 0, max: 100, unit: 'điểm' }],
    ['mkt.point_image', 'Điểm sản lượng một ảnh', '', { min: 0, max: 100, unit: 'điểm' }],
  ] },
]

export const MARKETING = [
  { title: 'Giờ làm, hạn từng bước', Icon: IconClock, rows: [
    ['mkt.work_am', 'Buổi sáng', 'Hạn từng bước chỉ đếm trong giờ làm. Thời gian mặc định của mỗi bước đặt ở Quy trình, kanban.', 'span'],
    ['mkt.work_pm', 'Buổi chiều', 'Đổi giờ làm thì việc đang chạy giữ hạn cũ, việc tạo sau và lần xếp lại hạn sau mới theo giờ mới.', 'span'],
    ['mkt.work_off', 'Nghỉ các ngày', '', 'weekdays'],
    ['mkt.holiday', 'Bỏ qua ngày nghỉ của người làm', 'Ngày nghỉ chung và đơn nghỉ đã duyệt. Tắt thì hạn chỉ tính theo giờ làm chung.'],
    ['mkt.remind', 'Báo người làm trước hạn', 'Tính theo giờ làm. Để 0 thì không báo trước. Quá hạn thì báo người làm và Lead, tắt ở trang Thông báo.', { min: 0, max: 24, unit: 'giờ' }],
    ['mkt.clash', 'Cảnh báo khi giao việc trùng giờ', 'Chỉ báo và gợi ý người đang rảnh, vẫn giao được.'],
    ['mkt.real_last', 'Thời gian làm thật lấy từ', 'Hiện ở Quy trình, kanban để so với thời gian mặc định.', { min: 5, max: 200, unit: 'lần gần nhất' }],
    ['mkt.real_min', 'Chỉ hiện khi đã có', '', { min: 1, max: 50, unit: 'lần làm' }],
    ['mkt.real_gap', 'Tô đỏ khi lệch quá', '', { min: 5, max: 200, unit: '%' }],
  ] },
  { title: 'Việc nội dung', Icon: IconSpeakerphone, rows: [
    ['mkt.brief_min', 'Mục đề bài cần ít nhất', 'Chỉ áp cho loại việc có bật Mục đề bài ở Quy trình. Để 0 thì không bắt buộc. Ô Yêu cầu thì việc nào cũng phải có.', { min: 0, max: 20, unit: 'mục' }],
    ['mkt.need_version', 'Phải nộp bản làm mới được gửi duyệt', 'Bật thì việc chưa có file hoặc link nào sẽ không sang bước duyệt được.'],
    ['mkt.fix_block', 'Còn ghi chú sửa chưa xong thì không chuyển bước', 'Người làm đánh dấu xong từng ghi chú trước khi gửi lại.'],
    ['mkt.need_consent', 'Có ảnh khách thì phải có đồng ý dùng ảnh mới được đăng', 'Nên để bật. Dùng ảnh khách khi chưa có đồng ý là vi phạm quyền hình ảnh. Ảnh trong kho hết hạn cũng bị chặn theo.'],
    ['mkt.post_by_writer', 'Ai viết bài thì người đó đăng bài đó', 'Chỉ tự giao khi người viết cũng thuộc bộ phận đăng. Giao tay cho người khác vẫn được.'],
  ] },
  { title: 'Lịch đăng, lịch quay, công suất', Icon: IconCalendarStats, rows: [
    ['mkt.post_hours', 'Khung giờ trên Lịch đăng', 'Bài đăng giờ khác thì nằm ở khung gần nhất phía trước.', { many: Array.from({ length: 18 }, (_, i) => [i + 6, `${String(i + 6).padStart(2, '0')}:00`]) }],
    ['mkt.shoot_minutes', 'Một buổi quay dài sẵn', 'Sửa được khi xếp từng buổi.', { min: 15, max: 720, unit: 'phút' }],
    ['mkt.capacity', 'Mỗi người làm được', 'Việc 7 ngày tới nhiều hơn thì báo quá tải ở Công suất và Điều hành.', { min: 1, max: 14, unit: 'ngày công một tuần' }],
    ['mkt.slow_pct', 'Khâu hay chậm tô đỏ khi trễ quá', 'Tính trên số lần làm bước đó trong 90 ngày qua.', { min: 1, max: 100, unit: '%' }],
  ] },
  { title: 'Kho tư liệu', Icon: IconListCheck, rows: [
    ['mkt.asset_auto', 'Bài đăng xong tự vào kho', 'Lấy bản nộp cuối. Bài chưa nộp file hoặc link nào thì bỏ qua.'],
    ['mkt.drive_gap', 'Mấy phút xem Google Drive một lần', 'Chỉ dùng khi đã nối Drive kho tư liệu ở Kết nối. Cần ngay thì bấm Lấy file mới từ Drive trong kho.', { min: 15, max: 1440, unit: 'phút' }],
    ['mkt.consent_soon', 'Báo sắp hết hạn dùng ảnh khách trước', 'Hiện ở Điều hành và trong kho. Hết hạn thì không đăng được bài gắn ảnh đó.', { min: 0, max: 90, unit: 'ngày' }],
    ['mkt.reply_doctor', 'Câu trả lời mẫu phải bác sĩ duyệt', 'Tắt thì Lead Marketing duyệt được. Chưa duyệt thì Tele, Sale, Trực page chưa thấy.'],
  ] },
  { title: 'Điểm ưu tiên của yêu cầu', Icon: IconListCheck, rows: [
    ['mkt.w_impact', 'Hệ số tác động', 'Điểm = (tác động × hệ số + độ gấp × hệ số) chia (công sức + 1).', { min: 0, max: 10 }],
    ['mkt.w_urgent', 'Hệ số độ gấp', 'Để 0 thì độ gấp không ảnh hưởng tới điểm.', { min: 0, max: 10 }],
  ] },
]

export const QUANG_CAO = (kinds) => [
  { title: 'Kế hoạch tháng', Icon: IconCalendarStats, rows: [
    ['mkt.plan_submit_day', 'Hạn gửi kế hoạch tháng sau', 'Ngày của tháng trước. Quá hạn thì màn Kế hoạch báo đỏ.', { min: 1, max: 31, unit: 'hằng tháng' }],
    ['mkt.plan_approve_day', 'Hạn duyệt kế hoạch tháng sau', 'Ai duyệt thì đặt ở Thanh toán, Luồng duyệt.', { min: 1, max: 31, unit: 'hằng tháng' }],
    ['mkt.plan_carry', 'Chưa duyệt kịp thì chương trình lâu dài chạy tiếp', 'Dùng ngân sách của kế hoạch duyệt gần nhất, không có quà. Tắt thì mọi chương trình dừng tới khi có kế hoạch mới.'],
  ] },
  { title: 'Chi phí quảng cáo', Icon: IconCoins, rows: [
    ['mkt.cost_lock_days', 'Nhân viên tự sửa được số trong', 'Quá hạn thì Lead Marketing sửa. Mọi lần sửa đều có trong Nhật ký.', { min: 0, max: 60, unit: 'ngày' }],
    ['mkt.warn_times', 'Hỏi lại khi chi phí một ngày lệch mức thường', 'So với trung bình 7 ngày nhập gần nhất của dòng đó, để bắt lỗi gõ thừa hoặc thiếu số 0. Để 0 thì không hỏi.', { min: 0, max: 20, unit: 'lần' }],
  ] },
  { title: 'Cảnh báo, đánh giá', Icon: IconAlertTriangle, rows: [
    ['mkt.over_pct', 'Báo vượt ngân sách khi chi đến', 'Tính trên ngân sách tháng của từng chương trình.', { min: 50, max: 200, unit: '%' }],
    ['mkt.cpl_over_pct', 'Báo SĐT đắt khi cao hơn kế hoạch', 'So chi phí mỗi SĐT thật với ngân sách chia số SĐT trong kế hoạch tháng.', { min: 0, max: 200, unit: '%' }],
    ['mkt.lead_low_pct', 'Báo thiếu SĐT khi dưới', 'So với số SĐT đáng lẽ có tới hôm nay. Dưới mức này thì dòng đó là Có vấn đề.', { min: 0, max: 100, unit: '% nhịp' }],
    ['mkt.lead_slow_pct', 'Báo chậm hơn nhịp khi dưới', 'Nên cao hơn mức báo thiếu. Dưới mức này thì dòng đó là Cần để ý.', { min: 0, max: 100, unit: '% nhịp' }],
    ['mkt.do_pct', 'Thẻ số ở Điều hành tô đỏ khi dưới', 'Nhịp là phần tháng đã qua. Đạt đủ nhịp thì xanh.', { min: 0, max: 100, unit: '% nhịp' }],
    ['mkt.min_sample', 'Kết luận điểm nghẽn khi có từ', 'Ít người quá thì tỷ lệ chưa nói lên gì.', { min: 1, max: 200, unit: 'người' }],
    ['mkt.mix_gap', 'Báo trụ cột nội dung lệch quá', 'So tỷ lệ bài thật với tỷ lệ muốn có. Tỷ lệ muốn có đặt ở Yêu cầu, lỗi, kiểm tra.', { min: 0, max: 50, unit: '%' }],
  ] },
  { title: 'Chi phí lấy từ đề xuất chi', Icon: IconCreditCard, rows: [
    ['mkt.expense_ads', 'Loại chi là nạp tài khoản quảng cáo', 'Dùng để đối chiếu với chi phí đã nhập, không cộng vào chi phí lần nữa.', { many: kinds.map(k => [k.code, k.name]) }],
    ['mkt.expense_other', 'Loại chi là chi phí khác của Marketing', 'Kế toán chi xong thì tính. Loại chi đã chọn ở mục trên thì không tính ở đây.', { many: kinds.map(k => [k.code, k.name]) }],
    ['mkt.cost_scope', 'Thu trên chi phí tính trên', 'Chọn cả chi phí khác thì con số thấp hơn, sát lãi thật hơn. Từng dòng trong bảng vẫn chỉ tính chi phí quảng cáo.', [['ads', 'Chi phí quảng cáo'], ['all', 'Quảng cáo và chi phí khác']]],
  ] },
]

export const KHACH_CT = (statuses) => [
  { title: 'Khi tạo khách', Icon: IconListCheck, rows: [
    ['mkt.lead_need_program', 'Bắt buộc chọn chương trình', 'Chỉ bắt với nguồn đang có chương trình chạy. Tắt thì được để Chưa rõ, Lead Marketing gắn sau ở màn Chương trình.'],
    ['mkt.lead_first', 'Khách cũ nhắn lại vẫn tính cho chương trình đầu tiên', 'Tắt thì chuyển sang chương trình mới nhất và tính là một SĐT của hôm nhắn lại. Lần nhắn nào cũng ghi vào hồ sơ.'],
    ['mkt.program_after_days', 'Chương trình đã kết thúc vẫn chọn được thêm', 'Vì khách thường nhắn muộn vài ngày.', { min: 0, max: 60, unit: 'ngày' }],
  ] },
  { title: 'Cách tính số', Icon: IconCalendarStats, rows: [
    ['mkt.lead_skip', 'Khách ở trạng thái này thì không tính là SĐT', 'Ví dụ số đã hoàn, sai số. Bỏ khỏi cả SĐT, đến và chốt.', { many: statuses.map(s => [s.code, s.name]) }],
    ['mkt.arrive_when', 'Tính là khách đến khi', 'Mỗi khách đếm một lần, lần đến đầu tiên kể từ khi để lại số.', [['arrived', 'Lễ tân báo đã đến'], ['consult', 'Đã vào tư vấn hoặc điều trị'], ['done', 'Đã xong lượt']]],
    ['mkt.close_when', 'Tính là khách chốt khi', 'Mỗi khách đếm một lần, đơn đầu tiên kể từ khi để lại số.', [['submitted', 'Đơn đã gửi duyệt'], ['approved', 'Kế toán đã duyệt đơn'], ['paid', 'Đơn đã duyệt và có thu tiền']]],
    ['mkt.event_month', 'Khách đến, khách chốt tính vào tháng nào', 'SĐT luôn tính theo ngày để lại số.', [['cutoff', 'Tháng để lại số, tới ngày chốt'], ['lead', 'Luôn là tháng để lại số'], ['event', 'Tháng khách đến, chốt']]],
    ['mkt.cutoff_day', 'Ngày chốt của tháng sau', 'Ví dụ để số tháng 11, đến ngày 10/12 thì tính tháng 11; ngày 12/12 thì tính tháng 12. Qua ngày này thì chốt được tháng.', { min: 1, max: 28, unit: 'hằng tháng' }],
  ] },
  { title: 'Tiền thu của quảng cáo', Icon: IconCoins, rows: [
    ['mkt.money_orders', 'Tính những đơn nào', 'Chỉ đơn kế toán đã duyệt, tính tiền đã thu thật, gồm cọc đã trừ vào đơn.', [['all', 'Mọi đơn của khách'], ['first', 'Không tính đơn bán thêm']]],
    ['mkt.money_refund', 'Trừ tiền đã hoàn cho khách', 'Tắt thì tiền thu giữ nguyên dù khách đã được hoàn.'],
  ] },
]

export const SEEDING = [
  { title: 'Khách nhắn nick', Icon: IconClock, rows: [
    ['mkt.seed_wait', 'Báo đỏ khi chưa trả lời quá', 'Đếm từ lúc nhập khách nhắn.', { min: 1, max: 1440, unit: 'phút' }],
    ['mkt.seed_follow', 'Hẹn nhắn lại sau', 'Điền sẵn khi hẹn nhắn lại, sửa được từng khách.', { min: 1, max: 30, unit: 'ngày' }],
    ['mkt.seed_photo', 'Nhắc xin ảnh trước khi xin số', 'Form tạo khách nhắc khi chưa có ảnh, không chặn.'],
  ] },
  { title: 'Khách tính cho ai', Icon: IconListCheck, rows: [
    ['mkt.seed_repeat', 'Số đã có trong hệ thống, nay nhắn nick', 'Tính cho ai thì hoa hồng về người đó. Lần nhắn nào cũng ghi vào hồ sơ.', [['first', 'Vẫn của nơi có số đầu tiên'], ['old', 'Của seeding nếu số cũ đã lâu']]],
    ['mkt.seed_repeat_days', 'Số cũ đã lâu là quá', 'Chỉ dùng khi chọn cách thứ hai ở trên.', { min: 1, max: 365, unit: 'ngày' }],
  ] },
  { title: 'Bài seeding', Icon: IconSpeakerphone, rows: [
    ['mkt.seed_gap', 'Hai bài trong cùng một nhóm cách nhau ít nhất', 'Nhóm nào khác thì đặt riêng ở màn Nhóm, nick. Để 0 thì không giới hạn.', { min: 0, max: 60, unit: 'ngày' }],
    ['mkt.seed_approve', 'Lead duyệt trước khi gửi bài vào nhóm', 'Tắt thì người soạn gửi thẳng.'],
  ] },
]

export const GOI_KHACH = [
  { title: 'Data mới', Icon: IconClock, rows: [
    ['lead.first_minutes', 'Data mới phải gọi trong', 'Quá mức này thì Việc hôm nay gắn nhãn đỏ, và là mục tiêu trong Lịch sử gọi.', { min: 1, max: 1440, unit: 'phút' }],
    ['lead.late_hours', 'Chưa gọi quá bao lâu thì báo Lead', 'Lead Tele nhận chuông kèm nút thu hồi, chia lại. Đổi sang Tele khác thì tính lại từ đầu. Để 0 thì không báo.', { min: 0, max: 72, unit: 'giờ' }],
    ['lead.auto_take', 'Phần mềm tự thu hồi và chia lại', 'Bật thì tới hạn trên phần mềm tự chia đều cho Tele khác. Tắt thì chỉ báo, Lead tự bấm.'],
    ['call.hours', 'Giờ gọi khách từ', 'Đồng hồ chỉ chạy trong giờ này. Số về đêm thì tính từ sáng hôm sau.', 'hours'],
  ] },
  { title: 'Hẹn gọi lại', Icon: IconListCheck, rows: [
    ['call.retry_minutes', 'Không nghe thì tự hẹn gọi lại sau', 'Quá giờ gọi thì chuyển sang sáng hôm sau.', { min: 5, max: 1440, unit: 'phút' }],
    ['call.max_miss', 'Gọi hụt liên tiếp tối đa', 'Đủ số lần thì khách chuyển Không liên lạc được. Nghe máy một lần thì đếm lại từ đầu. Để 0 thì hẹn lại mãi.', { min: 0, max: 20, unit: 'lần' }],
    ['sale.unsold_days', 'Khách chưa chốt, Sale gọi xong thì nhắc lại sau', 'Không tính khách đã có hẹn gọi lại.', { min: 0, max: 60, unit: 'ngày' }],
    ['care.max_miss', 'CSKH gọi hụt liên tiếp tối đa', 'CSKH không nghe thì hẹn sang sáng hôm sau. Đủ số lần thì thôi hẹn, chuyển sang nhắn tin. Để 0 thì hẹn lại mãi.', { min: 0, max: 20, unit: 'lần' }],
    ['care.again_days', 'CSKH gọi xong thì nhắc lại sau', 'Khiếu nại, phản ứng và các mốc hỏi thăm không tính vào đây.', { min: 0, max: 60, unit: 'ngày' }],
  ] },
  { title: 'Hoàn số', Icon: IconArrowBackUp, rows: [
    ['lead.return_audio', 'Xin hoàn số phải kèm ghi âm', 'Tắt thì chỉ cần chọn lý do.'],
  ] },
]

export const BAO_CAO = [
  { title: 'Cách tính', Icon: IconListCheck, rows: [
    ['report.back_days', 'Khách quay lại tính trong', 'Khách đến lần đầu rồi đến lại trong bấy nhiêu ngày thì tính là quay lại.', { min: 14, max: 365, unit: 'ngày' }],
    ['report.idle_days', 'Coi là lâu chưa đến khi quá', 'Khách còn buổi mà quá bấy nhiêu ngày chưa đến thì vào mục Cần xử lý.', { min: 14, max: 730, unit: 'ngày' }],
    ['report.close_days', 'Sale tính là chốt khi có đơn trong', 'Đếm từ ngày tư vấn. Đơn phải được kế toán duyệt.', { min: 1, max: 365, unit: 'ngày' }],
    ['report.wait_minutes', 'Coi là khách chờ lâu khi quá', 'Từ lúc khách tới tới lúc vào phòng.', { min: 1, max: 240, unit: 'phút' }],
  ] },
  { title: 'Khi nào thì nhắc ở ô Đáng chú ý', Icon: IconAlertTriangle, rows: [
    ['report.no_show_pct', 'Một dịch vụ có tỷ lệ không đến quá', 'Tính trên lịch đặt trước.', { min: 1, max: 100, unit: '%' }],
    ['report.care_pct', 'CSKH gọi đúng hạn dưới', 'Xét từng người.', { min: 1, max: 100, unit: '%' }],
    ['report.drop_pct', 'Thực thu giảm so kỳ trước quá', '', { min: 1, max: 100, unit: '%' }],
    ['report.norm_pct', 'Vật tư dùng vượt định mức quá', '', { min: 1, max: 500, unit: '%' }],
    ['report.min_sample', 'Chỉ nhắc khi có từ', 'Ít lịch, ít lượt quá thì tỷ lệ không có ý nghĩa.', { min: 1, max: 1000, unit: 'lượt' }],
  ] },
  { title: 'Tóm tắt cuối ngày', Icon: IconClock, rows: [
    ['report.digest', 'Gửi tóm tắt qua chuông', 'Gồm tiền thu, khách đến, huỷ hoặc không đến, lịch ngày mai, việc còn tồn. Ai nhận thì đổi ở trang Thông báo.'],
    ['report.digest_at', 'Giờ gửi', 'Tối đó không ai mở phần mềm thì sáng hôm sau gửi bù.', 'time'],
  ] },
]

export const KHO = (chi) => [
  { title: 'Xuất, dùng hàng', Icon: IconListCheck, rows: [
    ['stock.fefo', 'Lô gần hết hạn xuất trước', 'Lô đã quá hạn thì không bao giờ tự xuất. Tắt thì lấy lô nhập trước, người xuất chọn lô khác được.'],
    ['stock.auto_use', 'Khách về thì tự trừ vật tư theo định mức', 'Thiếu hàng vẫn cho khách về, phần thiếu vào danh sách chờ trừ bù ở Kế toán, mục Tồn kho. Định mức đặt ở mục Định mức dịch vụ.'],
  ] },
  { title: 'Phải duyệt', Icon: IconArrowBackUp, rows: [
    ['stock.approve_out', 'Huỷ hàng, trả nhà cung cấp', 'Duyệt xong mới trừ kho. Ai duyệt thì đặt ở Luồng duyệt, đang là Quản lý.'],
    ['stock.approve_count', 'Kiểm kho bị lệch', 'Duyệt xong mới chỉnh tồn. Người đếm không tự duyệt được.'],
    ['stock.hide_system', 'Lúc đếm không hiện số phần mềm', 'Người đếm không biết trước số, tránh ghi cho khớp.'],
  ] },
  { title: 'Nhắc và gợi ý', Icon: IconClock, rows: [
    ['stock.expiry_days', 'Báo sắp hết hạn trước', 'Tô vàng ở Tồn kho, báo người giữ kho và Quản lý.', { min: 1, max: 730, unit: 'ngày' }],
    ['stock.expiry_urgent', 'Báo gấp khi còn', 'Tô đỏ, báo thêm một lần.', { min: 0, max: 365, unit: 'ngày' }],
    ['stock.buy_days', 'Gợi ý mua đủ dùng trong', 'Tính theo mức dùng 30 ngày qua.', { min: 7, max: 365, unit: 'ngày' }],
    ['stock.expense', 'Đề nghị mua ghi vào loại chi', 'Loại chi thêm, sửa ở trang Loại chi.', chi.filter(c => c.is_active).map(c => [c.code, c.name])],
  ] },
]

export const KHIEU_NAI = [
  { title: 'Hạn xử lý', Icon: IconClock, rows: [
    ['complaint.days_severe', 'Mức Nghiêm trọng', 'Ghi phiếu là báo Lead CSKH, Quản lý, Chủ doanh nghiệp ngay.', { min: 1, max: 60, unit: 'ngày' }],
    ['complaint.days_mid', 'Mức Trung bình', 'Tính từ lúc nhận khiếu nại.', { min: 1, max: 60, unit: 'ngày' }],
    ['complaint.days_light', 'Mức Nhẹ', 'Tính từ lúc nhận khiếu nại.', { min: 1, max: 60, unit: 'ngày' }],
    ['complaint.contact_hours', 'Phải liên hệ khách lần đầu trong', 'Quá giờ thì báo người phụ trách và Lead CSKH. Để 0 thì không báo.', { min: 0, max: 168, unit: 'giờ' }],
    ['complaint.tell_late', 'Quá hạn thì báo người phụ trách, Lead CSKH, Quản lý', 'Mỗi phiếu báo một lần. Đổi người nhận ở Thông báo.'],
  ] },
  { title: 'Muốn đóng phiếu thì phải có', Icon: IconListCheck, rows: [
    ['complaint.need_doctor', 'Khiếu nại chuyên môn phải có ý kiến bác sĩ', 'Loại nào là chuyên môn thì bật ở danh mục Loại khiếu nại bên dưới.'],
    ['complaint.need_cause', 'Phải chọn nguyên nhân', 'Có nguyên nhân thì thống kê mới chỉ ra được lỗi hay lặp lại.'],
  ] },
  { title: 'Sau khi xong', Icon: IconArrowBackUp, rows: [
    ['complaint.follow_days', 'Hỏi lại khách sau', 'Tự vào Việc hôm nay của CSKH. Để 0 thì không hỏi lại.', { min: 0, max: 60, unit: 'ngày' }],
    ['complaint.repeat', 'Cảnh báo lỗi lặp lại từ', 'Cùng dịch vụ, cùng nguyên nhân trong 30 ngày thì hiện cảnh báo ở Thống kê khiếu nại.', { min: 2, max: 50, unit: 'phiếu' }],
  ] },
]

export const TRUC_PAGE = [
  { title: 'Tốc độ trả lời', Icon: IconClock, rows: [
    ['inbox.sla', 'Trả lời khách trong', 'Quá mức này thì tô đỏ, và tính là trễ trong báo cáo.', { min: 1, max: 1440, unit: 'phút' }],
    ['inbox.sla_lead', 'Báo Lead khi khách chờ quá', 'Người phụ trách, Lead Trực page, Lead Marketing nhận chuông. Mỗi lần khách chờ báo một lần. Để 0 thì không báo.', { min: 0, max: 1440, unit: 'phút' }],
    ['inbox.hours', 'Giờ trực từ', 'Đồng hồ chỉ chạy trong giờ này. Khách nhắn đêm thì tính từ lúc bắt đầu trực sáng hôm sau.', 'hours'],
  ] },
  { title: 'Quy trình nhận khách', Icon: IconListCheck, rows: [
    ['inbox.need_photo', 'Bắt buộc có ảnh mới giao Tele', 'Tắt thì chỉ nhắc, vẫn giao được. Số đã có hồ sơ thì không bắt.'],
    ['inbox.auto_take', 'Ai trả lời trước thì nhận hội thoại', 'Chỉ với hội thoại chưa ai nhận. Tắt thì phải chọn người phụ trách bằng tay.'],
    ['inbox.auto_done', 'Tạo khách xong thì hội thoại chuyển Hoàn tất', 'Khách nhắn lại thì tự mở ra.'],
    ['inbox.follow', 'Hẹn nhắn lại sau', 'Điền sẵn khi tạm giữ, sửa được từng khách.', { min: 1, max: 30, unit: 'ngày' }],
  ] },
]

export const ANH_KHACH = (sets, visits) => [
  { title: 'Khi chụp', Icon: IconCalendarCog, rows: [
    ['photo.visits', 'Loại lượt cần chụp ảnh', 'Lượt không điều trị thì chỉ cần ảnh trước.', { many: visits.map(v => [v.code, v.name]) }],
    ['photo.phases', 'Buổi điều trị cần ảnh', 'Ảnh trước tính từ lúc khách đến, ảnh sau tính từ lúc bắt đầu làm.', { many: [['truoc', 'Trước khi làm'], ['sau', 'Sau khi làm']] }],
    ['photo.default_set', 'Dịch vụ chưa chọn bộ góc thì dùng bộ', 'Bộ góc thêm, sửa ở trang Bộ góc chụp.', [['', 'Không cần chụp'], ...sets.filter(s => s.is_active).map(s => [s.code, s.name])]],
    ['photo.remind', 'Thiếu ảnh thì nhắc lúc hoàn thành buổi', 'Chỉ nhắc, vẫn cho khách về.'],
    ['photo.link_minutes', 'Mã chụp bằng điện thoại dùng được trong', 'Hết hạn thì lấy mã mới trên máy tính.', { min: 5, max: 120, unit: 'phút' }],
    ['photo.max_image', 'Ảnh tối đa', 'Ảnh giữ nguyên bản gốc, không nén.', { min: 1, max: 200, unit: 'MB' }],
    ['photo.max_video', 'Video tối đa', 'Video giữ nguyên bản gốc. 1 phút quay 4K khoảng 200 đến 400 MB.', { min: 1, max: 5000, unit: 'MB' }],
  ] },
  { title: 'Khách đồng ý, Marketing dùng ảnh', Icon: IconCalendarCog, rows: [
    ['photo.remind_consent', 'Nhắc khách ký đồng ý trước ảnh đầu tiên', 'Chỉ nhắc, không chặn chụp.'],
    ['photo.consent_months', 'Đồng ý quảng cáo, điền sẵn hạn', 'Để 0 là không thời hạn. Khách vẫn rút lại được bất cứ lúc nào.', { min: 0, max: 120, unit: 'tháng' }],
    ['photo.need_approve', 'Marketing dùng ảnh khách phải có người duyệt', 'Tắt thì khách đã ký cho quảng cáo là Marketing dùng luôn. Bật thì phải có người duyệt từng ảnh, ai duyệt đặt ở Phân quyền.'],
  ] },
  { title: 'Xoá, tải xuống', Icon: IconCalendarCog, rows: [
    ['photo.trash_days', 'Ảnh xoá nằm thùng rác', 'Quá hạn thì mất hẳn. Ai được xoá thì đặt ở Phân quyền.', { min: 1, max: 365, unit: 'ngày' }],
    ['photo.stamp', 'Tải ảnh xuống thì đóng dấu tên người tải', 'Bật thì bản tải xuống không còn là bản gốc. Mỗi lần tải đều ghi nhật ký.'],
  ] },
  { title: 'Kho trên Google Drive', Icon: IconCalendarCog, rows: [
    ['photo.folder_when', 'Tạo thư mục trên Drive khi', 'Mỗi khách một thư mục. Ảnh chụp trước đó cũng tự chép vào.', [['mua', 'Khách mua liệu trình đầu tiên'], ['den', 'Khách đến lần đầu'], ['anh', 'Có ảnh đầu tiên']]],
    ['photo.drive_keep', 'Chép lên Drive rồi thì giữ bản gốc trên máy chủ thêm', 'Để 0 là giữ mãi, có hai bản. Đặt số ngày thì hết hạn máy chủ chỉ còn bản xem nhanh, bản gốc mở từ Drive.', { min: 0, max: 365, unit: 'ngày' }],
  ] },
]
