"""Chiến dịch trên nền tảng quảng cáo: một cửa nhận số cho cả nhập từ file lẫn kết nối tự động.

ingest() ghi số từng chiến dịch, từng ngày; roll() cộng lên AdCost của chương trình. Mọi báo cáo vẫn chỉ đọc AdCost nên không phải biết số từ đâu.
Ngày thuộc tháng đã chốt thì không đụng tới. Chiến dịch chưa gom hoặc không tính thì chi phí không vào chương trình nào."""
import unicodedata
from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Max, Min, Q, Sum
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.services import catalog_items
from apps.quyen.services import can
from apps.quyen.views import needs

from . import planning as P
from . import results as R
from .flow import fail
from .models import AdCost, AdCreative, AdDay, Campaign, CampaignDay, ImportBatch, MonthClose, NameRule, Program
from .quality import _all_only, _date, ad_name

SUMS = ('cost', 'msg', 'view', 'click')


def plain(text):
    """Bỏ dấu, chữ thường, để so tên."""
    s = unicodedata.normalize('NFD', str(text or '').lower().replace('đ', 'd'))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).split())


def match_rule(name, rules):
    """Quy tắc khớp tên; nhiều quy tắc khớp thì lấy chữ dài nhất."""
    n = plain(name)
    return max((r for r in rules if plain(r.text) in n), key=lambda r: len(r.text), default=None)


# ---- ghi số ----
def ingest(platform, rows, source='file', batch=None):
    """rows: [{date, campaign, campaign_id?, account?, on?, ad?, ad_id?, cost, msg, view, click, plays?}]. Ghi đè số cũ của đúng chiến dịch, đúng ngày. Trả thống kê."""
    closed = set(MonthClose.objects.values_list('month', flat=True))
    good = [r for r in rows if P.first_of(r['date']) not in closed]
    stats = {'rows': len(rows), 'locked': len(rows) - len(good)}
    camps, new = _campaigns(platform, good)
    days = defaultdict(lambda: dict.fromkeys(SUMS, 0))
    for r in good:
        x = days[camps[_key(r)].pk, r['date']]
        for k in SUMS:
            x[k] += r.get(k) or 0
    by_pk = {c.pk: c for c in camps.values()}
    old = {(c, d): n for c, d, n in CampaignDay.objects.filter(campaign__in=by_pk, date__in={d for _, d in days}).values_list('campaign', 'date', 'cost')}
    CampaignDay.objects.bulk_create([CampaignDay(campaign_id=c, date=d, batch=batch, **v) for (c, d), v in days.items()], update_conflicts=True,
                                    unique_fields=['campaign', 'date'], update_fields=[*SUMS, 'batch'], batch_size=100)
    grouped = [r for r in good if camps[_key(r)].program_id and not camps[_key(r)].is_skip]
    loose = [r for r in good if not camps[_key(r)].program_id and not camps[_key(r)].is_skip]
    money = lambda l: sum(r.get('cost') or 0 for r in l)
    again = [k for k in days if k in old]
    touched = {(by_pk[c].program_id, platform, d) for c, d in days if by_pk[c].program_id}
    hand = roll(touched)
    stats.update(campaigns=len(by_pk), new=new, grouped={'rows': len(grouped), 'cost': money(grouped)}, loose={'rows': len(loose), 'cost': money(loose), 'names': sorted({camps[_key(r)].name for r in loose})[:20]},
                 replaced={'rows': len(again), 'cost': sum(old[k] for k in again)}, hand=hand, start=min((r['date'] for r in good), default=None), end=max((r['date'] for r in good), default=None),
                 **_ads(platform, good, camps, batch))
    return stats


def _key(r):
    return r.get('campaign_id') or f'~{r["campaign"].strip()}'


