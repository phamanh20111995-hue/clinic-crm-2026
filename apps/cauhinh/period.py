"""Khoảng thời gian dùng chung cho mọi danh sách: ?from=YYYY-MM-DD&to=YYYY-MM-DD.

Việc còn đang chờ (keep) luôn được trả về dù nằm ngoài khoảng, để màn hình còn nhắc.
"""
from datetime import date

from django.db.models import Q
from rest_framework.exceptions import ValidationError


def _day(raw):
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({'detail': 'Ngày không hợp lệ, dùng dạng năm-tháng-ngày.'})


def bounds(params):
    return _day(params.get('from')), _day(params.get('to'))


def in_period(qs, params, field, keep=None, end_field=None):
    """field, end_field: tra cứu ra NGÀY (cột giờ thì thêm __date). end_field cho bản ghi kéo dài nhiều ngày."""
    start, end = bounds(params)
    cond = Q()
    if start:
        cond &= Q(**{f'{end_field or field}__gte': start})
    if end:
        cond &= Q(**{f'{field}__lte': end})
    if cond and keep is not None:
        cond |= keep
    return qs.filter(cond)
