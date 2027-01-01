"""API Trực page: danh sách, một hội thoại, các thao tác, tạo khách giao Tele, báo cáo. Không trả tiền của khách ở bất kỳ đâu."""
from collections import defaultdict
from datetime import timedelta
from statistics import median

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import DateTimeField

from apps.accounts.models import Clinic, User
from apps.appointments.models import Appointment
from apps.attendance.models import WorkShift
from apps.audit.services import log
from apps.cauhinh.period import bounds, in_period
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.customers import care
from apps.customers.models import Customer, CustomerImage, CustomerNote, CustomerTouch
from apps.marketing import results as R
from apps.marketing.assets import clean_url
from apps.marketing.flow import fail
from apps.marketing.lead_views import set_program
from apps.marketing.models import Program
from apps.marketing.quality import origin_of, origins, parse_origin
from apps.marketing.seed_chats import _images as check_images
from apps.marketing.seed_chats import clean_phone
from apps.quyen.services import can, scope
from apps.quyen.views import needs
from apps.services.models import Service

from . import core
from .models import Conversation, Message

C, M = Conversation, Message
CARE = {'on': 'Ổn', 'chua': 'Chưa liên lạc được', 'van_de': 'Có vấn đề'}


def _name(u):
    return u.display_name if u else ''


def _int(raw):
    return raw if isinstance(raw, int) and not isinstance(raw, bool) else int(raw) if str(raw or '').isdigit() else None


# ---- dữ liệu chung cho các form ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('inbox.read')])
def base_view(request):
    user, tele = request.user, can(request.user, 'assign.tele')
    return Response({
        'pages': core.pages(), 'people': [{'id': u.pk, 'name': u.display_name} for u in core.staff()],
        'teles': [{'id': u.pk, 'name': u.display_name} for u in User.objects.filter(role='TELE', is_active=True, is_slot=False).order_by('first_name')] if tele else [],
        'choices': {'need': get_setting('mkt.lead_need_program'), 'first': get_setting('mkt.lead_first'), 'origins': origins(), 'items': [{k: v for k, v in x.items() if k != 'runners'} for x in R.choices()]},
        'services': [{'id': s.pk, 'name': s.name} for s in Service.objects.filter(is_active=True).order_by('name')],
        'clinics': [{'id': x.pk, 'name': x.name} for x in Clinic.objects.filter(is_active=True, status='open').order_by('-is_main', 'name')], 'home': user.home_clinic_id,
        'count': core.attention(user), 'work': can(user, 'inbox.work'), 'manage': can(user, 'inbox.manage'), 'all': scope(user, 'inbox.read') in ('all', 'team'),
        'book': can(user, 'inbox.work') and can(user, 'appointments.create'), 'me': user.pk,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def count_view(request):
    if can(request.user, 'inbox.read'):
        core.warn_late()
    return Response({'count': core.attention(request.user)})


# ---- hội thoại ----
def _qs():
    ahead = Appointment.objects.filter(customer=OuterRef('customer'), scheduled_at__gte=timezone.now()).exclude(status='cancelled')
    missed = Appointment.objects.filter(customer=OuterRef('customer'), scheduled_at__date__lt=timezone.localdate(), status='pending')
    return C.objects.select_related('user', 'customer', 'program', 'mkt_ad__program', 'mkt_post').annotate(ahead=Exists(ahead), missed=Exists(missed))


def row(c, user):
    o = origin_of(c)
    win = core.WINDOW.get(core.page_source(c.page))
    hours = (timezone.now() - c.last_in_at).total_seconds() / 3600 if c.last_in_at else None
    return {
        'id': c.pk, 'name': c.name, 'page': c.page, 'page_name': catalog_name('inbox_page', c.page), 'link': c.link, 'manual': not c.external_id, 'status': c.status, 'step': core.step(c),
        'user': c.user_id, 'user_name': _name(c.user), 'reason': catalog_name('inbox_drop', c.reason) if c.reason else '', 'remind_at': c.remind_at, 'due': core.due(c), 'tags': c.tags, 'note': c.note,
        'program': c.program_id, 'program_name': c.program.name if c.program else '', 'origin': o['key'], 'origin_name': o['name'], 'phone': c.phone, 'has_photo': bool(c.photo_at),
        'customer': c.customer_id, 'customer_name': c.customer.full_name if c.customer else '', 'wait': core.waiting(c), 'unread': c.unread, 'last_at': c.last_at, 'last_text': c.last_text, 'last_side': c.last_side,
        'ahead': c.ahead, 'missed': c.missed and not c.ahead, 'created_at': c.created_at, 'is_lead': bool(c.lead_at),
        # số giờ còn được nhắn theo luật của nền tảng: máy, nhân viên. Trống: không giới hạn hoặc khách chưa nhắn tin nào
        'left': [round(h - hours, 1) for h in win] if win and hours is not None else None,
        'can_edit': can(user, 'inbox.work'), 'can_delete': can(user, 'inbox.manage') or (not c.external_id and c.created_by_id == user.pk and not c.customer_id),
    }


def _search(qs, q):
    q = ' '.join((q or '').split())
    if not q:
        return qs
    digits = ''.join(x for x in q if x.isdigit())
    cond = Q(name__icontains=q) | Q(customer__full_name__icontains=q) | Q(note__icontains=q) | Exists(M.objects.filter(conversation=OuterRef('pk'), text__icontains=q))
    return qs.filter(cond | Q(phone__contains=digits) | Q(customer__phone__contains=digits) if len(digits) >= 3 else cond)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('inbox.read')])
