"""Gọi khách: việc hôm nay, ghi kết quả, hẹn gọi lại, chia data. Dùng chung cho Tele, Sale, CSKH.

Mọi con số (mấy phút, mấy lần, giờ gọi) nằm ở Cài đặt > Gọi khách, hẹn gọi lại. Kết quả gọi và bước tiếp theo là danh mục
call_result, call_next: phần mềm chỉ dựa vào ô 'kind' của từng mục, không dựa vào tên."""
import time as clock
from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Case, CharField, Exists, F, OuterRef, Q, Subquery, Value, When
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import log
from apps.cauhinh.services import catalog_items, catalog_name, codes_with, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import DEPARTMENTS, can, customer_in_scope, scope

from .models import CallBack, CallHistory, Customer, CustomerNote

PERM = {'tele': 'leads.call', 'sale': 'sale.call', 'cskh': 'care.call'}
ROLES = {f: roles for f, roles in DEPARTMENTS.values()}
CHANNEL = {'tele': 'khai_thac', 'sale': 'khai_thac', 'cskh': 'cham_soc'}
AFTER_SALE = ('cho_phan_cskh', 'dang_cham_soc')          # khách đã mua: kết quả gọi không kéo trạng thái data lùi lại
CAP = 200


def fail(text):
    raise ValidationError({'detail': text})


def dept_of(value):
    if value not in PERM:
        fail('Chọn bộ phận Tele, Sale hoặc CSKH.')
    return value


# ---- giờ gọi ----
def _window(day):
    lo, hi = get_setting('call.hours')
    tz = timezone.get_current_timezone()
    end = datetime.combine(day, time(hi), tz) if hi < 24 else datetime.combine(day + timedelta(days=1), time(0), tz)
    return datetime.combine(day, time(lo), tz), end


