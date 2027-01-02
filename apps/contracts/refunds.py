"""Hoàn tiền: gửi -> duyệt -> chi. Một nơi tính tiền hoàn, một nơi đổi trạng thái.

Tiền trả khách = khách đã trả − giá trị khách giữ lại − phí. Còn nợ thì phần trả lại bớt nợ trước.
Buổi xin hoàn bị khoá từ lúc gửi. Buổi, công nợ, sổ quỹ chỉ đổi khi ghi đã chi.
"""
from datetime import date as date_cls

from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.scoping import till_q
from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.period import in_period
from apps.cauhinh.services import get_setting
from apps.chat.notifications import notify_event, send_notification
from apps.duyet import services as duyet
from apps.quyen.services import can, contract_q, customer_q, scope

from .ledger import open_ledger, post_entry
from .cashday import check_open
from .models import Contract, Deposit, Refund

FLOW = 'refund'
ACTIVE = ('pending', 'approved')


def _loi(msg, code=400):
    raise ValidationError({'detail': msg}) if code == 400 else PermissionDenied(msg)


def _reason(data):
    text = ' '.join(str(data.get('reason') or '').split())
    if not text:
        _loi('Vui lòng ghi lý do.')
    return text[:255]


def money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


# ---- cách tính
def _course_of(line):
    return next((c for c in line.courses.all() if not c.is_deleted), None)


def _returned(contract, line_id, field):
    return sum(i[field] for r in contract.paid_refunds for i in r.items if i['line'] == line_id)


def _amounts(contract):
    """{line_id: tiền của dòng}. Đơn cũ có tổng đơn lệch với tổng các dòng thì chia lại theo tổng đơn."""
    lines, final = list(contract.lines.all()), int(contract.final_amount)
    total = sum(x.amount for x in lines)
    if not lines or total == final:
        return {x.id: x.amount for x in lines}
    weight = {x.id: x.amount if total else (0 if x.is_gift else x.qty) for x in lines}
    whole, out, seen, done = sum(weight.values()) or 1, {}, 0, 0
    for x in lines:                                          # chia dồn để cộng lại đúng bằng tổng đơn
        seen += weight[x.id]
        out[x.id] = round(final * seen / whole) - done
        done += out[x.id]
    return out


def _line_value(contract, line, amount, course, k, mode):
    """Giá trị của k buổi trả lại. Buổi được cộng thêm miễn phí thì trả lại không ra tiền."""
    ret = _returned(contract, line.id, 'k')
    bought = max(0, line.qty - course.so_buoi_da_dung - ret)
    k = min(k, bought)
    if not k:
        return 0
    worth = amount - _returned(contract, line.id, 'value')
    if mode == 'list':                                       # buổi giữ lại mất ưu đãi, tính giá trước giảm lúc bán
        keep = line.qty - ret - k
        return max(0, worth - round(keep * int(line.price) / line.qty))
    return worth if k == line.qty - ret else min(worth, round(amount * k / line.qty))


def left_value(course):
    """Giá trị các buổi khách còn trong gói, theo giá trong đơn."""
    line, left = course.line, course.con_lai
    return _line_value(course.contract, line, _amounts(course.contract)[line.id], course, left, 'order') if line and left else 0


def _used_value(contract, mode):
    """Đơn đã huỷ mà khách từng làm buổi: phần đã làm vẫn tính tiền."""
    total, amounts = 0, _amounts(contract)
    for line in contract.lines.all():
        c = _course_of(line)
        if c and c.so_buoi_da_dung:
            unit = int(line.price) if mode == 'list' else amounts[line.id]
            total += min(amounts[line.id], round(unit * c.so_buoi_da_dung / line.qty))
    return total


