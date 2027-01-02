import json

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import BooleanField, DateField, DateTimeField, IntegerField, TimeField

from apps.audit.services import diff, log, snapshot
from apps.cauhinh.codes import next_code
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_data, catalog_name
from apps.chat.notifications import notify_event
from apps.integrations.sync import kick
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import drive, flow
from .flow import Team, fail
from .planning import plans_waiting
from .quality import PERCENT, RESULT, decision_row, my_decisions
from apps.customers.models import PhotoRequest

from .assets import replies_waiting
from .models import ContentTask, FixNote, Hire, MktRequest, Program, SeedAsk, TaskComment, TaskStep, TaskVersion
from .sources import check_file, save_sources
from .serializers import RequestInput, TaskInput, request_row, task_full, task_row

LIMIT = 1000
EDIT = ('title', 'program', 'channels', 'pillar', 'stage', 'time', 'brief', 'need', 'urgent', 'sizes', 'pics', 'length', 'want', 'must', 'avoid', 'caption')
WORKER = {'brief', 'shots', 'refs', 'caption'}      # người đang làm bước sửa được, còn lại là của người tạo và Lead


def _snap(t):
    return {**snapshot(t, tuple(k for k in EDIT if k != 'program')), 'program': t.program.name if t.program else None,
            'refs': [x['url'] for x in t.refs], 'shots': [' | '.join(str(x[k]) for k in ('sec', 'text', 'pic') if x[k] not in (None, '')) for x in t.shots]}


OPEN_Q = Q(status__in=ContentTask.OPEN)


def _tasks(user, team):
    return (ContentTask.objects.filter(flow.visible_q(user, team)).select_related('created_by', 'program')
            .prefetch_related('steps__assignee', 'fixes', 'versions'))


def _checked(serializer):
    if not serializer.is_valid():
        e = next(iter(serializer.errors.values()))
        while isinstance(e, (list, dict)):
            e = e[0] if isinstance(e, list) else next(iter(e.values()))
        raise ValidationError({'detail': str(e)})
    return serializer.validated_data


def _int(raw, what):
    if raw in (None, ''):
        return None
    try:
        return IntegerField().run_validation(raw)
    except ValidationError:
        fail(f'{what} không hợp lệ.')


