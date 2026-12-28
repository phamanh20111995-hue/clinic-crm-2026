"""Tạo một loạt việc cho chương trình từ bộ nội dung mẫu (Cài đặt, Bộ nội dung mẫu)."""
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import catalog_items
from apps.quyen.services import can
from apps.quyen.views import needs

from . import flow
from .flow import Team, fail
from .models import ContentTask, Program
from .serializers import TaskInput

FROM_INFO = {'aud': 'khach', 'proof': 'manh'}           # mục đề bài: mục thông tin chương trình đã có sẵn


def create_many(user, program, items):
    """items: [{title, type, channels, due, time, stage, pillar}]. Đề bài lấy sẵn từ thông tin chương trình, còn thiếu thì việc nằm ở Chờ đề bài."""
    if not can(user, 'mkt.create'):
        raise PermissionDenied('Bạn không có quyền tạo việc.')
    if not isinstance(items, list) or not 1 <= len(items) <= 40:
        fail('Chọn từ 1 đến 40 việc.')
    today, team, out, checked = timezone.localdate(), Team(), [], []
    briefs = {i.code for i in catalog_items('mkt_brief') if i.is_active}
    brief = {k: program.info[v][:1000] for k, v in FROM_INFO.items() if k in briefs and program.info.get(v)}
    keys = ('title', 'type', 'channels', 'due', 'time', 'stage', 'pillar', 'medical', 'has_customer')
    for n, x in enumerate(items, 1):
        s = TaskInput(data={**{k: x[k] for k in keys if k in x}, 'program': program.pk, 'brief': brief} if isinstance(x, dict) else {})
        if not s.is_valid():
            e = next(iter(s.errors.values()))
            while isinstance(e, (list, dict)):
                e = e[0] if isinstance(e, list) else next(iter(e.values()))
            fail(f'Việc {n}: {e}')
        if s.validated_data['due'] < today:
            fail(f'"{s.validated_data["title"]}": ngày đăng đã qua.')
        checked.append(s.validated_data)
    for v in checked:
        t = ContentTask.objects.create(code=next_code('mkt_task'), step_since=timezone.now(), created_by=user, **v)
        flow.build_steps(t, team)
        log(user, 'mkt.create', t, summary='Tạo việc từ bộ mẫu')
        if not flow.brief_missing(t):
            flow.start(t, user, team, flow.step_of(t))
        out.append(t.pk)
    return out


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def batch_view(request):
    """{program, items}"""
    pid = request.data.get('program')
    p = Program.objects.filter(pk=pid if isinstance(pid, int) else 0, is_active=True).first()
    if p is None:
        fail('Chương trình này không còn hoặc đã ngưng.')
    with transaction.atomic():
        ids = create_many(request.user, p, request.data.get('items'))
    return Response({'n': len(ids), 'ids': ids}, status=201)
