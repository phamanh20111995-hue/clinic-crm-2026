"""Kho tư liệu: ảnh, video, bộ nhận diện (file, link) và câu trả lời mẫu (chữ, phải duyệt mới cho chép)."""
from datetime import timedelta
from pathlib import Path

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import BooleanField, DateField

from apps.audit.services import diff, log
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.customers.models import PhotoRequest
from apps.customers.photos import consent_of as photo_consent
from apps.quyen.registry import OWNER
from apps.quyen.services import can
from apps.quyen.views import needs
from apps.services.models import Service

from .flow import DjangoError, Team, URLValidator, fail
from .models import Asset, AssetVersion

IMAGE, VIDEO = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.heic'}, {'.mp4', '.mov', '.webm'}
SHOW = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}      # trình duyệt nào cũng xem được


def clean_url(raw, what='Link'):
    url = str(raw or '').strip()
    if url:
        try:
            URLValidator(schemes=['http', 'https'])(url)
        except DjangoError:
            fail(f'{what} phải bắt đầu bằng http.')
        if len(url) > 500:
            fail(f'{what} dài quá 500 ký tự.')
    return url


def kinds():
    return {i.code: i for i in catalog_items('mkt_asset')}


def is_text(code):
    i = kinds().get(code)
    return bool(i and i.data.get('text'))


# ---- hạn khách đồng ý ----
def consent_state(a):
    """'' không có hình khách · missing chưa ghi hạn · dead hết hạn · soon sắp hết · ok"""
    if not a.has_customer:
        return ''
    if not a.consent_until:
        return 'ok' if a.consent_open else 'missing'
    left = (a.consent_until - timezone.localdate()).days
    return 'dead' if left < 0 else 'soon' if left <= get_setting('mkt.consent_soon') else 'ok'


def expired(assets):
    return [a for a in assets if consent_state(a) == 'dead']


def consent_alerts():
    today = timezone.localdate()
    rows = list(Asset.objects.filter(is_active=True, has_customer=True, consent_until__lte=today + timedelta(days=get_setting('mkt.consent_soon'))).order_by('consent_until'))
    return [a for a in rows if a.consent_until < today], [a for a in rows if a.consent_until >= today]


# ---- hiển thị ----
def _live(a, versions):
    """Bản đang dùng được: chữ thì bản duyệt gần nhất, file thì bản mới nhất."""
    return next((v for v in versions if v.approved_at), None) if is_text(a.kind) else next(iter(versions), None)


def _url(v, request):
    if v is None or not v.file:
        return v.link if v else ''
    return request.build_absolute_uri(v.file.url) if request else v.file.url


def asset_brief(a):
    return {'id': a.pk, 'name': a.name, 'kind': a.kind, 'consent': consent_state(a), 'consent_until': a.consent_until, 'consent_open': a.consent_open}


def _doctor(user, team):
    return team.has('bs', user.pk)


def can_approve(user, team):
    return user.role == OWNER or _doctor(user, team) or (can(user, 'mkt.manage') and not get_setting('mkt.reply_doctor'))


def asset_row(a, user, team, request, full=False):
    versions = list(a.versions.all())
    last, live, text = next(iter(versions), None), _live(a, versions), is_text(a.kind)
    ext = Path(last.file.name).suffix.lower() if last and last.file else ''
    waiting = bool(text and last and not last.approved_at)
    row = {
        **asset_brief(a), 'service': a.service_id, 'service_name': a.service.name if a.service else '', 'has_customer': a.has_customer, 'is_active': a.is_active,
        'is_text': text, 'no': last.no if last else 0, 'text': (live or last).text if text and last else '', 'approved_by': live.approved_by.display_name if text and live and live.approved_by else '',
        'live_no': live.no if live else 0, 'waiting': waiting, 'new_text': last.text if waiting and live else '', 'url': _url(last, request), 'file_name': (last.file_name or last.link) if last else '',
        'preview': 'image' if ext in SHOW else 'video' if ext in VIDEO else '', 'tasks': [{'id': t.pk, 'title': t.title} for t in a.tasks.all()],
        'can_edit': can(user, 'mkt.create'), 'can_approve': waiting and can_approve(user, team),
    }
    if full:
        row['versions'] = [{'id': v.pk, 'no': v.no, 'name': v.file_name or v.link, 'text': v.text, 'url': _url(v, request), 'by': v.created_by.display_name if v.created_by else '', 'at': v.created_at,
                            'approved_by': v.approved_by.display_name if v.approved_by else ''} for v in versions]
    return row


def _qs():
    return Asset.objects.select_related('service').prefetch_related('versions__approved_by', 'versions__created_by', 'tasks')


