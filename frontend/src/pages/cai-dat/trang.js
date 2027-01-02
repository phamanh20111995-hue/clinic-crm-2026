import {
  IconPackage,
  IconPhone, IconArrowBackUp, IconStethoscope, IconCalendarOff, IconHeadset, IconPlugConnected,
  IconBell, IconCash, IconBuildingBank, IconFilter, IconReceipt2, IconTag, IconCreditCard, IconGitMerge, IconId, IconCalendarStats, IconClockExclamation, IconPercentage, IconCoins,
  IconBuilding, IconHash, IconUserCog, IconUserShield, IconCalendarCog, IconClock, IconAlertTriangle, IconSpeakerphone,
  IconRoute, IconUsersGroup, IconListCheck, IconPhoto, IconAdjustments, IconMessageCircle2, IconUsers, IconHeartHandshake, IconCalendarEvent, IconShieldLock, IconHistory,
} from '@tabler/icons-react'

const MKT = ['settings.update', 'mkt.settings'], SEED = [...MKT, 'seed.settings'], TRUC = ['settings.update', 'inbox.settings']

// Chỉ khai trang ĐÃ chạy thật. Trang làm sau thì thêm vào đây khi tính năng xong.
// perm: có một trong các quyền là vào được; không khai thì cần quyền sửa Cài đặt.
export const GROUPS = [
  { label: 'Phòng khám', Icon: IconBuilding, pages: [
    { key: 'co-so', perm: ['branches.manage'], label: 'Thương hiệu, cơ sở, phòng', Icon: IconBuilding, find: 'tầng máy giường chi nhánh' },
    { key: 'bo-phan', label: 'Bộ phận, việc nhờ nhau', Icon: IconUsersGroup, find: 'nhờ bộ phận khác ai nhận việc loại việc phòng ban yêu cầu marketing kế toán hcns vai thuộc bộ phận' },
    { key: 'danh-ma', label: 'Quy tắc đánh mã', Icon: IconHash, find: 'mã hợp đồng phiếu cọc đề xuất chi nhập kho tiền tố' },
  ] },
  { label: 'Lịch hẹn', Icon: IconCalendarEvent, pages: [
    { key: 'loai-luot', label: 'Loại lượt hẹn', Icon: IconTag, find: 'tư vấn điều trị tái khám khiếu nại số phút trừ buổi' },
    { key: 'quy-dinh-lich', label: 'Quy định lịch hẹn', Icon: IconCalendarCog, find: 'giờ mở cửa đóng cửa trừ buổi thanh toán vãng lai ktv bác sĩ đổi giờ trùng lịch sức chứa giường tìm giờ trống số phút dịch vụ máy lý do không trừ buổi' },
    { key: 'buoi-kham', label: 'Buổi khám, tiền sử, sơ đồ', Icon: IconStethoscope, find: 'hoàn thành trừ buổi thông số máy năng lượng hướng dẫn chăm sóc tại nhà câu hỏi dị ứng sức khoẻ sơ đồ mặt cơ thể răng tình trạng da câu mẫu cho khách về ktv bác sĩ thanh toán' },
    { key: 'cho-doi', label: 'Cảnh báo khách chờ', Icon: IconClock, find: 'trễ hẹn phút lâu' },
    { key: 'ly-do', label: 'Lý do kết thúc lượt', Icon: IconAlertTriangle, find: 'huỷ không đến chưa chốt' },
  ] },
  { label: 'Khách hàng', Icon: IconUsers, pages: [
    { key: 'nguon', label: 'Nguồn khách', Icon: IconSpeakerphone, find: 'facebook tiktok zalo giới thiệu' },
    { key: 'trang-thai-data', label: 'Trạng thái data', Icon: IconFilter, find: 'tele bước chưa gọi hẹn gọi lại hàng chờ kết quả gọi' },
    { key: 'goi-khach', label: 'Gọi khách, hẹn gọi lại', Icon: IconPhone, find: 'tele sale cskh data mới mấy phút không nghe gọi lại mấy lần báo lead thu hồi chia lại hoàn số ghi âm kết quả gọi bước tiếp theo lý do không mua giờ gọi' },
    { key: 'khach-chuong-trinh', perm: MKT, label: 'Khách và chương trình', Icon: IconUsers, find: 'sđt khách đến chốt ngày chốt tháng bắt buộc chọn chương trình cách tính chi phí hoàn số nhắn lại' },
    { key: 'anh-khach', label: 'Ảnh khách', Icon: IconPhoto, find: 'chụp trước sau góc chụp bộ góc đồng ý dùng ảnh ký thùng rác xoá ảnh marketing duyệt đóng dấu tải xuống điện thoại qr máy soi da video' },
    { key: 'goc-chup', label: 'Bộ góc chụp, góc chụp', Icon: IconPhoto, find: 'chính diện nghiêng 45 90 độ khung ngắm sẹo mặt cơ thể' },
    { key: 'nhom', label: 'Nhóm khách', Icon: IconUsers, find: 'vip vvip thân thiết' },
    { key: 'khieu-nai', label: 'Khiếu nại, góp ý', Icon: IconAlertTriangle, find: 'hạn xử lý nghiêm trọng liên hệ lần đầu ý kiến bác sĩ nguyên nhân quá hạn hỏi lại khách kênh tiếp nhận loại đền bù' },
    { key: 'cham-soc', label: 'Nhịp chăm sóc', Icon: IconHeartHandshake, find: 'mốc hỏi thăm sau buổi tin nhắn mẫu tái khám nhắc đặt lịch nguy cơ rơi sắp hết gói cskh ngày' },
  ] },
  { label: 'Marketing', Icon: IconSpeakerphone, pages: [
    { key: 'mkt-quang-cao', perm: MKT, label: 'Nền tảng, kế hoạch, chi phí', Icon: IconSpeakerphone, find: 'facebook tiktok google zalo instagram cột nhập hạn gửi duyệt vượt ngân sách khoá sửa số' },
    { key: 'mkt-quy-trinh', perm: MKT, label: 'Quy trình, kanban', Icon: IconRoute, find: 'bước cột loại việc video bài ảnh duyệt thời gian giờ hạn tư liệu gốc storyboard' },
    { key: 'mkt-bo-phan', perm: MKT, label: 'Bộ phận, kênh', Icon: IconUsersGroup, find: 'content thiết kế quay dựng facebook tiktok người chỉ tiêu bài' },
    { key: 'mkt-noi-dung', perm: MKT, label: 'Yêu cầu, lỗi, kiểm tra', Icon: IconListCheck, find: 'kích thước thời lượng muốn khách làm gì mục đề bài loại lỗi trả lại trước khi đăng trụ cột giai đoạn' },
    { key: 'mkt-mau', perm: MKT, label: 'Bộ nội dung mẫu', Icon: IconRoute, find: 'tạo sẵn việc chương trình template bộ mẫu kênh ngày đăng' },
    { key: 'mkt-cham', perm: MKT, label: 'Chấm mẫu, bài, video', Icon: IconPercentage, find: 'mẫu quảng cáo thắng nhàm gặp lại dừng xem 3 giây mở đầu yếu xem hết bài tốt kém mức giữa điểm sản lượng' },
    { key: 'mkt-kho', perm: MKT, label: 'Loại tư liệu', Icon: IconPhoto, find: 'kho ảnh video câu trả lời mẫu bộ nhận diện' },
    { key: 'mkt-quy-dinh', perm: MKT, label: 'Quy định', Icon: IconAdjustments, find: 'giờ làm việc hạn trễ nhắc trùng giờ đồng ý dùng ảnh nộp bản điểm yêu cầu ghi chú sửa lịch đăng khung giờ lịch quay công suất quá tải kho tư liệu người viết đăng bài hạn ảnh khách' },
  ] },
  { label: 'Seeding', Icon: IconMessageCircle2, pages: [
    { key: 'seed-quy-dinh', perm: SEED, label: 'Quy định Seeding', Icon: IconAdjustments, find: 'nick khách nhắn trả lời phút nhắn lại ảnh số trùng tính cho ai quảng cáo nhóm cách nhau ngày duyệt bài' },
    { key: 'seed-danh-muc', perm: SEED, label: 'Nơi đăng, lý do', Icon: IconListCheck, find: 'nhóm facebook zalo diễn đàn không tiềm năng' },
  ] },
  { label: 'Trực page', Icon: IconHeadset, pages: [
    { key: 'truc-quy-dinh', perm: TRUC, label: 'Quy định Trực page', Icon: IconAdjustments, find: 'trả lời trong mấy phút báo lead khách chờ giờ trực bắt buộc ảnh giao tele hẹn nhắn lại hoàn tất live chat tin nhắn' },
    { key: 'truc-danh-muc', perm: TRUC, label: 'Trang, nhãn, lý do', Icon: IconListCheck, find: 'fanpage facebook instagram zalo oa tiktok nhãn hội thoại không tiềm năng kênh chat' },
  ] },
  { label: 'Thanh toán', Icon: IconCreditCard, pages: [
    { key: 'hinh-thuc', label: 'Hình thức thanh toán', Icon: IconCash, find: 'tiền mặt chuyển khoản thẻ qr trả góp tài khoản ngân hàng nhận tiền' },
    { key: 'ke-toan', label: 'Công nợ, két tiền mặt', Icon: IconReceipt2, find: 'hẹn trả nợ ngày giảm giá tô đỏ két tối đa nộp ngân hàng loại thu khác phiếu thu đầu quỹ chốt két' },
    { key: 'thue-gtgt', label: 'Thuế GTGT, nhóm thuế', Icon: IconPercentage, find: 'công ty hộ kinh doanh vat thuế suất chữa bệnh thẩm mỹ bán hàng hoá đơn tncn tỷ lệ' },
    { key: 'tra-gop', label: 'Bên trả góp', Icon: IconBuildingBank, find: 'home credit fe giải ngân ngày chờ thẻ tín dụng vnpay' },
    { key: 'huy-hoan', label: 'Hạn dùng gói, huỷ, hoàn tiền', Icon: IconArrowBackUp, find: 'hết hạn gói liệu trình mấy tháng gia hạn chặn còn buổi hoàn tiền huỷ hợp đồng phiếu thu ghi nhầm trả hàng' },
    { key: 'kho', label: 'Kho', Icon: IconPackage, find: 'tồn vật tư định mức lô hạn dùng xuất trước huỷ hàng trả nhà cung cấp kiểm kho đếm nhóm hàng đơn vị tính lý do đề nghị mua' },
    { key: 'loai-chi', label: 'Loại chi', Icon: IconReceipt2, find: 'đề xuất chi vật tư tạm ứng marketing' },
    { key: 'luong-duyet', label: 'Luồng duyệt', Icon: IconGitMerge, find: 'đề xuất chi nghỉ phép ca người duyệt bước trưởng bộ phận kế toán chủ doanh nghiệp xác nhận thu cọc tự duyệt ngân sách marketing kế hoạch tháng vượt' },
  ] },
  { label: 'Nhân sự, lương', Icon: IconId, pages: [
    { key: 'ca-cong', label: 'Ca làm, tính công', Icon: IconCalendarStats, find: 'giờ làm công chuẩn ngày nghỉ chủ nhật chấm công nửa ngày' },
    { key: 'ngay-nghi', label: 'Ngày nghỉ, nghỉ phép', Icon: IconCalendarOff, find: 'tết lễ làm bù nhóm khối văn phòng cơ sở báo trước đóng cửa phép' },
    { key: 'di-muon', label: 'Đi muộn', Icon: IconClockExclamation, find: 'phạt trừ lương phút trễ' },
    { key: 'thue-bao-hiem', label: 'Thuế, bảo hiểm', Icon: IconPercentage, find: 'tncn bhxh bhyt bhtn giảm trừ người phụ thuộc trần' },
    { key: 'hoa-hong', label: 'Hoa hồng, tua', Icon: IconCoins, find: 'tele sale hợp đồng đầu tiên' },
  ] },
  { label: 'Báo cáo', Icon: IconPercentage, pages: [
    { key: 'bao-cao', label: 'Cách tính, mức nhắc, tóm tắt', Icon: IconPercentage, find: 'báo cáo tổng quan khách quay lại không đến tỷ lệ chốt chờ lâu đáng chú ý tóm tắt cuối ngày chuông giờ gửi kpi chỉ tiêu' },
  ] },
  { label: 'Kết nối', Icon: IconPlugConnected, pages: [
    { key: 'ket-noi', perm: ['connect.manage'], label: 'Quảng cáo, fanpage, Google Drive', Icon: IconPlugConnected, find: 'google drive ảnh khách bộ nhớ dùng chung facebook ads tiktok zalo pancake mã truy cập api token tự lấy số' },
  ] },
  { label: 'Quyền & bảo mật', Icon: IconShieldLock, pages: [
    { key: 'nhan-vien', perm: ['users.manage'], label: 'Nhân viên, tài khoản', Icon: IconUserCog, find: 'thêm người dùng tạo tài khoản mật khẩu link mời khoá nghỉ việc quên email cơ sở được phép nhân sự' },
    { key: 'phan-quyen', perm: ['roles.update'], label: 'Phân quyền', Icon: IconUserShield, find: 'cột bảng khách thêm vai mới vai trò quyền' },
    { key: 'thong-bao', label: 'Thông báo', Icon: IconBell, find: 'chuông báo cho ai vai nhận tin' },
    { key: 'nhat-ky', perm: ['audit.read'], label: 'Nhật ký thao tác', Icon: IconHistory, find: 'lịch sử ai sửa tiền' },
  ] },
]
export const canOpen = (can) => (p) => can(...(p.perm ?? ['settings.update']))
export const ALL_PAGES = GROUPS.flatMap(g => g.pages)