def quote(contract, wanted):
    """wanted = {line_id: k}. Trả đủ con số để hiện và để lưu. Lỗi thì ValidationError."""
    clinic, mode = contract.clinic_id, get_setting('sell.refund_price', contract.clinic_id)
    items, value = [], 0
    if contract.approval_status == 'cancelled':
        keep = _used_value(contract, mode)
    else:
        amounts = _amounts(contract)
        for line in contract.lines.prefetch_related('courses'):
            k = wanted.get(line.id, 0)
            if not k:
                continue
            course = _course_of(line)
            left = course.con_lai if course else 0
            if k < 0 or k > left:
                _loi(f'{line.name} chỉ còn {left} buổi trả lại được.')
            v = _line_value(contract, line, amounts[line.id], course, k, mode)
            items.append({'course': course.id, 'line': line.id, 'name': line.name, 'k': k, 'value': v})
            value += v
        if {i['line'] for i in items} != {x for x, k in wanted.items() if k}:
            _loi('Có dòng không thuộc đơn này.')
        keep = contract.net_amount - value
    have = contract.held_amount
    back = max(0, have - keep)
    fee = round(back * get_setting('sell.refund_fee', clinic) / 100)
    return {'items': items, 'value': value, 'have': have, 'keep': keep, 'back': back, 'fee': fee,
            'amount': back - fee, 'debt': max(0, keep - have), 'mode': mode, 'fee_pct': get_setting('sell.refund_fee', clinic)}


def refund_block(contract):
    """Vì sao chưa lập phiếu hoàn được; rỗng = lập được."""
    if contract.approval_status not in ('approved', 'cancelled'):
        return 'Đơn chưa duyệt nên chưa có gì để hoàn.'
    if contract.active_refund:
        return f'Đơn đang có phiếu hoàn {contract.active_refund.code} chưa xong.'
    if any(p.verify_status != 'da_xac_nhan' for p in contract.payments.all()):
        return 'Đơn có lần thu chưa được kế toán xác nhận. Xác nhận hoặc huỷ phiếu thu đó trước.'
    if any(not p.is_installment_settled for p in contract.payments.all()):
        return 'Đơn có khoản trả góp chưa về. Chờ tiền về hoặc huỷ phiếu trả góp đó trước.'
    if contract.approval_status == 'cancelled':
        return '' if contract.held_amount > 0 else 'Không còn giữ tiền của khách.'
    if contract.held_amount > contract.net_amount:
        return ''
    return '' if any(c.con_lai > 0 for c in contract.courses.filter(is_deleted=False)) else 'Không còn buổi nào để trả lại.'


def _wanted(raw):
    if raw in (None, ''):
        return {}
    if not isinstance(raw, dict):
        _loi('Danh sách buổi trả lại không hợp lệ.')
    out = {}
    for key, k in raw.items():
        if not str(key).isdigit() or isinstance(k, bool) or not isinstance(k, int):
            _loi('Số buổi trả lại phải là số nguyên.')
        out[int(key)] = k
    return out


# ---- đọc
def refund_row(r, user):
    step = duyet.current_step(r, FLOW)
    return {
        'id': r.id, 'code': r.code, 'kind': 'deposit' if r.deposit_id else 'order', 'contract_id': r.contract_id,
        'contract_no': r.contract.contract_no if r.contract_id else (r.deposit.code if r.deposit_id else ''),
        'customer_id': r.customer_id, 'clinic_id': r.clinic_id, 'customer_name': r.customer.full_name, 'items': r.items, 'value': int(r.value), 'calc': r.calc,
        'fee': int(r.fee), 'amount': int(r.amount), 'method': r.method, 'method_display': r.get_method_display(), 'payee': r.payee,
        'reason': r.reason, 'status': r.status, 'status_display': r.get_status_display(), 'steps': duyet.steps_of(r, FLOW),
        'waiting': step['label'] if step else '', 'close_note': r.close_note, 'user_name': r.user.display_name if r.user_id else '',
        'paid_by_name': r.paid_by.display_name if r.paid_by_id else '', 'paid_at': r.paid_at.isoformat() if r.paid_at else None,
        'created_at': r.created_at.isoformat(), 'can_approve': duyet.can_approve(user, r, FLOW),
        'can_withdraw': r.status in ACTIVE and r.user_id == user.id, 'can_pay': r.status == 'approved' and not pay_block(user, r),
        'pay_block': pay_block(user, r) if r.status == 'approved' and can(user, 'refunds.pay') else '',
        'can_lower': bool(get_setting('sell.refund_adjust')) and int(r.amount) > 0,
    }


