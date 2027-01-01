"""Nơi DUY NHẤT đổi tồn kho, giá vốn. Bán hàng, buổi khám, phiếu kho, kiểm kho đều gọi vào đây, trong transaction.

Tồn nằm ở từng lô của từng cơ sở, không bao giờ âm. Xuất thì lấy lô sắp hết hạn trước, bỏ qua lô đã quá hạn."""
from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cauhinh.services import get_setting

from .models import Product, StockLot, StockMovement

USED = ('ban', 'tang', 'dich_vu', 'xuat_dung')          # tính là đã dùng, để ra số ngày còn đủ


def bad(msg):
    raise ValidationError({'detail': msg})


def num(n):
    return f'{int(n):,}'.replace(',', '.')


def main_clinic():
    from apps.contracts.cashbook import main_clinic_id
    return main_clinic_id()


def lock(pk):
    """Giữ chỗ ghi của mặt hàng này tới hết transaction."""
    Product.objects.filter(pk=pk).update(stock=F('stock'))
    p = Product.objects.filter(pk=pk).first()
    if p and p.stock > 0 and not p.lots.exists():       # tồn có từ bản cũ chưa chia cơ sở: tính cho cơ sở chính
        StockLot.objects.create(product=p, clinic_id=main_clinic(), qty=p.stock)
    return p


def on_hand(product, clinic_id):
    return StockLot.objects.filter(product=product, clinic_id=clinic_id).aggregate(n=Sum('qty'))['n'] or 0


def good(qs, day=None):
    """Lô còn dùng được."""
    return qs.filter(Q(expiry__isnull=True) | Q(expiry__gte=day or timezone.localdate()))


def usable(product, clinic_id):
    return good(StockLot.objects.filter(product=product, clinic_id=clinic_id)).aggregate(n=Sum('qty'))['n'] or 0


def _write(p, clinic_id, lot, change, reason, user, ref, cost, note):
    lot.qty += change
    lot.save()
    low, left = p.min_at(clinic_id), on_hand(p, clinic_id)
    if change < 0 and low and left <= low < left - change:
        transaction.on_commit(lambda: _tell_low(p, clinic_id, left))
    p.stock += change
    p.save(update_fields=['stock', 'cost_price'])
    StockMovement.objects.create(product=p, clinic_id=clinic_id, lot_code=lot.code, expiry=lot.expiry, change=change, after=left, reason=reason,
                                 ref_type=ref[0], ref_id=ref[1], cost_at_time=round(cost if cost is not None else p.cost_price), note=note[:500], created_by=user)


def _tell_low(p, clinic_id, left):
    from apps.accounts.models import Clinic
    from apps.chat.notifications import notify_event
    from .docs import keepers
    notify_event('stock_low', f'{p.name} sắp hết, còn {num(left)} {p.unit}', body=Clinic.objects.get(pk=clinic_id).name, data={'product_id': p.pk}, people=keepers(clinic_id))


def put(pk, clinic_id, qty, reason, user, ref=('', None), code='', expiry=None, cost=None, note=''):
    """Cộng kho. cost: giá vốn của số hàng này, để tính lại bình quân; None thì giữ giá vốn đang có."""
    p = lock(pk)
    if qty <= 0:
        return p
    if cost is not None and p.stock + qty > 0:
        p.cost_price = round((max(0, p.stock) * p.cost_price + qty * cost) / (max(0, p.stock) + qty))
    lot = StockLot.objects.filter(product=p, clinic_id=clinic_id, code=code, expiry=expiry).first() or StockLot(product=p, clinic_id=clinic_id, code=code, expiry=expiry)
    _write(p, clinic_id, lot, qty, reason, user, ref, cost, note)
    return p


