"""Các mục của màn Báo cáo. Mỗi mục trả {kpis, cards}; số lấy từ base.View và people.Team."""
from collections import Counter, defaultdict
from datetime import timedelta

from django.db.models import Count, F, Min, Sum
from django.db.models.functions import ExtractHour, ExtractIsoWeekDay
from django.utils import timezone

from apps.accounts.models import ROLE_CHOICES
from apps.appointments.booking import open_hours
from apps.attendance.off import closed_at
from apps.cauhinh.services import catalog_name, get_setting
from apps.clinics.models import Room
from apps.contracts.models import TreatmentCourse, TreatmentSession, TuaAllocation
from apps.customers.models import CallHistory, Customer
from apps.inventory import stock
from apps.inventory.models import Product, StockLot, StockMovement, VisitMaterial
from apps.marketing import results as R

from . import people as team
from .base import GONE, add_months, bars, day_of, first_of, heat, is_treat, kpi, last_of, line, pct, table, unit_price

WAY = {'cash': 'Tiền mặt', 'transfer': 'Chuyển khoản', 'card': 'Thẻ, QR', 'installment': 'Trả góp'}
WEEK = ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')


def share(a, b):
    p = pct(a, b)
    return '' if p is None else f'{p:g}%'.replace('.', ',')


# ---- ô số dùng chung
class Nums:
    """Tính một lần cho kỳ này và kỳ trước, mục nào cần ô nào thì lấy."""

    def __init__(self, v):
        self.v = v
        self.spans = [(v.a, v.b), (v.pa, v.pb) if v.past else None]
        self.memo = {}

    def pair(self, name, fn):
        if name not in self.memo:
            self.memo[name] = [fn(*s) if s else None for s in self.spans]
        return self.memo[name]

    def sold(self, k):
        now, old = self.pair('sold', self.v.sold)
        return now[k], old and old[k]

    def shows(self, k):
        now, old = self.pair('shows', self.v.shows)
        return now[k], old and old[k]

    def one(self, key):
        v = self.v
        if key == 'ds':
            x, o = self.sold('ds')
            return kpi('ds', 'Doanh số', x, 'd', o, f'{self.sold("don")[0]} đơn')
        if key == 'thu':
            x, o = self.pair('thu', v.paid)
            return kpi('thu', 'Thực thu', x, 'd', o, tone='ok')
        if key == 'lai' and v.profit:
            x, o = self.pair('lai', v.gross)
            return kpi('lai', 'Lãi gộp ước tính', x, 'd', o)
        if key == 'no':
            l = self.memo.setdefault('debts', None) or v.debts()
            self.memo['debts'] = l
            return kpi('no', 'Khách còn nợ', sum(x['debt'] for x in l), 'd', sub=f'{len({x["customer"] for x in l})} khách, tính tới hôm nay', tone='wa' if l else '')
        if key == 'giu':
            h = self.memo.setdefault('held', None) or v.held()
            self.memo['held'] = h
            return kpi('giu', 'Tiền khách gửi trước', h['tien'], 'd', sub=f'{h["buoi"]} buổi chưa làm', tone='bl')
        if key == 'den':
            x, o = self.shows('den')
            return kpi('den', 'Lượt khách đến', x, 'n', o)
        if key == 'moi':
            x, o = self.pair('moi', lambda a, b: len(v.fresh(a, b)))
            return kpi('moi', 'Khách mới', x, 'n', o)
        if key == 've':
            (x, n), old = self.pair('ve', v.back)
            return kpi('ve', 'Khách quay lại', pct(x, n), 'p', old and pct(*old), f'{x} trên {n} khách' if n else 'chưa đủ ngày để tính')
        if key == 'tb':
            now, old = self.pair('sold', v.sold)
            return kpi('tb', 'Trung bình một đơn', round(now['gop'] / now['don']) if now['don'] else None, 'd', round(old['gop'] / old['don']) if old and old['don'] else None)
        if key == 'giam':
            now, old = self.pair('sold', v.sold)
            return kpi('giam', 'Đã giảm giá', now['giam'], 'd', old and old['giam'], f'{share(now["giam"], now["goc"])} giá gốc' if now['giam'] else '', low=True)
        if key == 'hoan':
            x, o = self.sold('hoan')
            return kpi('hoan', 'Đã hoàn khách', x, 'd', o, low=True)
        if key == 'khong':
            now, old = self.pair('shows', v.shows)
            x = pct(now['khong'], now['dat'])
            return kpi('khong', 'Tỷ lệ không đến', x, 'p', old and pct(old['khong'], old['dat']), f'{now["khong"]} trên {now["dat"]} lịch đặt trước', 'rd' if x and x > get_setting('report.no_show_pct') else '', low=True)

    def many(self, *keys):
        return [x for x in map(self.one, keys) if x]


