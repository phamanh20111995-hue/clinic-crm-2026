"""Phiếu kho và kiểm kho: nhập, tồn đầu kỳ, xuất dùng, chuyển, huỷ, trả nhà cung cấp."""
from collections import defaultdict
from datetime import date as date_cls
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Clinic
from apps.accounts.scoping import accessible_clinic_ids
from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.duyet import services as duyet
from apps.quyen.services import can

from . import stock
from .models import Product, StockCount, StockCountLine, StockEntry, StockEntryLine, StockLot, Supplier, SupplierPayment
from .stock import bad, num

FLOW = 'stock'
CODES = {'nhap': 'stock_entry', 'dau': 'stock_entry', 'xuat': 'stock_use', 'chuyen': 'stock_move', 'huy': 'stock_scrap', 'tra': 'stock_return'}
REASON = {'nhap': 'nhap', 'dau': 'ton_dau', 'xuat': 'xuat_dung', 'chuyen': 'chuyen_di', 'huy': 'huy', 'tra': 'tra_ncc'}
WHY = {'xuat': 'stock_use', 'huy': 'stock_scrap', 'tra': 'stock_scrap'}
IN = ('nhap', 'dau')


def need(ok, msg='Bạn không có quyền làm việc này với kho.'):
    if not ok:
        raise PermissionDenied(msg)


def clinics_of(user):
    """Cơ sở người này được xem kho. None: mọi cơ sở."""
    return accessible_clinic_ids(user)


def here(user, clinic_id):
    ids = clinics_of(user)
    return ids is None or clinic_id in ids


def clinic_in(user, raw):
    """Cơ sở gửi lên, trống thì cơ sở của người dùng."""
    pk = int(raw) if str(raw or '').isdigit() else user.home_clinic_id or stock.main_clinic()
    if not Clinic.objects.filter(pk=pk).exists():
        bad('Chọn cơ sở.')
    need(here(user, pk), 'Bạn không được gán cơ sở này.')
    return pk


def day(raw, label='Ngày'):
    if not raw:
        return None
    try:
        return date_cls.fromisoformat(str(raw))
    except ValueError:
        bad(f'{label} không hợp lệ.')


def whole(v, label, low=0, high=10_000_000):
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        bad(f'{label} phải là số nguyên từ {low}.')
    return v


def clean_lines(kind, raw):
    """[{product, qty (đơn vị tính tồn), cost, gift, lot, expiry}]"""
    if not isinstance(raw, list) or not raw or len(raw) > 200:
        bad('Phiếu phải có ít nhất một dòng hàng.')
    found, out = Product.objects.in_bulk([x.get('product') for x in raw if isinstance(x, dict) and isinstance(x.get('product'), int)]), []
    for n, x in enumerate(raw, 1):
        p = found.get(x.get('product')) if isinstance(x, dict) else None
        if not p or p.is_deleted:
            bad(f'Dòng {n}: chọn hàng.')
        pack = bool(x.get('pack')) and p.pack_unit and p.pack_size > 1
        qty = whole(x.get('qty'), f'Dòng {n}: số lượng', 1) * (p.pack_size if pack else 1)
        row = {'p': p, 'qty': qty, 'cost': 0, 'gift': False, 'lot': '', 'expiry': None}
        if kind in IN:
            gift, price = bool(x.get('is_gift')), x.get('cost_price') or 0
            if isinstance(price, bool) or not isinstance(price, (int, float)) or price < 0:
                bad(f'Dòng {n}: giá không được âm.')
            row.update(gift=gift, cost=Decimal(0) if gift else (Decimal(str(price)) / (p.pack_size if pack else 1)).quantize(Decimal('0.01')))
        if kind in IN or x.get('lot') is not None or x.get('expiry'):
            row.update(lot=str(x.get('lot') or '').strip()[:40], expiry=day(x.get('expiry'), f'Dòng {n}: hạn dùng'), exact=True)
        if kind in IN and p.track_lot and not (row['lot'] and row['expiry']):
            bad(f'{p.name} theo dõi lô nên phải có số lô và hạn dùng.')
        out.append(row)
    return out


def _sum(lines):
    return round(sum(x['qty'] * x['cost'] for x in lines if not x['gift']))


