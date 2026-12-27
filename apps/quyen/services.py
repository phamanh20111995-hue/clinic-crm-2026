"""Nơi duy nhất trả lời "người này được làm gì". View và serializer chỉ gọi can() / scope(), không so sánh vai trò.

  can(user, 'contracts.approve')      -> True/False
  scope(user, 'customers.read')       -> None | 'mine' | 'team' | 'all'
"""
import time

from django.db.models import Q

from .registry import OWNER, PERMS, default_perms

_TTL = 5
_cache = {'at': None, 'roles': {}, 'custom': {}}

# Bộ phận -> ô người phụ trách trên hồ sơ khách
DEPARTMENTS = {
    'SALE': ('sale', ('SALE', 'LEAD_SALE')),
    'TELE': ('tele', ('TELE', 'LEAD_TELE')),
    'CSKH': ('cskh', ('CSKH', 'LEAD_CSKH')),
    'MKT': ('ads', ('MKT', 'LEAD_MKT')),
    'TRUC_PAGE': ('truc_page', ('TRUC_PAGE', 'LEAD_TRUC_PAGE')),
}
OWNER_FIELDS = ('sale', 'tele', 'cskh', 'ads', 'truc_page')


def department(role):
    """(ô phụ trách, các vai cùng bộ phận) hoặc None với vai không theo bộ phận."""
    return DEPARTMENTS.get((role or '').removeprefix('LEAD_'))


def clear_cache():
    _cache.update(at=None, roles={}, custom={})


def _load():
    if _cache['at'] is None or time.monotonic() - _cache['at'] > _TTL:
        from .models import CustomRole, RolePermission
        _cache.update(at=time.monotonic(), roles={r.role: r.perms for r in RolePermission.objects.all()},
                      custom={r.code: r for r in CustomRole.objects.all()})
    return _cache


def custom_roles():
    """{mã: CustomRole}"""
    return _load()['custom']


def base_role(role):
    custom = custom_roles().get(role)
    return custom.base if custom else role


def role_perms(role):
    if role == OWNER:
        return {code: 'all' if p.scoped else True for code, p in PERMS.items()}
    saved = _load()['roles'].get(role) or {}
    return {code: saved.get(code, v) for code, v in default_perms(base_role(role)).items()}


def scope(user, code):
    if not getattr(user, 'is_authenticated', False):
        return None
    if user.role == OWNER:
        return 'all' if PERMS[code].scoped else True
    return role_perms(user.role_key)[code] or None


def can(user, code):
    return scope(user, code) is not None


def users_with_q(code):
    """Điều kiện lọc nhân sự đang có quyền này (để gửi thông báo đúng người)."""
    from apps.accounts.models import ROLE_CHOICES
    custom = custom_roles()
    return (Q(role__in=[r for r, _ in ROLE_CHOICES if role_perms(r)[code]]) & ~Q(custom_role__in=list(custom))
            | Q(custom_role__in=[c for c in custom if role_perms(c)[code]]))


# ---- phạm vi trên dữ liệu khách ----
def customer_q(user, sc, prefix=''):
    """Điều kiện lọc khách theo phạm vi. prefix: đường tới khách, vd 'customer__'."""
    if sc == 'all':
        return Q(pk__isnull=False)      # không dùng Q() rỗng: 'rỗng | điều kiện' chỉ còn lại điều kiện
    if sc is None:
        return Q(pk__in=[])
    from apps.customers.access import clinical_customer_ids
    q = Q(**{f'{prefix}id__in': clinical_customer_ids(user)})
    for f in OWNER_FIELDS:
        q |= Q(**{f'{prefix}{f}': user})
    dept = department(user.role) if sc == 'team' else None
    if dept:
        q |= Q(**{f'{prefix}{dept[0]}__role__in': dept[1]}) | Q(**{f'{prefix}{dept[0]}__isnull': True})   # gồm khách chưa ai nhận
    return q


def customer_owned(user, customer, sc):
    """Khách do mình (hoặc bộ phận mình khi sc='team') phụ trách."""
    if any(getattr(customer, f'{f}_id') == user.id for f in OWNER_FIELDS):
        return True
    dept = department(user.role) if sc == 'team' else None
    person = getattr(customer, dept[0]) if dept else None
    return bool(dept) and (person is None or person.role in dept[1])


def customer_in_scope(user, customer, sc):
    """Như customer_q nhưng cho một khách đã tải sẵn, tránh truy vấn khi có thể."""
    if sc in (None, 'all'):
        return sc == 'all'
    if customer_owned(user, customer, sc):
        return True
    from apps.customers.access import clinical_customer_ids
    return customer.pk in {r['customer_id'] for r in clinical_customer_ids(user)}


def contract_q(user, sc, prefix=''):
    """Hợp đồng của mình = mình lập, mình bán, hoặc của khách mình phụ trách."""
    if sc == 'all':
        return Q(pk__isnull=False)      # không dùng Q() rỗng: 'rỗng | điều kiện' chỉ còn lại điều kiện
    if sc is None:
        return Q(pk__in=[])
    return customer_q(user, sc, f'{prefix}customer__') | Q(**{f'{prefix}created_by': user}) | Q(**{f'{prefix}nguoi_ban': user})


def role_users_q(user, sc, prefix=''):
    """Nhân sự theo phạm vi (báo cáo)."""
    if sc == 'all':
        return Q(pk__isnull=False)      # không dùng Q() rỗng: 'rỗng | điều kiện' chỉ còn lại điều kiện
    dept = department(user.role) if sc == 'team' else None
    return Q(**{f'{prefix}role__in': dept[1]}) if dept else Q(**{f'{prefix}pk': user.pk})


def appointment_q(user, sc):
    """Lịch của mình = mình được phân công, hoặc của khách mình phụ trách. Dùng cho thao tác SỬA:
    người điều trị không sửa được buổi của người khác dù cùng một khách."""
    if sc == 'all':
        return Q(pk__isnull=False)      # không dùng Q() rỗng: 'rỗng | điều kiện' chỉ còn lại điều kiện
    if sc is None:
        return Q(pk__in=[])
    q = Q(doctor=user) | Q(bs_dieu_tri=user) | Q(ktv=user) | Q(sale=user)
    for f in OWNER_FIELDS:
        q |= Q(**{f'customer__{f}': user})
    dept = department(user.role) if sc == 'team' else None
    if dept:
        q |= Q(**{f'customer__{dept[0]}__role__in': dept[1]}) | Q(**{f'customer__{dept[0]}__isnull': True})
    return q


def appointment_in_scope(user, appt, sc):
    """Như appointment_q nhưng cho một lịch đã tải sẵn."""
    if sc in (None, 'all'):
        return sc == 'all'
    if user.id in (appt.doctor_id, appt.bs_dieu_tri_id, appt.ktv_id, appt.sale_id):
        return True
    return customer_owned(user, appt.customer, sc)
