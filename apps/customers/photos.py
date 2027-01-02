"""Ảnh khách: nhận file, góc cần chụp của một buổi, đồng ý dùng ảnh, cặp ảnh cho Marketing.

File gốc giữ nguyên từng byte (original; video và ảnh cũ thì chính là image). image, thumb chỉ là bản nhẹ để mở nhanh trên màn hình; tải xuống và
dùng cho Marketing luôn lấy bản gốc qua open_original(). Ảnh gốc không bao giờ bị vẽ đè: khoanh vùng, che mắt nằm ở marks, chỉ in vào bản sao khi đưa sang Marketing."""
import hashlib
import io
import os
import uuid
from datetime import datetime, timedelta
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont, ImageOps
from rest_framework.exceptions import ValidationError

from apps.audit.services import log
from apps.cauhinh.services import catalog_data, catalog_items, catalog_name, codes_with, get_setting
from apps.chat.notifications import notify_event

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()                   # ảnh HEIC của iPhone
except ImportError:
    pass

from .models import CustomerImage, PhotoConsent, PhotoRequest

VIDEO = {'.mp4': 'video/mp4', '.mov': 'video/quicktime', '.webm': 'video/webm'}
LONG, SMALL = 2400, 480                      # cạnh dài nhất của bản xem nhanh và ảnh trong danh sách
TYPES = dict(CustomerImage.IMAGE_TYPE_CHOICES)
BEFORE = ('truoc', 'tinh_trang')
FACE_GUIDES = ('mat', 'trai45', 'phai45', 'trai90', 'phai90')
KINDS = {'JPEG': '.jpg', 'MPO': '.jpg', 'PNG': '.png', 'WEBP': '.webp', 'BMP': '.bmp', 'TIFF': '.tif', 'HEIF': '.heic'}
Image.MAX_IMAGE_PIXELS = 250_000_000


def bad(msg):
    raise ValidationError({'detail': msg})


# ---- nhận file
def _jpeg(im, side):
    im = im.copy()
    im.thumbnail((side, side), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=88, optimize=True)
    return out.getvalue()


def _taken(im):
    raw = im.getexif().get_ifd(0x8769).get(0x9003) or im.getexif().get(0x0132)
    try:
        at = timezone.make_aware(datetime.strptime(str(raw), '%Y:%m:%d %H:%M:%S'))
        return at if at <= timezone.now() + timedelta(days=1) else None
    except (TypeError, ValueError):
        return None


def clean_type(v):
    if v not in TYPES:
        bad('Chọn loại ảnh.')
    return v


def clean_angle(v):
    if v and not any(i.code == v for i in catalog_items('photo_angle')):
        bad('Góc chụp này không có trong danh mục.')
    return v or ''


