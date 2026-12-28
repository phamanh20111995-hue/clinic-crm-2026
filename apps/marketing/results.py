"""MỘT nơi tính kết quả quảng cáo: SĐT, đặt lịch, khách đến, khách chốt của từng chương trình, nền tảng.

- SĐT tính theo ngày khách để lại số. Khách đổi sang chương trình mới (nhắn lại) thì theo ngày nhắn lại.
- Khách đến, chốt tính vào tháng nào do Cài đặt chọn: tháng để lại số (đến ngày chốt), luôn tháng để lại số, hoặc tháng xảy ra.
- Mỗi khách chỉ đếm một lần ở mỗi mục. Nền tảng suy từ nguồn khách (Cài đặt > Nền tảng quảng cáo)."""
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta

from django.db.models import CharField, DateTimeField, Exists, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import Clinic
from apps.appointments.models import Appointment
from apps.cauhinh.services import catalog_items, get_setting
from apps.contracts.models import Contract, Deposit, Payment, Refund
from apps.customers.models import Customer, CustomerTouch

from . import planning as P

SEED = '~seed'          # nguồn của khách do seeding xin được số, không thuộc chương trình, nền tảng nào
KEYS = ('leads', 'booked', 'arrived', 'closed')
ALL = (*KEYS, 'pay', 'far')
VISIT = {'arrived': {'exclude': ('pending', 'cancelled')}, 'consult': {'only': ('consulting', 'waiting_treat', 'in_progress', 'done', 'chua_chot')},
         'done': {'only': ('done', 'chua_chot')}}


def source_map():
    """{mã nguồn khách: mã nền tảng}"""
    return {s: i.code for i in catalog_items('mkt_platform') for s in i.data.get('sources', [])}


def customers(seed=False):
    """Khách được tính là SĐT, kèm lead_at (lúc để lại số) và mốc đặt lịch, đến, chốt đầu tiên kể từ hôm đó.
    seed=True: khách của seeding, tính từ lúc nhắn nick. Khách seeding sau đó chuyển hẳn sang chương trình quảng cáo thì về lại quảng cáo."""
    qs = Customer.objects.filter(is_deleted=False).exclude(status__in=get_setting('mkt.lead_skip')).order_by()
    moved = Q(program_at__gt=F('seed_lead__at'))
    if seed:
        qs = qs.filter(seed_lead__isnull=False).exclude(moved & Q(program_at__isnull=False)).annotate(lead_at=F('seed_lead__at'))
    else:
        qs = qs.filter(Q(seed_lead__isnull=True) | Q(seed_lead__is_new=False) | moved).annotate(lead_at=Coalesce('program_at', 'created_at', output_field=DateTimeField()))
    # khách cũ nhắn lại: nền tảng tính theo nguồn của lần nhắn đó, không theo nguồn lúc tạo hồ sơ
    again = CustomerTouch.objects.filter(customer=OuterRef('pk'), created_at=OuterRef('program_at')).exclude(source='').values('source')[:1]
    qs = qs.annotate(lead_source=Coalesce(Subquery(again), 'source', output_field=CharField()))
    visits = Appointment.objects.filter(customer=OuterRef('pk'), scheduled_at__date__gte=OuterRef('lead_at__date'))
    rule = VISIT[get_setting('mkt.arrive_when')]
    came = visits.exclude(status__in=rule['exclude']) if 'exclude' in rule else visits.filter(status__in=rule['only'])
    when = get_setting('mkt.close_when')
    deals = Contract.objects.filter(customer=OuterRef('pk'), is_deleted=False, created_at__gte=OuterRef('lead_at'))
    deals = deals.filter(approval_status__in=('pending_kt', 'approved')) if when == 'submitted' else deals.filter(approval_status='approved')
    if when == 'paid':
        deals = deals.filter(Exists(Payment.objects.filter(contract=OuterRef('pk'))))
    at = Coalesce('created_at', 'approved_at') if when == 'submitted' else Coalesce('approved_at', 'created_at')
    first = lambda q, f: Subquery(q.order_by(f).values(f)[:1])
    return qs.annotate(booked_at=first(visits, 'created_at'), arrived_at=first(came, 'scheduled_at'),
                       closed_at=first(deals.annotate(at=at), 'at'))


