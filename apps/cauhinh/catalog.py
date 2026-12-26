"""Khai báo các loại danh mục: có màu không, ô riêng, dữ liệu ban đầu, đếm chỗ đang dùng."""
import unicodedata
from dataclasses import dataclass

from django.apps import apps as django_apps


def _customers(**f):
    return django_apps.get_model('customers', 'Customer').objects.filter(is_deleted=False, **f).count()


def _appts(item):
    return django_apps.get_model('appointments', 'Appointment').objects.filter(end_reason=item).count()


def _rename_group(item, old):
    """Hồ sơ khách lưu thẳng tên nhóm nên đổi tên nhóm phải đổi theo."""
    django_apps.get_model('customers', 'Customer').objects.filter(customer_group=old).update(customer_group=item.name)


def _flag(d, key):
    if not isinstance(d.get(key, False), bool):
        raise ValueError('Lựa chọn không hợp lệ.')
    return d.get(key, False)


def _whole(d, key, lo, hi, what):
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f'{what} từ {lo} đến {hi}.')
    return v


def _visit_data(d, item):
    """minutes: độ dài trên lịch · treat: vào hàng chờ điều trị và trừ buổi khi cho về."""
    fixed = {'tu_van': False, 'dieu_tri': True}      # nút Chuyển điều trị, chia tua, chọn Sale dựa vào hai loại này
    treat = fixed.get(item.code) if item and item.code in fixed else _flag(d, 'treat')
    return {'minutes': _whole(d, 'minutes', 5, 480, 'Số phút'), 'treat': treat}


def _lead_data(d, item):
    """queue: khách còn nằm trong hàng chờ gọi của Tele."""
    return {'queue': True if item and item.code == 'chua_goi' else _flag(d, 'queue')}


def _partner_data(d, item):
    """type: vay thì chờ giải ngân, thẻ thì tiền về ngay · days: số ngày làm việc · skip: thứ không chuyển tiền."""
    if d.get('type') not in ('vay_tieu_dung', 'the_tin_dung'):
        raise ValueError('Chọn cách tiền về.')
    skip = d.get('skip', [])
    if not isinstance(skip, list) or any(x not in range(7) or isinstance(x, bool) for x in skip) or len(set(skip)) > 6:
        raise ValueError('Chọn từ 0 đến 6 ngày không chuyển tiền.')
    return {'type': d['type'], 'days': _whole(d, 'days', 0, 60, 'Số ngày'), 'skip': sorted(set(skip))}


def _rename_partner(item, old):
    """Khoản trả góp và hợp đồng chờ duyệt lưu thẳng tên bên trả góp."""
    django_apps.get_model('contracts', 'Installment').objects.filter(provider=old).update(provider=item.name)
    for c in django_apps.get_model('contracts', 'Contract').objects.filter(installment_info__provider=old):
        c.installment_info['provider'] = item.name
        c.save(update_fields=['installment_info'])


def _wait_data(d, item):
    froms, levels = ('cho', 'phong', 'qua_gio'), ('cam', 'do', 'nhay')
    minutes = d.get('minutes')
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 240:
        raise ValueError('Số phút từ 1 đến 240.')
    if d.get('from') not in froms or d.get('level') not in levels:
        raise ValueError('Lựa chọn không hợp lệ.')
    clinic = d.get('clinic')
    if clinic is not None and not django_apps.get_model('accounts', 'Clinic').objects.filter(pk=clinic).exists():
        raise ValueError('Cơ sở không tồn tại.')
    return {'from': d['from'], 'minutes': minutes, 'level': d['level'], 'message': str(d.get('message') or '')[:120], 'clinic': clinic}


@dataclass(frozen=True)
class Kind:
    label: str
    seeds: tuple                     # (code, name, color, is_system, data)
    used: object = None              # item -> số chỗ đang dùng
    has_color: bool = False
    clean_data: object = None        # (dict, mục đang sửa | None) -> dict, ValueError nếu sai
    on_rename: object = None


def _s(code, name, color='', system=False, **data):
    return (code, name, color, system, data)


