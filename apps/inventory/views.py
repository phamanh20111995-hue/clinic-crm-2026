from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, F, Max, Q, Sum
from django.http import Http404
from django.utils import timezone
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic
from apps.audit.models import ActivityLog
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_name, get_setting
from apps.duyet import services as duyet
from apps.quyen.services import can
from apps.quyen.views import needs

from . import docs, stock, visits
from .docs import clinic_in, clinics_of, here, need
from .models import (
    Product, ServiceMaterial, StockCount, StockEntry, StockFile, StockLot, StockMovement, Supplier, SupplierPayment,
)
from .serializers import ProductSerializer, StockEntrySerializer, SupplierPaymentSerializer, SupplierSerializer
from .stock import bad

READ, STOCK, MANAGE = 'inventory.read', 'inventory.stock', 'inventory.manage'
PRODUCT_LOG = ('name', 'sku', 'barcode', 'unit', 'pack_unit', 'pack_size', 'category', 'sell_price', 'min_stock', 'min_by', 'track_lot', 'is_prescription', 'tax_group', 'is_active')
SUPPLIER_LOG = ('name', 'phone', 'tax_code', 'email', 'address', 'bank', 'note', 'is_active')


class Pages(PageNumberPagination):
    """Danh mục hàng, phiếu nhập: màn hình tự chia trang nên trả nhiều một lần, trước đây chỉ ra 20 dòng đầu."""
    page_size = 1000


def _view_clinics(request):
    """Cơ sở đang xem kho: [mã] theo ô chọn, trống thì mọi cơ sở trong phạm vi. None: toàn hệ."""
    raw = request.query_params.get('clinic')
    return [clinic_in(request.user, raw)] if raw and raw != 'all' else clinics_of(request.user)


def _q(field, ids):
    if ids is None:
        return Q(pk__isnull=False)
    q = Q(**{f'{field}__in': ids})
    return q | Q(**{f'{field}__isnull': True}) if stock.main_clinic() in ids else q


# ---- hàng hoá, nhà cung cấp ----
class ProductListCreateView(generics.ListCreateAPIView):
    """Ai bán hàng cũng xem được danh sách này; giá vốn chỉ người có quyền thấy. ?clinic= thì thêm ô here: còn bao nhiêu ở cơ sở đó."""
    pagination_class = Pages
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs, p = Product.objects.filter(is_deleted=False), self.request.query_params
        if p.get('category'):
            qs = qs.filter(category=p['category'])
        if p.get('search'):
            qs = qs.filter(Q(name__icontains=p['search']) | Q(sku__icontains=p['search']) | Q(barcode=p['search']))
        if p.get('sell') == '1':
            qs = qs.filter(is_active=True, sell_price__gt=0)
        if p.get('low_stock') == '1':
            qs = qs.filter(stock__lte=F('min_stock'))
        return qs.order_by('-created_at')

    def get_serializer_context(self):
        raw = self.request.query_params.get('clinic') or ''
        rows = stock.good(StockLot.objects.filter(clinic_id=raw)).values_list('product').annotate(n=Sum('qty')).order_by() if raw.isdigit() else None
        return {**super().get_serializer_context(), 'here': None if rows is None else dict(rows)}

    def perform_create(self, serializer):
        need(can(self.request.user, MANAGE), 'Bạn không có quyền thêm hàng.')
        p = serializer.save()
        log(self.request.user, 'product.create', p, summary=f'Thêm hàng {p.name}')


class ProductDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]
    queryset = Product.objects.filter(is_deleted=False)

    @transaction.atomic
    def perform_update(self, serializer):
        need(can(self.request.user, MANAGE), 'Bạn không có quyền sửa hàng.')
        before = snapshot(serializer.instance, PRODUCT_LOG)
        p = serializer.save()
        changes = diff(before, snapshot(p, PRODUCT_LOG))
        if changes:
            log(self.request.user, 'product.edit', p, summary=f'Sửa hàng {p.name}', changes=changes)


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs(MANAGE)])
@transaction.atomic
def product_delete(request, pk):
    """Chỉ xoá được hàng chưa có nhập xuất. Có rồi thì ngưng dùng."""
    p = Product.objects.filter(pk=pk, is_deleted=False).first() or bad('Không tìm thấy hàng này.')
    if p.movements.exists() or p.entry_lines.exists():
        bad('Hàng đã có nhập xuất nên không xoá được. Tắt Đang dùng để ẩn đi.')
    p.is_deleted = True
    p.save(update_fields=['is_deleted'])
    p.used_in.all().delete()
    log(request.user, 'product.delete', p, summary=f'Xoá hàng {p.name}')
    return Response(status=204)


class SupplierListCreateView(generics.ListCreateAPIView):
    """Người nhập hàng cần chọn nhà cung cấp nên được xem; thêm, sửa là quyền riêng."""
    pagination_class = Pages
    serializer_class = SupplierSerializer
    permission_classes = [IsAuthenticated, needs(READ)]

    def get_queryset(self):
        qs = Supplier.objects.order_by('name')
        return qs if self.request.query_params.get('all') else qs.filter(is_active=True)

    def perform_create(self, serializer):
        need(can(self.request.user, MANAGE), 'Bạn không có quyền thêm nhà cung cấp.')
        s = serializer.save()
        log(self.request.user, 'supplier.create', s, summary=f'Thêm nhà cung cấp {s.name}')


class SupplierDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = SupplierSerializer
    permission_classes = [IsAuthenticated, needs(MANAGE)]
    queryset = Supplier.objects.all()

    @transaction.atomic
    def perform_update(self, serializer):
        before = snapshot(serializer.instance, SUPPLIER_LOG)
        s = serializer.save()
        changes = diff(before, snapshot(s, SUPPLIER_LOG))
        if changes:
            log(self.request.user, 'supplier.edit', s, summary=f'Sửa nhà cung cấp {s.name}', changes=changes)


class StockEntryListCreateView(generics.ListAPIView):
    """Phiếu nhập và trả hàng theo nhà cung cấp, cho màn công nợ. Lập phiếu thì dùng docs/."""
    pagination_class = Pages
    serializer_class = StockEntrySerializer
    permission_classes = [IsAuthenticated, needs(MANAGE)]

    def get_queryset(self):
        p = self.request.query_params
        qs = StockEntry.objects.filter(is_deleted=False, status='done', kind__in=('nhap', 'tra')).select_related('supplier', 'created_by').prefetch_related('lines__product').order_by('-created_at')
        if (p.get('supplier') or '').isdigit():
            qs = qs.filter(supplier_id=p['supplier'])
        return in_period(qs, p, 'date', keep=Q(date__isnull=True))


class SupplierPaymentListCreateView(generics.ListCreateAPIView):
    pagination_class = Pages
    serializer_class = SupplierPaymentSerializer
    permission_classes = [IsAuthenticated, needs('inventory.manage')]

    def get_queryset(self):
        qs = SupplierPayment.objects.select_related('supplier')
        supplier_id = self.request.query_params.get('supplier')
        if supplier_id:
            qs = qs.filter(supplier_id=supplier_id)
        return qs.order_by('-created_at')

    def perform_create(self, serializer):
        p = serializer.save(created_by=self.request.user)
        log(self.request.user, 'supplier.pay', p, summary=f'Ghi đã trả {p.supplier.name}, {int(p.amount):,}đ'.replace(',', '.'))