def list_view(request):
    """GET ?from=&to=&q= theo ngày có tin gần nhất, việc chưa xong luôn trả về · POST {name, page, text, ...}: ghi tay khách đang nhắn"""
    user = request.user
    if request.method == 'POST':
        if not can(user, 'inbox.work'):
            raise PermissionDenied('Bạn không thêm được hội thoại.')
        with transaction.atomic():
            now = timezone.now()
            c = C(created_by=user, created_at=now, last_at=now)
            _fill(c, request.data, user)
            text = str(request.data.get('text') or '').strip()[:5000]
            if not text:
                fail('Ghi khách hỏi gì.')
            if user.role in core.AGENTS and get_setting('inbox.auto_take'):
                c.user = user
            c.save()
            core.add_message(c, M.IN, text, at=now)
            log(user, 'inbox.add', c, summary=f'Thêm khách nhắn {c.name}, {catalog_name("inbox_page", c.page)}')
        return Response(detail(c.pk, request), status=201)
    core.warn_late()
    rows = [row(c, user) for c in _search(in_period(core.visible(user, _qs()), request.query_params, 'last_at__date', keep=~Q(status=C.DONE)), request.query_params.get('q'))[:600]]
    return Response({'results': rows, 'more': len(rows) == 600, 'count': core.attention(user)})


def _fill(c, d, user):
    new = c.pk is None
    if new or 'name' in d:
        c.name = ' '.join(str(d.get('name') or '').split())[:150]
        if not c.name:
            fail('Nhập tên khách.')
    if (new or 'page' in d) and d.get('page') != c.page:
        if not new and c.external_id:
            fail('Hội thoại lấy qua kết nối thì không đổi trang được.')
        if not any(p['code'] == d.get('page') and p['is_active'] for p in core.pages()):
            fail('Chọn trang khách nhắn vào.')
        c.page = d['page']
    if 'link' in d:
        c.link = clean_url(d.get('link'), 'Link hội thoại')
    if 'note' in d:
        c.note = str(d.get('note') or '').strip()[:2000]
    if 'tags' in d:
        known = [i.code for i in catalog_items('inbox_tag') if i.is_active or i.code in c.tags]
        if not isinstance(d['tags'], list):
            fail('Nhãn không hợp lệ.')
        c.tags = [k for k in known if k in d['tags']]
    if 'program' in d or 'origin' in d:
        if c.customer_id:
            fail('Đã có hồ sơ khách, đổi chương trình ở hồ sơ.')
        program = Program.objects.filter(pk=_int(d.get('program')), is_active=True).first() if d.get('program') else None
        try:
            o = parse_origin(d.get('origin') or '')
        except ValueError as e:
            fail(str(e))
        if o['mkt_ad'] and program and o['mkt_ad'].program_id != program.pk:
            fail(f'Mẫu quảng cáo này thuộc chương trình {o["mkt_ad"].program.name}.')
        c.program = program or (o['mkt_ad'].program if o['mkt_ad'] else None)
        for k, v in o.items():
            setattr(c, k, v)
    if not new and d.get('user', c.user_id) != c.user_id:
        u = core.staff().filter(pk=_int(d['user'])).first() if d['user'] else None
        if d['user'] and u is None:
            fail('Người này không trả lời khách được.')
        c.user = u
        if u and u.pk != user.pk:
            transaction.on_commit(lambda: notify_event('inbox_assigned', 'Có khách nhắn giao cho bạn', body=f'{c.name}: {c.last_text}'[:250], data={'conversation_id': c.pk}, people=[u]))
    if not new and 'status' in d and d['status'] != c.status:
        if d['status'] not in dict(C.STATUS):
            fail('Trạng thái không hợp lệ.')
        c.status, c.remind_at = d['status'], None
        if c.status == C.DONE:
            c.wait_since, c.unread = None, 0
        if c.status in (C.TALK, C.NEW) and c.wait_since is None:
            core.reopen(c, c.status)