PICK = ('ds', 'thu', 'lai', 'no', 'giu', 'den', 'moi', 've', 'tb', 'giam', 'hoan', 'khong')
FIRST = ('ds', 'thu', 'lai', 'no', 'giu', 'den', 'moi', 've')


def group_days(v, got, a, b):
    """[(nhãn, số)] theo ngày; khoảng dài hơn 3 tháng thì theo tháng."""
    if (b - a).days <= 92:
        return [(f'{d:%d/%m}', got.get(d, 0)) for d in v.days(a, b)]
    out, m = [], first_of(a)
    while m <= b:
        out.append((f'{m:%m/%y}', sum(n for d, n in got.items() if first_of(d) == m)))
        m = add_months(m, 1)
    return out


def cash_line(v):
    a, b = v.a, max(v.a, v.end)
    now = group_days(v, v.cash(a, b), a, b)
    title = 'Thực thu theo ngày' if (b - a).days <= 92 else 'Thực thu theo tháng'
    series = [('Kỳ này', [n for _, n in now])]
    if v.past:
        old = [n for _, n in group_days(v, v.cash(v.pa, v.pb), v.pa, v.pb)]
        series.append(('Kỳ trước', [old[i] if i < len(old) else None for i in range(len(now))], 'cu'))
    return line(title, [x for x, _ in now], series, 'd')


def goal_card(v, a=None, b=None):
    a, b = a or v.a, b or v.b
    g = v.goal(a, b)
    paid = v.paid(a, min(b, v.today)) if g else None
    whole = a.day == 1 and b == last_of(b)
    left = (b - v.today).days if a <= v.today <= b else 0
    return {'type': 'goal', 'title': f'Mục tiêu thực thu tháng {a:%m/%Y}' if (a.year, a.month) == (b.year, b.month) else 'Mục tiêu thực thu', 'value': paid, 'goal': g, 'left': left, 'whole': whole}


def main_service(rows):
    """{dịch vụ, hàng: tiền} của các dòng đơn, chia đúng theo giá trị đơn sau giảm."""
    out = defaultdict(int)
    for c in rows:
        l = [x for x in c.lines.all() if not x.is_gift]
        total, want = sum(x.amount for x in l), int(c.final_amount)
        for x in l:
            out[x] += x.amount * want / total if total else 0
    return out


def lines_of(v, a, b):
    return main_service(v.orders(a, b).prefetch_related('lines__service', 'lines__product'))


def by_name(l):
    out = defaultdict(int)
    for x, n in l.items():
        out[x.name] += n
    return sorted(((k, round(n)) for k, n in out.items()), key=lambda x: -x[1])


def funnel(v):
    rows, talk = [], set(CallHistory.objects.filter(kind='talk').values_list('customer', flat=True))
    for seed in (False, True):
        rows += list(R.customers(seed=seed).filter(lead_at__date__range=(v.a, v.b)).values_list('pk', 'booked_at', 'arrived_at', 'closed_at'))
    seen = v.seen()
    steps = [('Data mới', len(rows)), ('Gọi được', sum(r[0] in talk for r in rows)), ('Đặt lịch', sum(bool(r[1]) for r in rows)), ('Khách đến', sum(bool(r[2]) for r in rows)),
             ('Chốt đơn', sum(bool(r[3]) for r in rows)), ('Đến lại lần hai', sum(len(seen.get(r[0], ())) > 1 for r in rows))]
    return {'type': 'funnel', 'title': 'Từ data tới khách quay lại', 'rows': [{'label': k, 'value': n} for k, n in steps],
            'note': 'Theo dõi đúng số data để lại trong kỳ xem tới nay đi được tới đâu. Data chưa thuộc cơ sở nào nên tính chung mọi cơ sở.'}


def no_show_services(v, a, b):
    """{dịch vụ: {lich, huy, khong, dat}} của lịch đặt trước đã kết luận được."""
    out = defaultdict(lambda: dict.fromkeys(('dat', 'huy', 'khong'), 0))
    from .base import state
    for x in v.visits(a, b).filter(is_walkin=False).select_related('service').prefetch_related('services'):
        k = state(x.status, x.cancel_reason, day_of(x.scheduled_at) < v.today)
        if k == 'cho':
            continue
        for n in team.names(x) or ['Chưa chọn dịch vụ']:
            out[n]['dat'] += 1
            if k != 'den':
                out[n][k] += 1
    return out


