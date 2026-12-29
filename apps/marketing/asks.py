"""Nhờ bộ phận khác: gửi, nhận và giao người, báo xong, mở lại, từ chối, rút. Dùng chung bảng MktRequest.

Việc nhờ Marketing chỉ đi qua đây lúc gửi, sửa, rút; nhận và từ chối nằm ở màn Marketing (views.py) vì nhận là tạo việc sản xuất."""
import json
from pathlib import PurePosixPath

from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.attendance.people import OWNER, active_users, dept_of, receivers
from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import catalog_items, catalog_name
from apps.chat.notifications import notify_event
from apps.quyen.services import can
from apps.quyen.views import needs

from .flow import fail
from .models import ContentTask, MktRequest as R
from .sources import check_file

NORMAL, HURRY = 3, 5            # mức gấp; Lead Marketing chấm lại được
MAX_FILES = 10
OTHER = 'Việc khác'


def is_done(r):
    return r.status == R.FINISHED or (r.status == R.ACCEPTED and r.task is not None and r.task.status == ContentTask.DONE)


def _tell(r, event, title, people, by, mine=False):
    people = [u for u in people if u and u.pk != by.pk and u.is_active]
    body, data = f'{r.code} {r.title}', {'request_id': r.pk, 'mine': mine}
    if people:
        transaction.on_commit(lambda: notify_event(event, title, body=body, data=data, people=people), robust=True)


def _announce(r, by, again=False):
    if r.dept == R.MKT:
        name = by.display_name
        transaction.on_commit(lambda: notify_event('mkt_request', 'Yêu cầu mới cho Marketing', body=f'{r.title} ({name})', data={'request_id': r.pk}), robust=True)
    else:
        _tell(r, 'ask_new', f'{by.display_name} nhờ {"lại " if again else ""}{catalog_name("work_dept", r.dept)}', receivers(r.dept), by)


def open_ask(by, dept, kind, title, why, need_by, clinic_id=None, urgent=NORMAL, docs=()):
    r = R.objects.create(code=next_code('mkt_request'), created_by=by, dept=dept, kind=kind, title=title, why=why, need_by=need_by, clinic_id=clinic_id, urgent=urgent, docs=list(docs))
    log(by, 'ask.create', r, summary=f'Nhờ {catalog_name("work_dept", dept)}')
    _announce(r, by)
    return r


def _input(data, user, r=None):
    dept = data.get('dept') or (r.dept if r else '')
    item = next((i for i in catalog_items('work_dept') if i.code == dept and (i.is_active or (r and r.dept == dept))), None)
    if item is None:
        fail('Chọn bộ phận cần nhờ.')
    if dept == dept_of(user) and not (r and r.dept == dept):
        fail('Đây là bộ phận của bạn. Chọn bộ phận khác.')
    kind = str(data.get('kind') or '').strip()
    if kind not in (*item.data.get('types', []), OTHER) and not (r and kind == r.kind):
        fail('Chọn loại việc.')
    title, why = ' '.join(str(data.get('title') or '').split()), str(data.get('why') or '').strip()
    if not title:
        fail('Nhập việc cần làm.')
    if not why:
        fail('Ghi mô tả, lý do.')
    if len(title) > 200 or len(why) > 2000:
        fail('Nội dung quá dài. Việc cần làm tối đa 200 chữ cái, mô tả tối đa 2.000.')
    try:
        need = parse_date(str(data.get('need_by') or ''))
    except ValueError:
        need = None
    if need is None:
        fail('Chọn ngày cần.')
    if need < timezone.localdate() and not (r and need == r.need_by):
        fail('Ngày cần đã qua.')
    from apps.attendance.views import _clinic
    clinic = _clinic(user, data['clinic']) if data.get('clinic') else None
    return {'dept': dept, 'kind': kind, 'title': title, 'why': why, 'need_by': need, 'clinic_id': clinic, 'urgent': HURRY if data.get('hurry') else NORMAL}


def _data(request):
    """JSON thường, hoặc FormData {data: JSON, f0, f1...} khi có file."""
    if 'data' not in request.data:
        return request.data
    try:
        out = json.loads(request.data['data'])
    except ValueError:
        out = None
    return out if isinstance(out, dict) else fail('Dữ liệu không hợp lệ.')


def _docs(request, data, r=None):
    """Giữ lại file cũ có trong data.docs, thêm file mới. Trả (danh sách mới, các file phải xoá)."""
    keep = [d for d in (r.docs if r else []) if d['path'] in (data.get('docs') or [])]
    files = list(request.FILES.values())
    if len(keep) + len(files) > MAX_FILES:
        fail(f'Đính kèm tối đa {MAX_FILES} file.')
    for f in files:
        check_file(f)
    new = [{'name': f.name[-120:], 'path': default_storage.save(f'ask_docs/{timezone.now():%Y%m}/{timezone.now():%d%H%M%S%f}{PurePosixPath(f.name).suffix.lower()}', f)} for f in files]
    return keep + new, [d['path'] for d in (r.docs if r else []) if d not in keep]


def doc_links(r, request=None):
    link = lambda p: request.build_absolute_uri(default_storage.url(p)) if request else default_storage.url(p)
    return [{'name': d['name'], 'path': d['path'], 'url': link(d['path'])} for d in r.docs]


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.request')])
@parser_classes([JSONParser, MultiPartParser, FormParser])
@transaction.atomic
def asks_view(request):
    """{dept, kind, title, why, need_by, hurry, clinic}"""
    data = _data(request)
    v = _input(data, request.user)
    docs, _ = _docs(request, data)
    r = open_ask(request.user, v['dept'], v['kind'], v['title'], v['why'], v['need_by'], v['clinic_id'], v['urgent'], docs)
    return Response({'id': r.pk, 'code': r.code}, status=201)