def _lock(pk, user):
    c = core.visible(user, C.objects.select_for_update(of=('self',))).filter(pk=pk).first()
    if c is None:
        raise NotFound('Hội thoại này không còn hoặc đã giao cho người khác.')
    return c


def detail(pk, request):
    user = request.user
    c = _qs().filter(pk=pk).first()
    if c is None:
        raise NotFound('Hội thoại này không còn.')
    msgs = list(c.messages.select_related('user').order_by('-at', '-id')[:300])[::-1]
    return {**row(c, user), 'messages': [{'id': m.pk, 'side': m.side, 'text': m.text, 'image': request.build_absolute_uri(m.image.url) if m.image else '', 'in_file': m.in_file, 'by': _name(m.user), 'at': m.at} for m in msgs],
            'card': card(c.customer) if c.customer else None}


def card(k):
    """Thông tin khách cho cột phải. KHÔNG có chi tiêu, công nợ, đơn hàng."""
    now = timezone.now()
    ahead = k.appointments.filter(scheduled_at__gte=now).exclude(status='cancelled').select_related('clinic').order_by('scheduled_at').first()
    flag = care.compute_care_flag(k) if k.is_customer else None
    return {'id': k.pk, 'name': k.full_name, 'phone': k.phone, 'tele': _name(k.tele), 'status': k.get_status_display(), 'program': k.program.name if k.program else '', 'services': [s.name for s in k.services_interest.all()],
            'ahead': {'at': ahead.scheduled_at, 'type': ahead.get_visit_type_display(), 'clinic': ahead.clinic.name if ahead.clinic else '', 'movable': ahead.status == 'pending'} if ahead else None,
            'courses': [{'name': x.service.name, 'left': x.buoi_con_lai, 'total': x.so_buoi} for x in care.courses(k) if x.buoi_con_lai > 0], 'care': flag['kind'] if flag and flag['kind'] not in ('ok', 'muted', 'wait') else ''}


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('inbox.read')])
def item_view(request, pk):
    user = request.user
    if request.method == 'GET':
        if not core.visible(user, C.objects.filter(pk=pk)).exists():
            raise NotFound('Hội thoại này không còn hoặc đã giao cho người khác.')
        return Response(detail(pk, request))
    if not can(user, 'inbox.work'):
        raise PermissionDenied('Bạn chỉ xem được hội thoại.')
    with transaction.atomic():
        c = _lock(pk, user)
        if request.method == 'DELETE':
            if not (can(user, 'inbox.manage') or (not c.external_id and c.created_by_id == user.pk and not c.customer_id)):
                raise PermissionDenied('Lead mới xoá được hội thoại này.')
            if c.external_id:
                fail('Hội thoại lấy qua kết nối thì không xoá được, xoá rồi lần sau lại về.')
            if c.lead_at:
                fail('Hội thoại này đã ra khách mới, xoá thì báo cáo thiếu. Chuyển Hoàn tất là đủ.')
            log(user, 'inbox.delete', c, summary=f'Xoá hội thoại {c.name}')
            c.delete()
            return Response(status=204)
        old = {'user': _name(c.user), 'status': c.get_status_display()}
        _fill(c, request.data, user)
        c.save()
        new = {'user': _name(c.user), 'status': c.get_status_display()}
        changed = {k: [old[k], new[k]] for k in old if old[k] != new[k]}
        if changed or set(request.data) - {'tags', 'note', 'user', 'status'}:
            log(user, 'inbox.edit', c, summary=f'Sửa hội thoại {c.name}', changes=changed or None)
    if not core.visible(user, C.objects.filter(pk=pk)).exists():
        return Response({'gone': True})                                # giao cho người khác rồi thì mình không còn thấy
    return Response(detail(pk, request))