def ref(e):
    return ('stock_entry', e.pk)


# ---- lập phiếu
@transaction.atomic
def create(user, d):
    need(can(user, 'inventory.stock'), 'Bạn không có quyền nhập, xuất kho.')
    kind = d.get('kind') or 'nhap'
    if kind not in CODES:
        bad('Loại phiếu không hợp lệ.')
    clinic, lines = clinic_in(user, d.get('clinic')), clean_lines(kind, d.get('lines'))
    e = StockEntry(kind=kind, clinic_id=clinic, created_by=user, note=str(d.get('note') or '').strip()[:1000], date=day(d.get('date')) or timezone.localdate())
    if e.date > timezone.localdate():
        bad('Ngày của phiếu không được ở phía trước.')
    _head(e, d, user)
    if kind == 'chuyen':
        to = d.get('to_clinic')
        if not isinstance(to, int) or to == clinic or not Clinic.objects.filter(pk=to, is_active=True).exists():
            bad('Chọn cơ sở nhận, khác cơ sở gửi.')
        e.to_clinic_id = to
    e.entry_no = next_code(CODES[kind])
    wait = kind in ('huy', 'tra') and get_setting('stock.approve_out')
    for x in lines:                                       # giá vốn lúc lập phiếu, để biết giá trị khi duyệt
        if kind not in IN:
            x['cost'] = (_bought_at(x, e.supplier_id) if kind == 'tra' else None) or x['p'].cost_price
    e.total_cost = _sum(lines)
    if wait:
        duyet.start(e, FLOW, int(e.total_cost))
    e.status = 'pending' if wait and e.steps else 'moving' if kind == 'chuyen' else 'done'
    e.save()
    if kind in IN:
        for x in lines:
            StockEntryLine.objects.create(entry=e, product=x['p'], qty=x['qty'], cost_price=x['cost'], is_gift=x['gift'], lot_code=x['lot'], expiry=x['expiry'])
            stock.put(x['p'].pk, clinic, x['qty'], REASON[kind], user, ref(e), x['lot'], x['expiry'], cost=x['cost'])
    elif kind in ('huy', 'tra'):                          # ghi rõ lấy lô nào; chờ duyệt thì chưa trừ
        held = defaultdict(int)
        for x in lines:
            for code, expiry, n in _pick(x, clinic, held):
                StockEntryLine.objects.create(entry=e, product=x['p'], qty=n, cost_price=x['cost'], lot_code=code, expiry=expiry)
        _ask(e) if e.status == 'pending' else _leave(e, user)
    else:
        for x in lines:
            for code, expiry, n in stock.take(x['p'].pk, clinic, x['qty'], REASON[kind], user, ref(e), lot=(x['lot'], x['expiry']) if x.get('exact') else None):
                StockEntryLine.objects.create(entry=e, product=x['p'], qty=n, cost_price=x['cost'], lot_code=code, expiry=expiry)
    if kind == 'nhap' and e.payment_status == 'partial':
        paid = whole(d.get('paid'), 'Số đã trả', 1, 10 ** 12)
        if paid >= e.total_cost:
            bad('Số đã trả phải nhỏ hơn tổng tiền. Trả hết rồi thì chọn Đã trả đủ.')
        SupplierPayment.objects.create(supplier=e.supplier, entry=e, amount=paid, method='cash' if d.get('pay_method') == 'cash' else 'transfer', date=e.date, note='Trả lúc nhập', created_by=user)
    log(user, 'stock.entry', e, summary=f'{e.get_kind_display()} {e.entry_no}, {len(lines)} mặt hàng', clinic_id=clinic)
    if kind == 'chuyen':
        transaction.on_commit(lambda: notify_event('stock_coming', f'{e.entry_no}: hàng từ {e.clinic.name} đang tới', body=what(e), data={'entry_id': e.pk}, people=keepers(e.to_clinic_id)))
    return e


