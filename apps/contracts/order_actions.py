"""Huỷ đơn, huỷ phiếu thu ghi nhầm, điều chỉnh buổi, gia hạn gói. Mỗi việc đúng một hàm ở đây.

Huỷ đơn KHÔNG tự trả tiền: tiền đang giữ của khách đi ra bằng phiếu hoàn riêng.
Huỷ phiếu thu chỉ dùng khi ghi nhầm: phiếu nằm lại, bị loại khỏi mọi phép cộng tiền.
"""
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.services import get_setting
from apps.chat.notifications import notify_event
from apps.duyet import services as duyet
from apps.inventory import stock
from apps.inventory.models import Product
from apps.quyen.services import can, customer_in_scope, scope

from .ledger import close_contract, open_ledger, post_entry
from .cashday import check_open
from .models import CashReconciliation, Contract, Payment, SessionAdjustment, TreatmentCourse
from .verify import is_recorder

FLOW = 'session'


def _loi(msg, code=400):
    raise ValidationError({'detail': msg}) if code == 400 else PermissionDenied(msg)


def _reason(request):
    reason = ' '.join(str(request.data.get('reason') or '').split())
    if not reason:
        _loi('Vui lòng ghi lý do.')
    return reason[:255]


def money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


# ---- huỷ đơn
def delivered_goods(contract):
    return [i for i in (contract.items or []) if isinstance(i, dict) and i.get('product_id') and not i.get('service_id')
            and i.get('delivery_status') == 'da_giao']


def cancel_block(contract):
    """Vì sao chưa huỷ được đơn; rỗng = huỷ được."""
    if contract.approval_status == 'cancelled':
        return 'Đơn đã huỷ rồi.'
    if contract.approval_status != 'approved':
        return 'Chỉ huỷ được đơn đã duyệt. Đơn nháp thì xoá, đơn chờ duyệt thì kế toán từ chối.'
    if contract.active_refund:
        return f'Đơn đang có phiếu hoàn tiền {contract.active_refund.code} chưa xong. Xử lý phiếu đó trước.'
    used = sum(c.so_buoi_da_dung for c in contract.courses.filter(is_deleted=False))
    if used and get_setting('sell.cancel_unused', contract.clinic_id):
        return f'Khách đã làm {used} buổi nên không huỷ được cả đơn. Dùng Hoàn tiền cho phần còn lại.'
    for p in contract.payments.all():
        if not p.is_installment_settled:
            return 'Đơn có khoản trả góp chưa về. Huỷ phiếu trả góp đó trước (tab Dòng tiền), rồi huỷ đơn.'
    return ''


def _take_back(contract, user):
    """Khách trả lại hàng đã giao: nhập lại kho theo giá vốn lúc bán. Hàng chưa giao thì thôi giao."""
    for i in contract.items or []:
        if not isinstance(i, dict) or not i.get('product_id') or i.get('service_id'):
            continue
        if i.get('delivery_status') == 'da_giao':
            qty = int(i.get('qty') or 1)
            cost = i.get('cost_price')
            note = f'Huỷ đơn {contract.contract_no}'
            if Product.objects.filter(pk=i['product_id']).exists():
                # hàng về đúng lô đã xuất; đơn cũ chưa ghi lô thì nhập vào kho của cơ sở
                lots = stock.sold_lots(('contract', contract.id), i['product_id'], qty)
                for code, expiry, clinic, n in lots:
                    stock.put(i['product_id'], clinic, n, 'khach_tra', user, ('contract', contract.id), code, expiry, cost=cost, note=note)
                rest = qty - sum(x[3] for x in lots)
                if rest:
                    stock.put(i['product_id'], contract.clinic_id or stock.main_clinic(), rest, 'khach_tra', user, ('contract', contract.id), cost=cost, note=note)
            i['delivery_status'] = 'da_tra'
        else:
            i['delivery_status'] = 'huy'


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def cancel_order(request, pk):
    """POST /api/contracts/{id}/cancel/ {reason, goods_returned}"""
    from .views import _contract_queryset
    if not can(request.user, 'contracts.cancel'):
        _loi('Bạn không có quyền huỷ đơn.', 403)
    if not _contract_queryset(request.user).filter(pk=pk).exists():
        return Response({'detail': 'Không tìm thấy đơn.'}, status=404)
    contract = Contract.objects.select_for_update().get(pk=pk)
    block = cancel_block(contract)
    if block:
        _loi(block)
    reason = _reason(request)
    goods = delivered_goods(contract)
    if goods and request.data.get('goods_returned') is not True:
        _loi('Đơn đã giao ' + ', '.join(str(g.get('name')) for g in goods) + '. Khách trả lại hàng rồi mới huỷ được, đánh dấu ô "Khách đã trả lại hàng".')

    _take_back(contract, request.user)
    contract.approval_status = 'cancelled'
    contract.cancelled_by, contract.cancelled_at, contract.cancel_reason = request.user, timezone.now(), reason
    contract.save(update_fields=['items', 'approval_status', 'cancelled_by', 'cancelled_at', 'cancel_reason'])
    close_contract(contract, 'huy', request.user, reason)
    for a in SessionAdjustment.objects.filter(course__contract=contract, status='pending'):
        a.status, a.closed_at, a.close_note = 'withdrawn', timezone.now(), 'Đơn đã huỷ'
        a.save(update_fields=['status', 'closed_at', 'close_note'])
    held = contract.held_amount
    log(request.user, 'contract.cancel', contract, reason=reason,
        summary=f'Huỷ đơn {contract.contract_no}' + (f', còn giữ {money(held)} của khách' if held else ''))
    transaction.on_commit(lambda: notify_event(
        'contract_cancelled', f'Đơn {contract.contract_no} đã huỷ', people=[contract.created_by, contract.nguoi_ban],
        body=f'KH: {contract.customer.full_name}. Lý do: {reason}', data={'contract_id': contract.id, 'customer_id': contract.customer_id}))
    return Response({'detail': 'Đã huỷ đơn.', 'held': held})


