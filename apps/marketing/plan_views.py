"""API chương trình, kế hoạch tháng, chi phí quảng cáo."""
from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic, User
from apps.audit.models import ActivityLog
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.customers.models import Customer
from apps.duyet import services as duyet
from apps.quyen.services import can, scope
from apps.quyen.views import needs
from apps.services.models import Service

from . import planning as P
from . import results as R
from .bulk import create_many
from .campaigns import loose
from .flow import Team, fail, need_manage
from .models import AdCost, AdCreative, CampaignDay, ContentTask, Lesson, MonthClose, Plan, PlanItem, PlanLine, Program
from .quality import ad_rows, lesson_row

COLS = {'cost': 'Chi phí', 'msg': 'Tin nhắn', 'view': 'Hiển thị', 'click': 'Bấm'}
MAX_MONEY, MAX_COUNT = 10_000_000_000, 100_000_000


def _whole(v, what, hi=MAX_MONEY, blank=False):
    if v in (None, ''):
        if blank:
            return None
        v = 0
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= hi:
        fail(f'{what} phải là số từ 0 đến {hi:,}.'.replace(',', '.'))
    return v


def _text(v, n):
    return ' '.join(str(v or '').split())[:n]


# ---- chương trình ----
def _program(p, used=0):
    return {'id': p.pk, 'name': p.name, 'clinic': p.clinic_id, 'clinic_name': p.clinic.name if p.clinic else '', 'start': p.start, 'end': p.end, 'info': p.info,
            'price': int(p.service.unit_price) if p.service else None, 'service': p.service_id, 'service_name': p.service.name if p.service else '', 'doctor': p.doctor_id,
            'doctor_name': p.doctor.display_name if p.doctor else '', 'long_term': p.long_term, 'is_active': p.is_active, 'used': used}


FIELDS = ('name', 'clinic_id', 'service_id', 'doctor_id', 'long_term', 'start', 'end', 'is_active')


def _snap(p):
    name = lambda x: getattr(x, 'display_name', None) or getattr(x, 'name', None)
    return {**snapshot(p, FIELDS), 'clinic_id': name(p.clinic), 'service_id': name(p.service), 'doctor_id': name(p.doctor)}


def _day(v):
    if v in (None, ''):
        return None
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        fail('Ngày không hợp lệ.')


def _got(got, pid, pf):
    r = got.get((pid, pf), {})
    return {'got': r.get('leads', 0), 'booked': r.get('booked', 0), 'arrived': r.get('arrived', 0), 'closed': r.get('closed', 0)}


def _save_program(p, d, user):
    name = _text(d.get('name', p.name), 100)
    if not name:
        fail('Nhập tên chương trình.')
    if Program.objects.filter(name__iexact=name).exclude(pk=p.pk).exists():
        fail(f'Đã có chương trình "{name}".')
    before = _snap(p) if p.pk else None
    was = dict(p.info)
    p.name = name
    for k, model in (('clinic', Clinic), ('service', Service), ('doctor', User)):
        if k in d:
            if d[k] is not None and not model.objects.filter(pk=d[k] if isinstance(d[k], int) else 0).exists():
                fail('Cơ sở, dịch vụ hoặc bác sĩ không còn trong hệ thống.')
            setattr(p, f'{k}_id', d[k])
    for k in ('long_term', 'is_active'):
        if k in d:
            if not isinstance(d[k], bool):
                fail('Dữ liệu không hợp lệ.')
            setattr(p, k, d[k])
    for k in ('start', 'end'):
        if k in d:
            setattr(p, k, _day(d[k]))
    if p.long_term:
        p.end = None
    if p.start and p.end and p.end < p.start:
        fail('Ngày kết thúc phải sau ngày bắt đầu.')
    items = {i.code: i for i in catalog_items('mkt_program_info')}
    if 'info' in d:
        if not isinstance(d['info'], dict):
            fail('Dữ liệu không hợp lệ.')
        p.info = {k: v for k, v in {**p.info, **{k: str(v or '').strip()[:2000] for k, v in d['info'].items() if k in items}}.items() if v}
        lack = [i.name for i in items.values() if i.is_active and i.data.get('need') and not p.info.get(i.code)]
        if lack:
            fail(f'Còn thiếu: {", ".join(lack)}.')
    stop = bool(p.pk) and not p.is_active and before['is_active']
    if stop:
        month = P.first_of(timezone.localdate())
        if any(i.program_id == p.pk for i, *_ in P.running(month)):
            fail('Chương trình đang chạy trong kế hoạch tháng này. Bỏ khỏi kế hoạch trước rồi mới ngưng.')
        why, lesson = _text(d.get('reason'), 300), str(d.get('lesson') or '').strip()[:1000]
        if not why or not lesson:
            fail('Ghi lý do ngưng và bài học rút ra.')
        Lesson.objects.create(text=lesson, program=p, created_by=user)
        log(user, 'mkt.program.stop', p, summary=f'Ngưng chương trình {p.name}', changes={'is_active': [True, False]}, reason=why)
    p.save()
    changes = {**diff(before, _snap(p)), **{f'Thông tin: {items[k].name if k in items else k}': [was.get(k, ''), p.info.get(k, '')]
                                            for k in {**was, **p.info} if was.get(k, '') != p.info.get(k, '')}} if before else None
    if stop and changes:
        changes.pop('is_active', None)                                # đã ghi ở dòng Ngưng
    if before is None or changes:
        log(user, 'mkt.program.edit' if before else 'mkt.program.create', p, summary=f'Chương trình {p.name}', changes=changes)