def _campaigns(platform, rows):
    """{khoá: Campaign}, số chiến dịch mới. File không có mã thì nhận theo tên; sau này có mã thì gắn mã vào đúng chiến dịch cũ."""
    seen = {}
    for r in rows:
        seen[_key(r)] = r                                           # dòng sau cùng có tên mới nhất
    ids = [k for k in seen if k[0] != '~']
    have = {c.external_id: c for c in Campaign.objects.filter(platform=platform, external_id__in=ids)}
    by_name = defaultdict(list)
    for c in Campaign.objects.filter(platform=platform, name__in={r['campaign'].strip()[:300] for r in seen.values()}).order_by('id'):
        by_name[c.name].append(c)
    rules, out, new = list(NameRule.objects.filter(program__is_active=True).select_related('program')), {}, 0
    for k, r in seen.items():
        name, ext = r['campaign'].strip()[:300], '' if k[0] == '~' else k
        c = have.get(ext) if ext else next(iter(by_name[name]), None)
        if ext and c is None:                                       # trước đây nhập file không mã, nay có mã
            c = next((x for x in by_name[name] if not x.external_id and x not in out.values()), None)
        fresh = c is None
        c = c or Campaign(platform=platform)
        want = {'name': name, **({'external_id': ext} if ext else {}), **({'account': r['account']} if r.get('account') else {}), **({'is_on': r['on']} if r.get('on') is not None else {})}
        if fresh:
            rule = match_rule(name, rules)
            if rule:
                want.update(program=rule.program, how=rule.text)
            new += 1
        if fresh or any(getattr(c, f) != v for f, v in want.items()):
            for f, v in want.items():
                setattr(c, f, v)
            c.save()
        out[k] = c
    return out, new


def _ads(platform, rows, camps, batch):
    """Số từng mẫu: nhận theo mã quảng cáo, không có thì theo tên mẫu đặt đúng quy tắc của phần mềm."""
    found, miss, days = {}, set(), defaultdict(lambda: {'cost': 0, 'view': 0, 'click': 0, 'plays': None})
    if not any(r.get('ad') or r.get('ad_id') for r in rows):
        return {'ads': 0, 'ads_miss': 0}
    ads = list(AdCreative.objects.filter(platform=platform).select_related('program__service'))
    by_id, by_name = {a.external_id: a for a in ads if a.external_id}, {ad_name(a).lower(): a for a in ads}
    for r in rows:
        name, ext = str(r.get('ad') or '').strip(), str(r.get('ad_id') or '').strip()
        if not name and not ext:
            continue
        a = by_id.get(ext) if ext else None
        a = a or next((x for x in [by_name.get(name.lower())] if x and (not x.external_id or not ext)), None)
        if a is None:
            miss.add(ext or name)
            continue
        if ext and not a.external_id:
            a.external_id = ext[:60]
            by_id[ext] = a
        a.campaign = camps[_key(r)]
        found[a.pk] = a
        x = days[a.pk, r['date']]
        for k in ('cost', 'view', 'click'):
            x[k] += r.get(k) or 0
        if r.get('plays') is not None:
            x['plays'] = (x['plays'] or 0) + r['plays']
    AdDay.objects.bulk_create([AdDay(ad_id=a, date=d, batch=batch, **v) for (a, d), v in days.items()], update_conflicts=True, unique_fields=['ad', 'date'],
                              update_fields=['cost', 'view', 'click', 'plays', 'batch'], batch_size=100)
    for a in found.values():
        total_ad(a)
    return {'ads': len(found), 'ads_miss': len(miss)}


def total_ad(a):
    """Cộng số của mẫu từ các ngày. Hết ngày nào thì trả về nhập tay."""
    t = a.days.aggregate(last=Max('date'), seen=Sum('view', filter=Q(plays__isnull=False)), **{f's_{k}': Sum(k) for k in ('cost', 'view', 'click', 'plays')})
    if t['last'] is None:
        if a.auto:
            k = a.kept or {}
            a.cost, a.view, a.click, a.hook = (k.get(f) for f in ('cost', 'view', 'click', 'hook'))
            a.counted_at, a.auto, a.kept = k.get('counted_at'), False, None
            a.save()
        return
    if not a.auto:
        a.kept, a.auto = {**{f: getattr(a, f) for f in ('cost', 'view', 'click', 'hook')}, 'counted_at': a.counted_at and a.counted_at.isoformat()}, True
    a.cost, a.view, a.click, a.counted_at = t['s_cost'], t['s_view'], t['s_click'], t['last']
    if t['s_plays'] is not None and t['seen'] and a.media == a.VIDEO:
        a.hook = min(100, round(t['s_plays'] / t['seen'] * 100))
    a.save()


