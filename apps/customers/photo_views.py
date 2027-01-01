"""API ảnh khách. Ai xem được khách thì xem được ảnh của khách đó; Marketing chỉ thấy cặp ảnh đã che, khách đã cho dùng, không kèm tên."""
import base64
import secrets
from datetime import date as date_cls, timedelta

from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.scoping import accessible_clinic_ids, get_active_clinic
from apps.appointments.models import Appointment
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.services import catalog_items, catalog_name, check_catalog_code, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can
from apps.services.models import Service

from . import photos as P
from .access import get_viewable_customer
from .models import CustomerImage, PhotoConsent, PhotoLink, PhotoRequest

REL = ('uploaded_by', 'appointment', 'deleted_by')


def _need(user, code='customers.photos', msg='Bạn không có quyền thêm, sửa ảnh khách.'):
    if not can(user, code):
        raise PermissionDenied(msg)


def _customer(user, pk):
    c = get_viewable_customer(user, pk) if str(pk or '').isdigit() else None
    if not c:
        raise NotFound('Không tìm thấy khách này, hoặc khách ngoài phạm vi của bạn.')
    return c


def _appt(user, pk, customer=None):
    from apps.appointments.views import _appointment_read_queryset
    if pk in (None, '', 0):
        return None
    a = _appointment_read_queryset(user).filter(pk=pk).select_related('customer').first() if str(pk).isdigit() else None
    if not a or (customer and a.customer_id != customer.pk):
        raise NotFound('Không tìm thấy buổi khám này của khách.')
    return a


def _clinics(user):
    """Cơ sở của hàng chờ ảnh chưa gắn khách: cơ sở đang xem, không thì mọi cơ sở được gán."""
    ids, active = accessible_clinic_ids(user), get_active_clinic()
    if active and (ids is None or active in ids):
        return Q(clinic_id=active) | Q(clinic__isnull=True, uploaded_by=user)
    return Q() if ids is None else Q(clinic_id__in=ids) | Q(clinic__isnull=True, uploaded_by=user)


def _photo(user, pk, trash=False):
    img = (CustomerImage.all_objects if trash else CustomerImage.objects).select_related(*REL).filter(pk=pk).first()
    ok = img and (get_viewable_customer(user, img.customer_id) if img.customer_id else can(user, 'customers.photos') and CustomerImage.all_objects.filter(_clinics(user), pk=pk).exists())
    if not ok:
        raise NotFound('Không tìm thấy ảnh này.')
    return img


def _abs(request, f):
    return request.build_absolute_uri(f.url) if f else ''


def row(img, request):
    a = img.appointment
    return {'id': img.pk, 'customer': img.customer_id, 'url': _abs(request, img.image), 'thumb': _abs(request, img.thumb or img.image), 'media': img.media, 'type': img.image_type, 'type_label': P.TYPES.get(img.image_type, img.image_type),
            'angle': img.angle, 'angle_name': catalog_name('photo_angle', img.angle) if img.angle else '', 'zone': img.zone, 'marks': img.marks, 'notes': img.notes, 'source': img.source, 'file_name': img.file_name,
            'taken_at': img.taken_at or img.uploaded_at, 'uploaded_at': img.uploaded_at, 'by': img.uploaded_by.display_name if img.uploaded_by_id else '',
            'appointment': a.pk if a else None, 'appt_code': a.code if a else '', 'appt_at': a.scheduled_at if a else None,
            'deleted_at': img.deleted_at, 'deleted_by': img.deleted_by.display_name if img.deleted_by_id else '', 'delete_reason': img.delete_reason}


def _visits(customer):
    """Các buổi để gắn ảnh, kèm số thứ tự buổi điều trị."""
    out, n = [], 0
    from apps.cauhinh.services import codes_with
    treat = codes_with('visit_type', 'treat')
    for a in customer.appointments.exclude(status='cancelled').prefetch_related('services').select_related('service').order_by('scheduled_at'):
        n += a.visit_type in treat
        out.append({'id': a.pk, 'code': a.code, 'at': a.scheduled_at, 'names': ', '.join(s.name for s in P.services_of(a)) or catalog_name('visit_type', a.visit_type), 'no': n if a.visit_type in treat else None})
    return out[::-1]