def _common(month, draft):
    """Trọng tâm, tỷ lệ đang có của tháng, hoặc sẽ được chép sang khi lập bản mới."""
    live, borrowed = (draft, False) if draft else P.live_plan(month)
    return {'focus': live.focus if live and not borrowed else '', 'goal': live.goal if live else {}, 'locked': bool(draft and draft.status == Plan.PENDING)}


def _save_run(p, d, user):
    """Ưu đãi, nền tảng, người chạy, ngân sách của một tháng. Ghi vào bản nháp kế hoạch tháng đó nên vẫn phải duyệt mới chạy."""
    if not isinstance(d, dict) or not isinstance(d.get('lines'), list):
        fail('Dữ liệu không hợp lệ.')
    month = P.parse_month(d.get('month'))
    if not p.is_active:
        fail('Chương trình đã ngưng. Dùng lại rồi mới đặt cho tháng được.')
    plan = Plan.objects.select_for_update().filter(month=month, status__in=Plan.OPEN).first()
    if plan and plan.status == Plan.PENDING:
        fail(f'Kế hoạch {month:%m/%Y} đang chờ duyệt. Rút về sửa rồi mới đổi được.')
    plan = plan or P.create_draft(month, user)
    item = plan.items.filter(program=p).first() or PlanItem(plan=plan, program=p, order=plan.items.count())
    item.on, item.offer, item.condition = True, _text(d.get('offer'), 200), _text(d.get('condition'), 200)
    item.save()
    starts = {x.platform: x.start for x in item.lines.all()}
    item.lines.all().delete()
    _write_lines(item, d['lines'], Team(), starts)
    if isinstance(d.get('common'), dict):
        _write_common(plan, d['common'])
    plan.save()
    log(user, 'mkt.plan.edit', plan, summary=f'Đặt ưu đãi, ngân sách cho {p.name} trong bản nháp {month:%m/%Y}')
    return plan


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def programs_view(request):
    """GET ?month=: danh sách chương trình + tình hình tháng (ngân sách, đã chi) · POST {name, service, doctor, long_term}"""
    if request.method == 'POST':
        need_manage(request.user)
        with transaction.atomic():
            p = Program()
            _save_program(p, request.data, request.user)
            if request.data.get('run'):
                _save_run(p, request.data['run'], request.user)
            made = create_many(request.user, p, request.data['tasks']) if request.data.get('tasks') else []
        return Response({**_program(p), 'made': len(made)}, status=201)
    if scope(request.user, 'mkt.read') == 'mine':
        raise PermissionDenied('Bạn không xem được chương trình quảng cáo.')
    month = P.parse_month(request.query_params.get('month') or timezone.localdate().isoformat())
    plan, borrowed = P.live_plan(month)
    spent = {(r['program'], r['platform']): r for r in AdCost.objects.filter(date__gte=month, date__lt=P.next_month(month))
             .values('program', 'platform').annotate(cost=Sum('cost'), msg=Sum('msg'))}
    got, _ = R.tally(month)
    lines, seen = defaultdict(list), set()
    offers = {}
    for item, x, offer in P.running(month):
        r = spent.get((item.program_id, x.platform), {})
        seen.add((item.program_id, x.platform))
        offers[item.program_id] = {'offer': offer, 'condition': '' if borrowed else item.condition}
        lines[item.program_id].append({'platform': x.platform, 'runner': x.runner_id, 'runner_name': x.runner.display_name if x.runner else '',
                                       'budget': x.budget, 'leads': x.leads, 'cost': r.get('cost') or 0, 'msg': r.get('msg'), 'on': True,
                                       **_got(got, item.program_id, x.platform),
                                       'health': R.health(x.budget, x.leads, r.get('cost') or 0, got.get((item.program_id, x.platform), {}).get('leads', 0),
                                                          max(d for d in (month, x.start, item.program.start) if d), item.program.end, month)})
    for pid, pf in dict.fromkeys([*spent, *got]):
        if (pid, pf) not in seen:
            r = spent.get((pid, pf), {})
            lines[pid].append({'platform': pf, 'runner': None, 'runner_name': '', 'budget': 0, 'leads': 0, 'cost': r.get('cost') or 0, 'msg': r.get('msg'), 'on': False, **_got(got, pid, pf), 'health': None})
    made = {r['program']: r for r in ContentTask.objects.filter(program__isnull=False, due__gte=month, due__lt=P.next_month(month)).exclude(status=ContentTask.CANCELLED)
            .order_by().values('program').annotate(n=Count('pk'), done=Count('pk', filter=Q(status=ContentTask.DONE)))}
    draft = P.full(Plan.objects.filter(month=month, status__in=Plan.OPEN)).first() if can(request.user, 'mkt.manage') else None
    inside = {i.program_id: {'draft': draft.status, 'draft_offer': i.offer, 'draft_condition': i.condition,
                             'draft_lines': [{'platform': x.platform, 'runner_name': x.runner.display_name if x.runner else '', 'budget': x.budget, 'leads': x.leads} for x in i.lines.all()]}
              for i in draft.items.all() if i.on} if draft else {}
    used = set(PlanItem.objects.values_list('program', flat=True)) | set(AdCost.objects.values_list('program', flat=True)) | set(ContentTask.objects.filter(program__isnull=False).values_list('program', flat=True)) \
        | set(Customer.objects.filter(program__isnull=False).values_list('program', flat=True)) | set(AdCreative.objects.values_list('program', flat=True)) | set(Lesson.objects.filter(program__isnull=False).values_list('program', flat=True))
    n, cost = loose()
    return Response({
        'loose': {'n': n, 'cost': cost},
        'common': _common(month, draft) if can(request.user, 'mkt.manage') else None, 'direct': not duyet.build_chain(P.FLOW, request.user.role),
        'plan_draft': {'id': draft.pk, 'budget': sum(x['budget'] for v in inside.values() for x in v['draft_lines']), 'leads': sum(x['leads'] for v in inside.values() for x in v['draft_lines']), 'status': draft.status, 'version': draft.version, 'gaps': [{'at': k, 'text': t} for k, t in P.gaps(draft)] if draft.status != Plan.PENDING else []} if draft else None,
        'closed': MonthClose.objects.filter(month=month).exists(),
        'month': f'{month:%Y-%m}', 'arrive': plan.goal.get('arrive', 0) if plan else 0, 'unassigned': R.unassigned(month).count() if can(request.user, 'mkt.manage') else 0, 'borrowed': bool(plan and borrowed and P.running(month)), 'from': f'{plan.month:%Y-%m}' if plan else None,
        'results': [{**_program(p, int(p.pk in used)), **offers.get(p.pk, {'offer': '', 'condition': ''}), 'lines': lines.get(p.pk, []),
                     'tasks': {k: made.get(p.pk, {}).get(k, 0) for k in ('n', 'done')}, **inside.get(p.pk, {'draft': None})}
                    for p in Program.objects.select_related('service', 'doctor', 'clinic')]})