def _head(e, d, user):
    """Nhà cung cấp, lý do, trả tiền."""
    if e.kind in ('nhap', 'tra'):
        s = d.get('supplier')
        e.supplier = Supplier.objects.filter(pk=s).first() if isinstance(s, int) else None
        if e.supplier is None and (e.kind == 'tra' or d.get('payment_status') != 'paid'):
            bad('Chọn nhà cung cấp.')
    if e.kind == 'nhap':
        e.payment_status = d.get('payment_status') if d.get('payment_status') in ('paid', 'debt', 'partial') else 'debt'
        r = d.get('request')
        if r:
            from apps.contracts.models import ExpenseRequest
            e.request = ExpenseRequest.objects.filter(pk=r, is_deleted=False, status__in=('da_duyet', 'da_chi')).exclude(stock_lines=[]).first() or bad('Không tìm thấy đề nghị mua đã duyệt.')
    else:
        e.payment_status = 'paid'
    if e.kind in WHY:
        code = d.get('reason') or ''
        if not any(i.code == code and i.is_active for i in catalog_items(WHY[e.kind])):
            bad('Chọn lý do.')
        e.reason = code


def _pick(x, clinic, held):
    """Phiếu chờ duyệt: ghi sẵn sẽ lấy lô nào, chưa trừ. Huỷ thì lô quá hạn lấy trước."""
    lots, left, out = StockLot.objects.filter(product=x['p'], clinic_id=clinic, qty__gt=0), x['qty'], []
    stock.lock(x['p'].pk)
    if x.get('exact'):
        lots = lots.filter(code=x['lot'], expiry=x['expiry'])
    for l in sorted(lots, key=lambda l: (l.expiry is None, l.expiry or date_cls.max, l.pk)):
        n = min(left, l.qty - held[l.pk])
        if n > 0:
            held[l.pk] += n
            out.append((l.code, l.expiry, n))
            left -= n
    if left:
        bad(f'{x["p"].name} ở kho này chỉ còn {num(x["qty"] - left)} {x["p"].unit}.')
    return out


def _leave(e, user):
    for x in e.lines.all():
        stock.take(x.product_id, e.clinic_id, x.qty, REASON[e.kind], user, ref(e), lot=(x.lot_code, x.expiry))


def _bought_at(x, supplier):
    """Giá đã nhập gần nhất của nhà cung cấp này, để trừ đúng số tiền vào công nợ."""
    qs = StockEntryLine.objects.filter(product=x['p'], entry__kind='nhap', entry__status='done', entry__is_deleted=False, entry__supplier=supplier, is_gift=False)
    if x['lot']:
        qs = qs.filter(lot_code=x['lot'])
    return qs.order_by('-id').values_list('cost_price', flat=True).first()


def what(e):
    return ', '.join(f'{x.product.name} {num(x.qty)} {x.product.unit}' for x in e.lines.select_related('product')[:8])


def keepers(clinic_id):
    """Người giữ kho ở một cơ sở: được xuất nhập và được gán đúng cơ sở đó."""
    from django.contrib.auth import get_user_model
    return [u for u in get_user_model().objects.filter(is_active=True, is_slot=False, role__in=('THU_NGAN', 'KE_TOAN', 'QUAN_LY', 'LE_TAN')) if can(u, 'inventory.stock') and u.home_clinic_id == clinic_id]


def _ask(e):
    step = duyet.current_step(e, FLOW)
    duyet.notify(FLOW, step['role'], e.user, e.clinic_id, 'stock', f'{e.entry_no}: {e.get_kind_display().lower()}, chờ bạn duyệt', body=f'{what(e)}. Lý do: {catalog_name(WHY[e.kind], e.reason)}', data={'entry_id': e.pk})


def get(user, pk, lock=False):
    need(can(user, 'inventory.read'), 'Bạn không có quyền xem kho.')
    if lock:
        StockEntry.objects.filter(pk=pk).update(edits=F('edits'))
    e = StockEntry.objects.filter(pk=pk, is_deleted=False).select_related('clinic', 'to_clinic', 'supplier', 'created_by', 'received_by', 'request').first()
    need(e and (here(user, e.clinic_id) or (e.to_clinic_id and here(user, e.to_clinic_id)) or duyet.can_approve(user, e, FLOW)), 'Không tìm thấy phiếu trong phạm vi của bạn.')
    return e


