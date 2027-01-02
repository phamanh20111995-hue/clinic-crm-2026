"""MỘT nơi định nghĩa mọi con số của Tổng quan và Báo cáo. Không màn nào tự cộng lại.

Thực thu = Sổ thu tiền: tiền khách trả + cọc nhận trong kỳ - tiền đã hoàn (phần trừ từ cọc vào đơn không tính lần hai).
Doanh số = đơn duyệt trong kỳ - giá trị khách trả lại trong kỳ, giống Sổ doanh thu.
Phiếu cũ chưa ghi cơ sở thì thuộc cơ sở chính."""
from collections import defaultdict
from datetime import date, timedelta

from django.db.models import BooleanField, Case, Count, F, Q, Sum, Value, When
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Clinic
from apps.accounts.scoping import accessible_clinic_ids, get_active_clinic
from apps.appointments.models import Appointment
from apps.cauhinh.services import catalog_data, get_setting
from apps.contracts.models import Contract, Deposit, Installment, Payment, Refund, TuaAllocation
from apps.inventory.models import StockEntry, StockMovement
from apps.inventory.stock import main_clinic
from apps.quyen.services import can

from .models import Goal

GONE = ('pending', 'cancelled')                 # chưa đến, hoặc đã huỷ
MET = ('consulting', 'waiting_treat', 'in_progress', 'done', 'chua_chot')      # đã được tư vấn
TIME = 62 * 6                                   # khoảng xem tối đa tính theo ngày


def fail(text):
    raise ValidationError({'detail': text})


def day_of(at):
    return timezone.localtime(at).date()


def first_of(d):
    return d.replace(day=1)


