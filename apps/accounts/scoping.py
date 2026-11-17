# -*- coding: utf-8 -*-
"""Lop scope da co so — MOT CHO DUY NHAT quyet user thay co so nao.
Dung: scope_by_clinic(qs, user) cho moi queryset co field 'clinic'."""
from django.db.models import Q

# Vai tro thay MOI co so (cross-branch). Vai khac chi thay co so duoc gan (UserClinicAccess).
ALL_CLINIC_ROLES = frozenset(['QUAN_LY', 'CHU_DN'])


def accessible_clinic_ids(user):
    """None = thay moi co so; list[int] = chi cac co so duoc gan."""
    if not user or not getattr(user, 'is_authenticated', False):
        return []
    if user.role in ALL_CLINIC_ROLES:
        return None
    return list(user.clinic_access.values_list('clinic_id', flat=True))


def scope_by_clinic(qs, user, field='clinic'):
    """Loc queryset theo co so user duoc phep.
    - Quan ly/Chu DN: khong loc (thay het).
    - Con lai: chi ban ghi thuoc co so duoc gan.
    - TAM THOI gom ca ban ghi clinic=NULL (chua dong dau) de khong an mat
      trong giai doan chuyen tiep (bo o Dot 2B khi da stamp het)."""
    ids = accessible_clinic_ids(user)
    if ids is None:
        return qs
    return qs.filter(Q(**{f'{field}_id__in': ids}) | Q(**{f'{field}__isnull': True}))