def add_photo(upload, user, customer=None, appointment=None, image_type='tinh_trang', angle='', zone='', notes='', source='tai', clinic_id=None):
    """Kiểm tra, xử lý rồi lưu một file. Trả ảnh mới; file trùng của cùng khách thì trả ảnh đã có."""
    if not upload or not upload.size:
        bad('Chưa chọn tệp, hoặc tệp rỗng.')
    ext, digest, md5 = PurePosixPath(upload.name or '').suffix.lower(), hashlib.sha256(), hashlib.md5()
    for part in upload.chunks():
        digest.update(part)
        md5.update(part)
    upload.seek(0)
    img = CustomerImage(customer=customer, appointment=appointment, clinic_id=appointment.clinic_id if appointment else clinic_id, image_type=clean_type(image_type), angle=clean_angle(angle),
                        zone=str(zone or '').strip()[:80], notes=str(notes or '').strip()[:1000], source=source, file_name=str(upload.name or '')[:200], file_hash=digest.hexdigest(), size=upload.size, md5=md5.hexdigest(), uploaded_by=user)
    twin = CustomerImage.objects.filter(file_hash=img.file_hash, customer=customer).first()
    if twin:
        return twin
    name = uuid.uuid4().hex
    if ext in VIDEO:
        limit = get_setting('photo.max_video')
        if upload.size > limit * 1024 * 1024:
            bad(f'Video tối đa {limit} MB.')
        head = upload.read(16)
        upload.seek(0)
        if head[4:8] not in (b'ftyp', b'moov', b'wide', b'mdat') and head[:4] != b'\x1aE\xdf\xa3':
            bad('Tệp này không phải video MP4, MOV, WebM.')
        img.media, img.taken_at = 'video', timezone.now()
        img.image.save(name + ext, upload, save=False)
    else:
        limit = get_setting('photo.max_image')
        if upload.size > limit * 1024 * 1024:
            bad(f'Ảnh tối đa {limit} MB.')
        try:
            im = Image.open(upload)
            if im.format not in KINDS:
                raise ValueError
            suffix = KINDS[im.format]
            img.taken_at = _taken(im) or timezone.now()
            im = ImageOps.exif_transpose(im)
            if im.mode in ('RGBA', 'LA', 'P'):
                im = im.convert('RGBA')
                im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
            im = im.convert('RGB')
            big, small = _jpeg(im, LONG), _jpeg(im, SMALL)
        except ValidationError:
            raise
        except Exception:
            bad('Không đọc được ảnh này. Dùng ảnh JPG, PNG, WebP, HEIC.')
        upload.seek(0)
        img.original.save(name + suffix, upload, save=False)
        img.image.save(name + '.jpg', ContentFile(big), save=False)
        img.thumb.save(name + '_s.jpg', ContentFile(small), save=False)
    try:
        img.save()
    except Exception:
        _drop(img)
        raise
    return img


def original(img):
    return img.original or img.image


def open_original(img):
    """Mở bản gốc để đọc. Máy chủ không còn thì đọc từ Drive."""
    f = original(img)
    if f.storage.exists(f.name):
        return f.open('rb')
    from .photo_drive import fetch
    return fetch(img)


def original_name(img):
    """Tên file khi tải xuống: tên lúc chụp, không có thì mã ảnh."""
    ext = PurePosixPath(original(img).name).suffix
    return f'{PurePosixPath(img.file_name).stem or f"anh-{img.pk}"}{ext}'


def _drop(img):
    for f in (img.image, img.thumb, img.original):
        if f and f.name.startswith(('customer_images/', 'customer_originals/')) and not CustomerImage.all_objects.filter(image=f.name).exclude(pk=img.pk).exists():      # file của tin nhắn thì để nguyên
            f.storage.delete(f.name)


def purge():
    """Dọn hẳn ảnh đã nằm thùng rác quá hạn. Ảnh đã lên Drive thì photo_drive dọn cả hai nơi; đã ngắt Drive thì chỉ dọn ở đây."""
    from .photo_drive import linked
    old = CustomerImage.all_objects.filter(deleted_at__lt=timezone.now() - timedelta(days=get_setting('photo.trash_days')))
    for img in (old.filter(drive_id='') if linked() else old)[:50]:
        _drop(img)
        img.delete()


# ---- đánh dấu
def _pct(d, *keys):
    out = {}
    for k in keys:
        v = d.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not -5 <= v <= 105:
            bad('Vị trí đánh dấu không hợp lệ.')
        out[k] = round(float(v), 2)
    return out