def _program_detail(p, month, user):
    """Thông tin chương trình, bản đang đặt cho tháng, từng tháng đã chạy, lịch sử sửa."""
    manage = can(user, 'mkt.manage')
    draft = P.full(Plan.objects.filter(month=month, status__in=Plan.OPEN)).first() if manage else None
    live, borrowed = P.live_plan(month)
    item = next((i for i in draft.items.all() if i.program_id == p.pk and i.on), None) if draft else None
    lines = list(item.lines.all()) if item else []
    if not draft:
        pairs = [(i, x) for i, x, _ in P.running(month) if i.program_id == p.pk]
        item, lines = (pairs[0][0], [x for _, x in pairs]) if pairs else (None, [])
    hide = borrowed and not draft                                      # mượn ngân sách tháng trước thì không có quà
    run = {'offer': '' if hide else item.offer, 'condition': '' if hide else item.condition,
           'lines': [{'platform': x.platform, 'runner': x.runner_id, 'runner_name': x.runner.display_name if x.runner else '', 'budget': x.budget, 'leads': x.leads}
                     for x in lines]} if item else None
    rows = {}
    for i in PlanItem.objects.filter(program=p, on=True, plan__status=Plan.APPROVED).select_related('plan').prefetch_related('lines'):
        rows[i.plan.month] = {'offer': i.offer, 'condition': i.condition, 'budget': sum(x.budget for x in i.lines.all()), 'leads': sum(x.leads for x in i.lines.all()), 'cost': 0}
    for day, cost in AdCost.objects.filter(program=p, cost__isnull=False).values_list('date', 'cost'):
        rows.setdefault(P.first_of(day), {'offer': '', 'condition': '', 'budget': 0, 'leads': 0, 'cost': 0})['cost'] += cost
    none, won = {'offer': '', 'condition': '', 'budget': 0, 'leads': 0, 'cost': 0}, R.by_month(p.pk)
    for k in won:
        rows.setdefault(k, dict(none))
    for k, v in rows.items():
        v['got'], v['booked'], v['arrived'], v['closed'] = (won.get(k, {}).get(x, 0) for x in R.KEYS)
    msg = AdCost.objects.filter(program=p, date__gte=month, date__lt=P.next_month(month)).aggregate(s=Sum('msg'))['s']
    now = rows.get(month, {**none, 'got': 0, 'booked': 0, 'arrived': 0, 'closed': 0})
    return {**_program(p, int(p.plan_items.exists() or p.costs.exists() or p.tasks.exists() or p.customers.exists() or p.ads.exists() or p.lessons.exists())), 'month': f'{month:%Y-%m}', 'run': run, 'plan': draft.status if draft else None,
            'borrowed': bool(item and hide), 'live': bool(live and not borrowed), 'can_set': manage and p.is_active and month >= P.first_of(timezone.localdate()),
            'result': {'msg': msg, 'cost': now['cost'], **{k: now[k] for k in ('got', 'booked', 'arrived', 'closed')}},
            'months': [{'month': f'{k:%Y-%m}', **v} for k, v in sorted(rows.items(), reverse=True)][:24],
            'tasks': [{'id': t.pk, 'title': t.title, 'type': t.type, 'status': t.status, 'due': t.due, 'step': next((s.name for s in t.steps.all() if s.order == t.current), '') if t.status == t.DOING else t.get_status_display()}
                      for t in p.tasks.exclude(status=ContentTask.CANCELLED).filter(Q(status__in=ContentTask.OPEN) | Q(due__gte=month, due__lt=P.next_month(month))).prefetch_related('steps')[:100]],
            'campaigns': [{'id': r['campaign'], 'name': r['campaign__name'], 'platform': r['campaign__platform'], 'cost': r['cost']} for r in CampaignDay.objects.filter(
                campaign__program=p, campaign__is_skip=False, date__gte=month, date__lt=P.next_month(month)).values('campaign', 'campaign__name', 'campaign__platform').annotate(cost=Sum('cost')).order_by('-cost')],
            'ads': ad_rows(p.ads.all(), user), 'lessons': [lesson_row(x) for x in p.lessons.select_related('program', 'created_by')], 'stages': dict(p.tasks.exclude(status=ContentTask.CANCELLED).order_by().values('stage').annotate(n=Count('pk')).values_list('stage', 'n')),
            'log': [{'id': x.pk, 'by': x.actor_name, 'text': x.summary, 'fields': list(x.changes), 'reason': x.reason, 'action': x.action, 'at': x.created_at}
                    for x in ActivityLog.objects.filter(target_type='marketing.program', target_id=p.pk).exclude(action='mkt.cost')[:30]]}


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def program_view(request, pk):
    """GET ?month= · PATCH {thông tin, run?: {month, offer, condition, lines}} · DELETE"""
    if request.method == 'GET':
        if scope(request.user, 'mkt.read') == 'mine':
            raise PermissionDenied('Bạn không xem được chương trình quảng cáo.')
        p = Program.objects.select_related('service', 'doctor', 'clinic').filter(pk=pk).first()
        if p is None:
            raise NotFound('Chương trình này không còn.')
        return Response(_program_detail(p, P.parse_month(request.query_params.get('month') or timezone.localdate().isoformat()), request.user))
    need_manage(request.user)
    with transaction.atomic():
        p = Program.objects.select_for_update().filter(pk=pk).first()
        if p is None:
            raise NotFound('Chương trình này không còn.')
        if request.method == 'DELETE':
            if p.plan_items.exists() or p.costs.exists() or p.tasks.exists() or p.customers.exists() or p.ads.exists() or p.lessons.exists():
                fail('Chương trình đã có trong kế hoạch, đã có chi phí, việc nội dung, mẫu quảng cáo, bài học hoặc khách, chỉ ngưng được.')
            log(request.user, 'mkt.program.delete', p, summary=f'Chương trình {p.name}')
            p.delete()
            return Response(status=204)
        _save_program(p, request.data, request.user)
        if request.data.get('run'):
            _save_run(p, request.data['run'], request.user)
        made = create_many(request.user, p, request.data['tasks']) if request.data.get('tasks') else []
    return Response({**_program(p), 'made': len(made)})


