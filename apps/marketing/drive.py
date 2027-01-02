"""Kho tư liệu nối Google Drive. Nhiều Gmail chia sẻ thư mục cho một địa chỉ của phần mềm, quyền Người xem. Phần mềm chỉ đọc.

File vẫn nằm trên Drive. Kho giữ tên, loại, dịch vụ, hạn khách cho dùng và ảnh xem nhanh; mở hay tải thì phát thẳng từ Drive."""
import logging
import sys
import threading
import time
from datetime import timedelta
from mimetypes import guess_type
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.db import close_old_connections, transaction
from django.db.models import Count, Q
from django.http import Http404, StreamingHttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.services import log
from apps.cauhinh.services import catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.integrations.gdrive import FOLDER, Drive, Missing, link_id, quote, read_key
from apps.integrations.models import Connection
from apps.integrations.providers import ConnectError
from apps.integrations.secret import seal, unseal
from apps.integrations.sync import note
from apps.quyen.services import can
from apps.quyen.views import needs
from apps.services.models import Service

from .flow import fail
from .models import Asset, DriveFolder, DriveMail

logger = logging.getLogger(__name__)
KIND, STUCK, DEEP, THUMBS = 'drive_kho', timedelta(minutes=20), 6, 300
META = 'id,name,mimeType,size,md5Checksum,thumbnailLink,createdTime'


def linked():
    return Connection.objects.filter(kind=KIND).first()


def client(c):
    raw = unseal(c.secret)
    if not raw:
        raise ConnectError('Không mở được khoá đã lưu. Chọn lại file khoá.', lost=True)
    return Drive(read_key(raw), write=False)


def _kind_ok(mime):
    return mime.startswith(('image/', 'video/', 'audio/')) or mime in ('application/pdf', 'application/postscript', 'application/illustrator', 'application/zip') or 'photoshop' in mime


# ---- lấy tư liệu mới ----
def walk(g, folder):
    """Mọi file trong thư mục, gồm thư mục con."""
    todo, seen, out = [(folder.drive_id, 0)], set(), []
    while todo:
        pk, deep = todo.pop()
        if pk in seen:
            continue
        seen.add(pk)
        for f in g.find(f'{quote(pk)} in parents and trashed = false', fields=META, size=1000):
            if f['mimeType'] == FOLDER:
                if deep < DEEP:
                    todo.append((f['id'], deep + 1))
            elif _kind_ok(f['mimeType']):
                out.append(f)
    return out


def _take(g, folder):
    """Đồng bộ một thư mục. Trả (số mới, số không còn)."""
    g.get(folder.drive_id, 'id')                       # mất quyền thì Google báo không thấy, khác với thư mục trống
    files = walk(g, folder)
    ids = [f['id'] for f in files]
    have = {a.drive_id: a for a in Asset.objects.exclude(drive_id='').filter(Q(folder=folder) | Q(drive_id__in=ids[:900]))}
    for i in range(900, len(ids), 900):
        have.update({a.drive_id: a for a in Asset.objects.filter(drive_id__in=ids[i:i + 900])})
    md5s, new, skipped = set(Asset.objects.filter(is_active=True, drive_gone=False).exclude(drive_md5='').values_list('drive_md5', flat=True)), 0, 0
    for f in files:
        a, md5 = have.get(f['id']), f.get('md5Checksum', '')
        facts = {'drive_name': f['name'][:250], 'drive_mime': f['mimeType'][:120], 'drive_md5': md5, 'drive_size': int(f.get('size') or 0), 'drive_gone': False}
        if a is None:
            if md5 and md5 in md5s:
                skipped += 1
                continue
            md5s.add(md5)
            a = Asset.objects.create(kind=folder.kind, name=(PurePosixPath(f['name']).stem or f['name'])[:150], service=folder.service, has_customer=folder.has_customer, folder=folder, fresh=True, drive_id=f['id'], **facts)
            new += 1
        else:
            if a.drive_md5 != md5 and a.thumb:
                a.thumb.delete(save=False)
            changed = {k: v for k, v in {**facts, 'folder_id': a.folder_id or folder.pk}.items() if getattr(a, k) != v}
            if changed or not a.thumb:
                for k, v in changed.items():
                    setattr(a, k, v)
                a.save()
        a._link = f.get('thumbnailLink')
        if a._link and not a.thumb:
            _queue(g).append(a)
    gone = [a.pk for a in have.values() if a.folder_id == folder.pk and a.drive_id not in set(ids) and not a.drive_gone]
    for i in range(0, len(gone), 500):
        Asset.objects.filter(pk__in=gone[i:i + 500]).update(drive_gone=True)
    DriveFolder.objects.filter(pk=folder.pk).update(error='', skipped=skipped)
    return new, len(gone)


