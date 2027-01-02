"""Số của Marketing để theo dõi: tháng này so với kế hoạch, phễu, quảng cáo, chi phí khác, chốt tháng.
Mục tiêu lấy từ kế hoạch tháng đã duyệt, không nhập ở đây. Kết quả lấy từ results.Book."""
from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.contracts.models import ExpenseRequest
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import campaigns
from . import planning as P
from . import results as R
from .flow import Team, fail
from .work_views import people_load
from .assets import consent_alerts
from .models import AdCost, ContentTask, Decision, Hire, MktRequest, MonthClose, Plan, Program, SeedPost, TaskStep


def _all_only(user):
    if scope(user, 'mkt.read') == 'mine':
        raise PermissionDenied('Bạn không xem được số liệu Marketing.')


def chat_platforms():
    return {i.code for i in catalog_items('mkt_platform') if 'msg' in i.data.get('cols', [])}


def dots(n):
    return f'{round(n):,}'.replace(',', '.')


def cutoff(month):
    return P.next_month(month).replace(day=get_setting('mkt.cutoff_day'))


def spent(start, end, key, programs=None):
    """{nhóm: {cost, msg, view, click, mcost}}. mcost: chi phí của nền tảng có tin nhắn."""
    chat, out = chat_platforms(), defaultdict(lambda: dict.fromkeys(('cost', 'msg', 'view', 'click', 'mcost'), 0))
    qs = AdCost.objects.filter(**({'date__gte': start} if start else {}), **({'date__lt': end} if end else {}))
    for pid, pf, day, cost, msg, view, click in qs.values_list('program', 'platform', 'date', 'cost', 'msg', 'view', 'click'):
        if programs is None or pid in programs:
            x = out[key(pid, pf, '', day)]
            x['cost'] += cost or 0
            x['msg'] += msg or 0
            x['view'] += view or 0
            x['click'] += click or 0
            x['mcost'] += (cost or 0) if pf in chat else 0
    return out


# ---- chi phí khác ----
def expenses(month, end=None):
    """Từng lần chi của các loại chi thuộc Marketing từ đầu tháng (hoặc ngày) đến trước end, và đề xuất chưa chi. kind: ads = nạp tài khoản, other = chi khác."""
    end, kinds = end or P.next_month(month), {**{c: 'other' for c in get_setting('mkt.expense_other')}, **{c: 'ads' for c in get_setting('mkt.expense_ads')}}
    out = []
    for e in ExpenseRequest.objects.filter(category__in=kinds, is_deleted=False).exclude(status='tu_choi').select_related('program', 'clinic', 'requested_by').prefetch_related('payouts'):
        base = {'id': e.pk, 'code': e.code, 'title': e.title, 'kind': kinds[e.category], 'category': e.get_category_display(), 'program': e.program.name if e.program else '',
                'clinic': e.clinic.name if e.clinic else '', 'clinic_id': e.clinic_id, 'by': e.requested_by.display_name if e.requested_by else '', 'status': e.status, 'status_label': e.get_status_display()}
        created = R._day(e.created_at)
        if e.is_installment:
            out += [{**base, 'title': f'{e.title}, kỳ {p.ky_no}/{e.so_ky}', 'day': p.paid_at, 'amount': int(p.amount), 'paid': True, 'status_label': 'Đã chi'}
                    for p in e.payouts.all() if p.status == 'da_chi' and p.paid_at and month <= p.paid_at < end]
            if e.status == 'cho_duyet' and month <= created < end:
                out.append({**base, 'day': created, 'amount': int(e.amount), 'paid': False})
        elif e.status == 'da_chi':
            day = e.paid_at or created
            if month <= day < end:
                out.append({**base, 'day': day, 'amount': int(e.amount), 'paid': True})
        elif month <= created < end:
            out.append({**base, 'day': created, 'amount': int(e.amount), 'paid': False})
    return sorted(out, key=lambda x: (x['day'], x['id']), reverse=True)


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.plan')])
def expenses_view(request):
    month = P.parse_month(request.query_params.get('month') or timezone.localdate().isoformat())
    clinic = int(request.query_params['clinic']) if request.query_params.get('clinic', '').isdigit() else None
    keep = set(Program.objects.filter(Q(clinic=clinic) | Q(clinic=None)).values_list('pk', flat=True)) if clinic else None
    rows, ads = [x for x in expenses(month) if not clinic or x['clinic_id'] in (None, clinic)], spent(month, P.next_month(month), lambda *a: 0, keep)[0]['cost']
    add = lambda kind, paid: sum(x['amount'] for x in rows if x['kind'] == kind and x['paid'] == paid)
    return Response({'month': f'{month:%Y-%m}', 'ads': ads, 'rows': rows, 'other_paid': add('other', True), 'other_wait': add('other', False), 'topup': add('ads', True), 'topup_wait': add('ads', False),
                     'categories': {'ads': get_setting('mkt.expense_ads'), 'other': get_setting('mkt.expense_other')}})


