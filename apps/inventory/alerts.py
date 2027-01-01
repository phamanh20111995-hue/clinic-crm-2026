"""Báo hàng sắp hết hạn. Mỗi lô báo tối đa 3 lần: sắp hết hạn, gấp, quá hạn."""
from collections import defaultdict
from datetime import timedelta

from django.utils import timezone

from apps.cauhinh.services import get_setting
from apps.chat.notifications import notify_event

from .docs import keepers
from .models import StockLot


def run_due():
    today, by = timezone.localdate(), defaultdict(list)
    soon, urgent = get_setting('stock.expiry_days'), get_setting('stock.expiry_urgent')
    for x in StockLot.objects.filter(qty__gt=0, told__lt=3, expiry__lte=today + timedelta(days=max(soon, urgent))).select_related('product', 'clinic'):
        left = (x.expiry - today).days
        level = 3 if left < 0 else 2 if left <= urgent else 1
        if level > x.told and StockLot.objects.filter(pk=x.pk, told=x.told).update(told=level):
            by[x.clinic].append((left, x))
    for clinic, l in by.items():
        l.sort(key=lambda k: k[0])
        say = lambda left, x: f'{x.product.name}' + (f' lô {x.code}' if x.code else '') + (f' còn {left} ngày' if left >= 0 else ' đã quá hạn')
        notify_event('stock_expiry', f'{clinic.name}: ' + (say(*l[0]) if len(l) == 1 else f'{len(l)} lô hàng sắp hoặc đã hết hạn'), body='; '.join(say(*k) for k in l[:6]),
                     data={'clinic_id': clinic.pk}, people=keepers(clinic.pk))
