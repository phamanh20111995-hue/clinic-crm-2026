"""Mọi loại đơn ở một chỗ: đơn của tôi, đơn chờ tôi xử lý, đơn tôi đã xử lý. Chỉ gom để xem; thao tác vẫn gọi đúng API của từng loại.

Một dòng: key 'loại-id', type, code, title, sub, qty, by, at, status [chữ, màu], steps, acts (việc người xem làm được), info, form (dữ liệu để sửa)."""
from collections import defaultdict
from datetime import datetime, time

from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic
from apps.cauhinh.period import bounds
from apps.cauhinh.services import catalog_name, get_setting
from apps.contracts import budget
from apps.contracts import expense_api as ex
from apps.contracts.models import ExpenseRequest, Refund, SessionAdjustment
from apps.customers.models import ComplaintOffer
from apps.duyet import services as duyet
from apps.inventory.docs import what as stock_what
from apps.inventory.models import StockCount, StockEntry
from apps.marketing.asks import HURRY, can_take, doc_links, is_done
from apps.marketing.models import ContentTask, MktRequest, Plan, TaskStep
from apps.quyen.services import can, scope

from .models import LeaveCancel, LeaveRequest, ShiftAssignment
from .people import OWNER, active_users, dept_of, receivers
from .schedule import knows

WAIT, OK, BAD, BLUE = 'wa', 'ok', 'rd', 'bl'
LIMIT = 300
DAY = ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')
money = lambda n: f'{int(n):,}đ'.replace(',', '.')
num = lambda n: f'{float(n):g}'.replace('.', ',')


def span(a, b):
    return f'{DAY[a.weekday()]} {a:%d/%m/%Y}' if a == b else f'{a:%d/%m} đến {b:%d/%m/%Y}'


def _who(u):
    return {'by': u.display_name if u else 'Đã xoá', 'by_id': u.pk if u else None, 'by_dept': (catalog_name('work_dept', dept_of(u)) or u.get_role_display()) if u else ''}


def _steps(steps):
    return [{'label': s['label'], 'by': s.get('by_name', ''), 'state': s['status'], 'at': s.get('at'), 'note': s.get('note', '')} for s in steps]


def _signed(steps):
    return any(s['status'] == 'duyet' for s in steps)


class Ctx:
    """Đọc sẵn những thứ dùng cho mọi dòng."""

    def __init__(self, request):
        self.request, self.user = request, request.user
        self.every = can(self.user, 'attendance.read_all')
        self.clinics = dict(Clinic.objects.values_list('pk', 'name'))
        self._people = None

    @property
    def people(self):
        self._people = self._people if self._people is not None else list(active_users())
        return self._people

    def turn(self, role, requester, clinic_id):
        """Đúng lượt mình duyệt, không phải duyệt thay. Vai đó không có ai thì tới lượt Chủ doanh nghiệp."""
        if self.user.role == role:
            return True
        return self.user.role == OWNER and not [u for u in self.people if u.role == role and (requester is None or u.pk != requester.pk)]


def _clinic(c, pk):
    return c.clinics.get(pk, '')