# ---- một tháng so với kế hoạch ----
def month_numbers(month, book, chat):
    """Kết quả từ quảng cáo của một tháng (khách có chương trình)."""
    end = P.next_month(month)
    n = book.sum(month, end, lambda pid, pf, s, d: 0 if pid else None).get(0, dict.fromkeys(R.ALL, 0))
    c = spent(month, end, lambda *a: 0)[0]
    return {**n, **c, 'chat': sum(v['leads'] for (pid, pf), v in R.tally(month, book)[0].items() if pf in chat)}


def month_goal(month):
    """Mục tiêu theo kế hoạch đã duyệt; mượn tháng trước thì chỉ tính các dòng đang chạy. Chưa có kế hoạch: None."""
    plan, borrowed = P.live_plan(month)
    lines = [x for _, x, _ in P.running(month)]
    if not plan or not lines:
        return None
    g, ads, leads = plan.goal, sum(x.budget for x in lines), sum(x.leads for x in lines)
    arrived = round(leads * g.get('arrive', 0) / 100)
    closed = round(arrived * g.get('close', 0) / 100)
    book, chat = g.get('book', 0), chat_platforms()
    pay = closed * g.get('aov', 0)
    return {'borrowed': borrowed, 'month': f'{plan.month:%Y-%m}', 'version': plan.version, 'ads': ads, 'other': 0 if borrowed else sum(x['amount'] for x in plan.other),
            'leads': leads, 'booked': round(leads * book / 100) if book else None, 'arrived': arrived, 'closed': closed, 'pay': pay, 'aov': g.get('aov', 0),
            'msg': round(sum(x.leads for x in lines if x.platform in chat) * 100 / g['msg']) if g.get('msg') else None,
            'cpl': ads / leads if leads else None, 'cpa': ads / arrived if arrived else None, 'roas': pay / ads if ads else None,
            'rates': {'msg': g.get('msg') or None, 'book': book or None, 'arrive': g.get('arrive') or None, 'come': round(g.get('arrive', 0) / book * 100) if book else None, 'close': g.get('close') or None}}


def funnel(a, goal):
    """Từng bước: có bao nhiêu trên bao nhiêu, tỷ lệ mục tiêu, bộ phận phụ trách."""
    r = goal['rates'] if goal else {}
    steps = [('msg', 'Để lại số', a['chat'], a['msg'], r.get('msg'), 'Trực page', 'tin nhắn'), ('book', 'Đặt lịch', a['booked'], a['leads'], r.get('book'), 'Tele', 'SĐT')]
    steps.append(('come', 'Đến phòng khám', a['arrived'], a['booked'], r['come'], 'Tele, lễ tân nhắc hẹn', 'khách đặt lịch') if r.get('come') else
                 ('come', 'Đến phòng khám', a['arrived'], a['leads'], r.get('arrive'), 'Tele, lễ tân nhắc hẹn', 'SĐT'))
    steps.append(('close', 'Chốt', a['closed'], a['arrived'], r.get('close'), 'Sale, bác sĩ', 'khách đến'))
    return [{'key': k, 'label': label, 'n': n, 'of': of, 'rate': round(n / of * 100, 1) if of else None, 'goal': g, 'who': who, 'base': base} for k, label, n, of, g, who, base in steps]


