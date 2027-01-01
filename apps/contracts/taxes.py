"""Nhóm thuế của dịch vụ, hàng hoá; sổ doanh thu; hoá đơn đã xuất; hồ sơ chữa bệnh. Số thuế chỉ là ước tính, không thay tờ khai.

Công ty (khấu trừ): giá đã gồm GTGT, thuế = tiền × r / (100 + r). Hộ kinh doanh: thuế = doanh thu × tỷ lệ, có thêm TNCN.
Loại hình chọn theo từng cơ sở ('tax.regime'), mức thuế theo ngày áp dụng ('tax.rates')."""
from datetime import date as date_cls

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.scoping import scope_by_clinic
from apps.audit.services import log
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_name, check_catalog_code, get_setting
from apps.customers.models import ConsentForm, CustomerImage
from apps.inventory.models import Product
from apps.quyen.services import can
from apps.services.models import Service

from .models import Contract, Invoice, Refund

NO_RIGHT = {'detail': 'Bạn không có quyền xem phần thuế.'}


def rate_row(day):
    rows = get_setting('tax.rates')
    return next((r for r in reversed(rows) if r['from'] <= day.isoformat()), rows[0])


def tax_of(amount, group, day, clinic_id):
    """{'rate': % GTGT hoặc None, 'vat', 'pit'} của một khoản."""
    row = rate_row(day)
    if get_setting('tax.regime', clinic_id) == 'household':
        r, p = row['vat'].get(group), row['pit'].get(group)
        return {'rate': r, 'vat': round(amount * (r or 0) / 100), 'pit': round(amount * (p or 0) / 100)}
    r = row['company'].get(group)
    return {'rate': r, 'vat': round(amount * (r or 0) / (100 + (r or 0))), 'pit': 0}


def line_group(line):
    if line.kind == 'product':
        return (line.product.tax_group if line.product_id else '') or 'ban_hang'
    return (line.service.tax_group if line.service_id else '') or get_setting('tax.default')


def split(contract):
    """Giá trị đơn chia theo nhóm thuế, cộng lại đúng bằng final_amount. Cần prefetch lines__service, lines__product."""
    out = {}
    for x in contract.lines.all():
        if not x.is_gift and x.amount:
            g = line_group(x)
            out[g] = out.get(g, 0) + x.amount
    total, want = sum(out.values()), int(contract.final_amount)
    if not total:
        return {get_setting('tax.default'): want}
    if total != want:                       # giảm giá cả đơn: chia đều theo tỷ lệ, phần lẻ dồn vào nhóm lớn nhất
        out = {g: round(v * want / total) for g, v in out.items()}
        big = max(out, key=out.get)
        out[big] += want - sum(out.values())
    return out


def _refund_split(r):
    """Hoàn buổi thì trừ đúng nhóm của dịch vụ đó."""
    lines = {x.id: x for x in r.contract.lines.all()}
    out = {}
    for i in r.items or []:
        x = lines.get(i.get('line'))
        g = line_group(x) if x else get_setting('tax.default')
        out[g] = out.get(g, 0) + int(i.get('value') or 0)
    diff = int(r.value) - sum(out.values())
    if diff:
        g = max(out, key=out.get) if out else max(split(r.contract), key=split(r.contract).get)
        out[g] = out.get(g, 0) + diff
    return out


def _orders(user):
    return (scope_by_clinic(Contract.objects.filter(is_deleted=False, approval_status='approved'), user)
            .select_related('customer', 'clinic').prefetch_related('lines__service', 'lines__product', 'invoices', 'payments', 'applied_deposits', 'refunds'))


