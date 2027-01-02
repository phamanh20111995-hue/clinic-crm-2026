"""Khai báo mọi cài đặt. Thêm một quy tắc mới = thêm một dòng ở đây rồi gọi get_setting() ở nơi dùng.
Mặc định luôn bằng cách hệ thống đang chạy, để bật lên không làm ai mất việc."""
from dataclasses import dataclass

from rest_framework.exceptions import ValidationError

from apps.chat.events import check_rules
from apps.salary.rules import check_insurance, check_late_tiers, check_tax

DATE_PARTS = {'': '', 'YY': '%y', 'YYYY': '%Y', 'YYMM': '%y%m', 'YYYYMM': '%Y%m', 'YYMMDD': '%y%m%d', 'YYYYMMDD': '%Y%m%d'}
RESETS = {'none': '', 'year': '%Y', 'month': '%Y%m', 'day': '%Y%m%d'}
_NEEDS = {'none': 0, 'year': 1, 'month': 2, 'day': 3}
_HAS = {'': 0, 'YY': 1, 'YYYY': 1, 'YYMM': 2, 'YYYYMM': 2, 'YYMMDD': 3, 'YYYYMMDD': 3}
CODE_MAX = 20


def _bool(v):
    if not isinstance(v, bool):
        raise ValueError('Phải là bật hoặc tắt.')
    return v


def _int(lo, hi):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f'Phải là số từ {lo} đến {hi}.')
        return v
    return check


def _weekdays(v):
    if not isinstance(v, list) or any(d not in range(7) or isinstance(d, bool) for d in v) or len(set(v)) > 6:
        raise ValueError('Chọn từ 0 đến 6 ngày nghỉ.')
    return sorted(set(v))


def _hours(v):
    if not isinstance(v, list) or len(v) != 2 or any(isinstance(h, bool) or not isinstance(h, int) for h in v) or not 0 <= v[0] < v[1] <= 24:
        raise ValueError('Giờ đóng cửa phải sau giờ mở cửa.')
    return v


METHODS = {'cash': 'Tiền mặt', 'transfer': 'Chuyển khoản', 'card': 'Thẻ, QR', 'installment': 'Trả góp'}


def _methods(v):
    if not isinstance(v, list) or any(m not in METHODS for m in v) or not v:
        raise ValueError('Chọn ít nhất một hình thức.')
    return [m for m in METHODS if m in v]


def _clock(v):
    from datetime import time
    try:
        return f'{time.fromisoformat(v):%H:%M}'
    except (TypeError, ValueError):
        raise ValueError('Nhập giờ dạng 20:30.')


def _tax_code(v):
    if not isinstance(v, str) or not v:
        raise ValueError('Chọn một nhóm thuế.')
    return v


# Mức ban đầu, kế toán sửa được trong Cài đặt. company: GTGT khấu trừ, đã gồm trong giá. vat, pit: hộ kinh doanh, % trên doanh thu. null = không chịu thuế
_HKD = {'vat': {'chua_benh': None, 'tham_my': 5, 'ban_hang': 1}, 'pit': {'chua_benh': 2, 'tham_my': 2, 'ban_hang': 0.5}}
TAX_RATES = [{'from': '2025-07-01', 'company': {'chua_benh': None, 'tham_my': 8, 'ban_hang': 8}, **_HKD},
             {'from': '2027-01-01', 'company': {'chua_benh': None, 'tham_my': 10, 'ban_hang': 10}, **_HKD}]


def _message(v):
    if not isinstance(v, str) or not v.strip() or len(v) > 1000:
        raise ValueError('Nhập nội dung tin nhắn, tối đa 1.000 ký tự.')
    return v.strip()


def _photo_set(v):
    from .services import catalog_items
    if v != '' and not any(i.code == v for i in catalog_items('photo_set')):
        raise ValueError('Chọn một bộ góc trong danh mục.')
    return v


def _phases(v):
    if not isinstance(v, list) or not v or any(x not in ('truoc', 'sau') for x in v):
        raise ValueError('Chọn trước khi làm, sau khi làm hoặc cả hai.')
    return [x for x in ('truoc', 'sau') if x in v]


def _visit_codes(v):
    from .services import catalog_items
    have = [i.code for i in catalog_items('visit_type')]
    if not isinstance(v, list) or any(x not in have for x in v):
        raise ValueError('Loại lượt không hợp lệ.')
    return [x for x in have if x in v]


def _tax_rates(v):
    from datetime import date
    if not isinstance(v, list) or not v or len(v) > 40:
        raise ValueError('Cần ít nhất một mức thuế.')
    out = {}
    for row in v:
        try:
            day = date.fromisoformat(row['from']).isoformat()
            parts = {k: dict(row[k]) for k in ('company', 'vat', 'pit')}
        except (KeyError, TypeError, ValueError):
            raise ValueError('Ngày áp dụng hoặc mức thuế không hợp lệ.')
        for x in (n for p in parts.values() for n in p.values()):
            if x is not None and (isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 <= x <= 100):
                raise ValueError('Thuế suất từ 0 đến 100, hoặc để trống khi không chịu thuế.')
        if day in out:
            raise ValueError('Hai mức cùng một ngày áp dụng.')
        out[day] = {'from': day, **parts}
    return [out[k] for k in sorted(out)]


