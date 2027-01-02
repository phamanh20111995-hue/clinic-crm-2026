"""Các kênh, lịch quay, công suất đội. Số lấy từ việc nội dung, không nhập riêng."""
from collections import defaultdict
from datetime import timedelta
from statistics import median

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import DateTimeField

from apps.accounts.models import User
from apps.appointments.models import Appointment
from apps.audit.services import diff, log
from apps.cauhinh.services import catalog_data, catalog_items, get_setting
from apps.chat.notifications import notify_event
from apps.clinics.models import Room
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import boards
from . import planning as P
from .clock import Clock
from .flow import Team, fail, late_of, step_of, visible_q
from .models import ContentTask, Shoot, TaskStep
from .quality import RESULT, outputs

T = ContentTask


def _all_only(user):
    if scope(user, 'mkt.read') not in ('all', 'team'):
        raise PermissionDenied('Bạn không xem được mục này.')


# ---- các kênh ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def channels_view(request):
    """?month=: mỗi kênh đã đăng bao nhiêu so với chỉ tiêu, kết quả, hàng chờ."""
    _all_only(request.user)
    month = P.parse_month(request.query_params.get('month') or timezone.localdate().isoformat())
    tasks = list(T.objects.exclude(status=T.CANCELLED).filter(Q(status__in=T.OPEN) | Q(due__gte=month, due__lt=P.next_month(month))).prefetch_related('steps').order_by('due', 'id'))
    clock = Clock()
    fans, late_map = boards.fans_of(month), defaultdict(int)
    for ch, _, n in boards.waiting(month):
        late_map[ch] += n
    names, out, out_of = {u.pk: u.display_name for u in User.objects.all()}, [], outputs()
    for i in catalog_items('mkt_channel'):
        mine = [t for t in tasks if i.code in t.channels]
        mine = [t for t in mine if t.status != T.DONE or out_of.get(t.type) != 'qc']      # mẫu quảng cáo đo ở Mẫu quảng cáo
        if not i.is_active and not mine:
            continue
        board, fan = i.data.get('board', ''), fans.get(i.code) if i.data.get('fans') else None
        queue, posted = [], []
        for t in mine:
            if t.status == T.DONE:
                posted.append({'id': t.pk, 'title': t.title, 'due': t.due, 'link': t.links.get(i.code, ''), 'media': out_of.get(t.type, ''), 'at': t.results.get(i.code, {}).get('at'), **{k: t.results.get(i.code, {}).get(k) for k in RESULT}})
            else:
                cur = step_of(t)
                queue.append({'id': t.pk, 'title': t.title, 'due': t.due, 'time': t.times.get(i.code) or (t.time.strftime('%H:%M') if t.time else ''),
                              'step': 'Chờ đề bài' if t.status == T.WAIT else cur.name if cur else '', 'late': late_of(cur, clock)})
        blank = [p['due'] for p in posted if all(p[k] is None for k in ('view', 'react', 'msg'))]
        keep = i.data.get('keep') or 0
        out.append({'code': i.code, 'idle': not (mine or fan or i.data.get('target')), 'fans': {**(fan or {'n': None, 'before': None, 'before_month': None})} if i.data.get('fans') else None, 'board': board, 'rows': boards.rows_of(i.code, board, month, mine), 'wait': late_map[i.code],
                    'keep': keep, 'lose': min(blank) + timedelta(days=keep) if keep and blank else None, 'owner': names.get(i.data.get('owner'), ''), 'target': i.data.get('target') or 0, 'queue': queue, 'posted': posted[::-1],
                    **{k: sum(p[k] or 0 for p in posted) for k in ('view', 'react', 'msg')}, 'late': sum(q['late'] > 0 for q in queue),
                    'no_result': len(blank)})
    return Response({'month': f'{month:%Y-%m}', 'results': out, 'can_result': can(request.user, 'mkt.create')})


# ---- thời gian làm thật ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.settings')])
def step_times_view(request):
    """?type=: mức giữa thời gian làm thật của từng bước, từ lúc nhận bước tới lúc bấm Xong, gồm cả lúc nằm chờ."""
    last, few, by = get_setting('mkt.real_last'), get_setting('mkt.real_min'), defaultdict(list)
    for key, n in TaskStep.objects.filter(task__type=request.query_params.get('type', ''), done_at__isnull=False, worked__isnull=False).order_by('-done_at').values_list('key', 'worked')[:last * 15]:
        if len(by[key]) < last:
            by[key].append(n)
    return Response({k: {'n': len(v), 'minutes': round(median(v)) if len(v) >= few else None} for k, v in by.items()})


