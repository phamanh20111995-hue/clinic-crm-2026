from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser

import calendar
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import check_catalog_code
from apps.duyet.services import build_chain, can_act, notify
from apps.quyen.services import can
from .models import (
    ExpenseRequest, ExpenseApproval, ExpensePayout, Payment,
    CashReconciliation, CashDeposit, Deposit,
)



def _category(code, current=None):
    try:
        return check_catalog_code('expense', code, current)
    except ValidationError:
        raise ValidationError({'detail': 'Loại chi này không có trong danh mục hoặc đã ngưng dùng.'})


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


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def expense_upload(request):
    """Upload 1 file ho so (bao gia / hop dong / chung tu) -> tra ve {url, name} de nhet vao chung_tu."""
    import os
    from django.core.files.storage import default_storage
    f = request.FILES.get('file')
    if not f:
        return Response({'detail': 'Thiếu file.'}, status=400)
    base, ext = os.path.splitext(f.name)
    safe = ''.join(c for c in base if c.isalnum() or c in ('-', '_'))[:40] or 'file'
    name = f'expense_docs/{timezone.now().strftime("%Y%m%d%H%M%S")}_{safe}{ext.lower()}'
    path = default_storage.save(name, f)
    return Response({'url': default_storage.url(path), 'name': f.name})


def _notify_step(e):
    """Bao cho nguoi duyet buoc hien tai (neu con)."""
    cur = e.current_step
    if cur:
        notify('expense', cur.role, e.requested_by, e.clinic_id, 'general', f'Đề xuất chi {e.code} chờ bạn duyệt',
               e.title, {'kind': 'expense', 'expense_id': e.id})


def _chain(requester, amount):
    """[{step_order, role, label}] theo Cai dat > Luong duyet."""
    return [{'step_order': i, **s}
            for i, s in enumerate(build_chain('expense', requester.role if requester else 'CHU_DN', amount), 1)]


def _notify_user(user, title, body='', data=None):
    from apps.chat.notifications import send_notification
    if user:
        send_notification(user, 'general', title, body=body, data=data or {'kind': 'expense'})


def _add_months(d, months):
    """Cong them 'months' thang, giu ngay (bu neu thang ngan)."""
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return d.replace(year=y, month=m, day=day)


def generate_expense_payouts(e):
    """Sinh lich tra gop cho de xuat mua tra gop: chia deu, ky cuoi bu le, moi ky cach 1 thang tu ky_dau."""
    if not e.is_installment:
        return
    n = e.so_ky or 0
    if n <= 0 or e.payouts.exists():
        return
    total = int(e.amount)
    base = total // n
    start = e.ky_dau or timezone.localdate()
    objs = [
        ExpensePayout(
            request=e, ky_no=i,
            due_date=_add_months(start, i - 1),
            amount=(base if i < n else total - base * (n - 1)),
            method='transfer',
        )
        for i in range(1, n + 1)
    ]
    ExpensePayout.objects.bulk_create(objs)


def _can_act(user, e, step):
    return bool(step) and can_act(user, 'expense', step.role, e.requested_by, e.clinic_id)


def _why_not(user, e, step):
    if step and user.id == e.requested_by_id:
        return 'Không tự duyệt đề xuất của mình được.'
    return f'Bước này do {step.label} duyệt.' if step else 'Đề xuất không còn bước nào chờ duyệt.'


def _approval_rows(e):
    return [{
        'step_order': a.step_order,
        'role': a.role,
        'label': a.label,
        'status': a.status,
        'status_label': a.get_status_display(),
        'approver_name': a.approver.display_name if a.approver_id else '',
        'acted_at': a.acted_at.isoformat() if a.acted_at else None,
        'note': a.note,
    } for a in e.approvals.all()]