def _queue(g):
    if not hasattr(g, 'thumbs'):
        g.thumbs = []
    return g.thumbs


def _thumbs(g):
    """Ảnh xem nhanh của Google chỉ sống vài giờ nên chép về. Mỗi lượt một số, còn lại lượt sau."""
    for a in _queue(g)[:THUMBS]:
        try:
            with g.picture(a._link) as r:
                raw = r.read(3 * 1024 * 1024)
            if raw[:3] == b'\xff\xd8\xff' or raw[:4] == b'\x89PNG':
                a.thumb.save('x.jpg', ContentFile(raw), save=False)
                Asset.objects.filter(pk=a.pk).update(thumb=a.thumb.name)
        except ConnectError:
            continue


def run(user=None):
    """Xem mọi mail đang lấy. Trả (được không, câu báo). Nhiều người bấm cùng lúc thì chỉ một lần chạy."""
    now = timezone.now()
    if not Connection.objects.filter(Q(running_since=None) | Q(running_since__lt=now - STUCK), kind=KIND).exclude(status=Connection.PAUSED).update(running_since=now, last_try=now):
        return False, 'Đang lấy rồi, đợi một lát.'
    c = Connection.objects.get(kind=KIND)
    try:
        g, new, gone, lost = client(c), 0, 0, []
        g.token()
        for m in DriveMail.objects.filter(is_active=True).prefetch_related('folders'):
            bad = False
            for f in m.folders.all():
                try:
                    n, x = _take(g, f)
                    new, gone = new + n, gone + x
                except Missing:
                    bad = True
                    DriveFolder.objects.filter(pk=f.pk).update(error='Không xem được thư mục này')
                Connection.objects.filter(pk=c.pk).update(running_since=timezone.now())
            if bad and not m.lost_at:
                lost.append(m.mail)
            DriveMail.objects.filter(pk=m.pk).update(lost_at=(m.lost_at or timezone.now()) if bad else None, **({} if bad else {'last_ok': timezone.now()}))
        _thumbs(g)
        text = ', '.join(x for x in (f'{new} tư liệu mới' if new else '', f'{gone} file không còn trên Drive' if gone else '', f'mất quyền xem {", ".join(lost)}' if lost else '') if x)
        Connection.objects.filter(pk=c.pk).update(status=Connection.ON, error='', last_ok=timezone.now(), running_since=None)
        if text or user:
            note(KIND, not lost, text or 'Không có gì mới', user)
        if lost:
            notify_event('mkt_drive', 'Kho tư liệu mất quyền xem Drive', body=f'{", ".join(lost)}. Đăng nhập mail đó, chia sẻ lại thư mục cho địa chỉ của phần mềm.', data={'tab': 'kho'})
        return True, text or 'Không có gì mới'
    except Exception as e:
        known = isinstance(e, ConnectError)
        if not known:
            logger.exception('Lay tu lieu tu Drive that bai')
        text, dead = str(e) if known else 'Phần mềm gặp lỗi khi lấy tư liệu, xem nhật ký máy chủ.', known and e.lost
        Connection.objects.filter(pk=c.pk).update(error=text[:300], running_since=None, **({'status': Connection.LOST} if dead else {}))
        if text != c.error or user:
            note(KIND, False, text, user)
        return False, text


def _work(user=None):
    try:
        run(user)
    finally:
        close_old_connections()


def start(user=None):
    if 'test' in sys.argv:
        return run(user)
    threading.Thread(target=_work, args=(user,), daemon=True).start()
    return None