# ---- cộng lên chương trình ----
def roll(keys):
    """keys: {(chương trình, nền tảng, ngày)}. AdCost = tổng các chiến dịch đã gom. Trả số ngày có số nhập tay bị thay."""
    keys = {k for k in keys if k[0]}
    if not keys:
        return 0
    pids, pfs, dates = ({k[i] for k in keys} for i in range(3))
    closed = set(MonthClose.objects.values_list('month', flat=True))
    sums = {(r['campaign__program'], r['campaign__platform'], r['date']): r for r in CampaignDay.objects.filter(
        campaign__program__in=pids, campaign__platform__in=pfs, campaign__is_skip=False, date__in=dates).values('campaign__program', 'campaign__platform', 'date').annotate(
        **{f's_{k}': Sum(k) for k in SUMS}).order_by()}
    have = {(x.program_id, x.platform, x.date): x for x in AdCost.objects.filter(program__in=pids, platform__in=pfs, date__in=dates)}
    cols = {i.code: i.data.get('cols', []) for i in catalog_items('mkt_platform')}
    hand, add, edit, drop = 0, [], [], []
    for k in keys:
        if P.first_of(k[2]) in closed:
            continue
        s, x = sums.get(k), have.get(k)
        if s is None:
            if x is not None and x.auto:                               # bỏ hết số tự động thì trả lại số nhập tay cũ
                if x.kept:
                    for f in SUMS:
                        setattr(x, f, x.kept.get(f))
                    x.auto, x.kept = False, None
                    edit.append(x)
                else:
                    drop.append(x.pk)
            continue
        if x is None:
            x = AdCost(program_id=k[0], platform=k[1], date=k[2])
            add.append(x)
        else:
            if not x.auto:
                x.kept = {f: getattr(x, f) for f in SUMS}
                hand += 1
            edit.append(x)
        x.auto = True
        for f in SUMS:
            setattr(x, f, s[f's_{f}'] if f == 'cost' or f in cols.get(k[1], []) else None)
    AdCost.objects.bulk_create(add, batch_size=100)
    AdCost.objects.bulk_update(edit, [*SUMS, 'auto', 'kept'], batch_size=50)
    AdCost.objects.filter(pk__in=drop).delete()
    return hand


def fill_idle(platform, start, end):
    """Đã nối tự động mà một ngày không có chiến dịch nào chạy thì ghi 0, để không báo thiếu số."""
    closed, day, add = set(MonthClose.objects.values_list('month', flat=True)), start, []
    have = set(AdCost.objects.filter(platform=platform, date__gte=start, date__lte=end).values_list('program', 'date'))
    while day <= end:
        month = P.first_of(day)
        if month not in closed:
            for i, x, _ in P.running(month):
                begin = max(d for d in (month, x.start, i.program.start) if d)
                if x.platform == platform and begin <= day and not (i.program.end and day > i.program.end) and (i.program_id, day) not in have:
                    add.append(AdCost(program_id=i.program_id, platform=platform, date=day, cost=0, auto=True))
        day += timedelta(days=1)
    AdCost.objects.bulk_create(add)


def _days_of(camps):
    return {(c, pf, d) for c, pf, d in CampaignDay.objects.filter(campaign__in=camps).values_list('campaign__program', 'campaign__platform', 'date')}


def regroup(camps, program, how='', skip=False):
    """Đổi chương trình của các chiến dịch rồi cộng lại cả nơi cũ lẫn nơi mới."""
    ids = [c.pk for c in camps]
    before = _days_of(ids)
    Campaign.objects.filter(pk__in=ids).update(program=program, how=how, is_skip=skip)
    roll(before | _days_of(ids))


def loose():
    """Chiến dịch chưa biết thuộc chương trình nào: (số chiến dịch, chi phí). Không kể tháng đã chốt vì gom cũng không đổi được."""
    qs = CampaignDay.objects.filter(campaign__program=None, campaign__is_skip=False, cost__gt=0)
    for m in MonthClose.objects.values_list('month', flat=True):
        qs = qs.exclude(date__gte=m, date__lt=P.next_month(m))
    r = qs.aggregate(n=Count('campaign', distinct=True), cost=Sum('cost'))
    return r['n'], r['cost'] or 0