# ---- duyệt, rút
@transaction.atomic
def answer(user, pk, action, reason=''):
    e = get(user, pk, True)
    if e.status != 'pending':
        bad(f'Phiếu này đã xử lý: {e.get_status_display().lower()}.')
    if action == 'withdraw':
        need(e.created_by_id == user.pk, 'Chỉ người lập phiếu rút lại được.')
        e.status = 'withdrawn'
    else:
        need(duyet.can_approve(user, e, FLOW), 'Phiếu này không chờ bạn duyệt.')
        ok = action == 'approve'
        if not ok and not reason:
            bad('Ghi lý do không duyệt.')
        if duyet.sign(e, FLOW, user, ok, reason):
            e.status, e.close_note = ('done', '') if ok else ('rejected', reason[:255])
            if ok:
                _leave(e, user)
            _reply(e, user, f'{e.entry_no} ' + ('đã được duyệt' if ok else 'không được duyệt'), reason)
        else:
            _ask(e)
    e.save()
    log(user, f'stock.{action}', e, reason=reason, summary=f'{dict(approve="Duyệt", reject="Không duyệt", withdraw="Rút")[action]} {e.entry_no}', clinic_id=e.clinic_id)
    return e


def _reply(obj, actor, title, body=''):
    from apps.chat.notifications import send_notification
    u, data = obj.user, {'entry_id': obj.pk} if isinstance(obj, StockEntry) else {'count_id': obj.pk}
    if u and u.pk != actor.pk:
        transaction.on_commit(lambda: send_notification(u, 'stock', title, body=body, data=data), robust=True)


# ---- nhận hàng chuyển kho
@transaction.atomic
def receive(user, pk, got, reason=''):
    """got: {mã dòng: số nhận}. Thiếu thì phải ghi lý do; phần thiếu nằm lại trên phiếu, không vào kho nào."""
    need(can(user, 'inventory.stock'), 'Bạn không có quyền nhập, xuất kho.')
    e = get(user, pk, True)
    if e.kind != 'chuyen' or e.status != 'moving':
        bad('Phiếu này không còn chờ nhận.')
    need(here(user, e.to_clinic_id), f'Chỉ người giữ kho {e.to_clinic.name} nhận được.')
    need(e.created_by_id != user.pk or user.role in ('QUAN_LY', 'CHU_DN'), 'Người gửi không tự nhận hàng được.')
    short = []
    for x in e.lines.select_related('product'):
        n = whole((got or {}).get(str(x.pk), x.qty), f'{x.product.name}: số nhận', 0, x.qty)
        x.got = n
        x.save(update_fields=['got'])
        stock.put(x.product_id, e.to_clinic_id, n, 'chuyen_den', user, ref(e), x.lot_code, x.expiry, cost=x.cost_price)
        if n < x.qty:
            short.append(f'{x.product.name} {num(x.qty - n)} {x.product.unit}')
    if short and not reason:
        bad('Nhận thiếu thì ghi lý do.')
    e.status, e.received_by, e.received_at = 'done', user, timezone.now()
    e.close_note = f'Nhận thiếu {", ".join(short)}. {reason}'[:255] if short else ''
    e.save()
    log(user, 'stock.receive', e, reason=reason if short else '', summary=f'Nhận hàng {e.entry_no}' + (f', thiếu {", ".join(short)}' if short else ', đủ hàng'), clinic_id=e.to_clinic_id)
    if short:
        transaction.on_commit(lambda: notify_event('stock_short', f'{e.entry_no}: nhận thiếu hàng', body=e.close_note, data={'entry_id': e.pk}, people=[e.created_by]))
    return e


# ---- sửa, hoàn tác
def _revalue(pk, minus, plus):
    """Giá vốn bình quân sau khi bỏ [(số, giá)] cũ, thêm [(số, giá)] mới. Gọi TRƯỚC khi đổi tồn."""
    p = stock.lock(pk)
    left = p.stock - sum(q for q, _ in minus) + sum(q for q, _ in plus)
    value = p.stock * p.cost_price - sum(q * c for q, c in minus) + sum(q * c for q, c in plus)
    if left > 0 and value > 0:
        Product.objects.filter(pk=pk).update(cost_price=round(value / left))


def _in_lot(e, product, lot):
    return StockLot.objects.filter(product_id=product, clinic_id=e.clinic_id, code=lot[0], expiry=lot[1]).values_list('qty', flat=True).first() or 0