def norm_rows(v, a, b):
    return list(VisitMaterial.objects.filter(v.q('appointment__clinic'), day__range=(a, b), service__isnull=False).order_by().values_list('product__name', 'product__unit').annotate(plan=Sum('plan'), used=Sum('qty')).filter(plan__gt=0))


def notes(v, nums):
    """Điều đáng chú ý: so với mức đặt ở Cài đặt > Báo cáo. Không dùng AI."""
    out, least = [], get_setting('report.min_sample')
    add = lambda tone, tag, text, go='': out.append({'tone': tone, 'tag': tag, 'text': text, 'go': go})      # noqa: E731
    say = lambda x: f'{x:g}%'.replace('.', ',')                                                             # noqa: E731
    now, old = nums.pair('thu', v.paid)
    if old and now < old * (1 - get_setting('report.drop_pct') / 100):
        add('rd', 'Cần xem', f'Thực thu giảm {round((old - now) / old * 100)}% so với kỳ trước', 'money')
    top, before = no_show_services(v, v.a, v.b), no_show_services(v, v.pa, v.pb) if v.past else {}
    bad = sorted(((pct(n['khong'], n['dat']), k) for k, n in top.items() if n['dat'] >= least), reverse=True)
    for p, k in bad[:2]:
        if p > get_setting('report.no_show_pct'):
            was = pct(before[k]['khong'], before[k]['dat']) if k in before else None
            add('rd', 'Cần xem', f'{k}: {say(p)} khách đặt mà không đến' + (f', kỳ trước {say(was)}' if was is not None else ''), 'visits')
    t = team.Team(v, team.DEPTS['cskh'], year=False)
    by = team.roll(t.inside(v.a, v.b), lambda f: f[0])
    for u in t.people:
        n = by.get(u.pk, {})
        p = pct(n.get('dung', 0), n.get('hen', 0))
        if n.get('hen', 0) >= least and p < get_setting('report.care_pct'):
            add('wa', 'Theo dõi', f'{u.display_name}, CSKH: gọi đúng hạn {say(p)}, mức đặt là {get_setting("report.care_pct")}%', 'people:cskh')
    for name, unit, plan, used in norm_rows(v, v.a, v.b):
        if used > plan * (1 + get_setting('report.norm_pct') / 100):
            add('wa', 'Theo dõi', f'{name}: dùng {stock.num(used)} {unit}, định mức {stock.num(plan)}', 'services')
    l = by_name(lines_of(v, v.a, v.b))
    if l:
        was = dict(by_name(lines_of(v, v.pa, v.pb))).get(l[0][0]) if v.past else None
        up = round((l[0][1] - was) / was * 100) if was else None
        add('ok', 'Tốt', f'{l[0][0]}: doanh số cao nhất' + (f', tăng {up}%' if up and up > 0 else ''), 'services')
    return {'type': 'notes', 'title': 'Đáng chú ý', 'rows': out[:8], 'note': 'Phần mềm tự so với mức đặt ở Cài đặt, không dùng AI.'}


def tab_sum(v):
    n = Nums(v)
    top = by_name(lines_of(v, v.a, v.b))
    total = sum(x for _, x in top)
    cards = [cash_line(v), goal_card(v), notes(v, n), funnel(v), bars('Dịch vụ, hàng bán nhiều nhất', [(k, x, share(x, total)) for k, x in top[:8]], 'd', go='services')]
    if len(v.clinics) > 1 and (v.ids is None or len(v.ids) > 1):
        cards.append(bars('Thực thu theo cơ sở', [(c.name, v.at(c.pk).paid(v.a, v.b)) for c in v.clinics], 'd', go='branches'))
    from .rows import todo
    cards.append(todo(v))
    return {'kpis': n.many(*PICK), 'first': FIRST, 'cards': cards}


