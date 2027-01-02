"""Chép ảnh, video khách lên Google Drive, mỗi khách một thư mục.

Ảnh khách <cơ sở> / <mã khách> <tên> / <ngày> Buổi N, dịch vụ / Trước | Trong lúc làm | Sau
run() làm lần lượt: tạo thư mục, chép file, chuyển chỗ, dọn thùng rác, nhận file người ta bỏ thẳng vào Drive, bỏ bản gốc trên máy chủ khi đã giữ đủ ngày.
Chép nền: gọi kick() sau khi có ảnh mới và khi có người mở phần mềm; máy chủ thì lệnh lay_so. File nào hỏng thì ghi lỗi ở file đó, lần sau thử lại."""
import hashlib
import logging
import mimetypes
import re
import sys
import tempfile
import threading
import time
from datetime import timedelta
from pathlib import PurePosixPath

from django.core.files.base import File
from django.db import close_old_connections
from django.db.models import Exists, F, OuterRef, Q, Sum
from django.http import Http404, StreamingHttpResponse
from django.utils import timezone

from apps.cauhinh.services import codes_with, get_setting
from apps.chat.notifications import notify_event
from apps.integrations.gdrive import FOLDER, Drive, Missing, read_key
from apps.integrations.models import Connection
from apps.integrations.providers import ConnectError
from apps.integrations.sync import note
from apps.integrations.secret import unseal

from .models import Customer, CustomerImage, PhotoFolder

logger = logging.getLogger(__name__)
KIND, STUCK, GAP, AGAIN = 'drive_kh', timedelta(minutes=20), timedelta(minutes=5), timedelta(minutes=10)
NO_VISIT = 'Chưa gắn buổi'


def code_of(pk):
    return f'KH-{pk:06d}'


def linked():
    return Connection.objects.filter(kind=KIND).first()


def bought():
    """Khách đã mua liệu trình: có gói trong đơn kế toán đã duyệt."""
    from apps.contracts.models import TreatmentCourse
    return Exists(TreatmentCourse.objects.filter(customer=OuterRef('pk'), is_deleted=False, contract__is_deleted=False, contract__approval_status='approved'))


def has_bought(pk):
    return Customer.objects.filter(bought(), pk=pk, is_deleted=False).exists()


def _eligible():
    """Khách được có thư mục, theo Cài đặt."""
    from apps.appointments.models import Appointment
    when, qs = get_setting('photo.folder_when'), Customer.objects.filter(is_deleted=False, photo_folder__isnull=True)
    if when == 'den':
        return qs.filter(Exists(Appointment.objects.filter(customer=OuterRef('pk')).exclude(status__in=('pending', 'confirmed', 'cancelled'))) | bought())
    if when == 'anh':
        return qs.filter(Exists(CustomerImage.objects.filter(customer=OuterRef('pk'))))
    return qs.filter(bought())


def client(c):
    raw = unseal(c.secret)
    if not raw:
        raise ConnectError('Không mở được khoá đã lưu. Dán lại file khoá.', lost=True)
    return Drive(read_key(raw))


# ---- tên thư mục
def _clean(text, n=120):
    return ' '.join(re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str(text or '')).split())[:n].strip(' .')


def folder_name(c):
    return _clean(f'{code_of(c.pk)} {c.full_name}', 200)


def visit_names(customer):
    """{mã lịch: '2027-01-02 Buổi 3, Trị sẹo'}"""
    from .photos import services_of
    out, n, treat = {}, 0, codes_with('visit_type', 'treat')
    for a in customer.appointments.exclude(status='cancelled').prefetch_related('services').select_related('service').order_by('scheduled_at', 'id'):
        is_treat = a.visit_type in treat
        n += is_treat
        names = ', '.join(s.name for s in services_of(a))
        out[a.pk] = _clean(f'{timezone.localtime(a.scheduled_at):%Y-%m-%d} ' + ', '.join(x for x in (f'Buổi {n}' if is_treat else 'Tư vấn, khám', names) if x))
    return out