# ---- API ----
def _row(c, n, leads):
    return {'id': c.pk, 'name': c.name, 'platform': c.platform, 'external_id': c.external_id, 'program': c.program_id, 'program_name': c.program.name if c.program else '', 'how': c.how, 'skip': c.is_skip,
            'on': c.is_on, **{k: n.get(k) or 0 for k in SUMS}, 'first': n.get('first'), 'last': n.get('last'), 'leads': leads.get(c.pk, 0)}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def campaigns_view(request):
    """?from=&to=&program=: chiến dịch có số trong khoảng, và mọi chiến dịch chưa gom."""
    _all_only(request.user)
    q = request.query_params
    start, end = _date(q.get('from')), _date(q.get('to'))
    span = Q(**({'date__gte': start} if start else {}), **({'date__lte': end} if end else {}))
    qs = Campaign.objects.select_related('program')
    if q.get('program', '').isdigit():
        qs = qs.filter(program=q['program'])
    nums = {r.pop('campaign'): r for r in CampaignDay.objects.filter(span, campaign__in=qs).values('campaign').annotate(**{k: Sum(k) for k in SUMS}, first=Min('date'), last=Max('date')).order_by()}
    people = R.customers().filter(mkt_ad__campaign__isnull=False, **({'lead_at__date__gte': start} if start else {}), **({'lead_at__date__lte': end} if end else {}))
    leads = dict(people.values('mkt_ad__campaign').annotate(n=Count('pk')).values_list('mkt_ad__campaign', 'n'))
    rows = [_row(c, nums.get(c.pk, {}), leads) for c in qs if c.pk in nums or (c.program_id is None and not c.is_skip)]
    rows.sort(key=lambda x: (bool(x['program'] or x['skip']), -x['cost'], x['name']))
    last = ImportBatch.objects.select_related('user').first()
    n, cost = loose()
    from apps.integrations.models import Connection
    live = Connection.objects.filter(kind__in=('fb_ads', 'tt_ads')).order_by('-last_ok').first()
    return Response({'results': rows[:2000], 'more': len(rows) > 2000, 'loose': {'n': n, 'cost': cost}, 'can_edit': can(request.user, 'mkt.import'),
                     'last_file': {'name': last.file_name, 'at': last.created_at, 'by': last.user.display_name if last.user else ''} if last else None,
                     'live': {'status': live.status, 'last_ok': live.last_ok, 'error': live.error} if live else None})


def _program(pk):
    p = Program.objects.filter(pk=pk if isinstance(pk, int) else 0, is_active=True).first()
    return p or fail('Chương trình này không còn hoặc đã ngưng.')


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.import')])
def assign_view(request):
    """{ids, program | null, skip?}: gom tay, bỏ gom, hoặc không tính"""
    d, ids = request.data, request.data.get('ids')
    if not isinstance(ids, list) or not 0 < len(ids) <= 2000 or any(not isinstance(x, int) for x in ids):
        fail('Chưa chọn chiến dịch nào.')
    program, skip = _program(d['program']) if d.get('program') else None, bool(d.get('skip'))
    with transaction.atomic():
        camps = list(Campaign.objects.select_for_update().filter(pk__in=ids))
        if len(camps) != len(set(ids)):
            fail('Có chiến dịch không còn trong hệ thống.')
        regroup(camps, None if skip else program, skip=skip)
        to = program.name if program else 'Không tính' if skip else 'Chưa gom'
        log(request.user, 'mkt.campaign.assign', program or camps[0], summary=f'Gom {len(camps)} chiến dịch vào: {to}', changes={'Chiến dịch': [', '.join(c.name for c in camps[:20])[:500], to]})
    return Response({'n': len(camps)})


def _rule_rows():
    n = {(r['program'], r['how']): r['n'] for r in Campaign.objects.exclude(how='').values('program', 'how').annotate(n=Count('pk')).order_by()}
    return [{'id': r.pk, 'text': r.text, 'program': r.program_id, 'program_name': r.program.name, 'n': n.get((r.program_id, r.text), 0)} for r in NameRule.objects.select_related('program')]