@transaction.atomic
def undo(user, pk, reason):
    need(can(user, 'inventory.stock'), 'Bạn không có quyền nhập, xuất kho.')
    e = get(user, pk, True)
    need(here(user, e.clinic_id), 'Bạn không được gán cơ sở này.')
    if e.status not in ('done', 'moving'):
        bad(f'Phiếu đang {e.get_status_display().lower()} nên không hoàn tác được.')
    if not reason:
        bad('Ghi lý do hoàn tác.')
    lines = list(e.lines.select_related('product'))
    if e.kind in IN:
        by = defaultdict(list)
        for x in lines:
            by[x.product_id].append(x)
        for p, l in by.items():
            lots = defaultdict(int)
            for x in l:
                lots[(x.lot_code, x.expiry)] += x.qty
            if any(_in_lot(e, p, k) < n for k, n in lots.items()):
                bad(f'{l[0].product.name} của phiếu này đã dùng mất một phần nên không hoàn tác được. Sửa phiếu hoặc kiểm kho.')
            _revalue(p, [(x.qty, x.cost_price) for x in l], [])
            for k, n in lots.items():
                stock.take(p, e.clinic_id, n, 'hoan_tac', user, ref(e), lot=k, note=reason)
    else:
        if e.kind == 'chuyen' and e.status == 'done':     # kho nhận trả lại trước
            need(here(user, e.to_clinic_id), 'Hàng đã về kho nhận. Quản lý của cả hai kho mới hoàn tác được.')
            for x in lines:
                if x.got:
                    stock.take(x.product_id, e.to_clinic_id, x.got, 'hoan_tac', user, ref(e), lot=(x.lot_code, x.expiry), note=reason)
        for x in lines:
            stock.put(x.product_id, e.clinic_id, x.qty, 'hoan_tac', user, ref(e), x.lot_code, x.expiry, note=reason)
    e.status, e.close_note = 'undone', reason[:255]
    e.save()
    log(user, 'stock.undo', e, reason=reason, summary=f'Hoàn tác {e.entry_no}', clinic_id=e.clinic_id)
    return e


@transaction.atomic
def edit(user, pk, d):
    """Sửa phiếu nhập đã xong: kho chỉ đổi phần chênh. Phiếu loại khác thì hoàn tác rồi lập lại."""
    need(can(user, 'inventory.stock'), 'Bạn không có quyền nhập, xuất kho.')
    e, reason = get(user, pk, True), str(d.get('why') or '').strip()[:255]
    need(here(user, e.clinic_id), 'Bạn không được gán cơ sở này.')
    if e.kind not in IN or e.status != 'done':
        bad('Chỉ sửa được phiếu nhập đã xong. Phiếu khác thì hoàn tác rồi lập lại.')
    if not reason:
        bad('Ghi lý do sửa.')
    old, new = list(e.lines.select_related('product')), clean_lines(e.kind, d.get('lines'))
    before = {'lines': what(e), 'total_cost': int(e.total_cost), 'supplier': e.supplier.name if e.supplier else '', 'note': e.note}
    _head(e, d, user)
    e.note, e.date = str(d.get('note') or '').strip()[:1000], day(d.get('date')) or e.date
    delta, minus, plus = defaultdict(int), defaultdict(list), defaultdict(list)
    for x in old:
        delta[(x.product_id, x.lot_code, x.expiry)] -= x.qty
        minus[x.product_id].append((x.qty, x.cost_price))
    for x in new:
        delta[(x['p'].pk, x['lot'], x['expiry'])] += x['qty']
        plus[x['p'].pk].append((x['qty'], x['cost']))
    for k, n in delta.items():
        if n < 0 and _in_lot(e, k[0], k[1:]) < -n:
            bad(f'{Product.objects.get(pk=k[0]).name}' + (f' lô {k[1]}' if k[1] else '') + ' đã dùng nhiều hơn số còn lại sau khi sửa. Kiểm kho để chỉnh.')
    for p in {*minus, *plus}:
        _revalue(p, minus[p], plus[p])
    for (p, code, expiry), n in sorted(delta.items(), key=lambda x: -x[1]):
        if n > 0:
            stock.put(p, e.clinic_id, n, 'sua', user, ref(e), code, expiry, note=reason)
        elif n < 0:
            stock.take(p, e.clinic_id, -n, 'sua', user, ref(e), lot=(code, expiry), note=reason)
    e.lines.all().delete()
    for x in new:
        StockEntryLine.objects.create(entry=e, product=x['p'], qty=x['qty'], cost_price=x['cost'], is_gift=x['gift'], lot_code=x['lot'], expiry=x['expiry'])
    e.total_cost, e.edits = _sum(new), e.edits + 1
    e.save()
    after = {'lines': what(e), 'total_cost': int(e.total_cost), 'supplier': e.supplier.name if e.supplier else '', 'note': e.note}
    log(user, 'stock.edit', e, reason=reason, summary=f'Sửa {e.entry_no}', changes={k: [before[k], after[k]] for k in before if before[k] != after[k]}, clinic_id=e.clinic_id)
    return e