def _live(contract):
    return [i for i in contract.invoices.all() if not i.void_at]


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def revenue_book(request):
    """Sổ doanh thu ?from=&to=&clinic_id=. Ngày = ngày duyệt đơn; hoàn tiền là dòng âm theo ngày chi."""
    user, p = request.user, request.query_params
    if not can(user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    cid, out = int(p['clinic_id']) if (p.get('clinic_id') or '').isdigit() else None, []

    def add(key, day, code, c, text, group, amount, invoice='', back=False):
        out.append({'id': key, 'date': day, 'code': code, 'contract_id': c.id, 'customer_id': c.customer_id, 'customer_name': c.customer.full_name, 'text': text, 'group': group,
                    'group_name': catalog_name('tax_group', group), 'amount': amount, 'invoice': invoice, 'back': back,
                    'regime': get_setting('tax.regime', c.clinic_id), **tax_of(amount, group, day, c.clinic_id)})

    qs = _orders(user)
    if cid:
        qs = qs.filter(clinic_id=cid)
    for c in in_period(qs, p, 'approved_at__date').order_by('approved_at', 'id'):
        day = timezone.localtime(c.approved_at).date() if c.approved_at else timezone.localtime(c.created_at).date()
        names = {}
        for x in c.lines.all():
            if not x.is_gift:
                names.setdefault(line_group(x), []).append(x.name)
        for g, amount in split(c).items():
            add(f'c{c.id}{g}', day, c.contract_no, c, ', '.join(names.get(g, [])) or 'Bán hàng, dịch vụ', g, amount, ', '.join(i.number for i in _live(c)))
    back = scope_by_clinic(Refund.objects.filter(status='paid', contract__isnull=False, contract__approval_status='approved', value__gt=0), user)
    if cid:
        back = back.filter(clinic_id=cid)
    for r in in_period(back, p, 'paid_at').select_related('contract__customer').prefetch_related('contract__lines__service', 'contract__lines__product'):
        for g, amount in _refund_split(r).items():
            add(f'r{r.id}{g}', r.paid_at, r.code, r.contract, f'Hoàn tiền đơn {r.contract.contract_no}', g, -amount, back=True)
    out.sort(key=lambda x: (x['date'], x['id']))
    return Response(out)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def tax_groups(request):
    """GET: dịch vụ, hàng và nhóm thuế đang gán. POST {kind: service|product, ids: [..], group}."""
    if not can(request.user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    models = {'service': Service, 'product': Product}
    if request.method == 'POST':
        kind, ids = request.data.get('kind'), request.data.get('ids')
        if kind not in models or not isinstance(ids, list) or not ids or any(not isinstance(i, int) for i in ids):
            return Response({'detail': 'Chọn dịch vụ hoặc hàng cần xếp nhóm.'}, status=400)
        group = check_catalog_code('tax_group', request.data.get('group') or '', '')
        with transaction.atomic():
            for x in models[kind].objects.select_for_update().filter(pk__in=ids).exclude(tax_group=group):
                old, x.tax_group = x.tax_group, group
                x.save(update_fields=['tax_group'])
                log(request.user, 'tax.group', x, summary=f'Đổi nhóm thuế {x.name}', changes={'tax_group': [catalog_name('tax_group', old), catalog_name('tax_group', group)]})
    out = [{'kind': 'service', 'id': x.id, 'name': x.name, 'group': x.tax_group, 'active': x.is_active} for x in Service.objects.order_by('name')]
    out += [{'kind': 'product', 'id': x.id, 'name': x.name, 'group': x.tax_group, 'active': x.is_active} for x in Product.objects.filter(is_deleted=False).order_by('name')]
    return Response(out)


# ---- hoá đơn đã xuất
def invoice_row(i):
    return {'id': i.id, 'number': i.number, 'date': i.date, 'amount': int(i.amount), 'vat': int(i.vat), 'buyer': i.buyer, 'tax_code': i.tax_code, 'file': i.file.url if i.file else ''}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def invoices(request):
    """Mỗi đơn đã duyệt một dòng, kèm hoá đơn đã ghi. Đơn khách yêu cầu mà chưa xuất thì luôn hiện."""
    from django.db.models import Q
    if not can(request.user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    out = []
    for c in in_period(_orders(request.user), request.query_params, 'approved_at__date', keep=Q(invoice_info__want=True)).order_by('-approved_at', '-id'):
        live, info, amount = _live(c), c.invoice_info or {}, c.net_amount
        day = timezone.localtime(c.approved_at or c.created_at).date()
        out.append({'id': c.id, 'contract_no': c.contract_no, 'date': day, 'customer_id': c.customer_id, 'customer_name': c.customer.full_name, 'amount': amount,
                    'vat': sum(tax_of(v, g, day, c.clinic_id)['vat'] for g, v in split(c).items()), 'paid': order_full(c), 'info': info, 'invoices': [invoice_row(i) for i in live],
                    'state': 'xong' if live and sum(int(i.amount) for i in live) >= amount else 'thieu' if live else 'yeu_cau' if info.get('want') else 'chua'})
    return Response(out)


def order_full(c):
    from .money import order_debt
    return order_debt(c) <= 0


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def invoice_save(request, pk):
    """Ghi số hoá đơn đã xuất cho đơn (form có thể kèm file)."""
    user, d = request.user, request.data
    if not can(user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    c = _orders(user).filter(pk=pk).first()
    if not c:
        return Response({'detail': 'Không tìm thấy đơn đã duyệt.'}, status=404)
    number = str(d.get('number') or '').strip()
    try:
        day, amount, vat = date_cls.fromisoformat(d.get('date') or ''), int(d.get('amount')), int(d.get('vat') or 0)
    except (TypeError, ValueError):
        return Response({'detail': 'Nhập đủ ngày và số tiền trên hoá đơn.'}, status=400)
    if not number or amount <= 0 or not 0 <= vat < amount:
        return Response({'detail': 'Nhập số hoá đơn, số tiền lớn hơn 0, tiền thuế nhỏ hơn số tiền.'}, status=400)
    if day > timezone.localdate():
        return Response({'detail': 'Ngày hoá đơn không được sau hôm nay.'}, status=400)
    if Invoice.objects.filter(number__iexact=number, void_at__isnull=True, date__year=day.year).exists():
        return Response({'detail': f'Số hoá đơn {number} đã ghi cho đơn khác trong năm {day.year}.'}, status=400)
    f = request.FILES.get('file')
    if f and (f.size > 10 * 1024 * 1024 or not f.name.lower().endswith(('.pdf', '.xml', '.jpg', '.jpeg', '.png'))):
        return Response({'detail': 'File hoá đơn là PDF, XML hoặc ảnh, tối đa 10MB.'}, status=400)
    i = Invoice.objects.create(contract=c, number=number[:40], date=day, amount=amount, vat=vat, buyer=str(d.get('buyer') or '').strip()[:200],
                               tax_code=str(d.get('tax_code') or '').strip()[:20], file=f or '', created_by=user)
    log(user, 'invoice.create', i, summary=f'Ghi hoá đơn {number} cho đơn {c.contract_no}', clinic_id=c.clinic_id)
    return Response(invoice_row(i), status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def invoice_void(request, pk):
    if not can(request.user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    i = Invoice.objects.select_for_update().filter(pk=pk, void_at__isnull=True).select_related('contract').first()
    if not i or not _orders(request.user).filter(pk=i.contract_id).exists():
        return Response({'detail': 'Không tìm thấy hoá đơn.'}, status=404)
    reason = str(request.data.get('reason') or '').strip()
    if not reason:
        return Response({'detail': 'Vui lòng ghi lý do.'}, status=400)
    i.void_at, i.void_reason = timezone.now(), reason[:255]
    i.save(update_fields=['void_at', 'void_reason'])
    log(request.user, 'invoice.void', i, summary=f'Bỏ hoá đơn {i.number} của đơn {i.contract.contract_no}', reason=reason, clinic_id=i.contract.clinic_id)
    return Response({'ok': True})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def invoice_want(request, pk):
    """Khách yêu cầu xuất hoá đơn {want, buyer, tax_code, address, email}."""
    if not can(request.user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    c = _orders(request.user).filter(pk=pk).first()
    if not c:
        return Response({'detail': 'Không tìm thấy đơn đã duyệt.'}, status=404)
    d = request.data
    info = {'want': d.get('want') is True, **{k: str(d.get(k) or '').strip()[:200] for k in ('buyer', 'tax_code', 'address', 'email')}}
    if info['tax_code'] and not info['tax_code'].replace('-', '').isdigit():
        return Response({'detail': 'Mã số thuế chỉ gồm chữ số.'}, status=400)
    c.invoice_info = info
    c.save(update_fields=['invoice_info'])
    log(request.user, 'invoice.want', c, summary=f'{"Khách yêu cầu hoá đơn" if info["want"] else "Bỏ yêu cầu hoá đơn"}, đơn {c.contract_no}')
    return Response(info)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def medical_files(request):
    """Đơn có dịch vụ chữa bệnh: đủ CCCD, ảnh trước và sau, phiếu đã ký, hoá đơn chưa."""
    if not can(request.user, 'tax.manage'):
        return Response(NO_RIGHT, status=403)
    orders = [c for c in in_period(_orders(request.user), request.query_params, 'approved_at__date').order_by('-approved_at') if 'chua_benh' in split(c)]
    who = {c.customer_id for c in orders}
    shots = set(CustomerImage.objects.filter(customer_id__in=who, image_type__in=('truoc', 'sau')).values_list('customer_id', 'image_type'))
    signed = set(ConsentForm.objects.filter(customer_id__in=who, status='da_ky').values_list('customer_id', flat=True))
    return Response([{'id': c.id, 'contract_no': c.contract_no, 'date': timezone.localtime(c.approved_at or c.created_at).date(), 'customer_id': c.customer_id, 'customer_name': c.customer.full_name,
                      'names': ', '.join(x.name for x in c.lines.all() if line_group(x) == 'chua_benh'), 'cccd': bool(c.customer.so_giay_to),
                      'photos': (c.customer_id, 'truoc') in shots and (c.customer_id, 'sau') in shots, 'signed': c.customer_id in signed, 'invoice': bool(_live(c))} for c in orders])