def _save_rule(r, d, user):
    text = ' '.join(str(d.get('text', r.text) or '').split())[:60]
    if len(plain(text)) < 3:
        fail('Chữ trong tên cần ít nhất 3 ký tự, ngắn quá dễ gom nhầm.')
    if any(plain(x.text) == plain(text) for x in NameRule.objects.exclude(pk=r.pk)):
        fail(f'Đã có quy tắc cho chữ "{text}".')
    old, was = (r.text, r.program_id) if r.pk else (None, None)
    r.text, r.program = text, _program(d['program']) if 'program' in d or not r.pk else r.program
    r.save()
    # chiến dịch chính quy tắc này đã gom thì theo quy tắc mới; chiến dịch gom tay giữ nguyên
    rules = list(NameRule.objects.select_related('program'))
    mine = list(Campaign.objects.filter(how=old, program=was)) if old else []
    stay = [c for c in mine if match_rule(c.name, rules) == r]
    gone = [c for c in mine if c not in stay]
    free = [c for c in Campaign.objects.filter(program=None, is_skip=False) if match_rule(c.name, rules) == r]
    if gone:
        regroup(gone, None)
    if stay or free:
        regroup([*stay, *free], r.program, how=r.text)
    return len(free)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def rules_view(request):
    """GET · POST {text, program}: thêm quy tắc và gom luôn các chiến dịch chưa gom"""
    _all_only(request.user)
    n = None
    if request.method == 'POST':
        _need_import(request.user)
        with transaction.atomic():
            r = NameRule(created_by=request.user)
            n = _save_rule(r, {'text': '', 'program': None, **request.data}, request.user)
            log(request.user, 'mkt.rule.create', r, summary=f'"{r.text}" thuộc {r.program.name}, gom {n} chiến dịch')
    return Response({'results': _rule_rows(), 'n': n, 'can_edit': can(request.user, 'mkt.import')}, status=201 if n is not None else 200)


def _need_import(user):
    if not can(user, 'mkt.import'):
        raise PermissionDenied('Bạn không có quyền: Nhập số quảng cáo từ file, gom chiến dịch.')


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.import')])
def rule_view(request, pk):
    """DELETE: chiến dịch đã gom giữ nguyên, thành gom tay"""
    n = 0
    with transaction.atomic():
        r = NameRule.objects.select_for_update().select_related('program').filter(pk=pk).first()
        if r is None:
            raise NotFound('Quy tắc này không còn.')
        if request.method == 'DELETE':
            log(request.user, 'mkt.rule.delete', r, summary=f'"{r.text}" thuộc {r.program.name}')
            Campaign.objects.filter(how=r.text, program=r.program).update(how='')
            r.delete()
        else:
            n = _save_rule(r, request.data, request.user)
            log(request.user, 'mkt.rule.edit', r, summary=f'"{r.text}" thuộc {r.program.name}')
    return Response({'results': _rule_rows(), 'n': n, 'can_edit': True})


def undo(batch):
    """Xoá số của một lần nhập. Ngày nào lần nhập sau đã ghi đè thì giữ số mới."""
    closed = set(MonthClose.objects.values_list('month', flat=True))
    days = [x for x in batch.days.select_related('campaign') if P.first_of(x.date) not in closed]
    keys, camps = {(x.campaign.program_id, x.campaign.platform, x.date) for x in days}, {x.campaign_id for x in days}
    locked = batch.days.count() - len(days)
    CampaignDay.objects.filter(pk__in=[x.pk for x in days]).delete()
    ads = list(AdCreative.objects.filter(days__batch=batch).distinct())
    batch.ad_days.all().delete()
    for a in ads:
        total_ad(a)
    roll(keys)
    Campaign.objects.filter(Q(program=None, is_skip=False) | ~Q(how=''), pk__in=camps, days__isnull=True, ads__isnull=True).delete()      # chỉ có trong file đó; gom tay thì giữ lựa chọn, quy tắc gom thì lần sau tự gom lại
    return len(days), locked