def clean_marks(raw):
    """Tọa độ là % chiều ngang, chiều dọc của ảnh."""
    if not isinstance(raw, list) or len(raw) > 60:
        bad('Tối đa 60 đánh dấu trên một ảnh.')
    out = []
    for m in raw:
        k = m.get('k') if isinstance(m, dict) else None
        if k in ('khoanh', 'che'):
            out.append({'k': k, **_pct(m, 'x', 'y', 'w', 'h'), 't': str(m.get('t') or '').strip()[:200]})
        elif k == 'ghim':
            out.append({'k': k, **_pct(m, 'x', 'y'), 't': str(m.get('t') or '').strip()[:200]})
        elif k in ('thuoc', 'chuan'):
            row = {'k': k, **_pct(m, 'x', 'y', 'x2', 'y2'), 't': str(m.get('t') or '').strip()[:200]}
            if k == 'chuan':
                mm = m.get('mm')
                if isinstance(mm, bool) or not isinstance(mm, (int, float)) or not 0 < mm <= 2000:
                    bad('Nhập độ dài thật của đoạn chuẩn, tính bằng mm.')
                row['mm'] = round(float(mm), 1)
            out.append(row)
        else:
            bad('Kiểu đánh dấu không hợp lệ.')
    if sum(m['k'] == 'chuan' for m in out) > 1:
        bad('Mỗi ảnh chỉ một đoạn chuẩn.')
    return out


# ---- góc cần chụp
def angles_of(services):
    """Các góc phải chụp của những dịch vụ này, không trùng, theo thứ tự trong bộ."""
    out, base = [], get_setting('photo.default_set')
    for s in services:
        code = s.photo_set or base
        out += [a for a in catalog_data('photo_set', code).get('angles', []) if a not in out] if code and code != '-' else []
    return out


def services_of(appt):
    return list(appt.services.all()) or ([appt.service] if appt.service_id else [])


def need_of(appt, photos=None):
    """[{phase, label, angles: [{code, name, guide, done}], due}] của một buổi. due: tới lúc phải có rồi. Loại lượt không cần chụp thì []."""
    if appt.visit_type not in get_setting('photo.visits') or appt.status == 'cancelled':
        return []
    treat = appt.visit_type in codes_with('visit_type', 'treat')
    angles, photos = angles_of(services_of(appt)), list(appt.photos.all()) if photos is None else photos
    phases = [p for p in get_setting('photo.phases') if p == 'truoc' or treat] or ([] if treat else ['truoc'])
    have = {(('truoc' if p.image_type in BEFORE else p.image_type), p.angle) for p in photos}
    return [{'phase': ph, 'label': 'Trước' if ph == 'truoc' else 'Sau', 'due': ph == 'truoc' or appt.status in ('in_progress', 'done'),
             'angles': [{'code': a, 'name': catalog_name('photo_angle', a), 'guide': catalog_data('photo_angle', a).get('guide', 'khong'), 'done': (ph, a) in have} for a in angles]} for ph in phases] if angles else []


# ---- đồng ý
def consent_of(customer_id):
    return PhotoConsent.objects.filter(customer_id=customer_id, revoked_at__isnull=True).select_related('witness').order_by('-id').first()


def consent_row(c):
    if not c:
        return None
    return {'id': c.pk, 'level': c.level, 'label': c.get_level_display(), 'face': c.face, 'face_label': c.get_face_display(), 'until': c.until, 'signer_name': c.signer_name, 'signature': c.signature,
            'signed_at': c.signed_at, 'witness_name': c.witness.display_name if c.witness_id else '', 'expired': bool(c.until and c.until < timezone.localdate())}


def for_ads(c):
    return bool(c and c.level == 'quang_cao' and not (c.until and c.until < timezone.localdate()))


def pull(customer, user, reason):
    """Khách rút lại hoặc thu hẹp đồng ý: gỡ khỏi Kho tư liệu, báo người đang dùng để gỡ bài."""
    for r in PhotoRequest.objects.select_for_update().filter(customer=customer, status__in=('cho', 'duyet')).select_related('asset', 'created_by'):
        used = r.asset
        r.status, r.closed_by, r.closed_at, r.reason = 'go', user, timezone.now(), reason[:255]
        r.save(update_fields=['status', 'closed_by', 'closed_at', 'reason'])
        people = [r.created_by]
        if used:
            used.is_active = False
            used.save(update_fields=['is_active'])
            for t in used.tasks.all():
                people.append(t.created_by)
                if t.consent:
                    t.consent = False
                    t.save(update_fields=['consent'])
            names = ', '.join(t.title for t in used.tasks.all()[:5])
            body = f'{used.name}. ' + (f'Đang dùng trong: {names}. Gỡ hoặc thay ảnh các bài này.' if names else 'Ảnh chưa dùng trong bài nào.')
            log(user, 'photo.pull', used, summary=f'Gỡ {used.name} khỏi Kho tư liệu', reason=reason)
            transaction.on_commit(lambda b=body, p=people: notify_event('photo_done', 'Khách rút lại đồng ý dùng ảnh', body=b, data={'tab': 'kho'}, people=p))


