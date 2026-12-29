"""Ngày nghỉ chung, đi làm bù, cơ sở đóng cửa."""
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic
from apps.accounts.scoping import accessible_clinic_ids
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can, scope

from .models import Holiday
from .off import OffDays, closed_at, leave_days

FIELDS = ('kind', 'name', 'start', 'end', 'part', 'clinics', 'depts', 'everyone', 'add', 'minus', 'closed')
OPEN_APPTS = ('pending', 'confirmed')


def fail(text):
    raise ValidationError({'detail': text})


def _own(user):
    """None: sửa được mọi ngày nghỉ. Danh sách: chỉ ngày nghỉ của các cơ sở này."""
    sc = scope(user, 'holiday.manage')
    if sc is None:
        return []
    if sc == 'all':
        return None
    return sorted({*(accessible_clinic_ids(user) or []), *([user.home_clinic_id] if user.home_clinic_id else [])})


def can_edit(user, h, own=False):
    own = _own(user) if own is False else own
    return own is None or bool(h.clinics) and set(h.clinics) <= set(own)


def _ids(v, known, what):
    if not isinstance(v, list) or any(isinstance(x, bool) or x not in known for x in v):
        fail(f'{what} không hợp lệ. Tải lại để xem.')
    return list(dict.fromkeys(v))


def _read(data, user, h=None):
    """Dữ liệu từ form -> Holiday chưa lưu, đã kiểm quyền."""
    own, h = _own(user), h or Holiday(created_by=user)
    if own == []:
        raise PermissionDenied('Bạn không có quyền thêm, sửa ngày nghỉ chung.')
    h.kind, h.part, h.name = data.get('kind', 'nghi'), data.get('part', 'ca'), ' '.join(str(data.get('name') or '').split())[:100]
    if h.kind not in dict(Holiday.KINDS) or h.part not in dict(Holiday.PARTS):
        fail('Lựa chọn không hợp lệ.')
    try:
        h.start, h.end = parse_date(str(data.get('start') or '')), parse_date(str(data.get('end') or ''))
    except ValueError:
        h.start = h.end = None
    if not h.start or not h.end:
        fail('Chọn từ ngày, đến ngày.')
    if h.end < h.start:
        fail('Đến ngày phải sau từ ngày.')
    if (h.end - h.start).days > 120:
        fail('Mỗi lần nghỉ tối đa 120 ngày.')
    people = OffDays(leaves=False).people()
    h.clinics = _ids(data.get('clinics', []), set(Clinic.objects.values_list('pk', flat=True)), 'Cơ sở')
    h.depts = _ids(data.get('depts', []), {i.code for i in catalog_items('work_dept')}, 'Bộ phận')
    old = {*(h.add or []), *(h.minus or [])} if h.pk else set()               # người đã nghỉ việc còn trong bản cũ thì giữ
    h.add, h.minus = _ids(data.get('add', []), {*people, *old}, 'Người thêm riêng'), _ids(data.get('minus', []), {*people, *old}, 'Người trừ ra')
    h.everyone = bool(data.get('everyone')) and not h.clinics and not h.depts
    h.closed = bool(data.get('closed')) and h.kind == Holiday.OFF
    if own is not None:
        if not h.clinics or not set(h.clinics) <= set(own):
            fail('Bạn chỉ thêm được ngày nghỉ cho cơ sở mình phụ trách.')
        if any(people.get(x, (0, None))[1] not in own for x in h.add):
            fail('Chỉ thêm được người thuộc cơ sở mình.')
    return h


# ---- ảnh hưởng ----
def _appts(h):
    """Lịch hẹn còn hiệu lực nằm trong lúc đóng cửa."""
    from apps.appointments.models import Appointment
    if not h.closed or h.end < timezone.localdate():
        return []
    qs = Appointment.objects.filter(status__in=OPEN_APPTS, scheduled_at__date__range=(max(h.start, timezone.localdate()), h.end)).select_related('customer', 'clinic').order_by('scheduled_at')
    out = []
    for a in qs.filter(clinic__in=h.clinics) if h.clinics else qs:
        at = timezone.localtime(a.scheduled_at)
        if closed_at(a.clinic_id, at.date(), at.time(), [h]):
            out.append(a)
    return out


