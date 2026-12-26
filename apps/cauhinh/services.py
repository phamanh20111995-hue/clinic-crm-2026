"""Nơi duy nhất đọc/ghi cài đặt. Code nghiệp vụ chỉ gọi get_setting(), không tự giữ con số hay danh sách."""
import time

from django.db import transaction

from apps.audit.services import log
from apps.quyen.services import can

from .models import CatalogItem, Setting
from .registry import SETTINGS, clean

_TTL = 5   # giây: chạy nhiều tiến trình thì tiến trình khác thấy giá trị mới sau tối đa chừng này
_cache = {}


def _cached(name, load):
    hit = _cache.get(name)
    if hit and time.monotonic() - hit[0] < _TTL:
        return hit[1]
    value = load()
    _cache[name] = (time.monotonic(), value)
    return value


def clear_cache():
    _cache.clear()


def _all_settings():
    return _cached('settings', lambda: {(s.key, s.clinic_id): s.value for s in Setting.objects.all()})


def get_setting(key, clinic_id=None):
    """Cài riêng của cơ sở → cài chung → mặc định."""
    rows, d = _all_settings(), SETTINGS[key]
    if d.per_clinic and clinic_id is not None and (key, clinic_id) in rows:
        return rows[key, clinic_id]
    return rows.get((key, None), d.default)


def is_overridden(key, clinic_id):
    return (key, clinic_id) in _all_settings()


def can_edit_settings(user):
    return can(user, 'settings.update')


@transaction.atomic
def save_settings(user, values, clinic_id=None):
    """values: {key: giá trị}. None = bỏ cài đặt này (cơ sở quay về dùng chung, toàn hệ quay về mặc định)."""
    from rest_framework.exceptions import PermissionDenied, ValidationError
    clear_cache()
    for key, value in values.items():
        if key not in SETTINGS:
            clean(key, value)
        if clinic_id is not None and not SETTINGS[key].per_clinic:
            raise ValidationError({'detail': f'"{SETTINGS[key].label}" chỉ cài chung toàn hệ, không cài riêng cơ sở.'})
        if SETTINGS[key].owner_only and user.role != 'CHU_DN':
            raise PermissionDenied('Mục này chỉ Chủ doanh nghiệp đổi được.')
        row = Setting.objects.select_for_update().filter(key=key, clinic_id=clinic_id).first()
        old = row.value if row else get_setting(key, clinic_id)
        if value is None:
            if row:
                target_id = row.pk
                row.delete()
                row.pk = target_id
                clear_cache()
                log(user, 'setting.reset', row, summary=SETTINGS[key].label,
                    changes={key: [old, get_setting(key, clinic_id)]}, clinic_id=clinic_id)
            continue
        value = clean(key, value)
        if row is None:
            row = Setting(key=key, clinic_id=clinic_id)
        elif row.value == value:
            continue
        row.value, row.updated_by = value, user
        row.save()
        if old != value:
            log(user, 'setting.update', row, summary=SETTINGS[key].label, changes={key: [old, value]}, clinic_id=clinic_id)
        clear_cache()
    clear_cache()
    transaction.on_commit(clear_cache)


def check_methods(clinic_id, amounts):
    """amounts: {hình thức: số tiền}. Có tiền ở hình thức đang tắt thì báo lỗi."""
    from rest_framework.exceptions import ValidationError
    from .registry import METHODS
    allowed = get_setting('pay.methods', clinic_id)
    for m, amount in amounts.items():
        if amount and m not in allowed:
            raise ValidationError({'detail': f'Cơ sở đang tắt hình thức "{METHODS[m]}".'})


# ---- danh mục (đọc) ----
def catalog_items(kind):
    return _cached(f'cat:{kind}', lambda: list(CatalogItem.objects.filter(kind=kind)))


def catalog_name(kind, code):
    """Tên đang hiển thị của một mã; mã lạ (dữ liệu cũ) thì trả chính nó."""
    return next((i.name for i in catalog_items(kind) if i.code == code), code)


def catalog_data(kind, code):
    """Ô riêng của một mã; mã lạ thì {}."""
    return next((i.data for i in catalog_items(kind) if i.code == code), {})


def codes_with(kind, flag):
    """Các mã đang bật một cờ, gồm cả mục đã ngưng (khách cũ còn mang mã đó)."""
    return [i.code for i in catalog_items(kind) if i.data.get(flag)]


def check_catalog_code(kind, code, current=None):
    """Mã mới phải có trong danh mục và còn dùng; giữ nguyên giá trị cũ thì luôn được."""
    from rest_framework.exceptions import ValidationError
    if code == current or any(i.code == code and i.is_active for i in catalog_items(kind)):
        return code
    raise ValidationError('Giá trị này không có trong danh mục hoặc đã ngưng dùng.')