def can_take(user, r, people=None):
    return r.dept != R.MKT and (user.role == OWNER or any(u.pk == user.pk for u in receivers(r.dept, people)))


def workers(r, user):
    """Giao được cho ai: người trong bộ phận nhận, và chính người nhận việc."""
    people = list(active_users())
    ok = {u.pk for u in receivers(r.dept, people)} | {user.pk}
    return [u for u in people if u.pk in ok or dept_of(u) == r.dept]


@api_view(['GET', 'POST', 'PUT'])
@permission_classes([IsAuthenticated])
@parser_classes([JSONParser, MultiPartParser, FormParser])
@transaction.atomic
def ask_view(request, pk):
    """GET: ai nhận được việc này. PUT: người gửi sửa. POST {action: take {worker, promise} | reject {reason} | done {result} | reopen {reason} | withdraw}"""
    user = request.user
    r = R.objects.select_for_update(of=('self',)).select_related('created_by', 'worker', 'task').filter(pk=pk).first()
    if r is None:
        raise NotFound('Việc này không còn.')
    mine, taker = r.created_by_id == user.pk, can_take(user, r)
    if not (mine or taker or r.worker_id == user.pk):
        raise NotFound('Việc này không còn hoặc bạn không được xem.')
    if request.method == 'GET':
        return Response([{'id': u.pk, 'name': u.display_name} for u in workers(r, user)] if taker else [])
    if request.method == 'PUT':
        return _edit(request, r, mine)
    data, action = _data(request), str(_data(request).get('action'))
    text = lambda k, n: ' '.join(str(data.get(k) or '').split())[:n]
    waiting = r.status in (R.NEW, R.LATER)
    if action == 'withdraw':
        if not mine:
            raise PermissionDenied('Chỉ người gửi rút được.')
        if not waiting:
            fail('Bên nhận đã xử lý việc này nên không rút được.')
        r.status = R.WITHDRAWN
        log(user, 'ask.withdraw', r, summary='Rút việc nhờ')
    elif action == 'reopen':
        if not mine or r.status != R.FINISHED:
            fail('Chỉ người nhờ mở lại được việc đã xong.')
        r.status, r.done_at, why = R.ACCEPTED, None, text('reason', 300)
        if not why:
            fail('Ghi còn thiếu gì.')
        r.answer = why
        log(user, 'ask.reopen', r, summary='Chưa xong, mở lại', reason=why)
        _tell(r, 'ask_new', f'{user.display_name}: chưa xong, làm tiếp. {why}'[:200], [r.worker], user)
    elif r.dept == R.MKT:
        fail('Việc nhờ Marketing nhận ở màn Marketing.')
    elif action == 'take':
        if not taker:
            raise PermissionDenied('Bạn không nhận việc của bộ phận này.')
        if not (waiting or r.status == R.ACCEPTED):
            fail('Việc này đã đóng. Tải lại để xem.')
        who = next((u for u in workers(r, user) if u.pk == data.get('worker')), None)
        if who is None:
            fail('Chọn người làm.')
        try:
            promise = parse_date(str(data.get('promise') or ''))
        except ValueError:
            promise = None
        first = waiting
        r.status, r.worker, r.promise, r.answer = R.ACCEPTED, who, promise or r.need_by, '' if first else r.answer
        log(user, 'ask.take', r, summary=f'{"Nhận việc, giao" if first else "Đổi người làm:"} {who.display_name}')
        if first:
            _tell(r, 'ask_answer', f'Đã nhận, {who.display_name} làm, hẹn {r.promise:%d/%m}', [r.created_by], user, True)
        _tell(r, 'ask_new', f'{user.display_name} giao việc cho bạn', [who], user)
    elif action == 'reject':
        if not taker:
            raise PermissionDenied('Bạn không nhận việc của bộ phận này.')
        if not waiting:
            fail('Việc này đã được xử lý.')
        r.answer = text('reason', 300)
        if not r.answer:
            fail('Ghi lý do từ chối.')
        r.status = R.REJECTED
        log(user, 'ask.reject', r, summary='Từ chối việc nhờ', reason=r.answer)
        _tell(r, 'ask_answer', f'Từ chối: {r.answer}'[:200], [r.created_by], user, True)
    elif action == 'done':
        if not (taker or r.worker_id == user.pk):
            raise PermissionDenied('Người làm hoặc người nhận việc mới báo xong được.')
        if r.status != R.ACCEPTED:
            fail('Việc này không ở bước đang làm.')
        r.status, r.result, r.done_at = R.FINISHED, text('result', 500), timezone.now()
        log(user, 'ask.done', r, summary='Làm xong việc nhờ', reason=r.result)
        _tell(r, 'ask_answer', 'Đã làm xong việc bạn nhờ', [r.created_by], user, True)
    else:
        fail('Không có thao tác này.')
    r.save()
    return Response({'ok': True})


def _edit(request, r, mine):
    user = request.user
    if not mine:
        raise PermissionDenied('Chỉ người gửi sửa được.')
    if r.status not in (R.NEW, R.LATER, R.REJECTED):
        fail('Bên nhận đã xử lý việc này nên không sửa được.')
    data, was, again = _data(request), r.dept, r.status == R.REJECTED
    for k, v in _input(data, user, r).items():
        setattr(r, k, v)
    r.docs, gone = _docs(request, data, r)
    r.status, r.answer = R.NEW, ''
    r.save()
    for path in gone:
        transaction.on_commit(lambda path=path: default_storage.delete(path))
    log(user, 'ask.edit', r, summary='Sửa và gửi lại' if again else 'Sửa việc nhờ')
    if again or was != r.dept:
        _announce(r, user, again)
    return Response({'ok': True})