class Box:
    """Nơi để ảnh của khách. Giữ mã các thư mục đã tạo để không hỏi Drive mỗi ảnh."""

    def __init__(self, c, drive):
        self.c, self.d, self.cfg, self.names = c, drive, c.config, {}

    def clinic(self, customer):
        from apps.contracts.models import Contract
        cl = next((x.clinic for x in Contract.objects.filter(customer=customer, clinic__isnull=False, is_deleted=False).select_related('clinic').order_by('created_at')[:1]), None)
        if cl is None:
            img = customer.images.filter(clinic__isnull=False).select_related('clinic').first()
            cl = img.clinic if img else None
        key, name = (str(cl.pk), f'Ảnh khách {cl.name}') if cl else ('0', 'Ảnh khách')
        have = self.cfg.setdefault('clinics', {})
        if key not in have:
            have[key] = self.d.folder(_clean(name), self.cfg['root'], self.cfg['drive'])
            self.save()
        return have[key]

    def save(self):
        Connection.objects.filter(pk=self.c.pk).update(config=self.cfg)

    def make(self, customer):
        name = folder_name(customer)
        pk = self.d.folder(name, self.clinic(customer), self.cfg['drive'])
        return PhotoFolder.objects.update_or_create(customer=customer, defaults={'drive_id': pk, 'name': name, 'dirs': {}})[0]

    def place(self, folder, img):
        """Mã thư mục của đúng buổi, đúng loại."""
        from .photos import TYPES
        if img.customer_id not in self.names:
            self.names[img.customer_id] = visit_names(img.customer)
        visit = str(img.appointment_id) if img.appointment_id in self.names[img.customer_id] else ''
        kind = img.image_type
        key = f'{visit}|{kind}'
        if key not in folder.dirs:
            if visit not in folder.dirs:
                folder.dirs[visit] = self.d.folder(self.names[img.customer_id][int(visit)] if visit else NO_VISIT, folder.drive_id, self.cfg['drive'])
            folder.dirs[key] = self.d.folder(_clean(TYPES.get(kind, kind)), folder.dirs[visit], self.cfg['drive'])
            folder.save(update_fields=['dirs'])
        return folder.dirs[key]


def _measure(f):
    h, n = hashlib.md5(), 0
    for part in iter(lambda: f.read(1 << 20), b''):
        h.update(part)
        n += len(part)
    f.seek(0)
    return h.hexdigest(), n


def _mark(img, **v):
    CustomerImage.all_objects.filter(pk=img.pk).update(**v)


def _send(box, img):
    """Chép một file, đối chiếu rồi mới ghi là xong."""
    from .photos import original, original_name
    folder = getattr(img.customer, 'photo_folder', None)
    f = original(img)
    if not f or not f.storage.exists(f.name):
        raise ConnectError('Không thấy file gốc trên máy chủ.')
    with f.storage.open(f.name, 'rb') as fh:
        md5, size = (img.md5, img.size) if img.md5 and img.size else _measure(fh)
        parent = box.place(folder, img)
        have = next(box.d.find(f'appProperties has {{ key = \'crm\' and value = \'{img.pk}\' }} and trashed = false', box.cfg['drive'], 5), None) if img.drive_try else None      # lần trước đứt giữa chừng
        _mark(img, drive_try=timezone.now())
        d = have or box.d.upload(fh, size, original_name(img), parent, mimetypes.guess_type(f.name)[0] or 'application/octet-stream', img.pk)
    if d.get('md5Checksum') != md5:
        box.d.trash(d['id'])
        raise ConnectError('File trên Drive không giống bản gốc, sẽ chép lại.')
    moved = have and parent not in (have.get('parents') or [])
    _mark(img, drive_id=d['id'], drive_at=timezone.now(), drive_error='', md5=md5, size=size, drive_move=bool(moved))


def _move(box, img):
    now = box.d.get(img.drive_id)
    folder = getattr(img.customer, 'photo_folder', None)
    if folder is None:
        folder = img.customer.photo_folder = box.make(img.customer)
    to, old = box.place(folder, img), now.get('parents') or []
    if to not in old:
        box.d.patch(img.drive_id, addParents=to, removeParents=','.join(old))
    _mark(img, drive_move=False, drive_error='')