class SupplierDebtView(generics.GenericAPIView):
    """Còn phải trả từng nhà cung cấp = phiếu nhập chưa trả ngay − các lần đã trả − hàng trả lại. waiting: đề xuất chi đang chờ."""
    permission_classes = [IsAuthenticated, needs('inventory.manage')]
    serializer_class = SupplierSerializer

    def get(self, request):
        from apps.contracts.models import ExpenseRequest
        out = []
        for s in Supplier.objects.prefetch_related('entries', 'payments'):
            entries = [e for e in s.entries.all() if not e.is_deleted and e.status == 'done' and e.kind == 'nhap']
            back = sum(int(e.total_cost) for e in s.entries.all() if e.kind == 'tra' and e.status == 'done')
            later = sum(int(p.amount) for p in s.payments.all())
            if not entries and not later and not back:
                continue
            bought, now = sum(int(e.total_cost) for e in entries), sum(int(e.total_cost) for e in entries if e.payment_status == 'paid')
            wait = ExpenseRequest.objects.filter(supplier=s, is_deleted=False, status__in=('cho_duyet', 'da_duyet')).values_list('code', 'amount')
            last = max(entries, key=lambda e: (str(e.date or ''), e.id), default=None)
            out.append({'id': s.id, 'name': s.name, 'phone': s.phone, 'entries': len(entries), 'bought': bought, 'paid': now + later, 'returned': back, 'debt': bought - now - later - back,
                        'last': last and (last.date or timezone.localtime(last.created_at).date()), 'last_no': last.entry_no if last else '', 'waiting': [{'code': c, 'amount': int(a)} for c, a in wait]})
        return Response(sorted(out, key=lambda x: -x['debt']))


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs(READ)])
def me(request):
    """clinics: kho mình được xem; all: mọi cơ sở đang mở, để chọn nơi chuyển tới; wait: phiếu chờ mình nhận hoặc duyệt."""
    u, ids = request.user, clinics_of(request.user)
    every = list(Clinic.objects.filter(is_active=True).order_by('-is_main', 'name').values('id', 'name'))
    moving = StockEntry.objects.filter(_to(ids), is_deleted=False, status='moving').exclude(created_by=u).count() if can(u, STOCK) else 0
    todo = sum(duyet.can_approve(u, e, docs.FLOW) for e in StockEntry.objects.filter(is_deleted=False, status='pending').select_related('created_by'))
    counts = sum(duyet.can_approve(u, c, docs.FLOW) for c in StockCount.objects.filter(status='pending').select_related('user'))
    mine = [c for c in every if ids is None or c['id'] in ids]
    return Response({'clinics': mine, 'all': every, 'home': u.home_clinic_id if any(c['id'] == u.home_clinic_id for c in mine) else mine[0]['id'] if mine else None, 'wait': {'docs': moving + todo, 'counts': counts}})


def _to(ids):
    return Q(pk__isnull=False) if ids is None else Q(to_clinic__in=ids)


