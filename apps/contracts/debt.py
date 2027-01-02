"""Hẹn trả nợ của từng đơn, số tổng hợp công nợ, tiền khách đã trả mà chưa dùng, sổ thu tiền."""
from collections import defaultdict
from datetime import date as date_cls, timedelta

from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.scoping import till_q
from apps.audit.services import log
from apps.cauhinh.period import in_period
from apps.cauhinh.services import get_setting
from apps.quyen.services import can, contract_q, customer_q, scope

from .models import Contract, Deposit, Payment, Refund, TreatmentCourse
from .money import order_paid


def default_due(contract, day):
    """Ngày hẹn trả điền sẵn lúc duyệt đơn. Cài đặt để 0 thì không hẹn."""
    days = get_setting('pay.due_days', contract.clinic_id)
    return day + timedelta(days=days) if days else None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def set_due(request, pk):
    """Đổi ngày hẹn trả {due_date | null}. Người ghi thu được của khách đó thì đổi được."""
    if not can(request.user, 'payments.create'):
        return Response({'detail': 'Bạn không có quyền đổi ngày hẹn trả.'}, status=403)
    c = Contract.objects.filter(contract_q(request.user, scope(request.user, 'contracts.read')), pk=pk, is_deleted=False, approval_status='approved').first()
    if not c:
        return Response({'detail': 'Không tìm thấy đơn đã duyệt.'}, status=404)
    raw = request.data.get('due_date')
    try:
        day = date_cls.fromisoformat(raw) if raw else None
    except (TypeError, ValueError):
        return Response({'detail': 'Ngày hẹn trả không hợp lệ.'}, status=400)
    old, c.due_date = c.due_date, day
    if old != day:
        c.save(update_fields=['due_date'])
        log(request.user, 'contract.due', c, summary=f'Đổi ngày hẹn trả đơn {c.contract_no}',
            changes={'due_date': [old.isoformat() if old else '', day.isoformat() if day else '']})
    return Response({'due_date': day})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def debt_summary(request):
    """Tiền thu nợ 30 ngày qua: các lần thu sau ngày duyệt đơn."""
    sc = scope(request.user, 'customers.view_debt')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    since = timezone.localdate() - timedelta(days=30)
    qs = Payment.objects.filter(contract_q(request.user, sc, 'contract__'), contract__is_deleted=False, contract__approval_status='approved',
                                contract__approved_at__isnull=False, received_at__gte=since).select_related('contract').prefetch_related('installments')
    late = [p for p in qs if p.received_at > timezone.localtime(p.contract.approved_at).date()]
    return Response({'collected': sum(p.settled_total for p in late), 'times': len(late)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def unearned(request):
    """Buổi khách đã trả tiền mà chưa làm. Đơn trả một phần thì chỉ tính tới số khách đã trả."""
    sc = scope(request.user, 'deposits.read')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    rows = unearned_of(Contract.objects.filter(contract_q(request.user, sc), is_deleted=False, approval_status='approved'))
    return Response({'value': round(sum(r['value'] for r in rows)), 'sessions': sum(r['sessions'] for r in rows), 'customers': len({r['customer'] for r in rows})})


def unearned_of(orders):
    """[{contract, no, customer, name, value, sessions}] từng đơn đã duyệt còn buổi khách đã trả tiền."""
    out = []
    for c in orders.select_related('customer').prefetch_related('payments', 'applied_deposits', 'refunds', Prefetch('courses', TreatmentCourse.objects.select_related('line')), 'courses__entries', 'courses__sessions'):
        left = used = n = 0
        for k in c.courses.all():
            if k.is_deleted or not k.line or not k.line.qty:
                continue
            change = sum(e.change for e in k.entries.all()) if k.entries.all() else k.so_buoi - sum(not x.is_deleted for x in k.sessions.all())
            unit = k.line.amount / k.line.qty
            left, used, n = left + change * unit, used + (k.line.qty - change) * unit, n + change
        goods = int(c.net_amount) - left - used          # hàng hoá trong đơn coi như khách đã nhận
        keep = min(left, max(0, order_paid(c) - used - max(0, goods)))
        if n > 0 and keep > 0:
            out.append({'contract': c.pk, 'no': c.contract_no, 'customer': c.customer_id, 'name': c.customer.full_name, 'value': round(keep), 'sessions': n})
    return out


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def receipts(request):
    """Sổ thu tiền: mỗi lần thu, nhận cọc, hoàn tiền là một dòng. ?from=&to=&clinic_id="""
    user, p = request.user, request.query_params
    sc = scope(user, 'contracts.read')
    if not sc or not can(user, 'reports.revenue'):
        return Response({'detail': 'Bạn không có quyền xem sổ thu tiền.'}, status=403)
    cid = int(p['clinic_id']) if (p.get('clinic_id') or '').isdigit() else None
    out = []

    def add(key, day, at, code, amounts, who, by, status, ref='', **extra):
        out.append({'id': key, 'date': day, 'at': at, 'code': code, **amounts, 'total': sum(amounts.values()), 'customer_name': who.full_name,
                    'customer_id': who.id, 'customer_phone': who.phone, 'by_name': by.display_name if by else '', 'status': status, 'ref': ref, **extra})

    pays = Payment.objects.filter(contract_q(user, sc, 'contract__'), contract__is_deleted=False)
    if cid:
        pays = pays.filter(contract__clinic_id=cid)
    pays = list(in_period(pays, p, 'received_at', keep=Q(received_at__isnull=True)).select_related('contract__customer', 'received_by'))
    order = defaultdict(list)          # số thứ tự lần thu trong đơn, tính cả phiếu đã huỷ để số không đổi
    for i, c in Payment.all_objects.filter(contract_id__in={x.contract_id for x in pays}).order_by('id').values_list('id', 'contract_id'):
        order[c].append(i)
    for x in pays:
        add(f'p{x.id}', x.received_at, x.created_at, f'{x.contract.contract_no}/{order[x.contract_id].index(x.id) + 1}',
            {'cash': int(x.cash_amount), 'transfer': int(x.transfer_amount), 'card': int(x.card_amount), 'installment': int(x.installment_amount)},
            x.contract.customer, x.received_by, x.verify_status, x.card_ref, kind='thu', contract_id=x.contract_id, contract_no=x.contract.contract_no, note=x.note)
    deps = Deposit.objects.filter(till_q(user), customer_q(user, sc, 'customer__'), is_deleted=False)
    deps = in_period(deps.filter(clinic_id=cid) if cid else deps, p, 'received_at')
    for d in deps.select_related('customer', 'received_by'):
        cash = d.cash_amount if d.cash_amount or d.transfer_amount else d.amount if d.method == 'cash' else 0
        add(f'd{d.id}', d.received_at, d.created_at, d.code, {'cash': int(cash), 'transfer': int(d.amount) - int(cash), 'card': 0, 'installment': 0},
            d.customer, d.received_by, d.verify_status, d.so_phieu, kind='coc', contract_id=None, contract_no='', note=d.reason)
    refs = Refund.objects.filter(till_q(user), customer_q(user, sc, 'customer__'), status='paid')
    refs = in_period(refs.filter(clinic_id=cid) if cid else refs, p, 'paid_at')
    for r in refs.select_related('customer', 'paid_by', 'contract'):
        n = -int(r.amount)
        add(f'r{r.id}', r.paid_at, r.closed_at, r.code, {'cash': n if r.method == 'cash' else 0, 'transfer': 0 if r.method == 'cash' else n, 'card': 0, 'installment': 0},
            r.customer, r.paid_by, 'da_xac_nhan', kind='hoan', contract_id=r.contract_id, contract_no=r.contract.contract_no if r.contract_id else '', note=r.reason)
    out.sort(key=lambda x: (str(x['date'] or '9999'), str(x['at'] or '')), reverse=True)
    return Response(out)