def bottleneck(steps, a, goal):
    """Bước mà nếu đạt mục tiêu, các bước sau giữ nguyên, thì thêm được nhiều tiền nhất."""
    each = a['pay'] / a['closed'] if a['closed'] else (goal or {}).get('aov') or 0
    best = None
    for i, s in enumerate(steps):
        if not s['goal'] or s['of'] < get_setting('mkt.min_sample') or s['rate'] >= s['goal']:
            continue
        won = s['of'] * s['goal'] / 100
        for x in steps[i + 1:]:
            won *= (x['rate'] or 0) / 100
        gain = max(0, won - a['closed']) * each
        if best is None or gain > best['gain'] or (gain == best['gain'] and s['goal'] - s['rate'] > best['goal'] - best['rate']):
            best = {**{k: s[k] for k in ('key', 'label', 'rate', 'goal', 'who')}, 'gain': round(gain, -5)}
    return best


def todos(month, user, book, lines):
    """Việc cần xử lý, mỗi việc dẫn tới đúng chỗ. go: {tab, ...tham số trên địa chỉ}"""
    today, out = timezone.localdate(), []
    yesterday, key = today - timedelta(days=1), f'{month:%Y-%m}'
    add = lambda tone, label, text, **go: out.append({'tone': tone, 'label': label, 'text': text, 'go': go})
    if month == P.first_of(today) and yesterday >= month:
        have = set(AdCost.objects.filter(date=yesterday, cost__isnull=False).values_list('program', 'platform'))
        miss = [f'{i.program.name}, {catalog_name("mkt_platform", x.platform)}' for i, x, _ in P.running(month) if (i.program_id, x.platform) not in have
                and max(d for d in (month, x.start, i.program.start) if d) <= yesterday and not (i.program.end and i.program.end < yesterday)]
        if miss:
            add('wa', 'Thiếu số', f'Chưa nhập chi phí hôm qua: {"; ".join(miss[:3])}{f" và {len(miss) - 3} dòng khác" if len(miss) > 3 else ""}', tab='nhap')
    for x in lines:
        name, bad = f'{x["name"]}, {catalog_name("mkt_platform", x["platform"])}', (x['health'] or {}).get('text', '')
        go = {'tab': 'cd', 'thang': key, 'ct': str(x['program'])}
        if 'vượt ngân sách' in bad:
            add('rd', 'Vượt ngân sách', f'{name}: đã chi {dots(x["cost"])}đ trên {dots(x["budget"])}đ', **go)
        if 'SĐT đắt' in bad:
            add('rd', 'SĐT đắt', f'{name}: {dots(x["cost"] / x["got"])}đ mỗi SĐT, kế hoạch {dots(x["budget"] / x["leads"])}đ', **go)
    n = R.unassigned(month).count()
    if n:
        add('wa', 'Chưa rõ chương trình', f'{n} khách từ quảng cáo chưa gắn chương trình', tab='cd', thang=key, gan='1')
    n, cost = campaigns.loose()
    if n:
        add('wa', 'Chưa gom', f'{n} chiến dịch chưa biết thuộc chương trình nào, đã tiêu {dots(cost)}đ', tab='cd', phan='ads', gom='0')
    late = TaskStep.objects.filter(task__status__in=ContentTask.OPEN, order=F('task__current'), end__lt=timezone.now()).count()
    if late:
        add('rd', 'Trễ hạn', f'{late} việc nội dung đang trễ', tab='viec', tre='1')
    busy = [p['name'] for p in people_load(Team()) if p['days'] > get_setting('mkt.capacity')]
    if busy:
        add('wa', 'Quá tải', f'{", ".join(busy)}: việc 7 ngày tới nhiều hơn công suất', tab='congsuat')
    dead, soon = consent_alerts()
    if dead:
        add('rd', 'Hết hạn dùng ảnh', ', '.join(a.name for a in dead[:4]) + (f' và {len(dead) - 4} tư liệu khác' if len(dead) > 4 else ''), tab='kho', loc='han')
    if soon:
        add('wa', 'Sắp hết hạn dùng ảnh', ', '.join(f'{a.name} ({a.consent_until:%d/%m})' for a in soon[:4]), tab='kho', loc='han')
    from . import boards, drive
    for ch, name, n in boards.waiting():
        add('rd', 'Đánh giá', f'{name}: {n} đánh giá chưa trả lời trên {catalog_name("mkt_channel", ch)}', tab='kenh', k=ch)
    for m in drive.brief()['mails']:
        if m['on'] and m['lost_at']:
            add('rd', 'Kho tư liệu', f'{m["mail"]} mất quyền xem trên Drive', tab='kho')
        elif m['on'] and m['keeper_off']:
            add('wa', 'Kho tư liệu', f'{m["mail"]} chưa có người giữ' + (f', {m["keeper"]} đã nghỉ' if m['keeper'] else ''), tab='kho')
    for p in Program.objects.filter(is_active=True, long_term=False, end__lt=today)[:5]:
        add('wa', 'Đã hết ngày', f'{p.name} kết thúc {p.end:%d/%m}. Ngưng và ghi bài học', tab='cd', ct=str(p.pk))
    n = Decision.objects.filter(done_at__isnull=True, due__lt=today).count()
    if n:
        add('rd', 'Họp tuần', f'{n} việc chốt ở họp tuần đã quá hạn', tab='hop')
    n = SeedPost.objects.filter(status=SeedPost.REVIEW).count()
    if n and can(user, 'seed.manage'):
        add('wa', 'Seeding', f'{n} bài seeding chờ duyệt', trang='/seeding?tab=bai')
    n = Hire.objects.filter(status=Hire.SENT).count()
    if n and can(user, 'mkt.hire'):
        add('wa', 'Nghiệm thu', f'{n} việc cộng tác viên đã nộp, chờ nghiệm thu', tab='freelancer')
    n = MktRequest.objects.filter(dept=MktRequest.MKT, status=MktRequest.NEW).count()
    if n:
        add('wa', 'Yêu cầu mới', f'{n} yêu cầu từ bộ phận khác chờ xét', tab='yeucau')
    nxt = P.next_month(P.first_of(today))
    for m in (P.first_of(today), nxt):
        p = Plan.objects.filter(month=m, status__in=Plan.OPEN).order_by('-version').first()
        name, go = f'Kế hoạch tháng {m:%m/%Y}', {'tab': 'kehoach', 'thang': f'{m:%Y-%m}'}
        if p and p.status == Plan.PENDING:
            add('wa', 'Chờ duyệt', f'{name} đang chờ duyệt', **go)
        elif p and p.status == Plan.RETURNED:
            add('rd', 'Cần sửa', f'{name} bị trả lại', **go)
        elif not Plan.objects.filter(month=m, status=Plan.APPROVED).exists() and (m <= today or today > P.deadline(m, get_setting('mkt.plan_submit_day')) or p):
            add('rd' if m <= today else 'wa', 'Kế hoạch', f'{name} {"còn là bản nháp, chưa gửi duyệt" if p else "chưa lập"}', **go)
    before = P.first_of(P.first_of(today) - timedelta(days=1))
    if today > cutoff(before) and before not in book.closed and can(user, 'mkt.close') and (AdCost.objects.filter(date__gte=before, date__lt=P.next_month(before)).exists()):
        add('wa', 'Chốt tháng', f'Tháng {before:%m/%Y} đã qua ngày chốt mà chưa khoá số', tab='muctieu', thang=f'{before:%Y-%m}')
    return out


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def month_view(request):
    """?month=: dùng cho Điều hành, Mục tiêu tháng, Phễu."""
    user = request.user
    _all_only(user)
    month, today, book, chat = P.parse_month(request.query_params.get('month') or timezone.localdate().isoformat()), timezone.localdate(), R.Book(), chat_platforms()
    end, money = P.next_month(month), scope(user, 'mkt.money') == 'all'
    a, goal = month_numbers(month, book, chat), month_goal(month)
    steps = funnel(a, goal)
    neck = bottleneck(steps, a, goal)
    paid = sum(x['amount'] for x in expenses(month) if x['kind'] == 'other' and x['paid'])
    source = book.sum(month, end, lambda pid, pf, s, d: 'ads' if pid else s)
    mapped = R.source_map()
    lines = []
    got = R.tally(month, book)[0]
    money_spent = spent(month, end, lambda pid, pf, s, d: (pid, pf))
    for i, x, _ in P.running(month):
        n, c = got.get((i.program_id, x.platform), {}).get('leads', 0), money_spent[i.program_id, x.platform]['cost']
        h = R.health(x.budget, x.leads, c, n, max(d for d in (month, x.start, i.program.start) if d), i.program.end, month)
        lines.append({'program': i.program_id, 'name': i.program.name, 'platform': x.platform, 'runner': x.runner.display_name if x.runner else '', 'got': n, 'leads': x.leads, 'cost': c, 'budget': x.budget, 'health': h})
    rank = {'rd': 0, 'wa': 1, 'ok': 2}
    pillars = dict(ContentTask.objects.filter(due__gte=month, due__lt=end).exclude(status=ContentTask.CANCELLED).exclude(pillar='').order_by().values('pillar').annotate(n=Count('pk')).values_list('pillar', 'n'))
    lock = book.closed.get(month)
    if not money:
        a['pay'] = None
        for v in source.values():
            v['pay'] = None
        if goal:
            goal['pay'] = goal['aov'] = goal['roas'] = None
        if neck:
            neck['gain'] = None
    last = end - timedelta(days=1)
    return Response({
        'month': f'{month:%Y-%m}', 'money': money, 'pace': 1 if today > last else 0 if today < month else today.day / last.day, 'goal': goal,
        'actual': {**a, 'other': paid}, 'cost_scope': get_setting('mkt.cost_scope'), 'red_below': get_setting('mkt.do_pct'), 'steps': steps, 'neck': neck,
        'sources': sorted(({'key': k, 'name': 'Quảng cáo' if k == 'ads' else 'Seeding' if k == R.SEED else catalog_name('source', k) + (', chưa rõ chương trình' if k in mapped else ''), **v} for k, v in source.items()), key=lambda x: -x['leads']),
        'lines': sorted(lines, key=lambda x: (rank.get((x['health'] or {}).get('level'), 3), x['name'])),
        'pillars': [{'code': i.code, 'name': i.name, 'n': pillars.get(i.code, 0), 'want': i.data.get('mix', 0)} for i in catalog_items('mkt_pillar') if i.is_active or pillars.get(i.code)], 'mix_gap': get_setting('mkt.mix_gap'),
        'todos': todos(month, user, book, lines) if can(user, 'mkt.manage') else [],
        'close': {'day': cutoff(month), 'closed_at': lock.closed_at if lock else None, 'by': lock.closed_by.display_name if lock and lock.closed_by else '',
                  'can': can(user, 'mkt.close') and (bool(lock) or today > cutoff(month))},
    })