def take(pk, clinic_id, qty, reason, user, ref=('', None), lot=None, partial=False, note=''):
    """Trừ kho. lot: (mã, hạn) khi đã chỉ đích danh lô, kể cả lô quá hạn. partial: thiếu thì lấy phần đang có.
    Trả [(mã lô, hạn, số lượng)]."""
    p = lock(pk)
    lots = StockLot.objects.filter(product=p, clinic_id=clinic_id, qty__gt=0)
    lots = lots.filter(code=lot[0], expiry=lot[1]) if lot else good(lots)
    first = (F('expiry').asc(nulls_last=True), 'id') if get_setting('stock.fefo') else ('id',)
    lots = list(lots.order_by(*first))
    have = sum(x.qty for x in lots)
    if have < qty and not partial:
        bad(f'{p.name} chỉ còn {num(have)} {p.unit}' + (f' ở lô {lot[0]}' if lot and lot[0] else ' dùng được') + f', cần {num(qty)}.')
    out = []
    for x in lots:
        n = min(qty, x.qty)
        if n <= 0:
            break
        _write(p, clinic_id, x, -n, reason, user, ref, None, note)
        out.append((x.code, x.expiry, n))
        qty -= n
    return out


def sold_lots(ref, product, limit):
    """[(lô, hạn, cơ sở, số)] còn đang xuất theo chứng từ này, tối đa limit."""
    net = {}
    for m in StockMovement.objects.filter(ref_type=ref[0], ref_id=ref[1], product_id=product).order_by('id'):
        k = (m.lot_code, m.expiry, m.clinic_id or main_clinic())
        net[k] = net.get(k, 0) + m.change
    out = []
    for k, n in net.items():
        n = min(-n, limit)
        if n > 0:
            out.append((*k, n))
            limit -= n
    return out


def give_back(ref, user, reason='hoan_tac', product=None, limit=None, note=''):
    """Trả hàng đã xuất theo một chứng từ về đúng các lô đã lấy. limit: trả tối đa bấy nhiêu. Trả về số đã trả."""
    ids = [product] if product else sorted(set(StockMovement.objects.filter(ref_type=ref[0], ref_id=ref[1]).values_list('product', flat=True)))
    done = 0
    for pk in ids:
        for code, expiry, clinic, n in sold_lots(ref, pk, 10 ** 9 if limit is None else limit - done):
            put(pk, clinic, n, reason, user, ref, code, expiry, note=note)
            done += n
    return done


def used_30(products=None, clinic_id=None):
    """{hàng: số đã dùng trong 30 ngày qua}"""
    qs = StockMovement.objects.filter(reason__in=USED, created_at__gte=timezone.now() - timezone.timedelta(days=30))
    if products is not None:
        qs = qs.filter(product__in=products)
    if clinic_id:
        qs = qs.filter(Q(clinic_id=clinic_id) | Q(clinic__isnull=True) if clinic_id == main_clinic() else Q(clinic_id=clinic_id))
    return {k: -n for k, n in qs.values_list('product').annotate(n=Sum('change')).order_by()}


def split_old(sender=None, using='default', **kwargs):
    """Sau migrate: hàng, phiếu, sổ từ bản chưa chia cơ sở thì tính cho cơ sở chính."""
    from .models import StockEntry
    clinic = main_clinic()
    if clinic is None:
        return
    for p in Product.objects.using(using).filter(lots__isnull=True).exclude(stock=0):
        if p.stock > 0:
            StockLot.objects.using(using).create(product=p, clinic_id=clinic, qty=p.stock)
        else:                                            # bản cũ cho tặng quá tồn nên có thể âm: đưa về 0 và ghi vào sổ
            StockMovement.objects.using(using).create(product=p, clinic_id=clinic, change=-p.stock, after=0, reason='kiem_ke', cost_at_time=p.cost_price, note='Bản cũ để tồn âm, đưa về 0. Cần kiểm kho lại.')
            Product.objects.using(using).filter(pk=p.pk).update(stock=0)
    StockEntry.objects.using(using).filter(clinic__isnull=True).update(clinic=clinic)
    StockMovement.objects.using(using).filter(clinic__isnull=True).update(clinic=clinic)