# ---- tồn kho ----
def _expiry_state(day, today, soon, urgent):
    if day is None:
        return ''
    left = (day - today).days
    return 'qua' if left < 0 else 'gap' if left <= urgent else 'sap' if left <= soon else ''


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs(READ)])
def stock_list(request):
    """Tồn theo hàng, kèm từng lô. Màn tự lọc nhóm, tìm, tự gom theo lô."""
    ids, today, cost = _view_clinics(request), timezone.localdate(), can(request.user, 'inventory.cost')
    soon, urgent, buy = get_setting('stock.expiry_days'), get_setting('stock.expiry_urgent'), get_setting('stock.buy_days')
    clinics = {c.pk: c for c in Clinic.objects.all()}
    scope = [i for i in clinics if (ids is None and clinics[i].is_active) or (ids is not None and i in ids)]
    products = list(Product.objects.filter(is_deleted=False))
    for p in products:
        if p.stock > 0 and not p.lots.exists():
            with transaction.atomic():
                stock.lock(p.pk)
    lots = defaultdict(list)
    for x in StockLot.objects.filter(qty__gt=0, **({} if ids is None else {'clinic__in': ids})).order_by(F('expiry').asc(nulls_last=True), 'id'):
        lots[x.product_id].append({'id': x.pk, 'clinic': x.clinic_id, 'clinic_name': clinics[x.clinic_id].name, 'code': x.code, 'expiry': x.expiry, 'qty': x.qty, 'state': _expiry_state(x.expiry, today, soon, urgent)})
    used = stock.used_30() if ids is None else defaultdict(int)
    for c in ids or ():
        for k, n in stock.used_30(clinic_id=c).items():
            used[k] += n
    rows = []
    for p in products:
        l = lots[p.pk]
        qty, good = sum(x['qty'] for x in l), sum(x['qty'] for x in l if x['state'] != 'qua')
        if not p.is_active and not qty:
            continue
        per = defaultdict(int)
        for x in l:
            per[x['clinic']] += x['qty'] if x['state'] != 'qua' else 0
        low = [c for c in scope if p.min_at(c) and per[c] <= p.min_at(c)]
        rate = used.get(p.pk, 0) / 30
        rows.append({'id': p.pk, 'name': p.name, 'sku': p.sku, 'barcode': p.barcode, 'unit': p.unit, 'pack_unit': p.pack_unit, 'pack_size': p.pack_size, 'category': p.category, 'active': p.is_active, 'track_lot': p.track_lot,
                     'qty': qty, 'good': good, 'min': sum(p.min_at(c) for c in scope), 'low': [clinics[c].name for c in low], 'used': used.get(p.pk, 0), 'days': round(good / rate) if rate > 0 else None,
                     'suggest': max(0, round(rate * buy) - good, max((p.min_at(c) - per[c] for c in low), default=0)), 'expiry': next((x['expiry'] for x in l if x['expiry']), None),
                     'cost': int(p.cost_price) if cost else None, 'value': int(p.cost_price) * qty if cost else None, 'lots': l})
    rows.sort(key=lambda r: (not r['low'], r['name'].lower()))
    flat = [x for r in rows for x in r['lots']]
    waiting = StockEntry.objects.filter(is_deleted=False).filter(Q(status='pending') & _q('clinic', ids) | Q(status='moving') & _q('to_clinic', ids)).count() + StockCount.objects.filter(_q('clinic', ids), status='pending').count()
    return Response({'rows': rows, 'numbers': {'low': sum(bool(r['low']) for r in rows), 'soon': sum(x['state'] in ('sap', 'gap') for x in flat), 'expired': sum(x['state'] == 'qua' for x in flat), 'waiting': waiting,
                                               'short': len(visits.shorts(ids)), 'value': sum(r['value'] for r in rows) if cost else None}, 'expiry_days': soon, 'buy_days': buy})


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs(READ)])
def lot_trace(request):
    """?product=&lot=&expiry=: lô này từ đâu về, đã bán hoặc dùng cho khách nào."""
    p = request.query_params
    qs = StockMovement.objects.filter(_q('clinic', clinics_of(request.user)), product_id=p.get('product') if (p.get('product') or '').isdigit() else 0, lot_code=p.get('lot') or '', expiry=docs.day(p.get('expiry')))
    return Response(_moves(qs.order_by('-id')))


def _moves(qs, limit=1000):
    """Dòng sổ kho kèm chứng từ, khách."""
    from apps.appointments.models import Appointment
    from apps.contracts.models import Contract
    rows, by = list(qs.select_related('product', 'created_by', 'clinic')[:limit]), defaultdict(set)
    for m in rows:
        by[m.ref_type].add(m.ref_id)
    ref = {('contract', i): (no, name, cid) for i, no, name, cid in Contract.objects.filter(pk__in=by['contract']).values_list('id', 'contract_no', 'customer__full_name', 'customer_id')}
    ref.update({('stock_entry', i): (no, '', None) for i, no in StockEntry.objects.filter(pk__in=by['stock_entry']).values_list('id', 'entry_no')})
    ref.update({('stock_count', i): (no, '', None) for i, no in StockCount.objects.filter(pk__in=by['stock_count']).values_list('id', 'code')})
    ref.update({('appointment', i): (f'Buổi {timezone.localtime(at):%d/%m/%Y}', name, cid) for i, at, name, cid in
                Appointment.objects.filter(pk__in=by['appointment']).values_list('id', 'scheduled_at', 'customer__full_name', 'customer_id')})
    out = []
    for m in rows:
        doc, customer, cid = ref.get((m.ref_type, m.ref_id), ('', '', None))
        out.append({'id': m.pk, 'at': m.created_at, 'product': m.product_id, 'product_name': m.product.name, 'unit': m.product.unit, 'clinic_name': m.clinic.name if m.clinic_id else '', 'lot': m.lot_code, 'expiry': m.expiry,
                    'change': m.change, 'after': m.after, 'reason': m.reason, 'reason_name': m.get_reason_display(), 'ref_type': m.ref_type, 'ref_id': m.ref_id, 'doc': doc, 'customer': customer, 'customer_id': cid,
                    'note': m.note, 'who': m.created_by.display_name if m.created_by_id else ''})
    return out


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs(READ)])
def movements(request):
    """Sổ kho ?product=&reason=&clinic=&from=&to="""
    p, qs = request.query_params, StockMovement.objects.filter(_q('clinic', _view_clinics(request)))
    if p.get('product'):
        qs = qs.filter(product_id=p['product'] if p['product'].isdigit() else 0)
    if p.get('reason'):
        qs = qs.filter(reason=p['reason'])
    return Response(_moves(in_period(qs, p, 'created_at__date').order_by('-created_at', '-id'), 3000))


