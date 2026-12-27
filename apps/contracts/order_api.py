"""Chi tiết một đơn: dòng hàng, tiền, buổi, lịch sử. Một lần gọi đủ cho cả khung xem đơn."""
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import ActivityLog
from apps.quyen.services import can

from .models import Payment, SessionEntry
from .order_actions import cancel_block, delivered_goods, void_block
from .payment_api import PaymentOutSerializer
from .refunds import refund_block, refund_row
from .serializers import ContractDetailSerializer, ContractLineSerializer, SessionEntrySerializer


def _money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


def _history(contract, payments):
    """Nhật ký của đơn + các mốc của đơn có từ trước khi có nhật ký."""
    ids = [p.id for p in payments]
    logs = list(ActivityLog.objects.filter(Q(target_type='contracts.contract', target_id=contract.id)
                                           | Q(target_type='contracts.payment', target_id__in=ids)))
    seen = {x.action for x in logs if x.target_type == 'contracts.contract'}
    rows = [(x.created_at, x.actor_name, x.summary, x.reason) for x in logs]
    name = lambda u: u.display_name if u else ''
    if 'contract.create' not in seen:
        rows.append((contract.created_at, name(contract.created_by), f'Tạo đơn {contract.contract_no}', ''))
    if contract.approved_at and not seen & {'contract.approve', 'contract.reject'}:
        rows.append((contract.approved_at, name(contract.approved_by),
                     'Từ chối đơn' if contract.approval_status == 'rejected' else 'Duyệt đơn', ''))
    for p in payments:
        rows.append((p.created_at, name(p.received_by), f'Ghi thu {_money(p.total)}', p.note))
        if p.verified_at:
            word = {'da_xac_nhan': 'Xác nhận thu', 'lech': 'Báo lệch lần thu'}.get(p.verify_status, 'Xem lần thu')
            rows.append((p.verified_at, name(p.verified_by), f'{word} {_money(p.total)}', p.verify_note))
    for r in contract.refunds.all():
        rows.append((r.created_at, name(r.user), f'Lập phiếu hoàn {r.code}, {_money(r.amount)}', r.reason))
    for d in contract.applied_deposits.filter(status='da_dung', is_deleted=False):
        rows.append((getattr(d, 'settled_at', None) or d.created_at, '', f'Trừ cọc {d.code}, {_money(d.amount)}', ''))
    rows.sort(key=lambda r: _at(r[0]), reverse=True)
    return [{'at': _at(a).isoformat(), 'who': w, 'what': t, 'reason': r or ''} for a, w, t, r in rows]


def _at(v):
    if hasattr(v, 'hour'):
        return v
    return timezone.make_aware(timezone.datetime(v.year, v.month, v.day))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def order_detail(request, pk):
    """GET /api/contracts/{id}/order/"""
    from .views import _contract_queryset
    user = request.user
    contract = _contract_queryset(user).filter(pk=pk).first()
    if not contract:
        return Response({'detail': 'Không tìm thấy đơn hoặc đơn ngoài phạm vi của bạn.'}, status=404)
    payments = list(Payment.all_objects.filter(contract=contract).select_related('received_by', 'verified_by', 'void_by', 'contract').prefetch_related('installments'))
    deposits = contract.applied_deposits.filter(status='da_dung', is_deleted=False)
    lines = contract.lines.select_related('contract').prefetch_related('courses')
    entries = SessionEntry.objects.filter(course__contract=contract).select_related('course__service', 'course__contract')
    return Response({
        **ContractDetailSerializer(contract).data,
        'lines': ContractLineSerializer(lines, many=True).data,
        'payments': [{**PaymentOutSerializer(p).data, 'void_block': 'Phiếu đã huỷ.' if p.void_at else void_block(user, p)} for p in payments],
        'cancel': {'block': cancel_block(contract), 'goods': [str(g.get('name')) for g in delivered_goods(contract)]} if can(user, 'contracts.cancel') else None,
        'declared': int(contract.cash_amount + contract.transfer_amount + contract.card_amount + contract.installment_amount),
        'deposits': [{'id': d.id, 'code': d.code, 'amount': int(d.amount)} for d in deposits],
        'refunds': [refund_row(r, user) for r in contract.refunds.select_related('user', 'paid_by', 'customer', 'contract', 'deposit')],
        'refund': {'block': refund_block(contract), 'method': 'cash' if contract.payment_method == 'cash' else 'transfer'} if can(user, 'refunds.create') else None,
        'entries': SessionEntrySerializer(entries, many=True).data,
        'history': _history(contract, payments),
    })
