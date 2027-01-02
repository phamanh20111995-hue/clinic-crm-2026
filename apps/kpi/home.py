"""Màn Tổng quan. Người xem mọi bộ phận: hôm nay của cơ sở. Người khác: việc hôm nay và kết quả tháng này của mình, của nhóm."""
from collections import defaultdict
from datetime import time, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.cauhinh.services import get_setting
from apps.contracts.models import Contract, Deposit, Payment, Refund, TreatmentSession
from apps.customers.models import Complaint, Customer
from apps.quyen.services import scope

from . import people as team
from .base import View, first_of, heat, kh, kpi, last_of, line, table, value_text
from .reports import goal_card
from .rows import todo

WEEK = ('Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật')
INSIDE = ('confirmed', 'waiting_consult', 'waiting_treat', 'consulting', 'in_progress')


def cash_hours(v, day):
    """[(giờ trong ngày, tiền)]. Ghi vào hôm khác thì coi như thu cuối ngày."""
    out = []
    for qs, f, s in ((Payment.objects.filter(v.q('contract__clinic'), contract__is_deleted=False, received_at=day), 'total', 1), (Deposit.objects.filter(v.q(), is_deleted=False, received_at=day), 'amount', 1),
                     (Refund.objects.filter(v.q(), status='paid', paid_at=day), 'amount', -1)):
        for n, at in qs.values_list(f, 'closed_at' if s < 0 else 'created_at'):
            at = at and timezone.localtime(at)
            out.append((at.hour + at.minute / 60 if at and at.date() == day else 24, s * int(n)))
    return out


def day_row(v, day):
    """Các số của một ngày để đặt cạnh nhau."""
    s = v.shows(day, day)
    return [s['lich'], s['den'], s['vanglai'], s['huy'] + s['khong'], TreatmentSession.objects.filter(v.q('appointment__clinic'), is_deleted=False, date=day).count(),
            Contract.objects.filter(v.q(), is_deleted=False, created_at__date=day).count(), len(cash_hours(v, day)), Customer.objects.filter(is_deleted=False, created_at__date=day).count()]