KINDS = {
    'source': Kind('Nguồn khách', (
        _s('facebook', 'Facebook'), _s('tiktok', 'TikTok'), _s('zalo', 'Zalo'), _s('google', 'Google/Maps'),
        _s('instagram', 'Instagram'), _s('gioi_thieu', 'Giới thiệu'),
        _s('walkin', 'Walk-in', system=True), _s('khac', 'Không xác định', system=True),
    ), used=lambda i: _customers(source=i.code)),
    'group': Kind('Nhóm khách', (
        _s('khach_moi', 'Khách mới', '#0369a1'), _s('khach_thuong', 'Khách thường', '#475569'),
        _s('khach_than_thiet', 'Khách thân thiết', '#15803d'), _s('vip', 'VIP', '#92400e'),
        _s('vvip', 'VVIP', '#7c3aed'), _s('khach_gioi_thieu', 'Khách giới thiệu', '#0f766e'),
        _s('khach_noi_bo', 'Khách nội bộ', '#334155'),
    ), used=lambda i: _customers(customer_group=i.name), has_color=True, on_rename=_rename_group),
    'end_huy': Kind('Lý do huỷ lịch', (
        _s('khach_ban', 'Khách bận'), _s('noi_khac', 'Đổi sang nơi khác'), _s('khong_lien_lac', 'Không liên lạc được'),
    ), used=_appts),
    'end_khong_den': Kind('Lý do không đến', (
        _s('quen_lich', 'Quên lịch'), _s('khong_nghe_may', 'Gọi không nghe máy'),
    ), used=_appts),
    'end_chua_chot': Kind('Lý do chưa chốt', (
        _s('gia_cao', 'Giá cao'), _s('hoi_gia_dinh', 'Cần hỏi gia đình'),
        _s('tham_khao', 'Muốn tham khảo thêm'), _s('o_xa', 'Ở xa'),
    ), used=_appts),
    'wait_rule': Kind('Cảnh báo khách chờ', (
        _s('cho_lau', 'Khách chờ lâu', **{'from': 'cho', 'minutes': 15, 'level': 'do', 'message': '', 'clinic': None}),
        _s('phong_lau', 'Ở trong phòng lâu', **{'from': 'phong', 'minutes': 45, 'level': 'do', 'message': '', 'clinic': None}),
    ), clean_data=_wait_data),
    'visit_type': Kind('Loại lượt hẹn', (
        _s('tu_van', 'Tư vấn', '#1d4ed8', True, minutes=30, treat=False), _s('dieu_tri', 'Điều trị', '#15803d', True, minutes=60, treat=True),
        _s('tai_kham', 'Tái khám', '#6d28d9', minutes=30, treat=False), _s('khieu_nai', 'Khiếu nại', '#991b1b', minutes=30, treat=False),
    ), used=lambda i: django_apps.get_model('appointments', 'Appointment').objects.filter(visit_type=i.code).count(),
        has_color=True, clean_data=_visit_data),
    'lead_status': Kind('Trạng thái data', (
        _s('chua_goi', 'Chưa gọi', '#6b7280', True, queue=True), _s('da_goi', 'Đã gọi', '#1d4ed8', True, queue=True),
        _s('khong_nghe', 'Không nghe máy', '#c2410c', queue=True), _s('thue_bao', 'Thuê bao', '#c2410c', queue=False),
        _s('sai_so', 'Sai số', '#b91c1c', True, queue=False), _s('tu_choi', 'Từ chối', '#b91c1c', queue=False),
        _s('hoan_so', 'Hoàn số', '#c2410c', True, queue=False), _s('dat_lich', 'Đặt lịch', '#15803d', True, queue=False),
        _s('hen_goi', 'Hẹn gọi lại', '#a16207', queue=True), _s('can_tv', 'Cần tư vấn thêm', '#a16207', queue=True),
        _s('khong_qt', 'Không quan tâm', '#6b7280', queue=False),
        _s('cho_phan_cskh', 'Chờ phân CSKH', '#7c3aed', True, queue=False), _s('dang_cham_soc', 'Đang chăm sóc', '#7c3aed', True, queue=False),
    ), used=lambda i: _customers(status=i.code), has_color=True, clean_data=_lead_data),
    'expense': Kind('Loại chi', (
        _s('co_so', 'Chi phí cơ sở / chi nhánh'), _s('vat_tu', 'Vật tư / thuốc'), _s('van_phong_pham', 'Văn phòng phẩm'),
        _s('tele', 'Tele / Data'), _s('mkt', 'Marketing'), _s('cskh', 'CSKH'), _s('sale', 'Sale'),
        _s('hoa_don_vat', 'Lấy hóa đơn VAT về công ty'), _s('luong_ung', 'Tạm ứng / lương', system=True), _s('khac', 'Khác', system=True),
    ), used=lambda i: django_apps.get_model('contracts', 'ExpenseRequest').objects.filter(category=i.code, is_deleted=False).count()),
    'instal_partner': Kind('Bên trả góp', tuple(
        _s(code, name, type='vay_tieu_dung', days=1, skip=[4, 5, 6]) for code, name in (
            ('home_credit', 'Home Credit'), ('fe_credit', 'FE Credit'), ('hd_saison', 'HD Saison'), ('mcredit', 'Mcredit'),
            ('shinhan_finance', 'Shinhan Finance'))
    ) + (_s('vnpay', 'VNPAY', type='the_tin_dung', days=0, skip=[]),),
        used=lambda i: django_apps.get_model('contracts', 'Installment').objects.filter(provider=i.name).count(),
        clean_data=_partner_data, on_rename=_rename_partner),
}


def make_code(name, taken):
    """'Khách bận' -> 'khach_ban'; trùng thì thêm số."""
    s = unicodedata.normalize('NFD', name.replace('đ', 'd').replace('Đ', 'D'))
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()
    base = '_'.join(''.join(c if c.isascii() and c.isalnum() else ' ' for c in s).split())[:16].strip('_') or 'muc'
    code, n = base, 2
    while code in taken:
        code, n = f'{base}_{n}', n + 1
    return code


def seed_catalogs(sender=None, using='default', **kwargs):
    """Chạy sau migrate: loại danh mục nào còn trống thì nạp dữ liệu ban đầu. Đã có dữ liệu thì không đụng vào."""
    from .models import CatalogItem
    for kind, k in KINDS.items():
        if CatalogItem.objects.using(using).filter(kind=kind).exists():
            continue
        CatalogItem.objects.using(using).bulk_create([
            CatalogItem(kind=kind, code=c, name=n, color=color, is_system=system, order=i, data=data)
            for i, (c, n, color, system, data) in enumerate(k.seeds)])
