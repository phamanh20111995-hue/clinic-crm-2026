"""Cài đặt > Kết nối. Mã truy cập chỉ đi vào, không bao giờ trả ra."""
from datetime import date

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.quyen.views import needs

from . import sync
from .models import Connection, SyncLog
from .providers import PROVIDERS, ConnectError
from .secret import seal, unseal

TIMES, BACK = (1, 2, 4, 8), (3, 7, 28)


def fail(text):
    raise ValidationError({'detail': text})


def _provider(kind):
    p = PROVIDERS.get(kind)
    if p is None or p.check is None:
        fail('Nơi này chưa mở kết nối.')
    return p


def _row(kind, p, c):
    base = {'kind': kind, 'name': p.name, 'gives': p.gives, 'without': p.without, 'steps': p.steps, 'open': p.check is not None, 'ids': p.ids, 'what': 'fanpage' if p.into == 'posts' else 'tài khoản quảng cáo', 'status': c.status if c else ''}
    if c is None:
        return base
    return {**base, 'accounts': c.config.get('account_names', []), 'times': c.config.get('times', 4), 'back': c.config.get('back', 3), 'since': c.since, 'expires_on': c.expires_on,
            'last_ok': c.last_ok, 'error': c.error, 'running': bool(c.running_since and timezone.now() - c.running_since < sync.STUCK)}


def _all():
    have = {c.kind: c for c in Connection.objects.all()}
    names = {**{k: p.name for k, p in PROVIDERS.items()}, 'drive_kh': 'Google Drive, ảnh khách', 'drive_kho': 'Google Drive, kho tư liệu'}
    return {'rows': [_row(k, p, have.get(k)) for k, p in PROVIDERS.items()],
            'logs': [{'id': x.pk, 'name': names.get(x.kind, x.kind), 'ok': x.ok, 'text': x.text, 'by': x.by.display_name if x.by else '', 'at': x.created_at} for x in SyncLog.objects.select_related('by')[:60]]}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('connect.manage')])
def connections_view(request):
    return Response(_all())


def _token(kind, d):
    """Mã vừa dán, hoặc mã đang dùng nếu để trống."""
    t = str(d.get('token') or '').strip()
    if t:
        return t
    c = Connection.objects.filter(kind=kind).first()
    old = unseal(c.secret) if c else ''
    return old or fail('Dán mã truy cập.')


def _check(p, token, ids=None):
    if not p.ids:
        return p.check(token)
    ids = [x for x in (str(i).strip() for i in (ids if isinstance(ids, list) else [])) if x.isdigit() and 5 <= len(x) <= 25]
    return p.check(token, ids[:50])


def _day(raw, what):
    try:
        return date.fromisoformat(raw) if raw else None
    except (TypeError, ValueError):
        fail(f'{what} không hợp lệ.')


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('connect.manage')])
def connection_action(request, kind, action):
    """check {token} · save {token?, accounts, times, back, since, expires_on} · run · pause · resume · off"""
    p, user, d = _provider(kind), request.user, request.data
    if action == 'check':
        try:
            return Response(_check(p, _token(kind, d), d.get('ids')))
        except ConnectError as e:
            fail(str(e))
    if action == 'save':
        return _save(kind, p, user, d)
    c = Connection.objects.filter(kind=kind).first()
    if c is None:
        raise NotFound('Nơi này chưa nối.')
    if action == 'run':
        if c.status == c.PAUSED:
            fail('Đang tạm dừng. Chạy lại rồi mới lấy số được.')
        sync.start(c.pk, user)
        return Response({**_all(), 'started': True})
    if action not in ('pause', 'resume', 'off'):
        raise NotFound('Không có thao tác này.')
    log(user, f'connect.{action}', c, summary=p.name)
    if action == 'off':
        c.delete()                                         # xoá luôn mã; số đã lấy vẫn còn
    else:
        c.status = c.PAUSED if action == 'pause' else c.ON
        c.save(update_fields=['status'])
    return Response(_all())


def _save(kind, p, user, d):
    token, picked = _token(kind, d), d.get('accounts')
    if d.get('times') not in TIMES or d.get('back') not in BACK:
        fail('Chọn số lần lấy và số ngày lấy lại.')
    if not isinstance(picked, list) or not picked:
        fail(f'Chọn ít nhất một {"fanpage" if p.into == "posts" else "tài khoản quảng cáo"}.')
    try:
        names = {a['id']: a for a in _check(p, token, picked)['accounts']}
    except ConnectError as e:
        fail(str(e))
    if any(a not in names for a in picked):
        fail('Có mục đã chọn mà mã này không xem được.')
    wrong = [names[a]['name'] for a in picked if names[a].get('currency') not in ('', None, 'VND')]
    if wrong:
        fail(f'{", ".join(wrong)} không tính bằng tiền Việt nên chưa lấy được.')
    since, ends, today = _day(d.get('since'), 'Ngày bắt đầu lấy'), _day(d.get('expires_on'), 'Ngày hết hạn'), timezone.localdate()
    if since and not 0 <= (today - since).days <= 400:
        fail('Lấy số cũ tối đa 400 ngày.')
    if ends and ends <= today:
        fail('Mã này đã hết hạn.')
    with transaction.atomic():
        c = Connection.objects.select_for_update().filter(kind=kind).first()
        new = c is None
        c = c or Connection(kind=kind)
        before = c.since
        c.secret, c.status, c.error = seal(token), c.ON, ''
        c.config = {'accounts': picked, 'account_names': [{'id': a, 'name': names[a]['name']} for a in picked], 'times': d['times'], 'back': d['back']}
        c.since, c.expires_on, c.updated_by = since, ends, user
        if since != before or new:
            c.last_ok = None                               # đổi ngày bắt đầu thì lấy lại từ đầu
        c.save()
        log(user, 'connect.add' if new else 'connect.edit', c, summary=f'{p.name}: {", ".join(names[a]["name"] for a in picked)}'[:250])
    sync.start(c.pk, user)
    return Response({**_all(), 'started': True})