def _tasks(h):
    """Việc Marketing có hạn rơi vào ngày nghỉ này."""
    if h.kind != Holiday.OFF or not get_setting('mkt.holiday'):
        return []
    from apps.marketing.clock import Clock
    from apps.marketing.flow import off_steps
    off = OffDays(extra=h)
    return off_steps(Clock(off), [u.pk for u in off.members(h)], h.start, h.end)


def _appt_text(a):
    return f'{timezone.localtime(a.scheduled_at):%H:%M %d/%m}, {a.customer.full_name if a.customer_id else ""}{f", {a.clinic.name}" if a.clinic_id else ""}'


def _names(off, h):
    return sorted((u.display_name for u in off.members(h)), key=str.lower)


def row(h, user, off, own):
    return {**{k: getattr(h, k) for k in FIELDS}, 'id': h.pk, 'people': _names(off, h), 'can_edit': can_edit(user, h, own), 'where': where(h, off)}


def where(h, off):
    """'RIO HN, Khối cơ sở, thêm Loan'."""
    clinics = dict(Clinic.objects.values_list('pk', 'name'))
    group = next((g['name'] for g in get_setting('work.groups') if h.depts and set(g['depts']) == set(h.depts)), None)
    parts = [clinics[c] for c in h.clinics if c in clinics] + ([group] if group else [catalog_name('work_dept', d) for d in h.depts])
    text, extra = ', '.join(parts) or ('Mọi người' if h.everyone else ''), [off.people()[x][2].display_name for x in h.add if x in off.people()]
    return f'{text}, thêm {", ".join(extra)}' if text and extra else text or ', '.join(extra)


# ---- báo người được nghỉ ----
def tell_soon():
    """Tới hạn báo thì báo từng người, mỗi ngày nghỉ báo một lần. Gọi khi có người mở phần mềm và theo lệnh lay_so."""
    n = get_setting('work.notice_days')
    if not n:
        return 0
    today, sent = timezone.localdate(), 0
    for h in Holiday.objects.filter(is_deleted=False, told=False, end__gte=today, start__lte=today + timedelta(days=n)):
        if not Holiday.objects.filter(pk=h.pk, told=False).update(told=True):
            continue
        when = f'{h.start:%d/%m}' if h.start == h.end else f'{h.start:%d/%m} đến {h.end:%d/%m}'
        part = '' if h.part == 'ca' else f', {h.get_part_display().lower()}'
        notify_event('holiday', f'{"Nghỉ" if h.kind == Holiday.OFF else "Đi làm bù"}: {h.name}', body=f'{when}{part}', data={'holiday_id': h.pk}, people=OffDays(leaves=False).members(h))
        sent += 1
    return sent


def _after_save(h, user, replan):
    """Chuyển lịch hẹn trong lúc đóng cửa cho CSKH gọi dời, xếp lại hạn việc Marketing."""
    from apps.marketing.asks import open_ask
    out, new = {'appts': 0, 'tasks': 0}, [a for a in _appts(h) if a.pk not in h.called]
    if new:
        open_ask(user, 'cskh', 'Đổi lịch khách', f'Gọi dời {len(new)} lịch hẹn: {h.name}'[:200], '\n'.join(_appt_text(a) for a in new[:200]),
                 max(timezone.localdate(), min(timezone.localtime(a.scheduled_at).date() for a in new) - timedelta(days=1)), h.clinics[0] if len(h.clinics) == 1 else None)
        h.called = [*h.called, *(a.pk for a in new)]
        h.save(update_fields=['called'])
        out['appts'] = len(new)
    if h.kind == Holiday.OFF and replan and get_setting('mkt.holiday'):
        from apps.marketing.flow import avoid_off
        out['tasks'] = avoid_off([u.pk for u in OffDays().members(h)], h.start, h.end, user)
    transaction.on_commit(tell_soon, robust=True)
    return out


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def holidays_view(request):
    """GET: ai cũng xem được. POST {kind, name, start, end, part, clinics, depts, everyone, add, minus, closed, replan}"""
    user = request.user
    if request.method == 'POST':
        with transaction.atomic():
            h = _read(request.data, user)
            _need(h)
            h.save()
            log(user, 'holiday.create', h, summary=f'Thêm ngày nghỉ {h.name}')
            done = _after_save(h, user, request.data.get('replan', True))
        return Response({**row(h, user, OffDays(leaves=False), _own(user)), 'done': done}, status=201)
    off, own = OffDays(leaves=False), _own(user)
    return Response({'rows': [row(h, user, off, own) for h in off.rows], 'can_add': own != [], 'clinics': own})


