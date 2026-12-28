"""Cộng tác viên và tiền công. Nghiệm thu xong tự tạo đề xuất chi, đi theo Luồng duyệt chung rồi kế toán chi."""
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import DateField

from apps.audit.services import diff, log
from apps.quyen.services import can
from apps.quyen.views import needs

from .assets import clean_url
from .flow import fail
from .models import ContentTask, Freelancer, Hire
from .seeding import _int, expense_category, open_expense
from .work_views import _all_only

PAY = {'cho_duyet': ('Chờ duyệt chi', 'wa'), 'da_duyet': ('Đã duyệt, chờ chi', 'bl'), 'da_chi': ('Đã chi', 'ok'), 'tu_choi': ('Đề xuất bị từ chối', 'rd')}


def _state(h):
    """(chữ, màu, còn phải tạo đề xuất chi không)"""
    if h.status == Hire.DOING:
        late = h.due < timezone.localdate()
        return ('Trễ hạn' if late else 'Đang làm'), ('rd' if late else 'bl'), False
    if h.status == Hire.SENT:
        return 'Chờ nghiệm thu', 'wa', False
    if h.status == Hire.CANCELLED:
        return 'Đã huỷ', '', False
    e = h.expense
    if e is None or e.is_deleted:
        return 'Chưa có đề xuất chi', 'rd', True
    return (*PAY.get(e.status, (e.get_status_display(), '')), not open_expense(e))


def hire_row(h, user):
    money = can(user, 'mkt.hire')
    label, tone, unpaid = _state(h)
    return {'id': h.pk, 'freelancer': h.freelancer_id, 'name': h.freelancer.name, 'task': h.task_id, 'task_title': h.task.title if h.task else '', 'title': h.title, 'due': h.due, 'status': h.status,
            'label': label, 'tone': tone, 'link': h.link, 'note': h.note, 'amount': h.amount if money else None, 'expense': h.expense.code if money and h.expense and not h.expense.is_deleted else '',
            'unpaid': unpaid and money}


def person_row(f, user):
    money = can(user, 'mkt.hire')
    hires = list(f.hires.all())
    return {'id': f.pk, 'name': f.name, 'skills': f.skills, 'unit': f.unit, 'is_active': f.is_active, 'used': len(hires),
            'jobs': [{'id': h.pk, 'title': h.title, 'task': h.task_id} for h in hires if h.status in (Hire.DOING, Hire.SENT)],
            **({'phone': f.phone, 'rate': f.rate, 'payee_name': f.payee_name, 'payee_account': f.payee_account, 'payee_bank': f.payee_bank, 'contract': f.contract, 'note': f.note} if money else {})}


def _people():
    return Freelancer.objects.prefetch_related('hires')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def freelancers_view(request):
    """GET: cộng tác viên và việc thuê. Đơn giá, tiền công, tài khoản nhận tiền chỉ người có quyền mới thấy."""
    user = request.user
    _all_only(user)
    if request.method == 'POST':
        _need(user)
        with transaction.atomic():
            f = Freelancer()
            _fill_person(f, request.data)
            f.save()
            log(user, 'mkt.hire.person', f, summary=f'Thêm cộng tác viên {f.name}')
        return Response(person_row(_people().get(pk=f.pk), user), status=201)
    hires = Hire.objects.select_related('freelancer', 'task', 'expense')
    return Response({'people': [person_row(f, user) for f in _people()], 'hires': [hire_row(h, user) for h in hires[:500]], 'can_edit': can(user, 'mkt.hire'),
                     'tasks': [{'id': t.pk, 'title': t.title, 'due': t.due} for t in ContentTask.objects.filter(status__in=ContentTask.OPEN).order_by('due')[:300]]})


def _need(user):
    if not can(user, 'mkt.hire'):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Bạn không quản lý cộng tác viên.')