# ---- từng loại đơn ----
def leave_row(v, c):
    steps, mine, st = duyet.steps_of(v, 'leave'), v.user_id == c.user.pk, {
        'pending': ['Chờ duyệt', WAIT], 'approved': ['Đã duyệt', OK], 'rejected': ['Từ chối', BAD], 'withdrawn': ['Đã rút', ''], 'cancelled': ['Đã huỷ', '']}[v.status]
    when = f', {v.start_time:%H:%M} đến {v.end_time:%H:%M}' if v.duration_type == 'hourly' and v.start_time and v.end_time else '' if v.duration_type == 'full_day' else f', {v.get_duration_type_display().lower()}'
    asked = v.status == 'approved' and any(x.status == 'pending' for x in v.cancels.all())
    days = v.days if v.days is not None else None if v.duration_type == 'hourly' else ((v.end_date - v.start_date).days + 1) * (1 if v.duration_type == 'full_day' else .5)
    acts = []
    if mine:
        acts = (['edit'] if (v.status == 'pending' and not _signed(steps)) or v.status == 'rejected' else []) + (['withdraw'] if v.status == 'pending' else []) \
            + (['cancel'] if v.status == 'approved' and v.start_date > timezone.localdate() and not asked else []) + ['copy']
    skipped = ', '.join(f'{num(n)} ngày {name}' for name, n in v.skipped)
    return {'key': f'leave-{v.pk}', 'type': 'leave', 'id': v.pk, 'code': f'NP-{v.pk:04d}', 'title': f'{v.get_leave_type_display()}, {span(v.start_date, v.end_date)}{when}', 'sub': '',
            'qty': 'Theo giờ' if days is None else f'{num(days)} ngày', **_who(v.user), 'clinic': _clinic(c, v.clinic_id), 'at': v.created_at, 'status': ['Đã duyệt, xin huỷ', WAIT] if asked else st,
            'state': v.status, 'steps': _steps(steps), 'reject': v.reject_reason if v.status == 'rejected' else '', 'acts': acts,
            'info': [['Lý do', v.reason], ['Không tính phép', skipped]],
            'form': {k: getattr(v, k) for k in ('leave_type', 'duration_type', 'start_date', 'end_date', 'start_time', 'end_time', 'reason', 'clinic_id')} if mine else None}


def cancel_row(x, c):
    v = x.leave
    return {'key': f'cancel-{x.pk}', 'type': 'cancel', 'id': x.pk, 'code': f'NP-{v.pk:04d}', 'title': f'Huỷ đơn nghỉ {span(v.start_date, v.end_date)}', 'sub': '', 'qty': '', **_who(x.user), 'clinic': _clinic(c, x.clinic_id),
            'at': x.created_at, 'state': x.status, 'status': {'pending': ['Chờ duyệt', WAIT], 'approved': ['Đã duyệt', OK], 'rejected': ['Từ chối', BAD], 'withdrawn': ['Đã rút', '']}[x.status],
            'steps': _steps(duyet.steps_of(x, 'leave')), 'reject': x.reject_reason if x.status == 'rejected' else '', 'acts': ['withdraw'] if x.user_id == c.user.pk and x.status == 'pending' else [],
            'info': [['Lý do', x.reason]], 'form': None}


def shift_rows(qs, c):
    """Gom các ca gửi cùng một đơn."""
    groups = defaultdict(list)
    for a in qs.select_related('user', 'shift').order_by('date', 'shift__start_time'):
        groups[a.batch or a.pk].append(a)
    out = []
    for gid, rows in groups.items():
        a, mine = rows[0], rows[0].user_id == c.user.pk
        steps, states = duyet.steps_of(a, 'leave'), {x.status for x in rows}
        state = a.status if len(states) == 1 else 'pending' if 'pending' in states else 'approved'
        text = [f'{DAY[x.date.weekday()]} {x.date:%d/%m} {x.shift.title}' for x in rows]
        out.append({'key': f'shift-{gid}', 'type': 'shift', 'id': gid, 'code': f'CA-{gid:04d}', 'title': ', '.join(text[:4]) + (f' và {len(text) - 4} ca khác' if len(text) > 4 else ''), 'sub': '', 'qty': f'{len(rows)} ca',
                    **_who(a.user), 'clinic': _clinic(c, a.clinic_id), 'at': a.created_at, 'state': state,
                    'status': {'pending': ['Chờ duyệt', WAIT], 'approved': ['Đã duyệt', OK], 'rejected': ['Từ chối', BAD], 'withdrawn': ['Đã rút', '']}[state],
                    'steps': _steps(steps), 'reject': a.reject_reason if state == 'rejected' else '',
                    'acts': ((['edit'] if (state == 'pending' and not _signed(steps)) or state == 'rejected' else []) + (['withdraw'] if state == 'pending' else [])) if mine else [],
                    'info': [['Các ca', ', '.join(text)]], '_one': a, 'form': {'clinic_id': a.clinic_id, 'items': [{'shift': x.shift_id, 'date': x.date} for x in rows]} if mine else None})
    return out