@api_view(['POST', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.close')])
def close_view(request):
    """POST {month}: khoá số của tháng · DELETE {month, reason}: mở lại"""
    month = P.parse_month(request.data.get('month'))
    with transaction.atomic():
        lock = MonthClose.objects.select_for_update().filter(month=month).first()
        if request.method == 'DELETE':
            reason = str(request.data.get('reason') or '').strip()
            if lock is None:
                fail('Tháng này chưa chốt.')
            if not reason:
                fail('Ghi lý do mở lại.')
            log(request.user, 'mkt.month.open', lock, summary=f'Mở lại tháng {month:%m/%Y}', reason=reason[:300])
            lock.delete()
        else:
            if lock:
                fail('Tháng này đã chốt rồi.')
            if timezone.localdate() <= cutoff(month):
                fail(f'Hết ngày {cutoff(month):%d/%m} mới chốt được, vì khách còn đến và còn tính cho tháng này.')
            lock = MonthClose.objects.create(month=month, rows=R.Book().freeze(month), closed_by=request.user)
            log(request.user, 'mkt.month.close', lock, summary=f'Chốt tháng {month:%m/%Y}')
    return Response({'ok': True})


# ---- báo cáo quảng cáo ----
def _date(raw):
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        fail('Ngày không hợp lệ.')


def _runners(months):
    return {(m, i.program_id, x.platform): x.runner for m in months for i, x, _ in P.running(m)}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def ads_view(request):
    """?from=&to=&by=pf|sv|run|cd|mo&clinic=&prev_from=&prev_to=: hiệu quả quảng cáo, theo ngày, KPI ba tháng gần nhất."""
    user, q = request.user, request.query_params
    _all_only(user)
    start, to, by, book, chat, today = _date(q.get('from')), _date(q.get('to')), q.get('by') or 'pf', R.Book(), chat_platforms(), timezone.localdate()
    end = to + timedelta(days=1) if to else None
    programs = {p.pk: p for p in Program.objects.select_related('service')}
    clinic = int(q['clinic']) if q.get('clinic', '').isdigit() else None
    keep = {pk for pk, p in programs.items() if clinic is None or p.clinic_id in (None, clinic)}
    days = [d for pid, _, _, d, _ in book.rows(start, end) if pid] + list(AdCost.objects.filter(**({'date__gte': start} if start else {}), **({'date__lt': end} if end else {})).values_list('date', flat=True))
    months = sorted({P.first_of(d) for d in days})
    who = _runners(months)
    # Ads chỉ thấy tiền của chương trình mình đang hoặc đã chạy trong khoảng xem
    sc = scope(user, 'mkt.money')
    mine = set(programs) if sc == 'all' else {pid for (_, pid, _), u in who.items() if u and u.pk == user.pk} if sc == 'mine' else set()
    runner = lambda d, pid, pf: who.get((P.first_of(d), pid, pf))
    dims = {'pf': lambda pid, pf, s, d: pf, 'sv': lambda pid, pf, s, d: programs[pid].service_id or 0 if pid in programs else 0, 'cd': lambda pid, pf, s, d: pid,
            'run': lambda pid, pf, s, d: getattr(runner(d, pid, pf), 'pk', 0), 'mo': lambda pid, pf, s, d: f'{d:%Y-%m}'}
    if by not in dims:
        fail('Cách nhóm không hợp lệ.')
    people = {u.pk: u.display_name for u in who.values() if u}
    services = {p.service_id: p.service.name for p in programs.values() if p.service}
    title = {'pf': lambda k: catalog_name('mkt_platform', k) if k else 'Nguồn khác', 'sv': lambda k: services.get(k, 'Chưa gắn dịch vụ'), 'cd': lambda k: programs[k].name if k in programs else 'Chương trình đã xoá',
             'run': lambda k: people.get(k, 'Chưa giao'), 'mo': lambda k: f'Tháng {k[5:]}/{k[:4]}'}[by]

    def table(a, b, key):
        won = book.sum(a, b, lambda pid, pf, s, d: key(pid, pf, s, d) if pid in keep else None)
        talk = book.sum(a, b, lambda pid, pf, s, d: key(pid, pf, s, d) if pid in keep and pf in chat else None)
        cost = spent(a, b, key, keep)
        # tiền thu và chi phí đi kèm chỉ tính các chương trình người xem được thấy tiền, để thu trên chi phí không bị lệch
        seen = keep & mine
        paid, pcost = book.sum(a, b, lambda pid, pf, s, d: key(pid, pf, s, d) if pid in seen else None), spent(a, b, key, seen)
        out = {}
        for k in {*won, *cost}:
            show = k in paid or k in pcost
            out[k] = {**dict.fromkeys(R.ALL, 0), **won.get(k, {}), **cost[k], 'chat': talk.get(k, {}).get('leads', 0),
                      'pay': paid.get(k, {}).get('pay', 0) if show else None, 'pcost': pcost[k]['cost'] if show else None}
        return out
    one = lambda *a: 0
    empty = {**dict.fromkeys((*R.ALL, 'cost', 'msg', 'view', 'click', 'mcost', 'chat', 'pcost'), 0)}
    prev = (_date(q.get('prev_from')), _date(q.get('prev_to')))
    daily = table(max(start or date.min, (min(to or today, today)) - timedelta(days=13)), end, lambda pid, pf, s, d: d)
    kpi = []
    for m in sorted({P.first_of(today), P.first_of(P.first_of(today) - timedelta(days=1)), P.first_of(P.first_of(P.first_of(today) - timedelta(days=1)) - timedelta(days=1))}):
        a, g = month_numbers(m, book, chat), month_goal(m)
        if sc != 'all':
            a['pay'] = None
            if g:
                g['pay'] = g['aov'] = g['roas'] = None
        kpi.append({'month': f'{m:%Y-%m}', 'actual': a, 'goal': g, 'closed': m in book.closed, 'day': cutoff(m)})
    rows = [{'key': k, 'name': title(k), **v} for k, v in table(start, end, dims[by]).items()]
    other = sum(x['amount'] for x in expenses(start or date.min, end or date.max) if x['kind'] == 'other' and x['paid']) if sc == 'all' and get_setting('mkt.cost_scope') == 'all' else 0
    return Response({'by': by, 'money': sc if mine or sc == 'all' else False, 'other': other, 'rows': sorted(rows, key=(lambda x: x['name']) if by == 'mo' else (lambda x: (-x['cost'], -x['leads']))),
                     'total': table(start, end, one).get(0, empty), 'prev': table(prev[0], prev[1] + timedelta(days=1), one).get(0, empty) if all(prev) else None,
                     'daily': [{'day': k, **v} for k, v in sorted(daily.items(), reverse=True)], 'kpi': kpi})