# ---- huỷ phiếu thu ghi nhầm
def void_block(user, payment):
    if not can(user, 'payments.void'):
        return 'Bạn không có quyền huỷ phiếu thu.'
    if payment.contract.refunds.filter(status__in=('pending', 'approved', 'paid')).exists():
        return 'Đơn đã có phiếu hoàn tiền nên không huỷ phiếu thu được.'
    if payment.card_settled:
        return 'Tiền thẻ đã về ngân hàng nên không phải phiếu ghi nhầm. Trả lại khách thì dùng Hoàn tiền.'
    if any(i.status == 'da_ve' and i.provider_type == 'vay_tieu_dung' for i in payment.installments.all()):
        return 'Tiền trả góp đã về nên không phải phiếu ghi nhầm. Trả lại khách thì dùng Hoàn tiền.'
    if payment.verify_status == 'da_xac_nhan' and user.role != 'CHU_DN' and get_setting('pay.separate_verify') and is_recorder(user, payment):
        return 'Phiếu do bạn ghi và đã được xác nhận. Cần người khác huỷ.'
    return ''


def _redo_recon(payment, user):
    """Két ngày đó đã đối soát: tính lại số sổ sách để phần lệch hiện đúng."""
    from .cashbook import balance
    if not payment.cash_amount or not payment.received_at:
        return
    for r in CashReconciliation.objects.select_for_update().filter(date=payment.received_at):
        if r.clinic_id and r.clinic_id != payment.contract.clinic_id:
            continue
        before, r.so_sach = [int(r.so_sach), int(r.lech)], balance(r.date, r.clinic_id)
        r.lech = int(r.tien_dem) - r.so_sach
        r.save(update_fields=['so_sach', 'lech'])
        log(user, 'cash_recon.recalc', r, summary=f'Tính lại đối soát két ngày {r.date:%d/%m/%Y} do huỷ phiếu thu',
            changes={'so_sach': [before[0], r.so_sach], 'lech': [before[1], r.lech]})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def void_payment(request, pk):
    """POST /api/contracts/payments/{id}/void/ {reason}"""
    from .payment_api import _recompute_payment_status
    from .views import _contract_queryset
    payment = Payment.objects.select_for_update().filter(pk=pk).first()
    if not payment or not _contract_queryset(request.user).filter(pk=payment.contract_id).exists():
        return Response({'detail': 'Không tìm thấy phiếu thu hoặc phiếu đã huỷ.'}, status=404)
    block = void_block(request.user, payment)
    if block:
        _loi(block, 403 if 'quyền' in block else 400)
    reason = _reason(request)
    if payment.cash_amount:
        check_open(payment.contract.clinic_id, payment.received_at)
    payment.void_at, payment.void_by, payment.void_reason = timezone.now(), request.user, reason
    payment.save(update_fields=['void_at', 'void_by', 'void_reason'])
    contract = payment.contract
    _recompute_payment_status(contract)
    _redo_recon(payment, request.user)
    log(request.user, 'payment.void', payment, reason=reason, clinic_id=contract.clinic_id,
        summary=f'Huỷ phiếu thu {money(payment.total)} của đơn {contract.contract_no}')
    transaction.on_commit(lambda: notify_event(
        'payment_voided', f'Phiếu thu {money(payment.total)} của đơn {contract.contract_no} đã huỷ', people=[payment.received_by],
        body=f'Lý do: {reason}', data={'contract_id': contract.id, 'customer_id': contract.customer_id}))
    return Response({'detail': 'Đã huỷ phiếu thu.'})