# ---- kế hoạch tháng ----
class SeePlan(BasePermission):
    """Có quyền xem kế hoạch, hoặc là vai phải ký một bước trong Luồng duyệt."""
    message = 'Bạn không có quyền: Xem kế hoạch tháng.'

    def has_permission(self, request, view):
        return can(request.user, 'mkt.plan') or any(
            s['who'] == request.user.role for steps in duyet.flow_config(P.FLOW)['groups'].values() for s in steps)


def _plan(p):
    return {
        'id': p.pk, 'version': p.version, 'status': p.status, 'focus': p.focus, 'goal': p.goal, 'other': p.other, 'content': p.content, 'notes': p.notes,
        'back_note': p.back_note, 'steps': p.steps, 'by': p.user.display_name if p.user else '', 'submitted_at': p.submitted_at, 'approved_at': p.approved_at,
        'stamp': p.updated_at.isoformat(), 'totals': P.totals(p),
        'items': [{'program': i.program_id, 'name': i.program.name, 'long_term': i.program.long_term, 'on': i.on, 'offer': i.offer, 'condition': i.condition,
                   'lines': [{'platform': x.platform, 'runner': x.runner_id, 'runner_name': x.runner.display_name if x.runner else '', 'budget': x.budget,
                              'leads': x.leads} for x in i.lines.all()]} for i in p.items.all()],
    }