def due(c):
    return bool(c and c.status == c.ON and (c.running_since is None or timezone.now() - c.running_since > STUCK)
                and (c.last_try is None or timezone.now() - c.last_try >= timedelta(minutes=get_setting('mkt.drive_gap'))))


_seen = [0.0]


def kick():
    """Gọi khi có người mở màn Marketing."""
    if 'test' in sys.argv or time.monotonic() - _seen[0] < 60:
        return
    _seen[0] = time.monotonic()
    try:
        if due(linked()):
            start()
    except Exception:
        logger.exception('Khong khoi dong duoc viec lay tu lieu')


# ---- mở file ----
def path_of(a):
    ext = PurePosixPath(a.drive_name).suffix.lower()
    return f'drive-kho/{a.pk}/{a.drive_id[:12]}{ext}'


def serve(path, part, name=None):
    """Phát file từ Drive. Link đã có chữ ký có hạn, kiểm ở config.media."""
    pk = path.split('/')[1]
    a, c = Asset.objects.filter(pk=pk).exclude(drive_id='').first() if pk.isdigit() else None, linked()
    if a is None or c is None or path != path_of(a):
        raise Http404('Không tìm thấy file.')
    try:
        r = client(c).read(a.drive_id, part)
    except ConnectError as e:
        raise Http404(str(e))

    def body():
        with r:
            yield from iter(lambda: r.read(1 << 18), b'')
    kind = a.drive_mime or guess_type(a.drive_name)[0] or 'application/octet-stream'
    out = StreamingHttpResponse(body(), status=206 if r.status == 206 else 200, content_type=kind if kind.startswith(('image/', 'video/', 'audio/', 'application/pdf')) and 'svg' not in kind else 'application/octet-stream')
    for h in ('Content-Length', 'Content-Range'):
        if r.headers.get(h):
            out[h] = r.headers[h]
    out['Accept-Ranges'], out['X-Content-Type-Options'], out['Referrer-Policy'] = 'bytes', 'nosniff', 'no-referrer'
    return out


# ---- Cài đặt ----
def state():
    c = linked()
    if c is None:
        return {'on': False, 'mails': [], 'keepers': _people()}
    n = dict(Asset.objects.filter(is_active=True, drive_gone=False, folder__isnull=False).values_list('folder').annotate(n=Count('pk')))
    return {'on': True, 'email': c.config.get('email', ''), 'status': c.status, 'error': c.error, 'last_ok': c.last_ok, 'running': bool(c.running_since and timezone.now() - c.running_since < STUCK), 'gap': get_setting('mkt.drive_gap'),
            'keepers': _people(), 'services': [{'id': s.pk, 'name': s.name} for s in Service.objects.filter(is_active=True).order_by('name')],
            'mails': [{'id': m.pk, 'mail': m.mail, 'name': m.name, 'keeper': m.keeper_id, 'keeper_name': m.keeper.display_name if m.keeper else '', 'keeper_off': bool(m.keeper and not m.keeper.is_active), 'quota': m.quota, 'on': m.is_active, 'lost_at': m.lost_at, 'last_ok': m.last_ok,
                       'folders': [{'id': f.pk, 'name': f.name, 'link': f'https://drive.google.com/drive/folders/{f.drive_id}', 'kind': f.kind, 'service': f.service_id, 'has_customer': f.has_customer, 'error': f.error, 'n': n.get(f.pk, 0), 'skipped': f.skipped} for f in m.folders.all()]}
                      for m in DriveMail.objects.select_related('keeper').prefetch_related('folders')]}


def _people():
    return [{'id': u.pk, 'name': u.display_name} for u in User.objects.filter(is_active=True, role__in=('MKT', 'LEAD_MKT', 'QUAN_LY', 'CHU_DN', 'TRUC_PAGE', 'LEAD_TRUC_PAGE')).order_by('first_name')]


def _ask(fn):
    try:
        return fn()
    except ConnectError as e:
        fail(str(e))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('connect.manage')])