# ---- điều chỉnh buổi
def _adjust_error(course, change):
    if not course.order_ok:
        return 'Gói này không còn dùng được (đơn chưa duyệt, bị từ chối hoặc đã huỷ).'
    if course.con_lai + change < 0:
        return f'Gói chỉ còn {course.con_lai} buổi, không trừ được {-change} buổi.'
    return ''


def adjustment_row(a, user):
    step = duyet.current_step(a, FLOW)
    return {
        'id': a.id, 'code': a.code, 'course': a.course_id, 'service_name': a.course.service.name, 'contract_id': a.course.contract_id,
        'contract_no': a.course.contract.contract_no, 'customer_id': a.course.customer_id, 'clinic_id': a.course.contract.clinic_id, 'customer_name': a.course.customer.full_name,
        'change': a.change, 'old_expiry': a.old_expiry, 'new_expiry': a.new_expiry, 'what': a.what, 'left': max(0, a.course.so_du), 'reason': a.reason, 'status': a.status, 'status_display': a.get_status_display(),
        'steps': duyet.steps_of(a, FLOW), 'waiting': step['label'] if step else '', 'close_note': a.close_note,
        'user_name': a.user.display_name if a.user_id else '', 'created_at': a.created_at.isoformat(),
        'can_approve': duyet.can_approve(user, a, FLOW), 'can_withdraw': a.status == 'pending' and a.user_id == user.id,
    }


def _name(a):
    return 'gia hạn gói' if a.new_expiry else 'điều chỉnh buổi'


def _finish(a, actor):
    """Đủ người duyệt: lúc này mới đổi số buổi."""
    error = _adjust_error(a.course, a.change)
    if error:
        _loi(error)
    if a.new_expiry:
        old = a.course.expires_on
        a.course.expires_on = a.new_expiry
        a.course.save(update_fields=['expires_on'])
        post_entry(a.course, 'gia_han', 0, actor=actor, doc=a.code, reason=f'{f"Từ {old:%d/%m/%Y} " if old else "Đặt hạn "}tới {a.new_expiry:%d/%m/%Y}. {a.reason}'[:255])
    else:
        post_entry(a.course, 'dieu_chinh', a.change, actor=actor, doc=a.code, reason=a.reason)
    a.status, a.closed_at = 'approved', timezone.now()


def _visible(user):
    qs = SessionAdjustment.objects.select_related('course__service', 'course__contract', 'course__customer', 'user').order_by('-id')
    from .views import _in_scope
    mine = _in_scope(TreatmentCourse.objects.all(), user, 'customer__').values('id')
    return qs.filter(Q(course__in=mine) | Q(user=user))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def adjustments(request):
    """GET ?customer= | ?to_approve=1. POST {course, change, reason} · gia hạn: {course, expires_on, reason}"""
    if request.method == 'GET':
        if request.query_params.get('to_approve'):
            rows = [a for a in SessionAdjustment.objects.filter(status='pending').select_related(
                'course__service', 'course__contract', 'course__customer', 'user') if duyet.can_approve(request.user, a, FLOW)]
        else:
            customer = request.query_params.get('customer') or ''
            rows = _visible(request.user).filter(course__customer_id=int(customer))[:200] if customer.isdigit() else []
        return Response([adjustment_row(a, request.user) for a in rows])

    if not can(request.user, 'sessions.adjust'):
        _loi('Bạn không có quyền đề nghị điều chỉnh buổi.', 403)
    return Response(adjustment_row(make_adjustment(request.user, request.data.get('course'), request.data.get('change'), _reason(request), until=request.data.get('expires_on')), request.user), status=201)


def _expiry(raw):
    try:
        day = date.fromisoformat(str(raw))
    except ValueError:
        _loi('Chọn hạn mới.')
    if not timezone.localdate() <= day <= timezone.localdate() + timedelta(days=3660):
        _loi('Hạn mới phải từ hôm nay trở đi, tối đa 10 năm.')
    return day