def _when(raw):
    try:
        at = DateTimeField().run_validation(raw)
    except ValidationError:
        fail('Chọn ngày giờ nhắn lại.')
    if at < timezone.now():
        fail('Giờ nhắn lại đã qua.')
    return at


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('inbox.work')])
def action_view(request, pk, action):
    """read · out {text, images}: mình trả lời · in {text, images}: ghi tin của khách · hold {at} · drop {reason} · reopen · link {customer} · unlink · care {result} · file {message}: đưa ảnh vào hồ sơ · book {...}"""
    user, d = request.user, request.data
    if action not in ('read', 'out', 'in', 'hold', 'drop', 'reopen', 'link', 'unlink', 'care', 'file', 'book'):
        raise NotFound('Không có thao tác này.')
    with transaction.atomic():
        c = _lock(pk, user)
        if action == 'read':
            C.objects.filter(pk=pk).update(unread=0)
            return Response({'ok': True})
        note = ''
        if action in ('in', 'out'):
            text, images = str(d.get('text') or '').strip(), check_images(request.FILES.getlist('images'))
            if len(text) > 5000:
                fail('Tin dài quá 5.000 ký tự.')
            if not text and not images:
                fail('Nhập nội dung hoặc chọn ảnh.')
            if action == 'in' and c.external_id and core.SENDERS.get(core.page_source(c.page)):
                fail('Tin của khách tự về, không ghi tay.')
            _post(c, M.IN if action == 'in' else M.OUT, text, images, user)
        elif action == 'hold':
            c.status, c.remind_at, c.reason, note = C.HOLD, _when(d['at']) if d.get('at') else None, '', 'hẹn nhắn lại' if d.get('at') else 'tạm giữ'
        elif action == 'drop':
            if c.customer_id:
                fail('Khách đã có hồ sơ, không chuyển sang Không tiềm năng.')
            i = next((i for i in catalog_items('inbox_drop') if i.code == d.get('reason') and i.is_active), None)
            if i is None:
                fail('Chọn lý do.')
            c.reason, c.status, c.remind_at, c.wait_since, c.unread, note = i.code, C.DONE, None, None, 0, f'không tiềm năng, {i.name.lower()}'
        elif action == 'reopen':
            core.reopen(c)
            note = 'mở lại'
        elif action == 'link':
            k = Customer.objects.filter(pk=_int(d.get('customer')), is_deleted=False).first()
            if k is None:
                fail('Không tìm thấy khách này.')
            c.customer, c.reason, note = k, '', f'gắn khách {k.full_name}'
        elif action == 'unlink':
            if c.lead_at:
                fail('Khách được tạo từ chính hội thoại này nên không bỏ gắn được.')
            c.customer, note = None, 'bỏ gắn khách'
        else:
            if c.customer is None:
                fail('Gắn khách trước.')
            if action == 'care':
                if d.get('result') not in CARE:
                    fail('Chọn kết quả.')
                CustomerNote.objects.create(customer=c.customer, author=user, channel='cham_soc', content=f'Hỏi thăm qua tin nhắn: {CARE[d["result"]]}.{" " + str(d.get("note")).strip()[:500] if d.get("note") else ""}')
                note = f'hỏi thăm, {CARE[d["result"]].lower()}'
                if d['result'] == 'van_de':
                    from apps.customers.complaints import from_call
                    k = c.customer
                    if not str(d.get('note') or '').strip():
                        fail('Ghi khách gặp vấn đề gì.')
                    x = from_call(user, k, str(d['note']).strip()[:2000], 'page', 'Nhắn qua page', told=True)
                    transaction.on_commit(lambda: notify_event('inbox_problem', f'Khách {k.full_name} báo có vấn đề qua tin nhắn', body=str(d.get('note') or '')[:200], data={'customer_id': k.pk, 'complaint_id': x.pk}, people=[k.cskh]))
            elif action == 'file':
                m = c.messages.filter(pk=_int(d.get('message')), side=M.IN).exclude(image='').first()
                if m is None:
                    fail('Không tìm thấy ảnh này.')
                _file([m], c.customer, user)
                note = 'đưa ảnh vào hồ sơ khách'
            else:
                note = _book(c.customer, d, user)
        c.save()
        if note:
            log(user, 'inbox.step', c, summary=f'{c.name}: {note}')
    return Response(detail(pk, request))