def drive_view(request, action=''):
    """GET tình trạng · POST key {key} · run · pause · resume · off"""
    user = request.user
    if request.method == 'GET':
        return Response(state())
    c = linked()
    if action == 'key':
        key = _ask(lambda: read_key(request.data.get('key')))
        _ask(lambda: Drive(key, write=False).token())
        import json
        c = c or Connection(kind=KIND)
        new = c.pk is None
        c.secret, c.status, c.error, c.config, c.updated_by = seal(json.dumps(key)), c.ON, '', {**c.config, 'email': key['client_email']}, user
        c.save()
        log(user, 'connect.add' if new else 'connect.edit', c, summary='Google Drive, kho tư liệu')
        return Response(state())
    if c is None:
        raise NotFound('Chưa nối Google Drive.')
    if action == 'run':
        if c.status == c.PAUSED:
            fail('Đang tạm dừng. Chạy lại rồi mới lấy được.')
        start(user)
        return Response({**state(), 'started': True})
    if action not in ('pause', 'resume', 'off'):
        raise NotFound('Không có thao tác này.')
    log(user, f'connect.{action}', c, summary='Google Drive, kho tư liệu')
    if action == 'off':
        c.delete()
    else:
        c.status = c.PAUSED if action == 'pause' else c.ON
        c.save(update_fields=['status'])
    return Response(state())


def _rule(f, d):
    """Loại, dịch vụ, có hình khách của một thư mục. Tư liệu mới về mà chưa ai sắp xếp thì đổi theo."""
    from .assets import is_text, kinds
    if 'kind' in d:
        i = kinds().get(d['kind'])
        if i is None or is_text(d['kind']):
            fail('Chọn loại tư liệu.')
        f.kind = d['kind']
    if 'service' in d:
        f.service = Service.objects.filter(pk=d['service']).first() if isinstance(d['service'], int) else None
    if 'has_customer' in d:
        if not isinstance(d['has_customer'], bool):
            fail('Dữ liệu không hợp lệ.')
        f.has_customer = d['has_customer']


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('connect.manage')])
def mails_view(request):
    return _save_mail(request, DriveMail())


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('connect.manage')])
def mail_view(request, pk):
    m = DriveMail.objects.filter(pk=pk).first()
    if m is None:
        raise NotFound('Mail này không còn.')
    if request.method == 'PATCH':
        return _save_mail(request, m)
    if Asset.objects.filter(folder__mail=m).filter(Q(tasks__isnull=False)).exists():
        fail('Có tư liệu của mail này đang gắn với bài. Chọn Ngừng lấy thay vì xoá.')
    with transaction.atomic():
        log(request.user, 'connect.edit', linked() or m, summary=f'Kho tư liệu: bỏ mail {m.mail}')
        names = [a.thumb for a in Asset.objects.filter(folder__mail=m).exclude(thumb='')]
        Asset.objects.filter(folder__mail=m).delete()
        m.delete()
        transaction.on_commit(lambda: [t.storage.delete(t.name) for t in names])
    return Response(state())