def replies_waiting(user, team):
    """Số câu trả lời mẫu có bản mới nhất đang chờ người này duyệt."""
    if not can_approve(user, team):
        return 0
    texts = [c for c, i in kinds().items() if i.data.get('text')]
    return sum(1 for a in Asset.objects.filter(is_active=True, kind__in=texts).prefetch_related('versions') if (v := next(iter(a.versions.all()), None)) and not v.approved_at)


# ---- lưu ----
def add_version(a, user, file=None, link='', text='', team=None):
    from .sources import check_file
    v = AssetVersion(asset=a, no=(a.versions.order_by('-no').values_list('no', flat=True).first() or 0) + 1, created_by=user)
    if is_text(a.kind):
        v.text = str(text or '').strip()
        if not v.text:
            fail('Chưa có nội dung câu trả lời.')
        if len(v.text) > 2000:
            fail('Câu trả lời dài quá 2.000 ký tự.')
        if can_approve(user, team or Team()):
            v.approved_by, v.approved_at = user, timezone.now()
    else:
        v.link = clean_url(link)
        if not file and not v.link:
            fail('Chọn file hoặc dán link.')
        if file:
            check_file(file)
            v.file, v.file_name = file, file.name[:200]
    v.save()
    if v.text and not v.approved_at:
        team = team or Team()
        people = team.people.get('bs', []) if get_setting('mkt.reply_doctor') else team.managers()
        transaction.on_commit(lambda: notify_event('mkt_reply', 'Câu trả lời mẫu chờ bạn duyệt', body=f'{a.name}: {v.text[:150]}', data={'asset_id': a.pk}, people=[u for u in people if u.pk != user.pk]))
    return v


def store_task(task, user):
    """Bài đăng xong thì bản cuối vào kho. Mở lại rồi đăng lần nữa thì thêm bản mới, không thêm tư liệu thứ hai."""
    last = task.versions.first()
    if not get_setting('mkt.asset_auto') or last is None:
        return
    a = Asset.objects.filter(source=task).first()
    if a is None:
        ext, have = Path(last.file.name).suffix.lower() if last.file else '', kinds()
        kind = 'anh' if ext in IMAGE else 'video' if ext in VIDEO or task.type in ('video', 'live') else 'anh'
        if kind not in have:
            return
        a = Asset.objects.create(kind=kind, name=f'{task.title}, bản đăng'[:150], service=task.program.service if task.program else None, has_customer=task.has_customer, source=task, created_by=user)
        a.tasks.add(task)
    elif a.versions.filter(file=last.file.name if last.file else '', link=last.link).exists():
        return
    # dùng chung file của việc, không chép lại
    AssetVersion.objects.create(asset=a, no=(a.versions.order_by('-no').values_list('no', flat=True).first() or 0) + 1, file=last.file.name if last.file else '', file_name=last.file_name, link=last.link, created_by=last.created_by)


def _flag(v):
    try:
        return BooleanField().run_validation(v)
    except ValidationError:
        fail('Dữ liệu không hợp lệ.')


def _save(a, d):
    """Đọc từ JSON hoặc FormData. Sửa chỉ đụng ô có gửi lên."""
    new = a.pk is None
    if new:
        a.kind = str(d.get('kind') or '')
        i = kinds().get(a.kind)
        if i is None or not i.is_active:
            fail('Chọn loại tư liệu.')
    if new or 'name' in d:
        a.name = ' '.join(str(d.get('name') or '').split())[:150]
        if not a.name:
            fail('Nhập tên tư liệu.')
    if 'service' in d:
        raw = str(d.get('service') or '')
        a.service = Service.objects.filter(pk=int(raw)).first() if raw.isdigit() else None
    if 'has_customer' in d:
        a.has_customer = _flag(d.get('has_customer')) and not is_text(a.kind)
    if 'consent_until' in d:
        try:
            a.consent_until = DateField().run_validation(d.get('consent_until')) if d.get('consent_until') else None
        except ValidationError:
            fail('Ngày hết hạn không hợp lệ.')
    if 'consent_open' in d:
        a.consent_open = _flag(d.get('consent_open'))
    if not a.has_customer:
        a.consent_until, a.consent_open = None, False
    if a.consent_until:
        a.consent_open = False
    if a.pk and PhotoRequest.objects.filter(asset=a, status='duyet').exists():
        c = photo_consent(PhotoRequest.objects.get(asset=a).customer_id)
        a.has_customer, a.consent_until, a.consent_open = True, c.until if c else None, bool(c and not c.until)     # theo phiếu khách ký, không sửa tay
    a.save()