def today(v):
    now = timezone.localtime()
    d, y, w, m = v.today, v.today - timedelta(days=1), v.today - timedelta(days=7), v.today + timedelta(days=1)
    t = now.hour + now.minute / 60
    a, b = get_setting('appt.hours')
    hours = list(range(a, min(b, 23) + 1))
    sums = lambda l, h: sum(n for x, n in l if x < h)                          # noqa: E731
    s, kpis, cards = v.shows(d, d), [], []
    here = list(v.visits(d, d).filter(status__in=INSIDE))
    slow = get_setting('report.wait_minutes')
    waits = sum(x.status in INSIDE[:3] and x.status_changed_at and (now - x.status_changed_at).total_seconds() > slow * 60 for x in here)
    tom = v.visits(m, m).exclude(status='cancelled')
    sess = lambda day: TreatmentSession.objects.filter(v.q('appointment__clinic'), is_deleted=False, date=day).count()          # noqa: E731
    if v.money:
        cash = {x: cash_hours(v, x) for x in (d, y, w)}
        got, was = sum(n for _, n in cash[d]), sums(cash[y], t)
        kpis.append(kpi('nay', 'Thực thu tới lúc này', got, 'd', was, 'hôm qua cùng giờ', 'ok'))
        ahead = [h for h in hours if h <= t + 1]
        cards.append(line('Thực thu cộng dồn trong ngày', [f'{h}h' for h in hours], [
            ('Hôm nay', [sums(cash[d], h) if h <= t else got if h - 1 < t else None for h in hours] if ahead else [None] * len(hours)),
            ('Hôm qua', [sums(cash[y], h) if h < hours[-1] else sum(n for _, n in cash[y]) for h in hours], 'cu'),
            (f'{WEEK[w.weekday()]} tuần trước', [sums(cash[w], h) if h < hours[-1] else sum(n for _, n in cash[w]) for h in hours], '3')], 'd'))
    ids = set(tom.values_list('customer', flat=True))
    owed = sum(x['debt'] for x in v.debts() if x['customer'] in ids) if v.money and ids else 0
    kpis += [kpi('den', 'Khách đã đến', s['den'], 'n', sub=f'trên {s["lich"]} lịch, còn {s["cho"]} lịch chưa tới'), kpi('dang', 'Đang chờ, đang làm', len(here), 'n', sub=f'{waits} khách chờ quá {slow} phút', tone='wa' if waits else '', more=False),
             kpi('hong', 'Huỷ, không đến', s['huy'] + s['khong'], 'n', more=False), kpi('buoi', 'Buổi đã làm', sess(d), 'n', sub=f'cả ngày hôm qua {sess(y)}'),
             kpi('mai', 'Ngày mai', tom.count(), 'n', sub=f'lịch; khách mai tới còn nợ {value_text(owed)}' if owed else 'lịch đã đặt', tone='bl', more=False)]
    hot = {x: defaultdict(int) for x in (y, d, m)}
    for at in v.visits(y, m).exclude(status='cancelled').values_list('scheduled_at', flat=True):
        at = timezone.localtime(at)
        hot[at.date()][at.hour] += 1
    hs = sorted({*hours, *(h for x in hot.values() for h in x)})
    cards.append(heat('Giờ nào đông khách', [f'{h}h' for h in hs], [(k, [hot[x].get(h, 0) for h in hs]) for k, x in (('Hôm qua', y), ('Hôm nay', d), ('Ngày mai', m))], 'n', 'Số lịch theo giờ hẹn. Hàng Ngày mai chỉ có lịch đã đặt.'))
    names = ('Lịch đã xếp', 'Khách đến', 'Khách vãng lai', 'Huỷ, không đến', 'Buổi đã làm', 'Đơn mới lập', 'Lần thu tiền', 'Data mới')
    rows = list(zip(names, *(day_row(v, x) for x in (d, y, w))))
    cards.append(table('So với các ngày khác', [('', 't'), ('Hôm nay', 'n'), ('Hôm qua', 'n'), (f'{WEEK[w.weekday()]} tuần trước', 'n')], [list(r) for r in rows if v.money or r[0] not in ('Đơn mới lập', 'Lần thu tiền')], 'Hôm nay tính tới lúc này, hai cột kia tính cả ngày. Data mới tính chung mọi cơ sở.'))
    side = ([goal_card(v, first_of(d), last_of(d))] if v.money else []) + [todo(v)]
    return {'kind': 'day', 'now': now, 'kpis': kpis, 'cards': cards, 'side': side}


def call_list(user, dept, go):
    """Việc gọi hôm nay, đúng danh sách ở tab Việc hôm nay."""
    from apps.customers.calling import PERM, work
    if not scope(user, PERM[dept]):
        return []
    return [{'label': g['label'], 'count': g['count'], 'tone': g['tone'], 'go': go} for g in work(user, dept)]


def visit_table(title, qs, when=True):
    rows = []
    for a in qs.select_related('customer', 'service').prefetch_related('services').order_by('scheduled_at')[:60]:
        tone = {'done': 'ok', 'cancelled': '', 'chua_chot': 'wa', 'pending': ''}.get(a.status, 'bl')
        rows.append([a.scheduled_at, kh(a.customer_id, a.customer.full_name), ', '.join(team.names(a)), {'v': 'Không đến' if a.status == 'cancelled' and a.cancel_reason == 'khong_den' else a.get_status_display(), 'tone': tone}])
    return table(title, [('Giờ', 'H'), ('Khách', 't'), ('Dịch vụ', 't'), ('Trạng thái', 't')], rows, empty='Không có lịch.')