def tab_money(v):
    n = Nums(v)
    ways = {k: x for k, x in v.cash(v.a, v.b, 'way').items() if x}
    kinds = defaultdict(int)
    for x, m in lines_of(v, v.a, v.b).items():
        kinds['Sản phẩm, thuốc' if x.kind == 'product' else 'Gói nhiều buổi' if x.qty > 1 else 'Dịch vụ lẻ'] += m
    k = n.one('no')
    age = dict.fromkeys(('Chưa hẹn ngày trả', 'Chưa đến hạn', 'Quá 1 đến 30 ngày', 'Quá 31 đến 60 ngày', 'Quá 61 đến 90 ngày', 'Quá trên 90 ngày'), 0)
    for x in n.memo['debts']:
        d = (v.today - x['due']).days if x['due'] else None
        age['Chưa hẹn ngày trả' if d is None else 'Chưa đến hạn' if d <= 0 else 'Quá 1 đến 30 ngày' if d <= 30 else 'Quá 31 đến 60 ngày' if d <= 60 else 'Quá 61 đến 90 ngày' if d <= 90 else 'Quá trên 90 ngày'] += x['debt']
    paid = sum(ways.values())
    cards = [cash_line(v), goal_card(v), bars('Khách trả bằng gì', [(WAY[w], x, share(x, paid)) for w, x in sorted(ways.items(), key=lambda y: -y[1])], 'd', 'Đã trừ tiền hoàn khách.'),
             bars('Bán loại gì', [(w, round(x), share(x, sum(kinds.values()))) for w, x in sorted(kinds.items(), key=lambda y: -y[1])], 'd'),
             bars('Nợ đã lâu chưa', [(w, x, share(x, k['value'])) for w, x in age.items() if x], 'd', 'Tính tới hôm nay, không theo kỳ.', empty='Không có khách nợ.')]
    if v.profit:
        c, now = v.costs(v.a, v.b), n.pair('thu', v.paid)[0]
        rows = [['Thực thu', now, pct(now, now)]] + [[t, -c[x], pct(c[x], now)] for x, t in (('tua', 'Tiền tua'), ('vt', 'Vật tư đã dùng'), ('gv', 'Giá vốn hàng bán'), ('phi', 'Phí thẻ, trả góp'))]
        rows.append([{'v': 'Còn lại', 'b': 1}, {'v': now - sum(c.values()), 'b': 1}, pct(now - sum(c.values()), now)])
        cards.append(table('Lãi gộp ước tính, trừ từng khoản', [('Khoản', 't'), ('Số tiền', 'd'), ('Trên thực thu', 'p')], rows, 'Chưa trừ hoa hồng, lương, thuê nhà, quảng cáo.'))
    end = first_of(min(v.b, v.today))
    ms = [add_months(end, i - 11) for i in range(12)]
    got = v.cash(ms[0], last_of(end))
    cards.append(line('12 tháng', [f'{m:%m/%y}' for m in ms], [('Thực thu', [sum(x for d, x in got.items() if first_of(d) == m) for m in ms])], 'd', wide=True))
    return {'kpis': n.many('ds', 'thu', 'lai', 'tb', 'giam', 'hoan', 'no', 'giu'), 'cards': cards}


GROUPS = {'than': 'Thân thiết, từ 4 ngày đến trong 12 tháng', 'chi': 'Chi nhiều, 20% cao nhất', 'mot': 'Mới đến một lần', '3t': '3 đến 6 tháng chưa đến', '6t': 'Trên 6 tháng chưa đến'}


def groups(v):
    """{nhóm: [khách]}, {khách: tiền 12 tháng}"""
    from apps.contracts.models import Payment, Refund
    since, seen, out, spend = v.today - timedelta(days=365), v.seen(), defaultdict(list), defaultdict(int)
    for c, n in Payment.objects.filter(v.q('contract__clinic'), contract__is_deleted=False, received_at__gte=since).order_by().values_list('contract__customer').annotate(n=Sum('total')):
        spend[c] += int(n or 0)
    for c, n in Refund.objects.filter(v.q(), status='paid', contract__isnull=False, paid_at__gte=since).order_by().values_list('customer').annotate(n=Sum('amount')):
        spend[c] -= int(n or 0)
    payers = sorted((c for c, n in spend.items() if n > 0), key=lambda c: -spend[c])
    out['chi'] = payers[:max(1, round(len(payers) * .2))] if payers else []
    for c, days in seen.items():
        if sum(d >= since for d in days) >= 4:
            out['than'].append(c)
        if len(days) == 1:
            out['mot'].append(c)
        gap = (v.today - days[-1]).days
        if 91 <= gap <= 182:
            out['3t'].append(c)
        elif gap > 182:
            out['6t'].append(c)
    return out, spend


