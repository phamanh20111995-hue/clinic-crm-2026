"""Khoản thấy trong sao kê mà không khớp phiếu thu: chưa vào đơn, dư tiền, lệch tiền. Nhập tay, sau này SePay đẩy vào cùng chỗ này."""
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.quyen.services import can

from .cashbook import clinic_q
from .cashday import clinic_of, day_of
from .models import BankTxn, Payment

RESULTS = {'khop': 'Đã khớp lần thu', 'coc': 'Giữ làm cọc', 'tra_lai': 'Trả lại khách', 'khac': 'Không phải tiền khách'}


def _expected(t):
    return int(t.payment.transfer_amount) if t.payment_id else None


def group_of(t):
    if t.result:
        return 'xong'
    if not t.payment_id:
        return 'chua'
    return 'du' if int(t.amount) > _expected(t) else 'lech'


def row(t):
    c = t.payment.contract if t.payment_id else None
    return {'id': t.id, 'date': t.date, 'amount': int(t.amount), 'content': t.content, 'ref': t.ref, 'group': group_of(t), 'payment': t.payment_id,
            'expected': _expected(t), 'contract_id': c.id if c else None, 'contract_no': c.contract_no if c else '', 'customer_name': c.customer.full_name if c else '',
            'result': t.result, 'result_label': RESULTS.get(t.result, ''), 'result_note': t.result_note, 'by_name': t.created_by.display_name if t.created_by_id else '',
            'done_by_name': t.done_by.display_name if t.done_by_id else ''}


def _payment(raw, cid):
    if not raw:
        return None
    p = Payment.objects.filter(clinic_q('contract__clinic_id', cid), pk=raw, transfer_amount__gt=0).select_related('contract__customer').first()
    if not p:
        raise ValidationError({'detail': 'Không tìm thấy lần thu chuyển khoản này.'})
    return p


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def bank_txns(request):
    """GET ?clinic_id=&all=1. POST {date, amount, content, ref, payment?}."""
    user = request.user
    if not can(user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền xem tiền về ngân hàng.'}, status=403)
    if request.method == 'GET':
        cid = clinic_of(user, request.query_params.get('clinic_id'))
        qs = BankTxn.objects.filter(clinic_q('clinic_id', cid)).select_related('payment__contract__customer', 'created_by', 'done_by')
        return Response([row(t) for t in (qs if request.query_params.get('all') else qs.filter(result=''))[:1000]])
    d = request.data or {}
    cid, amount = clinic_of(user, d.get('clinic_id')), d.get('amount')
    if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= 10 ** 12:
        return Response({'detail': 'Số tiền phải lớn hơn 0.'}, status=400)
    with transaction.atomic():
        t = BankTxn(clinic_id=cid, date=day_of(d.get('date'), timezone.localdate()), amount=amount, content=str(d.get('content') or '').strip()[:255],
                    ref=str(d.get('ref') or '').strip()[:60], payment=_payment(d.get('payment'), cid), created_by=user)
        if t.payment_id and _expected(t) == amount:
            t.result, t.done_by, t.done_at = 'khop', user, timezone.now()
        t.save()
        log(user, 'bank.create', t, summary=f'Ghi khoản ngân hàng {amount:,}đ'.replace(',', '.'), reason=t.content)
    return Response(row(t), status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def bank_resolve(request, pk):
    """{payment} để gắn vào lần thu, hoặc {result, note} để kết thúc."""
    user, d = request.user, request.data or {}
    if not can(user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền xử lý khoản này.'}, status=403)
    t = BankTxn.objects.select_for_update().filter(pk=pk, result='').first()
    if not t:
        return Response({'detail': 'Không tìm thấy khoản này, hoặc đã xử lý rồi.'}, status=404)
    cid = clinic_of(user, t.clinic_id)
    if d.get('payment'):
        t.payment = _payment(d['payment'], cid)
        if _expected(t) == int(t.amount):
            t.result = 'khop'
    else:
        note = str(d.get('note') or '').strip()[:255]
        if d.get('result') not in RESULTS:
            return Response({'detail': 'Chọn cách xử lý.'}, status=400)
        if not note:
            return Response({'detail': 'Vui lòng ghi rõ đã xử lý thế nào.'}, status=400)
        t.result, t.result_note = d['result'], note
    if t.result:
        t.done_by, t.done_at = user, timezone.now()
    t.save()
    log(user, 'bank.resolve', t, summary=f'Xử lý khoản ngân hàng {int(t.amount):,}đ: '.replace(',', '.') + (RESULTS.get(t.result) or f'gắn vào đơn {t.payment.contract.contract_no}'), reason=t.result_note)
    return Response(row(t))