def expense_row(e, c):
    mine, approvals = e.requested_by_id == c.user.pk, list(e.approvals.all())
    signed = any(a.status == 'duyet' for a in approvals)
    acts = []
    if mine:
        acts = (['edit'] if e.status == 'tu_choi' or (e.status == 'cho_duyet' and not signed) else []) + (['withdraw'] if e.status in ('cho_duyet', 'tu_choi') else []) + ['copy']
    paid = f'{e.paid_by.display_name if e.paid_by_id else ""} ghi ngày {e.paid_at:%d/%m/%Y}' if e.paid_at else ''
    done = sum(p.status == 'da_chi' for p in e.payouts.all())
    info = [['Loại chi', e.get_category_display()], ['Kế hoạch tháng', f'{e.plan_month:%m/%Y}' if e.plan_month else ''], ['Chương trình', e.program.name if e.program_id else ''],
            ['Hình thức', e.get_payment_method_display() + (f', đã trả {done}/{e.so_ky} kỳ' if e.is_installment else '')], ['Ứng cho', e.advance_for.display_name if e.advance_for_id else ''],
            ['Người nhận', ', '.join(x for x in (e.payee_name, e.payee_phone, e.payee_account, e.payee_bank) if x)], ['Cần chi trước', f'{e.due_date:%d/%m/%Y}' if e.due_date else ''],
            ['Hoá đơn VAT', 'Có' if e.co_hoa_don_vat else ''], ['Ghi chú tài liệu', e.chung_tu_note], ['Diễn giải', e.reason], ['Đã chi', paid]]
    return {'key': f'expense-{e.pk}', 'type': 'expense', 'id': e.pk, 'code': e.code, 'title': e.title, 'sub': e.get_category_display(), 'qty': money(e.amount), **_who(e.requested_by), 'clinic': _clinic(c, e.clinic_id),
            'at': e.created_at, 'state': e.status, 'status': {'cho_duyet': ['Chờ duyệt', WAIT], 'da_duyet': ['Đã duyệt, chờ chi', BLUE], 'da_chi': ['Đã chi', OK], 'tu_choi': ['Từ chối', BAD]}[e.status],
            'steps': [{'label': a.label, 'by': a.approver.display_name if a.approver_id else '', 'state': a.status, 'at': a.acted_at, 'note': a.note} for a in approvals],
            'reject': e.reject_reason if e.status == 'tu_choi' else '', 'urgent': e.is_urgent and e.status in ('cho_duyet', 'da_duyet'), 'acts': acts, 'info': info,
            'docs': [{'name': str(u).split('?')[0].rsplit('/', 1)[-1], 'url': u} for u in ex._doc_links(e.chung_tu)], 'installment': e.is_installment,
            'form': ex._expense_row(e, c.user) if mine else None}


def ask_row(r, c):
    mine, done, wait = r.created_by_id == c.user.pk, is_done(r), r.status in (r.NEW, r.LATER)
    dept = catalog_name('work_dept', r.dept)
    st = ['Đã xong', OK] if done else {r.NEW: ['Mới gửi', BLUE], r.LATER: ['Để sau', WAIT], r.ACCEPTED: ['Đang làm', BLUE], r.REJECTED: ['Từ chối', BAD], r.WITHDRAWN: ['Đã rút', '']}[r.status]
    late, due = not done and r.status in (r.NEW, r.LATER, r.ACCEPTED), r.promise or r.need_by
    acts = []
    if mine:
        acts = (['edit'] if wait or r.status == r.REJECTED else []) + (['withdraw'] if wait else []) + (['reopen'] if r.status == r.FINISHED else []) + ['copy']
    if r.task_id:
        who = f'Marketing, việc {r.task.code}'
    else:
        who = r.worker.display_name if r.worker_id else ''
    return {'key': f'ask-{r.pk}', 'type': 'ask', 'id': r.pk, 'code': r.code, 'title': r.title, 'sub': f'{dept}{f", {r.kind}" if r.kind else ""}', 'qty': f'{"Quá hạn " if late and due < timezone.localdate() else "Trước "}{due:%d/%m}',
            **_who(r.created_by), 'clinic': _clinic(c, r.clinic_id), 'at': r.created_at, 'state': 'xong' if done else r.status, 'status': st, 'steps': [], 'worker': who, 'worker_id': r.worker_id, 'dept': r.dept,
            'reject': r.answer if r.status == r.REJECTED else '', 'urgent': r.urgent >= HURRY and late, 'acts': acts, 'docs': doc_links(r, c.request), 'need_by': r.need_by,
            'info': [['Gửi tới', f'{dept}{f", {r.kind}" if r.kind else ""}'], ['Mô tả', r.why], ['Cần trước', f'{r.need_by:%d/%m/%Y}'], ['Hẹn xong', f'{r.promise:%d/%m/%Y}' if r.promise else ''], ['Người làm', who],
                     ['Trả lời', r.answer if r.status in (r.LATER, r.ACCEPTED) else ''], ['Kết quả', r.result]],
            'form': {'dept': r.dept, 'kind': r.kind, 'title': r.title, 'why': r.why, 'need_by': r.need_by, 'hurry': r.urgent >= HURRY, 'clinic_id': r.clinic_id, 'docs': doc_links(r, c.request)} if mine else None}