def _each(box, rows, work, done):
    """Làm từng ảnh. Thư mục bị ai xoá trên Drive thì tạo lại một lần; mất quyền thì dừng hẳn."""
    for img in rows:
        Connection.objects.filter(pk=box.c.pk).update(running_since=timezone.now())
        for again in (False, True):
            try:
                work(box, img)
                done.append(img.pk)
                break
            except Missing as e:
                folder = getattr(img.customer, 'photo_folder', None)
                if again or folder is None or work is _trash:
                    _mark(img, drive_error=str(e)[:200], drive_try=timezone.now())
                    break
                box.cfg['clinics'] = {}
                folder = img.customer.photo_folder = box.make(img.customer)
                box.names.pop(img.customer_id, None)
                if work is _move:
                    try:
                        box.d.get(img.drive_id)
                    except Missing:                                    # file không còn trên Drive: chép lại nếu máy chủ còn bản gốc
                        _mark(img, drive_id='', drive_at=None, drive_move=False, drive_error='File bị xoá trên Drive')
                        break
            except ConnectError as e:
                if e.lost or 'hết chỗ' in str(e) or 'Không gọi được' in str(e) or 'đang bận' in str(e):
                    raise
                _mark(img, drive_error=str(e)[:200], drive_try=timezone.now())
                break


def _trash(box, img):
    from .photos import _drop
    box.d.trash(img.drive_id)
    _drop(img)
    img.delete()


def _rename(box):
    for f in PhotoFolder.objects.filter(customer__is_deleted=False).select_related('customer').iterator():
        name = folder_name(f.customer)
        if name != f.name:
            try:
                box.d.patch(f.drive_id, {'name': name})
            except Missing:
                continue
            PhotoFolder.objects.filter(pk=f.pk).update(name=name)
    for f in PhotoFolder.objects.filter(customer__is_deleted=True).exclude(Exists(CustomerImage.all_objects.filter(customer=OuterRef('customer')))):       # khách đã gộp, ảnh đã chuyển hết
        box.d.trash(f.drive_id)
        f.delete()


# ---- file người ta bỏ thẳng vào Drive
def _owner(box, parent):
    """Thư mục này của khách nào, buổi nào, loại gì. Đi ngược lên tối đa 5 tầng vì người dùng có thể tự tạo thư mục con."""
    for _ in range(5):
        if not parent or parent == box.cfg['root']:
            return None
        f = PhotoFolder.objects.filter(drive_id=parent, customer__is_deleted=False).select_related('customer').first()
        if f:
            return f.customer, None, ''
        f = next((x for x in PhotoFolder.objects.filter(dirs__icontains=parent).select_related('customer') if parent in x.dirs.values()), None)
        if f:
            key = next(k for k, v in f.dirs.items() if v == parent)
            visit, _, kind = key.partition('|')
            return f.customer, int(visit) if visit else None, kind
        parent = (box.d.get(parent).get('parents') or [None])[0]
    return None


def _take(box, file):
    """Nhận một file mới trên Drive vào hồ sơ khách. Không chép lại lên Drive."""
    from .photos import add_photo
    where = _owner(box, (file.get('parents') or [None])[0])
    if not where:
        return False
    customer, visit, kind = where
    twin = CustomerImage.all_objects.filter(customer=customer, md5=file.get('md5Checksum') or '-').first()
    if twin:
        if not twin.drive_id:
            _mark(twin, drive_id=file['id'], drive_at=timezone.now(), drive_error='')
        return False
    with tempfile.TemporaryFile() as tmp:
        with box.d.read(file['id']) as r:
            for part in iter(lambda: r.read(1 << 20), b''):
                tmp.write(part)
        size = tmp.tell()
        tmp.seek(0)
        up = File(tmp, name=file['name'])
        up.size = size
        try:
            img = add_photo(up, None, customer, customer.appointments.filter(pk=visit).first() if visit else None, kind or 'khac', source='drive')
        except Exception as e:
            text = getattr(e, 'detail', e)
            note(KIND, False, f'{file["name"]} của {code_of(customer.pk)}: {text["detail"] if isinstance(text, dict) else text}')
            return False
    _mark(img, drive_id=file['id'], drive_at=timezone.now())
    return True