def tab_customers(v):
    from .rows import idle
    n, seen = Nums(v), v.seen()
    came = lambda a, b: len({c for c, days in seen.items() if any(a <= d <= b for d in days)})         # noqa: E731
    each = lambda a, b: round(v.paid(a, b) / came(a, b)) if came(a, b) else None                         # noqa: E731
    x, o = n.pair('each', each)
    gone = idle(v)
    new = v.fresh(v.a, v.b)
    src = Counter()
    for s in Customer.objects.filter(pk__in=new).values_list('source', flat=True):
        src[catalog_name('source', s) or 'Chưa rõ'] += 1
    g, spend = groups(v)
    rows = [[{'v': t, 'rows': f'nhom.{k}'}, len(g[k]), sum(spend[c] for c in g[k])] for k, t in GROUPS.items()]
    first = {c: d[0] for c, d in seen.items()}
    months = [add_months(first_of(v.today), i - 11) for i in range(12)]
    grid = []
    for m in months:
        base = [c for c, d in first.items() if first_of(d) == m]
        cells = [len(base)]
        for k in (1, 2, 3, 6):
            ripe = add_months(m, k + 1) <= v.today                      # cả nhóm đã đủ k tháng
            cells.append(pct(sum(len(seen[c]) > 1 and seen[c][1] <= first[c] + timedelta(days=30 * k) for c in base), len(base)) if ripe and base else None)
        if base:
            grid.append((f'{m:%m/%Y}', cells))
    return {'kpis': n.many('moi', 'den', 've') + [
                kpi('each', 'Thực thu trung bình một khách', x, 'd', o, f'{came(v.a, v.b)} khách đã đến', more=False),
                kpi('vang', f'Quá {get_setting("report.idle_days")} ngày chưa đến', len(gone), 'n', sub='khách còn buổi chưa làm', tone='wa' if gone else '')],
            'cards': [bars('Khách mới từ nguồn nào', [(k, c, share(c, len(new))) for k, c in src.most_common()], 'n', empty='Kỳ này chưa có khách mới.'),
                      table('Nhóm khách', [('Nhóm', 't'), ('Số khách', 'n'), ('Chi trong 12 tháng', 'd')], rows, 'Một khách có thể nằm ở nhiều nhóm. Bấm tên nhóm để xem danh sách.'),
                      heat('Khách mới từng tháng, bao nhiêu phần trăm quay lại', ['Khách mới', '1 tháng', '2 tháng', '3 tháng', '6 tháng'], grid, 'p', 'Đọc theo hàng ngang: khách đến lần đầu tháng đó, sau từng ấy tháng bao nhiêu người đã đến lại. Ô trống là chưa đủ thời gian.', plain=1, wide=True)]}


def occupancy(v, a, b):
    """(số phút có khách, số phút mở cửa x số giường) ở phòng điều trị. Chưa khai giường thì mẫu số là 0."""
    used = total = 0
    ids = [c.pk for c in v.clinics]
    beds = defaultdict(int)
    for c, n in Room.objects.filter(clinic__in=ids, is_active=True).exclude(room_type='consultation').values_list('clinic', 'capacity'):
        beds[c] += max(n, 0)
    for c in ids:
        for d in v.days(a, min(b, v.today)) if beds[c] and a <= v.today else ():
            h = open_hours(c, d)
            if h and not closed_at(c, d):
                total += beds[c] * ((h[1].hour * 60 + h[1].minute) - (h[0].hour * 60 + h[0].minute))
    for x in v.visits(a, b).filter(clinic__in=[c for c in ids if beds[c]]).exclude(status__in=GONE).prefetch_related('services'):
        if is_treat(x.visit_type):
            used += team.worked(x)
    return used, total