TEXT = {'phone': ('Điện thoại', 20), 'skills': ('Chuyên môn', 200), 'unit': ('Đơn vị tính', 40), 'payee_name': ('Người nhận tiền', 200), 'payee_account': ('Số tài khoản', 50), 'payee_bank': ('Ngân hàng', 120), 'note': ('Ghi chú', 300)}


def _fill_person(f, d):
    if f.pk is None or 'name' in d:
        f.name = ' '.join(str(d.get('name') or '').split())[:100]
        if not f.name:
            fail('Nhập tên cộng tác viên.')
        if Freelancer.objects.filter(name__iexact=f.name).exclude(pk=f.pk).exists():
            fail(f'Đã có cộng tác viên "{f.name}". Trùng tên thì ghi thêm để phân biệt.')
    for k, (_, n) in TEXT.items():
        if k in d:
            setattr(f, k, ' '.join(str(d.get(k) or '').split())[:n])
    if 'rate' in d:
        f.rate = _int(d['rate'], 'Đơn giá', 10 ** 11)
    if 'contract' in d:
        f.contract = clean_url(d.get('contract'), 'Link hợp đồng')
    if 'is_active' in d:
        f.is_active = d.get('is_active') is True


def _person_snap(f):
    # số tài khoản không chép vào nhật ký, chỉ ghi là có đổi
    return {'Tên': f.name, 'Đơn giá': f.rate, 'Đang dùng': f.is_active, **{label: getattr(f, k) for k, (label, _) in TEXT.items() if k != 'payee_account'}, 'Hợp đồng': f.contract}


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.hire')])
def freelancer_view(request, pk):
    user = request.user
    _all_only(user)
    with transaction.atomic():
        f = Freelancer.objects.select_for_update().filter(pk=pk).first()
        if f is None:
            raise NotFound('Cộng tác viên này không còn.')
        if request.method == 'DELETE':
            if f.hires.exists():
                fail('Đã có việc thuê nên không xoá được. Hãy ngừng dùng.')
            log(user, 'mkt.hire.person', f, summary=f'Xoá cộng tác viên {f.name}')
            f.delete()
            return Response(status=204)
        was, bank = _person_snap(f), f.payee_account
        _fill_person(f, request.data)
        f.save()
        changes = diff(was, _person_snap(f))
        if bank != f.payee_account:
            changes['Số tài khoản'] = ['', 'đã đổi']
        if changes:
            log(user, 'mkt.hire.person', f, summary=f'Sửa cộng tác viên {f.name}', changes=changes)
    return Response(person_row(_people().get(pk=pk), user))


def _fill_hire(h, d):
    new = h.pk is None
    if new or 'freelancer' in d:
        f = Freelancer.objects.filter(pk=d.get('freelancer')).first() if isinstance(d.get('freelancer'), int) else None
        if f is None or (not f.is_active and f.pk != h.freelancer_id):
            fail('Chọn cộng tác viên.')
        h.freelancer = f
    if 'task' in d:
        h.task = ContentTask.objects.filter(pk=d['task']).first() if d.get('task') else None
    if new or 'title' in d:
        h.title = (' '.join(str(d.get('title') or '').split()) or (h.task.title if h.task else ''))[:200]
        if not h.title:
            fail('Ghi việc cần làm hoặc chọn việc nội dung.')
    if new or 'amount' in d:
        h.amount = _int(d.get('amount'), 'Tiền công', 10 ** 11)
        if not h.amount:
            fail('Nhập tiền công.')
    if new or 'due' in d:
        try:
            h.due = DateField().run_validation(d.get('due'))
        except ValidationError:
            fail('Chọn hạn nộp.')
    if 'note' in d:
        h.note = str(d.get('note') or '').strip()[:300]
    if 'link' in d:
        h.link = clean_url(d.get('link'), 'Link sản phẩm')


def _hires():
    return Hire.objects.select_related('freelancer', 'task', 'expense')