def _save_mail(request, m):
    """{mail, name, keeper, quota, on, links: [link thư mục]}. links gửi lên là đủ danh sách đang lấy."""
    d, user, c, new = request.data, request.user, linked(), m.pk is None
    if c is None:
        fail('Chọn file khoá trước.')
    if new or 'mail' in d:
        m.mail = str(d.get('mail') or '').strip().lower()
        if '@' not in m.mail or len(m.mail) > 200:
            fail('Nhập đúng địa chỉ mail.')
        if DriveMail.objects.filter(mail=m.mail).exclude(pk=m.pk).exists():
            fail('Mail này đã có.')
    for k, n in (('name', 100), ('quota', 40)):
        if k in d:
            setattr(m, k, str(d[k] or '').strip()[:n])
    if 'keeper' in d:
        m.keeper = User.objects.filter(pk=d['keeper'], is_active=True).first() if isinstance(d['keeper'], int) else None
    if new and m.keeper is None:
        fail('Chọn người giữ mail này.')
    if isinstance(d.get('on'), bool):
        m.is_active = d['on']
    found = None
    if new or 'links' in d:
        links = [x for x in (str(x).strip() for x in d.get('links') or []) if x]
        if not links:
            fail('Dán link ít nhất một thư mục.')
        g, found = _ask(lambda: client(c)), {}
        for x in links[:30]:
            pk = _ask(lambda: link_id(x))
            try:
                f = g.get(pk, 'id,name,mimeType,owners(emailAddress)')
            except Missing:
                fail(f'Chưa xem được thư mục {x[:80]}. Chia sẻ thư mục đó cho {g.email}, quyền Người xem, rồi bấm lại.')
            except ConnectError as e:
                fail(str(e))
            if f['mimeType'] != FOLDER:
                fail(f'"{f["name"]}" là một file, không phải thư mục.')
            own = [o.get('emailAddress', '').lower() for o in f.get('owners') or []]
            if own and m.mail not in own:
                fail(f'Thư mục "{f["name"]}" là của {own[0]}, không phải {m.mail}. Sửa lại địa chỉ mail để sau này biết tìm ở đâu.')
            other = DriveFolder.objects.filter(drive_id=f['id']).exclude(mail=m.pk).select_related('mail').first()
            if other:
                fail(f'Thư mục "{f["name"]}" đã lấy ở mail {other.mail.mail}.')
            found[f['id']] = f['name'][:200]
    with transaction.atomic():
        m.save()
        if found is not None:
            have = {f.drive_id: f for f in m.folders.all()}
            for pk, name in found.items():
                f = have.get(pk) or DriveFolder(mail=m, drive_id=pk, kind='anh', has_customer=True)          # chưa rõ thì coi là có hình khách, an toàn hơn
                f.name, f.error = name, ''
                f.save()
            for pk, f in have.items():
                if pk not in found:
                    if Asset.objects.filter(folder=f, tasks__isnull=False).exists():
                        fail(f'Thư mục "{f.name}" có tư liệu đang gắn với bài nên không bỏ được.')
                    Asset.objects.filter(folder=f).delete()
                    f.delete()
        log(user, 'connect.edit', c, summary=f'Kho tư liệu: {"thêm" if new else "sửa"} mail {m.mail}')
    go = m.is_active and found is not None and c.status != c.PAUSED
    if go:
        start(user)
    return Response({**state(), 'started': go})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated, needs('connect.manage')])
def folder_view(request, pk):
    f = DriveFolder.objects.filter(pk=pk).first()
    if f is None:
        raise NotFound('Thư mục này không còn.')
    with transaction.atomic():
        _rule(f, request.data)
        f.save()
        Asset.objects.filter(folder=f, fresh=True).update(kind=f.kind, service=f.service, has_customer=f.has_customer, **({} if f.has_customer else {'consent_until': None, 'consent_open': False}))
        if f.has_customer:                                 # tư liệu đã sắp xếp cũng phải có hạn khách cho dùng
            Asset.objects.filter(folder=f).update(has_customer=True)
        log(request.user, 'connect.edit', linked() or f, summary=f'Thư mục {f.name}: {catalog_name("mkt_asset", f.kind)}, {f.service.name if f.service else "dùng chung"}{", có hình khách" if f.has_customer else ""}')
    return Response(state())


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def pull_view(request):
    """Lấy file mới ngay, bấm ở màn Kho tư liệu."""
    c = linked()
    if c is None or not can(request.user, 'mkt.create'):
        fail('Chưa nối Google Drive.')
    if c.status == c.PAUSED:
        fail('Đang tạm dừng lấy từ Drive. Nhờ Chủ doanh nghiệp chạy lại ở Cài đặt, Kết nối.')
    start(request.user)
    return Response({'ok': True})


def brief():
    """Cho màn Kho: đang nối chưa, mail nào mất quyền, người giữ nào đã nghỉ."""
    c = linked()
    if c is None:
        return {'on': False, 'mails': []}
    return {'on': True, 'running': bool(c.running_since and timezone.now() - c.running_since < STUCK), 'last_ok': c.last_ok, 'error': c.error,
            'mails': [{'id': m.pk, 'mail': m.mail, 'lost_at': m.lost_at, 'keeper': m.keeper.display_name if m.keeper else '', 'keeper_off': bool(m.keeper is None or not m.keeper.is_active), 'on': m.is_active} for m in DriveMail.objects.select_related('keeper')]}