def tab_visits(v):
    n = Nums(v)
    now, old = n.pair('shows', v.shows)
    fill = [pct(*occupancy(v, *s)) if s else None for s in n.spans]
    hot = defaultdict(int)
    for w, h, k in v.visits(v.a, v.b).exclude(status__in=GONE).order_by().annotate(w=ExtractIsoWeekDay('scheduled_at'), h=ExtractHour('scheduled_at')).values_list('w', 'h').annotate(n=Count('pk')):
        hot[w, h] += k
    hs = range(min((h for _, h in hot), default=9), max((h for _, h in hot), default=18) + 1)
    bad = no_show_services(v, v.a, v.b)
    rows = sorted(([k, x['dat'], x['huy'], x['khong'], {'v': pct(x['huy'] + x['khong'], x['dat']), 'tone': 'rd' if (pct(x['khong'], x['dat']) or 0) > get_setting('report.no_show_pct') and x['dat'] >= get_setting('report.min_sample') else ''}]
                   for k, x in bad.items()), key=lambda r: -(r[2] + r[3]))
    role, who = dict(ROLE_CHOICES), defaultdict(lambda: [0, 0])
    from .base import state
    for x in v.visits(v.a, v.b).select_related('booked_by'):
        k = state(x.status, x.cancel_reason, day_of(x.scheduled_at) < v.today)
        if k == 'cho':
            continue
        g = 'Khách vãng lai' if x.is_walkin else role.get(x.booked_by.role, '').replace('Lead ', '') if x.booked_by else 'Chưa rõ'
        who[g][0] += 1
        who[g][1] += k == 'den'
    why = Counter()
    for x in v.visits(v.a, v.b).filter(status='cancelled').select_related('end_reason'):
        why[x.end_reason.name if x.end_reason else 'Chưa ghi lý do'] += 1
    return {'kpis': [kpi('lich', 'Lịch trong kỳ', now['lich'], 'n', old and old['lich'], f'{now["cho"]} lịch chưa tới giờ' if now['cho'] else ''), n.one('den'),
                     n.one('khong'), kpi('huy', 'Khách huỷ', now['huy'], 'n', old and old['huy'], f'{share(now["huy"], now["dat"])} lịch đặt trước' if now['dat'] else '', low=True),
                     kpi('vl', 'Khách vãng lai', now['vanglai'], 'n', old and old['vanglai'], more=False),
                     kpi('lap', 'Lấp đầy giường', fill[0], 'p', fill[1], 'theo số giường đã khai' if fill[0] is not None else 'chưa khai giường điều trị', more=False)],
            'cards': [heat('Thứ nào, giờ nào đông', [f'{h}h' for h in hs], [(WEEK[w - 1], [hot.get((w, h), 0) for h in hs]) for w in range(1, 8)], 'n', 'Số khách đến trong kỳ, theo giờ hẹn.'),
                      table('Huỷ, không đến theo dịch vụ', [('Dịch vụ', 't'), ('Lịch đặt trước', 'n'), ('Huỷ', 'n'), ('Không đến', 'n'), ('Tỷ lệ', 'p')], rows[:20], 'Chỉ tính lịch đặt trước đã qua.', empty='Kỳ này chưa có lịch đặt trước.'),
                      table('Lịch do ai đặt', [('Người đặt', 't'), ('Lịch', 'n'), ('Khách đến', 'n'), ('Tỷ lệ đến', 'p')], [[k, a, b, pct(b, a)] for k, (a, b) in sorted(who.items(), key=lambda x: -x[1][0])], empty='Kỳ này chưa có lịch.'),
                      bars('Lý do huỷ, không đến', [(k, c, share(c, sum(why.values()))) for k, c in why.most_common(10)], 'n', empty='Không có lịch huỷ.')]}


def service_rows(v, a, b):
    """{dịch vụ: {buoi, tien, vt, tua, phut}} của các buổi đã làm trong kỳ."""
    out = defaultdict(lambda: dict.fromkeys(('buoi', 'tien', 'vt', 'tua', 'phut'), 0))
    ss = list(TreatmentSession.objects.filter(v.q('appointment__clinic'), is_deleted=False, date__range=(a, b)).select_related('course__service', 'course__line', 'appointment').prefetch_related('appointment__services'))
    per = Counter(s.appointment_id for s in ss if s.appointment_id)
    tua = dict(TuaAllocation.objects.filter(appointment__in=per).exclude(status__in=('tu_choi', 'huy')).order_by().values_list('appointment').annotate(n=Sum('amount')))
    for s in ss:
        x = out[s.course.service]
        x['buoi'] += 1
        x['tien'] += unit_price(s.course)
        if s.appointment_id:
            x['tua'] += int(tua.get(s.appointment_id) or 0) / per[s.appointment_id]
            x['phut'] += team.worked(s.appointment) / per[s.appointment_id]
    for sv, n in VisitMaterial.objects.filter(v.q('appointment__clinic'), day__range=(a, b), service__isnull=False).order_by().values_list('service').annotate(n=Sum(F('taken') * F('product__cost_price'))):
        for s in out:
            if s.pk == sv:
                out[s]['vt'] += int(n or 0)
    return out


def stock_value(v):
    return int(StockLot.objects.filter(v.q(), qty__gt=0).aggregate(s=Sum(F('qty') * F('product__cost_price')))['s'] or 0)