def minutes_between(a, b):
    """Số phút trong giờ gọi từ a tới b. Số về đêm thì tính từ lúc bắt đầu gọi sáng hôm sau."""
    if b <= a:
        return 0
    a, b, total = timezone.localtime(a), timezone.localtime(b), 0
    day = a.date()
    if (b.date() - day).days > 60:                       # để quá lâu thì con số chính xác không còn ý nghĩa
        return 60 * int((_window(day)[1] - _window(day)[0]).total_seconds() // 60)
    while day <= b.date():
        s, e = _window(day)
        total += max(0, (min(b, e) - max(a, s)).total_seconds())
        day += timedelta(days=1)
    return int(total // 60)


def in_hours(at):
    """Giờ gọi gần nhất, không sớm hơn at."""
    at = timezone.localtime(at)
    s, e = _window(at.date())
    return s if at < s else at if at < e else _window(at.date() + timedelta(days=1))[0]


def tomorrow():
    return _window(timezone.localdate() + timedelta(days=1))[0]


# ---- hẹn gọi lại ----
def open_callbacks(dept=None):
    """Hẹn gọi chưa xong. Khách đã đặt được lịch sau khi hẹn thì hẹn đó coi như xong; lịch bị huỷ thì hẹn hiện lại."""
    from apps.appointments.models import Appointment
    booked = Appointment.objects.filter(customer=OuterRef('customer'), created_at__gt=OuterRef('created_at')).exclude(status='cancelled')
    qs = CallBack.objects.filter(done_at__isnull=True, customer__is_deleted=False).exclude(Exists(booked))
    return qs.filter(dept=dept) if dept else qs


def set_callback(customer, dept, at, user, note='', auto=False):
    close_callbacks(customer, dept)
    return CallBack.objects.create(customer=customer, dept=dept, due_at=at, note=note[:300], auto=auto, created_by=user)


def close_callbacks(customer, dept=None):
    qs = CallBack.objects.filter(customer=customer, done_at__isnull=True)
    (qs.filter(dept=dept) if dept else qs).update(done_at=timezone.now())


# ---- bước bán hàng ----
def with_step(qs):
    """Gắn 'step': mua (đã mua) · don (có đơn chờ duyệt, nháp, bị trả) · cc (tư vấn chưa chốt) · cho (sắp tư vấn) · '' """
    from apps.appointments.models import Appointment
    from apps.contracts.models import Contract
    mine = Appointment.objects.filter(customer=OuterRef('pk'))
    return qs.annotate(
        _visit=Subquery(mine.exclude(status__in=('cancelled', 'pending')).order_by('-scheduled_at').values('status')[:1]),
        _order=Exists(Contract.objects.filter(customer=OuterRef('pk'), is_deleted=False, approval_status__in=('draft', 'pending_kt', 'rejected'))),
        _ahead=Exists(mine.filter(status__in=('pending', 'confirmed', 'waiting_consult', 'consulting'), scheduled_at__date__gte=timezone.localdate())),
    ).annotate(step=Case(
        When(is_customer=True, then=Value('mua')), When(_order=True, then=Value('don')), When(_ahead=True, then=Value('cho')),
        When(_visit='chua_chot', then=Value('cc')), default=Value(''), output_field=CharField()))


SALE_SEES = Q(is_customer=True) | Q(sale__isnull=False) | ~Q(step='')


def unsold_reason(customer):
    a = customer.appointments.filter(status='chua_chot').select_related('end_reason').order_by('-scheduled_at').first()
    return ', '.join(x for x in (a.end_reason.name if a.end_reason else '', a.cancel_note) if x) if a else ''


# ---- khách của ai ----
def visible(user, dept, who=None):
    """Khách bộ phận này phải gọi, theo phạm vi quyền."""
    sc = scope(user, PERM[dept])
    if sc is None:
        raise PermissionDenied('Bạn không có quyền gọi khách của bộ phận này.')
    qs = Customer.objects.filter(is_deleted=False).select_related('tele', 'sale', 'cskh', 'program')
    if sc == 'mine':
        return qs.filter(**{dept: user})
    if sc == 'team':
        qs = qs.filter(Q(**{f'{dept}__role__in': ROLES[dept]}) | Q(**{f'{dept}__isnull': True}))
    return qs.filter(**{dept: who}) if who else qs


def _get(user, dept, pk):
    c = Customer.objects.filter(pk=pk, is_deleted=False).select_related('tele', 'sale', 'cskh', 'program').first() if str(pk or '').isdigit() else None
    if c is None or scope(user, PERM[dept]) is None or not customer_in_scope(user, c, scope(user, PERM[dept])):
        raise PermissionDenied('Khách này không nằm trong phạm vi gọi của bạn.')
    return c


# ---- việc hôm nay ----
def start_of(c):
    """Lúc Tele hiện tại bắt đầu giữ số này."""
    return max(c.tele_at or c.created_at, c.created_at)


def brief(c, dept, why='', hen=None, **more):
    name = lambda u: u.display_name if u else ''      # noqa: E731
    return {'id': c.pk, 'name': c.full_name, 'phone': c.phone, 'data_type': c.data_type, 'source': c.get_source_display(), 'program': c.program.name if c.program else '',
            'province': c.province, 'group': c.customer_group, 'created_at': c.created_at, 'tele': name(c.tele), 'sale': name(c.sale), 'cskh': name(c.cskh),
            'owner': getattr(c, f'{dept}_id'), 'interest': [s.name for s in c.services_interest.all()], 'why': why,
            'due': hen and {'at': hen.due_at, 'note': hen.note, 'auto': hen.auto}, **more}


HOT = {'nong': 0, 'am': 1}


def _hot(c):
    return HOT.get(c.data_type, 2)


def work(user, dept, who=None):
    """[{key, label, tone, items}] theo thứ tự phải làm."""
    base, now, today = visible(user, dept, who).prefetch_related('services_interest'), timezone.now(), timezone.localdate()
    hen = {b.customer_id: b for b in open_callbacks(dept).filter(customer__in=base.order_by().values('pk')).order_by('due_at')}
    due = {k: b for k, b in hen.items() if timezone.localtime(b.due_at).date() <= today}
    by = {c.pk: c for c in base.filter(pk__in=due)} if due else {}
    calls = [(b, by[k]) for k, b in due.items() if k in by]
    late = [brief(c, dept, hen=b) for b, c in calls if b.due_at <= now]
    soon = [brief(c, dept, hen=b) for b, c in calls if b.due_at > now]
    out = [('tre', 'Đã tới giờ gọi lại', 'rd', late)]
    if dept == 'tele':
        out = _tele(base, hen, now) + [('tre', 'Đã tới giờ gọi lại', 'rd', late), ('nay', 'Hẹn gọi trong hôm nay', 'wa', soon)]
        order = ['qua', 'tre', 'chua', 'moi', 'nay', 'cu']
        out.sort(key=lambda g: order.index(g[0]))
    elif dept == 'sale':
        out += _sale(base, hen, user, who, now) + [('nay', 'Hẹn gọi trong hôm nay', 'wa', soon)]
    else:
        care = _cskh(base, hen, now)
        out = care[:3] + out + care[3:] + [('nay', 'Hẹn gọi trong hôm nay', 'wa', soon)]
    seen, groups = set(), []
    for k, label, tone, items in out:                                # một khách chỉ đứng ở nhóm gấp nhất
        items = [x for x in items if x['id'] not in seen]
        seen |= {x['id'] for x in items}
        if items:
            groups.append({'key': k, 'label': label, 'tone': tone, 'count': len(items), 'items': items[:CAP]})
    return groups


def _tele(base, hen, now):
    queue = [x for x in codes_with('lead_status', 'queue')]
    first, limit = get_setting('lead.first_minutes'), get_setting('lead.late_hours') * 60
    late, new, free, old = [], [], [], []
    for c in sorted(base.filter(status__in=queue, is_customer=False), key=lambda c: (_hot(c), c.created_at)):
        if c.pk in hen:
            continue
        if c.tele_id is None and c.sale_id:                       # Sale đang lo rồi
            continue
        if c.tele_id is None:
            free.append(brief(c, 'tele', minutes=minutes_between(c.created_at, now)))
        elif c.status == 'chua_goi':
            m = minutes_between(start_of(c), now)
            (late if limit and m >= limit else new).append(brief(c, 'tele', minutes=m, over=m > first))
        else:
            old.append(brief(c, 'tele', c.get_status_display()))
    return [('qua', f'Quá {limit // 60} giờ chưa gọi', 'rd', late), ('chua', 'Chưa giao Tele', 'vi', free), ('moi', 'Data mới, chưa gọi lần nào', 'bl', new),
            ('cu', 'Đang theo, chưa hẹn giờ gọi', '', old)]


def _recent(dept, base, days, now):
    """Khách bộ phận này đã gọi trong mấy ngày gần đây."""
    return set(CallHistory.objects.filter(dept=dept, called_at__gte=now - timedelta(days=days), customer__in=base.order_by().values('pk')).values_list('customer_id', flat=True))


def _sale(base, hen, user, who, now):
    from apps.appointments.models import Appointment
    from apps.contracts.models import Contract
    today, me = timezone.localdate(), who or (user if scope(user, PERM['sale']) == 'mine' else None)
    sees = Q(customer__in=base.order_by().values('pk'))
    visits = Appointment.objects.filter(sees | Q(sale=me) if me else sees, scheduled_at__date=today, visit_type='tu_van',
                                        status__in=('pending', 'confirmed', 'waiting_consult', 'consulting'), customer__is_deleted=False).select_related('customer', 'customer__tele', 'customer__sale', 'customer__cskh', 'customer__program').order_by('scheduled_at')
    soon = list({a.customer_id: brief(a.customer, 'sale', f'Hẹn tư vấn {timezone.localtime(a.scheduled_at):%H:%M} hôm nay') for a in visits}.values())
    busy = _recent('sale', base, get_setting('sale.unsold_days'), now)
    lost = CallHistory.objects.filter(customer=OuterRef('pk'), dept='sale', next_kind='lost')
    last = Appointment.objects.filter(customer=OuterRef('pk'), status='chua_chot').order_by('-scheduled_at').values('scheduled_at')[:1]
    cc = with_step(base).filter(step='cc').annotate(at=Subquery(last)).exclude(Exists(lost.filter(called_at__gt=OuterRef('at')))).order_by('at')
    unsold = [brief(c, 'sale', f'Tư vấn {(today - timezone.localtime(c.at).date()).days} ngày trước', reason=unsold_reason(c)) for c in cc if c.pk not in hen and c.pk not in busy]
    names = {'draft': 'Đơn nháp, chưa gửi duyệt', 'pending_kt': 'Đơn chờ kế toán duyệt', 'rejected': 'Đơn bị trả lại'}
    orders = Contract.objects.filter(is_deleted=False, approval_status__in=names).select_related('customer', 'customer__tele', 'customer__sale', 'customer__cskh', 'customer__program').order_by('-created_at')
    orders = orders.filter(Q(created_by=me) | Q(nguoi_ban=me)) if me else orders.filter(sees)
    order = list({o.customer_id: brief(o.customer, 'sale', f'{names[o.approval_status]} {o.contract_no}') for o in reversed(orders[:CAP])}.values())[::-1]
    return [('cho', 'Sắp tư vấn hôm nay', 'bl', soon), ('cc', 'Chưa chốt, lâu chưa ai gọi', 'wa', unsold), ('don', 'Đơn nháp, chờ duyệt, bị trả lại', 'vi', order)]


CARE = [('gap', 'Phản ứng, khiếu nại', 'rd', ('complaint', 'react')), ('hoi', 'Hỏi lại sau khiếu nại', 'vi', ('again',)), ('lo', 'Lỡ hẹn', 'rd', ('missed',)), ('tham', 'Hỏi thăm sau buổi', 'bl', ('care', 'review')),
        ('lich', 'Nhắc đặt lịch', 'wa', ('book', 'callback', 'winback')), ('han', 'Gói sắp hết hạn', 'rd', ('expire',)), ('roi', 'Nguy cơ rơi', 'rd', ('risk',)), ('het', 'Sắp hết gói', 'vi', ('low',))]
CARE_TEXT = {'complaint': 'Xử lý khiếu nại gấp', 'react': 'Hỏi phản ứng sau khi làm', 'missed': 'Lỡ hẹn, gọi lại', 'review': 'Hỏi đánh giá, mời mua tiếp', 'book': 'Nhắc đặt lịch',
             'callback': 'Gọi theo hẹn', 'winback': 'Mời quay lại làm tiếp', 'care': 'Hỏi thăm sau buổi', 'risk': 'Nguy cơ rơi, lâu chưa đến', 'low': 'Sắp hết gói', 'expire': 'Gói sắp hết hạn'}


def care_of(c, today=None):
    """(loại việc, chữ hiện ở danh sách)"""
    from . import care
    f = care.compute_care_flag(c, today)
    k = 'react' if f['label'] == 'Hoi phan ung sau khi lam' else f['kind']
    t, p = f.get('touch'), f.get('pack')
    if p:
        return k, f'{p["name"]} {"đã hết hạn" if p["expired"] else "hết hạn"} {p["until"]:%d/%m}, còn {p["left"]} buổi'
    return k, f'{"Hỏi đánh giá, mời mua tiếp" if k == "review" else "Hỏi thăm"}, mốc {t["name"]}' + ({'tin': ', nhắn tin', 'lich': ', nhắc đặt lịch'}.get(t['way'], '')) if t else CARE_TEXT.get(k, '')


def care_kind(c, today=None):
    return care_of(c, today)[0]


def _cskh(base, hen, now):
    from . import complaints
    today, busy, got = timezone.localdate(), _recent('cskh', base, get_setting('care.again_days'), now), {}
    called = set(CallHistory.objects.filter(dept='cskh', called_at__date=today).values_list('customer_id', flat=True))
    live = {c.customer_id: c for c in complaints.Complaint.objects.filter(kind='khieu_nai', deleted_at__isnull=True, customer__isnull=False).exclude(status='xong').order_by('pk')}
    again = {c.customer_id: c for c in complaints.to_follow().filter(customer__isnull=False).order_by('pk')}
    for c in base.filter(is_customer=True):
        if c.pk in hen:
            continue
        k, why = care_of(c, today)
        if c.pk in called:
            continue
        if c.pk in again and k != 'complaint':
            k, why = 'again', f'{again[c.pk].code} đã xong, hỏi lại khách'
        elif c.pk in busy and k not in ('complaint', 'react', 'care', 'review'):        # vừa gọi rồi thì để yên vài hôm; việc gấp, mốc hỏi thăm vẫn nhắc
            continue
        if k == 'complaint' and c.pk in live:
            x = live[c.pk]
            why = f'Khiếu nại {x.code}' + (f', hạn {timezone.localtime(x.due_at):%d/%m}' if x.due_at else '')
        got.setdefault(k, []).append(brief(c, 'cskh', why))
    return [(key, label, tone, [x for k in kinds for x in got.get(k, [])]) for key, label, tone, kinds in CARE]


# ---- chi tiết một khách ----
def misses(customer, dept):
    """Số lần gọi hụt liên tiếp gần nhất."""
    n = 0
    for k in customer.calls.filter(dept=dept).order_by('-called_at', '-pk').values_list('kind', flat=True)[:50]:
        if k != 'miss':
            break
        n += 1
    return n


def detail(user, dept, pk):
    from apps.contracts import money
    c = _get(user, dept, pk)
    today = timezone.localdate()
    ahead = c.appointments.filter(scheduled_at__date__gte=today).exclude(status__in=('cancelled', 'done', 'chua_chot')).order_by('scheduled_at').first()
    done = c.appointments.filter(status='done').order_by('-scheduled_at').first()
    courses = list(c.treatment_courses.filter(is_deleted=False))
    total, left = sum(int(x.so_buoi or 0) for x in courses), sum(x.con_lai for x in courses)
    sees_debt = customer_in_scope(user, c, scope(user, 'customers.view_debt'))
    hen = open_callbacks(dept).filter(customer=c).first()
    react = c.appointments.filter(status='done').exclude(reaction='').order_by('-scheduled_at').first() if dept == 'cskh' else None
    line = msg = kn = None
    if dept == 'cskh':
        from . import care, complaints
        line = care.timeline(c)
        if line:
            msg = care.message_for(c, next((t for t in line['touches'] if t['state'] == 'nay'), None), line['service'], line['date'])
        x = c.complaints.filter(kind='khieu_nai', deleted_at__isnull=True).exclude(status='xong').order_by('-pk').first() or complaints.to_follow([c.pk]).first()
        kn = x and {'id': x.pk, 'code': x.code, 'open': x.status != 'xong', 'content': x.content[:200], 'result': x.result[:200]}
    calls = [{'id': x.pk, 'who': x.tele.display_name if x.tele else '', 'dept': x.dept, 'at': x.called_at, 'number': x.call_number, 'result': name_of('call_result', x.result),
              'next': name_of('call_next', x.consult_result), 'kind': x.kind, 'notes': x.notes, 'reason': catalog_name('lost_reason', x.reason) if x.reason else ''}
             for x in c.calls.select_related('tele').order_by('-called_at', '-pk')[:30]] if can(user, 'notes.consult') else []
    return {**brief(c, dept, hen=hen), 'number': c.calls.filter(dept=dept).count() + 1, 'misses': misses(c, dept), 'status': c.get_status_display(),
            'next_visit': ahead and {'id': ahead.pk, 'at': ahead.scheduled_at}, 'last_visit': done and done.scheduled_at,
            'sessions': [total - left, total] if total else None, 'courses': [x.pk for x in courses if x.buoi_con_lai > 0], 'interest_ids': [s.pk for s in c.services_interest.all()],
            'debt': money.totals(money.customer_orders(c))['debt'] if sees_debt and c.is_customer else None,
            'reason': unsold_reason(c) if not c.is_customer else '', 'care': care_of(c)[1] if dept == 'cskh' and c.is_customer else '',
            'reaction': react.reaction if react else '', 'is_customer': c.is_customer, 'calls': calls, 'timeline': line, 'message': msg, 'complaint': kn}


def name_of(kind, code):
    """Tên kết quả gọi. Cuộc gọi cũ ghi bằng trạng thái data nên tìm thêm ở đó."""
    if not code:
        return ''
    name = catalog_name(kind, code)
    return name if name != code else catalog_name('lead_status', code)


# ---- ghi kết quả ----
def _item(kind, code, dept):
    i = next((x for x in catalog_items(kind) if x.code == code and x.is_active and dept in x.data.get('depts', [])), None)
    if i is None:
        fail('Chọn kết quả gọi.' if kind == 'call_result' else 'Chọn bước tiếp theo.')
    return i


def _when(raw):
    from django.utils.dateparse import parse_datetime
    try:
        at = parse_datetime(str(raw or ''))
    except ValueError:
        at = None
    if at is None:
        fail('Chọn giờ gọi lại.')
    at = timezone.make_aware(at) if timezone.is_naive(at) else at
    if at <= timezone.now():
        fail('Giờ gọi lại phải ở phía trước.')
    if at > timezone.now() + timedelta(days=366):
        fail('Giờ gọi lại xa quá một năm.')
    return at


ISSUES = {'khieu_nai': 'Ghi khiếu nại', 'bac_si': 'Nhờ bác sĩ gọi lại', 'hen': 'Hẹn hỏi lại ngày mai'}


@transaction.atomic
def save_call(user, data):
    dept, now, notes = dept_of(data.get('dept')), timezone.now(), str(data.get('notes') or '').strip()[:2000]
    c = _get(user, dept, data.get('customer_id'))
    Customer.objects.filter(pk=c.pk).update(updated_at=now)          # giữ chỗ ghi ngay từ đầu
    res = _item('call_result', data.get('result'), dept)
    kind, step, at, reason, issue, auto, doctor = res.data['kind'], None, None, '', '', False, None
    if kind == 'return':
        fail('Xin hoàn số thì gửi ở form Hoàn số.')
    if kind == 'talk':
        step = _item('call_next', data.get('next'), dept)
        if step.data['kind'] == 'again':
            at = _when(data.get('again_at'))
        if step.data['kind'] == 'lost':
            reason = data.get('reason') or ''
            if not any(x.code == reason and x.is_active for x in catalog_items('lost_reason')):
                fail('Chọn lý do.')
    if kind == 'issue':
        issue = data.get('issue')
        if issue not in ISSUES:
            fail('Chọn cách xử lý.')
        if not notes:
            fail('Ghi lại khách gặp vấn đề gì.')
        at = tomorrow()
        if issue == 'bac_si':
            a = c.appointments.filter(status='done').order_by('-scheduled_at').first()
            doctor = a and (a.bs_dieu_tri or a.doctor)
            if not doctor:
                fail('Khách chưa có bác sĩ điều trị. Chọn cách xử lý khác.')
    status = ''
    if kind == 'miss':
        n, most = misses(c, dept) + 1, get_setting('care.max_miss' if dept == 'cskh' else 'call.max_miss')
        if most and n >= most:
            status = 'khong_ll'
        else:
            at, auto = tomorrow() if dept == 'cskh' else in_hours(now + timedelta(minutes=get_setting('call.retry_minutes'))), True
    status = status or (step.data.get('status') if step else '') or res.data.get('status') or 'da_goi'
    first = dept == 'tele' and not c.calls.filter(dept='tele', called_at__gte=start_of(c)).exists()
    call = CallHistory.objects.create(customer=c, tele=user, dept=dept, call_number=c.calls.filter(dept=dept).count() + 1, result=res.code, kind=kind,
                                      consult_result=step.code if step else issue, next_kind=step.data['kind'] if step else '', reason=reason, notes=notes,
                                      wait_minutes=minutes_between(start_of(c), now) if first else None)
    fields = []
    if dept == 'tele':
        c.call_count += 1
        fields.append('call_count')
        if not c.is_customer and c.status not in AFTER_SALE:
            c.status = status
            fields.append('status')
    if fields:
        c.save(update_fields=[*fields, 'updated_at'])
    said = f'{call.call_number}: {res.name}' + (f', {(step.name if step else ISSUES[issue]).lower()}' if step or issue else '') + (f' ({catalog_name("lost_reason", reason).lower()})' if reason else '')
    if kind in ('talk', 'issue') or notes:
        # chăm sóc: chỉ khi nói chuyện được mới tính là đã hỏi thăm, gọi hụt thì ghi ở kênh nội bộ
        CustomerNote.objects.create(customer=c, author=user, channel=CHANNEL[dept] if dept != 'cskh' or kind != 'miss' else 'noi_bo', content=f'Gọi lần {said}.' + (f' {notes}' if notes else ''))
    if at:
        set_callback(c, dept, at, user, note=notes or (f'Không nghe lần {misses(c, dept)}' if auto else ''), auto=auto)
    else:
        close_callbacks(c, dept)
    complaint = None
    if dept == 'cskh':
        from . import complaints
        if kind in ('talk', 'issue') or status == 'khong_ll':
            complaints.followed(c, user, notes or res.name.lower())
        if issue == 'khieu_nai':
            complaint = complaints.from_call(user, c, notes)
    if doctor:
        transaction.on_commit(lambda: notify_event('care_doctor', f'Nhờ gọi lại cho khách {c.full_name}', body=notes, data={'customer_id': c.pk}, people=[doctor]))
    return {'id': call.pk, 'due_at': at, 'auto': auto, 'gave_up': status == 'khong_ll', 'complaint': complaint and complaint.pk, 'status': c.get_status_display()}


# ---- chia, thu hồi ----
def staff(dept):
    from django.contrib.auth import get_user_model
    return get_user_model().objects.filter(role__in=ROLES[dept], is_active=True, is_slot=False).order_by('first_name', 'pk')


def _split(rows, dept, people):
    """[(khách, người nhận)]: chia đều, data nóng chia trước, không trả lại cho người đang giữ."""
    got = {p.pk: 0 for p in people}
    for c in sorted(rows, key=lambda c: (_hot(c), c.created_at)):
        free = [p for p in people if p.pk != getattr(c, f'{dept}_id')]
        if free:
            p = min(free, key=lambda x: got[x.pk])
            got[p.pk] += 1
            yield c, p


def hand_out(actor, dept, rows, people, why=''):
    """Giao khách cho người mới. actor None là phần mềm tự chia."""
    new, lost = {}, {}
    for c, p in list(_split(rows, dept, people)):
        old = getattr(c, dept)
        setattr(c, dept, p)
        fields = [dept, 'updated_at']
        if dept == 'cskh' and c.status == 'cho_phan_cskh':
            c.status = 'dang_cham_soc'
            fields.append('status')
        c.save(update_fields=fields)
        log(actor, 'customer.assign', c, summary=f'{"Thu hồi, giao" if old else "Giao"} {dict(tele="Tele", sale="Sale", cskh="CSKH")[dept]}: {p.display_name}' + (f'. {why}' if why else ''),
            changes={dept: [old.display_name if old else None, p.display_name]})
        new.setdefault(p, []).append(c)
        if old:
            lost.setdefault(old, []).append(c)
    names = lambda l: ', '.join(x.full_name for x in l[:6]) + (f' và {len(l) - 6} khách nữa' if len(l) > 6 else '')      # noqa: E731

    def tell():
        for p, l in new.items():
            notify_event('cskh_assigned' if dept == 'cskh' else 'customer_assigned', f'Bạn được giao {len(l)} khách' if len(l) > 1 else f'Bạn được giao KH {l[0].full_name}', body=names(l),
                         data={'customer_id': l[0].pk, 'dept': dept}, people=[p], role_title=f'{p.display_name} vừa được giao {len(l)} khách')
        for p, l in lost.items():
            notify_event('lead_taken', f'{len(l)} khách của bạn được giao cho người khác', body=names(l), data={'dept': dept}, people=[p])
    transaction.on_commit(tell)
    return {'moved': sum(len(l) for l in new.values()), 'people': [{'id': p.pk, 'name': p.display_name, 'count': len(l)} for p, l in new.items()]}


@transaction.atomic
def assign_many(user, data):
    dept = dept_of(data.get('dept'))
    if not can(user, f'assign.{dept}'):
        raise PermissionDenied('Bạn không có quyền giao khách.')
    ids, who = data.get('ids'), data.get('users')
    if not isinstance(ids, list) or not ids or len(ids) > 1000 or not all(isinstance(x, int) for x in ids):
        fail('Chọn khách cần giao, tối đa 1.000 khách một lần.')
    people = [p for p in staff(dept) if isinstance(who, list) and p.pk in who]
    if not people or len(people) != len(set(who)):
        fail('Chọn người nhận đang làm việc của bộ phận.')
    from .views import _customer_queryset
    Customer.objects.filter(pk__in=ids).update(updated_at=timezone.now())
    rows = list(_customer_queryset(user).filter(pk__in=ids))
    if len(rows) != len(set(ids)):
        raise PermissionDenied('Có khách ngoài phạm vi của bạn.')
    out = hand_out(user, dept, rows, people)
    return {**out, 'kept': len(rows) - out['moved']}


# ---- nhắc ----
_last = [0.0]


def run_due(force=False):
    """Báo chuông hẹn gọi tới giờ, báo Lead data để quá lâu. Chạy khi có người mở phần mềm và theo lệnh lay_so."""
    if not force and clock.monotonic() - _last[0] < 20:
        return
    _last[0] = clock.monotonic()
    now, by = timezone.now(), {}
    for b in open_callbacks().filter(due_at__lte=now, told_at__isnull=True).select_related('customer', 'customer__tele', 'customer__sale', 'customer__cskh', 'created_by')[:300]:
        if CallBack.objects.filter(pk=b.pk, told_at__isnull=True).update(told_at=now):
            by.setdefault((getattr(b.customer, b.dept) or b.created_by, b.dept), []).append(b)
    for (person, dept), l in by.items():
        one = l[0].customer
        notify_event('call_due', f'Tới giờ gọi lại {one.full_name}' if len(l) == 1 else f'{len(l)} khách tới giờ gọi lại', body=l[0].note if len(l) == 1 else ', '.join(b.customer.full_name for b in l[:6]),
                     data={'customer_id': one.pk, 'dept': dept}, people=[person])
    from .complaints import run_due as run_complaints
    run_complaints(now)
    from apps.inventory.alerts import run_due as run_stock
    run_stock()
    from .photo_drive import kick
    kick()
    from apps.kpi.home import digest
    digest()
    _late(now)


def _late(now):
    hours = get_setting('lead.late_hours')
    if not hours:
        return
    old = now - timedelta(hours=hours)
    rows = []
    for c in Customer.objects.filter(is_deleted=False, is_customer=False, status='chua_goi', tele__isnull=False, late_told_at__isnull=True, created_at__lte=old).filter(
            Q(tele_at__isnull=True) | Q(tele_at__lte=old)).select_related('tele', 'sale', 'cskh')[:1000]:
        if minutes_between(start_of(c), now) >= hours * 60 and not open_callbacks('tele').filter(customer=c).exists():
            if Customer.objects.filter(pk=c.pk, late_told_at__isnull=True).update(late_told_at=now):
                rows.append(c)
    if not rows:
        return
    held = {}
    for c in rows:
        held.setdefault(c.tele, []).append(c)
    if get_setting('lead.auto_take'):
        people = [p for p in staff('tele') if p.role == 'TELE']
        if len(people) > 1:
            with transaction.atomic():
                hand_out(None, 'tele', rows, people, f'Quá {hours} giờ chưa gọi, phần mềm tự chia lại')
            return
    body = ', '.join(f'{p.display_name} {len(l)}' for p, l in held.items())
    notify_event('lead_late', f'{len(rows)} data quá {hours} giờ chưa gọi', body=f'Đang giữ: {body}. Mở Việc hôm nay để thu hồi, chia lại.', data={'dept': 'tele', 'late': True})
    for p, l in held.items():
        notify_event('lead_slow', f'Bạn có {len(l)} data quá {hours} giờ chưa gọi', body=', '.join(c.full_name for c in l[:6]), data={'dept': 'tele'}, people=[p])


def attention(user):
    """Số khách tới giờ gọi lại của mình, để chuông tải lại khi có việc mới."""
    n = 0
    for dept in PERM:
        if scope(user, PERM[dept]) is not None:
            n += open_callbacks(dept).filter(due_at__lte=timezone.now(), **{f'customer__{dept}': user}).count()
    return n
