"""Kết quả từng bộ phận, từng người. Mỗi bộ phận nạp 'sự kiện' (người, ngày, mã, số, khách, nhóm) một lần rồi cộng theo cách cần xem,
nên bảng từng người, 12 tháng, chia nhỏ và trang một người luôn khớp nhau."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from statistics import median

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.contracts.models import CashReconciliation, Contract, Deposit, Payment, TreatmentSession
from apps.customers import care
from apps.customers.models import CallHistory, Complaint, Customer, CustomerNote
from apps.inbox.models import Conversation, Message
from apps.marketing import planning as P
from apps.marketing import results as R
from apps.marketing.models import AdCost, Program, SeedChat, SeedLead, TaskStep
from apps.quyen.services import scope

from .base import MET, add_months, day_of, don, first_of, heat, is_treat, kh, last_of, line, live, months_back, pct, table, unit_price
from .models import Goal

User = get_user_model()
NO = 'Chưa rõ'


@dataclass(frozen=True)
class C:
    key: str
    label: str
    fmt: str
    num: str            # mã sự kiện; '#mã' = đếm khách khác nhau; '~mã' = số ở giữa (trung vị)
    den: str = ''       # chia cho
    money: bool = False
    low: bool = False   # càng thấp càng tốt


@dataclass
class Dept:
    code: str
    name: str
    roles: tuple
    cols: tuple
    main: str
    day: tuple          # (chữ, mã sự kiện) vẽ theo ngày
    cut: tuple          # (tên bảng, tên cột, các cột)
    note: str
    load: object
    lines: object
    goals: dict = field(default_factory=dict)        # {cột: mã chỉ tiêu}
    shared: bool = False      # làm chung mọi cơ sở
    busy: bool = False        # chỉ hiện người có việc (Marketing gồm nhiều việc khác nhau)

    def col(self, key):
        return next(c for c in self.cols if c.key == key)


def names(a):
    """Tên dịch vụ của một buổi."""
    return [s.name for s in a.services.all()] or ([a.service.name] if a.service else [])


def seller(c):
    return c.nguoi_ban_id or c.created_by_id


def treat_codes():
    return [i.code for i in catalog_items('visit_type') if is_treat(i.code)]


# ---- Tele
def _leads(ids, lo, hi):
    for seed in (False, True):
        qs = R.customers(seed=seed).filter(tele__in=ids, lead_at__date__gte=lo - timedelta(days=400), lead_at__date__lte=hi)
        yield from ((*r, seed) for r in qs.values_list('pk', 'tele', 'full_name', 'lead_source', 'lead_at', 'booked_at', 'arrived_at'))


def load_tele(v, ids, lo, hi):
    talk, first = set(), {}
    for c, kind, wait in CallHistory.objects.filter(dept='tele', customer__tele__in=ids).order_by('called_at').values_list('customer', 'kind', 'wait_minutes'):
        if kind == 'talk':
            talk.add(c)
        if wait is not None:
            first.setdefault(c, wait)
    fast = get_setting('lead.first_minutes')
    for pk, u, _, source, at, booked, came, seed in _leads(ids, lo, hi):
        day, src = day_of(at), 'Seeding' if seed else catalog_name('source', source) or NO
        yield u, day, 'data', 1, pk, src
        if pk in talk:
            yield u, day, 'nghe', 1, pk, src
        if pk in first:
            yield u, day, 'goi1', 1, pk, src
            if first[pk] <= fast:
                yield u, day, 'nhanh', 1, pk, src
        if booked:
            yield u, day, 'dat', 1, pk, src
        if came:
            yield u, R.counted_day(day, day_of(came)), 'den', 1, pk, src
    for u, at in CallHistory.objects.filter(dept='tele', tele__in=ids, called_at__date__range=(lo, hi)).values_list('tele', 'called_at'):
        yield u, day_of(at), 'goi', 1, None, ''


def lines_tele(v, u, a, b):
    calls = defaultdict(list)
    for c, n, w in CallHistory.objects.filter(dept='tele', customer__tele=u).order_by('called_at').values_list('customer', 'result', 'wait_minutes'):
        calls[c].append((n, w))
    rows = []
    for pk, _, name, source, at, booked, came, seed in _leads([u], a, b):
        if a <= day_of(at) <= b:
            l = calls.get(pk, [])
            say = ('Đã đến', 'ok') if came else ('Đã đặt lịch', 'bl') if booked else (catalog_name('lead_status', l[-1][0]) or 'Đã gọi', 'wa') if l else ('Chưa gọi', 'rd')
            rows.append((at, [kh(pk, name), 'Seeding' if seed else catalog_name('source', source), at, l[0][1] if l else None, len(l), {'v': say[0], 'tone': say[1]}]))
    return 'Data đã nhận', [('Khách', 't'), ('Nguồn', 't'), ('Để số lúc', 'T'), ('Gọi lần đầu sau', 'm'), ('Số lần gọi', 'n'), ('Kết quả', 't')], rows


# ---- Sale
def _consults(v, ids, lo, hi):
    """[(người bán, lịch, chốt được đơn nào)]. Lịch chưa ghi Sale thì lấy Sale của khách."""
    qs = Appointment.objects.filter(v.q(), Q(sale__in=ids) | Q(sale__isnull=True, customer__sale__in=ids), status__in=MET, scheduled_at__date__range=(lo, hi)).exclude(visit_type__in=treat_codes())
    qs, deals, n = list(qs.select_related('customer', 'service').prefetch_related('services')), defaultdict(list), get_setting('report.close_days')
    for c in Contract.objects.filter(customer__in={a.customer_id for a in qs}, approval_status='approved', is_deleted=False).order_by('created_at'):
        deals[c.customer_id].append(c)
    for a in qs:
        day = day_of(a.scheduled_at)
        yield a.sale_id or a.customer.sale_id, a, day, next((c for c in deals[a.customer_id] if 0 <= (day_of(c.created_at) - day).days <= n), None)


def big_line(c):
    l = [x for x in c.lines.all() if not x.is_gift]
    return max(l, key=lambda x: x.amount).name if l else NO


def load_sale(v, ids, lo, hi):
    for u, a, day, deal in _consults(v, ids, lo, hi):
        name = (names(a) or [NO])[0]
        yield u, day, 'tv', 1, a.customer_id, name
        if deal:
            yield u, day, 'chot', 1, a.customer_id, name
    mine = Q(nguoi_ban__in=ids) | Q(nguoi_ban__isnull=True, created_by__in=ids)
    for c in v.orders(lo, hi).filter(mine).prefetch_related('lines'):
        name = big_line(c)
        yield seller(c), day_of(c.approved_at), 'don', 1, c.customer_id, name
        yield seller(c), day_of(c.approved_at), 'ds', int(c.final_amount), None, name
    pay = Payment.objects.filter(v.q('contract__clinic'), contract__is_deleted=False, received_at__range=(lo, hi)).filter(Q(contract__nguoi_ban__in=ids) | Q(contract__nguoi_ban__isnull=True, contract__created_by__in=ids))
    for x in pay.select_related('contract'):
        yield seller(x.contract), x.received_at, 'thu', int(x.total), None, ''


def lines_sale(v, u, a, b):
    rows = []
    for _, x, _, deal in _consults(v, [u], a, b):
        say = {'v': 'Đã chốt', 'tone': 'ok'} if deal else {'v': x.end_reason.name if x.end_reason else 'Chưa chốt', 'tone': 'wa'}
        goc = int(deal.total_amount) if deal else 0
        rows.append((x.scheduled_at, [kh(x.customer_id, x.customer.full_name), x.scheduled_at, ', '.join(names(x)), don(deal.pk, deal.contract_no) if deal else '', int(deal.final_amount) if deal else None,
                                      pct(goc - int(deal.final_amount), goc) if deal else None, say]))
    return 'Khách đã tư vấn', [('Khách', 't'), ('Ngày', 'T'), ('Dịch vụ', 't'), ('Đơn', 't'), ('Giá trị đơn', 'd'), ('Đã giảm', 'p'), ('Kết quả', 't')], rows


# ---- CSKH
def _touches(ids, lo, hi):
    """Từng mốc hỏi thăm phải làm: (người, khách, ngày phải gọi, mốc, dịch vụ, ngày liên hệ, có vấn đề)."""
    sess, contact, known, today = defaultdict(dict), defaultdict(list), {}, timezone.localdate()
    for s in TreatmentSession.objects.filter(course__customer__cskh__in=ids, is_deleted=False, date__range=(lo - timedelta(days=120), hi)).select_related('course__service', 'course__customer'):
        sess[s.course.customer][s.date] = s.course.service
    for c, at, kind in CallHistory.objects.filter(dept='cskh', kind__in=('talk', 'issue'), customer__cskh__in=ids).values_list('customer', 'called_at', 'kind'):
        contact[c].append((day_of(at), kind == 'issue'))
    for c, at in CustomerNote.objects.filter(channel='cham_soc', is_deleted=False, customer__cskh__in=ids).values_list('customer', 'created_at'):
        contact[c].append((day_of(at), False))
    for c, by in sess.items():
        days = sorted(by)
        for i, day in enumerate(days):
            sv = by[day]
            if sv.pk not in known:
                known[sv.pk] = care.spans(care.get_touches(sv))
            for t, start, end, last in known[sv.pk]:
                due = day + timedelta(days=t['days'])
                if due >= today or (i + 1 < len(days) and days[i + 1] <= due):      # hôm nay còn kịp gọi; khách đã làm buổi khác thì thôi
                    continue
                got = sorted((d, bad) for d, bad in contact[c.pk] if start <= (d - day).days and (last is None or (d - day).days <= last))
                yield c.cskh_id, c, due, t, sv.name, got[0][0] if got else None, any(bad for _, bad in got)


def load_cskh(v, ids, lo, hi):
    for u, c, due, t, _, got, bad in _touches(ids, lo, hi):
        yield u, due, 'hen', 1, c.pk, t['name']
        if got and got <= due:
            yield u, due, 'dung', 1, c.pk, t['name']
        if bad:
            yield u, due, 'vd', 1, c.pk, t['name']
    own, seen = dict(Customer.objects.filter(cskh__in=ids, is_deleted=False).values_list('pk', 'cskh')), v.seen()
    for c, u in own.items():
        for d in seen.get(c, [])[1:]:
            if lo <= d <= hi:
                yield u, d, 'ql', 1, c, ''
    for u, at, c in Appointment.objects.filter(booked_by__in=ids, created_at__date__range=(lo, hi)).exclude(status='cancelled').values_list('booked_by', 'created_at', 'customer'):
        yield u, day_of(at), 'dat', 1, c, ''
    for u, at in Complaint.objects.filter(assignee__in=ids, kind='khieu_nai', deleted_at__isnull=True, closed_at__date__range=(lo, hi)).values_list('assignee', 'closed_at'):
        yield u, day_of(at), 'kn', 1, None, ''


def lines_cskh(v, u, a, b):
    rows = []
    for _, c, due, t, sv, got, bad in _touches([u], a, b):
        if a <= due <= b:
            say = ('Có vấn đề', 'rd') if bad else ('Chưa gọi', 'rd') if not got else ('Đúng hạn', 'ok') if got <= due else (f'Muộn {(got - due).days} ngày', 'wa')
            rows.append((due, [kh(c.pk, c.full_name), sv, t['name'], due, got, {'v': say[0], 'tone': say[1]}]))
    return 'Khách phải hỏi thăm', [('Khách', 't'), ('Dịch vụ vừa làm', 't'), ('Mốc', 't'), ('Phải gọi ngày', 'D'), ('Đã liên hệ ngày', 'D'), ('Kết quả', 't')], rows


# ---- Lễ tân
def _greets(v, ids, lo, hi):
    """(người đón, lịch): lễ tân bấm khách đến, hoặc ghi khách vãng lai."""
    who = {}
    for u, pk, ch in ActivityLog.objects.filter(action='appointment.status', actor__in=ids, target_type='appointments.appointment', created_at__date__range=(lo, hi)).order_by('id').values_list('actor', 'target_id', 'changes'):
        old, new = (ch.get('status') or [None, None])[:2]
        if old == 'pending' and new != 'cancelled':
            who[pk] = u
    for a in Appointment.objects.filter(v.q(), Q(pk__in=who) | Q(is_walkin=True, booked_by__in=ids, created_at__date__range=(lo, hi))).exclude(status__in=('pending', 'cancelled')).select_related('customer'):
        yield who.get(a.pk) or a.booked_by_id, a


def waited(a):
    return max(0, round((a.started_at - a.arrived_at).total_seconds() / 60)) if a.started_at and a.arrived_at and a.started_at >= a.arrived_at else None


def part(at):
    h = timezone.localtime(at).hour
    return 'Sáng' if h < 12 else 'Chiều' if h < 17 else 'Tối'


def load_letan(v, ids, lo, hi):
    slow = get_setting('report.wait_minutes')
    for u, a in _greets(v, ids, lo, hi):
        at = a.arrived_at or a.scheduled_at
        day, p, w = day_of(at), part(at), waited(a)
        yield u, day, 'don', 1, a.customer_id, p
        if w is not None:
            yield u, day, 'cho', w, None, p
            yield u, day, 'cho_n', 1, None, p
            if w > slow:
                yield u, day, 'lau', 1, None, p
    for u, at in Appointment.objects.filter(v.q(), booked_by__in=ids, is_walkin=False, created_at__date__range=(lo, hi)).values_list('booked_by', 'created_at'):
        yield u, day_of(at), 'dat', 1, None, part(at)
    for u, at in v.orders(lo, hi).filter(created_by__in=ids).values_list('created_by', 'approved_at'):
        yield u, day_of(at), 'ban', 1, None, part(at)


def lines_letan(v, u, a, b):
    rows = [(-(waited(x) or 0), [kh(x.customer_id, x.customer.full_name), x.arrived_at or x.scheduled_at, x.started_at, waited(x)]) for _, x in _greets(v, [u], a, b) if waited(x) is not None]
    return 'Khách đã đón, chờ lâu nhất xếp trước', [('Khách', 't'), ('Tới lúc', 'T'), ('Vào phòng lúc', 'T'), ('Chờ', 'm')], sorted(rows, key=lambda r: r[0])


# ---- Bác sĩ, KTV
def worked(a):
    """Số phút thật của buổi; thiếu giờ thì lấy số phút dự kiến."""
    if a.started_at and a.checked_out_at and a.checked_out_at > a.started_at:
        n = (a.checked_out_at - a.started_at).total_seconds() / 60
        if n <= 600:
            return max(1, round(n))
    return a.duration


def _sessions(v, f, ids, lo, hi):
    who = Q(appointment__bs_dieu_tri__in=ids) if f == 'bs_dieu_tri' else Q(appointment__ktv__in=ids) | Q(appointment__ktv__isnull=True, ktv__in=ids)
    qs = TreatmentSession.objects.filter(v.q('appointment__clinic'), who, is_deleted=False, date__range=(lo, hi)).select_related('course__service', 'course__line', 'course__customer', 'appointment__service').prefetch_related('appointment__services').order_by('date', 'id')
    for s in qs:
        yield (s.appointment.bs_dieu_tri_id if f == 'bs_dieu_tri' else (s.appointment.ktv_id if s.appointment else None) or s.ktv_id), s


def _complaints(f, ids, lo, hi):
    for c in Complaint.objects.filter(**{f'appointment__{f}__in': ids}, kind='khieu_nai', deleted_at__isnull=True, received_at__date__range=(lo, hi)).select_related('appointment__service').prefetch_related('appointment__services'):
        yield getattr(c.appointment, f'{f}_id'), c


def _load_doer(f):
    def load(v, ids, lo, hi):
        n, seen, done = get_setting('report.back_days'), v.seen(), set()
        for u, s in _sessions(v, f, ids, lo - timedelta(days=n), hi):
            c, name = s.course.customer_id, s.course.service.name
            if s.date >= lo:
                yield u, s.date, 'buoi', 1, c, name
                yield u, s.date, 'tien', round(unit_price(s.course)), None, name
                if s.appointment_id and (u, s.appointment_id) not in done:
                    done.add((u, s.appointment_id))
                    yield u, s.date, 'phut', worked(s.appointment), None, name
            ripe = s.date + timedelta(days=n)
            if ripe <= v.today:
                yield u, ripe, 'xet', 1, c, name
                if any(s.date < d <= ripe for d in seen.get(c, [])):
                    yield u, ripe, 've', 1, c, name
        for u, c in _complaints(f, ids, lo, hi):
            yield u, day_of(c.received_at), 'kn', 1, None, (names(c.appointment) or [NO])[0]
        if f == 'bs_dieu_tri':
            for a in Appointment.objects.filter(v.q(), doctor__in=ids, status__in=MET, scheduled_at__date__range=(lo, hi)).exclude(visit_type__in=treat_codes()):
                yield a.doctor_id, day_of(a.scheduled_at), 'tv', 1, a.customer_id, ''
    return load


def _lines_doer(f):
    def lines(v, u, a, b):
        bad = {c.appointment_id: c for _, c in _complaints(f, [u], a, v.today)}
        rows = []
        for _, s in _sessions(v, f, [u], a, b):
            c = bad.get(s.appointment_id)
            say = {'v': f'{c.code}, {c.get_status_display().lower()}', 'tone': 'wa' if c.status == 'xong' else 'rd'} if c else {'v': 'Có phản ứng', 'tone': 'wa'} if s.appointment and s.appointment.reaction else {'v': 'Ổn', 'tone': 'ok'}
            rows.append((s.date, [kh(s.course.customer_id, s.course.customer.full_name), s.date, s.course.service.name, worked(s.appointment) if s.appointment else None, say]))
        return 'Buổi đã làm', [('Khách', 't'), ('Ngày', 'D'), ('Dịch vụ', 't'), ('Làm trong', 'm'), ('Sau buổi', 't')], rows
    return lines


# ---- Marketing
def _runs(lo, hi):
    """(người chạy, chương trình, nền tảng, ngày, số điện thoại, khách đến, tiền)"""
    from apps.marketing.report_views import _runners
    ms, m = [], first_of(lo)
    while m <= hi:
        ms.append(m)
        m = add_months(m, 1)
    who, end = _runners(ms), hi + timedelta(days=1)
    for pid, pf, _, day, n in R.Book().rows(lo, end):
        u = who.get((first_of(day), pid, pf)) if pid else None
        if u:
            yield u.pk, pid, pf, day, n['leads'], n['arrived'], 0
    for pid, pf, day, cost in AdCost.objects.filter(date__range=(lo, hi)).values_list('program', 'platform', 'date', 'cost'):
        u = who.get((first_of(day), pid, pf))
        if u:
            yield u.pk, pid, pf, day, 0, 0, int(cost or 0)


def _programs(v):
    return {p.pk: p.name for p in Program.objects.all() if v.ids is None or p.clinic_id is None or p.clinic_id in v.ids}


def load_ads(v, ids, lo, hi):
    name = _programs(v)
    for u, pid, _, day, leads, came, cost in _runs(lo, hi):
        if u in ids and pid in name:
            for k, n in (('so', leads), ('den', came), ('chi', cost)):
                if n:
                    yield u, day, k, n, None, name[pid]


def lines_ads(v, u, a, b):
    name, by = _programs(v), defaultdict(lambda: [0, 0, 0])
    for w, pid, pf, _, *n in _runs(a, b):
        if w == u and pid in name:
            by[pid, pf] = [x + y for x, y in zip(by[pid, pf], n)]
    rows = [(n[2], [name[pid], catalog_name('mkt_platform', pf), n[2], n[0], n[1], round(n[2] / n[1]) if n[1] else None]) for (pid, pf), n in by.items()]
    return 'Chương trình, nền tảng đang chạy', [('Chương trình', 't'), ('Nền tảng', 't'), ('Chi phí', 'd'), ('Số điện thoại', 'n'), ('Khách đến', 'n'), ('Chi mỗi khách', 'd')], rows


def load_page(v, ids, lo, hi):
    page, late = {i.code: i.name for i in catalog_items('inbox_page')}, get_setting('inbox.sla') * 60
    came = {pk for pk, at in R.customers().filter(inbox_conversations__lead_at__isnull=False).values_list('pk', 'arrived_at') if at}
    for c in Conversation.objects.filter(Q(lead_by__in=ids) | Q(lead_by__isnull=True, user__in=ids), created_at__date__range=(lo, hi)):
        u, day, p = c.lead_by_id or c.user_id, day_of(c.created_at), page.get(c.page, c.page)
        yield u, day, 'msg', 1, c.customer_id, p
        if c.lead_at:
            yield u, day, 'so', 1, c.customer_id, p
            if c.customer_id in came:
                yield u, day, 'den', 1, c.customer_id, p
    for m in Message.objects.filter(user__in=ids, wait_sec__isnull=False, wait_from__date__range=(lo, hi)).select_related('conversation'):
        day, p = day_of(m.wait_from), page.get(m.conversation.page, m.conversation.page)
        yield m.user_id, day, 'tl', 1, None, p
        if m.wait_sec > late:
            yield m.user_id, day, 'tre', 1, None, p
        if m.is_first:
            yield m.user_id, day, 'dau', m.wait_sec / 60, None, p


def lines_page(v, u, a, b):
    page = {i.code: i.name for i in catalog_items('inbox_page')}
    rows = [(-m.wait_sec, [m.conversation.name, page.get(m.conversation.page, m.conversation.page), m.wait_from, round(m.wait_sec / 60)])
            for m in Message.objects.filter(user=u, wait_sec__gt=get_setting('inbox.sla') * 60, wait_from__date__range=(a, b)).select_related('conversation').order_by('-wait_sec')[:200]]
    return 'Hội thoại trả lời chậm', [('Khách', 't'), ('Trang', 't'), ('Khách nhắn lúc', 'T'), ('Trả lời sau', 'm')], sorted(rows, key=lambda r: r[0])


def _seeds(ids):
    from apps.marketing.seed_chats import nick
    own = {x.customer_id: x for x in SeedLead.objects.filter(user__in=ids).select_related('account')}
    for pk, name, at, booked, came in R.customers(seed=True).filter(pk__in=list(own)).values_list('pk', 'full_name', 'lead_at', 'booked_at', 'arrived_at'):
        yield own[pk].user_id, pk, name, nick(own[pk].account), at, booked, came


def load_seed(v, ids, lo, hi):
    from apps.marketing.seed_chats import nick
    pays = R._payments()
    for c in SeedChat.objects.filter(user__in=ids, created_at__date__range=(lo, hi)).select_related('account'):
        yield c.user_id, day_of(c.created_at), 'msg', 1, None, nick(c.account)
    for u, pk, _, n, at, booked, came in _seeds(ids):
        day = day_of(at)
        yield u, day, 'so', 1, pk, n
        if came:
            yield u, R.counted_day(day, day_of(came)), 'den', 1, pk, n
        for d, x in pays.get(pk, ()):
            if d >= day:
                yield u, R.counted_day(day, d), 'tien', x, None, n


def lines_seed(v, u, a, b):
    rows = [(at, [kh(pk, name), n, at, {'v': 'Đã đến', 'tone': 'ok'} if came else {'v': 'Đã đặt lịch', 'tone': 'bl'} if booked else 'Chờ gọi']) for _, pk, name, n, at, booked, came in _seeds([u]) if a <= day_of(at) <= b]
    return 'Khách mang về', [('Khách', 't'), ('Nick', 't'), ('Cho số lúc', 'T'), ('Trạng thái', 't')], rows


def _steps(ids, lo, hi):
    return TaskStep.objects.filter(assignee__in=ids, kind=TaskStep.WORK, due__range=(lo, hi)).exclude(task__status='huy').select_related('task')


def on_time(s):
    return s.done_at <= s.end if s.end else day_of(s.done_at) <= s.due


def load_nd(v, ids, lo, hi):
    now = timezone.now()
    for s in _steps(ids, lo, hi):
        k = catalog_name('mkt_type', s.task.type) or NO
        yield s.assignee_id, s.due, 'giao', 1, None, k
        if s.done_at:
            yield s.assignee_id, s.due, 'xong', 1, None, k
            if on_time(s):
                yield s.assignee_id, s.due, 'dung', 1, None, k
            if s.task.back_count:
                yield s.assignee_id, s.due, 'sua', 1, None, k
        elif (s.end or now) < now or s.due < v.today:
            yield s.assignee_id, s.due, 'tre', 1, None, k


def lines_nd(v, u, a, b):
    rows = []
    for s in _steps([u], a, b):
        late = not s.done_at and ((s.end and s.end < timezone.now()) or s.due < v.today)
        say = ({'v': 'Đúng hạn', 'tone': 'ok'} if on_time(s) else {'v': 'Trễ hạn', 'tone': 'wa'}) if s.done_at else {'v': 'Đang trễ', 'tone': 'rd'} if late else 'Chưa tới hạn'
        rows.append((s.due, [{'v': f'{s.task.code} {s.task.title}', 'go': f'/marketing?tab=viec&xem={s.task_id}'}, s.name, s.end or s.due, s.done_at, say]))
    return 'Việc trong kỳ', [('Việc', 't'), ('Bước', 't'), ('Hạn', 'T'), ('Xong lúc', 'T'), ('Trạng thái', 't')], rows


# ---- Kế toán, Thu ngân
def _desk(v, ids, lo, hi):
    """(người, lúc, việc, mã, tiền, số phút chờ)"""
    for c in Contract.objects.filter(v.q(), approved_by__in=ids, is_deleted=False, approved_at__date__range=(lo, hi)):
        yield c.approved_by_id, c.approved_at, 'Duyệt đơn', don(c.pk, c.contract_no), int(c.final_amount), max(0, round((c.approved_at - c.created_at).total_seconds() / 60))
    for M_, f, no in ((Payment, 'contract__clinic', lambda x: don(x.contract_id, x.contract.contract_no)), (Deposit, 'clinic', lambda x: x.code)):
        live_ = {'contract__is_deleted': False} if M_ is Payment else {'is_deleted': False}
        more = ('contract',) if M_ is Payment else ()
        for x in M_.objects.filter(v.q(f), received_by__in=ids, created_at__date__range=(lo, hi), **live_).select_related(*more):
            yield x.received_by_id, x.created_at, 'Ghi lần thu', no(x), int(x.total if M_ is Payment else x.amount), None
        for x in M_.objects.filter(v.q(f), verified_by__in=ids, verified_at__date__range=(lo, hi), **live_).select_related(*more):
            yield x.verified_by_id, x.verified_at, 'Xác nhận tiền', no(x), int(x.total if M_ is Payment else x.amount), None


DESK = {'Duyệt đơn': 'duyet', 'Ghi lần thu': 'ghi', 'Xác nhận tiền': 'xn'}


def load_kt(v, ids, lo, hi):
    for u, at, k, _, _, wait in _desk(v, ids, lo, hi):
        yield u, day_of(at), DESK[k], 1, None, k
        yield u, day_of(at), 'viec', 1, None, k
        if wait is not None:
            yield u, day_of(at), 'doi', wait, None, k
    for u, day in CashReconciliation.objects.filter(v.q(), counted_by__in=ids, date__range=(lo, hi)).exclude(lech=0).values_list('counted_by', 'date'):
        yield u, day, 'lech', 1, None, 'Chốt két'


def lines_kt(v, u, a, b):
    rows = [(at, [k, code, at, n]) for _, at, k, code, n, _ in _desk(v, [u], a, b)]
    return 'Việc đã xử lý', [('Việc', 't'), ('Mã', 't'), ('Lúc', 'T'), ('Số tiền', 'd')], rows


_DOER = (C('buoi', 'Buổi đã làm', 'n', 'buoi'), C('kh', 'Khách', 'n', '#buoi'), C('ve', 'Khách quay lại', 'p', '#ve', '#xet'), C('tien', 'Thu theo buổi', 'd', 'tien', money=True),
         C('gio', 'Thu mỗi giờ làm', 'g', 'tien', 'phut', money=True), C('tb', 'Trung bình một buổi', 'm', 'phut', 'buoi'), C('kn', 'Khiếu nại', 'n', 'kn', low=True))
_MONEY_NOTE = 'Thu theo buổi: giá một buổi trong gói nhân số buổi đã làm. '
_DOER_NOTE = _MONEY_NOTE + 'Khách quay lại: trong số khách mình đã làm, bao nhiêu người đến lại trong {back_days} ngày; chỉ xét khách đã qua đủ số ngày đó.'

DEPTS = {d.code: d for d in (
    Dept('tele', 'Tele', ('TELE', 'LEAD_TELE'), (
        C('data', 'Data nhận', 'n', 'data'), C('nhanh', 'Gọi trong {first_minutes} phút', 'p', 'nhanh', 'goi1'), C('goi', 'Cuộc gọi', 'n', 'goi'), C('nghe', 'Nghe máy', 'p', 'nghe', 'data'),
        C('dat', 'Đặt lịch', 'n', 'dat'), C('den', 'Khách đến', 'n', 'den'), C('ty_le', 'Khách đến trên data', 'p', 'den', 'data')),
        'ty_le', ('Khách đến mỗi ngày', 'den'), ('Data từ nguồn nào', 'Nguồn', ('data', 'nghe', 'dat', 'den', 'ty_le')),
        'Khách đến tính vào tháng nào theo Cài đặt > Khách và chương trình: {month_rule}', load_tele, lines_tele, {'ty_le': 'ty_le'}, shared=True),
    Dept('sale', 'Sale', ('SALE', 'LEAD_SALE'), (
        C('tv', 'Đã tư vấn', 'n', '#tv'), C('chot_n', 'Chốt', 'n', '#chot'), C('chot', 'Tỷ lệ chốt', 'p', '#chot', '#tv'), C('don', 'Số đơn', 'n', 'don'),
        C('bill', 'Trung bình bill', 'd', 'ds', 'don', money=True), C('thu', 'Thực thu', 'd', 'thu', money=True)),
        'chot', ('Khách chốt, theo ngày tư vấn', 'chot'), ('Theo dịch vụ', 'Dịch vụ', ('tv', 'chot_n', 'chot', 'don', 'bill')),
        'Chốt: khách tư vấn có đơn được kế toán duyệt, lập trong {close_days} ngày sau tư vấn. Trung bình bill: giá trị các đơn duyệt trong kỳ chia số đơn. Thực thu chỉ để tham khảo.',
        load_sale, lines_sale, {'chot': 'chot', 'bill': 'bill'}),
    Dept('cskh', 'CSKH', ('CSKH', 'LEAD_CSKH'), (
        C('hen', 'Lượt phải hỏi thăm', 'n', 'hen'), C('dung', 'Gọi đúng hạn', 'p', 'dung', 'hen'), C('dat', 'Lịch đặt được', 'n', 'dat'), C('ql', 'Khách quay lại', 'n', '#ql'), C('kn', 'Khiếu nại đã xong', 'n', 'kn')),
        'ql', ('Khách quay lại mỗi ngày', 'ql'), ('Từng mốc hỏi thăm', 'Mốc', ('hen', 'dung', 'vd')),
        'Khách quay lại: khách mình chăm sóc đã đến trong kỳ và trước đó từng đến. Đúng hạn: liên hệ được khách không muộn hơn ngày của mốc hỏi thăm.', load_cskh, lines_cskh, {'ql': 'quay_lai'}),
    Dept('letan', 'Lễ tân', ('LE_TAN',), (
        C('don', 'Khách đã đón', 'n', 'don'), C('cho', 'Chờ trung bình', 'm', 'cho', 'cho_n', low=True), C('lau', 'Chờ quá {wait_minutes} phút', 'n', 'lau', low=True), C('dat', 'Lịch tự đặt', 'n', 'dat'), C('ban', 'Đơn tự lập', 'n', 'ban')),
        'cho', ('Khách đón mỗi ngày', 'don'), ('Theo buổi trong ngày', 'Buổi', ('don', 'cho', 'lau')),
        'Người đón là người bấm khách đến hoặc ghi khách vãng lai. Chờ: từ lúc khách tới tới lúc vào phòng.', load_letan, lines_letan),
    Dept('bs', 'Bác sĩ', ('BS',), (C('tv', 'Khách tư vấn', 'n', '#tv'), *_DOER), 'buoi', ('Buổi mỗi ngày', 'buoi'), ('Theo dịch vụ', 'Dịch vụ', ('buoi', 'kh', 'tb', 'kn')), _DOER_NOTE, _load_doer('bs_dieu_tri'), _lines_doer('bs_dieu_tri')),
    Dept('ktv', 'KTV', ('KTV',), _DOER, 'buoi', ('Buổi mỗi ngày', 'buoi'), ('Theo dịch vụ', 'Dịch vụ', ('buoi', 'kh', 'tb', 'kn')), _DOER_NOTE, _load_doer('ktv'), _lines_doer('ktv')),
    Dept('ads', 'Ads', ('MKT', 'LEAD_MKT'), (
        C('chi', 'Chi phí', 'd', 'chi', money=True, low=True), C('so', 'Số điện thoại', 'n', 'so'), C('cpl', 'Chi mỗi số', 'd', 'chi', 'so', True, True), C('den', 'Khách đến', 'n', 'den'), C('cpa', 'Chi mỗi khách', 'd', 'chi', 'den', True, True)),
        'cpa', ('Số điện thoại mỗi ngày', 'so'), ('Theo chương trình', 'Chương trình', ('chi', 'so', 'den', 'cpa')),
        'Khách là người đã đến phòng khám. Người chạy lấy theo kế hoạch tháng. Mục tiêu lấy từ kế hoạch tháng đã duyệt, đặt ở màn Marketing.', load_ads, lines_ads, shared=True, busy=True),
    Dept('page', 'Trực page', ('TRUC_PAGE', 'LEAD_TRUC_PAGE'), (
        C('msg', 'Hội thoại', 'n', 'msg'), C('dau', 'Trả lời lần đầu', 'm', '~dau', low=True), C('tre', 'Trả lời chậm', 'p', 'tre', 'tl', low=True), C('so', 'Xin được số', 'n', 'so'), C('ty_so', 'Tỷ lệ xin số', 'p', 'so', 'msg'), C('den', 'Khách đến', 'n', 'den')),
        'ty_so', ('Số xin được mỗi ngày', 'so'), ('Theo trang', 'Trang', ('msg', 'so', 'ty_so', 'den')), 'Tính theo ngày khách bắt đầu nhắn. Trả lời lần đầu là số ở giữa, giống báo cáo của Trực page. Khách đến là khách của chính các hội thoại đó.', load_page, lines_page, shared=True),
    Dept('seed', 'Seeding', ('SEEDING', 'LEAD_SEEDING'), (
        C('msg', 'Khách nhắn nick', 'n', 'msg'), C('so', 'Xin được số', 'n', 'so'), C('den', 'Khách đến', 'n', 'den'), C('ty_den', 'Khách đến trên số', 'p', 'den', 'so'), C('tien', 'Thực thu từ khách', 'd', 'tien', money=True)),
        'den', ('Số xin được mỗi ngày', 'so'), ('Theo nick', 'Nick', ('msg', 'so', 'den', 'ty_den')), 'Giống báo cáo Seeding: khách từng để số ở quảng cáo trước thì tính cho quảng cáo.', load_seed, lines_seed, shared=True),
    Dept('nd', 'Nội dung, sản xuất', ('MKT', 'LEAD_MKT'), (
        C('giao', 'Việc tới hạn', 'n', 'giao'), C('xong', 'Đã xong', 'n', 'xong'), C('dung', 'Đúng hạn', 'p', 'dung', 'xong'), C('sua', 'Bài bị trả lại', 'n', 'sua', low=True), C('tre', 'Đang trễ', 'n', 'tre', low=True)),
        'dung', ('Việc tới hạn mỗi ngày', 'giao'), ('Theo loại việc', 'Loại việc', ('giao', 'xong', 'dung', 'tre')), 'Lấy từ bảng việc của Marketing, tính theo hạn của bước mình làm.', load_nd, lines_nd, shared=True, busy=True),
    Dept('kt', 'Kế toán, Thu ngân', ('KE_TOAN', 'THU_NGAN'), (
        C('duyet', 'Đơn đã duyệt', 'n', 'duyet'), C('doi', 'Đơn chờ duyệt', 'm', 'doi', 'duyet', low=True), C('ghi', 'Lần thu đã ghi', 'n', 'ghi'), C('xn', 'Lần thu đã xác nhận', 'n', 'xn'), C('lech', 'Chốt két lệch', 'n', 'lech', low=True), C('viec', 'Số việc', 'n', 'viec')),
        'viec', ('Việc xử lý mỗi ngày', 'viec'), ('Theo loại việc', 'Việc', ('viec',)), 'Đơn chờ duyệt: từ lúc lập đơn tới lúc duyệt. Người ghi thu và người xác nhận là hai người khác nhau.', load_kt, lines_kt),
)}
EXTRA = {'vd': C('vd', 'Có vấn đề', 'n', 'vd', low=True)}
LEADS = {'LEAD_TELE': ('tele',), 'LEAD_SALE': ('sale',), 'LEAD_CSKH': ('cskh',), 'LEAD_MKT': ('ads', 'nd'), 'LEAD_TRUC_PAGE': ('page',), 'LEAD_SEEDING': ('seed',)}


def words(text):
    from .base import get_setting as g
    rule = {'cutoff': f'khách để số tháng nào tính cho tháng đó, chờ tới ngày {g("mkt.cutoff_day")} tháng sau mới chốt; đến sau ngày chốt thì tính vào tháng khách đến.',
            'lead': 'luôn tính vào tháng khách để số.', 'event': 'tính vào tháng khách đến.'}[g('mkt.event_month')]
    for k, x in {'{first_minutes}': g('lead.first_minutes'), '{close_days}': g('report.close_days'), '{back_days}': g('report.back_days'), '{wait_minutes}': g('report.wait_minutes'), '{month_rule}': rule}.items():
        text = text.replace(k, str(x))
    return text


def sees(user, dept):
    """Người xem được thấy tiền ở bộ phận này không."""
    from apps.quyen.services import can
    if can(user, 'reports.revenue') or dept == 'sale':
        return True
    return bool(scope(user, {'ads': 'mkt.money', 'seed': 'seed.money'}[dept])) if dept in ('ads', 'seed') else False


def own_depts(user):
    return [d for d in DEPTS.values() if user.role in d.roles]


def allowed(user):
    """Các bộ phận được mở ở Báo cáo, theo phạm vi quyền reports.read."""
    sc = scope(user, 'reports.read')
    return list(DEPTS.values()) if sc == 'all' else [DEPTS[c] for c in LEADS.get(user.role, ())] if sc == 'team' else []


def roll(facts, key):
    """{nhóm: {mã: tổng, '#mã': số khách khác nhau, '~dau': số ở giữa}}"""
    out = defaultdict(lambda: defaultdict(int))
    sets, mid = defaultdict(lambda: defaultdict(set)), defaultdict(list)
    for f in facts:
        g = key(f)
        if g is not None:
            out[g][f[2]] += f[3]
            if f[2] == 'dau':
                mid[g].append(f[3])
            if f[4] is not None:
                sets[g][f[2]].add(f[4])
    for g, l in mid.items():
        out[g]['~dau'] = median(l)
    for g, s in sets.items():
        for k, ids in s.items():
            out[g]['#' + k] = len(ids)
    return out


def value(c, n):
    x = n.get(c.num, 0) if n else 0
    if c.num[0] == '~':
        return round(x, 1) if n and c.num in n else None
    if not c.den:
        return x
    y = n.get(c.den, 0) if n else 0
    return None if not y else pct(x, y) if c.fmt == 'p' else round(x / y * 60) if c.fmt == 'g' else round(x / y, 1) if c.fmt == 'm' else round(x / y)


class Team:
    """Số của một bộ phận trong các cơ sở đang xem."""

    def __init__(self, v, dept, only=None, year=True):
        self.v, self.d = v, dept
        qs = User.objects.filter(role__in=dept.roles, is_active=True)
        if only:
            qs = qs.filter(pk=only)
        elif not dept.shared and v.ids is not None:
            qs = qs.filter(Q(home_clinic__in=v.ids) | Q(clinic_access__clinic__in=v.ids) | Q(home_clinic__isnull=True, clinic_access__isnull=True)).distinct()
        self.people = sorted(qs, key=lambda u: (not u.role.startswith('LEAD'), u.display_name))
        self.months = months_back(v.b if v.b < v.today else v.today)
        lo = min(x for x in (v.a, v.pa, self.months[0] if year else None) if x)
        ids = [u.pk for u in self.people]
        self.facts = list(dept.load(v, ids, lo, max(v.end, v.pb or v.end))) if ids else []
        if dept.busy and not only:
            on = {f[0] for f in self.facts}
            self.people = [u for u in self.people if u.pk in on]
        self.money = sees(v.user, dept.code)
        self.cols = [c for c in dept.cols if self.money or not c.money]
        self.main = next((c for c in self.cols if c.key == dept.main), self.cols[0])
        self.rows = list(Goal.objects.filter(user__in=ids)) if dept.goals else []

    def inside(self, a, b):
        return [f for f in self.facts if a <= f[1] <= b]

    def goal(self, uid, key):
        """Chỉ tiêu của người này ở kỳ đang xem. Tỷ lệ, trung bình: lấy của tháng cuối; số đếm: chỉ khi tròn tháng, cộng các tháng."""
        v, code = self.v, self.d.goals.get(key)
        if self.d.code == 'ads' and key == 'cpa':
            return self.plan_cpa()
        if not code:
            return None
        if code != 'quay_lai':
            return live(self.rows, 'user_id', uid, code, v.b)
        if v.a.day != 1 or v.b != last_of(v.b):
            return None
        m, total = v.a, 0
        while m <= v.b:
            total += live(self.rows, 'user_id', uid, code, m) or 0
            m = add_months(m, 1)
        return total or None

    def plan_cpa(self):
        if not hasattr(self, '_cpa'):
            from apps.marketing.report_views import month_goal
            g = month_goal(P.first_of(self.v.b))
            self._cpa = round(g['cpa']) if g and g.get('cpa') else None
        return self._cpa

    def team_goal(self):
        l = [g for g in (self.goal(u.pk, self.main.key) for u in self.people) if g]
        return None if not l else l[0] if self.d.code == 'ads' else sum(l) if self.main.key == 'ql' else round(sum(l) / len(l), 1)

    def total(self, a=None, b=None):
        keep = {u.pk for u in self.people}
        return roll([f for f in self.inside(a or self.v.a, b or self.v.b) if f[0] in keep], lambda f: 0).get(0, {})

    def note(self):
        return words(self.d.note if self.money else self.d.note.replace(_MONEY_NOTE, ''))

    def label(self, c):
        return words(c.label)

    def kpis(self, now, old=None, uid=None):
        from .base import kpi
        out = []
        for c in self.cols:
            g = self.goal(uid, c.key) if uid else self.team_goal() if c.key == self.main.key else None
            x = value(c, now)
            out.append({**kpi(f'{self.d.code}.{c.key}', self.label(c), x, c.fmt, value(c, old) if old is not None else None, low=c.low, more=False, tone=tone(x, g, c.low)), 'goal': g})
        return out

    def best(self):
        """(tốt nhất, cần xem) theo số chính."""
        by = roll(self.inside(self.v.a, self.v.b), lambda f: f[0])
        l = [(value(self.main, by.get(u.pk)), u) for u in self.people]
        l = sorted([x for x in l if x[0] is not None], key=lambda x: x[0], reverse=not self.main.low)
        if not l or not any(x[0] for x in l) or (len(l) > 1 and l[0][0] == l[-1][0]):      # chưa ai có kết quả, hoặc bằng nhau hết: không nêu tên
            return None, None
        return l[0][1], l[-1][1] if len(l) > 1 else None

    def board(self):
        """Bảng từng người."""
        by, cols, rows = roll(self.inside(self.v.a, self.v.b), lambda f: f[0]), [('Người', 't')], []
        for c in self.cols:
            cols.append((self.label(c), c.fmt))
            if c.key in self.d.goals or (self.d.code == 'ads' and c.key == 'cpa'):
                cols.append(('Mục tiêu', c.fmt))
        for u in self.people:
            r = [{'v': u.display_name, 'ng': u.pk, 'bp': self.d.code}]
            for c in self.cols:
                x = value(c, by.get(u.pk))
                if c.key in self.d.goals or (self.d.code == 'ads' and c.key == 'cpa'):
                    g = self.goal(u.pk, c.key)
                    r += [{'v': x, 'tone': tone(x, g, c.low)}, g]
                else:
                    r.append(x)
            rows.append(r)
        return table('Từng người', cols, rows, self.note(), empty={'ads': 'Chưa có ai được giao chạy quảng cáo trong kế hoạch tháng.', 'nd': 'Chưa có ai được giao việc nội dung trong 12 tháng qua.'}.get(self.d.code, 'Cơ sở này chưa có người ở bộ phận này.'))

    def year(self):
        by = roll(self.facts, lambda f: (f[0], first_of(f[1])))
        start = {u.pk: first_of(day_of(u.created_at)) for u in self.people}
        return heat(f'12 tháng, {self.label(self.main).lower()}', [f'{m:%m/%y}' for m in self.months],
                    [(u.display_name, [None if m < start[u.pk] and (u.pk, m) not in by else value(self.main, by.get((u.pk, m))) for m in self.months]) for u in self.people], self.main.fmt, 'Ô trống: chưa có số.')


def tone(x, goal, low=False):
    if x is None or not goal:
        return ''
    return 'ok' if (x <= goal if low else x >= goal) else 'rd' if (x > goal * 1.2 if low else x < goal * .8) else 'wa'


def overview(v, depts):
    rows = []
    for d in depts:
        t = Team(v, d, year=False)
        if not t.people:
            continue
        x, g = value(t.main, t.total()), t.team_goal()
        old = value(t.main, t.total(v.pa, v.pb)) if v.past else None
        top, last = t.best()
        who = lambda u: {'v': u.display_name, 'ng': u.pk, 'bp': d.code} if u else None      # noqa: E731
        rows.append([{'v': d.name, 'bp': d.code}, len(t.people), t.label(t.main), {'v': x, 'fmt': t.main.fmt, 'tone': tone(x, g, t.main.low)}, {'v': g, 'fmt': t.main.fmt}, {'v': change(x, old), 'fmt': 'c', 'low': t.main.low}, who(top), who(last)])
    return table('Các bộ phận', [('Bộ phận', 't'), ('Số người', 'n'), ('Số chính', 't'), ('Kết quả', 'n'), ('Mục tiêu', 'n'), ('So kỳ trước', 'n'), ('Tốt nhất', 't'), ('Cần xem', 't')], rows,
                 'Mỗi bộ phận có một số chính. Bấm tên bộ phận để xem đủ các số, bấm tên người để xem riêng người đó.')


def change(x, old):
    return None if x is None or not old else round((x - old) / abs(old) * 100)


def person(v, dept, uid, lines=True):
    """Trang một người: ô số, theo ngày, so đồng nghiệp, chia nhỏ, 12 tháng, dòng gốc."""
    from .base import bars
    t = Team(v, dept)
    u = next((x for x in t.people if x.pk == uid), None)
    if u is None:                                  # người đã nghỉ hoặc chưa có việc trong kỳ: vẫn mở được trang, số là 0
        t = Team(v, dept, only=uid)
        u = t.people[0] if t.people else None
    if u is None:
        return None
    mine = [f for f in t.facts if f[0] == uid]
    here = [f for f in mine if v.a <= f[1] <= v.b]
    old = roll([f for f in mine if v.past and v.pa <= f[1] <= v.pb], lambda f: 0).get(0, {}) if v.past else None
    by = roll(here, lambda f: f[1])
    days = v.days(v.a, v.end) if v.end >= v.a else [v.a]
    step = days if len(days) <= 92 else None
    if step:
        chart = line(dept.day[0], [f'{d:%d/%m}' for d in days], [(dept.day[0], [by.get(d, {}).get(dept.day[1], 0) for d in days])])
    else:
        m = roll(here, lambda f: first_of(f[1]))
        ms = sorted({first_of(d) for d in days})
        chart = line(dept.day[0].replace('mỗi ngày', 'mỗi tháng'), [f'{x:%m/%y}' for x in ms], [(dept.day[0], [m.get(x, {}).get(dept.day[1], 0) for x in ms])])
    every = roll(t.inside(v.a, v.b), lambda f: f[0])
    goal = t.goal(uid, t.main.key)
    peers = bars('So với người cùng bộ phận', [(x.display_name, value(t.main, every.get(x.pk))) for x in t.people], t.main.fmt, t.label(t.main) + (', càng thấp càng tốt' if t.main.low else '') + ('' if goal else '. Chưa đặt chỉ tiêu.'), me=u.display_name, goal=goal)
    title, label, keys = dept.cut
    cols = [EXTRA.get(k) or dept.col(k) for k in keys]
    cols = [c for c in cols if t.money or not c.money]
    cuts = roll([f for f in here if f[5]], lambda f: f[5])
    split = table(title, [(label, 't')] + [(t.label(c), c.fmt) for c in cols], sorted(([k] + [value(c, n) for c in cols] for k, n in cuts.items() if any(n.get(c.num) for c in cols)), key=lambda r: -(r[1] or 0)), empty='Kỳ này chưa có số.')
    ym = roll(mine, lambda f: first_of(f[1]))
    year = line(f'12 tháng, {t.label(t.main).lower()}', [f'{m:%m/%y}' for m in t.months], [(t.label(t.main), [value(t.main, ym.get(m)) for m in t.months])], t.main.fmt)
    out = [chart, peers, split, year]
    if lines:
        name, head, rows = dept.lines(v, uid, v.a, v.end)
        rows = sorted(rows, key=lambda r: str(r[0]), reverse=True) if rows and not isinstance(rows[0][0], int) else rows
        out.append(table(name, head, [r[1] for r in rows[:500]], f'Hiện 500 trên {len(rows)} dòng.' if len(rows) > 500 else '', wide=True, empty='Kỳ này chưa có dòng nào.'))
    return {'id': u.pk, 'name': u.display_name, 'dept': dept.code, 'dept_name': dept.name, 'clinic': u.home_clinic.name if u.home_clinic else '', 'kpis': t.kpis(roll(here, lambda f: 0).get(0, {}), old, uid), 'cards': out,
            'people': [{'id': x.pk, 'name': x.display_name} for x in t.people], 'note': t.note()}