def pay_block(user, r):
    if not can(user, 'refunds.pay'):
        return 'Bạn không có quyền ghi đã chi.'
    if get_setting('sell.refund_separate') and (r.user_id == user.id or duyet.signed_by(user, r)):
        return 'Bạn đã gửi hoặc duyệt phiếu này nên người khác phải chi.'
    return ''


def _visible(user):
    sc = scope(user, 'contracts.read')
    mine = Q(user=user)
    if sc:
        mine |= contract_q(user, sc, 'contract__') & Q(contract__isnull=False)
        mine |= customer_q(user, sc, 'customer__') & Q(deposit__isnull=False)
    return Refund.objects.filter(mine).select_related('contract', 'deposit', 'customer', 'user', 'paid_by')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def refund_quote(request, pk):
    """POST /api/contracts/{id}/refund-quote/ {lines: {line_id: k}} -> con số, chưa lưu gì."""
    contract = _my_contract(request.user, pk)
    block = refund_block(contract)
    if block:
        _loi(block)
    return Response(quote(contract, _wanted(request.data.get('lines'))))


def _my_contract(user, pk, lock=False):
    from .views import _contract_queryset
    if not can(user, 'refunds.create'):
        _loi('Bạn không có quyền lập phiếu hoàn tiền.', 403)
    if not str(pk).isdigit() or not _contract_queryset(user).filter(pk=pk).exists():
        _loi('Không tìm thấy đơn.')
    qs = Contract.objects.select_for_update() if lock else Contract.objects
    return qs.get(pk=pk)


# ---- ghi
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def refund_list(request):
    """GET ?status= &customer= &to_approve=1. POST {contract, lines, method, payee, reason} hoặc {deposit, method, payee, reason}"""
    if request.method == 'GET':
        p = request.query_params
        if p.get('to_approve'):
            qs = Refund.objects.filter(status='pending').select_related('contract', 'deposit', 'customer', 'user', 'paid_by')
            return Response([refund_row(r, request.user) for r in qs if duyet.can_approve(request.user, r, FLOW)])
        qs = _visible(request.user)
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('customer'):
            qs = qs.filter(customer_id=int(p['customer'])) if p['customer'].isdigit() else qs.none()
        qs = qs.annotate(day=Coalesce('paid_at', TruncDate('created_at')))        # đã chi thì tính theo ngày chi
        qs = in_period(qs, p, 'day', keep=Q(status__in=ACTIVE))
        return Response([refund_row(r, request.user) for r in qs])

    data = request.data
    reason = _reason(data)
    method = data.get('method')
    if method not in dict(Refund.METHOD_CHOICES):
        _loi('Chọn trả khách bằng tiền mặt hay chuyển khoản.')
    with transaction.atomic():
        if data.get('deposit'):
            r = _new_deposit_refund(request.user, data['deposit'])
        else:
            contract = _my_contract(request.user, data.get('contract'), lock=True)
            block = refund_block(contract)
            if block:
                _loi(block)
            q = quote(contract, _wanted(data.get('lines')))
            if q['amount'] <= 0 and q['value'] <= 0:
                _loi('Chưa có gì để hoàn: chọn số buổi khách trả lại.')
            r = Refund(contract=contract, customer=contract.customer, clinic_id=contract.clinic_id, items=q['items'], value=q['value'],
                       fee=q['fee'], amount=q['amount'], calc={k: q[k] for k in ('have', 'keep', 'back', 'debt', 'mode', 'fee_pct')})
        r.method, r.reason, r.user = method, reason, request.user
        r.payee = str(data.get('payee') or '').strip()[:200]
        r.code = next_code('refund', r.clinic_id)
        r.steps = [{**s, 'status': 'cho'} for s in duyet.build_chain(FLOW, request.user.role, int(r.amount))]
        if not r.steps:
            r.status = 'approved'
        r.save()
        log(request.user, 'refund.create', r, reason=reason, summary=f'Lập phiếu hoàn {r.code}, {money(r.amount)}')
        _tell(r)
    return Response(refund_row(r, request.user), status=201)