def _need(h):
    if not h.name:
        fail('Nhập tên.')
    if not OffDays(extra=h, leaves=False).members(h):
        fail('Chọn áp cho ai, hoặc bấm Mọi người.')


@api_view(['PUT', 'DELETE'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def holiday_view(request, pk):
    user, h = request.user, Holiday.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
    if h is None:
        raise NotFound('Ngày nghỉ này không còn.')
    if not can_edit(user, h):
        raise PermissionDenied('Bạn không sửa được ngày nghỉ này.')
    if request.method == 'DELETE':
        h.is_deleted = True
        h.save(update_fields=['is_deleted'])
        log(user, 'holiday.delete', h, summary=f'Xoá ngày nghỉ {h.name}, {h.start:%d/%m/%Y}')
        return Response(status=204)
    before, dates = snapshot(h, FIELDS), (h.start, h.end, h.kind)
    h = _read(request.data, user, h)
    _need(h)
    if (h.start, h.end, h.kind) != dates:
        h.told = False
    h.save()
    log(user, 'holiday.update', h, summary=f'Sửa ngày nghỉ {h.name}', changes=diff(before, snapshot(h, FIELDS)))
    done = _after_save(h, user, request.data.get('replan', True))
    return Response({**row(h, user, OffDays(leaves=False), _own(user)), 'done': done})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def preview_view(request):
    """Form đang nhập ảnh hưởng tới ai: người được áp, lịch hẹn phải dời, việc Marketing trúng ngày nghỉ. Không lưu gì."""
    data = request.data
    old = Holiday.objects.filter(pk=data['id'], is_deleted=False).first() if isinstance(data.get('id'), int) else None
    if old and not can_edit(request.user, old):
        raise PermissionDenied('Bạn không sửa được ngày nghỉ này.')
    h = _read(data, request.user, old)
    who = _names(OffDays(extra=h, leaves=False), h)
    appts, tasks = _appts(h), _tasks(h)
    names = scope(request.user, 'appointments.read') == 'all'
    titles = can(request.user, 'mkt.read')
    return Response({
        'people': who,
        'appts': {'count': len(appts), 'new': sum(a.pk not in h.called for a in appts), 'rows': [_appt_text(a) for a in appts[:20]] if names else []},
        'tasks': [{'title': s.task.title if titles else 'Việc Marketing', 'step': s.name, 'who': s.assignee.display_name, 'from': s.end, 'to': end} for s, end in tasks[:30]],
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def closed_view(request):
    """?clinic=&date=&time= -> ngày nghỉ khiến cơ sở đóng cửa lúc đó. Chỉ để nhắc, không chặn đặt lịch."""
    p = request.query_params
    try:
        day, at = parse_date(p.get('date') or ''), parse_time(p.get('time') or '')
    except ValueError:
        day = at = None
    clinic = int(p['clinic']) if p.get('clinic', '').isdigit() else request.user.home_clinic_id
    h = closed_at(clinic, day, at) if day else None
    if not h:
        return Response({'closed': None})
    nxt, rows = day, list(Holiday.objects.filter(is_deleted=False, closed=True, kind=Holiday.OFF, end__gte=day))
    for _ in range(400):
        nxt += timedelta(days=1)
        if not closed_at(clinic, nxt, None, rows):
            break
    return Response({'closed': {'name': h.name, 'start': h.start, 'end': h.end, 'part': h.part, 'clinic': Clinic.objects.filter(pk=clinic).values_list('name', flat=True).first() or '', 'reopen': nxt}})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def leave_preview(request):
    """?start=&end=&duration= -> số ngày tính phép, ngày nào đã nghỉ sẵn, ai duyệt."""
    from apps.duyet.services import build_chain
    p, chain = request.query_params, build_chain('leave', request.user.role)
    try:
        first, last = date.fromisoformat(p.get('start', '')), date.fromisoformat(p.get('end', ''))
    except ValueError:
        return Response({'days': None, 'skipped': [], 'chain': chain})
    if last < first or (last - first).days > 366 or p.get('duration') not in ('full_day', 'half_morning', 'half_afternoon'):
        return Response({'days': None, 'skipped': [], 'chain': chain})
    n, skipped = leave_days(request.user, first, last, p['duration'])
    return Response({'days': n, 'skipped': skipped, 'chain': chain})