# ---- ảnh của một khách
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def photos_view(request):
    """GET ?customer=&trash=1 · POST FormData {file, customer?, appointment?, image_type, angle, zone, notes, source}. Không có customer: vào Ảnh chưa gắn khách."""
    user = request.user
    if request.method == 'POST':
        _need(user)
        d = request.data
        customer = _customer(user, d.get('customer')) if d.get('customer') else None
        appt = _appt(user, d.get('appointment'), customer) if customer else None
        img = P.add_photo(request.FILES.get('file'), user, customer, appt, d.get('image_type') or 'tinh_trang', d.get('angle'), d.get('zone'), d.get('notes'),
                          d.get('source') if d.get('source') in ('tai', 'may') else 'tai', get_active_clinic() or user.home_clinic_id)
        return Response(row(img, request), status=201)
    customer = _customer(user, request.query_params.get('customer'))
    if request.query_params.get('trash'):
        _need(user, 'photos.delete', 'Bạn không xem được thùng rác.')
        P.purge()
        return Response([row(x, request) for x in CustomerImage.all_objects.filter(customer=customer, deleted_at__isnull=False).select_related(*REL).order_by('-deleted_at')])
    appt = _appt(user, request.query_params.get('appointment'), customer)
    return Response({
        'results': [row(x, request) for x in CustomerImage.objects.filter(customer=customer).select_related(*REL).order_by('-id')],
        'consent': P.consent_row(P.consent_of(customer.pk)), 'visits': _visits(customer), 'need': P.need_of(appt) if appt else [],
        'trash': CustomerImage.all_objects.filter(customer=customer, deleted_at__isnull=False).count() if can(user, 'photos.delete') else 0,
        'can_edit': can(user, 'customers.photos'), 'can_delete': can(user, 'photos.delete')})