# ---- công suất ----
def people_load(team):
    """Từng người: ngày công phải làm trong 7 ngày tới (gồm việc trễ), số việc, số trễ."""
    today, now = timezone.localdate(), timezone.now()
    end, by = today + timedelta(days=6), defaultdict(lambda: {'days': 0, 'tasks': set(), 'late': 0, 'now': None})
    for s in TaskStep.objects.filter(task__status__in=T.OPEN, assignee__isnull=False, done_at=None, due__lte=end).select_related('task').order_by('due', 'id'):
        if s.order < s.task.current:
            continue
        x = by[s.assignee_id]
        x['days'] += s.minutes / team.clock.day
        x['tasks'].add(s.task_id)
        if s.order == s.task.current:
            x['late'] += s.end < now
            x['now'] = x['now'] or s.task_id
    seen, out = {}, []
    for code, people in team.people.items():
        if team.depts[code].is_active:
            for u in people:
                if u.pk in seen:
                    seen[u.pk]['depts'].append(code)
                    continue
                x = by[u.pk]
                seen[u.pk] = {'id': u.pk, 'name': u.display_name, 'depts': [code], 'days': round(x['days'], 1), 'tasks': len(x['tasks']), 'late': x['late'], 'move': x['now']}
                out.append(seen[u.pk])
    return out


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def capacity_view(request):
    """Công suất 7 ngày tới, đúng hạn của từng người và khâu hay chậm trong 90 ngày qua."""
    _all_only(request.user)
    since = timezone.now() - timedelta(days=90)
    done, slow = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    for name, who, due, at in TaskStep.objects.filter(done_at__gte=since).exclude(task__status=T.CANCELLED).values_list('name', 'done_by', 'end', 'done_at'):
        late = at > due
        done[who][0] += 1
        done[who][1] += late
        slow[name][0] += 1
        slow[name][1] += late
    people = people_load(Team())
    for p in people:
        n, late = done[p['id']]
        p['done'], p['on_time'] = n, round((n - late) / n * 100) if n else None
    return Response({'cap': get_setting('mkt.capacity'), 'slow_pct': get_setting('mkt.slow_pct'), 'people': people,
                     'steps': sorted(({'name': k, 'n': n, 'late': late, 'pct': round(late / n * 100)} for k, (n, late) in slow.items()), key=lambda x: (-x['pct'], -x['n']))[:10]})


# ---- lịch quay ----
def _place(s):
    return ', '.join(x for x in ((s.room.name if s.room else ''), (s.room.clinic.name if s.room and s.room.clinic else ''), s.place) if x)


def _row(s, warn=()):
    return {'id': s.pk, 'start': s.start, 'minutes': s.minutes, 'tasks': [{'id': t.pk, 'title': t.title} for t in s.tasks.all()], 'room': s.room_id, 'place': s.place, 'where': _place(s),
            'doctor': s.doctor_id, 'doctor_name': s.doctor.display_name if s.doctor else '', 'talent': s.talent, 'crew': [{'id': u.pk, 'name': u.display_name} for u in s.crew.all()],
            'note': s.note, 'warn': list(warn)}