def works(user, v):
    """(các bảng, danh sách việc) của hôm nay theo vai."""
    role, cards, out, d = user.role, [], [], v.today
    day = Appointment.objects.filter(scheduled_at__date=d)
    if role in ('TELE', 'LEAD_TELE'):
        out += call_list(user, 'tele', '/tele?tab=viec')
    if role in ('SALE', 'LEAD_SALE'):
        mine = Q(sale=user) | Q(sale__isnull=True, customer__sale=user)
        cards.append(visit_table('Khách của tôi hôm nay' if role == 'SALE' else 'Khách tư vấn hôm nay', day.filter(mine) if role == 'SALE' else v.visits(d, d).exclude(visit_type__in=team.treat_codes())))
        out += call_list(user, 'sale', '/sale?tab=viec')
        n = Contract.objects.filter(Q(nguoi_ban=user) | Q(created_by=user), is_deleted=False, approval_status='pending_kt').count()
        if n:
            out.append({'label': 'Đơn của tôi chờ kế toán duyệt', 'count': n, 'tone': 'wa', 'go': '/sale'})
    if role in ('CSKH', 'LEAD_CSKH'):
        out += call_list(user, 'cskh', '/cskh?tab=viec')
    if role in ('BS', 'KTV'):
        mine = Q(doctor=user) | Q(bs_dieu_tri=user) | Q(ktv=user)
        cards += [visit_table('Khách của tôi hôm nay', day.filter(mine)), visit_table('Ngày mai', Appointment.objects.filter(mine, scheduled_at__date=d + timedelta(days=1)).exclude(status='cancelled'))]
        n = Complaint.objects.filter(doctor=user, need_doctor=True, opinion='', deleted_at__isnull=True).exclude(status='xong').count()
        if n:
            out.append({'label': 'Khiếu nại chờ ý kiến của tôi', 'count': n, 'tone': 'rd', 'go': '/bac-si-ktv?tab=khieunai'})
        n = user.tua_allocations.filter(status='cho_xac_nhan').count()
        if n:
            out.append({'label': 'Tua chờ tôi xác nhận', 'count': n, 'tone': 'wa', 'go': '/chat'})
    if role == 'LE_TAN':
        cards.append(visit_table('Lịch hôm nay', v.visits(d, d)))
        n = v.visits(d - timedelta(days=30), d - timedelta(days=1)).filter(status='pending').count()
        if n:
            out.append({'label': 'Lịch cũ chưa ghi khách đến hay không', 'count': n, 'tone': 'rd', 'go': '/letan'})
    if role in ('TRUC_PAGE', 'LEAD_TRUC_PAGE'):
        from apps.inbox.core import attention
        n = attention(user)
        out.append({'label': 'Khách đang chờ trả lời, tới giờ nhắn lại', 'count': n, 'tone': 'rd' if n else '', 'go': '/truc-page'})
    if role in ('SEEDING', 'LEAD_SEEDING'):
        from apps.marketing.seed_chats import waiting
        n = waiting(user)
        out.append({'label': 'Khách nhắn nick chờ trả lời', 'count': n, 'tone': 'rd' if n else '', 'go': '/seeding'})
    if role in ('MKT', 'LEAD_MKT'):
        from django.db.models import F
        from apps.marketing.models import ContentTask, TaskStep
        mine = TaskStep.objects.filter(assignee=user, done_at__isnull=True, task__status__in=ContentTask.OPEN, order=F('task__current'))
        late = mine.filter(end__lt=timezone.now()).count()
        out += [{'label': 'Việc của tôi đang trễ', 'count': late, 'tone': 'rd' if late else '', 'go': '/marketing?tab=viec'}, {'label': 'Việc tới lượt tôi', 'count': mine.count(), 'tone': '', 'go': '/marketing?tab=viec'}]
    return cards, out