def counted_day(lead, event):
    """Ngày mà một lần đến, chốt được tính vào."""
    rule = get_setting('mkt.event_month')
    if rule == 'event':
        return event
    if rule == 'cutoff' and event > P.next_month(lead).replace(day=get_setting('mkt.cutoff_day')):
        return event                                                   # quá ngày chốt thì tính vào tháng khách đến
    return lead


def _day(at):
    return timezone.localtime(at).date()


def _place(name):
    """Tên tỉnh bỏ dấu, bỏ chữ tỉnh, thành phố để so với nhau."""
    text = unicodedata.normalize('NFD', (name or '').lower().replace('đ', 'd'))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'^(thanh pho|tinh|tp\.?)\s*|[^a-z]', '', text.strip())


def _payments():
    """{khách: [(ngày, tiền)]}: tiền thu thật của đơn đã duyệt, gồm cọc đã trừ vào đơn; tiền đã hoàn là số âm."""
    out, orders = defaultdict(list), {'contract__approval_status': 'approved', 'contract__is_deleted': False}
    if get_setting('mkt.money_orders') == 'first':
        orders['contract__sale_round'] = 'sale'
    for c, day, at, n in Payment.objects.filter(**orders).order_by().values_list('contract__customer', 'received_at', 'created_at', 'total'):
        out[c].append((day or _day(at), int(n)))
    for c, day, at, n in Deposit.objects.filter(status='da_dung', is_deleted=False, **{f'applied_{k}': v for k, v in orders.items()}).values_list(
            'applied_contract__customer', 'received_at', 'created_at', 'amount'):
        out[c].append((day or _day(at), int(n)))
    if get_setting('mkt.money_refund'):
        for c, day, at, n in Refund.objects.filter(status='paid', **orders).order_by().values_list('customer', 'paid_at', 'created_at', 'amount'):
            out[c].append((day or _day(at), -int(n)))
    return out


class Book:
    """Sổ kết quả: từng ngày, từng chương trình, nền tảng, nguồn khách. Tháng đã chốt đọc số đã khoá, tháng chưa chốt tính tại chỗ.
    Khách không thuộc chương trình nào thì chương trình = 0. Tạo một lần cho mỗi yêu cầu rồi dùng lại."""

    def __init__(self):
        from .models import MonthClose
        self.closed = {m.month: m for m in MonthClose.objects.all()}
        self._live = None

    @property
    def live(self):
        if self._live is None:
            pf, pays, out = source_map(), _payments(), defaultdict(lambda: dict.fromkeys(ALL, 0))
            near = {_place(p) for p in Clinic.objects.filter(is_active=True).values_list('province', flat=True)} - {''}
            fields = ('pk', 'program', 'lead_source', 'lead_at', 'province', 'seed_lead__at', 'program_at', 'booked_at', 'arrived_at', 'closed_at')
            rows = [(r, False) for r in customers().values_list(*fields)] + [(r, True) for r in customers(seed=True).values_list(*fields)]
            for (pk, pid, source, lead_at, province, seed_at, program_at, *marks), seed in rows:
                lead, key = _day(lead_at), (0, '', SEED) if seed else (pid or 0, pf.get(source, '') if pid else '', source)
                # số cũ nay nhắn nick và tính cho seeding: từ hôm đó trở đi không cộng cho nơi cũ nữa
                stop = seed_at if seed_at and not seed and not (program_at and program_at > seed_at) else None
                out[(*key, lead)]['leads'] += 1
                out[(*key, lead)]['far'] += int(bool(near and _place(province) and _place(province) not in near))
                for k, at in zip(KEYS[1:], marks):
                    if at and not (stop and at >= stop):
                        out[(*key, counted_day(lead, _day(at)))][k] += 1
                for day, n in pays.get(pk, ()):
                    if day >= lead and not (stop and day >= _day(stop)):
                        out[(*key, counted_day(lead, day))]['pay'] += n
            self._live = dict(out)
        return self._live

    def rows(self, start=None, end=None):
        """[(chương trình, nền tảng, nguồn, ngày, {leads, booked, arrived, closed, pay})], end không tính."""
        inside = lambda d: (start is None or d >= start) and (end is None or d < end)
        out = [(*k, v) for k, v in self.live.items() if inside(k[3]) and P.first_of(k[3]) not in self.closed]
        for m in self.closed.values():
            for pid, pf, source, day, *n in m.rows:
                day = date.fromisoformat(day)
                if inside(day):
                    out.append((pid, pf, source, day, dict(zip(ALL, n))))
        return out

    def sum(self, start, end, key):
        """Cộng theo key(chương trình, nền tảng, nguồn, ngày); key trả None thì bỏ."""
        out = defaultdict(lambda: dict.fromkeys(ALL, 0))
        for *k, v in self.rows(start, end):
            g = key(*k)
            if g is not None:
                for x in ALL:
                    out[g][x] += v[x]
        return dict(out)

    def freeze(self, month):
        return [[pid, pf, source, day.isoformat(), *(v[k] for k in ALL)] for pid, pf, source, day, v in self.rows(month, P.next_month(month))]