# ---- phiếu kho ----
def _doc_q(user, ids):
    return _q('clinic', ids) | (Q(to_clinic__in=ids) if ids is not None else Q(pk__isnull=False))


def _doc(e, user, full=False):
    cost, mine = can(user, 'inventory.cost'), can(user, STOCK)
    step = duyet.current_step(e, docs.FLOW)
    out = {'id': e.pk, 'kind': e.kind, 'kind_name': e.get_kind_display(), 'code': e.entry_no, 'status': e.status, 'status_name': e.get_status_display(), 'clinic': e.clinic_id, 'clinic_name': e.clinic.name if e.clinic_id else '',
           'to_clinic': e.to_clinic_id, 'to_name': e.to_clinic.name if e.to_clinic_id else '', 'supplier': e.supplier_id, 'supplier_name': e.supplier.name if e.supplier_id else '', 'date': e.date, 'at': e.created_at,
           'who': e.created_by.display_name if e.created_by_id else '', 'what': ', '.join(f'{x.product.name} {stock.num(x.qty)} {x.product.unit}' for x in e.lines.all()), 'total': int(e.total_cost) if cost else None,
           'pay': e.payment_status if e.kind == 'nhap' else '', 'reason': e.reason, 'reason_name': catalog_name(docs.WHY[e.kind], e.reason) if e.kind in docs.WHY and e.reason else '', 'note': e.note, 'close_note': e.close_note, 'edits': e.edits,
           'waiting': step['label'] if step else '', 'files': len(e.files.all()) + bool(e.attachment)}
    at = here(user, e.clinic_id)
    out['acts'] = [k for k, ok in {
        'approve': duyet.can_approve(user, e, docs.FLOW), 'withdraw': e.status == 'pending' and e.created_by_id == user.pk,
        'receive': mine and e.status == 'moving' and here(user, e.to_clinic_id) and (e.created_by_id != user.pk or user.role in ('QUAN_LY', 'CHU_DN')),
        'edit': mine and at and e.status == 'done' and e.kind in docs.IN, 'undo': mine and at and (e.status == 'moving' or e.status == 'done' and (e.kind != 'chuyen' or here(user, e.to_clinic_id))),
        'again': mine and at and e.status in ('undone', 'rejected', 'withdrawn'), 'file': mine and (at or here(user, e.to_clinic_id))}.items() if ok]
    if full:
        out['lines'] = [{'id': x.pk, 'product': x.product_id, 'name': x.product.name, 'unit': x.product.unit, 'qty': x.qty, 'cost': float(x.cost_price) if cost else None, 'gift': x.is_gift, 'lot': x.lot_code, 'expiry': x.expiry, 'got': x.got} for x in e.lines.all()]
        out['steps'] = duyet.steps_of(e, docs.FLOW) if e.kind in ('huy', 'tra') else []
        out['received'] = {'who': e.received_by.display_name, 'at': e.received_at} if e.received_by_id else None
        out['request'] = {'id': e.request_id, 'code': e.request.code} if e.request_id else None
        out['file_list'] = [{'id': f.pk, 'name': f.name, 'url': f.file.url} for f in e.files.all()] + ([{'id': 0, 'name': e.attachment.name.split('/')[-1], 'url': e.attachment.url}] if e.attachment else [])
        out['log'] = _log(e)
    return out