def make_adjustment(user, cid, change, reason, customer=None, until=None):
    """Lập yêu cầu điều chỉnh buổi, gửi duyệt. customer: gói phải đúng của khách này (đền bù khiếu nại)."""
    if not can(user, 'sessions.adjust'):
        _loi('Bạn không có quyền đề nghị điều chỉnh buổi.', 403)
    until = _expiry(until) if until else None
    if until:
        change = 0
    elif isinstance(change, bool) or not isinstance(change, int) or not change or abs(change) > 100:
        _loi('Số buổi cộng hoặc trừ phải là số nguyên khác 0, tối đa 100.')
    with transaction.atomic():
        course = TreatmentCourse.objects.select_for_update().filter(pk=cid, is_deleted=False).first() if isinstance(cid, int) else None
        if not course or (course.customer_id != customer.pk if customer else not customer_in_scope(user, course.customer, scope(user, 'customers.read'))):
            raise NotFound('Không tìm thấy gói.')
        open_ledger(course)
        if SessionAdjustment.objects.filter(course=course, status='pending').exists():
            _loi('Gói này đang có một yêu cầu chờ duyệt. Xử lý yêu cầu đó trước.')
        error = _adjust_error(course, change) or (until and (course.con_lai <= 0 and 'Gói đã hết buổi, không cần gia hạn.' or course.expires_on is None and 'Gói này không có hạn dùng.' or course.expires_on == until and 'Hạn mới trùng hạn đang ghi.'))
        if error:
            _loi(error)
        a = SessionAdjustment(course=course, change=change, old_expiry=course.expires_on if until else None, new_expiry=until, reason=reason, user=user, clinic_id=course.contract.clinic_id)
        duyet.start(a, FLOW)
        a.save()
        if not a.steps:                                  # không cần ai duyệt
            _finish(a, user)
            a.save(update_fields=['status', 'closed_at'])
        else:
            _tell(a)
        log(user, 'session.adjust', course.contract, reason=reason,
            summary=f'Đề nghị {"gia hạn" if until else "điều chỉnh"} {course.service.name}, {a.what} ({a.code})')
    return a


def _tell(a):
    step = duyet.current_step(a, FLOW)
    duyet.notify(FLOW, step['role'], a.user, a.clinic_id, 'session_adjust', f'{a.code}: {_name(a)} {a.what}, chờ bạn duyệt',
                 body=f'KH: {a.course.customer.full_name}, {a.course.service.name}. Lý do: {a.reason}',
                 data={'customer_id': a.course.customer_id, 'tab': 'goi'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def adjustment_action(request, pk, action):
    """POST /api/session-adjustments/{id}/approve|reject|withdraw/ {reason}"""
    from apps.chat.notifications import send_notification
    a = SessionAdjustment.objects.select_for_update().filter(pk=pk).first()
    if not a:
        return Response({'detail': 'Không tìm thấy yêu cầu.'}, status=404)
    if a.status != 'pending':
        _loi(f'Yêu cầu này đã xử lý: {a.get_status_display().lower()}.')
    if action == 'withdraw':
        if a.user_id != request.user.id:
            _loi('Chỉ người gửi rút lại được.', 403)
        a.status, a.closed_at = 'withdrawn', timezone.now()
    else:
        if not duyet.can_approve(request.user, a, FLOW):
            _loi('Yêu cầu này không chờ bạn duyệt.', 403)
        ok = action == 'approve'
        note = '' if ok else _reason(request)
        if duyet.sign(a, FLOW, request.user, ok, note):
            if ok:
                _finish(a, request.user)
            else:
                a.status, a.closed_at, a.close_note = 'rejected', timezone.now(), note
            text = f'{a.code}: {_name(a)} {a.what} đã được duyệt' if ok else f'{a.code}: {_name(a)} bị từ chối'
            transaction.on_commit(lambda: a.user and a.user_id != request.user.id and send_notification(
                a.user, 'session_adjust', text, body=note, data={'customer_id': a.course.customer_id, 'tab': 'goi'}), robust=True)
        else:
            _tell(a)
        log(request.user, f'session.adjust_{action}', a.course.contract, reason=note,
            summary=f'{"Duyệt" if ok else "Từ chối"} {a.code}, {a.what}, {a.course.service.name}')
    a.save()
    return Response(adjustment_row(a, request.user))