_expenses = lambda: ExpenseRequest.objects.filter(is_deleted=False).select_related('requested_by', 'paid_by', 'advance_for', 'program', 'clinic').prefetch_related('approvals__approver', 'payouts__paid_by')
_asks = lambda: MktRequest.objects.select_related('created_by', 'worker', 'task')
_leaves = lambda: LeaveRequest.objects.select_related('user').prefetch_related('cancels')


def _clean(rows):
    for r in rows:
        r.pop('_one', None)
        r.pop('_obj', None)
        r['info'] = [x for x in r['info'] if x[1]]
    return rows


# ---- lưu ý cho người duyệt ----
def leave_notes(v, c):
    from apps.appointments.models import Appointment
    out, dept = [], dept_of(v.user)
    same = LeaveRequest.objects.filter(status__in=('pending', 'approved'), start_date__lte=v.end_date, end_date__gte=v.start_date, user__home_clinic=v.user.home_clinic_id).exclude(user=v.user).select_related('user')
    names = [f'{x.user.display_name} ({span(x.start_date, x.end_date)}{", chờ duyệt" if x.status == "pending" else ""})' for x in same if dept and dept_of(x.user) == dept]
    if names:
        out.append('Cùng bộ phận cũng nghỉ: ' + ', '.join(names[:4]) + (f' và {len(names) - 4} người' if len(names) > 4 else ''))
    mid, rows = time.fromisoformat(get_setting('mkt.work_am')[1]), []
    for a in Appointment.objects.filter(Q(doctor=v.user) | Q(bs_dieu_tri=v.user) | Q(ktv=v.user), status__in=('pending', 'confirmed'), scheduled_at__date__range=(v.start_date, v.end_date)).select_related('customer').order_by('scheduled_at'):
        at = timezone.localtime(a.scheduled_at)
        if v.duration_type == 'full_day' or (v.duration_type == 'half_morning' and at.time() < mid) or (v.duration_type == 'half_afternoon' and at.time() >= mid) \
                or (v.duration_type == 'hourly' and v.start_time and v.start_time <= at.time() < v.end_time):
            rows.append(f'{at:%H:%M %d/%m}' + (f' {a.customer.full_name}' if scope(c.user, 'appointments.read') == 'all' else ''))
    if rows:
        out.append(f'{len(rows)} lịch hẹn cần đổi người hoặc dời: ' + ', '.join(rows[:4]) + ('…' if len(rows) > 4 else ''))
    if v.duration_type != 'hourly':
        n = TaskStep.objects.filter(assignee=v.user, task__status__in=ContentTask.OPEN, done_at__isnull=True, end__date__range=(v.start_date, v.end_date)).count()
        if n:
            out.append(f'{n} việc Marketing có hạn trong ngày nghỉ' + (', duyệt xong tự xếp lại' if get_setting('work.leave_off') and get_setting('mkt.holiday') else ''))
    return out