def waste(v, a, b):
    """Hàng huỷ cộng hàng thiếu khi kiểm kho, theo giá vốn."""
    return -int(StockMovement.objects.filter(v.q(), created_at__date__range=(a, b), reason__in=('huy', 'kiem_ke'), change__lt=0).aggregate(s=Sum(F('change') * F('cost_at_time')))['s'] or 0)


def idle_goods(v, days=60):
    since = timezone.now() - timedelta(days=days)
    got = StockLot.objects.filter(v.q(), qty__gt=0).order_by().values('product').annotate(n=Sum('qty'), m=Min('product__created_at')).values_list('product', 'n', 'm')
    move = set(StockMovement.objects.filter(v.q(), change__lt=0, created_at__gte=since).exclude(reason__in=('chuyen_di', 'sua')).values_list('product', flat=True))
    name = {p.pk: p for p in Product.objects.filter(pk__in=[g[0] for g in got])}
    came = dict(StockMovement.objects.filter(v.q(), change__gt=0).order_by().values_list('product').annotate(n=Min('created_at')))
    return sorted(((name[p], n) for p, n, _ in got if p not in move and came.get(p, since) < since), key=lambda x: -x[0].cost_price * x[1])


def tab_services(v):
    n, rows = Nums(v), service_rows(v, v.a, v.b)
    done = [sum(x['buoi'] for x in rows.values()), TreatmentSession.objects.filter(v.q('appointment__clinic'), is_deleted=False, date__range=(v.pa, v.pb)).count() if v.past else None]
    sold = Counter()
    for c in TreatmentCourse.objects.filter(contract__in=v.orders(v.a, v.b), is_deleted=False).select_related('service'):
        sold[c.service] += c.so_buoi
    bought = sum(sold.values())
    cols, body = [('Dịch vụ', 't'), ('Buổi đã làm', 'n'), ('Buổi đã bán', 'n'), ('Giá một buổi', 'd')] + ([('Vật tư', 'd'), ('Tiền tua', 'd'), ('Còn lại', 'd'), ('Phần còn lại', 'p'), ('Còn lại mỗi giờ', 'd')] if v.profit else []) + [('Làm trong', 'm')], []
    for s in {*rows, *sold}:
        x = rows.get(s) or dict.fromkeys(('buoi', 'tien', 'vt', 'tua', 'phut'), 0)
        k = x['buoi']
        avg = lambda f: round(x[f] / k) if k else None                      # noqa: E731
        left = round((x['tien'] - x['vt'] - x['tua']) / k) if k else None
        body.append([s.name, k, sold.get(s, 0), avg('tien')] + ([avg('vt'), avg('tua'), {'v': left, 'b': 1}, pct(x['tien'] - x['vt'] - x['tua'], x['tien']), round((x['tien'] - x['vt'] - x['tua']) / x['phut'] * 60) if x['phut'] else None] if v.profit else []) + [avg('phut')])
    body.sort(key=lambda r: -r[1])
    cost = v.costs(v.a, v.b)['vt']
    kpis = [kpi('buoi', 'Buổi đã làm', done[0], 'n', done[1]), kpi('ban', 'Buổi đã bán', bought, 'n', sub=f'đã làm bằng {share(done[0], bought)} số bán' if bought else '', more=False), n.one('giu'),
            kpi('ton', 'Giá trị hàng tồn', stock_value(v), 'd', sub='theo giá vốn, tới hôm nay', more=False), kpi('vt', 'Vật tư đã dùng', cost, 'd', more=False),
            kpi('hao', 'Thất thoát kho', waste(v, v.a, v.b), 'd', waste(v, v.pa, v.pb) if v.past else None, 'hàng huỷ, thiếu khi kiểm', low=True)]
    over = lambda p, u: {'v': round((u - p) / p * 100), 'fmt': 'c', 'low': True, 'tone': 'rd' if u > p * (1 + get_setting('report.norm_pct') / 100) else ''}      # noqa: E731
    return {'kpis': kpis, 'cards': [
        table('Từng dịch vụ', cols, body, 'Giá một buổi là giá khách mua sau giảm.' + (' Vật tư theo số đã trừ kho. Còn lại mỗi giờ giúp chọn dịch vụ nên ưu tiên khi giường kín lịch. Chưa trừ hoa hồng, lương, thuê nhà.' if v.profit else ''), wide=True, empty='Kỳ này chưa làm buổi nào.'),
        table('Vật tư so với định mức', [('Vật tư', 't'), ('Định mức', 'n'), ('Thực dùng', 'n'), ('Lệch', 'n')], sorted(([f'{a}, {u}', p, d, over(p, d)] for a, u, p, d in norm_rows(v, v.a, v.b)), key=lambda r: -r[3]['v']), go='/ketoan?tab=dinhmuc', go_text='Mở Kho', empty='Chưa có buổi nào dùng vật tư có định mức.'),
        table('Hàng nằm lâu, không bán không dùng', [('Hàng', 't'), ('Còn', 't'), ('Giá trị', 'd')], [[p.name, f'{stock.num(q)} {p.unit}', int(p.cost_price * q)] for p, q in idle_goods(v)[:15]], 'Có trong kho hơn 60 ngày và 60 ngày qua không xuất lần nào.', go='/ketoan?tab=ton', go_text='Mở Kho', empty='Không có.')]}


