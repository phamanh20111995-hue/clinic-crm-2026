"""Việc nào báo cho ai. Mặc định ở đây = cách đang chạy; phòng khám chỉnh ở Cài đặt > Thông báo.

Không nằm ở đây: tin xác nhận tua (phải có mới bấm được) và phiếu chờ duyệt (đi theo Luồng duyệt)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    label: str
    person: str = ''         # người liên quan trực tiếp; rỗng = việc này không gắn với ai
    roles: tuple = ()        # các vai được báo thêm
    type: str = 'general'    # quyết định bấm vào chuông thì mở màn nào


EVENTS = {
    'report_day': Event('Tóm tắt cuối ngày', roles=('CHU_DN', 'QUAN_LY'), type='report_day'),
    'lead_new': Event('Trực page, Seeding thêm khách mới', roles=('LEAD_TELE',), type='new_lead_from_page'),
    'customer_assigned': Event('Khách được giao', 'Tele, Sale được giao', type='customer_assigned'),
    'cskh_assigned': Event('Khách được giao chăm sóc', 'CSKH được giao', type='cskh_assigned'),
    'lead_taken': Event('Khách của mình bị thu hồi, giao người khác', 'Người đang giữ', type='call'),
    'lead_late': Event('Data để quá lâu chưa gọi', roles=('LEAD_TELE',), type='call'),
    'lead_slow': Event('Data của mình để quá lâu chưa gọi', 'Tele đang giữ', type='call'),
    'call_due': Event('Tới giờ gọi lại khách', 'Người phụ trách', type='call'),
    'return_new': Event('Tele xin hoàn số', roles=('LEAD_TELE',), type='return'),
    'return_done': Event('Xin hoàn số được duyệt hoặc từ chối', 'Người xin', type='call'),
    'complaint_new': Event('Khiếu nại mới', roles=('LEAD_CSKH',), type='complaint'),
    'complaint_severe': Event('Khiếu nại nghiêm trọng', roles=('LEAD_CSKH', 'QUAN_LY', 'CHU_DN'), type='complaint'),
    'complaint_mine': Event('Khiếu nại được giao cho mình, có thay đổi', 'Người phụ trách', type='complaint'),
    'complaint_doctor': Event('Khiếu nại chờ ý kiến bác sĩ', 'Bác sĩ được hỏi', type='complaint_doctor'),
    'complaint_contact': Event('Khiếu nại quá giờ chưa liên hệ khách', 'Người phụ trách', ('LEAD_CSKH',), 'complaint'),
    'complaint_late': Event('Khiếu nại quá hạn xử lý', 'Người phụ trách', ('LEAD_CSKH', 'QUAN_LY'), 'complaint'),
    'care_doctor': Event('CSKH nhờ bác sĩ gọi lại cho khách', 'Bác sĩ điều trị gần nhất', type='care_doctor'),
    'checkin': Event('Khách có hẹn đã đến', roles=('QUAN_LY', 'CHU_DN', 'LEAD_CSKH'), type='kh_checkin'),
    'walkin': Event('Khách vãng lai đến', 'Sale, CSKH của khách', ('QUAN_LY', 'CHU_DN', 'LEAD_CSKH'), 'walkin_arrived'),
    'room_assigned': Event('Khách được phân phòng', 'Bác sĩ, KTV, Sale được phân', ('LEAD_SALE', 'QUAN_LY', 'CHU_DN'), 'room_assigned'),
    'contract_pending': Event('Hợp đồng chờ duyệt', roles=('KE_TOAN',), type='hd_pending_kt'),
    'contract_approved': Event('Hợp đồng được duyệt', 'Người lập hợp đồng', type='hd_approved'),
    'contract_care': Event('Khách sẵn sàng chăm sóc sau khi duyệt hợp đồng', roles=('LEAD_CSKH',), type='hd_approved_cskh'),
    'contract_rejected': Event('Hợp đồng bị từ chối', 'Người lập hợp đồng', type='hd_rejected'),
    'contract_cancelled': Event('Đơn đã duyệt bị huỷ', 'Người lập đơn, người bán', ('CHU_DN',), 'order_changed'),
    'refund_ready': Event('Phiếu hoàn tiền duyệt xong, chờ chi', 'Người gửi phiếu', ('KE_TOAN',), 'refund'),
    'refund_paid': Event('Đã hoàn tiền cho khách', 'Người gửi phiếu', ('CHU_DN',), 'refund'),
    'payment_voided': Event('Phiếu thu bị huỷ', 'Người ghi phiếu', ('CHU_DN',), 'order_changed'),
    'photo_ask': Event('Marketing xin dùng ảnh khách', '', ('LEAD_MKT', 'QUAN_LY'), 'photo'),
    'photo_done': Event('Ảnh khách được duyệt, bị từ chối hoặc phải gỡ', 'Người xin, người đang dùng', (), 'photo'),
    'photo_drive': Event('Ảnh khách ngừng chép lên Google Drive, hoặc Drive sắp đầy', roles=('QUAN_LY', 'CHU_DN'), type='photo_drive'),
    'cash_reopened': Event('Ngày đã chốt két được mở lại', 'Người chốt', ('CHU_DN',), 'order_changed'),
    'tua_changed': Event('Tua bị thu hồi hoặc chia lại', 'Người bị thu hồi', ('QUAN_LY', 'CHU_DN', 'KE_TOAN')),
    'tua_rejected': Event('Tua bị từ chối', 'Người chia tua', ('LE_TAN', 'QUAN_LY', 'CHU_DN', 'KE_TOAN')),
    'machine_free': Event('Máy vừa trống, khách kế tiếp vào được', 'Người điều trị của khách kế tiếp', ('LE_TAN',)),
    'expense_ready': Event('Đề xuất chi duyệt xong, chờ ghi chi', 'Người đề xuất', ('KE_TOAN',)),
    'mkt_step': Event('Marketing: tới lượt làm hoặc duyệt', 'Người làm bước đó', type='mkt_task'),
    'mkt_soon': Event('Marketing: bước của mình sắp tới hạn', 'Người làm bước đó', type='mkt_task'),
    'mkt_late': Event('Marketing: một bước bị trễ hạn', 'Người làm bước đó, người quản lý Marketing', type='mkt_task'),
    'mkt_due': Event('Marketing: hạn của mình bị đổi', 'Người có hạn thay đổi', type='mkt_task'),
    'mkt_back': Event('Marketing: bài bị trả lại', 'Người phải sửa', type='mkt_task'),
    'mkt_comment': Event('Marketing: có trao đổi mới trong việc', 'Người đang làm, người tạo', type='mkt_task'),
    'mkt_shoot': Event('Marketing: có lịch quay, lịch quay đổi hoặc huỷ', 'Bác sĩ, người quay', type='mkt_shoot'),
    'mkt_seed': Event('Seeding: bài chờ duyệt, được duyệt hoặc trả lại', 'Người duyệt, người soạn', type='mkt_seed'),
    'seed_ask': Event('Seeding: khách hỏi chuyên môn, cần bác sĩ trả lời', 'Bác sĩ được hỏi', type='seed_ask'),
    'seed_chat': Event('Seeding: bác sĩ đã trả lời, khách được giao cho mình', 'Người lo khách đó', type='seed_chat'),
    'mkt_reply': Event('Marketing: câu trả lời mẫu chờ duyệt', 'Người duyệt', type='mkt_asset'),
    'holiday': Event('Sắp tới ngày nghỉ chung, đi làm bù', 'Người được nghỉ hoặc đi làm bù', type='holiday'),
    'ask_new': Event('Có việc bộ phận khác nhờ', 'Người nhận việc của bộ phận, người được giao', type='ask_todo'),
    'ask_answer': Event('Việc mình nhờ được nhận, làm xong hoặc từ chối', 'Người nhờ', type='ask_mine'),
    'mkt_request': Event('Marketing: có yêu cầu mới', roles=('LEAD_MKT',), type='mkt_request'),
    'mkt_answer': Event('Marketing: yêu cầu được trả lời hoặc làm xong', 'Người gửi yêu cầu', type='mkt_request'),
    'mkt_connect': Event('Kết nối quảng cáo bị mất hoặc sắp hết hạn', roles=('LEAD_MKT', 'CHU_DN'), type='mkt_connect'),
    'mkt_drive': Event('Kho tư liệu: một mail Drive mất quyền xem', roles=('LEAD_MKT', 'CHU_DN'), type='mkt_asset'),
    'mkt_decision': Event('Marketing: được giao việc ở họp tuần', 'Người được giao', type='mkt_decision'),
    'mkt_plan_done': Event('Marketing: kế hoạch tháng được duyệt hoặc trả lại', 'Người gửi kế hoạch', type='mkt_plan'),
    'inbox_wait': Event('Trực page: khách chờ trả lời quá lâu', 'Người phụ trách', ('LEAD_TRUC_PAGE', 'LEAD_MKT'), 'inbox'),
    'inbox_assigned': Event('Trực page: khách nhắn được giao cho mình', 'Người được giao', type='inbox'),
    'inbox_problem': Event('Khách báo có vấn đề qua tin nhắn', 'CSKH của khách', ('LEAD_CSKH',), 'complaint'),
    'stock_low': Event('Hàng xuống dưới mức tối thiểu', 'Người giữ kho cơ sở', ('QUAN_LY',), 'stock_low'),
    'stock_expiry': Event('Hàng sắp hết hạn', 'Người giữ kho cơ sở', ('QUAN_LY',), 'stock_low'),
    'stock_coming': Event('Có hàng chuyển kho đang tới', 'Người giữ kho nhận', type='stock'),
    'stock_short': Event('Nhận hàng chuyển kho bị thiếu', 'Người gửi hàng', ('QUAN_LY',), 'stock'),
    'stock_miss': Event('Buổi điều trị thiếu vật tư trong kho', 'Người giữ kho cơ sở', (), 'stock_miss'),
    'salary_done': Event('Bảng lương được duyệt hoặc đã trả', 'Người nhận lương'),
}


def rule(code):
    """{'person': có báo người liên quan không, 'roles': [vai]}"""
    from apps.cauhinh.services import get_setting
    e = EVENTS[code]
    return {'person': bool(e.person), 'roles': list(e.roles), **get_setting('notify.rules').get(code, {})}


def check_rules(v):
    from apps.accounts.models import ROLE_CHOICES
    if not isinstance(v, dict):
        raise ValueError('Dữ liệu không hợp lệ.')
    out = {}
    for code, r in v.items():
        if code not in EVENTS or not isinstance(r, dict) or not isinstance(r.get('person'), bool) or not isinstance(r.get('roles'), list):
            raise ValueError('Dữ liệu không hợp lệ.')
        fixed = dict(ROLE_CHOICES)
        if any(x not in fixed for x in r['roles']):
            raise ValueError('Có vai không tồn tại.')
        out[code] = {'person': r['person'] and bool(EVENTS[code].person), 'roles': [x for x in fixed if x in r['roles']]}
    return out