def _bank(v):
    if not isinstance(v, dict):
        raise ValueError('Dữ liệu không hợp lệ.')
    out = {k: ' '.join(str(v.get(k) or '').split())[:80] for k in ('bank', 'number', 'owner')}
    if any(out.values()) and not all(out.values()):
        raise ValueError('Nhập đủ ngân hàng, số tài khoản và chủ tài khoản, hoặc để trống cả ba.')
    if not all(c.isalnum() or c in ' .-' for c in out['number']):
        raise ValueError('Số tài khoản chỉ gồm chữ và số.')
    return out


def _week(v):
    """Giờ nhận lịch riêng từng thứ: {'0': ['08:00', '20:00'], '6': None}. Thứ không có thì theo giờ mở cửa. None: không nhận lịch."""
    if not isinstance(v, dict) or any(k not in '0123456' or len(k) != 1 for k in v):
        raise ValueError('Thứ trong tuần không hợp lệ.')
    if len(v) == 7 and not any(v.values()):
        raise ValueError('Phải nhận lịch ít nhất một ngày trong tuần.')
    return {k: x and _span(x) for k, x in sorted(v.items())}


def _choice(*allowed):
    def check(v):
        if v not in allowed:
            raise ValueError('Lựa chọn không hợp lệ.')
        return v
    return check


def _code(v):
    if not isinstance(v, dict):
        raise ValueError('Quy tắc mã không hợp lệ.')
    prefix = str(v.get('prefix', '')).strip().upper()
    date, reset, digits = v.get('date', ''), v.get('reset', 'none'), v.get('digits')
    if not 1 <= len(prefix) <= 6 or not prefix.isalnum():
        raise ValueError('Tiền tố gồm 1–6 chữ hoặc số, không có dấu cách hay gạch.')
    if date not in DATE_PARTS or reset not in RESETS:
        raise ValueError('Lựa chọn không hợp lệ.')
    if isinstance(digits, bool) or not isinstance(digits, int) or not 3 <= digits <= 8:
        raise ValueError('Số chữ số từ 3 đến 8.')
    if _HAS[date] < _NEEDS[reset]:
        raise ValueError('Đếm lại theo kỳ nào thì trong mã phải có thời gian của kỳ đó, nếu không mã sẽ trùng.')
    if len(prefix) + (len(date) + 1 if date else 0) + 1 + digits > CODE_MAX:
        raise ValueError(f'Mã dài quá {CODE_MAX} ký tự.')
    return {'prefix': prefix, 'date': date, 'reset': reset, 'digits': digits}


def _span(v):
    """Khoảng giờ ['08:30', '12:00']."""
    from datetime import time
    try:
        a, b = (time.fromisoformat(x) for x in v)
    except (TypeError, ValueError):
        raise ValueError('Giờ không hợp lệ.')
    if len(v) != 2 or a >= b:
        raise ValueError('Giờ sau phải lớn hơn giờ trước.')
    return [f'{a:%H:%M}', f'{b:%H:%M}']


def _slots(v):
    if not isinstance(v, list) or not v or any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 23 for x in v):
        raise ValueError('Chọn ít nhất một khung giờ.')
    return sorted(set(v))


def _expense_code(v):
    from .services import catalog_items
    if not any(i.code == v and i.is_active for i in catalog_items('expense')):
        raise ValueError('Chọn một loại chi đang dùng.')
    return v


def _expense_codes(v):
    from .services import catalog_items
    known = [i.code for i in catalog_items('expense')]
    if not isinstance(v, list) or any(x not in known for x in v):
        raise ValueError('Có loại chi không còn trong danh mục.')
    return [c for c in known if c in v]


def _dept_groups(v):
    """Nhóm bộ phận hay chọn cùng nhau khi thêm ngày nghỉ: [{name, depts}]."""
    from .services import catalog_items
    known, out = [i.code for i in catalog_items('work_dept')], []
    if not isinstance(v, list) or len(v) > 10:
        raise ValueError('Tối đa 10 nhóm.')
    for g in v:
        name = ' '.join(str(g.get('name') or '').split())[:60] if isinstance(g, dict) else ''
        depts = g.get('depts') if isinstance(g, dict) else None
        if not name or not isinstance(depts, list) or any(x not in known for x in depts):
            raise ValueError('Nhóm phải có tên và các bộ phận có trong danh mục.')
        if any(name.lower() == x['name'].lower() for x in out):
            raise ValueError(f'Có hai nhóm cùng tên "{name}".')
        out.append({'name': name, 'depts': [c for c in known if c in depts]})
    return out


def _lead_codes(v):
    from .services import catalog_items
    known = [i.code for i in catalog_items('lead_status')]
    if not isinstance(v, list) or any(x not in known for x in v):
        raise ValueError('Có trạng thái không còn trong danh mục.')
    return [c for c in known if c in v]