def _month_payload(month, user):
    today = timezone.localdate()
    live, borrowed = P.live_plan(month)
    mine = P.full(Plan.objects.filter(month=month, status__in=Plan.OPEN)).first()
    manage = can(user, 'mkt.manage')
    approver = bool(mine) and mine.status == Plan.PENDING and duyet.can_approve(user, mine, P.FLOW)
    if mine and not manage and not approver:
        mine = None                                                   # người chỉ xem thì thấy bản đang chạy
    plan = mine or (None if borrowed else live)
    base = P.full(Plan.objects.filter(month__lt=month, status=Plan.APPROVED)).order_by('-month').first() if plan and plan.version == 1 else (
        live if mine and not borrowed else None)
    made = defaultdict(int)
    for t in ContentTask.objects.filter(due__gte=month, due__lt=P.next_month(month)).exclude(status=ContentTask.CANCELLED).values_list('type', flat=True):
        made[t] += 1
    editable = bool(mine) and manage and mine.status in (Plan.DRAFT, Plan.RETURNED)
    ids = list(Plan.objects.filter(month=month).values_list('pk', flat=True))
    return {
        'month': f'{month:%Y-%m}', 'plan': _plan(plan) if plan else None, 'base': _plan(base) if base else None, 'base_month': f'{base.month:%Y-%m}' if base else None,
        'changes': P.changes(plan, base) if plan and base else [], 'missing': P.missing(plan) if editable else [], 'made': made,
        'direct': not duyet.build_chain(P.FLOW, user.role),
        'live': {'month': f'{live.month:%Y-%m}', 'borrowed': borrowed, 'version': live.version} if live else None,
        'can': {'create': manage and mine is None and month >= P.first_of(today), 'edit': editable, 'approve': approver,
                'pull': bool(mine) and mine.status == Plan.PENDING and manage and not any(s['status'] == 'duyet' for s in mine.steps)},
        'due': {'submit': P.deadline(month, get_setting('mkt.plan_submit_day')), 'approve': P.deadline(month, get_setting('mkt.plan_approve_day'))},
        'log': [{'id': x.pk, 'by': x.actor_name, 'text': x.summary, 'reason': x.reason, 'at': x.created_at}
                for x in ActivityLog.objects.filter(target_type='marketing.plan', target_id__in=ids)[:50]],
    }


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, SeePlan])
def plans_view(request):
    """GET ?month=YYYY-MM · POST {month}: lập bản mới (chép sẵn)"""
    month = P.parse_month(request.data.get('month') if request.method == 'POST' else request.query_params.get('month') or timezone.localdate().isoformat())
    if request.method == 'POST':
        need_manage(request.user)
        with transaction.atomic():
            P.create_draft(month, request.user)
    return Response(_month_payload(month, request.user))