def _snap(a):
    return {'Tên': a.name, 'Dịch vụ': a.service.name if a.service else 'Dùng chung', 'Có hình khách': a.has_customer, 'Khách cho dùng đến': a.consent_until.isoformat() if a.consent_until else None}


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def assets_view(request):
    """GET ?off=1 gồm tư liệu đã ngừng · POST FormData {kind, name, service, has_customer, consent_until, file | link | text}"""
    user, team = request.user, Team()
    if request.method == 'POST':
        if not can(user, 'mkt.create'):
            raise PermissionDenied('Bạn không thêm được tư liệu.')
        with transaction.atomic():
            a = Asset(created_by=user)
            _save(a, request.data)
            add_version(a, user, request.FILES.get('file'), request.data.get('link'), request.data.get('text'), team)
            log(user, 'mkt.asset.create', a, summary=f'{catalog_name("mkt_asset", a.kind)}: {a.name}')
        return Response(asset_row(_qs().get(pk=a.pk), user, team, request), status=201)
    qs = _qs() if request.query_params.get('off') == '1' else _qs().filter(is_active=True)
    return Response({'results': [asset_row(a, user, team, request) for a in qs[:1000]], 'can_edit': can(user, 'mkt.create'),
                     'services': [{'id': s.pk, 'name': s.name} for s in Service.objects.filter(is_active=True).order_by('name')]})


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def asset_view(request, pk):
    user, team = request.user, Team()
    if request.method != 'GET' and not can(user, 'mkt.create'):
        raise PermissionDenied('Bạn không sửa được tư liệu.')
    with transaction.atomic():
        a = _qs().filter(pk=pk).first()
        if a is None:
            raise NotFound('Tư liệu này không còn.')
        if request.method == 'DELETE':
            if a.tasks.exists():
                fail('Tư liệu đang gắn với bài nên không xoá được. Hãy ngừng dùng.')
            log(user, 'mkt.asset.delete', a, summary=a.name)
            files = [v.file for v in a.versions.all() if v.file]
            a.delete()
            transaction.on_commit(lambda: [f.storage.delete(f.name) for f in files if f.name.startswith('marketing/kho/')])
            return Response(status=204)
        if request.method == 'PATCH':
            was = _snap(a)
            _save(a, request.data)
            changes = diff(was, _snap(a))
            if changes:
                log(user, 'mkt.asset.edit', a, summary=a.name, changes=changes)
    return Response(asset_row(_qs().get(pk=pk), user, team, request, full=True))


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def asset_action(request, pk, action):
    """version {file | link | text} · approve · off · on"""
    user, team = request.user, Team()
    with transaction.atomic():
        a = Asset.objects.select_for_update().filter(pk=pk).first()
        if a is None:
            raise NotFound('Tư liệu này không còn.')
        if action == 'approve':
            v = a.versions.first()
            if not can_approve(user, team):
                raise PermissionDenied('Câu trả lời mẫu phải bác sĩ duyệt.' if get_setting('mkt.reply_doctor') else 'Bạn không duyệt được câu này.')
            if v is None or not is_text(a.kind) or v.approved_at:
                fail('Không có bản nào chờ duyệt.')
            if request.data.get('no') != v.no:
                fail('Câu này vừa có bản mới hơn. Tải lại để xem rồi duyệt.')
            v.approved_by, v.approved_at = user, timezone.now()
            v.save(update_fields=['approved_by', 'approved_at'])
            log(user, 'mkt.asset.approve', a, summary=f'Duyệt {a.name}, bản {v.no}')
        elif not can(user, 'mkt.create'):
            raise PermissionDenied('Bạn không sửa được tư liệu.')
        elif action == 'version':
            v = add_version(a, user, request.FILES.get('file'), request.data.get('link'), request.data.get('text'), team)
            log(user, 'mkt.asset.edit', a, summary=f'{a.name}: thêm bản {v.no}')
        elif action in ('off', 'on'):
            if action == 'on' and PhotoRequest.objects.filter(asset=a, status='go').exists():
                fail('Khách đã rút lại đồng ý nên không dùng lại ảnh này được.')
            a.is_active = action == 'on'
            a.save(update_fields=['is_active'])
            log(user, 'mkt.asset.edit', a, summary=f'{a.name}: {"dùng lại" if a.is_active else "ngừng dùng"}')
        else:
            raise NotFound('Không có thao tác này.')
    return Response(asset_row(_qs().get(pk=pk), user, team, request, full=True))


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.reply')])
def replies_view(request):
    """Câu trả lời mẫu đã duyệt, cho Tele, Sale, CSKH, Trực page chép."""
    texts = [c for c, i in kinds().items() if i.data.get('text')]
    out = []
    for a in _qs().filter(is_active=True, kind__in=texts).order_by('name'):
        v = _live(a, list(a.versions.all()))
        if v:
            out.append({'id': a.pk, 'name': a.name, 'service': a.service.name if a.service else 'Dùng chung', 'text': v.text, 'by': v.approved_by.display_name if v.approved_by else ''})
    return Response(out)