def _log(obj):
    return list(ActivityLog.objects.filter(target_type=obj._meta.label_lower, target_id=obj.pk).order_by('-id').values('id', 'actor_name', 'summary', 'changes', 'reason', 'created_at')[:60])


_DOCS = lambda: StockEntry.objects.filter(is_deleted=False).select_related('clinic', 'to_clinic', 'supplier', 'created_by', 'received_by', 'request').prefetch_related('lines__product', 'files')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def doc_list(request):
    """?kind=&status=&clinic=&supplier=&from=&to=. Phiếu chưa xong thì kỳ nào cũng hiện."""
    if request.method == 'POST':
        e = docs.create(request.user, request.data)
        return Response(_doc(_DOCS().get(pk=e.pk), request.user, True), status=201)
    need(can(request.user, READ), 'Bạn không có quyền xem kho.')
    p = request.query_params
    qs = _DOCS().filter(_doc_q(request.user, _view_clinics(request)))
    for k in ('kind', 'status'):
        if p.get(k):
            qs = qs.filter(**{k: p[k]})
    if (p.get('supplier') or '').isdigit():
        qs = qs.filter(supplier_id=p['supplier'])
    return Response([_doc(e, request.user) for e in in_period(qs, p, 'created_at__date', keep=Q(status__in=('pending', 'moving'))).order_by('-created_at', '-id')[:2000]])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def doc_detail(request, pk):
    docs.get(request.user, pk)
    return Response(_doc(_DOCS().get(pk=pk), request.user, True))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def doc_action(request, pk, action):
    u, d = request.user, request.data or {}
    why = str(d.get('reason') or '').strip()[:255]
    if action in ('approve', 'reject', 'withdraw'):
        docs.answer(u, pk, action, why)
    elif action == 'receive':
        docs.receive(u, pk, d.get('got'), why)
    elif action == 'undo':
        docs.undo(u, pk, why)
    elif action == 'edit':
        docs.edit(u, pk, d)
    elif action == 'file':
        need(can(u, STOCK), 'Bạn không có quyền với phiếu này.')
        _attach(u, docs.get(u, pk), request.FILES.getlist('files'))
    else:
        raise Http404
    return Response(_doc(_DOCS().get(pk=pk), u, True))


def _attach(user, e, files):
    if not files:
        bad('Chọn ảnh hoặc file.')
    if len(files) + e.files.count() > 20:
        bad('Mỗi phiếu tối đa 20 file.')
    for f in files:
        if f.size > 20 * 1024 * 1024 or f.name.rsplit('.', 1)[-1].lower() not in ('jpg', 'jpeg', 'png', 'webp', 'heic', 'pdf', 'xlsx', 'xls', 'docx', 'doc'):
            bad(f'{f.name}: chỉ nhận ảnh, PDF, Excel, Word, tối đa 20 MB.')
    for f in files:
        StockFile.objects.create(entry=e, file=f, name=f.name[:200], created_by=user)
    log(user, 'stock.file', e, summary=f'Đính kèm {len(files)} file vào {e.entry_no}', clinic_id=e.clinic_id)


