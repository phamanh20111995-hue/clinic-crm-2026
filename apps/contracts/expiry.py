"""Hạn dùng gói. Số tháng ghi ở từng dịch vụ (Cài đặt > Hạn dùng gói), 0 là không hết hạn. Đơn đã duyệt giữ nguyên số tháng lúc bán.

Tính từ ngày duyệt đơn hoặc từ buổi làm đầu tiên: cài đặt 'pack.from'. Gia hạn: phiếu điều chỉnh có new_expiry (order_actions.make_adjustment).
"""
from datetime import timedelta

from django.db.models import Min
from django.utils import timezone

from apps.cauhinh.services import get_setting

from .expense_api import _add_months
from .models import TreatmentCourse


def _first(course):
    return course.sessions.filter(is_deleted=False).aggregate(d=Min('date'))['d']


def _from(course, day):
    course.expires_on = _add_months(day, course.valid_months)
    course.save(update_fields=['valid_months', 'expires_on'])


def start(contract, day=None):
    """Đơn vừa duyệt: chép hạn của dịch vụ vào gói."""
    for c in contract.courses.filter(is_deleted=False, valid_months=0, expires_on=None).select_related('service'):
        c.valid_months = c.service.valid_months
        if not c.valid_months:
            continue
        day0 = (day or timezone.localdate()) if get_setting('pack.from') == 'mua' else _first(c)
        if day0:
            _from(c, day0)
        else:
            c.save(update_fields=['valid_months'])


def first_visit(course, day):
    """Vừa trừ buổi đầu tiên của gói tính hạn từ buổi đầu."""
    if course.valid_months and not course.expires_on:
        _from(course, day)


def undo_visit(course, day):
    """Huỷ buổi đầu tiên thì hạn tính lại từ buổi sau."""
    if course.valid_months and get_setting('pack.from') == 'dau' and course.expires_on == _add_months(day, course.valid_months) and _first(course) is None:
        course.expires_on = None
        course.save(update_fields=['expires_on'])


def clash(ids, day):
    """Gói đầu tiên không dùng được vào ngày này vì hết hạn, không có thì None."""
    if get_setting('pack.expired') != 'chan':
        return None
    return TreatmentCourse.objects.filter(pk__in=ids, is_deleted=False, expires_on__lt=day).select_related('service').first()


def expiring(courses, today=None):
    """Gói còn buổi sắp hết hạn, hoặc vừa hết hạn trong cùng số ngày. Gần hạn nhất đứng trước."""
    warn, today = get_setting('pack.warn'), today or timezone.localdate()
    if not warn:
        return []
    near = [c for c in courses if c.expires_on and abs(c.expires_on - today) <= timedelta(days=warn) and c.con_lai > 0]
    return sorted(near, key=lambda c: c.expires_on)