def _post(c, side, text, images, user):
    who = user if side == M.OUT else None
    send = core.SENDERS.get(core.page_source(c.page)) if side == M.OUT and c.external_id else None
    parts = ([(text, None)] if text else []) + [('', f) for f in images]
    for t, f in parts:
        core.add_message(c, side, t, f, user=who, external_id=send(c, t, f) if send else '')


def _file(messages, k, user):
    """Ảnh khách gửi trong chat vào hồ sơ, mỗi ảnh một lần."""
    for m in messages:
        if not m.in_file:
            CustomerImage.objects.create(customer=k, image=m.image.name, image_type='tinh_trang', source='tin', uploaded_by=user, notes='Khách gửi qua tin nhắn')
            m.in_file = True
            m.save(update_fields=['in_file'])


def _book(k, d, user):
    """Đặt lịch từ chat. Khách đang có lịch sắp tới thì dời lịch đó, không thêm lịch thứ hai."""
    if not can(user, 'appointments.create'):
        raise PermissionDenied('Bạn không có quyền đặt lịch.')
    try:
        at = DateTimeField().run_validation(d.get('at'))
    except ValidationError:
        fail('Chọn ngày giờ hẹn.')
    if at < timezone.now():
        fail('Giờ hẹn đã qua.')
    lo, hi = get_setting('appt.hours', _int(d.get('clinic')))
    if not lo <= timezone.localtime(at).hour < hi:
        fail(f'Phòng khám mở cửa từ {lo}:00 đến {hi}:00.')
    clinic = Clinic.objects.filter(pk=_int(d.get('clinic')), is_active=True).first()
    kind = next((i for i in catalog_items('visit_type') if i.code == d.get('type') and i.is_active), None)
    if clinic is None or kind is None:
        fail('Chọn cơ sở và loại lượt hẹn.')
    a = k.appointments.select_for_update(of=('self',)).filter(scheduled_at__gte=timezone.now()).exclude(status__in=('cancelled', 'done')).order_by('scheduled_at').first()
    if a:
        if a.status != 'pending':
            fail('Khách đang có lượt khám hôm nay, nhờ Lễ tân đổi giờ.')
        if not can(user, 'appointments.reschedule'):
            raise PermissionDenied('Khách đã có lịch, bạn không có quyền đổi giờ.')
        a.scheduled_at, a.clinic, a.visit_type = at, clinic, kind.code
        a.save(update_fields=['scheduled_at', 'clinic', 'visit_type'])
    else:
        Appointment.objects.create(customer=k, scheduled_at=at, clinic=clinic, visit_type=kind.code, booked_by=user, notes=str(d.get('note') or '').strip()[:500])
    k.appointment_date = timezone.localdate(at)
    if k.status in ('chua_goi', 'da_goi', 'hen_goi', 'can_tv', 'khong_nghe'):
        k.status = 'dat_lich'
    k.save(update_fields=['appointment_date', 'status', 'updated_at'])
    return f'{"dời lịch sang" if a else "đặt lịch"} {timezone.localtime(at):%H:%M %d/%m}'


# ---- tìm khách, kiểm tra số ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('inbox.work')])
def customers_view(request):
    """?q=: gắn khách có sẵn. Không trả tiền."""
    q = ' '.join((request.query_params.get('q') or '').split())
    if len(q) < 2:
        return Response([])
    digits = ''.join(x for x in q if x.isdigit())
    cond = Q(full_name__icontains=q) | (Q(phone__contains=digits) if len(digits) >= 3 else Q(pk__in=[]))
    return Response([_brief(k) for k in Customer.objects.filter(cond, is_deleted=False).select_related('tele', 'program').order_by('-created_at')[:20]])


def _brief(k):
    return {'id': k.pk, 'name': k.full_name, 'phone': k.phone, 'at': k.created_at, 'status': k.get_status_display(), 'tele': _name(k.tele), 'program': k.program.name if k.program else ''}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('inbox.work')])
def phone_view(request):
    k = Customer.objects.select_related('tele', 'program').filter(phone=clean_phone(request.query_params.get('phone')), is_deleted=False).first()
    return Response({'customer': _brief(k) if k else None})