def _to_approve(c, notes=True):
    """Đơn mình ký được. turn: đúng lượt mình; không phải thì là duyệt thay (Chủ doanh nghiệp, Quản lý)."""
    u, out = c.user, []

    def add(row, step, requester, clinic_id, text=(), link=None):
        row.update(turn=c.turn(step['role'], requester, clinic_id), waiting=step['label'], notes=list(text), link=link, acts=[] if link else ['approve', 'reject'], bulk=row['type'] in ('leave', 'cancel', 'shift'))
        out.append(row)
    for v in _leaves().filter(status='pending'):
        if duyet.can_approve(u, v, 'leave'):
            add(leave_row(v, c), duyet.current_step(v, 'leave'), v.user, v.clinic_id, leave_notes(v, c) if notes else ())
    for x in LeaveCancel.objects.filter(status='pending').select_related('user', 'leave'):
        if duyet.can_approve(u, x, 'leave'):
            add(cancel_row(x, c), duyet.current_step(x, 'leave'), x.user, x.clinic_id)
    for r in shift_rows(ShiftAssignment.objects.filter(status='pending'), c):
        a = r['_one']
        if duyet.can_approve(u, a, 'leave'):
            add(r, duyet.current_step(a, 'leave'), a.user, a.clinic_id)
    for e in _expenses().filter(status='cho_duyet'):
        cur = next((a for a in e.approvals.all() if a.status == 'cho'), None)
        if ex._can_act(u, e, cur):
            text = budget.note(e) if notes and budget.kind_of(e.category) else ''
            if text and not budget.can_see(u):
                text = text if text.startswith('Tháng') else ''
            add(expense_row(e, c), {'role': cur.role, 'label': cur.label}, e.requested_by, e.clinic_id, [text] if text else ())
    base = lambda key, pk, code, title, qty, o, at, steps: {'key': f'{key}-{pk}', 'type': key, 'id': pk, 'code': code, 'title': title, 'sub': '', 'qty': qty, **_who(o.user), 'clinic': _clinic(c, o.clinic_id), 'at': at, 'state': 'pending',
                                                           'status': ['Chờ duyệt', WAIT], 'steps': _steps(steps), 'reject': '', 'info': [], 'form': None}
    for r in Refund.objects.filter(status='pending').select_related('user', 'customer'):
        if duyet.can_approve(u, r, 'refund'):
            add(base('refund', r.pk, r.code, f'Hoàn tiền {r.customer.full_name}', money(r.amount), r, r.created_at, duyet.steps_of(r, 'refund')), duyet.current_step(r, 'refund'), r.user, r.clinic_id, link='/ketoan?tab=hoantien')
    for a in SessionAdjustment.objects.filter(status='pending').select_related('user', 'course__service', 'course__customer'):
        if duyet.can_approve(u, a, 'session'):
            add(base('session', a.pk, a.code, f'{"Gia hạn gói" if a.new_expiry else "Điều chỉnh buổi"} {a.course.customer.full_name}, {a.course.service.name}', a.what, a, a.created_at, duyet.steps_of(a, 'session')),
                duyet.current_step(a, 'session'), a.user, a.clinic_id, link=f'/customers/{a.course.customer_id}')
    for o in ComplaintOffer.objects.filter(status='pending', kind='giam', complaint__deleted_at__isnull=True).select_related('user', 'complaint__customer'):
        if duyet.can_approve(u, o, 'complaint'):
            r = base('complaint', o.pk, o.complaint.code, f'Giảm giá đền bù {o.complaint.customer.full_name}', money(o.amount), o, o.created_at, duyet.steps_of(o, 'complaint'))
            r['info'] = [['Khách nói', o.complaint.content[:300]], ['Ghi chú', o.note]]
            add(r, duyet.current_step(o, 'complaint'), o.user, o.clinic_id)
    for e in StockEntry.objects.filter(status='pending', is_deleted=False).select_related('created_by', 'supplier').prefetch_related('lines__product'):
        if duyet.can_approve(u, e, 'stock'):
            r = base('stock', e.pk, e.entry_no, e.get_kind_display() + (f' {e.supplier.name}' if e.supplier_id else ''), money(e.total_cost) if can(u, 'inventory.cost') else '', e, e.created_at, duyet.steps_of(e, 'stock'))
            r['info'] = [['Hàng', stock_what(e)], ['Lý do', catalog_name('stock_scrap', e.reason)], ['Ghi chú', e.note]]
            add(r, duyet.current_step(e, 'stock'), e.user, e.clinic_id)
    for k in StockCount.objects.filter(status='pending').select_related('user').prefetch_related('lines'):
        if duyet.can_approve(u, k, 'stock'):
            wrong = sum(x.counted != x.system for x in k.lines.all())
            add(base('count', k.pk, k.code, 'Kiểm kho lệch', f'{wrong} dòng', k, k.created_at, duyet.steps_of(k, 'stock')), duyet.current_step(k, 'stock'), k.user, k.clinic_id, link=f'/ketoan?tab=kiem&phieu={k.pk}')
    for p in Plan.objects.filter(status=Plan.PENDING).select_related('user'):
        if duyet.can_approve(u, p, 'mkt_plan'):
            add(base('plan', p.pk, f'KH {p.month:%m/%Y}', f'Kế hoạch marketing tháng {p.month:%m/%Y}, bản {p.version}', '', p, p.submitted_at or p.updated_at, duyet.steps_of(p, 'mkt_plan')),
                duyet.current_step(p, 'mkt_plan'), p.user, None, link=f'/marketing?tab=kehoach&thang={p.month:%Y-%m}')
    return sorted(out, key=lambda r: (not r['turn'], r['at']))