def _full(request, pk, team, status=200):
    t = _tasks(request.user, team).filter(pk=pk).first()
    if t is None:
        raise NotFound('Việc này không còn hoặc bạn không được xem.')
    return Response(task_full(t, request.user, team, team.of(request.user), request), status=status)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def team_view(request):
    """Bộ phận, người thuộc bộ phận và số việc đang chờ mình."""
    drive.kick()
    kick()                                              # tới giờ thì lấy số quảng cáo ở luồng riêng
    flow.remind()
    user, team = request.user, Team()
    mine = team.of(user)
    rows = [task_row(t, user, team, mine) for t in _tasks(user, team).filter(OPEN_Q)] if scope(user, 'mkt.read') else []
    review = [r for r in rows if r['can_act'] and r['status'] == 'lam' and r['steps'][r['current']]['kind'] == TaskStep.REVIEW]
    return Response({
        'decisions': [decision_row(x, user) for x in my_decisions(user)],
        'depts': [{'code': c, 'name': i.name, 'color': i.color, 'is_active': i.is_active, 'default': getattr(team.default(c), 'pk', None),
                   'people': [{'id': u.pk, 'name': u.display_name} for u in team.people[c]]} for c, i in team.depts.items()],
        'mine': mine,
        'programs': [{'id': p.pk, 'name': p.name, 'is_active': p.is_active, 'avoid': p.info.get('tranh', '')} for p in Program.objects.all()] if scope(user, 'mkt.read') in ('all', 'team') else [],
        'counts': {'my': sum(r['mine'] == 'now' for r in rows) + my_decisions(user).count(), 'late': sum(r['late'] > 0 for r in rows), 'review': len(review),
                   'plan': plans_waiting(user),
                   'ask': SeedAsk.objects.filter(doctor=user, answered_at__isnull=True).count(),
                   'reply': replies_waiting(user, team), 'photo': PhotoRequest.objects.filter(status='cho').count() if can(user, 'photos.approve') else 0,
                   'hire': Hire.objects.filter(status=Hire.SENT).count() if can(user, 'mkt.hire') else 0,
                   'requests': MktRequest.objects.filter(dept=MktRequest.MKT, status=MktRequest.NEW).count() if can(user, 'mkt.manage') else 0},
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def tasks_view(request):
    """GET ?from=&to= theo ngày đăng (việc đang chạy luôn trả về) · ?cancelled=1 gồm việc đã huỷ
    POST {title, type, channels, due, ..., who: {bước: người}, minutes: {bước: phút}, sources: [...], request: id yêu cầu}; có file thì gửi FormData: data là JSON, file là f0, f1..."""
    user, team = request.user, Team()
    if request.method == 'POST':
        return _create(request, team)
    qs = in_period(_tasks(user, team), request.query_params, 'due', keep=OPEN_Q)
    if request.query_params.get('cancelled') != '1':
        qs = qs.exclude(status=ContentTask.CANCELLED)
    rows, mine = list(qs.order_by('-due', '-id')[:LIMIT + 1]), team.of(user)
    return Response({'results': [task_row(t, user, team, mine) for t in rows[:LIMIT]], 'more': len(rows) > LIMIT})


def _body(request):
    """JSON thường, hoặc FormData có ô data khi gửi kèm file."""
    if not request.FILES and 'data' not in request.data:
        return request.data
    try:
        data = json.loads(request.data.get('data') or '')
    except ValueError:
        data = None
    if not isinstance(data, dict):
        fail('Dữ liệu không hợp lệ.')
    return data


def _by_step(raw, what):
    raw = raw or {}
    if not isinstance(raw, dict):
        fail(f'{what} không hợp lệ.')
    return {str(k): _int(x, what) for k, x in raw.items()}


def _need_full(v):
    """Tạo tay thì phải đủ thông tin để người sau làm được. Tạo hàng loạt từ bộ mẫu thì không qua đây."""
    detail = catalog_data('mkt_type', v['type']).get('detail')
    if not v.get('need', '').strip():
        fail('Nhập yêu cầu.')
    if detail and not v.get('sizes'):
        fail('Chọn kích thước.')
    if detail == 'anh' and not v.get('pics'):
        fail('Nhập số ảnh.')
    if not v.get('want'):
        fail('Chọn muốn khách làm gì.')


def _create(request, team):
    user, data = request.user, _body(request)
    ask_id = _int(data.get('request'), 'Yêu cầu')
    if not can(user, 'mkt.create'):
        raise PermissionDenied('Bạn không có quyền tạo việc.')
    if ask_id:
        flow.need_manage(user)
    v = _checked(TaskInput(data=data))
    if v['due'] < timezone.localdate():
        fail('Ngày đăng đã qua.')
    _need_full(v)
    who, minutes = _by_step(data.get('who'), 'Người làm'), _by_step(data.get('minutes'), 'Thời gian làm')
    if (who or minutes) and not can(user, 'mkt.manage'):
        raise PermissionDenied('Chỉ Lead chọn người và thời gian cho từng bước.')
    shots = v.pop('shots', [])
    with transaction.atomic():
        ask = None
        if ask_id:
            ask = MktRequest.objects.select_for_update().filter(pk=ask_id, dept=MktRequest.MKT).first()
            if ask is None or ask.status not in (MktRequest.NEW, MktRequest.LATER):
                fail('Yêu cầu này đã được xử lý.')
        t = ContentTask.objects.create(code=next_code('mkt_task'), step_since=timezone.now(), created_by=user, **v)
        flow.build_steps(t, team, who, minutes)
        log(user, 'mkt.create', t, summary='Tạo việc')
        ids = save_sources(t, data.get('sources') or [], request.FILES, user)
        if shots:
            t.shots = [{**x, 'src': ids[x['src']] if x['src'] is not None and 0 <= x['src'] < len(ids) else None} for x in shots]
            t.save(update_fields=['shots'])
        if not flow.brief_missing(t):
            flow.start(t, user, team, flow.step_of(t))
        if ask:
            ask.status, ask.task, ask.answer = MktRequest.ACCEPTED, t, ''
            ask.save()
            log(user, 'mkt.request.accept', ask, summary=f'Nhận yêu cầu, tạo việc {t.code}')
            _answer(ask, user, 'Marketing đã nhận yêu cầu của bạn')
    return _full(request, t.pk, team, 201)


def _when(d):
    """Ngày đăng, giờ đăng (giờ bỏ trống được)."""
    try:
        return DateField().run_validation(d.get('due')), TimeField().run_validation(d['time']) if d.get('time') else None
    except ValidationError:
        fail('Ngày hoặc giờ đăng không hợp lệ.')


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def preview_view(request):
    """Các bước, hạn, người làm, trùng việc. {type, medical} khi sắp tạo, {task} khi đang sửa hạn; kèm {due, time, who, minutes, pin: {key, end}}"""
    d, team = request.data, Team()
    due, at = _when(d)
    key = None
    if d.get('pin'):
        try:
            key = (str(d['pin']['key']), DateTimeField().run_validation(d['pin']['end']))
        except (KeyError, TypeError, ValidationError):
            fail('Hạn không hợp lệ.')
    task = None
    if d.get('task'):
        flow.need_manage(request.user)
        task = _tasks(request.user, team).filter(OPEN_Q, pk=_int(d['task'], 'Việc')).first()
        if task is None:
            fail('Việc này không còn hoặc đã đóng.')
    return Response(flow.preview(request.user, team, {
        'type': str(d.get('type') or ''), 'medical': bool(d.get('medical')), 'due': due, 'time': at, 'pin': key,
        'who': _by_step(d.get('who'), 'Người làm'), 'minutes': _by_step(d.get('minutes'), 'Thời gian làm')}, task))


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def task_view(request, pk):
    team = Team()
    if request.method == 'PATCH':
        with transaction.atomic():
            _edit(flow.lock(pk, request.user, team), request, team)
    return _full(request, pk, team)


def _edit(t, request, team):
    user, manage = request.user, can(request.user, 'mkt.manage')
    if t.status not in t.OPEN:
        fail('Việc này đã đóng, không sửa được.')
    own = manage or t.created_by_id == user.pk
    if not own and not flow.can_act(user, t, team):
        raise PermissionDenied('Bạn không sửa được việc này.')
    v = _checked(TaskInput(t, data=request.data, partial=True))
    v.pop('due', None)                      # ngày đăng đi qua hành động riêng vì kéo theo hạn từng bước
    rebuild = {k: v.pop(k) for k in ('type', 'medical', 'has_customer') if k in v and v[k] != getattr(t, k)}
    for k in ('type', 'medical', 'has_customer'):
        v.pop(k, None)
    if not own and set(v) - WORKER:
        raise PermissionDenied('Người làm chỉ sửa được nội dung chi tiết, chữ đăng kèm, bài tham khảo.')
    before, at = _snap(t), t.time
    if 'need' in v and not v['need'].strip() and t.status == t.DOING:
        fail('Việc đang làm phải có yêu cầu.')
    if 'shots' in v:
        have = set(t.sources.values_list('pk', flat=True))
        v['shots'] = [{**x, 'src': x['src'] if x['src'] in have else None} for x in v['shots']]
    if 'brief' in v:
        v['brief'] = {**t.brief, **v['brief']}
    for k, x in v.items():
        setattr(t, k, x)
    if rebuild:
        if not own or t.current:
            fail('Việc đã qua bước đầu nên không đổi loại việc hay điều kiện duyệt được. Trả về bước đầu rồi đổi.')
        keep = {s.key: s.assignee_id for s in t.steps.all()}
        old = snapshot(t, tuple(rebuild))
        for k, x in rebuild.items():
            setattr(t, k, x)
        if not t.has_customer:
            t.consent = False
        t.steps.all().delete()
        same = {} if 'type' in rebuild else keep
        live = {x['key'] for x in flow._plan(t.type, t.medical or t.has_customer, team.clock)}
        flow.build_steps(t, team, {k: x for k, x in same.items() if k in live and (x is None or team.anywhere(x))})
        log(user, 'mkt.edit', t, summary='Đổi loại việc, điều kiện duyệt', changes=diff(old, snapshot(t, tuple(rebuild))))
    t.save()
    if t.time != at and not rebuild:
        flow._tell_due(t, flow._relay(t, team), user)
    changes = diff(before, _snap(t))
    if changes:
        log(user, 'mkt.edit', t, summary='Sửa đề bài' if set(changes) == {'brief'} else 'Sửa thông tin', changes=changes)


def _act_next(t, request, team, d):
    flow.advance(t, request.user, team, _int(d.get('step'), 'Bước'), d.get('links'), d.get('checks'))


def _act_back(t, request, team, d):
    flow.send_back(t, request.user, team, _int(d.get('step'), 'Bước'), _int(d.get('to'), 'Bước'),
                   str(d.get('error') or ''), str(d.get('text') or ''), str(d.get('at') or ''))


def _act_assign(t, request, team, d):
    flow.assign(t, request.user, team, _int(d.get('step'), 'Bước'), _int(d.get('person'), 'Người làm'))


def _act_due(t, request, team, d):
    try:
        day = DateField().run_validation(d.get('due'))
    except ValidationError:
        fail('Ngày đăng không hợp lệ.')
    flow.move_due(t, request.user, team, day)


def _act_plan(t, request, team, d):
    """{due, time, steps: [{key, minutes, person}]}: lưu cả bảng Giao người, đổi hạn"""
    day, at = _when(d)
    rows = d.get('steps')
    if not isinstance(rows, list) or any(not isinstance(x, dict) or 'key' not in x or 'minutes' not in x for x in rows):
        fail('Các bước không hợp lệ.')
    flow.replan(t, request.user, team, day, at, [{'key': str(x['key']), 'minutes': x['minutes'], 'person': _int(x.get('person'), 'Người làm')} for x in rows])


def _act_rescue(t, request, team, d):
    """{need: phút, how: keep | move}"""
    flow.apply_rescue(t, request.user, team, _need_minutes(d), d.get('how'))


def _need_minutes(d):
    n = _int(d.get('need'), 'Số giờ cần thêm')
    if n is None or not 1 <= n <= 30000:
        fail('Nhập cần thêm mấy giờ.')
    return n


def _act_sources(t, request, team, d):
    """{items: [{id?, link | asset | file, note}], drop: [id]}; có file thì gửi FormData như lúc tạo"""
    user, d = request.user, _body(request)
    if t.status not in t.OPEN:
        fail('Việc này đã đóng.')
    if not (can(user, 'mkt.manage') or t.created_by_id == user.pk or flow.can_act(user, t, team)):
        raise PermissionDenied('Bạn không sửa được việc này.')
    save_sources(t, d.get('items') or [], request.FILES, user, d.get('drop') or [])


def _act_cancel(t, request, team, d):
    flow.cancel(t, request.user, str(d.get('reason') or ''))


def _act_reopen(t, request, team, d):
    flow.reopen(t, request.user, team, str(d.get('reason') or ''))


def _act_consent(t, request, team, d):
    user = request.user
    if t.status not in t.OPEN or not t.has_customer:
        fail('Việc này không cần xác nhận dùng ảnh.')
    if not (can(user, 'mkt.manage') or t.created_by_id == user.pk or flow.can_act(user, t, team)):
        raise PermissionDenied('Bạn không xác nhận được mục này.')
    ok = BooleanField().run_validation(d.get('ok'))
    if ok != t.consent:
        t.consent = ok
        t.save(update_fields=['consent'])
        log(user, 'mkt.consent', t, summary='Xác nhận khách đồng ý dùng ảnh' if ok else 'Bỏ xác nhận đồng ý dùng ảnh')


def _act_fix(t, request, team, d):
    user = request.user
    note = FixNote.objects.filter(task=t, pk=_int(d.get('fix'), 'Ghi chú')).first()
    if note is None or t.status not in t.OPEN:
        fail('Ghi chú này không còn sửa được.')
    if not (can(user, 'mkt.manage') or note.created_by_id == user.pk or flow.can_act(user, t, team)):
        raise PermissionDenied('Ghi chú này do người đang làm đánh dấu.')
    note.is_done = BooleanField().run_validation(d.get('ok'))
    note.save(update_fields=['is_done'])


def _act_comment(t, request, team, d):
    text = str(d.get('text') or '').strip()
    if not text:
        fail('Chưa viết gì.')
    TaskComment.objects.create(task=t, author=request.user, text=text[:2000])
    step = flow.step_of(t) if t.status in t.OPEN else None
    flow._tell('mkt_comment', f'{request.user.display_name} trao đổi trong việc', t, [step.assignee if step else None, t.created_by], request.user,
               body=f'{t.title}: {text[:200]}')


def _act_version(t, request, team, d):
    user, f, link = request.user, request.FILES.get('file'), str(d.get('link') or '').strip()
    if t.status not in t.OPEN:
        fail('Việc này đã đóng.')
    if not (can(user, 'mkt.manage') or t.created_by_id == user.pk or flow.can_act(user, t, team)):
        raise PermissionDenied('Bạn không nộp bản cho việc này được.')
    if not f and not link:
        fail('Chọn file hoặc dán link.')
    if f:
        check_file(f)
    if link:
        try:
            flow.URLValidator(schemes=['http', 'https'])(link)
        except flow.DjangoError:
            fail('Link phải bắt đầu bằng http.')
    last = TaskVersion.objects.filter(task=t).order_by('-no').values_list('no', flat=True).first() or 0
    TaskVersion.objects.create(task=t, no=last + 1, file=f or '', file_name=f.name[:200] if f else '', link=link, note=str(d.get('note') or '').strip()[:300],
                               created_by=user)
    log(user, 'mkt.version', t, summary=f'Nộp bản {last + 1}')


def _act_channel(t, request, team, d):
    """{channel, caption?, time?}: chữ, giờ đăng riêng của một kênh, khi việc còn mở · {channel, result: {view, react, msg, save, ...}}: kết quả bài đã đăng"""
    user, ch = request.user, d.get('channel')
    if ch not in t.channels:
        fail('Việc này không đăng kênh đó.')
    name = catalog_name('mkt_channel', ch)
    if 'result' in d:
        if not can(user, 'mkt.create'):
            raise PermissionDenied('Bạn không nhập được kết quả bài đăng.')
        if t.status != t.DONE:
            fail('Bài chưa đăng nên chưa có kết quả.')
        r, old = d['result'] if isinstance(d['result'], dict) else {}, t.results.get(ch, {})
        new = {k: _int(r[k], label) if k in r else old.get(k) for k, label in RESULT.items()}      # ô không gửi lên thì giữ số cũ
        for k, v in new.items():
            if v is not None and not 0 <= v <= (100 if k in PERCENT else 10 ** 10):
                fail(f'{RESULT[k]} không hợp lệ.')
        if new['avg'] and new['len'] and new['avg'] > new['len']:
            fail('Xem trung bình dài hơn cả video, kiểm tra lại.')
        new = {k: v for k, v in new.items() if v is not None}
        if new and {k: old.get(k) for k in RESULT} == {k: new.get(k) for k in RESULT}:
            return
        if new:
            new['at'] = timezone.localdate().isoformat()
        t.results = {**{k: v for k, v in t.results.items() if k != ch}, **({ch: new} if new else {})}
        t.save(update_fields=['results'])
        if new != old:
            log(user, 'mkt.result', t, summary=f'Nhập kết quả {name}', changes={name: [{k: v for k, v in old.items() if k in RESULT} or None, {k: v for k, v in new.items() if k in RESULT} or None]})
        return
    if t.status not in t.OPEN:
        fail('Việc này đã đóng.')
    if not (can(user, 'mkt.manage') or t.created_by_id == user.pk or flow.can_act(user, t, team)):
        raise PermissionDenied('Bạn không sửa được việc này.')
    before = snapshot(t, ('captions', 'times'))
    if 'caption' in d:
        text = str(d['caption'] or '').strip()[:5000]
        t.captions = {**{k: v for k, v in t.captions.items() if k != ch}, **({ch: text} if text else {})}
    if 'time' in d:
        raw = d['time'] or None
        try:
            at = TimeField().run_validation(raw) if raw else None
        except ValidationError:
            fail('Giờ đăng không hợp lệ.')
        t.times = {**{k: v for k, v in t.times.items() if k != ch}, **({ch: at.strftime('%H:%M')} if at else {})}
    t.save(update_fields=['captions', 'times'])
    if diff(before, snapshot(t, ('captions', 'times'))):
        log(user, 'mkt.edit', t, summary=f'Sửa chữ, giờ đăng riêng của {name}')


ACTIONS = {'sources': _act_sources, 'plan': _act_plan, 'rescue': _act_rescue, 'channel': _act_channel, 'next': _act_next, 'back': _act_back, 'assign': _act_assign, 'due': _act_due, 'cancel': _act_cancel, 'reopen': _act_reopen,
           'consent': _act_consent, 'fix': _act_fix, 'comment': _act_comment, 'version': _act_version}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.manage')])
def rescue_view(request, pk):
    """?need=phút: hai cách xử lý khi bước đang làm bị trễ"""
    team = Team()
    t = _tasks(request.user, team).filter(OPEN_Q, pk=pk).first()
    if t is None or not flow.tight(t, team):
        fail('Việc này không còn trễ.')
    return Response(flow.rescue_view(t, team, _need_minutes(request.query_params)))


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def task_action(request, pk, action):
    if action not in ACTIONS:
        raise NotFound('Không có thao tác này.')
    team = Team()
    with transaction.atomic():
        ACTIONS[action](flow.lock(pk, request.user, team), request, team, request.data)
    return _full(request, pk, team)


# ---- yêu cầu từ các bộ phận ----
def _requests(user):
    qs = MktRequest.objects.filter(dept=MktRequest.MKT).select_related('created_by', 'task', 'clinic').prefetch_related('task__steps')
    return qs if scope(user, 'mkt.read') in ('all', 'team') else qs.filter(created_by=user)


def _answer(ask, by, title, body=''):
    if ask.created_by_id and ask.created_by_id != by.pk:
        transaction.on_commit(lambda: notify_event('mkt_answer', title, body=body or f'{ask.code} {ask.title}', data={'request_id': ask.pk}, people=[ask.created_by]))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.request')])
def requests_view(request):
    """GET ?from=&to= theo ngày gửi (yêu cầu chưa xét, đang làm luôn trả về) · POST {title, why, need_by, impact, urgent}"""
    user = request.user
    if request.method == 'POST':
        v = _checked(RequestInput(data=request.data))
        if v['need_by'] < timezone.localdate():
            fail('Ngày cần đã qua.')
        with transaction.atomic():
            r = MktRequest.objects.create(code=next_code('mkt_request'), created_by=user, **v)
            log(user, 'mkt.request.create', r, summary='Gửi yêu cầu')
            transaction.on_commit(lambda: notify_event('mkt_request', 'Yêu cầu mới cho Marketing', body=f'{r.title} ({user.display_name})', data={'request_id': r.pk}))
        return Response(request_row(r, user), status=201)
    keep = Q(status__in=(MktRequest.NEW, MktRequest.LATER)) | Q(status=MktRequest.ACCEPTED, task__status__in=ContentTask.OPEN)
    rows = in_period(_requests(user), request.query_params, 'created_at__date', keep=keep)[:LIMIT]
    return Response([request_row(r, user) for r in rows])


@api_view(['PATCH'])
@permission_classes([IsAuthenticated, needs('mkt.request')])
def request_view(request, pk):
    """{action: score {impact, urgent, effort} | later | new | reject {answer} | withdraw | edit}. Nhận yêu cầu = tạo việc kèm request."""
    user, d = request.user, request.data
    action = d.get('action')
    with transaction.atomic():
        r = MktRequest.objects.select_for_update().filter(pk__in=_requests(user).order_by().values('pk'), pk=pk).first()
        if r is None:
            raise NotFound('Yêu cầu này không còn hoặc bạn không được xem.')
        waiting = r.status in (r.NEW, r.LATER)
        if action in ('withdraw', 'edit'):
            if r.created_by_id != user.pk:
                raise PermissionDenied('Chỉ người gửi sửa hoặc rút được yêu cầu.')
            if not waiting:
                fail('Marketing đã xử lý yêu cầu này.')
            if action == 'edit':
                v = _checked(RequestInput(r, data=d, partial=True))
                before = snapshot(r, tuple(v))
                for k, x in v.items():
                    setattr(r, k, x)
                r.save()
                log(user, 'mkt.request.edit', r, summary='Sửa yêu cầu', changes=diff(before, snapshot(r, tuple(v))))
            else:
                r.status = r.WITHDRAWN
                r.save(update_fields=['status'])
                log(user, 'mkt.request.withdraw', r, summary='Rút yêu cầu')
            return Response(request_row(r, user))
        flow.need_manage(user)
        if action == 'new' and r.status == r.REJECTED:
            waiting = True
        if not waiting:
            fail('Yêu cầu này đã được xử lý.')
        if action == 'score':
            for k, label in (('impact', 'Tác động'), ('urgent', 'Độ gấp'), ('effort', 'Công sức')):
                x = _int(d.get(k), label)
                if x is None or not 1 <= x <= 5:
                    fail(f'{label} chấm từ 1 đến 5.')
                setattr(r, k, x)
            r.save()
            log(user, 'mkt.request.score', r, summary='Chấm điểm yêu cầu')
        elif action in ('later', 'new'):
            r.status, r.answer = r.LATER if action == 'later' else r.NEW, str(d.get('answer') or '').strip()[:300]
            r.save()
            log(user, f'mkt.request.{action}', r, summary='Để sau' if action == 'later' else 'Đưa lại vào chờ xét', reason=r.answer)
            if action == 'later':
                _answer(r, user, 'Marketing để yêu cầu của bạn lại sau', r.answer)
        elif action == 'reject':
            r.answer = str(d.get('answer') or '').strip()[:300]
            if not r.answer:
                fail('Ghi lý do từ chối.')
            r.status = r.REJECTED
            r.save()
            log(user, 'mkt.request.reject', r, summary='Từ chối yêu cầu', reason=r.answer)
            _answer(r, user, 'Marketing từ chối yêu cầu của bạn', r.answer)
        else:
            fail('Không có thao tác này.')
    return Response(request_row(r, user))