def clashes(start, minutes, doctor=None, room=None, crew=(), skip=None):
    """Những gì trùng giờ: buổi quay khác, lịch hẹn của bác sĩ, phòng đang có khách."""
    end, out = start + timedelta(minutes=minutes), []
    near = Shoot.objects.filter(cancelled=False, start__lt=end, start__gt=start - timedelta(hours=13)).exclude(pk=skip).select_related('doctor', 'room').prefetch_related('crew')
    for s in near:
        if s.start + timedelta(minutes=s.minutes) <= start:
            continue
        at = f'{timezone.localtime(s.start):%H:%M}'
        if doctor and s.doctor_id == doctor:
            out.append(f'{s.doctor.display_name} có buổi quay khác lúc {at}')
        if room and s.room_id == room:
            out.append(f'{s.room.name} có buổi quay khác lúc {at}')
        out += [f'{u.display_name} đang quay buổi khác lúc {at}' for u in s.crew.all() if u.pk in crew]
    if doctor or room:
        who = Q(pk__in=[])
        if doctor:
            who |= Q(doctor=doctor) | Q(bs_dieu_tri=doctor)
        if room:
            who |= Q(room=room) | Q(treatment_room=room)
        busy, used = [], []
        for a in Appointment.objects.filter(who, scheduled_at__lt=end, scheduled_at__gt=start - timedelta(hours=9)).exclude(status__in=('cancelled', 'done', 'chua_chot')):
            if a.scheduled_at + timedelta(minutes=catalog_data('visit_type', a.visit_type).get('minutes') or 30) <= start:
                continue
            at = f'{timezone.localtime(a.scheduled_at):%H:%M}'
            if doctor and doctor in (a.doctor_id, a.bs_dieu_tri_id):
                busy.append(at)
            if room and room in (a.room_id, a.treatment_room_id):
                used.append(at)
        if busy:
            out.append(f'Bác sĩ có khách hẹn lúc {", ".join(sorted(set(busy)))}')
        if used:
            out.append(f'Phòng có khách lúc {", ".join(sorted(set(used)))}')
    return out


def _ids(raw, what):
    if not isinstance(raw, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in raw):
        fail(f'{what} không hợp lệ.')
    return list(dict.fromkeys(raw))


def _clean(d, team, old=None):
    try:
        start = DateTimeField().run_validation(d.get('start'))
    except ValidationError:
        fail('Chọn ngày, giờ quay.')
    minutes = d.get('minutes')
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 15 <= minutes <= 720:
        fail('Thời lượng từ 15 phút đến 12 giờ.')
    doctor, room, crew = d.get('doctor') or None, d.get('room') or None, _ids(d.get('crew') or [], 'Người quay')
    known = {old.doctor_id, *old.crew.values_list('pk', flat=True)} if old else set()
    if doctor and doctor not in known and not User.objects.filter(pk=doctor, is_active=True).exists():
        fail('Bác sĩ này không còn làm.')
    if any(c not in known and not team.anywhere(c) for c in crew):
        fail('Có người quay không thuộc Marketing.')
    if room and not Room.objects.filter(pk=room).exists():
        fail('Phòng này không còn.')
    return {'start': start, 'minutes': minutes, 'doctor': doctor, 'room': room, 'crew': crew}


def _save(s, d, user, team):
    old = s if s.pk else None
    v, tasks = _clean(d, team, old), _ids(d.get('tasks') or [], 'Nội dung')
    if not tasks:
        fail('Chọn ít nhất một nội dung để quay.')
    if v['start'] < timezone.now() and not (old and old.start == v['start']):
        fail('Giờ quay đã qua.')
    have = set(s.tasks.values_list('pk', flat=True)) if old else set()
    if T.objects.filter(pk__in=tasks).filter(Q(status__in=T.OPEN) | Q(pk__in=have)).count() != len(tasks):
        fail('Có nội dung đã đóng hoặc không còn.')
    text = lambda k, n: str(d.get(k) or '').strip()[:n]
    if not v['room'] and not text('place', 150):
        fail('Chọn phòng hoặc ghi địa điểm.')
    s.start, s.minutes, s.doctor_id, s.room_id = v['start'], v['minutes'], v['doctor'], v['room']
    s.place, s.talent, s.note = text('place', 150), text('talent', 150), text('note', 500)
    s.save()
    s.tasks.set(tasks)
    s.crew.set(v['crew'])


def _tell(s, title, by, extra=()):
    s = Shoot.objects.select_related('room__clinic', 'doctor').prefetch_related('crew', 'tasks').get(pk=s.pk)
    people = {u.pk: u for u in [s.doctor, *s.crew.all(), *extra] if u and u.pk != by.pk}
    body = f'{timezone.localtime(s.start):%H:%M ngày %d/%m}, {_place(s)}. {"; ".join(t.title for t in s.tasks.all())}'
    transaction.on_commit(lambda: notify_event('mkt_shoot', title, body=body, data={'shoot_id': s.pk}, people=list(people.values())))