def _pull(box):
    """Xem trên Drive có gì đổi từ lần trước."""
    drive, n = box.cfg['drive'], 0
    if not box.cfg.get('page'):
        box.cfg['page'] = box.d.start_token(drive)
        box.save()
        return 0
    rows, page = box.d.changes(box.cfg['page'], drive)
    for x in rows:
        f, pk = x.get('file') or {}, x.get('fileId')
        if x.get('changeType') == 'drive' or not pk:
            continue
        img = CustomerImage.all_objects.filter(drive_id=pk).first()
        if x.get('removed') or f.get('trashed'):
            if img and not img.deleted_at:          # ảnh chỉ xoá được trong phần mềm: còn bản gốc thì chép lại, không còn thì báo
                _mark(img, **({'drive_error': 'File bị xoá trên Drive. Lấy lại trong thùng rác của Drive.'} if img.freed else {'drive_id': '', 'drive_at': None, 'drive_try': None}))
        elif img and img.freed and img.drive_error:
            _mark(img, drive_error='')
        elif not img and f.get('mimeType') != FOLDER and not (f.get('mimeType') or '').startswith('application/vnd.google-apps') and not (f.get('appProperties') or {}).get('crm'):
            n += _take(box, f)
    box.cfg['page'] = page
    box.save()
    return n


def _free(box):
    """Bỏ bản gốc trên máy chủ khi đã có trên Drive đủ số ngày đặt. Đối chiếu lại với Drive ngay trước khi bỏ."""
    from .photos import original
    keep = get_setting('photo.drive_keep')
    if not keep:
        return
    for img in CustomerImage.objects.filter(freed=False, drive_move=False, drive_error='', drive_at__lt=timezone.now() - timedelta(days=keep)).exclude(drive_id='')[:200]:
        f = original(img)
        if not f.name.startswith(('customer_images/', 'customer_originals/')) or img.source == 'tin':       # ảnh trong tin nhắn còn hiện ở hội thoại
            continue
        if img.media == 'anh' and not img.original:                 # ảnh cũ chỉ có một bản, là bản đang xem
            continue
        d = box.d.get(img.drive_id)
        if d.get('md5Checksum') == img.md5 and not d.get('trashed'):
            _mark(img, freed=True)
            f.storage.delete(f.name)


# ---- chạy
def run(user=None):
    """(được không, câu báo). Nhiều người mở cùng lúc thì chỉ một lần chạy."""
    now = timezone.now()
    if not Connection.objects.filter(Q(running_since=None) | Q(running_since__lt=now - STUCK), kind=KIND).exclude(status=Connection.PAUSED).update(running_since=now, last_try=now):
        return False, 'Đang chép rồi, hoặc đang tạm dừng.'
    c, sent, moved, got = Connection.objects.get(kind=KIND), [], [], 0
    try:
        box = Box(c, client(c))
        made = 0
        for k in _eligible().order_by('pk')[:500]:
            box.make(k)
            made += 1
            Connection.objects.filter(pk=c.pk).update(running_since=timezone.now())
        _rename(box)
        rel, retry = ('customer__photo_folder', 'appointment'), Q(drive_try=None) | Q(drive_try__lt=now - AGAIN) | Q(drive_error='')
        while True:                                                 # chép trong lúc này có ảnh mới thì làm luôn
            rows = list(CustomerImage.objects.filter(retry, drive_id='', freed=False, customer__photo_folder__isnull=False, customer__is_deleted=False).exclude(pk__in=sent).select_related(*rel).order_by('pk')[:50])
            n = len(sent)
            _each(box, rows, _send, sent)
            if len(rows) < 50 or len(sent) == n:
                break
        _each(box, CustomerImage.objects.filter(retry, drive_move=True, customer__isnull=False).exclude(drive_id='').select_related(*rel)[:500], _move, moved)
        _each(box, CustomerImage.all_objects.filter(deleted_at__lt=now - timedelta(days=get_setting('photo.trash_days'))).exclude(drive_id='')[:200], _trash, [])
        got = _pull(box)
        _free(box)
        bad = CustomerImage.objects.exclude(drive_error='').count()
        text = ', '.join(x for x in (f'chép {len(sent)} file' if sent else '', f'tạo {made} thư mục' if made else '', f'chuyển chỗ {len(moved)}' if moved else '', f'nhận {got} file từ Drive' if got else '') if x)
        Connection.objects.filter(pk=c.pk).update(status=Connection.ON, error=f'{bad} file chưa chép được, sẽ tự thử lại.' if bad else '', last_ok=timezone.now(), running_since=None)
        if text or user:
            note(KIND, True, text[:1].upper() + text[1:] or 'Không có gì mới', user)
        _full(box)
        return True, text
    except Exception as e:
        known = isinstance(e, ConnectError)
        if not known:
            logger.exception('Chep anh len Drive that bai')
        text, lost = str(e) if known else 'Phần mềm gặp lỗi khi chép ảnh, xem nhật ký máy chủ.', known and e.lost
        Connection.objects.filter(pk=c.pk).update(error=text[:300], running_since=None, **({'status': Connection.LOST} if lost else {}))
        if text != c.error or user:
            note(KIND, False, text, user)
        if (lost and c.status != Connection.LOST) or ('hết chỗ' in text and text != c.error):
            notify_event('photo_drive', 'Ảnh khách ngừng chép lên Google Drive', body=f'{text} Ảnh vẫn nằm đủ trong phần mềm.')
        return False, text