# ---- kiểm kho ----
def _count(c, user, full=False):
    lines, step = list(c.lines.all()), duyet.current_step(c, docs.FLOW)
    counting = c.status in ('counting', 'recount')
    hide = counting and get_setting('stock.hide_system')
    at = can(user, STOCK) and here(user, c.clinic_id)
    out = {'id': c.pk, 'code': c.code, 'clinic': c.clinic_id, 'clinic_name': c.clinic.name, 'category': c.category, 'group': catalog_name('stock_group', c.category) if c.category else 'Mọi nhóm', 'status': c.status, 'status_name': c.get_status_display(),
           'who': c.user.display_name if c.user_id else '', 'at': c.created_at, 'done_by': c.done_by.display_name if c.done_by_id else '', 'done_at': c.done_at, 'close_note': c.close_note, 'waiting': step['label'] if step else '',
           'total': len(lines), 'counted': sum(x.counted is not None for x in lines), 'wrong': None if hide else sum(x.counted is not None and x.counted != x.system for x in lines),
           'acts': [k for k, ok in {'count': at and counting, 'approve': duyet.can_approve(user, c, docs.FLOW), 'withdraw': c.status in ('counting', 'recount', 'pending') and (c.user_id == user.pk or user.role in ('QUAN_LY', 'CHU_DN'))}.items() if ok]}
    if full:
        cost = can(user, 'inventory.cost')
        out['hide'] = hide
        out['lines'] = [{'id': x.pk, 'product': x.product_id, 'name': x.product.name, 'unit': x.product.unit, 'category': x.product.category, 'lot': x.lot_code, 'expiry': x.expiry, 'counted': x.counted, 'reason': x.reason,
                         'system': None if hide else x.system, 'cost': int(x.product.cost_price) if cost else None} for x in lines]
        out['steps'], out['log'] = duyet.steps_of(c, docs.FLOW), _log(c)
    return out


_COUNTS = lambda: StockCount.objects.select_related('clinic', 'user', 'done_by').prefetch_related('lines__product')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def count_list(request):
    if request.method == 'POST':
        c = docs.start_count(request.user, request.data)
        return Response(_count(_COUNTS().get(pk=c.pk), request.user, True), status=201)
    need(can(request.user, READ), 'Bạn không có quyền xem kho.')
    return Response([_count(c, request.user) for c in _COUNTS().filter(_q('clinic', _view_clinics(request)))[:500]])


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def count_detail(request, pk, action=''):
    u, d = request.user, request.data or {}
    if request.method == 'GET':
        docs.get_count(u, pk)
    elif action == 'line':
        docs.set_line(u, pk, d)
    elif action == 'send':
        docs.send_count(u, pk)
    elif action in ('approve', 'reject', 'withdraw'):
        docs.answer_count(u, pk, action, str(d.get('reason') or '').strip()[:255])
    else:
        raise Http404
    return Response(_count(_COUNTS().get(pk=pk), u, True))


# ---- định mức, buổi thiếu vật tư ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs(READ)])
def norms(request):
    """Mọi dịch vụ đang bán kèm định mức, và thực dùng 30 ngày qua."""
    from apps.services.models import Service
    cost, by = can(request.user, 'inventory.cost'), defaultdict(list)
    for m in ServiceMaterial.objects.filter(product__is_deleted=False).select_related('product').order_by('id'):
        by[m.service_id].append({'product': m.product_id, 'name': m.product.name, 'unit': m.product.unit, 'qty': m.qty, 'cost': int(m.product.cost_price) * m.qty if cost else None})
    return Response({'rows': [{'id': s.pk, 'name': s.name, 'price': int(s.unit_price) if cost else None, 'lines': by[s.pk], 'cost': sum(x['cost'] for x in by[s.pk]) if cost else None} for s in Service.objects.filter(is_active=True).order_by('name')],
                     'actual': visits.compare(_view_clinics(request))})


