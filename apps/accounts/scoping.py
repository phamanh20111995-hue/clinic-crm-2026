# -*- coding: utf-8 -*-
"""Lop scope da co so — MOT CHO DUY NHAT quyet user thay co so nao.
scope_by_clinic(qs, user) cho moi queryset co field 'clinic'.
ActiveClinicMiddleware doc header 'X-Active-Clinic' (co so dang xem)."""
import threading
from django.db.models import Q


def sees_all_clinics(user):
    """Quyen 'branches.all'. Mac dinh chi Chu DN; vai khac khoanh theo co so duoc gan (UserClinicAccess)."""
    from apps.quyen.services import can
    return can(user, 'branches.all')


_active = threading.local()


def set_active_clinic(cid):
    _active.clinic_id = cid


def get_active_clinic():
    return getattr(_active, 'clinic_id', None)


def accessible_clinic_ids(user):
    """None = thay moi co so; list[int] = chi cac co so duoc gan."""
    if not user or not getattr(user, 'is_authenticated', False):
        return []
    if sees_all_clinics(user):
        return None
    return list(user.clinic_access.values_list('clinic_id', flat=True))


def scope_by_clinic(qs, user, field='clinic'):
    """Loc theo co so duoc phep + co so dang xem (X-Active-Clinic).
    - Quan ly/Chu DN: thay het; chon 1 co so -> thu hep ve do.
    - Con lai: trong pham vi duoc gan; chon 1 co so hop le -> thu hep ve do,
      khong chon -> toan bo pham vi (+ gom NULL lam luoi an toan).
    - Chon co so NGOAI pham vi -> bo qua (khong thoat scope)."""
    ids = accessible_clinic_ids(user)
    active = get_active_clinic()
    if ids is None:
        if active is not None:
            return qs.filter(**{f'{field}_id': active})
        return qs
    if active is not None and active in ids:
        return qs.filter(**{f'{field}_id': active})
    return qs.filter(Q(**{f'{field}_id__in': ids}) | Q(**{f'{field}__isnull': True}))


def till_q(user, field='clinic_id'):
    """Vai gắn với quầy một cơ sở (Thu ngân) chỉ thấy tiền của cơ sở mình. Vai khác không lọc ở đây."""
    from apps.quyen.registry import TILL_ROLES
    ids = accessible_clinic_ids(user) if user and user.role in TILL_ROLES else None
    if ids is None:
        return Q(pk__isnull=False)
    from apps.contracts.cashbook import main_clinic_id
    ids = ids or [user.home_clinic_id]
    q = Q(**{f'{field}__in': ids})
    return q | Q(**{f'{field}__isnull': True}) if main_clinic_id() in ids else q      # phiếu cũ chưa ghi cơ sở thuộc cơ sở chính


def till_ok(user, clinic_id):
    from apps.quyen.registry import TILL_ROLES
    ids = accessible_clinic_ids(user) if user.role in TILL_ROLES else None
    return ids is None or clinic_id in (ids or [user.home_clinic_id])


class ActiveClinicMiddleware:
    """Doc header 'X-Active-Clinic' (id co so, hoac 'all'/rong) -> thread-local moi request."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw = request.META.get('HTTP_X_ACTIVE_CLINIC')
        cid = None
        if raw and raw != 'all':
            try:
                cid = int(raw)
            except (TypeError, ValueError):
                cid = None
        set_active_clinic(cid)
        try:
            return self.get_response(request)
        finally:
            set_active_clinic(None)
