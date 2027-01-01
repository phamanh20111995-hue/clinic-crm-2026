from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.cauhinh.period import in_period
from apps.accounts.scoping import get_active_clinic
from apps.accounts.scoping import till_ok, till_q
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import check_methods, get_setting
from apps.customers.access import get_viewable_customer
from apps.quyen.services import can, contract_q, customer_q, scope
from .cashbook import deposit_cash
from .cashday import check_open
from .money import order_debt
from .verify import SELF_VERIFY, can_verify, is_recorder
from .models import Deposit, Contract

DEPOSIT_LOG_FIELDS = ('amount', 'cash_amount', 'transfer_amount', 'method', 'reason', 'so_phieu',
                      'nguoi_nhan_id', 'received_at', 'verify_status', 'verify_note')


def _num(v):
    try:
        return int(round(float(v or 0)))
    except (TypeError, ValueError):
        return 0


def _parse_date(s):
    if not s:
        return None
    try:
        return timezone.datetime.strptime(s, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None


def _deposit_row(d, user=None):
    return {
        'id': d.id,
        'code': d.code,
        'customer_id': d.customer_id,
        'clinic_id': d.clinic_id,
        'customer_name': d.customer.full_name if d.customer_id else '',
        'customer_phone': getattr(d.customer, 'phone', '') if d.customer_id else '',
        'amount': int(d.amount),
        'cash_amount': int(d.cash_amount),
        'transfer_amount': int(d.transfer_amount),
        'method': d.method,
        'method_label': d.get_method_display(),
        'reason': d.reason,
        'status': d.status,
        'status_label': d.get_status_display(),
        'verify_status': d.verify_status,
        'verify_status_label': d.get_verify_status_display(),
        'verify_note': d.verify_note,
        'verified_by_name': d.verified_by.display_name if d.verified_by_id else '',
        'nguoi_nhan_id': d.nguoi_nhan_id,
        'nguoi_nhan_name': d.nguoi_nhan.display_name if d.nguoi_nhan_id else '',
        'so_phieu': d.so_phieu,
        'received_by_id': d.received_by_id,
        'received_by_name': d.received_by.display_name if d.received_by_id else '',
        'received_at': d.received_at.isoformat() if d.received_at else None,
        'applied_contract_id': d.applied_contract_id,
        'applied_contract_no': d.applied_contract.contract_no if d.applied_contract_id else '',
        'settled_at': d.settled_at.isoformat() if d.settled_at else None,
        'settled_by_name': d.settled_by.display_name if d.settled_by_id else '',
        'settle_method': d.settle_method,
        'settle_note': d.settle_note,
        'created_at': d.created_at.isoformat(),
        'waiting_refund': next((r.code for r in d.refunds.all() if r.status in ('pending', 'approved')), ''),
        'can_i_verify': bool(user and d.verify_status in ('cho_xac_nhan', 'lech') and can_verify(user, d, 'deposits.confirm')),
    }


def _split_amounts(data):
    """Chuan hoa (amount, cash, transfer, method) tu input. Ho tro combined TM+CK."""
    method = data.get('method', 'cash')
    if method == 'combined':
        cash = _num(data.get('cash_amount'))
        trans = _num(data.get('transfer_amount'))
        return cash + trans, cash, trans, 'combined'
    amt = _num(data.get('amount'))
    if method == 'transfer':
        return amt, 0, amt, 'transfer'
    return amt, amt, 0, 'cash'


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def deposit_list_create(request):
    """GET: danh sach coc (filter status, customer_id). POST: tao phieu coc (bat ky nhan su)."""
    if request.method == 'POST':
        if not can(request.user, 'deposits.create'):
            return Response({'detail': 'Bạn không có quyền tạo phiếu cọc. Báo Kế toán viết cọc.'}, status=403)
        d = request.data or {}
        amount, cash, trans, method = _split_amounts(d)
        if amount <= 0:
            return Response({'detail': 'So tien coc phai lon hon 0.'}, status=400)
        check_methods(_num(d.get('clinic_id')) or request.user.home_clinic_id, {'cash': cash, 'transfer': trans})
        if not d.get('customer'):
            return Response({'detail': 'Thieu khach hang.'}, status=400)
        if not get_viewable_customer(request.user, d['customer']):
            return Response({'detail': 'Khách này ngoài phạm vi của bạn.'}, status=404)
        clinic_id = _num(d.get('clinic_id')) or get_active_clinic() or request.user.home_clinic_id
        if not till_ok(request.user, clinic_id):
            return Response({'detail': 'Bạn không được gán cơ sở này.'}, status=403)
        if cash:
            check_open(clinic_id, _parse_date(d.get('received_at')) or timezone.localdate())
        dep = Deposit.objects.create(
            code=next_code('deposit', clinic_id),
            customer_id=d.get('customer'),
            clinic_id=clinic_id,
            amount=amount,
            cash_amount=cash,
            transfer_amount=trans,
            method=method,
            reason=d.get('reason', ''),
            status='giu',
            verify_status='cho_xac_nhan',
            received_by=request.user,
            received_at=_parse_date(d.get('received_at')) or timezone.localdate(),
            nguoi_nhan_id=d.get('nguoi_nhan') or request.user.id,
            so_phieu=d.get('so_phieu', ''),
        )
        return Response(_deposit_row(dep, request.user), status=201)

    sc = scope(request.user, 'deposits.read')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    qs = Deposit.objects.select_related('customer', 'received_by', 'verified_by', 'nguoi_nhan', 'applied_contract', 'settled_by').prefetch_related('refunds').filter((customer_q(request.user, sc, 'customer__') & till_q(request.user)) | Q(received_by=request.user), is_deleted=False)
    status = request.query_params.get('status')
    verify_status = request.query_params.get('verify_status')
    customer_id = request.query_params.get('customer_id')
    if status:
        qs = qs.filter(status=status)
    if verify_status:
        qs = qs.filter(verify_status=verify_status)
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    qs = in_period(qs, request.query_params, 'received_at', keep=Q(status='giu') | Q(verify_status__in=('cho_xac_nhan', 'lech')))
    return Response([_deposit_row(d, request.user) for d in qs])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def deposit_customer_contracts(request):
    """HD cua 1 khach (da duyet, con no) de tru coc vao — gom ca DV/SP khach doi sang."""
    sc = scope(request.user, 'contracts.read')
    if not sc:
        return Response({'detail': 'Bạn không có quyền xem phần tiền.'}, status=403)
    customer_id = request.query_params.get('customer_id')
    if not customer_id:
        return Response([])
    qs = Contract.objects.prefetch_related('payments', 'applied_deposits', 'refunds').filter(contract_q(request.user, sc), customer_id=customer_id, is_deleted=False, approval_status='approved')
    rows = []
    for c in qs:
        rows.append({
            'id': c.id, 'contract_no': c.contract_no,
            'final_amount': int(c.final_amount),
            'con_no': order_debt(c),
        })
    return Response(rows)


def _lock(pk, user):
    dep = Deposit.objects.select_for_update().filter(till_q(user) | Q(received_by=user), pk=pk, is_deleted=False).first()
    if not dep:
        raise NotFound({'detail': 'Không tìm thấy phiếu cọc.'})
    return dep


def _holding(dep):
    if dep.verify_status != 'da_xac_nhan':
        raise ValidationError({'detail': 'Phiếu cọc chưa được kế toán xác nhận.'})
    if dep.status != 'giu':
        raise ValidationError({'detail': f'Phiếu cọc này {dep.get_status_display().lower()} rồi.'})
    if dep.refunds.filter(status__in=('pending', 'approved')).exists():
        raise ValidationError({'detail': 'Phiếu cọc này đang có phiếu hoàn tiền chưa xong.'})


def _money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def deposit_apply(request, pk):
    """Tru coc vao 1 don da duyet cua chinh khach do. Body {contract_id}."""
    if not can(request.user, 'deposits.confirm'):
        return Response({'detail': 'Bạn không có quyền trừ cọc.'}, status=403)
    dep = _lock(pk, request.user)
    _holding(dep)
    c = Contract.objects.select_for_update().filter(pk=request.data.get('contract_id'), is_deleted=False).first()
    if not c:
        return Response({'detail': 'Không tìm thấy đơn.'}, status=404)
    if c.approval_status != 'approved':
        return Response({'detail': 'Chỉ trừ cọc vào đơn đã duyệt.'}, status=400)
    if c.customer_id != dep.customer_id:
        return Response({'detail': 'Đơn không phải của khách này.'}, status=400)
    if c.active_refund:
        return Response({'detail': f'Đơn đang có phiếu hoàn tiền {c.active_refund.code} chưa xong.'}, status=400)
    dep.status, dep.applied_contract, dep.settled_at, dep.settled_by = 'da_dung', c, timezone.localdate(), request.user
    dep.save(update_fields=['status', 'applied_contract', 'settled_at', 'settled_by'])
    log(request.user, 'deposit.apply', dep, summary=f'Trừ cọc {dep.code} {_money(dep.amount)} vào đơn {c.contract_no}')
    return Response(_deposit_row(dep, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def deposit_settle(request, pk):
    """Khach bo coc: phong kham giu tien (thu nhap khac). Body {action: 'mat', note}.
    Tra lai coc cho khach thi lap phieu hoan tien (contracts/refunds.py), khong lam o day."""
    if not can(request.user, 'deposits.confirm'):
        return Response({'detail': 'Bạn không có quyền ghi mất cọc.'}, status=403)
    if request.data.get('action') != 'mat':
        return Response({'detail': 'Trả lại cọc thì lập phiếu hoàn tiền để có người duyệt.'}, status=400)
    note = str(request.data.get('note') or '').strip()
    if not note:
        return Response({'detail': 'Vui lòng ghi lý do.'}, status=400)
    dep = _lock(pk, request.user)
    _holding(dep)
    dep.status, dep.settled_at, dep.settled_by, dep.settle_note = 'mat', timezone.localdate(), request.user, note
    dep.save(update_fields=['status', 'settled_at', 'settled_by', 'settle_note'])
    log(request.user, 'deposit.forfeit', dep, summary=f'Khách mất cọc {dep.code}, {_money(dep.amount)}', reason=note)
    return Response(_deposit_row(dep, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def deposit_delete(request, pk):
    """Xoa phieu coc ghi nham. Chua xac nhan: nguoi ghi hoac quan ly. Da xac nhan: can quyen huy phieu thu, nguoi khac nguoi ghi, co ly do."""
    dep = _lock(pk, request.user)
    user, reason = request.user, str(request.data.get('reason') or '').strip()
    if dep.status != 'giu':
        return Response({'detail': 'Phiếu cọc đã tất toán, không xoá được.'}, status=400)
    if dep.refunds.filter(status__in=('pending', 'approved')).exists():
        return Response({'detail': 'Phiếu cọc này đang có phiếu hoàn tiền chưa xong.'}, status=400)
    if dep.verify_status == 'da_xac_nhan':
        if not can(user, 'payments.void'):
            return Response({'detail': 'Phiếu cọc đã được xác nhận nên bạn không xoá được. Báo kế toán hoặc quản lý.'}, status=403)
        if user.role != 'CHU_DN' and get_setting('pay.separate_verify') and is_recorder(user, dep):
            return Response({'detail': 'Phiếu do bạn ghi và đã được xác nhận. Cần người khác xoá.'}, status=403)
        if not reason:
            return Response({'detail': 'Vui lòng ghi lý do.'}, status=400)
    elif dep.received_by_id != user.id and not can(user, 'deposits.manage'):
        return Response({'detail': 'Bạn không có quyền xoá phiếu này.'}, status=403)
    if deposit_cash(dep):
        check_open(dep.clinic_id, dep.received_at)
    dep.is_deleted = True
    dep.save(update_fields=['is_deleted'])
    log(user, 'deposit.delete', dep, summary=f'Xoá phiếu cọc {dep.code}, {_money(dep.amount)}', reason=reason)
    return Response({'ok': True})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def deposit_verify(request, pk):
    """KT xac nhan thu coc hoac bao lech (maker-checker). Body {action: xac_nhan|lech, note}."""
    if not can(request.user, 'deposits.confirm'):
        return Response({'detail': 'Bạn không có quyền xác nhận cọc.'}, status=403)
    dep = _lock(pk, request.user)
    if dep.verify_status not in ('cho_xac_nhan', 'lech'):
        return Response({'detail': 'Phiếu cọc này đã xác nhận rồi.'}, status=400)
    if not can_verify(request.user, dep, 'deposits.confirm'):
        return Response({'detail': SELF_VERIFY}, status=403)
    action, note = request.data.get('action'), str(request.data.get('note') or '').strip()
    if action not in ('xac_nhan', 'lech') or (action == 'lech' and not note):
        return Response({'detail': 'Báo lệch thì phải ghi lý do.'}, status=400)
    dep.verify_status, dep.verify_note = ('da_xac_nhan', '') if action == 'xac_nhan' else ('lech', note)
    dep.verified_by = request.user
    dep.verified_at = timezone.now()
    dep.save(update_fields=['verify_status', 'verify_note', 'verified_by', 'verified_at'])
    log(request.user, 'deposit.verify', dep, summary=f'{"Xác nhận" if action == "xac_nhan" else "Báo lệch"} phiếu cọc {dep.code}, {_money(dep.amount)}', reason=note)
    return Response(_deposit_row(dep, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def deposit_edit(request, pk):
    """Nguoi ghi sua lai phieu coc khi bi bao lech (hoac con cho xac nhan) -> ve 'cho xac nhan'.
    Gia tri cu -> moi luu vao nhat ky."""
    dep = Deposit.objects.select_for_update().filter(till_q(request.user) | Q(received_by=request.user), pk=pk, is_deleted=False).first()
    if not dep:
        return Response({'detail': 'Khong tim thay coc.'}, status=404)
    if dep.verify_status not in ('cho_xac_nhan', 'lech') or dep.status != 'giu':
        return Response({'detail': 'Chi sua duoc phieu coc dang cho xac nhan / bi lech.'}, status=400)
    is_owner = request.user.id in (dep.received_by_id, dep.nguoi_nhan_id) or can(request.user, 'deposits.confirm')
    if not is_owner:
        return Response({'detail': 'Chi nguoi ghi (hoac KT/QL) duoc sua.'}, status=403)
    d = request.data or {}
    before = snapshot(dep, DEPOSIT_LOG_FIELDS)
    old = (deposit_cash(dep), dep.received_at)
    if 'amount' in d or 'cash_amount' in d or 'transfer_amount' in d:
        amount, cash, trans, method = _split_amounts({**d, 'method': d.get('method', dep.method)})
        if amount <= 0:
            return Response({'detail': 'So tien coc phai lon hon 0.'}, status=400)
        dep.amount = amount
        dep.cash_amount = cash
        dep.transfer_amount = trans
        dep.method = method
    elif 'method' in d:
        dep.method = d.get('method')
    dep.reason = d.get('reason', dep.reason)
    dep.so_phieu = d.get('so_phieu', dep.so_phieu)
    if d.get('nguoi_nhan'):
        dep.nguoi_nhan_id = d.get('nguoi_nhan')
    if d.get('received_at'):
        dep.received_at = _parse_date(d.get('received_at')) or dep.received_at
    new = (deposit_cash(dep), dep.received_at)
    if new != old:
        check_open(dep.clinic_id, *(day for cash, day in (old, new) if cash))
    dep.verify_status = 'cho_xac_nhan'
    dep.verify_note = ''
    dep.save()
    log(request.user, 'deposit.edit', dep, summary=f'Sửa phiếu cọc {dep.code}',
        changes=diff(before, snapshot(dep, DEPOSIT_LOG_FIELDS)))
    return Response(_deposit_row(dep, request.user))