def _to_pay(c):
    if not can(c.user, 'expense.pay'):
        return []
    out = []
    for e in _expenses().filter(status='da_duyet'):
        r, mine = expense_row(e, c), ex._paid_by_signer(c.user, e)
        r.update(acts=[] if mine or e.is_installment else ['pay'], notes=[ex.SIGNER_PAYS] if mine else ['Mua trả góp: ghi chi từng kỳ'] if e.is_installment else [], link='/ketoan?tab=chi' if e.is_installment else None, turn=not mine)
        out.append(r)
    return out


def _to_do(c):
    """Việc bộ phận khác nhờ: chưa ai nhận, hoặc đang làm mà mình là người làm hay người nhận việc."""
    out, boss = [], can(c.user, 'mkt.manage')
    for r in _asks().filter(Q(status__in=(MktRequest.NEW, MktRequest.ACCEPTED)), task__isnull=True):
        if r.dept == MktRequest.MKT:
            take = r.status == MktRequest.NEW and any(u.pk == c.user.pk for u in receivers('mkt', c.people)) and boss
            acts, link = [], f'/marketing?tab=yeucau&nhan={r.pk}'
        else:
            take = any(u.pk == c.user.pk for u in receivers(r.dept, c.people))
            acts, link = ['take', 'reject'] if r.status == MktRequest.NEW else ['done'] + (['give'] if can_take(c.user, r, c.people) else []), None
        if take or r.worker_id == c.user.pk:
            row = ask_row(r, c)
            row.update(acts=acts, link=link, turn=r.status == MktRequest.NEW or r.worker_id == c.user.pk, notes=[])
            out.append(row)
    return sorted(out, key=lambda r: (not r.get('urgent'), r['need_by']))


def gets_asks(c):
    return any(any(u.pk == c.user.pk for u in receivers(i.code, c.people)) for i in _depts()) or MktRequest.objects.filter(worker=c.user).exists()


def _depts():
    from apps.cauhinh.services import catalog_items
    return [i for i in catalog_items('work_dept') if i.is_active]