@api_view(['PUT'])
@permission_classes([IsAuthenticated, needs(MANAGE)])
@transaction.atomic
def norm_save(request, pk):
    """{lines: [{product, qty}]}"""
    from apps.services.models import Service
    s = Service.objects.filter(pk=pk).first() or bad('Không tìm thấy dịch vụ.')
    raw, seen = request.data.get('lines'), {}
    if not isinstance(raw, list) or len(raw) > 60:
        bad('Danh sách vật tư không hợp lệ.')
    for x in raw:
        p = Product.objects.filter(pk=x.get('product') or 0, is_deleted=False).first() if isinstance(x, dict) else None
        if not p:
            bad('Chọn vật tư.')
        if p.pk in seen:
            bad(f'{p.name} đang có hai dòng. Gộp lại một dòng.')
        seen[p.pk] = (p, docs.whole(x.get('qty'), p.name, 1, 100_000))
    say = lambda rows: ', '.join(f'{p.name} {stock.num(n)} {p.unit}' for p, n in rows)
    old = say([(m.product, m.qty) for m in s.materials.select_related('product').order_by('id')])
    s.materials.all().delete()
    for p, n in seen.values():
        ServiceMaterial.objects.create(service=s, product=p, qty=n)
    if old != say(seen.values()):
        log(request.user, 'service.material', s, summary=f'{s.name}: định mức vật tư', changes={'material': [old, say(seen.values())]})
    return Response({'ok': True})


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs(READ)])
def short_list(request):
    return Response([{'id': x.pk, 'day': x.day, 'appointment': x.appointment_id, 'customer': x.appointment.customer.full_name, 'service': x.service.name if x.service_id else '', 'product': x.product.name, 'unit': x.product.unit,
                      'qty': x.qty, 'left': x.qty - x.taken, 'have': stock.usable(x.product, visits._clinic(x.appointment))} for x in visits.shorts(_view_clinics(request))])


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs(STOCK)])
def short_fix(request, pk):
    """{skip, reason}: trừ bù, hoặc thôi không trừ."""
    x = visits.VisitMaterial.objects.select_related('appointment').filter(pk=pk).first()
    need(x and here(request.user, visits._clinic(x.appointment)), 'Không tìm thấy dòng này trong phạm vi của bạn.')
    visits.make_up(request.user, pk, bool(request.data.get('skip')), str(request.data.get('reason') or '').strip()[:255])
    return Response({'ok': True})


# ---- đề nghị mua ----
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs(STOCK)])
def buy(request):
    """GET: đề nghị đã duyệt, hàng chưa về. POST {clinic, supplier, lines: [{product, qty}], amount, note}: gửi thành đề xuất chi."""
    from apps.contracts.expense_api import create_expense
    from apps.contracts.models import ExpenseRequest
    u = request.user
    if request.method == 'GET':
        qs = ExpenseRequest.objects.filter(_q('clinic', _view_clinics(request)), is_deleted=False, status__in=('cho_duyet', 'da_duyet', 'da_chi')).exclude(stock_lines=[]).exclude(stock_entries__status='done').order_by('-id')[:200]
        names = Product.objects.in_bulk({x['product'] for e in qs for x in e.stock_lines})
        return Response([{'id': e.pk, 'code': e.code, 'title': e.title, 'status': e.status, 'status_name': e.get_status_display(), 'clinic': e.clinic_id, 'supplier': e.supplier_id, 'amount': int(e.amount),
                          'lines': [{**x, 'name': names[x['product']].name, 'unit': names[x['product']].unit} for x in e.stock_lines if x['product'] in names]} for e in qs])
    d = request.data
    clinic, lines = clinic_in(u, d.get('clinic')), docs.clean_lines('xuat', d.get('lines'))
    amount, supplier = docs.whole(d.get('amount'), 'Số tiền dự kiến', 1, 10 ** 11), None
    if d.get('supplier'):
        supplier = Supplier.objects.filter(pk=d['supplier']).first() or bad('Không tìm thấy nhà cung cấp.')
    with transaction.atomic():
        e = create_expense(u, amount, 'Mua ' + ', '.join(f'{x["p"].name} {stock.num(x["qty"])} {x["p"].unit}' for x in lines), get_setting('stock.expense'), clinic_id=clinic, supplier=supplier,
                           reason=str(d.get('note') or '').strip()[:1000], payment_method='transfer', payee_name=supplier.name if supplier else '', stock_lines=[{'product': x['p'].pk, 'qty': x['qty']} for x in lines])
        log(u, 'expense.create', e, summary=f'Đề nghị mua hàng {e.code}', clinic_id=clinic)
    return Response({'id': e.pk, 'code': e.code, 'status': e.status}, status=201)
