import {
  IconBuilding, IconHash, IconUserShield, IconCalendarCog, IconClock, IconAlertTriangle, IconSpeakerphone,
  IconUsers, IconHeartHandshake, IconCalendarEvent, IconShieldLock, IconHistory,
} from '@tabler/icons-react'

// Chỉ khai trang ĐÃ chạy thật. Trang làm sau thì thêm vào đây khi tính năng xong.
export const GROUPS = [
  { label: 'Phòng khám', Icon: IconBuilding, pages: [
    { key: 'co-so', label: 'Thương hiệu, cơ sở, phòng', Icon: IconBuilding, find: 'tầng máy giường chi nhánh' },
    { key: 'danh-ma', label: 'Quy tắc đánh mã', Icon: IconHash, find: 'mã hợp đồng phiếu cọc đề xuất chi nhập kho tiền tố' },
  ] },
  { label: 'Lịch hẹn', Icon: IconCalendarEvent, pages: [
    { key: 'quy-dinh-lich', label: 'Quy định lịch hẹn', Icon: IconCalendarCog, find: 'trừ buổi thanh toán vãng lai ktv bác sĩ đổi giờ' },
    { key: 'cho-doi', label: 'Cảnh báo khách chờ', Icon: IconClock, find: 'trễ hẹn phút lâu' },
    { key: 'ly-do', label: 'Lý do kết thúc lượt', Icon: IconAlertTriangle, find: 'huỷ không đến chưa chốt' },
  ] },
  { label: 'Khách hàng', Icon: IconUsers, pages: [
    { key: 'nguon', label: 'Nguồn khách', Icon: IconSpeakerphone, find: 'facebook tiktok zalo giới thiệu' },
    { key: 'nhom', label: 'Nhóm khách', Icon: IconUsers, find: 'vip vvip thân thiết' },
    { key: 'cham-soc', label: 'Nhịp chăm sóc', Icon: IconHeartHandshake, find: 'nhắc đặt lịch nguy cơ rơi sắp hết gói cskh ngày' },
  ] },
  { label: 'Quyền & bảo mật', Icon: IconShieldLock, pages: [
    { key: 'tai-khoan', label: 'Tài khoản & cơ sở', Icon: IconUserShield, find: 'phân quyền vai trò nhân viên phạm vi' },
    { key: 'nhat-ky', label: 'Nhật ký thao tác', Icon: IconHistory, find: 'lịch sử ai sửa tiền' },
  ] },
]
export const ALL_PAGES = GROUPS.flatMap(g => g.pages)