def _lock(pk):
    p = Plan.objects.select_for_update().filter(pk=pk).first()
    if p is None:
        raise NotFound('Bản kế hoạch này không còn.')
    return p


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.manage')])
def plan_view(request, pk):
    """PATCH {stamp, focus, goal, other, content, items}: lưu bản nháp · DELETE: bỏ bản nháp"""
    user, d = request.user, request.data
    with transaction.atomic():
        p = _lock(pk)
        if p.status not in (Plan.DRAFT, Plan.RETURNED):
            fail('Kế hoạch đang chờ duyệt hoặc đã duyệt, không sửa thẳng được.')
        month = p.month
        if request.method == 'DELETE':
            log(user, 'mkt.plan.delete', p, summary=f'Bỏ bản nháp kế hoạch {month:%m/%Y}, bản {p.version}')
            p.delete()
        else:
            if d.get('stamp') != p.updated_at.isoformat():
                fail('Người khác vừa sửa kế hoạch này. Tải lại để xem bản mới.')
            _write(p, d)
    return Response(_month_payload(month, user))


def _write_common(p, d):
    """Phần chung của cả tháng: trọng tâm, các tỷ lệ mục tiêu."""
    p.focus = str(d.get('focus') or '').strip()[:3000]
    goal = d.get('goal') or {}
    p.goal = {'arrive': _whole(goal.get('arrive'), 'Tỷ lệ đến', 100), 'close': _whole(goal.get('close'), 'Tỷ lệ mua', 100), 'aov': _whole(goal.get('aov'), 'Trung bình mỗi đơn'),
              'msg': _whole(goal.get('msg'), 'Tỷ lệ để lại số', 100), 'book': _whole(goal.get('book'), 'Tỷ lệ đặt lịch', 100)}


def _write(p, d):
    _write_common(p, d)
    other = [(_text(x.get('name'), 80), _whole(x.get('amount'), 'Chi phí khác')) for x in d.get('other') or [] if isinstance(x, dict)]
    if len({n.lower() for n, _ in other if n}) < len([n for n, _ in other if n]):
        fail('Có hai khoản chi phí khác trùng tên.')
    p.other = [{'name': n, 'amount': a} for n, a in other if n]
    types = {i.code for i in catalog_items('mkt_type')}
    p.content = {k: _whole(v, 'Số bài', 999) for k, v in (d.get('content') or {}).items() if k in types and v}
    items = d.get('items')
    if not isinstance(items, list) or len(items) > 60:
        fail('Dữ liệu không hợp lệ.')
    known = {x.pk for x in Program.objects.all()}
    team, starts, seen = Team(), {(i.program_id, x.platform): x.start for i in p.items.all() for x in i.lines.all()}, set()
    p.items.all().delete()
    for n, x in enumerate(items):
        pid = x.get('program')
        if pid not in known or pid in seen:
            fail('Chương trình bị trùng hoặc không còn.')
        seen.add(pid)
        item = PlanItem.objects.create(plan=p, program_id=pid, order=n, on=bool(x.get('on', True)), offer=_text(x.get('offer'), 200), condition=_text(x.get('condition'), 200))
        _write_lines(item, x.get('lines') or [], team, {pf: v for (k, pf), v in starts.items() if k == pid})
    p.save()