FIELDS = ('image_type', 'angle', 'zone', 'notes', 'appointment_id')


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def photo_view(request, pk):
    """PATCH {image_type, angle, zone, notes, appointment, marks}: chỉ đụng ô có gửi lên."""
    _need(request.user)
    img, d = _photo(request.user, pk), request.data
    before = snapshot(img, FIELDS)
    if 'image_type' in d:
        img.image_type = P.clean_type(d['image_type'])
    if 'angle' in d:
        img.angle = P.clean_angle(d['angle'])
    if 'zone' in d:
        img.zone = str(d['zone'] or '').strip()[:80]
    if 'notes' in d:
        img.notes = str(d['notes'] or '').strip()[:1000]
    if 'appointment' in d:
        if not img.customer_id:
            P.bad('Gắn ảnh vào khách trước rồi mới chọn buổi.')
        img.appointment = _appt(request.user, d['appointment'], img.customer)
    if 'marks' in d:
        if img.media != 'anh':
            P.bad('Chỉ đánh dấu được trên ảnh.')
        img.marks = P.clean_marks(d['marks'])
    img.save()
    changes = diff(before, snapshot(img, FIELDS))
    if changes or 'marks' in d:
        log(request.user, 'photo.edit', img, summary=f'Sửa ảnh khách {img.customer.full_name if img.customer_id else "chưa gắn"}' + (', đánh dấu' if 'marks' in d else ''), changes=changes)
    return Response(row(img, request))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def bulk_view(request):
    """{ids, action}: delete {reason} · restore · zone {zone} · assign {customer, appointment} (ảnh chưa gắn) · move {customer, reason} (nhầm khách)."""
    user, d = request.user, request.data
    ids, action = d.get('ids'), d.get('action')
    if not isinstance(ids, list) or not 0 < len(ids) <= 200 or any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
        P.bad('Chọn ảnh trước.')
    _need(user, *(('photos.delete', 'Chỉ người có quyền Xoá, khôi phục ảnh khách mới làm được việc này.') if action in ('delete', 'restore') else ()))
    list(CustomerImage.all_objects.select_for_update().filter(pk__in=ids))
    imgs, reason, now = [_photo(user, i, trash=action == 'restore') for i in dict.fromkeys(ids)], str(d.get('reason') or '').strip()[:255], timezone.now()
    who = lambda x: x.customer.full_name if x.customer_id else 'chưa gắn khách'
    if action in ('delete', 'move') and not reason:
        P.bad('Vui lòng ghi lý do.')
    if action == 'delete':
        for x in imgs:
            if PhotoRequest.objects.filter(Q(before=x) | Q(after=x), status='duyet').exists():
                P.bad('Ảnh này đang dùng trong Kho tư liệu của Marketing. Ngừng dùng ở đó trước rồi mới xoá.')
            x.deleted_at, x.deleted_by, x.delete_reason = now, user, reason
            x.save(update_fields=['deleted_at', 'deleted_by', 'delete_reason'])
            log(user, 'photo.delete', x, summary=f'Xoá ảnh khách {who(x)}', reason=reason)
        PhotoRequest.objects.filter(Q(before__in=imgs) | Q(after__in=imgs), status='cho').update(status='tu_choi', closed_by=user, closed_at=now, reason='Ảnh đã bị xoá')
    elif action == 'restore':
        for x in imgs:
            x.deleted_at, x.deleted_by, x.delete_reason = None, None, ''
            x.save(update_fields=['deleted_at', 'deleted_by', 'delete_reason'])
            log(user, 'photo.restore', x, summary=f'Khôi phục ảnh khách {who(x)}')
    elif action == 'zone':
        for x in imgs:
            x.zone = str(d.get('zone') or '').strip()[:80]
            x.save(update_fields=['zone'])
    elif action in ('assign', 'move'):
        customer = _customer(user, d.get('customer'))
        appt = _appt(user, d.get('appointment'), customer)
        for x in imgs:
            if (action == 'assign') == bool(x.customer_id):
                P.bad('Ảnh này đã gắn khách rồi.' if x.customer_id else 'Ảnh này chưa gắn khách nào.')
            if action == 'move' and x.customer_id == customer.pk:
                P.bad('Ảnh đang ở đúng khách này rồi.')
            if PhotoRequest.objects.filter(Q(before=x) | Q(after=x), status__in=('cho', 'duyet')).exists():
                P.bad('Ảnh này Marketing đang xin hoặc đang dùng nên không chuyển khách được.')
            old = who(x)
            x.customer, x.appointment = customer, appt
            x.clinic_id = appt.clinic_id if appt else x.clinic_id
            if d.get('image_type'):
                x.image_type = P.clean_type(d['image_type'])
            x.save()
            log(user, f'photo.{action}', x, summary=f'Gắn ảnh cho khách {customer.full_name}' if action == 'assign' else f'Chuyển ảnh từ khách {old} sang {customer.full_name}', reason=reason)
    else:
        P.bad('Không có thao tác này.')
    return Response({'ok': len(imgs)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def download_view(request, pk):
    _need(request.user, msg='Bạn không có quyền tải ảnh khách xuống.')
    img = _photo(request.user, pk)
    log(request.user, 'photo.download', img, summary=f'Tải xuống ảnh khách {img.customer.full_name if img.customer_id else "chưa gắn"}')
    if img.media == 'anh' and get_setting('photo.stamp'):
        return FileResponse(P.stamped(img, request.user), as_attachment=True, filename=f'anh-{img.pk}.jpg')
    return FileResponse(img.image.open('rb'), as_attachment=True, filename=f'{img.media}-{img.pk}.{img.image.name.rsplit(".", 1)[-1]}')


# ---- ảnh hôm nay
def _due(need):
    return sum(not a['done'] for n in need if n['due'] for a in n['angles'])


def _day(request):
    try:
        return date_cls.fromisoformat(request.query_params.get('date') or '')
    except ValueError:
        return timezone.localdate()


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def today_view(request):
    """Các buổi trong ngày cần ảnh: đã có góc nào, còn thiếu góc nào, khách ký đồng ý chưa."""
    from apps.appointments.views import _appointment_queryset
    user = request.user
    _need(user, msg='Bạn không xem được mục này.')
    P.purge()
    qs = (_appointment_queryset(user).filter(scheduled_at__date=_day(request), visit_type__in=get_setting('photo.visits')).exclude(status='cancelled')
          .select_related('customer', 'service', 'doctor', 'bs_dieu_tri', 'ktv').prefetch_related('services', 'photos').order_by('scheduled_at'))
    out = []
    for a in qs:
        need = P.need_of(a)
        if not need:
            continue
        c = P.consent_of(a.customer_id)
        out.append({'id': a.pk, 'at': a.scheduled_at, 'status': a.status, 'customer': a.customer_id, 'customer_name': a.customer.full_name, 'services': ', '.join(s.name for s in P.services_of(a)),
                    'people': ', '.join(dict.fromkeys(u.display_name for u in (a.bs_dieu_tri or a.doctor, a.ktv) if u)), 'need': need, 'missing': _due(need), 'consent': c.get_level_display() if c else ''})
    waiting = CustomerImage.objects.filter(_clinics(user), customer__isnull=True).count()
    return Response({'results': out, 'waiting': waiting, 'mask': len(_unmasked(user))})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def waiting_view(request):
    """Ảnh chưa gắn khách, ảnh cần che mắt, và các buổi có thể gắn quanh ngày chụp."""
    from apps.appointments.views import _appointment_queryset
    user = request.user
    _need(user, msg='Bạn không xem được mục này.')
    imgs = list(CustomerImage.objects.filter(_clinics(user), customer__isnull=True).select_related(*REL).order_by('taken_at', 'id')[:300])
    days = {timezone.localtime(x.taken_at or x.uploaded_at).date() for x in imgs} | {timezone.localdate()}
    appts = _appointment_queryset(user).filter(scheduled_at__date__in=sorted(days)[-14:]).exclude(status='cancelled').select_related('customer', 'service').prefetch_related('services').order_by('scheduled_at')
    return Response({'results': [row(x, request) for x in imgs], 'mask': [row(x, request) | {'customer_name': x.customer.full_name} for x in _unmasked(user)],
                     'visits': [{'id': a.pk, 'at': a.arrived_at or a.scheduled_at, 'scheduled_at': a.scheduled_at, 'customer': a.customer_id, 'customer_name': a.customer.full_name, 'services': ', '.join(s.name for s in P.services_of(a))} for a in appts]})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def need_view(request, pk):
    a = _appt(request.user, pk)
    if not a:
        raise NotFound('Không tìm thấy buổi khám.')
    need = P.need_of(a)
    return Response({'need': need, 'missing': _due(need), 'consent': P.consent_row(P.consent_of(a.customer_id))})


# ---- bộ góc theo dịch vụ
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def sets_view(request):
    """Dịch vụ đang dùng bộ góc nào. POST {ids, set}: '' = bộ mặc định, '-' = không cần chụp."""
    _need(request.user, 'settings.update', 'Bạn không sửa được Cài đặt.')
    if request.method == 'POST':
        ids, code = request.data.get('ids'), request.data.get('set') or ''
        if not isinstance(ids, list) or not ids or any(not isinstance(i, int) for i in ids):
            P.bad('Chọn dịch vụ trước.')
        if code not in ('', '-'):
            check_catalog_code('photo_set', code)
        with transaction.atomic():
            for s in Service.objects.select_for_update().filter(pk__in=ids).exclude(photo_set=code):
                old, s.photo_set = s.photo_set, code
                s.save(update_fields=['photo_set'])
                log(request.user, 'photo.set', s, summary=f'Đổi bộ góc chụp của {s.name}', changes={'photo_set': [old, code]})
    return Response([{'id': s.pk, 'name': s.name, 'set': s.photo_set} for s in Service.objects.filter(is_active=True).order_by('name')])


# ---- chụp bằng điện thoại
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def link_create(request):
    _need(request.user)
    a = _appt(request.user, request.data.get('appointment'))
    if not a:
        P.bad('Chọn buổi khám.')
    if not get_viewable_customer(request.user, a.customer_id):
        raise NotFound('Khách ngoài phạm vi của bạn.')
    PhotoLink.objects.filter(expires_at__lt=timezone.now() - timedelta(days=1)).delete()
    x = PhotoLink.objects.create(token=secrets.token_urlsafe(24), appointment=a, created_by=request.user, expires_at=timezone.now() + timedelta(minutes=get_setting('photo.link_minutes')))
    return Response({'token': x.token, 'expires_at': x.expires_at}, status=201)


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def link_public(request, token):
    """Trang chụp trên điện thoại. GET: khách, góc cần chụp, ảnh lần trước để canh. POST FormData {file, image_type, angle}."""
    x = PhotoLink.objects.filter(token=token).select_related('appointment__customer', 'created_by').first()
    if not x or not x.created_by.is_active:
        raise NotFound('Mã này không đúng.')
    if x.expires_at + timedelta(minutes=10 if request.method == 'POST' else 0) < timezone.now():       # ảnh chụp trước lúc hết hạn vẫn gửi nốt được
        return Response({'detail': 'Mã đã hết hạn. Lấy mã mới trên máy tính.'}, status=410)
    a = x.appointment
    if request.method == 'POST':
        kind = request.data.get('image_type')
        img = P.add_photo(request.FILES.get('file'), x.created_by, a.customer, a, kind if kind in ('truoc', 'trong', 'sau') else 'truoc', request.data.get('angle'), source='chup')
        return Response({'id': img.pk, 'need': P.need_of(a)}, status=201)
    old = {}
    for p in CustomerImage.objects.filter(customer=a.customer, media='anh', taken_at__lt=a.scheduled_at - timedelta(hours=12)).exclude(angle='').order_by('taken_at'):
        old[p.angle] = _abs(request, p.image)
    need = P.need_of(a)
    return Response({'customer_name': a.customer.full_name, 'services': ', '.join(s.name for s in P.services_of(a)), 'at': a.scheduled_at, 'status': a.status, 'need': need, 'ghosts': old, 'expires_at': x.expires_at,
                     'angles': [{'code': i.code, 'name': i.name, 'guide': i.data.get('guide', 'khong')} for i in catalog_items('photo_angle') if i.is_active],
                     'consent': bool(P.consent_of(a.customer_id)) or not get_setting('photo.remind_consent')})


# ---- khách đồng ý
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def consent_view(request, pk):
    """POST {level, face, until, signature, signer_name}. Ký lại thì lần mới thay lần cũ."""
    user, customer = request.user, _customer(request.user, pk)
    if request.method == 'POST':
        _need(user, msg='Bạn không lập được phiếu đồng ý.')
        d, sign = request.data, str(request.data.get('signature') or '')
        level, face = d.get('level'), d.get('face') or 'che'
        if level not in dict(PhotoConsent.LEVELS) or face not in dict(PhotoConsent.FACES):
            P.bad('Chọn khách đồng ý tới mức nào.')
        try:
            raw = base64.b64decode(sign.split(',', 1)[1], validate=True) if sign.startswith('data:image/png;base64,') else b''
        except (ValueError, IndexError):
            raw = b''
        if not raw.startswith(b'\x89PNG') or len(raw) > 400_000:
            P.bad('Khách chưa ký.')
        name = str(d.get('signer_name') or '').strip()[:200]
        if not name:
            P.bad('Ghi tên người ký.')
        try:
            until = date_cls.fromisoformat(d['until']) if d.get('until') and level == 'quang_cao' else None
        except ValueError:
            P.bad('Ngày hết hạn không hợp lệ.')
        if until and until <= timezone.localdate():
            P.bad('Ngày hết hạn phải sau hôm nay.')
        c = PhotoConsent.objects.create(customer=customer, level=level, face=face, until=until, signature=sign, signer_name=name, witness=user)
        log(user, 'photo.consent', customer, summary=f'{name} ký đồng ý dùng ảnh: {c.get_level_display()}' + (f', {c.get_face_display().lower()}' if level == 'quang_cao' else ''))
        if level != 'quang_cao':
            P.pull(customer, user, 'Khách ký lại, không cho dùng quảng cáo nữa')
        else:
            for r in PhotoRequest.objects.filter(customer=customer, status='duyet', asset__isnull=False).select_related('before', 'after', 'asset'):
                if P.needs_mask(r.before, face) or P.needs_mask(r.after, face):
                    P.pull(customer, user, 'Khách ký lại, bắt buộc che mắt')
                    break
                r.asset.consent_until, r.asset.consent_open = until, not until
                r.asset.save(update_fields=['consent_until', 'consent_open'])
    return Response({'current': P.consent_row(P.consent_of(customer.pk)), 'months': get_setting('photo.consent_months'),
                     'history': [{**P.consent_row(c), 'signature': '', 'revoked_at': c.revoked_at, 'revoke_reason': c.revoke_reason} for c in PhotoConsent.objects.filter(customer=customer).select_related('witness')]},
                    status=201 if request.method == 'POST' else 200)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def consent_revoke(request, pk):
    """Khách rút lại {reason}. Mọi lần ký trước đó đều hết hiệu lực."""
    user, customer = request.user, _customer(request.user, pk)
    _need(user, msg='Bạn không sửa được phiếu đồng ý.')
    reason = str(request.data.get('reason') or '').strip()[:255] or 'Khách yêu cầu'
    n = PhotoConsent.objects.filter(customer=customer, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=user, revoke_reason=reason)
    if not n:
        P.bad('Khách chưa ký phiếu nào còn hiệu lực.')
    log(user, 'photo.revoke', customer, summary='Khách rút lại đồng ý dùng ảnh', reason=reason)
    P.pull(customer, user, reason)
    return Response({'ok': True})


# ---- Marketing
def _pairs(customers=None):
    """Mỗi khách, dịch vụ, góc một cặp: ảnh trước sớm nhất và ảnh sau mới nhất. [(consent, before, after, dịch vụ)]"""
    last = {}
    for c in PhotoConsent.objects.filter(revoked_at__isnull=True).order_by('id'):
        last[c.customer_id] = c
    ok = {k: c for k, c in last.items() if P.for_ads(c) and (customers is None or k in customers)}
    groups = {}
    for x in (CustomerImage.objects.filter(customer_id__in=ok, customer__is_deleted=False, media='anh', image_type__in=(*P.BEFORE, 'sau')).exclude(angle='')
              .select_related('customer', 'appointment__service').prefetch_related('appointment__services').order_by('taken_at', 'id')):
        s = P.services_of(x.appointment) if x.appointment_id else []
        groups.setdefault((x.customer_id, s[0].pk if s else None, x.angle), []).append((x, s[0] if s else None))
    out = []
    for (cid, _, _), l in groups.items():
        a, b = next((x for x in l if x[0].image_type in P.BEFORE), None), next((x for x in reversed(l) if x[0].image_type == 'sau'), None)
        if a and b and a[0].taken_at <= b[0].taken_at:
            out.append((ok[cid], a[0], b[0], b[1]))
    return out


def _unmasked(user):
    """Ảnh phải che mắt mới đưa sang Marketing được, trong các khách người này xem được."""
    from .views import _customer_queryset
    out = {}
    pairs = _pairs()
    seen = set(_customer_queryset(user).filter(pk__in={c.customer_id for c, *_ in pairs}).values_list('pk', flat=True)) if pairs else set()
    for c, a, b, _ in pairs:
        if c.customer_id in seen:
            out.update({x.pk: x for x in (a, b) if P.needs_mask(x, c.face)})
    return list(out.values())


def _request_row(r, request, user):
    asset = r.asset
    return {'id': r.pk, 'status': r.status, 'status_label': r.get_status_display(), 'note': r.note, 'by': r.created_by.display_name if r.created_by_id else '', 'at': r.created_at, 'reason': r.reason,
            'closed_by': r.closed_by.display_name if r.closed_by_id else '', 'asset': asset.pk if asset else None, 'can_approve': r.status == 'cho' and can(user, 'photos.approve')}


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def library_view(request):
    """GET: cặp ảnh khách đã cho dùng quảng cáo. POST {before, after, note}: xin dùng. Không trả tên, số điện thoại khách."""
    from django.core.files.storage import default_storage
    user = request.user
    if not (can(user, 'photos.library') or can(user, 'photos.approve')):
        raise PermissionDenied('Bạn không xem được ảnh khách cho dùng quảng cáo.')
    pairs = _pairs()
    if request.method == 'POST':
        _need(user, 'photos.library', 'Bạn không xin dùng ảnh khách được.')
        hit = next((p for p in pairs if (p[1].pk, p[2].pk) == (request.data.get('before'), request.data.get('after'))), None)
        if not hit:
            raise NotFound('Cặp ảnh này không còn dùng được. Tải lại màn.')
        c, a, b, service = hit
        if P.needs_mask(a, c.face) or P.needs_mask(b, c.face):
            P.bad('Khách chỉ cho dùng khi che mắt, mà ảnh chưa che. Nhờ người chụp che mắt trong hồ sơ khách.')
        with transaction.atomic():
            if PhotoRequest.objects.select_for_update().filter(before=a, after=b, status__in=('cho', 'duyet')).exists():
                P.bad('Cặp ảnh này đã có người xin rồi.')
            r = PhotoRequest.objects.create(customer_id=c.customer_id, before=a, after=b, note=str(request.data.get('note') or '').strip()[:255], created_by=user)
            log(user, 'photo.ask', r, summary=f'Xin dùng ảnh khách {_code(c.customer_id)}', reason=r.note)
            if get_setting('photo.need_approve') and not can(user, 'photos.approve'):
                transaction.on_commit(lambda: notify_event('photo_ask', 'Marketing xin dùng ảnh khách', data={'tab': 'anhkhach'}, body=f'{user.display_name}: {service.name if service else "ảnh khách"} {_code(c.customer_id)}. {r.note}'))
            else:
                _publish(r, c, service, user)
        return Response({'ok': True, 'status': r.status}, status=201)
    reqs = {}
    for r in PhotoRequest.objects.select_related('created_by', 'closed_by', 'asset').order_by('id'):
        reqs[r.before_id, r.after_id] = r
    out = []
    for c, a, b, service in pairs:
        hide, r = P.needs_mask(a, c.face) or P.needs_mask(b, c.face), reqs.get((a.pk, b.pk))
        try:
            url = '' if hide else request.build_absolute_uri(default_storage.url(P.pair_file(a, b)))
        except FileNotFoundError:
            continue
        out.append({'id': f'{a.pk}-{b.pk}', 'before': a.pk, 'after': b.pk, 'code': _code(c.customer_id), 'service': service.name if service else '', 'angle': catalog_name('photo_angle', a.angle), 'face': c.face, 'until': c.until,
                    'days': (timezone.localtime(b.taken_at).date() - timezone.localtime(a.taken_at).date()).days, 'image': url, 'unmasked': hide, 'request': _request_row(r, request, user) if r else None})
    pulled = PhotoRequest.objects.filter(status='go', closed_at__gte=timezone.now() - timedelta(days=30)).select_related('created_by', 'closed_by', 'asset')
    return Response({'results': out, 'pulled': [{**_request_row(r, request, user), 'code': _code(r.customer_id), 'name': r.asset.name if r.asset else ''} for r in pulled], 'can_approve': can(user, 'photos.approve')})


def _code(customer_id):
    return f'KH-{customer_id:06d}'


def _publish(r, consent, service, user):
    """Đưa bản sao đã che vào Kho tư liệu."""
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage
    from apps.marketing.models import Asset, AssetVersion
    kind = next((i.code for i in catalog_items('mkt_asset') if i.is_active and i.data.get('customer') and not i.data.get('text')), None) or next((i.code for i in catalog_items('mkt_asset') if not i.data.get('text')), 'anh')
    name = f'{service.name if service else "Ảnh khách"}, trước và sau, {catalog_name("photo_angle", r.before.angle).lower()}, {_code(r.customer_id)}'[:150]
    a = Asset.objects.create(kind=kind, name=name, service=service, has_customer=True, consent_until=consent.until, consent_open=not consent.until, created_by=r.created_by)
    with default_storage.open(P.pair_file(r.before, r.after), 'rb') as f:
        v = AssetVersion(asset=a, no=1, created_by=r.created_by, file_name=f'{_code(r.customer_id)}.jpg')
        v.file.save(f'{_code(r.customer_id)}.jpg', ContentFile(f.read()), save=False)
        v.save()
    r.status, r.closed_by, r.closed_at, r.asset = 'duyet', user, timezone.now(), a
    r.save(update_fields=['status', 'closed_by', 'closed_at', 'asset'])
    log(user, 'photo.publish', r, summary=f'Cho Marketing dùng ảnh khách {_code(r.customer_id)}')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def request_action(request, pk, action):
    """approve · reject {reason}"""
    user = request.user
    _need(user, 'photos.approve', 'Bạn không duyệt được ảnh khách.')
    r = PhotoRequest.objects.select_for_update().filter(pk=pk, status='cho').select_related('before', 'after', 'created_by').first()
    if not r:
        raise NotFound('Yêu cầu này đã xử lý rồi.')
    if action == 'approve':
        hit = next((p for p in _pairs({r.customer_id}) if (p[1].pk, p[2].pk) == (r.before_id, r.after_id)), None)
        c = P.consent_of(r.customer_id)
        if not P.for_ads(c):
            P.bad('Khách không còn cho dùng ảnh này để quảng cáo.')
        if P.needs_mask(r.before, c.face) or P.needs_mask(r.after, c.face):
            P.bad('Ảnh phải che mắt mà chưa che.')
        s = P.services_of(r.after.appointment) if r.after.appointment_id else []
        _publish(r, c, hit[3] if hit else s[0] if s else None, user)
    elif action == 'reject':
        reason = str(request.data.get('reason') or '').strip()[:255]
        if not reason:
            P.bad('Vui lòng ghi lý do.')
        r.status, r.closed_by, r.closed_at, r.reason = 'tu_choi', user, timezone.now(), reason
        r.save(update_fields=['status', 'closed_by', 'closed_at', 'reason'])
        log(user, 'photo.reject', r, summary=f'Không duyệt ảnh khách {_code(r.customer_id)}', reason=reason)
    else:
        raise NotFound('Không có thao tác này.')
    transaction.on_commit(lambda: notify_event('photo_done', 'Ảnh khách đã duyệt, có trong Kho tư liệu' if action == 'approve' else 'Ảnh khách không được duyệt', body=r.reason or _code(r.customer_id), data={'tab': 'kho' if action == 'approve' else 'anhkhach'}, people=[r.created_by] if r.created_by_id != user.pk else []))
    return Response({'ok': True, 'status': r.status})
