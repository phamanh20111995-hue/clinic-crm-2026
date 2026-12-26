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


def _wait_data(d):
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
    clean_data: object = None        # dict -> dict, ValueError nếu sai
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