def tally(month, book=None):
    """({(chương trình, nền tảng): số}, {(chương trình, nền tảng, ngày): số}) của một tháng, chỉ khách có chương trình."""
    book, end = book or Book(), P.next_month(month)
    return (book.sum(month, end, lambda pid, pf, s, d: (pid, pf) if pid else None), book.sum(month, end, lambda pid, pf, s, d: (pid, pf, d) if pid else None))


def by_month(pid, book=None):
    return (book or Book()).sum(None, None, lambda p, pf, s, d: P.first_of(d) if p == pid else None)


def unassigned(month):
    """Khách có nguồn thuộc một nền tảng quảng cáo mà chưa rõ chương trình."""
    return customers().filter(program__isnull=True, source__in=source_map(), lead_at__date__gte=month, lead_at__date__lt=P.next_month(month))


def health(budget, target, cost, got, start, end, month):
    """Tình trạng một dòng đang chạy: (mức, lý do). Ngưỡng nằm trong Cài đặt."""
    today, last = timezone.localdate(), min(end or P.next_month(month), P.next_month(month) - timedelta(days=1))
    if not budget or not target or start > today:
        return None
    pace = min(1, max(.05, ((min(today, last) - start).days + 1) / max(1, (last - start).days + 1)))
    bad = []
    if cost > budget * get_setting('mkt.over_pct') / 100:
        bad.append('vượt ngân sách')
    if got and cost / got > budget / target * (1 + get_setting('mkt.cpl_over_pct') / 100):
        bad.append('SĐT đắt')
    ratio = got / (target * pace) * 100
    if ratio < get_setting('mkt.lead_low_pct'):
        bad.append('thiếu SĐT')
    if bad:
        return {'level': 'rd', 'text': ', '.join(bad)}
    return {'level': 'wa', 'text': 'chậm hơn nhịp'} if ratio < get_setting('mkt.lead_slow_pct') else {'level': 'ok', 'text': 'đúng nhịp'}


# ---- chọn chương trình cho khách ----
def choices():
    """Chương trình chọn được khi tạo khách: đang dùng, đã bắt đầu, chưa kết thúc quá số ngày cho phép."""
    from .models import Program
    today = timezone.localdate()
    keep, by_pf, run = today - timedelta(days=get_setting('mkt.program_after_days')), defaultdict(list), defaultdict(list)
    for s, pf in source_map().items():
        by_pf[pf].append(s)
    offers = {}
    for item, line, offer in P.running(P.first_of(today)):
        run[item.program_id].append(line)
        offers[item.program_id] = {'offer': offer, 'condition': item.condition if offer else ''}
    out = []
    for p in Program.objects.filter(is_active=True).select_related('service'):
        if (p.start and p.start > today) or (p.end and p.end < keep):
            continue
        lines = run.get(p.pk, [])
        sources = [s for x in lines for s in by_pf[x.platform]] or [s for l in by_pf.values() for s in l]
        out.append({'id': p.pk, 'name': p.name, 'sources': sources, 'service': p.service.name if p.service else '', 'ended': bool(p.end and p.end < today),
                    'running': bool(lines), 'runners': {x.platform: x.runner for x in lines if x.runner}, 'advice': p.info.get('tu_van', ''),
                    **offers.get(p.pk, {'offer': '', 'condition': ''})})
    return sorted(out, key=lambda x: (not x['running'], x['name']))


def runner_of(program_id, source):
    """Nhân viên Ads đang chạy chương trình này trên nền tảng của nguồn khách."""
    c = next((x for x in choices() if x['id'] == program_id), None)
    u = c and c['runners'].get(source_map().get(source))
    return u if u and u.role == 'MKT' else None