# ---- có số: tạo khách, giao Tele ----
@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('inbox.work')])
def lead_view(request):
    """FormData {conversation?, page, name, phone, program, origin, service, tele, note, images}. Không có conversation: khách cho số ngay, tự sinh hội thoại đã xong."""
    user, d, now = request.user, request.data, timezone.now()
    phone, images = clean_phone(d.get('phone')), check_images(request.FILES.getlist('images'))
    with transaction.atomic():
        c = _lock(_int(d.get('conversation')), user) if d.get('conversation') else C(created_by=user, created_at=now, last_at=now, user=user if user.role in core.AGENTS else None)
        if c.customer_id:
            fail('Hội thoại này đã gắn khách rồi.')
        if c.pk is None:
            _fill(c, {'name': d.get('name'), 'page': d.get('page')}, user)
            c.save()
        _fill(c, {'program': d.get('program'), 'origin': d.get('origin')}, user)
        source, name = core.page_source(c.page) or 'khac', ' '.join(str(d.get('name') or '').split())[:200]
        if not name:
            fail('Nhập họ tên.')
        k = Customer.objects.select_for_update(of=('self',)).filter(phone=phone).first()
        if k and k.is_deleted:
            fail('Số này thuộc hồ sơ đã xoá. Nhờ Quản lý khôi phục.')
        new, moved = k is None, False
        shots = list(c.messages.filter(side=M.IN).exclude(image=''))
        if new and get_setting('inbox.need_photo') and not (images or c.photo_at):
            fail('Chưa có ảnh tình trạng nên chưa giao Tele được. Xin ảnh trước.')
        tele = User.objects.filter(pk=_int(d.get('tele')), role='TELE', is_active=True).first() if d.get('tele') else None
        if tele and not can(user, 'assign.tele'):
            raise PermissionDenied('Bạn không có quyền giao Tele.')
        if new:
            if not c.program_id and get_setting('mkt.lead_need_program') and any(source in x['sources'] for x in R.choices()):
                fail('Chọn chương trình quảng cáo khách để lại số.')
            agent = next((u for u in (c.user, user) if u and u.role in core.AGENTS), None)
            k = Customer.objects.create(full_name=name, phone=phone, source=source, program=c.program, ads=R.runner_of(c.program_id, source) if c.program_id else None, tele=tele, truc_page=agent,
                                        mkt_ad=c.mkt_ad, mkt_post=c.mkt_post, mkt_channel=c.mkt_channel, created_by=user)
            c.lead_at, c.lead_by = now, agent or user
        else:
            t = CustomerTouch.objects.create(customer=k, program=c.program, source=source, created_by=user)
            moved = bool(c.program_id) and k.program_id != c.program_id and (k.program_id is None or not get_setting('mkt.lead_first'))
            if moved:
                set_program(k, c.program, user, at=t.created_at, source=source)
            if tele and not k.tele_id:
                k.tele = tele
                k.save(update_fields=['tele', 'updated_at'])
        service = Service.objects.filter(pk=_int(d.get('service'))).first()
        if service:
            k.services_interest.add(service)
        note = str(d.get('note') or '').strip()[:1000]
        CustomerNote.objects.create(customer=k, author=user, channel='khai_thac', content=f'Nhắn vào {catalog_name("inbox_page", c.page)}{f", {origin_of(c)["name"].lower()}" if origin_of(c)["key"] else ""}.{f" {note}" if note else ""}')
        for f in images:
            CustomerImage.objects.create(customer=k, image=f, image_type='tinh_trang', source='tin', uploaded_by=user, notes='Khách gửi qua tin nhắn')
        _file(shots, k, user)
        c.customer, c.phone, c.reason, c.remind_at, c.photo_at = k, phone, '', None, c.photo_at or (now if images else None)
        if d.get('conversation') is None or get_setting('inbox.auto_done'):
            c.status, c.wait_since, c.unread = C.DONE, None, 0
        c.save()
        log(user, 'inbox.lead', k, summary=f'{k.full_name}: {"khách mới" if new else "số đã có, gắn vào khách cũ"}, {catalog_name("inbox_page", c.page)}')
        if new:
            transaction.on_commit(lambda: notify_event('lead_new', f'KH mới từ Trực page: {k.full_name}', data={'customer_id': k.pk}))
        if k.tele and (new or tele):
            transaction.on_commit(lambda: notify_event('customer_assigned', f'Bạn được giao KH {k.full_name}', data={'customer_id': k.pk}, people=[k.tele]))
        elif k.tele:
            transaction.on_commit(lambda: notify_event('customer_assigned', f'Khách {k.full_name} vừa nhắn lại', data={'customer_id': k.pk}, people=[k.tele]))
    return Response({'new': new, 'moved': moved, 'tele': _name(k.tele), 'program': k.program.name if k.program else '', 'conversation': detail(c.pk, request)}, status=201)