def _expense_row(e, user=None):
    cur = e.current_step
    return {
        'id': e.id,
        'code': e.code,
        'clinic_id': e.clinic_id,
        'clinic_name': e.clinic.name if e.clinic_id else '(Chung)',
        'category': e.category,
        'category_label': e.get_category_display(),
        'title': e.title,
        'reason': e.reason,
        'amount': int(e.amount),
        'payment_method': e.payment_method,
        'payment_method_label': e.get_payment_method_display(),
        'co_hoa_don_vat': e.co_hoa_don_vat,
        'payee_name': e.payee_name,
        'payee_phone': e.payee_phone,
        'payee_account': e.payee_account,
        'payee_bank': e.payee_bank,
        'payee_qr': e.payee_qr,
        'due_date': e.due_date.isoformat() if e.due_date else None,
        'is_urgent': e.is_urgent,
        'chung_tu': e.chung_tu or [],
        'chung_tu_note': e.chung_tu_note,
        'status': e.status,
        'status_label': e.get_status_display(),
        'requested_by_name': e.requested_by.display_name if e.requested_by_id else '',
        'requested_by_role': e.requested_by.role if e.requested_by_id else '',
        'requested_by_role_display': e.requested_by.get_role_display() if e.requested_by_id else '',
        'advance_for': e.advance_for_id,
        'advance_for_name': (e.advance_for.display_name if e.advance_for_id else ''),
        'created_at': e.created_at.isoformat(),
        'paid_at': e.paid_at.isoformat() if e.paid_at else None,
        'paid_method': e.paid_method,
        'paid_by_name': e.paid_by.display_name if e.paid_by_id else '',
        'paid_note': e.paid_note,
        'reject_reason': e.reject_reason,
        'approvals': _approval_rows(e),
        'current_step': ({'step_order': cur.step_order, 'role': cur.role, 'label': cur.label} if cur else None),
        'can_i_approve': bool(user and e.status == 'cho_duyet' and _can_act(user, e, cur)),
        # Tra gop
        'is_installment': e.is_installment,
        'so_ky': e.so_ky,
        'ky_dau': e.ky_dau.isoformat() if hasattr(e.ky_dau, 'isoformat') else (e.ky_dau or None),
        'paid_amount': e.paid_amount,
        'remaining': e.remaining,
        'payouts': [{
            'id': p.id, 'ky_no': p.ky_no,
            'due_date': p.due_date.isoformat() if p.due_date else None,
            'amount': int(p.amount), 'method': p.method, 'status': p.status,
            'paid_at': p.paid_at.isoformat() if p.paid_at else None,
            'paid_by_name': p.paid_by.display_name if p.paid_by_id else '',
        } for p in e.payouts.all()],
    }


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def expense_list_create(request):
    """GET: danh sach de xuat chi. Query: status, category, clinic_id, scope=mine|to_approve|all.
    POST: tao de xuat chi moi -> tu sinh chuoi duyet theo loai + so tien."""
    if request.method == 'POST':
        d = request.data or {}
        amount = _num(d.get('amount'))
        if amount <= 0:
            return Response({'detail': 'So tien phai lon hon 0.'}, status=400)
        title = (d.get('title') or '').strip()
        if not title:
            return Response({'detail': 'Thieu noi dung chi.'}, status=400)
        category = _category(d.get('category') or 'khac')
        chain = _chain(request.user, amount)
        with transaction.atomic():
            e = ExpenseRequest.objects.create(
                code=next_code('expense', _num(d.get('clinic_id')) or None),
                clinic_id=d.get('clinic_id') or None,
                category=category,
                title=title,
                reason=d.get('reason', ''),
                amount=amount,
                payment_method=d.get('payment_method', 'cash'),
                co_hoa_don_vat=bool(d.get('co_hoa_don_vat', False)),
                payee_name=d.get('payee_name', ''),
                payee_phone=d.get('payee_phone', ''),
                payee_account=d.get('payee_account', ''),
                payee_bank=d.get('payee_bank', ''),
                payee_qr=d.get('payee_qr', ''),
                due_date=_parse_date(d.get('due_date')),
                is_urgent=bool(d.get('is_urgent', False)),
                so_ky=int(d.get('so_ky') or 0),
                ky_dau=_parse_date(d.get('ky_dau')),
                chung_tu=d.get('chung_tu') or [],
                chung_tu_note=d.get('chung_tu_note', ''),
                status='cho_duyet' if chain else 'da_duyet',
                requested_by=request.user,
                advance_for_id=(d.get('advance_for') or None) if category == 'luong_ung' else None,
            )
            for step in chain:
                ExpenseApproval.objects.create(request=e, **step)
            if not chain:  # tu duyet -> sinh lich tra gop ngay
                generate_expense_payouts(e)
        if chain:
            _notify_step(e)  # bao nguoi duyet buoc 1
        return Response(_expense_row(e, request.user), status=201)

    # GET
    qs = ExpenseRequest.objects.select_related('clinic', 'requested_by', 'paid_by', 'advance_for').prefetch_related('approvals__approver', 'payouts__paid_by').filter(is_deleted=False)
    status = request.query_params.get('status')
    category = request.query_params.get('category')
    clinic_id = request.query_params.get('clinic_id')
    scope = request.query_params.get('scope')
    if status:
        qs = qs.filter(status=status)
    if category:
        qs = qs.filter(category=category)
    if clinic_id:
        qs = qs.filter(clinic_id=clinic_id)
    if scope == 'mine':
        qs = qs.filter(requested_by=request.user)
    if not can(request.user, 'expense.read_all'):      # cua minh, hoac minh la nguoi ky
        qs = qs.filter(Q(requested_by=request.user) | Q(approvals__role=request.user.role)).distinct()
    rows = [_expense_row(e, request.user) for e in qs[:500]]
    if scope == 'to_approve':
        rows = [r for r in rows if r['can_i_approve']]
    return Response(rows)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def expense_approve(request, pk):
    """Ky duyet buoc hien tai. Body tuy chon {note}. Ky tuan tu theo step_order."""
    e = ExpenseRequest.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay de xuat chi.'}, status=404)
    if e.status != 'cho_duyet':
        return Response({'detail': 'De xuat khong o trang thai cho duyet.'}, status=400)
    step = e.current_step
    if not _can_act(request.user, e, step):
        return Response({'detail': _why_not(request.user, e, step)}, status=403)
    with transaction.atomic():
        step.status = 'duyet'
        step.approver = request.user
        step.acted_at = timezone.now()
        step.note = request.data.get('note', '')
        step.save(update_fields=['status', 'approver', 'acted_at', 'note'])
        if e.is_fully_approved:
            e.status = 'da_duyet'
            e.save(update_fields=['status'])
            generate_expense_payouts(e)  # tra gop: sinh lich khi duyet xong
    e.refresh_from_db()
    if e.status == 'da_duyet':
        _notify_user(e.requested_by, f'Đề xuất chi {e.code} đã duyệt xong — chờ chi', body=e.title,
                     data={'kind': 'expense', 'expense_id': e.id})
        from apps.chat.notifications import send_notification_to_role
        send_notification_to_role('KE_TOAN', 'general', f'Đề xuất chi {e.code} đã duyệt — chờ ghi chi',
                                  body=e.title, data={'kind': 'expense', 'expense_id': e.id})
    else:
        _notify_step(e)  # bao nguoi duyet buoc tiep theo
    return Response(_expense_row(e, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def expense_reject(request, pk):
    """Tu choi de xuat chi tai buoc hien tai. Body {reason}."""
    e = ExpenseRequest.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay de xuat chi.'}, status=404)
    if e.status != 'cho_duyet':
        return Response({'detail': 'De xuat khong o trang thai cho duyet.'}, status=400)
    step = e.current_step
    if not _can_act(request.user, e, step):
        return Response({'detail': _why_not(request.user, e, step)}, status=403)
    reason = (request.data.get('reason') or '').strip()
    with transaction.atomic():
        step.status = 'tu_choi'
        step.approver = request.user
        step.acted_at = timezone.now()
        step.note = reason
        step.save(update_fields=['status', 'approver', 'acted_at', 'note'])
        e.status = 'tu_choi'
        e.reject_reason = reason
        e.rejected_by = request.user
        e.save(update_fields=['status', 'reject_reason', 'rejected_by'])
    e.refresh_from_db()
    _notify_user(e.requested_by, f'Đề xuất chi {e.code} bị từ chối', body=f'Lý do: {reason}',
                 data={'kind': 'expense', 'expense_id': e.id})
    return Response(_expense_row(e, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def expense_pay(request, pk):
    """Ghi 'da chi' sau khi duyet xong (feed so quy chi). Body {paid_method, paid_at, note}."""
    if not can(request.user, 'expense.pay'):
        return Response({'detail': 'Khong co quyen ghi chi.'}, status=403)
    e = ExpenseRequest.objects.filter(pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay de xuat chi.'}, status=404)
    if e.is_installment:
        return Response({'detail': 'Mua tra gop: ghi chi tung ky o lich tra gop.'}, status=400)
    if e.status != 'da_duyet':
        return Response({'detail': 'Chi duoc ghi chi khi de xuat da duyet xong.'}, status=400)
    paid_at = request.data.get('paid_at') or timezone.localdate().isoformat()
    try:
        d = timezone.datetime.strptime(paid_at, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        d = timezone.localdate()
    e.status = 'da_chi'
    e.paid_by = request.user
    e.paid_at = d
    e.paid_method = request.data.get('paid_method') or e.payment_method
    e.paid_note = request.data.get('note', '')
    # Chung tu chi (uy nhiem chi / bien nhan) bo sung luc Ghi chi
    new_ct = request.data.get('chung_tu')
    if new_ct:
        e.chung_tu = (e.chung_tu or []) + (new_ct if isinstance(new_ct, list) else [new_ct])
    e.save(update_fields=['status', 'paid_by', 'paid_at', 'paid_method', 'paid_note', 'chung_tu'])
    _notify_user(e.requested_by, f'Đề xuất chi {e.code} đã được chi', body=e.title,
                 data={'kind': 'expense', 'expense_id': e.id})
    return Response(_expense_row(e, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def expense_edit(request, pk):
    """Nguoi tao sua lai de xuat (khi cho_duyet hoac bi tu_choi) -> dung lai chuoi duyet."""
    e = ExpenseRequest.objects.filter(pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay de xuat chi.'}, status=404)
    if e.status not in ('cho_duyet', 'tu_choi'):
        return Response({'detail': 'Chi sua duoc khi cho duyet hoac bi tu choi.'}, status=400)
    is_owner = (e.requested_by_id == request.user.id) or can(request.user, 'expense.manage')
    if not is_owner:
        return Response({'detail': 'Chi nguoi tao (hoac quan ly) duoc sua.'}, status=403)
    d = request.data or {}
    amount = _num(d.get('amount')) or int(e.amount)
    category = _category(d.get('category') or e.category, e.category)
    chain = _chain(e.requested_by, amount)
    with transaction.atomic():
        e.title = (d.get('title') or e.title).strip()
        e.reason = d.get('reason', e.reason)
        e.amount = amount
        e.category = category
        e.payment_method = d.get('payment_method', e.payment_method)
        e.co_hoa_don_vat = bool(d.get('co_hoa_don_vat', e.co_hoa_don_vat))
        if category == 'luong_ung':
            if 'advance_for' in d:
                e.advance_for_id = d.get('advance_for') or None
        else:
            e.advance_for_id = None
        e.payee_name = d.get('payee_name', e.payee_name)
        e.payee_phone = d.get('payee_phone', e.payee_phone)
        e.payee_account = d.get('payee_account', e.payee_account)
        e.payee_bank = d.get('payee_bank', e.payee_bank)
        e.payee_qr = d.get('payee_qr', e.payee_qr)
        e.due_date = _parse_date(d.get('due_date')) or e.due_date
        e.is_urgent = bool(d.get('is_urgent', e.is_urgent))
        e.so_ky = int(d.get('so_ky') or e.so_ky or 0)
        e.ky_dau = _parse_date(d.get('ky_dau')) or e.ky_dau
        e.chung_tu = d.get('chung_tu', e.chung_tu)
        e.chung_tu_note = d.get('chung_tu_note', e.chung_tu_note)
        e.status = 'cho_duyet' if chain else 'da_duyet'
        e.reject_reason = ''
        e.rejected_by = None
        e.save()
        # Dung lai chuoi duyet moi theo loai + so tien (bo buoc nguoi de xuat phai ky)
        e.approvals.all().delete()
        for step in chain:
            ExpenseApproval.objects.create(request=e, **step)
        # Dung lai lich tra gop (chi khi chua chi ky nao)
        if not e.payouts.filter(status='da_chi').exists():
            e.payouts.all().delete()
            if not chain:
                generate_expense_payouts(e)
    e.refresh_from_db()
    if e.status == 'cho_duyet':
        _notify_step(e)  # sua & gui lai -> bao nguoi duyet buoc 1
    return Response(_expense_row(e, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def expense_delete(request, pk):
    """Xoa mem de xuat chi (nguoi tao khi chua chi, hoac quan ly)."""
    e = ExpenseRequest.objects.filter(pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay.'}, status=404)
    is_owner = (e.requested_by_id == request.user.id) or can(request.user, 'expense.manage')
    if not is_owner:
        return Response({'detail': 'Khong co quyen xoa.'}, status=403)
    if e.status == 'da_chi':
        return Response({'detail': 'Da chi roi, khong xoa duoc.'}, status=400)
    e.is_deleted = True
    e.save(update_fields=['is_deleted'])
    return Response({'ok': True})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def expense_payout_pay(request, pk):
    """Ghi chi 1 KY tra gop. Body {method, paid_at, note}. Het ky -> de xuat chuyen 'da_chi'."""
    if not can(request.user, 'expense.pay'):
        return Response({'detail': 'Khong co quyen ghi chi.'}, status=403)
    po = ExpensePayout.objects.select_related('request').filter(pk=pk).first()
    if not po:
        return Response({'detail': 'Khong tim thay ky tra gop.'}, status=404)
    e = po.request
    if e.status not in ('da_duyet', 'da_chi'):
        return Response({'detail': 'De xuat chua duyet xong.'}, status=400)
    if po.status == 'da_chi':
        return Response({'detail': 'Ky nay da chi roi.'}, status=400)
    paid_at = request.data.get('paid_at') or timezone.localdate().isoformat()
    try:
        po.paid_at = timezone.datetime.strptime(paid_at, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        po.paid_at = timezone.localdate()
    po.status = 'da_chi'
    po.paid_by = request.user
    po.method = request.data.get('method') or po.method
    po.note = request.data.get('note', '')
    po.save()
    if not e.payouts.filter(status='cho_chi').exists():
        e.status = 'da_chi'
        e.save(update_fields=['status'])
    e.refresh_from_db()
    return Response(_expense_row(e, request.user))


def _cash_net(clinic_id, after=None, before=None):
    """Thu TM - chi TM - nop quy, cho cac ngay THUC SU trong (after, before). after/before la date-string YYYY-MM-DD hoac None."""
    pays = Payment.objects.filter(cash_amount__gt=0, received_at__isnull=False)
    exps = ExpenseRequest.objects.filter(status='da_chi', paid_method='cash', paid_at__isnull=False, is_deleted=False).exclude(payment_method='installment')
    pos = ExpensePayout.objects.filter(status='da_chi', method='cash', paid_at__isnull=False, request__is_deleted=False)
    nops = CashDeposit.objects.all()
    cocs = Deposit.objects.filter(method='cash', received_at__isnull=False, is_deleted=False)        # coc nhan (vao)
    hoans = Deposit.objects.filter(status='hoan', settle_method='cash', settled_at__isnull=False, is_deleted=False)  # hoan coc (ra)
    if after:
        pays = pays.filter(received_at__gt=after); exps = exps.filter(paid_at__gt=after); pos = pos.filter(paid_at__gt=after); nops = nops.filter(date__gt=after); cocs = cocs.filter(received_at__gt=after); hoans = hoans.filter(settled_at__gt=after)
    if before:
        pays = pays.filter(received_at__lt=before); exps = exps.filter(paid_at__lt=before); pos = pos.filter(paid_at__lt=before); nops = nops.filter(date__lt=before); cocs = cocs.filter(received_at__lt=before); hoans = hoans.filter(settled_at__lt=before)
    if clinic_id:
        pays = pays.filter(contract__clinic_id=clinic_id); exps = exps.filter(clinic_id=clinic_id); pos = pos.filter(request__clinic_id=clinic_id); nops = nops.filter(clinic_id=clinic_id); cocs = cocs.filter(clinic_id=clinic_id); hoans = hoans.filter(clinic_id=clinic_id)
    thu = sum(int(p.cash_amount) for p in pays) + sum(int(c.amount) for c in cocs)
    chi = sum(int(e.amount) for e in exps) + sum(int(x.amount) for x in pos)
    nop = sum(int(n.amount) for n in nops) + sum(int(h.amount) for h in hoans)
    return thu - chi - nop


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cash_book(request):
    """So quy tien mat: so du dau ky + thu TM - chi TM - nop quy = ton cuoi ky.
    So du dau ky lay tu lan DOI SOAT KET gan nhat truoc 'from' (tien_dem) + phat sinh toi dau ky.
    Query: from, to (YYYY-MM-DD), clinic_id."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Khong co quyen.'}, status=403)
    frm = request.query_params.get('from')
    to = request.query_params.get('to')
    clinic_id = request.query_params.get('clinic_id') or None

    so_du_dau = 0
    anchor = None
    if frm:
        aq = CashReconciliation.objects.filter(date__lt=frm)
        if clinic_id:
            aq = aq.filter(clinic_id=clinic_id)
        anchor = aq.order_by('-date').first()
        if anchor:
            so_du_dau = int(anchor.tien_dem) + _cash_net(clinic_id, after=anchor.date.isoformat(), before=frm)
        else:
            so_du_dau = _cash_net(clinic_id, after=None, before=frm)

    pays = Payment.objects.select_related('contract', 'received_by').filter(cash_amount__gt=0, received_at__isnull=False)
    exps = ExpenseRequest.objects.select_related('clinic', 'paid_by').filter(status='da_chi', paid_method='cash', paid_at__isnull=False, is_deleted=False).exclude(payment_method='installment')
    pos = ExpensePayout.objects.select_related('request', 'paid_by').filter(status='da_chi', method='cash', paid_at__isnull=False, request__is_deleted=False)
    nops = CashDeposit.objects.select_related('deposited_by').all()
    cocs = Deposit.objects.select_related('customer', 'received_by').filter(method='cash', received_at__isnull=False, is_deleted=False)
    hoans = Deposit.objects.select_related('customer', 'settled_by').filter(status='hoan', settle_method='cash', settled_at__isnull=False, is_deleted=False)
    if frm:
        pays = pays.filter(received_at__gte=frm); exps = exps.filter(paid_at__gte=frm); pos = pos.filter(paid_at__gte=frm); nops = nops.filter(date__gte=frm); cocs = cocs.filter(received_at__gte=frm); hoans = hoans.filter(settled_at__gte=frm)
    if to:
        pays = pays.filter(received_at__lte=to); exps = exps.filter(paid_at__lte=to); pos = pos.filter(paid_at__lte=to); nops = nops.filter(date__lte=to); cocs = cocs.filter(received_at__lte=to); hoans = hoans.filter(settled_at__lte=to)
    if clinic_id:
        pays = pays.filter(contract__clinic_id=clinic_id); exps = exps.filter(clinic_id=clinic_id); pos = pos.filter(request__clinic_id=clinic_id); nops = nops.filter(clinic_id=clinic_id); cocs = cocs.filter(clinic_id=clinic_id); hoans = hoans.filter(clinic_id=clinic_id)

    rows = []
    tong_thu = tong_chi = tong_nop = tong_coc = tong_hoan = 0
    for p in pays:
        amt = int(p.cash_amount); tong_thu += amt
        rows.append({'kind': 'thu', 'date': p.received_at.isoformat(), 'amount': amt, 'label': f'Thu TM HĐ {p.contract.contract_no}', 'ref': p.contract.contract_no, 'by_name': p.received_by.display_name if p.received_by_id else ''})
    for c in cocs:
        amt = int(c.amount); tong_coc += amt
        rows.append({'kind': 'coc', 'date': c.received_at.isoformat(), 'amount': amt, 'label': 'Nhận cọc - ' + (c.customer.full_name if c.customer_id else ''), 'ref': c.code, 'by_name': c.received_by.display_name if c.received_by_id else ''})
    for e in exps:
        amt = int(e.amount); tong_chi += amt
        rows.append({'kind': 'chi', 'date': e.paid_at.isoformat(), 'amount': amt, 'label': f'{e.get_category_display()}: {e.title}', 'ref': e.code, 'by_name': e.paid_by.display_name if e.paid_by_id else ''})
    for po in pos:
        amt = int(po.amount); tong_chi += amt
        rows.append({'kind': 'chi', 'date': po.paid_at.isoformat(), 'amount': amt, 'label': f'Trả góp kỳ {po.ky_no}/{po.request.so_ky}: {po.request.title}', 'ref': po.request.code, 'by_name': po.paid_by.display_name if po.paid_by_id else ''})
    for h in hoans:
        amt = int(h.amount); tong_hoan += amt
        rows.append({'kind': 'hoan', 'date': h.settled_at.isoformat(), 'amount': amt, 'label': 'Hoàn cọc - ' + (h.customer.full_name if h.customer_id else ''), 'ref': h.code, 'by_name': h.settled_by.display_name if h.settled_by_id else ''})
    for n in nops:
        amt = int(n.amount); tong_nop += amt
        rows.append({'kind': 'nop', 'date': n.date.isoformat(), 'amount': amt, 'label': 'Nộp quỹ ngân hàng' + ((' - ' + n.bank_note) if n.bank_note else ''), 'ref': '', 'by_name': n.deposited_by.display_name if n.deposited_by_id else ''})
    order = {'thu': 0, 'coc': 1, 'chi': 2, 'hoan': 3, 'nop': 4}
    rows.sort(key=lambda r: (r['date'], order.get(r['kind'], 9)), reverse=True)
    ton_cuoi = so_du_dau + tong_thu + tong_coc - tong_chi - tong_hoan - tong_nop
    return Response({
        'rows': rows,
        'summary': {
            'so_du_dau': so_du_dau,
            'tong_thu': tong_thu,
            'tong_coc': tong_coc,
            'tong_chi': tong_chi,
            'tong_hoan': tong_hoan,
            'tong_nop': tong_nop,
            'ton_cuoi': ton_cuoi,
            'chenh': tong_thu + tong_coc - tong_chi - tong_hoan,
            'anchor_date': anchor.date.isoformat() if anchor else None,
        },
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def cash_deposit(request):
    """Phieu nop quy ngan hang. GET: danh sach gan day. POST {date, amount, bank_note, note, clinic_id}."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Khong co quyen.'}, status=403)
    if request.method == 'GET':
        qs = CashDeposit.objects.select_related('clinic', 'deposited_by').all()[:100]
        return Response([{
            'id': d.id, 'date': d.date.isoformat(), 'amount': int(d.amount),
            'bank_note': d.bank_note, 'note': d.note,
            'clinic_name': d.clinic.name if d.clinic_id else '(Chung)',
            'by_name': d.deposited_by.display_name if d.deposited_by_id else '',
        } for d in qs])
    data = request.data or {}
    amount = _num(data.get('amount'))
    if amount <= 0:
        return Response({'detail': 'So tien nop phai lon hon 0.'}, status=400)
    d = CashDeposit.objects.create(
        clinic_id=data.get('clinic_id') or None,
        date=_parse_date(data.get('date')) or timezone.localdate(),
        amount=amount,
        bank_note=data.get('bank_note', ''),
        note=data.get('note', ''),
        deposited_by=request.user,
    )
    return Response({'id': d.id, 'date': d.date.isoformat(), 'amount': int(d.amount)}, status=201)