# ---- kiểm kho
def get_count(user, pk, lock=False):
    need(can(user, 'inventory.read'), 'Bạn không có quyền xem kho.')
    if lock:
        StockCount.objects.filter(pk=pk).update(close_note=F('close_note'))
    c = StockCount.objects.filter(pk=pk).select_related('clinic', 'user', 'done_by').first()
    need(c and (here(user, c.clinic_id) or duyet.can_approve(user, c, FLOW)), 'Không tìm thấy phiếu kiểm trong phạm vi của bạn.')
    return c


@transaction.atomic
def start_count(user, d):
    need(can(user, 'inventory.stock'), 'Bạn không có quyền kiểm kho.')
    clinic, group = clinic_in(user, d.get('clinic')), d.get('category') or ''
    if group and not any(i.code == group for i in catalog_items('stock_group')):
        bad('Nhóm hàng không có trong danh mục.')
    if StockCount.objects.filter(clinic_id=clinic, category__in=('', group) if group else [i.code for i in catalog_items('stock_group')] + [''], status__in=('counting', 'pending', 'recount')).exists():
        bad('Cơ sở này đang có một phiếu kiểm chưa xong cho nhóm đó. Làm xong phiếu đó trước.')
    products = Product.objects.filter(is_deleted=False, **({'category': group} if group else {}))
    for p in products.filter(stock__gt=0, lots__isnull=True):
        stock.lock(p.pk)
    lots, rows = defaultdict(list), []
    for l in StockLot.objects.filter(product__in=products, clinic_id=clinic, qty__gt=0):
        lots[l.product_id].append((l.code, l.expiry))
    for p in products:
        if lots[p.pk] or p.is_active:
            rows += [(p, *k) for k in lots[p.pk] or [('', None)]]
    if not rows:
        bad('Chưa có hàng nào để đếm.')
    c = StockCount.objects.create(code=next_code('stock_count'), clinic_id=clinic, category=group, user=user)
    StockCountLine.objects.bulk_create([StockCountLine(count=c, product=p, lot_code=code, expiry=expiry) for p, code, expiry in rows])
    log(user, 'stock.count', c, summary=f'Bắt đầu kiểm kho {c.code}, {len(rows)} dòng', clinic_id=clinic)
    return c


def _counting(user, c):
    need(can(user, 'inventory.stock') and here(user, c.clinic_id), 'Bạn không có quyền kiểm kho này.')
    if c.status not in ('counting', 'recount'):
        bad('Phiếu kiểm này không còn đang đếm.')


@transaction.atomic
def set_line(user, pk, d):
    """{line, counted, reason} hoặc thêm lô tìm thấy trên kệ {product, lot, expiry, counted}."""
    c = get_count(user, pk, True)
    _counting(user, c)
    if d.get('line'):
        x = c.lines.select_related('product').filter(pk=d['line']).first() or bad('Không tìm thấy dòng này.')
    else:
        p = Product.objects.filter(pk=d.get('product') or 0, is_deleted=False).first() or bad('Chọn hàng.')
        key = {'lot_code': str(d.get('lot') or '').strip()[:40], 'expiry': day(d.get('expiry'), 'Hạn dùng')}
        if c.lines.filter(product=p, **key).exists():
            bad('Lô này đã có trong phiếu.')
        x = StockCountLine(count=c, product=p, **key)
    if 'counted' in d:
        x.counted = None if d['counted'] is None else whole(d['counted'], 'Số đếm')
        x.system = None if x.counted is None else StockLot.objects.filter(product=x.product, clinic_id=c.clinic_id, code=x.lot_code, expiry=x.expiry).values_list('qty', flat=True).first() or 0
    if 'reason' in d:
        x.reason = str(d['reason'] or '').strip()[:200]
    x.save()
    return c