def _new_deposit_refund(user, pk):
    if not can(user, 'refunds.create'):
        _loi('Bạn không có quyền lập phiếu hoàn tiền.', 403)
    sc = scope(user, 'deposits.read')
    dep = Deposit.objects.select_for_update().filter(customer_q(user, sc, 'customer__') | Q(received_by=user), pk=pk, is_deleted=False).first() \
        if str(pk).isdigit() else None
    if not dep:
        _loi('Không tìm thấy phiếu cọc.')
    if dep.verify_status != 'da_xac_nhan':
        _loi('Phiếu cọc chưa được kế toán xác nhận. Ghi nhầm thì xoá phiếu, không cần hoàn.')
    if dep.status != 'giu':
        _loi(f'Phiếu cọc này {dep.get_status_display().lower()} rồi.')
    if dep.refunds.filter(status__in=ACTIVE).exists():
        _loi('Phiếu cọc này đang có phiếu hoàn chưa xong.')
    return Refund(deposit=dep, customer=dep.customer, clinic_id=dep.clinic_id, amount=dep.amount, calc={'have': int(dep.amount)})


def _tell(r):
    step = duyet.current_step(r, FLOW)
    what = f'{r.code}: hoàn {money(r.amount)} cho {r.customer.full_name}'
    data = {'customer_id': r.customer_id, 'refund_id': r.id, 'work': True}
    if step:
        duyet.notify(FLOW, step['role'], r.user, r.clinic_id, 'refund', f'{what}, chờ bạn duyệt', body=f'Lý do: {r.reason}', data=data)
    elif r.status == 'approved':
        transaction.on_commit(lambda: notify_event('refund_ready', f'{what}, đã duyệt, chờ chi', body=f'Lý do: {r.reason}', people=[r.user], data=data), robust=True)


def _approve(r, user, data):
    if not duyet.can_approve(user, r, FLOW):
        _loi('Phiếu này không chờ bạn duyệt.', 403)
    note, amount = '', data.get('amount')
    if amount is not None and amount != int(r.amount):
        if not get_setting('sell.refund_adjust'):
            _loi('Cài đặt không cho người duyệt đổi số tiền.')
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount < int(r.amount):
            _loi('Chỉ được giảm số tiền hoàn.')
        note = f'{user.display_name} giảm từ {money(r.amount)}: {_reason(data)}'
        r.fee, r.amount = int(r.fee) + int(r.amount) - amount, amount
        r.close_note = note[:255]
    if duyet.sign(r, FLOW, user, True, note):
        r.status = 'approved'
    log(user, 'refund.approve', r, summary=f'Duyệt phiếu hoàn {r.code}, {money(r.amount)}', reason=note)