# ---- báo cáo ----
def _shift_of(shifts, at):
    """Ca chứa giờ này; hai ca chồng nhau thì lấy ca ngắn hơn (Cả ngày chỉ dùng khi không có ca nào khớp)."""
    t = timezone.localtime(at).time()
    fit = [s for s in shifts if (s.start_time <= t < s.end_time if s.start_time < s.end_time else t >= s.start_time or t < s.end_time)]
    span = lambda s: ((s.end_time.hour * 60 + s.end_time.minute) - (s.start_time.hour * 60 + s.start_time.minute)) % 1440 or 1440
    return min(fit, key=span) if fit else None


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('inbox.read')])
def report_view(request):
    """?from=&to=: hội thoại bắt đầu trong khoảng, theo người và ca. Khách có số, đặt lịch, đến là của chính các hội thoại đó."""
    user, sla, shifts = request.user, get_setting('inbox.sla'), list(WorkShift.objects.filter(is_active=True))
    start, end = bounds(request.query_params)
    if start and end and (end - start) > timedelta(days=366):
        fail('Chọn khoảng tối đa một năm.')
    every = scope(user, 'inbox.read') == 'all' and can(user, 'inbox.manage')
    rows = defaultdict(lambda: {'msg': 0, 'photo': 0, 'lead': 0, 'booked': 0, 'arrived': 0, 'replies': 0, 'ok': 0, 'first': []})
    names = {}

    def key(u, at):
        s = _shift_of(shifts, at)
        k = (u.pk if u else 0, s.pk if s else 0)
        names[k] = (_name(u) or 'Chưa ai nhận', s.title if s else 'Ngoài ca', s.start_time.isoformat() if s else '99')
        return k
    marks = {pk: (b, a) for pk, b, a in R.customers().filter(inbox_conversations__lead_at__isnull=False).values_list('pk', 'booked_at', 'arrived_at')}
    convs = in_period(C.objects.select_related('user', 'lead_by'), request.query_params, 'created_at__date')
    for c in convs:
        r = rows[key(c.lead_by or c.user, c.created_at)]
        r['msg'] += 1
        r['photo'] += bool(c.photo_at)
        if c.lead_at and c.customer_id in marks:
            booked, came = marks[c.customer_id]
            r['lead'] += 1
            r['booked'] += bool(booked)
            r['arrived'] += bool(came)
    for m in in_period(M.objects.filter(wait_sec__isnull=False).select_related('user'), request.query_params, 'wait_from__date'):
        r = rows[key(m.user, m.wait_from)]
        r['replies'] += 1
        r['ok'] += m.wait_sec <= sla * 60
        if m.is_first:
            r['first'].append(m.wait_sec)
    keep = {k: v for k, v in rows.items() if every or k[0] == user.pk}
    out = [{'key': f'{k[0]}-{k[1]}', 'user': names[k][0], 'shift': names[k][1], **{f: v for f, v in r.items() if f != 'first'}, 'first': round(median(r['first']) / 60, 1) if r['first'] else None}
           for k, r in sorted(keep.items(), key=lambda x: (x[0][0] == 0, names[x[0]][0], names[x[0]][2]))]
    live = list(core.visible(user, C.objects.filter(wait_since__isnull=False, status__in=(C.NEW, C.TALK))))
    waits, hard = [core.waiting(c) for c in live], get_setting('inbox.sla_lead')
    firsts = [s for r in keep.values() for s in r['first']]
    total = {f: sum(r[f] for r in keep.values()) for f in ('msg', 'photo', 'lead', 'booked', 'arrived', 'replies', 'ok')}
    drops = defaultdict(int)
    for c in convs:
        if c.reason and (every or c.user_id == user.pk):
            drops[catalog_name('inbox_drop', c.reason)] += 1
    return Response({'rows': out, 'total': {**total, 'first': round(median(firsts) / 60, 1) if firsts else None}, 'all': every, 'sla': sla, 'sla_lead': hard,
                     'now': {'wait': len(waits), 'late': sum(w > sla for w in waits), 'lead': sum(w >= hard for w in waits) if hard else 0}, 'drops': sorted(drops.items(), key=lambda x: -x[1])})