# ---- cặp ảnh cho Marketing
def needs_mask(img, face):
    guide = catalog_data('photo_angle', img.angle).get('guide', 'mat') if img.angle else 'mat'
    return face == 'che' and guide in FACE_GUIDES and not any(m['k'] == 'che' for m in img.marks)


def _upright(img, light=False):
    """Ảnh gốc, xoay đúng chiều. Ảnh chụp dọc lưu kèm chiều xoay nên phải xoay trước khi vẽ."""
    with img.image.open('rb') if light else open_original(img) as f:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(f.read())))
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
    return im.convert('RGB')


def masked(img, light=False):
    """Bản gốc đúng cỡ, đã in phần che. light: từ bản xem nhanh."""
    im = _upright(img, light)
    d = ImageDraw.Draw(im)
    for m in img.marks:
        if m['k'] == 'che':
            x, y = m['x'] / 100 * im.width, m['y'] / 100 * im.height
            d.rectangle([x, y, x + m['w'] / 100 * im.width, y + m['h'] / 100 * im.height], fill=(15, 23, 42))
    return im


def font(size):
    for p in ('C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/System/Library/Fonts/Supplemental/Arial.ttf'):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def _tall(im, height):
    return im if im.height == height else im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)


def pair_file(before, after, full=False):
    """Tên file ghép trước, sau đã che. Làm một lần, đổi phần che thì ra file khác. full: đúng cỡ ảnh gốc, để đưa sang Marketing; không thì bản nhẹ để xem."""
    key = hashlib.sha256(repr([(p.pk, [m for m in p.marks if m['k'] == 'che']) for p in (before, after)]).encode()).hexdigest()[:32]
    name = f'photo_pairs/{key}{"_goc" if full else ""}.jpg'
    if not default_storage.exists(name):
        a, b = masked(before, not full), masked(after, not full)
        h = max(a.height, b.height) if full else 1400
        a, b = _tall(a, h), _tall(b, h)
        u = h / 1400
        out = Image.new('RGB', (a.width + b.width + round(12 * u), h), 'white')
        out.paste(a, (0, 0))
        out.paste(b, (a.width + round(12 * u), 0))
        d, f = ImageDraw.Draw(out), font(round(44 * u))
        for x, t in ((24 * u, 'Trước'), (a.width + 36 * u, 'Sau')):
            d.rounded_rectangle([x, 24 * u, x + d.textlength(t, font=f) + 36 * u, 92 * u], 14 * u, fill='white')
            d.text((x + 18 * u, 32 * u), t, font=f, fill=(15, 23, 42))
        buf = io.BytesIO()
        out.save(buf, 'JPEG', quality=96 if full else 90, subsampling=0 if full else -1)
        default_storage.save(name, ContentFile(buf.getvalue()))
    return name


def stamped(img, user):
    """Bản tải xuống có dòng chữ ai tải, lúc nào."""
    im = _upright(img)
    size = max(16, im.width // 55)
    text, f = f'{user.display_name}, tải lúc {timezone.localtime():%H:%M %d/%m/%Y}', font(size)
    d = ImageDraw.Draw(im, 'RGBA')
    w = d.textlength(text, font=f)
    d.rectangle([0, im.height - size * 2, w + size * 1.5, im.height], fill=(15, 23, 42, 170))
    d.text((size * .7, im.height - size * 1.6), text, font=f, fill='white')
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=96, subsampling=0)
    out.seek(0)
    return out
