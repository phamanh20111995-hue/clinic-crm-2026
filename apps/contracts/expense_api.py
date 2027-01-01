from django.conf import settings
from django.core.files.storage import default_storage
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
from apps.cauhinh.period import in_period
from apps.cauhinh.services import check_catalog_code
from apps.chat.notifications import notify_event
from apps.accounts.scoping import till_q
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.services import get_setting
from apps.duyet.services import build_chain, can_act, notify
from apps.quyen.services import can
from config.media import media_name
from . import budget, cashbook
from .cashday import check_open, clinic_of
from .models import CashDeposit, ExpenseApproval, ExpensePayout, ExpenseRequest



EXPENSE_LOG_FIELDS = ('title', 'amount', 'category', 'payment_method', 'payee_name', 'payee_account', 'status')


def _category(code, current=None):
    try:
        return check_catalog_code('expense', code, current)
    except ValidationError:
        raise ValidationError({'detail': 'Loại chi này không có trong danh mục hoặc đã ngưng dùng.'})


def _program(v):
    from apps.marketing.models import Program
    return Program.objects.filter(pk=v).first() if str(v or '').isdigit() else None


def _num(v):
    try:
        return int(round(float(v or 0)))
    except (TypeError, ValueError):
        return 0


def _docs(urls):
    """Luu duong dan goc, bo chu ky co han."""
    return [settings.MEDIA_URL + media_name(u) if media_name(u) else u for u in (urls if isinstance(urls, list) else [urls]) if u]


def _doc_links(urls):
    """Cap link moi cho nguoi dang xem. Chi cap cho file cua de xuat chi, khong cap ho file khac."""
    return [default_storage.url(media_name(u)) if media_name(u).startswith('expense_docs/') and '..' not in u else u for u in urls or []]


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


def _chain(requester, amount, category=None, month=None, skip=None):
    """[{step_order, role, label}] theo Cai dat > Luong duyet; tien Marketing thi so them voi ke hoach thang (budget.py)."""
    role = requester.role if requester else 'CHU_DN'
    steps, kind = build_chain('expense', role, amount), budget.kind_of(category)
    if kind:
        steps = budget.adjust(steps, role, budget.state(kind, month or budget.this_month(), skip), amount)
    return [{'step_order': i, **s} for i, s in enumerate(steps, 1)]


def _month(d, category, old=None):
    """Thang ke hoach cua khoan nay; khong phai tien Marketing thi trong."""
    if not budget.kind_of(category):
        return None
    return budget.parse_month(d['plan_month']) if d.get('plan_month') else old or budget.this_month()


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def expense_preview(request):
    """?category=&amount=&month=2027-01&id= -> {chain, budget}: ai se duyet va khoan nay so voi ngan sach. id: phieu dang sua."""
    p = request.query_params
    e = ExpenseRequest.objects.filter(pk=_num(p.get('id'))).select_related('requested_by').first() if p.get('id') else None
    if e and e.requested_by_id != request.user.id and not can(request.user, 'expense.manage'):
        e = None
    who, amount, kind = e.requested_by if e else request.user, max(0, _num(p.get('amount'))), budget.kind_of(p.get('category'))
    month = budget.parse_month(p.get('month'))
    st = budget.state(kind, month, e.pk if e else None) if kind else None
    chain = _chain(who, amount, p.get('category'), month, e.pk if e else None)
    show = {'kind': kind, 'has': st['has'], 'over': st['has'] and amount > st['left'], **(st if budget.can_see(request.user) else {})} if kind else None
    return Response({'chain': chain, 'budget': show})


def create_expense(user, amount, title, category=None, **fields):
    """Đề xuất chi do phần khác sinh ra (nghiệm thu cộng tác viên, phí nhóm). Đi đúng luồng duyệt như tạo tay. Gọi trong transaction."""
    month = fields.pop('plan_month', None) or _month({}, category)
    chain = _chain(user, amount, category, month)
    e = ExpenseRequest.objects.create(code=next_code('expense', fields.get('clinic_id')), category=_category(category), plan_month=month, title=title[:200], amount=amount,
                                      status='cho_duyet' if chain else 'da_duyet', requested_by=user, **fields)
    for step in chain:
        ExpenseApproval.objects.create(request=e, **step)
    if chain:
        transaction.on_commit(lambda: _notify_step(e))
    return e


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


SIGNER_PAYS = 'Bạn đã duyệt phiếu này nên người khác phải ghi chi.'