def _pay(r, user, data):
    if r.status != 'approved':
        _loi('Phiếu chưa duyệt xong.')
    block = pay_block(user, r)
    if block:
        _loi(block, 403)
    method = data.get('method') or r.method
    if method not in dict(Refund.METHOD_CHOICES):
        _loi('Hình thức chi không hợp lệ.')
    try:
        day = date_cls.fromisoformat(data['paid_at']) if data.get('paid_at') else timezone.localdate()
    except (TypeError, ValueError):
        _loi('Ngày chi không hợp lệ.')
    if day > timezone.localdate():
        _loi('Ngày chi không được sau hôm nay.')
    if method == 'cash' and int(r.amount):
        check_open(r.clinic_id, day)
    if r.deposit_id:
        dep = Deposit.objects.select_for_update().get(pk=r.deposit_id)
        if dep.status != 'giu':
            _loi('Phiếu cọc không còn đang giữ.')
        dep.status, dep.settled_at, dep.settled_by, dep.settle_method = 'hoan', day, user, method
        dep.settle_note = f'{r.code}: {r.reason}'
        dep.save(update_fields=['status', 'settled_at', 'settled_by', 'settle_method', 'settle_note'])
    else:
        contract = Contract.objects.select_for_update().get(pk=r.contract_id)
        if contract.held_amount < int(r.amount) + int(r.fee):
            _loi('Số tiền đang giữ của khách đã thay đổi. Từ chối phiếu này rồi lập phiếu mới.')
        for i in r.items:
            course = contract.courses.get(pk=i['course'])
            open_ledger(course)
            if course.so_du < i['k']:
                _loi(f'{i["name"]} không còn đủ {i["k"]} buổi để thu hồi.')
            post_entry(course, 'thu_hoi', -i['k'], actor=user, doc=r.code, reason=r.reason)
    r.status, r.method, r.paid_by, r.paid_at, r.closed_at = 'paid', method, user, day, timezone.now()
    r.save()
    if r.contract_id:
        from .payment_api import _recompute_payment_status
        _recompute_payment_status(Contract.objects.get(pk=r.contract_id))
    log(user, 'refund.pay', r, summary=f'Đã chi phiếu hoàn {r.code}, {money(r.amount)}')
    transaction.on_commit(lambda: notify_event('refund_paid', f'{r.code}: đã hoàn {money(r.amount)} cho {r.customer.full_name}', people=[r.user],
                                               data={'customer_id': r.customer_id, 'refund_id': r.id}), robust=True)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def refund_action(request, pk, action):
    """POST /api/contracts/refunds/{id}/approve|reject|withdraw|pay/"""
    user = request.user
    r = Refund.objects.select_for_update().filter(till_q(user) | Q(user=user), pk=pk).first()
    if not r:
        return Response({'detail': 'Không tìm thấy phiếu.'}, status=404)
    if action not in ('approve', 'reject', 'withdraw', 'pay'):
        return Response({'detail': 'Thao tác không hợp lệ.'}, status=404)
    if r.status not in ACTIVE:
        _loi(f'Phiếu này đã xử lý: {r.get_status_display().lower()}.')
    if action == 'approve':
        if r.status != 'pending':
            _loi('Phiếu đã duyệt xong, chờ chi.')
        _approve(r, user, request.data)
        _tell(r)
    elif action == 'pay':
        _pay(r, user, request.data)
    elif action == 'withdraw':
        if r.user_id != user.id:
            _loi('Chỉ người gửi rút lại được.', 403)
        r.status, r.closed_at = 'withdrawn', timezone.now()
        log(user, 'refund.withdraw', r, summary=f'Rút phiếu hoàn {r.code}')
    else:
        # đang chờ duyệt: người duyệt từ chối. Đã duyệt mà chưa chi: người chi trả lại phiếu.
        if not (duyet.can_approve(user, r, FLOW) if r.status == 'pending' else can(user, 'refunds.pay')):
            _loi('Phiếu này không chờ bạn xử lý.', 403)
        note = _reason(request.data)
        if r.status == 'pending':
            duyet.sign(r, FLOW, user, False, note)
        r.status, r.close_note, r.closed_at = 'rejected', note, timezone.now()
        log(user, 'refund.reject', r, summary=f'Từ chối phiếu hoàn {r.code}', reason=note)
        if r.user_id and r.user_id != user.id:
            transaction.on_commit(lambda: send_notification(r.user, 'refund', f'{r.code}: phiếu hoàn tiền bị từ chối', body=note,
                                                            data={'customer_id': r.customer_id, 'refund_id': r.id}), robust=True)
    r.save()
    return Response(refund_row(r, user))