def _hire_snap(h):
    return {'Cộng tác viên': h.freelancer.name, 'Việc': h.title, 'Tiền công': h.amount, 'Hạn nộp': h.due.isoformat(), 'Ghi chú': h.note}


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.hire')])
def hires_view(request):
    """{freelancer, task, title, amount, due, note}"""
    user = request.user
    _all_only(user)
    with transaction.atomic():
        h = Hire(created_by=user)
        _fill_hire(h, request.data)
        h.save()
        log(user, 'mkt.hire.create', h, summary=f'Giao {h.freelancer.name}: {h.title}')
    return Response(hire_row(_hires().get(pk=h.pk), user), status=201)


def _lock(pk):
    h = Hire.objects.select_for_update().filter(pk=pk).first()
    if h is None:
        raise NotFound('Việc này không còn.')
    return h


@api_view(['PATCH'])
@permission_classes([IsAuthenticated, needs('mkt.hire')])
def hire_view(request, pk):
    user = request.user
    _all_only(user)
    with transaction.atomic():
        h = _lock(pk)
        if h.status not in (Hire.DOING, Hire.SENT):
            fail('Việc đã nghiệm thu hoặc đã huỷ nên không sửa được.')
        was = _hire_snap(h)
        _fill_hire(h, request.data)
        h.save()
        changes = diff(was, _hire_snap(h))
        if changes:
            log(user, 'mkt.hire.edit', h, summary=h.title, changes=changes)
    return Response(hire_row(_hires().get(pk=pk), user))


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.hire')])
def hire_action(request, pk, action):
    """sent {link}: đã nộp · redo {note}: làm lại · accept {amount, note}: nghiệm thu, tạo đề xuất chi · expense: tạo lại đề xuất · cancel {note}"""
    from apps.contracts.expense_api import create_expense
    user, d = request.user, request.data
    _all_only(user)
    with transaction.atomic():
        h = _lock(pk)
        need = {'sent': (Hire.DOING,), 'redo': (Hire.SENT,), 'accept': (Hire.SENT,), 'expense': (Hire.OK,), 'cancel': (Hire.DOING, Hire.SENT)}
        if action not in need:
            raise NotFound('Không có thao tác này.')
        if h.status not in need[action]:
            fail(f'Việc đang ở trạng thái "{_state(h)[0]}", không làm việc này được. Tải lại để xem.')
        note, text = str(d.get('note') or '').strip()[:300], ''
        if action == 'sent':
            h.link = clean_url(d.get('link'), 'Link sản phẩm') or h.link
            h.status, text = Hire.SENT, 'Đã nộp'
        elif action in ('redo', 'cancel'):
            if not note:
                fail('Ghi lý do.')
            h.status, h.note, text = (Hire.DOING, note, 'Yêu cầu làm lại') if action == 'redo' else (Hire.CANCELLED, note, 'Huỷ')
        else:
            if action == 'accept':
                if 'amount' in d:
                    h.amount = _int(d['amount'], 'Tiền công', 10 ** 11)
                if not h.amount:
                    fail('Nhập tiền công.')
                h.status, h.accepted_by, h.accepted_at, h.note = Hire.OK, user, timezone.now(), note or h.note
            elif open_expense(h.expense):
                fail(f'Đã có đề xuất chi {h.expense.code}.')
            f, p = h.freelancer, h.task.program if h.task else None
            h.expense = create_expense(user, h.amount, f'Cộng tác viên {f.name}: {h.title}', expense_category(), program=p, clinic_id=p.clinic_id if p else None, reason=h.note,
                                       payment_method='transfer' if f.payee_account else 'cash', payee_name=f.payee_name or f.name, payee_phone=f.phone, payee_account=f.payee_account, payee_bank=f.payee_bank)
            text = f'{"Nghiệm thu, tạo" if action == "accept" else "Tạo lại"} đề xuất chi {h.expense.code}'
        h.save()
        log(user, 'mkt.hire.step', h, summary=f'{h.freelancer.name}, {h.title}: {text.lower()}', reason=note)
    return Response(hire_row(_hires().get(pk=pk), user))