def tab_people(v, dept=None):
    depts = team.allowed(v.user)
    menu = [{'code': d.code, 'name': d.name} for d in depts]
    if dept is None:
        if len(depts) != 1:
            return {'depts': menu, 'kpis': [], 'cards': [team.overview(v, depts)]}
        dept = depts[0]
    t = team.Team(v, dept)
    return {'depts': menu, 'dept': dept.code, 'goals': sorted(set(dept.goals.values())), 'kpis': t.kpis(t.total(), t.total(v.pa, v.pb) if v.past else None) if t.people else [], 'cards': [{**t.board(), 'wide': True}] + ([{**t.year(), 'wide': True}] if t.people else [])}


def tab_branches(v):
    cs = [c for c in v.clinics if v.ids is None or c.pk in v.ids]
    spans, cols = [v.at(c.pk) for c in cs], [('', 't')] + [(c.name, 'n') for c in cs]
    for x in spans:
        x.clinics = [c for c in cs if x.ids == [c.pk]]
    rows = []
    add = lambda label, fmt, fn: rows.append([label] + [{'v': fn(x), 'fmt': fmt} for x in spans])        # noqa: E731
    shows = {id(x): x.shows(v.a, v.b) for x in spans}
    goal = lambda x: x.goal(v.a, v.b)                                                                      # noqa: E731
    add('Doanh số', 'd', lambda x: x.sold(v.a, v.b)['ds'])
    add('Thực thu', 'd', lambda x: x.paid(v.a, v.b))
    if v.profit:
        add('Lãi gộp ước tính', 'd', lambda x: x.gross(v.a, v.b))
    add('Đạt mục tiêu', 'p', lambda x: pct(x.paid(v.a, v.b), goal(x)) if goal(x) else None)
    add('Khách còn nợ', 'd', lambda x: sum(d['debt'] for d in x.debts()))
    add('Lượt khách đến', 'n', lambda x: shows[id(x)]['den'])
    add('Khách mới', 'n', lambda x: len(x.fresh(v.a, v.b)))
    add('Tỷ lệ không đến', 'p', lambda x: pct(shows[id(x)]['khong'], shows[id(x)]['dat']))
    add('Khách quay lại', 'p', lambda x: pct(*x.back(v.a, v.b)))
    add('Buổi đã làm', 'n', lambda x: TreatmentSession.objects.filter(x.q('appointment__clinic'), is_deleted=False, date__range=(v.a, v.b)).count())
    add('Lấp đầy giường', 'p', lambda x: pct(*occupancy(x, v.a, v.b)))
    from apps.customers.models import Complaint
    add('Khiếu nại', 'n', lambda x: Complaint.objects.filter(x.q(), kind='khieu_nai', deleted_at__isnull=True, received_at__date__range=(v.a, v.b)).count())
    a, b = v.a, max(v.a, v.end)
    days = [group_days(x, x.cash(a, b), a, b) for x in spans]
    return {'kpis': [], 'cards': [table('So các cơ sở', cols, rows, wide=True), line('Thực thu của từng cơ sở', [k for k, _ in days[0]] if days else [], [(c.name, [n for _, n in d], str(i + 1) if i else '') for i, (c, d) in enumerate(zip(cs[:3], days))], 'd', wide=True)]}


TABS = {'sum': tab_sum, 'money': tab_money, 'customers': tab_customers, 'visits': tab_visits, 'services': tab_services, 'branches': tab_branches}
MONEY = {'sum', 'money', 'customers', 'services', 'branches'}        # các mục có tiền: cần thêm quyền xem doanh thu