def used():
    return CustomerImage.all_objects.exclude(drive_id='').aggregate(s=Sum('size'))['s'] or 0


def _full(box):
    """Báo một lần khi dùng quá 80% dung lượng đã khai, mỗi mức khai một lần."""
    tb = box.cfg.get('tb')
    if tb and box.cfg.get('warned') != tb and used() >= tb * 0.8 * 10 ** 12:
        box.cfg['warned'] = tb
        box.save()
        notify_event('photo_drive', 'Google Drive ảnh khách sắp đầy', body=f'Đã dùng {used() / 10 ** 12:.2f} trên {tb} TB. Mua thêm dung lượng rồi sửa số ở Cài đặt, Google Drive.'.replace('.', ',', 1))


def _work():
    try:
        run()
    finally:
        close_old_connections()


def start():
    """Chép ngay ở luồng riêng, người dùng không phải chờ."""
    if 'test' not in sys.argv:
        threading.Thread(target=_work, daemon=True).start()


_seen = [0.0]


def kick(now=False):
    """Có ảnh mới (now) hoặc có người mở phần mềm mà tới giờ thì chép."""
    if 'test' in sys.argv or (not now and time.monotonic() - _seen[0] < 60):
        return
    _seen[0] = time.monotonic()
    try:
        c = linked()
        if c and c.status == c.ON and (c.running_since is None or timezone.now() - c.running_since > STUCK) and (now or c.last_try is None or timezone.now() - c.last_try >= GAP):
            start()
    except Exception:
        logger.exception('Khong khoi dong duoc viec chep anh')


# ---- đọc ngược từ Drive
def fetch(img):
    """Bản gốc đọc từ Drive, dùng như file thường."""
    c = linked()
    if not (img.freed and img.drive_id and c):
        raise FileNotFoundError(img.image.name)
    tmp = tempfile.SpooledTemporaryFile(1 << 25)
    with client(c).read(img.drive_id) as r:
        for part in iter(lambda: r.read(1 << 20), b''):
            tmp.write(part)
    tmp.seek(0)
    return tmp


def remote(path, kind, part):
    """Máy chủ không còn file: phát thẳng từ Drive, xem video tới đoạn nào thì lấy đoạn đó."""
    img = CustomerImage.all_objects.filter(Q(image=path) | Q(original=path), freed=True).exclude(drive_id='').first()
    c = linked()
    if not img or not c:
        raise Http404('Không tìm thấy file.')
    try:
        r = client(c).read(img.drive_id, part)
    except ConnectError as e:
        raise Http404(str(e))

    def body():
        with r:
            yield from iter(lambda: r.read(1 << 18), b'')
    out = StreamingHttpResponse(body(), status=206 if r.status == 206 else 200, content_type=kind)
    for h in ('Content-Length', 'Content-Range'):
        if r.headers.get(h):
            out[h] = r.headers[h]
    out['Accept-Ranges'] = 'bytes'
    return out