def mine(user):
    """Người không xem toàn bộ: tháng này của mình, hoặc của nhóm nếu là Lead."""
    v = View(user)
    v.a, v.b = first_of(v.today), last_of(v.today)
    p = last_of(v.a - timedelta(days=1))
    v.pa, v.pb = first_of(p), min(p, first_of(p) + (v.today - v.a))
    cards, out = works(user, v)
    todo_ = [{'type': 'todo', 'title': 'Việc hôm nay', 'rows': out}] if out or not cards else []
    lead = team.allowed(user)
    blocks = []
    for d in lead or team.own_depts(user):
        if lead:
            t = team.Team(v, d)
            if not t.people:
                continue
            by = team.roll(t.inside(v.a, v.end), lambda f: f[1])
            days = v.days(v.a, v.end)
            now = team.roll(t.inside(v.today, v.today), lambda f: f[0])
            cols = [c for c in t.cols if not c.den][:4]
            blocks.append({'name': d.name, 'kpis': t.kpis(t.total(), t.total(v.pa, v.pb)), 'cards': [
                table('Hôm nay từng người', [('Người', 't')] + [(t.label(c), c.fmt) for c in cols], [[{'v': u.display_name, 'ng': u.pk, 'bp': d.code}] + [team.value(c, now.get(u.pk)) for c in cols] for u in t.people]),
                line(d.day[0] + ', cả nhóm', [f'{x:%d/%m}' for x in days], [(d.day[0], [by.get(x, {}).get(d.day[1], 0) for x in days])])], 'note': t.note()})
        else:
            x = team.person(v, d, user.pk, lines=False)
            if x and (not d.busy or any(k['value'] for k in x['kpis'])):
                blocks.append({'name': d.name, 'kpis': x['kpis'], 'cards': [x['cards'][0], x['cards'][2]], 'note': x['note']})
    return {'kind': 'mine', 'now': timezone.localtime(), 'team': bool(lead), 'month': f'{v.a:%m/%Y}', 'cards': cards, 'side': todo_, 'blocks': blocks}


# ---- tóm tắt cuối ngày
def digest(force=False):
    """Mỗi ngày một lần, tới giờ đặt ở Cài đặt > Báo cáo. Tối đó không ai mở phần mềm thì sáng sau gửi bù."""
    from django.contrib.auth import get_user_model
    from apps.chat.events import EVENTS, rule
    from apps.chat.notifications import send_notification
    from .models import DayReport
    if not get_setting('report.digest'):
        return
    now = timezone.localtime()
    day = now.date()
    if now.time() < time.fromisoformat(get_setting('report.digest_at')):
        day -= timedelta(days=1)
        if not DayReport.objects.exists():             # mới cài: không gửi cho ngày trước khi cài
            return
    if DayReport.objects.filter(day__gte=day).exists() and not force:
        return
    _, new = DayReport.objects.get_or_create(day=day)
    if not new and not force:
        return
    for u in get_user_model().objects.filter(role__in=rule('report_day')['roles'], is_active=True):
        v = View(u, {'clinic': 'all'})
        v.today = v.a = v.b = v.end = day
        s = v.shows(day, day)
        wait = [x for x in todo(v)['rows'] if x['count']]
        words = ([f'Thu {value_text(v.paid(day, day))}'] if v.money else []) + [f'{s["den"]} khách đến', f'{s["huy"] + s["khong"] + (s["cho"] if day < now.date() else 0)} huỷ hoặc không đến', f'{v.visits(day + timedelta(days=1), day + timedelta(days=1)).exclude(status="cancelled").count()} lịch ngày {day + timedelta(days=1):%d/%m}']
        send_notification(u, EVENTS['report_day'].type, f'Tóm tắt ngày {day:%d/%m}', body=', '.join(words) + '. ' + ('Còn tồn: ' + ', '.join(f'{x["label"].lower()} {x["count"]}' for x in wait[:4]) + '.' if wait else 'Không có việc tồn.'), data={'day': day.isoformat()})
