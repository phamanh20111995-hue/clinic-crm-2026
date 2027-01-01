"""Vật tư của buổi khám: điền sẵn theo định mức, khách về thì trừ kho, thiếu thì ghi nợ chờ trừ bù."""
from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.audit.services import log
from apps.cauhinh.services import get_setting
from apps.chat.notifications import notify_event

from . import stock
from .models import Product, ServiceMaterial, StockLot, VisitMaterial
from .stock import bad, num


def _clinic(a):
    return a.clinic_id or stock.main_clinic()


def ref(a):
    return ('appointment', a.pk)


def rows(a, service_ids):
    """{dịch vụ: [dòng]}. Chưa ai sửa thì lấy định mức đang đặt."""
    saved, out = defaultdict(list), {}
    for x in a.materials.select_related('product'):
        saved[x.service_id].append((x.product, x.plan, x.qty, x.taken, x.day))
    norms = defaultdict(list)
    for m in ServiceMaterial.objects.filter(service__in=service_ids, product__is_deleted=False).select_related('product').order_by('id'):
        norms[m.service_id].append((m.product, m.qty, m.qty, 0, None))
    clinic, used = _clinic(a), a.status == 'done'
    for s in service_ids:
        rs = saved[s] if s in saved else [] if used else norms[s]
        out[s] = [{'product': p.pk, 'name': p.name, 'unit': p.unit, 'plan': plan, 'qty': qty, 'taken': taken, 'done': bool(day), 'have': stock.usable(p, clinic), 'lot': _next_lot(p, clinic)}
                  for p, plan, qty, taken, day in rs]
    return out


def _next_lot(p, clinic):
    x = stock.good(StockLot.objects.filter(product=p, clinic_id=clinic, qty__gt=0)).order_by(F('expiry').asc(nulls_last=True), 'id').first()
    return {'code': x.code, 'expiry': x.expiry} if x and (x.code or x.expiry) else None


def _keep(a, service_id):
    """Ghi định mức thành dòng riêng của buổi này, trước khi có người sửa."""
    if not a.materials.filter(service_id=service_id).exists():
        for m in ServiceMaterial.objects.filter(service=service_id, product__is_deleted=False):
            VisitMaterial.objects.create(appointment=a, service_id=service_id, product_id=m.product_id, plan=m.qty, qty=m.qty)


@transaction.atomic
def change(user, a, service_id, d):
    """{product, qty}: sửa số thực dùng, hoặc thêm hàng khác. Buổi đã xong thì kho đổi phần chênh."""
    qty = d.get('qty')
    if isinstance(qty, bool) or not isinstance(qty, int) or not 0 <= qty <= 100_000:
        bad('Số lượng phải là số nguyên, không âm.')
    p = Product.objects.filter(pk=d.get('product') or 0, is_deleted=False).first() or bad('Chọn vật tư.')
    stock.lock(p.pk)
    done = a.status == 'done'
    if not done:
        _keep(a, service_id)
    x = a.materials.filter(service_id=service_id, product=p).first() or VisitMaterial(appointment=a, service_id=service_id, product=p)
    old, x.qty, x.user = x.qty, qty, user
    if done:
        x.day = x.day or timezone.localdate()
        if qty < x.taken:
            _back(a, x, x.taken - qty, user)
        elif qty > x.taken:
            x.taken += _take(a, x, qty - x.taken, user)
    x.save()
    if old != qty:
        log(user, 'visit.material', a, summary=f'{p.name}: {num(old)} thành {num(qty)} {p.unit}', clinic_id=a.clinic_id)
    return x


def _take(a, x, n, user):
    return sum(k[2] for k in stock.take(x.product_id, _clinic(a), n, 'dich_vu', user, ref(a), partial=True, note=x.service.name if x.service_id else ''))


def _back(a, x, n, user):
    """Trả bớt về đúng lô đã lấy."""
    x.taken -= stock.give_back(ref(a), user, 'dich_vu', product=x.product_id, limit=n, note='Dùng ít hơn đã ghi')


def use(a, user):
    """Khách về: trừ vật tư của các dịch vụ đã làm."""
    done = list(a.lines.filter(done=True).values_list('service_id', flat=True))
    if not done and not a.lines.exists():                       # cho về theo cách cũ, không tích từng dịch vụ
        from apps.contracts.models import TreatmentCourse
        done = list(TreatmentCourse.objects.filter(pk__in=a.treatment_course_ids or []).values_list('service_id', flat=True).distinct())
    a.materials.exclude(service__in=done).delete()
    if not get_setting('stock.auto_use'):
        return []
    for s in done:
        _keep(a, s)
    short = []
    for x in a.materials.select_related('product', 'service').order_by('product_id'):
        x.taken, x.day, x.user = _take(a, x, x.qty, user) if x.qty else 0, timezone.localdate(), user
        x.save()
        if x.taken < x.qty:
            short.append(f'{x.product.name} {num(x.qty - x.taken)} {x.product.unit}')
    if short:
        from .docs import keepers
        transaction.on_commit(lambda: notify_event('stock_miss', f'Buổi của {a.customer.full_name} thiếu vật tư trong kho', body=', '.join(short), data={'appointment_id': a.pk}, people=keepers(_clinic(a))))
    return short


def undo(a, user):
    """Mở lại lượt đã về: hàng về đúng lô, số đã ghi giữ nguyên để sửa tiếp."""
    stock.give_back(ref(a), user, 'hoan_tac', note='Mở lại lượt')
    a.materials.update(taken=0, day=None)


def shorts(clinic_ids=None):
    """Các dòng kho còn thiếu, chờ trừ bù."""
    qs = VisitMaterial.objects.filter(day__isnull=False, taken__lt=F('qty')).select_related('appointment__customer', 'product', 'service')
    return [x for x in qs.order_by('day', 'id') if clinic_ids is None or _clinic(x.appointment) in clinic_ids]


@transaction.atomic
def make_up(user, pk, skip=False, reason=''):
    x = VisitMaterial.objects.filter(pk=pk, day__isnull=False).select_related('appointment', 'product', 'service').first() or bad('Không tìm thấy dòng này.')
    stock.lock(x.product_id)
    x.refresh_from_db()
    left = x.qty - x.taken
    if left <= 0:
        bad('Dòng này đã trừ đủ rồi.')
    if skip:
        if not reason:
            bad('Ghi lý do không trừ nữa.')
        x.qty = x.taken
    else:
        n = _take(x.appointment, x, left, user)
        if not n:
            bad(f'{x.product.name} trong kho vẫn chưa có hàng dùng được.')
        x.taken += n
    x.save()
    log(user, 'visit.make_up', x.appointment, reason=reason, summary=f'{"Không trừ" if skip else "Trừ bù"} {x.product.name} {num(left if skip else n)} {x.product.unit}', clinic_id=x.appointment.clinic_id)
    return x


def compare(clinic_ids=None, days=30):
    """Dùng thực tế so với định mức, theo dịch vụ và hàng."""
    qs = VisitMaterial.objects.filter(day__gte=timezone.localdate() - timedelta(days=days), service__isnull=False)
    if clinic_ids is not None:
        from django.db.models import Q
        q = Q(appointment__clinic__in=clinic_ids)
        qs = qs.filter(q | Q(appointment__clinic__isnull=True) if stock.main_clinic() in clinic_ids else q)
    from django.db.models import Count
    return list(qs.values('service', 'service__name', 'product', 'product__name', 'product__unit').annotate(plan=Sum('plan'), used=Sum('qty'), visits=Count('appointment', distinct=True)).order_by('service__name', 'product__name'))