@dataclass(frozen=True)
class Def:
    default: object
    check: object
    label: str
    per_clinic: bool = True
    owner_only: bool = False      # chỉ Chủ DN đổi được


def _c(prefix, date, reset, digits):
    return {'prefix': prefix, 'date': date, 'reset': reset, 'digits': digits}


SETTINGS = {
    # Lịch hẹn
    'appt.need_operator': Def(True, _bool, 'Buổi điều trị phải có KTV hoặc BS mới cho khách về'),
    'appt.require_payment': Def(False, _bool, 'Bắt buộc có thu tiền mới được hoàn thành lịch'),
    'appt.session_usable': Def('submitted', _choice('submitted', 'approved', 'approved_paid'),
                               'Buổi trong gói dùng được khi hợp đồng', per_clinic=False),
    'appt.walkin_confirmed': Def(True, _bool, 'Khách vãng lai vào thẳng "đã đến"'),
    'appt.walkin_edit_only': Def(True, _bool, 'Lễ tân chỉ sửa giờ được lịch khách vãng lai'),
    'appt.hours': Def([7, 20], _hours, 'Giờ mở cửa'),
    'appt.week': Def({}, _week, 'Giờ nhận lịch từng thứ'),
    'appt.step': Def(30, _choice(15, 30, 60), 'Bước khung giờ khi tìm giờ trống (phút)'),
    'appt.conflict': Def('warn', _choice('warn', 'block', 'manager'), 'Khi trùng phòng, người, máy'),
    'appt.capacity': Def('auto', _choice('auto', 'fixed', 'none'), 'Cách tính số khách nhận cùng lúc'),
    'appt.capacity_fixed': Def(4, _int(1, 200), 'Số khách nhận cùng lúc'),
    'appt.overbook': Def(0, _int(0, 50), 'Nhận thêm so với sức chứa (%)'),
    'appt.need_params': Def(False, _bool, 'Phải điền đủ thông số của dịch vụ đã làm mới cho khách về'),
    'appt.session_reason': Def(True, _bool, 'Khách về mà không trừ buổi phải ghi lý do'),
    # Thu tiền
    'pay.methods': Def(list(METHODS), _methods, 'Hình thức thanh toán đang nhận'),
    'pay.bank': Def({'bank': '', 'number': '', 'owner': ''}, _bank, 'Tài khoản nhận chuyển khoản'),
    'pay.separate_verify': Def(True, _bool, 'Người ghi thu không được tự xác nhận phiếu của mình', per_clinic=False, owner_only=True),
    'pay.due_days': Def(30, _int(0, 365), 'Hẹn trả phần còn nợ, điền sẵn sau'),
    'pay.discount_flag': Def(30, _int(0, 100), 'Đơn giảm từ mức này thì đánh dấu lúc duyệt', per_clinic=False),
    'pay.need_seen': Def(True, _bool, 'Phải tích đã nhận tiền mới xác nhận được', per_clinic=False),
    # Két (luật: apps/contracts/cashday.py)
    'cash.lock_day': Def(True, _bool, 'Chốt két xong thì khoá phiếu tiền mặt của ngày đó', per_clinic=False, owner_only=True),
    'cash.limit': Def(20_000_000, _int(0, 10_000_000_000), 'Két giữ tối đa'),
    # Thuế (cách tính: apps/contracts/taxes.py)
    'tax.regime': Def('company', _choice('company', 'household'), 'Loại hình nộp thuế', owner_only=True),
    'tax.default': Def('tham_my', _tax_code, 'Dịch vụ chưa xếp nhóm thì tính là', per_clinic=False, owner_only=True),
    'tax.rates': Def(TAX_RATES, _tax_rates, 'Thuế suất theo nhóm', per_clinic=False, owner_only=True),
    # Ảnh khách (cách dùng: apps/customers/photos.py)
    'photo.default_set': Def('mat', _photo_set, 'Dịch vụ chưa chọn bộ góc thì dùng bộ', per_clinic=False),
    'photo.phases': Def(['truoc', 'sau'], _phases, 'Buổi điều trị cần ảnh', per_clinic=False),
    'photo.visits': Def(['dieu_tri', 'tu_van'], _visit_codes, 'Loại lượt cần chụp ảnh', per_clinic=False),
    'photo.remind': Def(True, _bool, 'Thiếu ảnh thì nhắc lúc hoàn thành buổi', per_clinic=False),
    'photo.remind_consent': Def(True, _bool, 'Nhắc khách ký đồng ý trước ảnh đầu tiên', per_clinic=False),
    'photo.stamp': Def(False, _bool, 'Tải ảnh xuống thì đóng dấu tên người tải', per_clinic=False),
    'photo.trash_days': Def(30, _int(1, 365), 'Ảnh xoá nằm thùng rác', per_clinic=False),
    'photo.need_approve': Def(False, _bool, 'Marketing dùng ảnh khách phải có người duyệt', per_clinic=False),
    'photo.consent_months': Def(0, _int(0, 120), 'Đồng ý quảng cáo, điền sẵn hạn', per_clinic=False),
    'photo.link_minutes': Def(15, _int(5, 120), 'Mã chụp bằng điện thoại dùng được trong', per_clinic=False),
    'photo.max_image': Def(50, _int(1, 200), 'Ảnh tối đa', per_clinic=False),
    'photo.max_video': Def(1000, _int(1, 5000), 'Video tối đa', per_clinic=False),
    'photo.folder_when': Def('mua', _choice('mua', 'den', 'anh'), 'Tạo thư mục trên Drive khi', per_clinic=False),
    'photo.drive_keep': Def(0, _int(0, 365), 'Chép lên Drive rồi thì giữ bản gốc trên máy chủ thêm', per_clinic=False),
    # Hạn dùng gói (cách tính: apps/contracts/expiry.py)
    'pack.from': Def('mua', _choice('mua', 'dau'), 'Hạn dùng gói tính từ', per_clinic=False),
    'pack.warn': Def(30, _int(0, 180), 'Báo gói sắp hết hạn trước', per_clinic=False),
    'pack.expired': Def('chan', _choice('chan', 'nhac'), 'Gói hết hạn mà khách còn buổi', per_clinic=False),
    # Huỷ, hoàn
    'sell.cancel_unused': Def(True, _bool, 'Chỉ huỷ được đơn khi khách chưa làm buổi nào'),
    'sell.refund_price': Def('order', _choice('order', 'list'), 'Buổi đã làm tính theo giá nào khi hoàn tiền'),
    'sell.refund_fee': Def(0, _int(0, 50), 'Phí hoàn tiền (%)'),
    'sell.refund_adjust': Def(True, _bool, 'Người duyệt được giảm số tiền hoàn', per_clinic=False),
    'sell.refund_separate': Def(True, _bool, 'Người gửi hoặc duyệt phiếu hoàn không được tự ghi đã chi', per_clinic=False, owner_only=True),
    'pay.expense_separate': Def(False, _bool, 'Người duyệt đề xuất chi không được tự ghi đã chi', per_clinic=False, owner_only=True),
    # Lý do kết thúc lượt
    'end.require_huy': Def(True, _bool, 'Bắt buộc có lý do khi huỷ', per_clinic=False),
    'end.require_khong_den': Def(True, _bool, 'Bắt buộc có lý do khi không đến', per_clinic=False),
    'end.require_chua_chot': Def(True, _bool, 'Bắt buộc có lý do khi chưa chốt', per_clinic=False),
    # Chăm sóc
    'care.low_sessions': Def(2, _int(0, 20), 'Báo sắp hết gói khi còn từ', per_clinic=False),
    'care.again_days': Def(3, _int(0, 60), 'CSKH gọi xong thì nhắc lại sau', per_clinic=False),
    'care.max_miss': Def(3, _int(0, 20), 'CSKH gọi hụt liên tiếp tối đa', per_clinic=False),
    'care.keep_days': Def(1, _int(0, 14), 'Tới mốc hỏi thăm mà chưa gọi được thì giữ thêm', per_clinic=False),
    'care.message': Def('Chào {ten}, {phong_kham} hỏi thăm sau buổi {dich_vu} ngày {ngay}. Hôm nay mình thấy thế nào ạ? Có gì bất thường mình chụp ảnh gửi lại giúp phòng khám nhé.', _message, 'Tin nhắn hỏi thăm', per_clinic=False),
    # Kho (cách dùng: apps/inventory)
    'stock.fefo': Def(True, _bool, 'Lô gần hết hạn xuất trước', per_clinic=False),
    'stock.auto_use': Def(True, _bool, 'Hoàn thành buổi thì tự trừ vật tư theo định mức', per_clinic=False),
    'stock.approve_out': Def(True, _bool, 'Huỷ hàng, trả nhà cung cấp phải duyệt', per_clinic=False),
    'stock.approve_count': Def(True, _bool, 'Kiểm kho lệch thì phải duyệt mới chỉnh tồn', per_clinic=False),
    'stock.hide_system': Def(True, _bool, 'Lúc đếm không hiện số phần mềm', per_clinic=False),
    'stock.expiry_days': Def(90, _int(1, 730), 'Báo sắp hết hạn trước', per_clinic=False),
    'stock.expiry_urgent': Def(30, _int(0, 365), 'Báo gấp khi còn', per_clinic=False),
    'stock.buy_days': Def(45, _int(7, 365), 'Gợi ý mua đủ dùng trong', per_clinic=False),
    'stock.expense': Def('vat_tu', _expense_code, 'Đề nghị mua hàng ghi vào loại chi', per_clinic=False),
    # Khiếu nại (cách dùng: apps/customers/complaints.py)
    'complaint.days_severe': Def(1, _int(1, 60), 'Hạn xử lý mức Nghiêm trọng', per_clinic=False),
    'complaint.days_mid': Def(3, _int(1, 60), 'Hạn xử lý mức Trung bình', per_clinic=False),
    'complaint.days_light': Def(7, _int(1, 60), 'Hạn xử lý mức Nhẹ', per_clinic=False),
    'complaint.contact_hours': Def(24, _int(0, 168), 'Phải liên hệ khách lần đầu trong', per_clinic=False),
    'complaint.tell_late': Def(True, _bool, 'Quá hạn thì báo người phụ trách, Lead CSKH, Quản lý', per_clinic=False),
    'complaint.need_doctor': Def(True, _bool, 'Khiếu nại chuyên môn phải có ý kiến bác sĩ mới đóng được', per_clinic=False),
    'complaint.need_cause': Def(True, _bool, 'Phải chọn nguyên nhân mới đóng được', per_clinic=False),
    'complaint.follow_days': Def(3, _int(0, 60), 'Xong rồi thì hỏi lại khách sau', per_clinic=False),
    'complaint.repeat': Def(3, _int(2, 50), 'Cùng dịch vụ, cùng nguyên nhân lặp lại từ', per_clinic=False),
    # Gọi khách (luật: apps/customers/calling.py)
    'call.hours': Def([8, 20], _hours, 'Giờ gọi khách', per_clinic=False),
    'call.retry_minutes': Def(30, _int(5, 1440), 'Không nghe thì tự hẹn gọi lại sau', per_clinic=False),
    'call.max_miss': Def(5, _int(0, 20), 'Gọi hụt liên tiếp tối đa', per_clinic=False),
    'lead.first_minutes': Def(10, _int(1, 1440), 'Data mới phải gọi trong', per_clinic=False),
    'lead.late_hours': Def(2, _int(0, 72), 'Data chưa gọi quá bao lâu thì báo Lead', per_clinic=False),
    'lead.auto_take': Def(False, _bool, 'Phần mềm tự thu hồi và chia lại', per_clinic=False),
    'lead.return_audio': Def(True, _bool, 'Xin hoàn số phải kèm ghi âm', per_clinic=False),
    'sale.unsold_days': Def(3, _int(0, 60), 'Khách chưa chốt, Sale gọi xong thì nhắc lại sau', per_clinic=False),
    # Ngày nghỉ, nghỉ phép (luật: apps/attendance/off.py)
    'work.groups': Def([{'name': 'Khối văn phòng', 'depts': ['mkt', 'seeding', 'truc', 'tele', 'cskh', 'ke_toan', 'hcns']},
                        {'name': 'Khối cơ sở', 'depts': ['sale', 'le_tan', 'thu_ngan', 'bs', 'ktv', 'quan_ly']}], _dept_groups, 'Nhóm bộ phận khi thêm ngày nghỉ', per_clinic=False),
    'work.notice_days': Def(3, _int(0, 30), 'Báo người được nghỉ trước mấy ngày', per_clinic=False),
    'work.leave_off': Def(True, _bool, 'Hạn việc tránh cả ngày nghỉ phép đã duyệt', per_clinic=False),
    # Tiền Marketing theo kế hoạch tháng (luật: apps/contracts/budget.py)
    'mkt.budget_skip': Def(True, _bool, 'Trong ngân sách thì bỏ bước Chủ doanh nghiệp', per_clinic=False, owner_only=True),
    'mkt.budget_over': Def(True, _bool, 'Vượt ngân sách hoặc chưa có kế hoạch thì thêm bước Chủ doanh nghiệp', per_clinic=False, owner_only=True),
    # Marketing
    'mkt.holiday': Def(True, _bool, 'Hạn việc bỏ qua ngày nghỉ của người làm', per_clinic=False),
    'mkt.brief_min': Def(0, _int(0, 20), 'Loại việc có mục đề bài thì cần ít nhất mấy mục mới bắt đầu làm', per_clinic=False),
    # giờ làm và hạn (luật: apps/marketing/clock.py)
    'mkt.work_am': Def(['08:30', '12:00'], _span, 'Giờ làm buổi sáng của Marketing', per_clinic=False),
    'mkt.work_pm': Def(['13:30', '17:30'], _span, 'Giờ làm buổi chiều của Marketing', per_clinic=False),
    'mkt.work_off': Def([6], _weekdays, 'Ngày nghỉ trong tuần của Marketing', per_clinic=False),
    'mkt.remind': Def(2, _int(0, 24), 'Báo người làm trước hạn mấy giờ làm việc', per_clinic=False),
    'mkt.clash': Def(True, _bool, 'Báo khi giao việc trùng giờ', per_clinic=False),
    'mkt.real_last': Def(30, _int(5, 200), 'Thời gian làm thật lấy từ mấy lần gần nhất', per_clinic=False),
    'mkt.real_min': Def(5, _int(1, 50), 'Có từ mấy lần làm mới hiện thời gian làm thật', per_clinic=False),
    'mkt.real_gap': Def(20, _int(5, 200), 'Thời gian làm thật lệch quá mấy % thì tô đỏ', per_clinic=False),
    'mkt.need_version': Def(False, _bool, 'Phải nộp bản làm mới được gửi duyệt', per_clinic=False),
    'mkt.need_consent': Def(True, _bool, 'Có ảnh khách thì phải có đồng ý dùng ảnh mới được đăng', per_clinic=False),
    'mkt.fix_block': Def(True, _bool, 'Còn ghi chú sửa chưa xong thì không chuyển bước', per_clinic=False),
    'mkt.post_by_writer': Def(True, _bool, 'Ai viết bài thì người đó đăng', per_clinic=False),
    'mkt.asset_auto': Def(True, _bool, 'Bài đăng xong tự vào Kho tư liệu', per_clinic=False),
    'mkt.consent_soon': Def(14, _int(0, 90), 'Báo sắp hết hạn dùng ảnh trước mấy ngày', per_clinic=False),
    'mkt.drive_gap': Def(60, _int(15, 1440), 'Mấy phút xem Drive một lần để lấy tư liệu mới', per_clinic=False),
    'mkt.reply_doctor': Def(False, _bool, 'Câu trả lời mẫu phải bác sĩ duyệt', per_clinic=False),
    'mkt.seed_gap': Def(7, _int(0, 60), 'Hai bài trong cùng nhóm cách nhau ít nhất mấy ngày', per_clinic=False),
    'mkt.seed_approve': Def(True, _bool, 'Bài seeding phải được duyệt trước khi gửi nhóm', per_clinic=False),
    'mkt.seed_wait': Def(30, _int(1, 1440), 'Báo đỏ khi khách nhắn nick chưa được trả lời quá mấy phút', per_clinic=False),
    'mkt.seed_follow': Def(2, _int(1, 30), 'Hẹn nhắn lại sau mấy ngày', per_clinic=False),
    'mkt.seed_photo': Def(True, _bool, 'Nhắc xin ảnh khi tạo khách từ seeding', per_clinic=False),
    'mkt.seed_repeat': Def('first', _choice('first', 'old'), 'Số đã có mà nhắn nick thì tính cho ai', per_clinic=False),
    'mkt.seed_repeat_days': Def(30, _int(1, 365), 'Số cũ quá mấy ngày thì tính cho seeding', per_clinic=False),
    'mkt.w_impact': Def(2, _int(0, 10), 'Điểm yêu cầu: hệ số tác động', per_clinic=False),
    'mkt.w_urgent': Def(1, _int(0, 10), 'Điểm yêu cầu: hệ số độ gấp', per_clinic=False),
    'mkt.plan_submit_day': Def(28, _int(1, 31), 'Hạn gửi kế hoạch tháng sau', per_clinic=False),
    'mkt.plan_approve_day': Def(30, _int(1, 31), 'Hạn duyệt kế hoạch tháng sau', per_clinic=False),
    'mkt.plan_carry': Def(True, _bool, 'Chưa duyệt kịp thì chương trình lâu dài chạy tiếp ngân sách cũ', per_clinic=False),
    'mkt.cost_lock_days': Def(3, _int(0, 60), 'Nhân viên tự sửa được chi phí trong mấy ngày', per_clinic=False),
    'mkt.warn_times': Def(3, _int(0, 20), 'Hỏi lại khi chi phí ngày lệch mức thường mấy lần', per_clinic=False),
    'mkt.over_pct': Def(100, _int(50, 200), 'Báo vượt ngân sách khi chi đến (%)', per_clinic=False),
    'mkt.cpl_over_pct': Def(10, _int(0, 200), 'Báo SĐT đắt khi cao hơn kế hoạch (%)', per_clinic=False),
    'mkt.lead_low_pct': Def(60, _int(0, 100), 'Báo thiếu SĐT khi dưới mấy % nhịp', per_clinic=False),
    'mkt.lead_slow_pct': Def(85, _int(0, 100), 'Báo chậm hơn nhịp khi dưới mấy % nhịp', per_clinic=False),
    'mkt.do_pct': Def(80, _int(0, 100), 'Thẻ số tô đỏ khi dưới mấy % nhịp', per_clinic=False),
    'mkt.min_sample': Def(10, _int(1, 200), 'Đủ bao nhiêu người mới kết luận điểm nghẽn', per_clinic=False),
    'mkt.mix_gap': Def(8, _int(0, 50), 'Trụ cột nội dung lệch quá mấy % thì báo', per_clinic=False),
    'mkt.money_refund': Def(True, _bool, 'Tiền thu trừ tiền đã hoàn', per_clinic=False),
    'mkt.money_orders': Def('all', _choice('all', 'first'), 'Tiền thu tính những đơn nào', per_clinic=False),
    'mkt.cost_scope': Def('ads', _choice('ads', 'all'), 'Thu trên chi phí tính trên chi phí nào', per_clinic=False),
    'mkt.expense_ads': Def(['nap_ads'], _expense_codes, 'Loại chi là nạp tài khoản quảng cáo', per_clinic=False),
    'mkt.expense_other': Def(['mkt'], _expense_codes, 'Loại chi là chi phí khác của Marketing', per_clinic=False),
    'mkt.capacity': Def(5, _int(1, 14), 'Mỗi người mấy ngày công một tuần', per_clinic=False),
    'mkt.slow_pct': Def(30, _int(1, 100), 'Khâu trễ quá mấy % số lần thì tô đỏ', per_clinic=False),
    'mkt.ad_min_cost': Def(1500000, _int(0, 100000000), 'Mẫu quảng cáo chi từ bao nhiêu mới kết luận', per_clinic=False),
    'mkt.ad_hook': Def(25, _int(0, 100), 'Dừng xem 3 giây dưới mấy % là mở đầu yếu', per_clinic=False),
    'mkt.ad_freq': Def(3, _int(1, 50), 'Một người gặp lại quá mấy lần là mẫu đã nhàm', per_clinic=False),
    'mkt.video_keep': Def(20, _int(0, 100), 'Xem hết dưới mấy % là tụt giữa video', per_clinic=False),
    'mkt.post_days': Def(7, _int(0, 60), 'Bài đăng đủ mấy ngày mới chấm', per_clinic=False),
    'mkt.post_good': Def(120, _int(100, 1000), 'Bài tốt khi đạt từ mấy % mức giữa', per_clinic=False),
    'mkt.post_bad': Def(80, _int(0, 100), 'Bài kém khi dưới mấy % mức giữa', per_clinic=False),
    'mkt.post_min': Def(2, _int(1, 50), 'Có từ mấy bài khác cùng kênh, cùng loại mới so', per_clinic=False),
    'mkt.post_window': Def(180, _int(30, 730), 'So với bài đăng trong mấy ngày gần nhất', per_clinic=False),
    'mkt.point_video': Def(3, _int(0, 100), 'Điểm sản lượng một video', per_clinic=False),
    'mkt.point_image': Def(1, _int(0, 100), 'Điểm sản lượng một ảnh', per_clinic=False),
    'mkt.post_hours': Def([8, 12, 19, 20], _slots, 'Khung giờ trên Lịch đăng', per_clinic=False),
    'mkt.shoot_minutes': Def(90, _int(15, 720), 'Một buổi quay dài sẵn mấy phút', per_clinic=False),
    # Trực page (luật: apps/inbox/core.py)
    'inbox.sla': Def(5, _int(1, 1440), 'Trả lời khách trong', per_clinic=False),
    'inbox.sla_lead': Def(15, _int(0, 1440), 'Báo Lead khi khách chờ quá', per_clinic=False),
    'inbox.hours': Def([8, 22], _hours, 'Giờ trực', per_clinic=False),
    'inbox.need_photo': Def(False, _bool, 'Bắt buộc có ảnh mới giao Tele', per_clinic=False),
    'inbox.auto_take': Def(True, _bool, 'Ai trả lời trước thì nhận hội thoại', per_clinic=False),
    'inbox.auto_done': Def(True, _bool, 'Tạo khách xong thì hội thoại chuyển Hoàn tất', per_clinic=False),
    'inbox.follow': Def(2, _int(1, 30), 'Hẹn nhắn lại sau mấy ngày', per_clinic=False),
    # Khách và chương trình (cách tính: apps/marketing/results.py)
    'mkt.lead_need_program': Def(False, _bool, 'Bắt buộc chọn chương trình khi tạo khách', per_clinic=False),
    'mkt.lead_first': Def(True, _bool, 'Khách cũ nhắn lại vẫn tính cho chương trình đầu tiên', per_clinic=False),
    'mkt.program_after_days': Def(7, _int(0, 60), 'Chương trình đã kết thúc vẫn chọn được thêm mấy ngày', per_clinic=False),
    'mkt.lead_skip': Def(['hoan_so'], _lead_codes, 'Trạng thái không tính là SĐT', per_clinic=False),
    'mkt.arrive_when': Def('arrived', _choice('arrived', 'consult', 'done'), 'Thế nào là khách đến', per_clinic=False),
    'mkt.close_when': Def('approved', _choice('submitted', 'approved', 'paid'), 'Thế nào là khách chốt', per_clinic=False),
    'mkt.event_month': Def('cutoff', _choice('cutoff', 'lead', 'event'), 'Khách đến, chốt tính vào tháng nào', per_clinic=False),
    'mkt.cutoff_day': Def(10, _int(1, 28), 'Ngày chốt của tháng sau', per_clinic=False),
    # Tài khoản (apps/accounts/security.py). Nới lỏng là giảm bảo mật nên chỉ Chủ DN đổi được
    'auth.invite_days': Def(7, _int(1, 30), 'Hạn của link mời', per_clinic=False, owner_only=True),
    'auth.min_password': Def(8, _int(8, 30), 'Mật khẩu tối thiểu', per_clinic=False, owner_only=True),
    'auth.tries': Def(5, _int(3, 20), 'Nhập sai mật khẩu liên tiếp', per_clinic=False, owner_only=True),
    'auth.forgot': Def(True, _bool, 'Nhân viên tự lấy lại mật khẩu', per_clinic=False, owner_only=True),
    'auth.code_minutes': Def(10, _int(3, 30), 'Mã xác thực dùng được trong', per_clinic=False, owner_only=True),
    'auth.need_handover': Def(True, _bool, 'Bắt buộc chọn người nhận việc khi khoá', per_clinic=False, owner_only=True),
    # Thông báo (danh sách việc: apps/chat/events.py). Chỉ lưu việc đã chỉnh khác mặc định.
    'report.back_days': Def(90, _int(14, 365), 'Khách quay lại tính trong', per_clinic=False),
    'report.idle_days': Def(90, _int(14, 730), 'Coi là lâu chưa đến khi quá', per_clinic=False),
    'report.close_days': Def(30, _int(1, 365), 'Tính là chốt khi có đơn trong', per_clinic=False),
    'report.wait_minutes': Def(15, _int(1, 240), 'Coi là khách chờ lâu khi quá', per_clinic=False),
    'report.min_sample': Def(10, _int(1, 1000), 'Chỉ cảnh báo khi có từ', per_clinic=False),
    'report.no_show_pct': Def(15, _int(1, 100), 'Tỷ lệ không đến quá', per_clinic=False),
    'report.care_pct': Def(85, _int(1, 100), 'CSKH gọi đúng hạn dưới', per_clinic=False),
    'report.drop_pct': Def(20, _int(1, 100), 'Thực thu giảm so kỳ trước quá', per_clinic=False),
    'report.norm_pct': Def(20, _int(1, 500), 'Vật tư dùng vượt định mức quá', per_clinic=False),
    'report.digest': Def(True, _bool, 'Gửi tóm tắt cuối ngày', per_clinic=False),
    'report.digest_at': Def('20:30', _clock, 'Giờ gửi tóm tắt', per_clinic=False),
    'notify.rules': Def({}, check_rules, 'Thông báo', per_clinic=False),
    # Lương (cách tính: apps/salary/rules.py)
    'salary.tax': Def([], check_tax, 'Thuế TNCN', per_clinic=False),
    'salary.insurance': Def([], check_insurance, 'Bảo hiểm bắt buộc', per_clinic=False),
    'salary.late_mode': Def('personal', _choice('off', 'personal', 'all'), 'Trừ lương khi đi muộn'),
    'salary.late_tiers': Def([[5, 5000], [None, 50000]], check_late_tiers, 'Mức trừ đi muộn chung'),
    'salary.hours_per_day': Def(8, _int(1, 24), 'Một ngày công bằng bao nhiêu giờ'),
    'salary.days_off': Def([6], _weekdays, 'Ngày nghỉ trong tuần khi chưa xếp ca'),
    'salary.separate_pay': Def(True, _bool, 'Người duyệt lương không được tự ghi đã trả', per_clinic=False, owner_only=True),
    'comm.tele_first_only': Def(True, _bool, 'Tele chỉ hưởng hoa hồng hợp đồng đầu tiên của khách', per_clinic=False),
    'comm.sale_tua': Def(False, _bool, 'Sale cũng được hưởng tiền tua'),
    # Quy tắc đánh mã
    'code.contract': Def(_c('HĐ', 'YYYY', 'year', 4), _code, 'Mã hợp đồng'),
    'code.deposit': Def(_c('DC', '', 'none', 4), _code, 'Mã phiếu cọc'),
    'code.refund': Def(_c('HT', '', 'none', 4), _code, 'Mã phiếu hoàn tiền'),
    'code.cash_in': Def(_c('PT', '', 'none', 4), _code, 'Mã phiếu thu khác'),
    'code.expense': Def(_c('DXC', '', 'none', 4), _code, 'Mã đề xuất chi'),
    'code.mkt_task': Def(_c('ND', '', 'none', 4), _code, 'Mã việc Marketing', per_clinic=False),
    'code.mkt_request': Def(_c('YC', '', 'none', 4), _code, 'Mã nhờ bộ phận khác', per_clinic=False),
    'code.mkt_seed': Def(_c('SD', '', 'none', 4), _code, 'Mã bài seeding', per_clinic=False),
    'code.complaint': Def(_c('KN', '', 'none', 4), _code, 'Mã khiếu nại, góp ý', per_clinic=False),
    'code.stock_entry': Def(_c('PN', 'YYYYMMDD', 'day', 3), _code, 'Mã phiếu nhập kho', per_clinic=False),
    'code.stock_use': Def(_c('XD', '', 'none', 4), _code, 'Mã phiếu xuất dùng', per_clinic=False),
    'code.stock_move': Def(_c('CK', '', 'none', 4), _code, 'Mã phiếu chuyển kho', per_clinic=False),
    'code.stock_scrap': Def(_c('XH', '', 'none', 4), _code, 'Mã phiếu huỷ hàng', per_clinic=False),
    'code.stock_return': Def(_c('TN', '', 'none', 4), _code, 'Mã phiếu trả nhà cung cấp', per_clinic=False),
    'code.stock_count': Def(_c('KK', '', 'none', 4), _code, 'Mã phiếu kiểm kho', per_clinic=False),
}


def clean(key, value):
    if key not in SETTINGS:
        raise ValidationError({'detail': f'Không có cài đặt "{key}".'})
    try:
        return SETTINGS[key].check(value)
    except ValueError as e:
        raise ValidationError({'detail': f'{SETTINGS[key].label}: {e}'})
