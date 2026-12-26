"""Ghi nhật ký. Mọi module dùng chung, không tự làm bảng lịch sử riêng.

    truoc = snapshot(phieu, FIELDS)
    ... sửa, lưu ...
    log(request.user, 'payment.edit', phieu, changes=diff(truoc, snapshot(phieu, FIELDS)))

Gọi trong cùng transaction với việc sửa: sửa hỏng thì nhật ký cũng không còn, và ngược lại.
"""
from datetime import date, datetime, time
from decimal import Decimal

from .models import ActivityLog


def _plain(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else str(value)
    if isinstance(value, time):
        return value.strftime('%H:%M')
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def snapshot(obj, fields):
    return {f: _plain(getattr(obj, f)) for f in fields}


def diff(before, after):
    return {f: [before[f], after[f]] for f in before if before[f] != after[f]}


def log(actor, action, target, summary='', changes=None, reason='', clinic_id=None):
    return ActivityLog.objects.create(
        actor=actor,
        actor_name=(getattr(actor, 'display_name', '') or '')[:150],
        action=action,
        summary=summary[:255],
        target_type=target._meta.label_lower,
        target_id=target.pk,
        changes=changes or {},
        reason=reason or '',
        clinic_id=clinic_id if clinic_id is not None else getattr(target, 'clinic_id', None),
    )