def add_months(d, n):
    k = d.year * 12 + d.month - 1 + n
    return date(k // 12, k % 12 + 1, 1)


def last_of(d):
    return add_months(d, 1) - timedelta(days=1)


def months_back(d, n=12):
    return [add_months(first_of(d), i - n + 1) for i in range(n)]


def parse(raw):
    try:
        return date.fromisoformat(raw) if raw else None
    except (TypeError, ValueError):
        fail('Ngày không hợp lệ.')


def pct(a, b):
    return round(a / b * 100, 1) if b else None


def cut(l, n=200):
    return l[:n]


class View:
    """Người xem, cơ sở, khoảng ngày của một lần mở báo cáo."""

    def __init__(self, user, params=None, clinic=None):
        p = params or {}
        self.user, self.today = user, timezone.localdate()
        ids = accessible_clinic_ids(user)
        if ids is not None and not ids and user.home_clinic_id:
            ids = [user.home_clinic_id]
        raw = clinic or p.get('clinic') or ''
        pick = int(raw) if str(raw).isdigit() else get_active_clinic() if raw != 'all' else None
        self.ids = [pick] if pick is not None and (ids is None or pick in ids) else ids
        self.clinics = list(Clinic.objects.filter(is_active=True, **({} if ids is None else {'pk__in': ids})).order_by('-is_main', 'name'))
        self.a, self.b = parse(p.get('from')) or first_of(self.today), parse(p.get('to')) or self.today
        self.pa, self.pb = parse(p.get('prev_from')), parse(p.get('prev_to'))
        if self.a > self.b:
            fail('Từ ngày phải trước đến ngày.')
        if (self.b - self.a).days > TIME * 5:
            fail('Chọn khoảng tối đa 5 năm.')
        self.end = min(self.b, self.today)
        self.money, self.profit = can(user, 'reports.revenue'), can(user, 'reports.profit')
        self._seen = None

    def at(self, clinic):
        v = View.__new__(View)
        v.__dict__.update(self.__dict__, ids=[clinic], _seen=None)
        return v

    def q(self, field='clinic'):
        if self.ids is None:
            return Q(pk__isnull=False)
        x = Q(**{f'{field}__in': self.ids})
        return x | Q(**{f'{field}__isnull': True}) if main_clinic() in self.ids else x

    @property
    def past(self):
        return bool(self.pa and self.pb)

    def days(self, a=None, b=None):
        a, b = a or self.a, b or self.b
        return [a + timedelta(days=i) for i in range((b - a).days + 1)]

    # ---- tiền
    def cash(self, a, b, by=None):
        """{ngày: thực thu}; by='way': {hình thức: tiền}."""
        out = defaultdict(int)
        pay = Payment.objects.filter(self.q('contract__clinic'), contract__is_deleted=False, received_at__range=(a, b))
        dep = Deposit.objects.filter(self.q(), is_deleted=False, received_at__range=(a, b))
        back = Refund.objects.filter(self.q(), status='paid', paid_at__range=(a, b))
        if by == 'way':
            t = pay.aggregate(cash=Sum('cash_amount'), transfer=Sum('transfer_amount'), card=Sum('card_amount'), installment=Sum('installment_amount'))
            for k, v in t.items():
                out[k] += int(v or 0)
            for m, amount, c, t in dep.values_list('method', 'amount', 'cash_amount', 'transfer_amount'):
                c = int(c if c or t else amount if m == 'cash' else 0)
                out['cash'] += c
                out['transfer'] += int(amount) - c
            for m, n in back.order_by().values_list('method').annotate(n=Sum('amount')):
                out['cash' if m == 'cash' else 'transfer'] -= int(n or 0)
            return dict(out)
        for qs, f, d, s in ((pay, 'total', 'received_at', 1), (dep, 'amount', 'received_at', 1), (back, 'amount', 'paid_at', -1)):
            for day, n in qs.order_by().values_list(d).annotate(n=Sum(f)):
                out[day] += s * int(n or 0)
        return dict(out)

    def paid(self, a, b):
        return sum(self.cash(a, b).values())

    def orders(self, a=None, b=None):
        qs = Contract.objects.filter(self.q(), approval_status='approved', is_deleted=False)
        return qs.filter(approved_at__date__range=(a, b)) if a else qs

    def returned(self, a, b):
        return int(Refund.objects.filter(self.q(), status='paid', contract__isnull=False, paid_at__range=(a, b)).aggregate(s=Sum('value'))['s'] or 0)

    def sold(self, a, b):
        """{ds, don, giam, hoan}"""
        t = self.orders(a, b).aggregate(s=Sum('final_amount'), n=Count('pk'), g=Sum('total_amount'))
        ds, goc = int(t['s'] or 0), int(t['g'] or 0)
        hoan = int(Refund.objects.filter(self.q(), status='paid', paid_at__range=(a, b)).aggregate(s=Sum('amount'))['s'] or 0)
        return {'ds': ds - self.returned(a, b), 'gop': ds, 'don': t['n'], 'giam': max(0, goc - ds), 'goc': goc, 'hoan': hoan}

    def costs(self, a, b):
        """Các khoản trừ khỏi thực thu: tua, vật tư, giá vốn hàng bán, phí."""
        tua = TuaAllocation.objects.filter(self.q('appointment__clinic'), appointment__scheduled_at__date__range=(a, b)).exclude(status__in=('tu_choi', 'huy')).aggregate(s=Sum('amount'))['s']
        move = StockMovement.objects.filter(self.q(), created_at__date__range=(a, b))
        add = lambda qs: -int(qs.aggregate(s=Sum(F('change') * F('cost_at_time')))['s'] or 0)     # noqa: E731
        out = StockEntry.objects.filter(kind='xuat').values('pk')
        vt = add(move.filter(Q(ref_type='appointment') | Q(ref_type='stock_entry', ref_id__in=out)))
        gv = add(move.filter(ref_type='contract'))
        card = Payment.objects.filter(self.q('contract__clinic'), contract__is_deleted=False, received_at__range=(a, b)).aggregate(s=Sum('card_fee'))['s']
        inst = Installment.objects.filter(self.q('payment__contract__clinic'), payment__contract__is_deleted=False, status='da_ve', actual_date__range=(a, b)).aggregate(s=Sum('pk_cost'))['s']
        return {'tua': int(tua or 0), 'vt': vt, 'gv': gv, 'phi': int(card or 0) + int(inst or 0)}

    def gross(self, a, b):
        return self.paid(a, b) - sum(self.costs(a, b).values())

    def debts(self):
        """Đơn khách còn nợ, tính tới hôm nay: [{id, no, customer, name, debt, due, seller, clinic}]"""
        qs = self.orders().order_by()
        ids, left = qs.values('pk'), {}
        rows = list(qs.select_related('customer', 'nguoi_ban', 'created_by'))
        for c in rows:
            left[c.pk] = int(c.final_amount)
        for model, cond, field, key, s in ((Payment, {}, 'total', 'contract', -1), (Deposit, {'status': 'da_dung', 'is_deleted': False}, 'amount', 'applied_contract', -1),
                                           (Refund, {'status': 'paid'}, 'value', 'contract', -1), (Refund, {'status': 'paid'}, 'amount', 'contract', 1), (Refund, {'status': 'paid'}, 'fee', 'contract', 1)):
            for pk, n in model.objects.filter(**{f'{key}__in': ids}, **cond).order_by().values_list(key).annotate(n=Sum(field)):
                left[pk] += s * int(n or 0)
        return sorted(({'id': c.pk, 'no': c.contract_no, 'customer': c.customer_id, 'name': c.customer.full_name, 'debt': left[c.pk], 'due': c.due_date,
                        'seller': getattr(c.nguoi_ban or c.created_by, 'display_name', ''), 'seller_id': c.nguoi_ban_id or c.created_by_id} for c in rows if left[c.pk] > 0), key=lambda x: -x['debt'])

    def held(self):
        """Tiền khách gửi trước: cọc đang giữ và buổi đã trả tiền mà chưa làm. {tien, buoi, khach, coc, goi}"""
        from apps.contracts.debt import unearned_of
        coc = int(Deposit.objects.filter(self.q(), status='giu', is_deleted=False).aggregate(s=Sum('amount'))['s'] or 0)
        rows = unearned_of(self.orders())
        return {'tien': coc + sum(r['value'] for r in rows), 'buoi': sum(r['sessions'] for r in rows), 'coc': coc, 'rows': rows}

    # ---- lượt khách
    def visits(self, a, b):
        return Appointment.objects.filter(self.q(), scheduled_at__date__range=(a, b))

    def shows(self, a, b):
        """{lich, den, huy, khong, cho, vanglai}: lịch đã qua giờ kết luận được thì mới tính không đến."""
        out = dict.fromkeys(('lich', 'den', 'huy', 'khong', 'cho', 'vanglai'), 0)
        for st, why, walk, past, n in self.visits(a, b).order_by().annotate(past=PAST(self.today)).values_list('status', 'cancel_reason', 'is_walkin', 'past').annotate(n=Count('pk')):
            out['lich'] += n
            k = state(st, why, past)
            out[k] += n
            out['vanglai'] += n if walk and k == 'den' else 0
        out['dat'] = out['den'] - out['vanglai'] + out['huy'] + out['khong']
        return out

    def seen(self):
        """{khách: [ngày đến, tăng dần]} toàn thời gian, trong các cơ sở đang xem."""
        if self._seen is None:
            got = defaultdict(set)
            for c, at in Appointment.objects.filter(self.q()).exclude(status__in=GONE).order_by().values_list('customer', 'scheduled_at'):
                got[c].add(day_of(at))
            self._seen = {c: sorted(d) for c, d in got.items()}
        return self._seen

    def fresh(self, a, b):
        """Khách đến lần đầu trong khoảng."""
        return {c: d[0] for c, d in self.seen().items() if a <= d[0] <= b}

    def back(self, a, b):
        """(số quay lại, số xét): khách đến lần đầu trong kỳ này lùi lại N ngày, có quay lại trong N ngày không."""
        n = timedelta(days=get_setting('report.back_days'))
        base = {c: d for c, d in self.seen().items() if a - n <= d[0] <= min(b, self.today) - n}
        return sum(len(d) > 1 and d[1] <= d[0] + n for d in base.values()), len(base)

    def goal(self, a, b):
        """Mục tiêu thực thu của các cơ sở đang xem, chỉ khi khoảng xem tròn tháng. None: chưa đặt."""
        if a.day != 1 or b != last_of(b):
            return None
        ids, total, m = [c.pk for c in self.clinics if self.ids is None or c.pk in self.ids], 0, a
        rows = list(Goal.objects.filter(clinic__in=ids, code='thu', month__lte=b))
        while m <= b:
            total += sum(live(rows, 'clinic_id', i, 'thu', m) or 0 for i in ids)
            m = add_months(m, 1)
        return total or None


def PAST(today):
    return Case(When(scheduled_at__date__lt=today, then=Value(True)), default=Value(False), output_field=BooleanField())


def state(status, why, past):
    if status == 'cancelled':
        return 'khong' if why == 'khong_den' else 'huy'
    return ('khong' if past else 'cho') if status == 'pending' else 'den'


def live(rows, field, pk, code, month):
    """Chỉ tiêu đang áp dụng ở tháng này: dòng gần nhất không muộn hơn tháng đó."""
    hit = [g for g in rows if getattr(g, field) == pk and g.code == code and g.month <= month]
    return max(hit, key=lambda g: g.month).value or None if hit else None


def is_treat(code):
    return catalog_data('visit_type', code).get('treat', code == 'dieu_tri')


def unit_price(course):
    return course.line.amount / course.line.qty if course.line_id and course.line.qty else 0


# ---- khối hiển thị: máy chủ trả sẵn, màn hình chỉ vẽ
def kpi(key, label, value, fmt='n', prev=None, sub='', tone='', low=False, more=True):
    return {'key': key, 'label': label, 'value': value, 'fmt': fmt, 'prev': prev, 'sub': sub, 'tone': tone, 'low': low, 'more': more}


def table(title, cols, rows, note='', key='', **k):
    """cols: [(chữ, kiểu)]; kiểu t chữ, n số, d tiền, p phần trăm, m phút, D ngày. Ô là giá trị hoặc {'v': giá trị, kh|don|ng|bp|tone: ...}."""
    return {'type': 'table', 'title': title, 'cols': [{'label': c[0], 'fmt': c[1]} for c in cols], 'rows': rows, 'note': note, 'key': key, **k}


def bars(title, rows, fmt='n', note='', **k):
    return {'type': 'bars', 'title': title, 'rows': [{'label': str(r[0]), 'value': r[1], 'sub': r[2] if len(r) > 2 else ''} for r in rows], 'fmt': fmt, 'note': note, **k}


def line(title, xs, series, fmt='n', note='', **k):
    """series: [(tên, [số], kiểu)]; kiểu '' chính, 'cu' kỳ trước, '2', '3'."""
    return {'type': 'line', 'title': title, 'xs': xs, 'series': [{'name': s[0], 'values': s[1], 'kind': s[2] if len(s) > 2 else ''} for s in series], 'fmt': fmt, 'note': note, **k}


def heat(title, cols, rows, fmt='n', note='', **k):
    return {'type': 'heat', 'title': title, 'cols': cols, 'rows': [{'label': r[0], 'values': r[1], **(r[2] if len(r) > 2 else {})} for r in rows], 'fmt': fmt, 'note': note, **k}


def kh(pk, name):
    return {'v': name, 'kh': pk}


def don(pk, no):
    return {'v': no, 'don': pk}


def value_text(n):
    return f'{round(n):,}'.replace(',', '.') + 'đ'