def _write_lines(item, lines, team, starts):
    platforms, used = {i.code for i in catalog_items('mkt_platform')}, set()
    for ln in lines:
        pf, runner = ln.get('platform'), ln.get('runner')
        if pf not in platforms:
            fail('Nền tảng không hợp lệ.')
        if pf in used:
            fail(f'{item.program.name} đang chọn {catalog_name("mkt_platform", pf)} hai lần.')
        if runner is not None and not team.anywhere(runner):
            fail('Người chạy không thuộc Marketing.')
        used.add(pf)
        PlanLine.objects.create(item=item, platform=pf, runner_id=runner, budget=_whole(ln.get('budget'), 'Ngân sách'),
                                leads=_whole(ln.get('leads'), 'Số SĐT', 100_000), start=starts.get(pf))


NOTE_KEYS = ('focus', 'goal', 'other', 'content')


@api_view(['POST'])
@permission_classes([IsAuthenticated, SeePlan])
def plan_action(request, pk, action):
    """submit · pull · approve · back {note} · note {key, text}"""
    user, d = request.user, request.data
    with transaction.atomic():
        _lock(pk)
        p = P.full(Plan.objects.filter(pk=pk)).get()
        if action == 'submit':
            need_manage(user)
            P.submit(p, user)
        elif action == 'pull':
            need_manage(user)
            if p.status != Plan.PENDING or any(s['status'] == 'duyet' for s in p.steps):
                fail('Kế hoạch đã được duyệt một phần, không rút về được.')
            p.status, p.steps, p.notes = Plan.DRAFT, [], {}
            p.save()
            log(user, 'mkt.plan.pull', p, summary='Rút kế hoạch về sửa')
        elif action == 'approve':
            P.approve(p, user)
        elif action == 'back':
            P.send_back(p, user, str(d.get('note') or '').strip())
        elif action == 'note':
            if p.status != Plan.PENDING or not duyet.can_approve(user, p, P.FLOW):
                fail('Chỉ người đang duyệt góp ý được.')
            key, text = str(d.get('key') or ''), str(d.get('text') or '').strip()[:500]
            if key not in NOTE_KEYS and key not in {f'p{i.program_id}' for i in p.items.all()}:
                fail('Mục góp ý không hợp lệ.')
            p.notes = {k: v for k, v in {**p.notes, key: text}.items() if v}
            p.save(update_fields=['notes', 'updated_at'])
        else:
            raise NotFound('Không có thao tác này.')
    return Response(_month_payload(p.month, user))


# ---- nhập chi phí ----
def _lock_before(user):
    """Nhân viên chỉ sửa được từ ngày này trở đi; người quản lý không bị khoá."""
    if can(user, 'mkt.manage'):
        return None
    return timezone.localdate() - timedelta(days=get_setting('mkt.cost_lock_days'))


def _cost_lines(month, user):
    """{(chương trình, nền tảng): thông tin dòng}: dòng trong kế hoạch, cộng dòng đã có số."""
    sc, out = scope(user, 'mkt.cost'), {}
    for item, x, _ in P.running(month):
        out[item.program_id, x.platform] = {'program': item.program_id, 'name': item.program.name, 'platform': x.platform, 'runner': x.runner_id,
                                            'clinic': item.program.clinic_id, 'runner_name': x.runner.display_name if x.runner else '', 'budget': x.budget,
                                            'start': max(d for d in (month, x.start, item.program.start) if d), 'end': item.program.end}
    if sc == 'mine':
        return {k: v for k, v in out.items() if v['runner'] == user.pk}
    rows = AdCost.objects.filter(date__gte=month, date__lt=P.next_month(month)).values_list('program', 'program__name', 'platform', 'program__clinic').distinct().order_by()
    for pid, name, pf, clinic in rows:
        out.setdefault((pid, pf), {'program': pid, 'name': name, 'platform': pf, 'clinic': clinic, 'runner': None, 'runner_name': '', 'budget': 0, 'start': None, 'end': None})
    return out