def _paid_by_signer(user, e):
    return get_setting('pay.expense_separate') and e.approvals.filter(approver=user, status='duyet').exists()


def _pay_supplier(e, user, amount, method, day):
    """Phiếu trả nhà cung cấp chi xong thì trừ vào công nợ của họ."""
    if e.supplier_id:
        from apps.inventory.models import SupplierPayment
        SupplierPayment.objects.create(supplier_id=e.supplier_id, amount=amount, method='cash' if method == 'cash' else 'transfer', date=day, expense=e, note=e.code, created_by=user)


def _supplier(raw):
    from apps.inventory.models import Supplier
    if not raw:
        return None
    s = Supplier.objects.filter(pk=raw).first() if str(raw).isdigit() else None
    if not s:
        raise ValidationError({'detail': 'Không tìm thấy nhà cung cấp.'})
    return s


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
        'program': e.program_id,
        'program_name': e.program.name if e.program_id else '',
        'supplier': e.supplier_id,
        'supplier_name': e.supplier.name if e.supplier_id else '',
        'plan_month': e.plan_month.isoformat()[:7] if e.plan_month else '',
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
        'chung_tu': _doc_links(e.chung_tu),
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
        month = _month(d, category)
        chain = _chain(request.user, amount, category, month)
        with transaction.atomic():
            e = ExpenseRequest.objects.create(
                code=next_code('expense', _num(d.get('clinic_id')) or None),
                clinic_id=d.get('clinic_id') or None,
                category=category,
                program=_program(d.get('program')),
                supplier=_supplier(d.get('supplier')),
                plan_month=month,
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
                chung_tu=_docs(d.get('chung_tu') or []),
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
    qs = ExpenseRequest.objects.select_related('clinic', 'requested_by', 'paid_by', 'advance_for', 'program', 'supplier').prefetch_related('approvals__approver', 'payouts__paid_by').filter(is_deleted=False)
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
    else:
        qs = qs.filter(till_q(request.user) | Q(requested_by=request.user))
    if scope == 'to_approve':
        qs = qs.filter(status='cho_duyet')
    qs = in_period(qs, request.query_params, 'created_at__date', keep=Q(status__in=('cho_duyet', 'da_duyet')))
    rows = [_expense_row(e, request.user) for e in qs]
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
        if e.is_fully_approved and budget.needs_owner(e):       # luc nay da vuot ngan sach: them buoc Chu DN
            ExpenseApproval.objects.create(request=e, step_order=step.step_order + 1, **budget.OWNER_STEP)
        if e.is_fully_approved:
            e.status = 'da_duyet'
            e.save(update_fields=['status'])
            generate_expense_payouts(e)  # tra gop: sinh lich khi duyet xong
    e.refresh_from_db()
    log(request.user, 'expense.approve', e, summary=f'Duyệt đề xuất chi {e.code}, bước {step.label}')
    if e.status == 'da_duyet':
        notify_event('expense_ready', f'Đề xuất chi {e.code} đã duyệt xong — chờ chi', body=e.title, people=[e.requested_by],
                     data={'kind': 'expense', 'expense_id': e.id}, role_title=f'Đề xuất chi {e.code} đã duyệt — chờ ghi chi')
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
    if not reason:
        return Response({'detail': 'Vui lòng ghi lý do từ chối.'}, status=400)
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
    log(request.user, 'expense.reject', e, summary=f'Từ chối đề xuất chi {e.code}', reason=reason)
    _notify_user(e.requested_by, f'Đề xuất chi {e.code} bị từ chối', body=f'Lý do: {reason}',
                 data={'kind': 'expense', 'expense_id': e.id})
    return Response(_expense_row(e, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def expense_pay(request, pk):
    """Ghi 'da chi' sau khi duyet xong (feed so quy chi). Body {paid_method, paid_at, note}."""
    if not can(request.user, 'expense.pay'):
        return Response({'detail': 'Khong co quyen ghi chi.'}, status=403)
    e = ExpenseRequest.objects.select_for_update().filter(till_q(request.user), pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay de xuat chi.'}, status=404)
    if e.is_installment:
        return Response({'detail': 'Mua tra gop: ghi chi tung ky o lich tra gop.'}, status=400)
    if e.status != 'da_duyet':
        return Response({'detail': 'Chi duoc ghi chi khi de xuat da duyet xong.'}, status=400)
    if _paid_by_signer(request.user, e):
        return Response({'detail': SIGNER_PAYS}, status=403)
    paid_at = request.data.get('paid_at') or timezone.localdate().isoformat()
    try:
        d = timezone.datetime.strptime(paid_at, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        d = timezone.localdate()
    if (request.data.get('paid_method') or e.payment_method) == 'cash':
        check_open(e.clinic_id, d)
    e.status = 'da_chi'
    e.paid_by = request.user
    e.paid_at = d
    e.paid_method = request.data.get('paid_method') or e.payment_method
    e.paid_note = request.data.get('note', '')
    # Chung tu chi (uy nhiem chi / bien nhan) bo sung luc Ghi chi
    new_ct = request.data.get('chung_tu')
    if new_ct:
        e.chung_tu = (e.chung_tu or []) + _docs(new_ct)
    e.save(update_fields=['status', 'paid_by', 'paid_at', 'paid_method', 'paid_note', 'chung_tu'])
    _pay_supplier(e, request.user, e.amount, e.paid_method, d)
    log(request.user, 'expense.pay', e, summary=f'Ghi chi {e.code}, {int(e.amount):,}đ'.replace(',', '.'))
    _notify_user(e.requested_by, f'Đề xuất chi {e.code} đã được chi', body=e.title,
                 data={'kind': 'expense', 'expense_id': e.id})
    return Response(_expense_row(e, request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def expense_edit(request, pk):
    """Nguoi tao sua lai de xuat (khi cho_duyet hoac bi tu_choi) -> dung lai chuoi duyet."""
    e = ExpenseRequest.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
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
    month = _month(d, category, e.plan_month)
    chain = _chain(e.requested_by, amount, category, month, e.pk)
    before = snapshot(e, EXPENSE_LOG_FIELDS)
    with transaction.atomic():
        e.title = (d.get('title') or e.title).strip()
        e.reason = d.get('reason', e.reason)
        e.amount = amount
        e.category = category
        if 'program' in d:
            e.program = _program(d.get('program'))
        e.plan_month = month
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
        e.supplier = _supplier(d['supplier']) if 'supplier' in d else e.supplier
        e.so_ky = int(d.get('so_ky') or e.so_ky or 0)
        e.ky_dau = _parse_date(d.get('ky_dau')) or e.ky_dau
        e.chung_tu = _docs(d['chung_tu'] or []) if 'chung_tu' in d else e.chung_tu
        e.chung_tu_note = d.get('chung_tu_note', e.chung_tu_note)
        e.status = 'cho_duyet' if chain else 'da_duyet'
        e.reject_reason = ''
        e.rejected_by = None
        e.save()
        log(request.user, 'expense.edit', e, summary=f'Sửa đề xuất chi {e.code}', changes=diff(before, snapshot(e, EXPENSE_LOG_FIELDS)))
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
@transaction.atomic
def expense_delete(request, pk):
    """Xoa mem de xuat chi (nguoi tao khi chua chi, hoac quan ly)."""
    e = ExpenseRequest.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
    if not e:
        return Response({'detail': 'Khong tim thay.'}, status=404)
    is_owner = (e.requested_by_id == request.user.id) or can(request.user, 'expense.manage')
    if not is_owner:
        return Response({'detail': 'Khong co quyen xoa.'}, status=403)
    if e.status == 'da_chi':
        return Response({'detail': 'Đề xuất đã chi, không xoá được.'}, status=400)
    if e.payouts.filter(status='da_chi').exists():
        return Response({'detail': 'Đề xuất đã chi một số kỳ, không xoá được.'}, status=400)
    e.is_deleted = True
    e.save(update_fields=['is_deleted'])
    log(request.user, 'expense.delete', e, summary=f'Xoá đề xuất chi {e.code}, {int(e.amount):,}đ'.replace(',', '.'), reason=str(request.data.get('reason') or ''))
    return Response({'ok': True})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def expense_payout_pay(request, pk):
    """Ghi chi 1 KY tra gop. Body {method, paid_at, note}. Het ky -> de xuat chuyen 'da_chi'."""
    if not can(request.user, 'expense.pay'):
        return Response({'detail': 'Khong co quyen ghi chi.'}, status=403)
    po = ExpensePayout.objects.select_for_update().filter(till_q(request.user), pk=pk, request__is_deleted=False).first()
    if not po:
        return Response({'detail': 'Khong tim thay ky tra gop.'}, status=404)
    e = po.request
    if e.status not in ('da_duyet', 'da_chi'):
        return Response({'detail': 'De xuat chua duyet xong.'}, status=400)
    if po.status == 'da_chi':
        return Response({'detail': 'Ky nay da chi roi.'}, status=400)
    if _paid_by_signer(request.user, e):
        return Response({'detail': SIGNER_PAYS}, status=403)
    paid_at = request.data.get('paid_at') or timezone.localdate().isoformat()
    try:
        po.paid_at = timezone.datetime.strptime(paid_at, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        po.paid_at = timezone.localdate()
    if (request.data.get('method') or po.method) == 'cash':
        check_open(e.clinic_id, po.paid_at)
    po.status = 'da_chi'
    po.paid_by = request.user
    po.method = request.data.get('method') or po.method
    po.note = request.data.get('note', '')
    po.save()
    _pay_supplier(e, request.user, po.amount, po.method, po.paid_at)
    log(request.user, 'expense.pay', e, summary=f'Ghi chi {e.code} kỳ {po.ky_no}/{e.so_ky}, {int(po.amount):,}đ'.replace(',', '.'))
    if not e.payouts.filter(status='cho_chi').exists():
        e.status = 'da_chi'
        e.save(update_fields=['status'])
    e.refresh_from_db()
    return Response(_expense_row(e, request.user))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cash_book(request):
    """So quy tien mat (contracts/cashbook.py). Query: from, to (YYYY-MM-DD), clinic_id."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền xem sổ quỹ.'}, status=403)
    start, end = _parse_date(request.query_params.get('from')), _parse_date(request.query_params.get('to'))
    clinic_id = clinic_of(request.user, request.query_params.get('clinic_id'))
    first, anchor = cashbook.opening(start, clinic_id)
    rows = cashbook.rows(clinic_id, start, end)
    t = {k: sum(r['amount'] for r in rows if r['kind'] == k) for k in cashbook.SIGN}
    t['hoan'] += t.pop('hoan_don')
    change = cashbook.total(rows)
    left = cashbook.balance(end, clinic_id) if end else first + change      # giua ky co dem ket thi theo so dem
    if end and cashbook.recons(clinic_id).filter(date=end, is_closed=True).exists():
        left = int(cashbook.recons(clinic_id).filter(date=end, is_closed=True).first().tien_dem)
    return Response({
        'clinic_id': clinic_id,
        'rows': [{**r, 'date': r['date'].isoformat()} for r in rows],
        'summary': {'so_du_dau': first, **{f'tong_{k}': v for k, v in t.items()}, 'ton_cuoi': left,
                    'chenh': change + t['nop'], 'lech_dem': left - first - change, 'anchor_date': anchor.date.isoformat() if anchor else None,
                    'limit': get_setting('cash.limit', clinic_id)},
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def cash_deposit(request):
    """Phieu nop quy ngan hang. GET: danh sach gan day. POST {date, amount, bank_note, note, clinic_id}."""
    if not can(request.user, 'cashbook.manage'):
        return Response({'detail': 'Bạn không có quyền ghi sổ quỹ.'}, status=403)
    if request.method == 'GET':
        qs = CashDeposit.objects.select_related('clinic', 'deposited_by').filter(cashbook.clinic_q('clinic_id', clinic_of(request.user, request.query_params.get('clinic_id'))))[:100]
        return Response([{
            'id': d.id, 'date': d.date.isoformat(), 'amount': int(d.amount),
            'bank_note': d.bank_note, 'note': d.note,
            'clinic_name': d.clinic.name if d.clinic_id else '(Chung)',
            'by_name': d.deposited_by.display_name if d.deposited_by_id else '',
        } for d in qs])
    data = request.data or {}
    amount = _num(data.get('amount'))
    if amount <= 0:
        return Response({'detail': 'Số tiền nộp phải lớn hơn 0.'}, status=400)
    clinic_id, day = clinic_of(request.user, data.get('clinic_id')), _parse_date(data.get('date')) or timezone.localdate()
    if day > timezone.localdate():
        return Response({'detail': 'Ngày nộp không được sau hôm nay.'}, status=400)
    check_open(clinic_id, day)
    d = CashDeposit.objects.create(
        clinic_id=clinic_id,
        date=day,
        amount=amount,
        bank_note=data.get('bank_note', ''),
        note=data.get('note', ''),
        deposited_by=request.user,
    )
    log(request.user, 'cash.deposit', d, summary=f'Nộp quỹ ngân hàng {amount:,}đ'.replace(',', '.'), reason=d.bank_note)
    return Response({'id': d.id, 'date': d.date.isoformat(), 'amount': int(d.amount)}, status=201)