@transaction.atomic
def send_count(user, pk):
    c = get_count(user, pk, True)
    _counting(user, c)
    lines = list(c.lines.select_related('product'))
    if any(x.counted is None for x in lines):
        bad('Còn dòng chưa đếm.')
    wrong = [x for x in lines if x.counted != x.system]
    if wrong and get_setting('stock.approve_count'):
        duyet.start(c, FLOW, int(sum(abs(x.counted - x.system) * x.product.cost_price for x in wrong)))
    else:
        c.steps = []
    c.status = 'pending' if c.steps else 'done'
    if c.status == 'done':
        _apply(c, user)
    else:
        _ask_count(c)
    c.save()
    log(user, 'stock.count_send', c, summary=f'Gửi kiểm kho {c.code}, lệch {len(wrong)} dòng', clinic_id=c.clinic_id)
    return c


def _ask_count(c):
    step, n = duyet.current_step(c, FLOW), sum(x.counted != x.system for x in c.lines.all())
    duyet.notify(FLOW, step['role'], c.user, c.clinic_id, 'stock', f'{c.code}: kiểm kho lệch {n} dòng, chờ bạn duyệt', body=c.clinic.name, data={'count_id': c.pk})


def _apply(c, user):
    """Chỉnh đúng phần lệch, không ghi đè: hàng bán hay dùng sau lúc đếm vẫn được tính."""
    for x in c.lines.select_related('product'):
        n = x.counted - x.system
        if n > 0:
            stock.put(x.product_id, c.clinic_id, n, 'kiem_ke', user, ('stock_count', c.pk), x.lot_code, x.expiry, note=x.reason)
        elif n < 0:
            have = StockLot.objects.filter(product=x.product, clinic_id=c.clinic_id, code=x.lot_code, expiry=x.expiry).values_list('qty', flat=True).first() or 0
            if have < -n:
                bad(f'{x.product.name}: sau lúc đếm đã xuất thêm, không còn đủ để trừ phần lệch. Cho đếm lại.')
            stock.take(x.product_id, c.clinic_id, -n, 'kiem_ke', user, ('stock_count', c.pk), lot=(x.lot_code, x.expiry), note=x.reason)
    c.done_by, c.done_at = user, timezone.now()


@transaction.atomic
def answer_count(user, pk, action, reason=''):
    c = get_count(user, pk, True)
    if action == 'withdraw':
        need(c.user_id == user.pk or user.role in ('QUAN_LY', 'CHU_DN'), 'Chỉ người đếm huỷ phiếu được.')
        if c.status not in ('counting', 'recount', 'pending'):
            bad('Phiếu đã xong nên không huỷ được.')
        c.status = 'withdrawn'
    else:
        if c.status != 'pending':
            bad(f'Phiếu này đã xử lý: {c.get_status_display().lower()}.')
        need(duyet.can_approve(user, c, FLOW), 'Phiếu này không chờ bạn duyệt.')
        ok = action == 'approve'
        if not ok and not reason:
            bad('Ghi vì sao phải đếm lại.')
        if duyet.sign(c, FLOW, user, ok, reason):
            c.status, c.close_note = ('done', '') if ok else ('recount', reason[:255])
            if ok:
                _apply(c, user)
            _reply(c, user, f'{c.code} ' + ('đã được duyệt, tồn đã chỉnh' if ok else 'cần đếm lại'), reason)
        else:
            _ask_count(c)
    c.save()
    log(user, f'stock.count_{action}', c, reason=reason, summary=f'{dict(approve="Duyệt", reject="Yêu cầu đếm lại", withdraw="Huỷ")[action]} {c.code}', clinic_id=c.clinic_id)
    return c