# ---- API ----
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mine_view(request):
    """Đơn mình gửi. ?from=&to= theo ngày gửi; đơn chưa xong luôn trả về."""
    c, (first, last) = Ctx(request), bounds(request.query_params)
    u, when = c.user, Q()
    if first:
        when &= Q(created_at__date__gte=first)
    if last:
        when &= Q(created_at__date__lte=last)
    open_ = lambda **k: when | Q(**k) if when else when
    rows = [leave_row(v, c) for v in _leaves().filter(open_(status='pending'), user=u)[:LIMIT]]
    rows += [cancel_row(x, c) for x in LeaveCancel.objects.filter(open_(status='pending'), user=u).select_related('user', 'leave')[:LIMIT]]
    rows += shift_rows(ShiftAssignment.objects.filter(open_(status='pending'), user=u), c)
    rows += [expense_row(e, c) for e in _expenses().filter(open_(status__in=('cho_duyet', 'da_duyet')), requested_by=u)[:LIMIT]]
    rows += [ask_row(r, c) for r in _asks().filter(open_(status__in=(MktRequest.NEW, MktRequest.LATER, MktRequest.ACCEPTED)), created_by=u)[:LIMIT]]
    return Response(_clean(sorted(rows, key=lambda r: r['at'], reverse=True)))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def todo_view(request):
    c = Ctx(request)
    return Response({'approve': _clean(_to_approve(c)), 'pay': _clean(_to_pay(c)), 'asks': _clean(_to_do(c)), **_tabs(c)})


def _tabs(c):
    from apps.duyet.registry import FLOWS
    return {'can_approve': any(duyet.is_approver(c.user, f) for f in FLOWS), 'can_pay': can(c.user, 'expense.pay'), 'can_take': gets_asks(c)}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def count_view(request):
    """Số việc đúng lượt mình, để hiện chấm đỏ. Màn nào mở phần mềm cũng gọi nên nhân tiện báo ngày nghỉ sắp tới."""
    from .holidays import tell_soon
    tell_soon()
    c = Ctx(request)
    rows = _to_approve(c, notes=False) + _to_pay(c) + _to_do(c)
    return Response({'count': sum(r['turn'] for r in rows), **_tabs(c)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def done_view(request):
    """Đơn mình đã duyệt, từ chối, ghi chi, làm xong. ?from=&to= theo ngày mình xử lý."""
    c, (first, last) = Ctx(request), bounds(request.query_params)
    u, out = c.user, []

    def inside(at):
        at = datetime.fromisoformat(at) if isinstance(at, str) else at
        day = timezone.localtime(at).date() if isinstance(at, datetime) else at
        return day and (not first or day >= first) and (not last or day <= last)

    def mine(steps):
        return next((s['at'] for s in reversed(steps) if s.get('by') == u.pk and s.get('at')), None)
    late = Q(created_at__date__lte=last) if last else Q()
    for v in _leaves().filter(late).exclude(status='withdrawn')[:2000]:
        if mine(v.steps) and inside(mine(v.steps)):
            out.append((mine(v.steps), leave_row(v, c)))
    for x in LeaveCancel.objects.filter(late).select_related('user', 'leave')[:2000]:
        if mine(x.steps) and inside(mine(x.steps)):
            out.append((mine(x.steps), cancel_row(x, c)))
    for r in shift_rows(ShiftAssignment.objects.filter(late).exclude(status='withdrawn'), c):
        at = mine(r['_one'].steps)
        if at and inside(at):
            out.append((at, r))
    for e in _expenses().filter(Q(approvals__approver=u) | Q(paid_by=u)).distinct():
        at = next((a.acted_at for a in e.approvals.all() if a.approver_id == u.pk), None) or timezone.make_aware(datetime.combine(e.paid_at or timezone.localdate(), time(12)))
        if inside(at):
            out.append((at.isoformat(), expense_row(e, c)))
    for r in _asks().filter(late, status__in=(MktRequest.FINISHED, MktRequest.REJECTED)):
        if r.worker_id == u.pk or can_take(u, r, c.people) and u.role != OWNER:
            if inside(r.done_at or r.created_at):
                out.append(((r.done_at or r.created_at).isoformat(), ask_row(r, c)))
    out.sort(key=lambda x: str(x[0]), reverse=True)
    rows = [{**r, 'acts': [], 'form': None} for _, r in out[:LIMIT]]
    return Response(_clean(rows))