@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated, needs('mkt.cost')])
def costs_view(request):
    """GET ?month= · PUT {month, cells: [{program, platform, date, cost?, msg?, view?, click?}]}: chỉ ghi ô có gửi, null là xoá ô"""
    user, today = request.user, timezone.localdate()
    month = P.parse_month((request.data if request.method == 'PUT' else request.query_params).get('month') or today.isoformat())
    lines, floor = _cost_lines(month, user), _lock_before(user)
    if request.method == 'PUT':
        with transaction.atomic():
            _save_cells(request.data.get('cells'), lines, month, floor, user)
    cells, days = AdCost.objects.filter(date__gte=month, date__lt=P.next_month(month)), R.tally(month)[1]
    order = {i.code: n for n, i in enumerate(catalog_items('mkt_platform'))}
    return Response({
        'month': f'{month:%Y-%m}', 'closed': MonthClose.objects.filter(month=month).exists(), 'lock_before': floor, 'today': today,
        'lines': sorted(lines.values(), key=lambda x: (order.get(x['platform'], 99), x['name'])),
        'cells': [{'program': c.program_id, 'platform': c.platform, 'date': c.date, 'auto': c.auto, **{k: getattr(c, k) for k in COLS}} for c in cells
                  if (c.program_id, c.platform) in lines],
        'got': [{'program': p, 'platform': pf, 'date': d, 'leads': v['leads'], 'arrived': v['arrived']} for (p, pf, d), v in days.items() if (p, pf) in lines]})


def _save_cells(cells, lines, month, floor, user):
    if not isinstance(cells, list) or not cells or len(cells) > 4000:
        fail('Không có gì để lưu.')
    if MonthClose.objects.filter(month=month).exists():
        fail('Tháng này đã chốt. Mở lại tháng ở Mục tiêu tháng rồi mới sửa chi phí.')
    cols = {i.code: {'cost', *i.data.get('cols', [])} for i in catalog_items('mkt_platform')}
    today, end = timezone.localdate(), P.next_month(month)
    logs = defaultdict(dict)
    for x in cells:
        key = (x.get('program'), x.get('platform'))
        if key not in lines:
            fail('Có dòng không thuộc kế hoạch tháng này hoặc không phải của bạn.')
        try:
            day = timezone.datetime.fromisoformat(str(x.get('date'))).date()
        except ValueError:
            fail('Ngày không hợp lệ.')
        where = f'{lines[key]["name"]}, {catalog_name("mkt_platform", key[1])}, {day:%d/%m}'
        if not month <= day < end or day > today:
            fail(f'{where}: chỉ nhập được các ngày đã qua trong tháng.')
        if floor and day < floor:
            fail(f'{where}: quá hạn tự sửa, nhờ Lead Marketing sửa.')
        row = AdCost.objects.select_for_update().filter(program_id=key[0], platform=key[1], date=day).first() or AdCost(program_id=key[0], platform=key[1], date=day)
        if row.auto and any(k in x and x[k] != getattr(row, k) for k in COLS):
            fail(f'{where}: số lấy từ các chiến dịch, không sửa tay. Sửa ở Chương trình, Chiến dịch quảng cáo.')
        for k in COLS:
            if k not in x:
                continue
            v = _whole(x[k], f'{where}, {COLS[k]}', MAX_MONEY if k in ('cost', 'view') else MAX_COUNT, blank=True)
            old = getattr(row, k)
            if v == old:
                continue
            if k not in cols.get(key[1], {'cost'}) and v is not None:
                fail(f'{where}: nền tảng này không nhập {COLS[k].lower()}.')
            setattr(row, k, v)
            logs[key][f'{day:%d/%m} {COLS[k]}'] = [old, v]
        if all(getattr(row, k) is None for k in COLS):
            if row.pk:
                row.delete()
            continue
        row.updated_by = user
        row.save()
    for key, ch in logs.items():
        log(user, 'mkt.cost', Program(pk=key[0]), summary=f'Chi phí {lines[key]["name"]}, {catalog_name("mkt_platform", key[1])}: {len(ch)} ô',
            changes=dict(list(ch.items())[:200]))