def _snap(s):
    return {'Giờ quay': f'{timezone.localtime(s.start):%d/%m/%Y %H:%M}', 'Thời lượng': s.minutes, 'Địa điểm': _place(s), 'Bác sĩ': s.doctor.display_name if s.doctor else None, 'Nhân vật': s.talent or None,
            'Người quay': ', '.join(u.display_name for u in s.crew.all()) or None, 'Nội dung': '; '.join(t.title for t in s.tasks.all()), 'Chuẩn bị': s.note or None}


def _shoots():
    return Shoot.objects.filter(cancelled=False).select_related('room__clinic', 'doctor').prefetch_related('crew', 'tasks')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def shoots_view(request):
    """GET ?past=1: gồm buổi đã qua (90 ngày) · POST {start, minutes, tasks, room, place, doctor, talent, crew, note}"""
    user, team = request.user, Team()
    if request.method == 'POST':
        if not can(user, 'mkt.shoot'):
            raise PermissionDenied('Bạn không xếp được lịch quay.')
        with transaction.atomic():
            s = Shoot(created_by=user)
            _save(s, request.data, user, team)
            log(user, 'mkt.shoot.create', s, summary=f'Xếp lịch quay {timezone.localtime(s.start):%d/%m %H:%M}')
            _tell(s, 'Bạn có lịch quay mới', user)
        return Response(_row(_shoots().get(pk=s.pk)), status=201)
    whole, today = scope(user, 'mkt.read') in ('all', 'team'), timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    qs = _shoots().filter(start__gte=today - timedelta(days=90 if request.query_params.get('past') == '1' else 0))
    if not whole:
        qs = qs.filter(Q(doctor=user) | Q(crew=user)).distinct()
    need = T.objects.filter(visible_q(user, team), status=T.DOING).prefetch_related('steps', 'shoots').order_by('due')
    need = [t for t in need if any(s.shoot and s.order >= t.current for s in t.steps.all()) and not any(not x.cancelled for x in t.shoots.all())] if whole else []
    edit = can(user, 'mkt.shoot')
    return Response({
        'results': [_row(s, clashes(s.start, s.minutes, s.doctor_id, s.room_id, [u.pk for u in s.crew.all()], s.pk) if s.start >= today else ()) for s in qs],
        'need': [{'id': t.pk, 'title': t.title, 'step': step_of(t).name if step_of(t) else '', 'due': next(s.due for s in t.steps.all() if s.shoot and s.order >= t.current)} for t in need],
        'can_edit': edit,
        'rooms': [{'id': r.pk, 'name': f'{r.name}, {r.clinic.name}' if r.clinic else r.name} for r in Room.objects.filter(is_active=True).select_related('clinic')] if edit else [],
        'tasks': [{'id': t.pk, 'title': t.title} for t in T.objects.filter(status__in=T.OPEN).order_by('due')[:300]] if edit else [],
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.shoot')])
def check_view(request):
    """Xem trước có trùng gì không, khi đang điền form. id: buổi đang sửa."""
    v = _clean(request.data, Team(), Shoot.objects.filter(pk=request.data.get('id')).first() if isinstance(request.data.get('id'), int) else None)
    return Response({'warn': clashes(v['start'], v['minutes'], v['doctor'], v['room'], v['crew'], request.data.get('id'))})


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.shoot')])
def shoot_view(request, pk):
    """PATCH: sửa cả buổi · DELETE {reason}: huỷ buổi quay"""
    user = request.user
    with transaction.atomic():
        s = Shoot.objects.select_for_update().filter(pk=pk, cancelled=False).first()
        if s is None:
            raise NotFound('Buổi quay này không còn.')
        was, people = _snap(s), [s.doctor, *s.crew.all()]
        if request.method == 'DELETE':
            reason = str(request.data.get('reason') or '').strip()
            if not reason:
                fail('Ghi lý do huỷ.')
            s.cancelled = True
            s.save(update_fields=['cancelled'])
            log(user, 'mkt.shoot.cancel', s, summary=f'Huỷ lịch quay {timezone.localtime(s.start):%d/%m %H:%M}', reason=reason[:300])
            _tell(s, f'Huỷ lịch quay: {reason[:100]}', user)
            return Response({'ok': True})
        _save(s, request.data, user, Team())
        s = _shoots().get(pk=pk)
        changes = diff(was, _snap(s))
        if changes:
            log(user, 'mkt.shoot.edit', s, summary='Sửa lịch quay', changes=changes)
            _tell(s, 'Lịch quay của bạn có thay đổi', user, people)
    return Response(_row(s))
