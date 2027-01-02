"""Buổi khám: từng dịch vụ trong buổi, lần trước, hàng chờ máy, hoàn thành."""
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.services import codes_with, get_setting
from apps.quyen.services import can

from .models import Appointment, VisitService

CLOSED = ('done', 'cancelled', 'chua_chot')


def _bad(msg, **kw):
    return ValidationError({'detail': msg, **kw})


def lines_of(appt):
    """[{service, name, minutes, machines, param_names, worker, courses, done, params}]. Gồm dịch vụ của lịch và dịch vụ của gói đã chọn."""
    from apps.contracts.models import TreatmentCourse
    from apps.services.models import Service
    picked = {}
    for c in TreatmentCourse.objects.filter(pk__in=appt.treatment_course_ids or [], is_deleted=False):
        picked.setdefault(c.service_id, []).append(c.pk)
    ids = list(appt.services.values_list('pk', flat=True)) or ([appt.service_id] if appt.service_id else [])
    ids += [i for i in picked if i not in ids]
    saved = {x.service_id: x for x in appt.lines.select_related('worker')}
    services = {s.pk: s for s in Service.objects.filter(pk__in=ids).prefetch_related('machines')}
    auto, out = appt.ktv or appt.bs_dieu_tri, []
    for i in ids:
        s, x = services[i], saved.get(i)
        who = x and x.worker or auto
        out.append({'service': i, 'name': s.name, 'minutes': s.minutes, 'machines': [{'id': m.pk, 'name': m.name} for m in s.machines.all()], 'param_names': s.params,
                    'worker': who and who.pk, 'worker_name': who.display_name if who else '', 'courses': picked.get(i, []), 'done': bool(x and x.done), 'params': x.params if x else {}})
    return out


# ── Hàng chờ máy ──

def board(clinic_id):
    """Từng máy: ai đang dùng, ai đang chờ (người chờ lâu hơn đứng trước)."""
    from apps.clinics.models import Machine
    today = timezone.localdate()
    rows = list(Appointment.objects.filter(clinic_id=clinic_id, scheduled_at__date=today, status__in=('in_progress', 'waiting_treat'))
                .select_related('customer', 'ktv', 'bs_dieu_tri').prefetch_related('machines', 'services__machines').order_by('status_changed_at', 'id'))
    out = []
    for m in Machine.objects.filter(room__clinic_id=clinic_id, is_active=True).select_related('room').order_by('room__name', 'name'):
        using = [a for a in rows if a.status == 'in_progress' and m in a.machines.all()]
        waiting = [a for a in rows if a.status == 'waiting_treat' and any(m in s.machines.all() for s in a.services.all())]
        out.append({'machine': m, 'using': using, 'waiting': waiting})
    return out


def tell_next(appt, machines):
    """Máy vừa trống: báo người điều trị của khách kế tiếp và lễ tân."""
    def send():
        from apps.chat.notifications import notify_event
        ids = {m.pk for m in machines}
        for b in board(appt.clinic_id):
            if b['machine'].pk in ids and not b['using'] and b['waiting']:
                a = b['waiting'][0]
                notify_event('machine_free', f'{b["machine"].name} vừa trống', body=f'Khách kế tiếp: {a.customer.full_name}.', people=[a.ktv, a.bs_dieu_tri],
                             data={'appointment_id': a.pk, 'customer_id': a.customer_id})
    transaction.on_commit(send)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def machines_view(request):
    """GET /api/appointments/machines/: hàng chờ máy của cơ sở đang xem."""
    from .views import _clinic
    if not can(request.user, 'appointments.read'):
        return Response({'detail': 'Bạn không có quyền xem lịch hẹn.'}, status=403)
    c = _clinic(request.user)
    who = lambda a, at: {'id': a.pk, 'name': a.customer.full_name, 'at': at}
    return Response([{'id': b['machine'].pk, 'name': b['machine'].name, 'room': b['machine'].room.name,
                      'using': [{**who(a, a.started_at), 'minutes': a.duration} for a in b['using']],
                      'waiting': [who(a, a.status_changed_at) for a in b['waiting']]} for b in (board(c.pk) if c else [])])


# ── Trang Buổi khám ──

def _last(appt):
    """Buổi điều trị xong gần nhất trước buổi này."""
    a = (Appointment.objects.filter(customer_id=appt.customer_id, status='done', visit_type__in=codes_with('visit_type', 'treat'), scheduled_at__lt=appt.scheduled_at)
         .exclude(pk=appt.pk).select_related('doctor', 'bs_dieu_tri', 'ktv', 'treatment_room').order_by('-scheduled_at').first())
    if not a:
        return None
    note = a.visit_notes.filter(channel='dieu_tri', is_deleted=False).order_by('-created_at').values_list('content', flat=True).first()
    return {'id': a.pk, 'at': a.scheduled_at, 'services': [{'name': x['name'], 'params': x['params']} for x in lines_of(a)],
            'people': [u.display_name for u in (a.bs_dieu_tri, a.ktv) if u], 'room': a.treatment_room.name if a.treatment_room else '', 'note': note or a.notes, 'reaction': a.reaction}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def visit_view(request, pk):
    """GET /api/appointments/<id>/visit/: mọi thứ trang Buổi khám cần, tải một lần."""
    from apps.audit.models import ActivityLog
    from apps.customers import health
    from apps.customers.care import get_care_rule
    from apps.services.models import Service
    from .rows import one
    from .views import _appointment_read_queryset
    a = _appointment_read_queryset(request.user).filter(pk=pk).first()
    if not a:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    lines = lines_of(a)
    ids = [x['service'] for x in lines]
    before = {}
    for x in (VisitService.objects.filter(appointment__customer_id=a.customer_id, appointment__status='done', appointment__scheduled_at__lt=a.scheduled_at, service_id__in=ids)
              .exclude(params={}).exclude(appointment=a).select_related('appointment').order_by('appointment__scheduled_at')):
        before[x.service_id] = {'at': x.appointment.scheduled_at, 'params': x.params}
    services = Service.objects.in_bulk(ids)
    queue = {}
    if a.status == 'waiting_treat' and a.clinic_id:
        for b in board(a.clinic_id):
            if a in b['waiting']:
                queue[b['machine'].pk] = b['waiting'].index(a) + len(b['using'])
    zones = {}
    if can(request.user, 'charts.read'):
        from apps.charts.models import ChartMarker
        for sid, z in ChartMarker.objects.filter(chart__customer_id=a.customer_id, chart__is_deleted=False, chart__chart_date=timezone.localtime(a.scheduled_at).date(), kind='dich_vu', service_id__in=ids).order_by('order', 'id').values_list('service_id', 'zone_name'):
            zones.setdefault(sid, []).append(z)
    for x in lines:
        x['zones'] = zones.get(x['service'], [])
        x['last'], (x['care_days'], x['rebook_days'], _) = before.get(x['service']), get_care_rule(services[x['service']])
        x['aftercare'] = services[x['service']].aftercare
        x['queue'] = max((queue.get(m['id'], 0) for m in x['machines']), default=0)
    from apps.inventory import visits as materials
    used = materials.rows(a, ids)
    for x in lines:
        x['materials'] = used[x['service']]
    qs, state = health.questions(), health.states([a.customer_id]).get(a.customer_id)
    c, today = a.customer, timezone.localdate()
    courses = c.treatment_courses.filter(is_deleted=False, contract__is_deleted=False).select_related('service', 'contract')
    day = Appointment.objects.filter(clinic_id=a.clinic_id, scheduled_at__date=timezone.localtime(a.scheduled_at).date()).exclude(Q(status='cancelled') & ~Q(cancel_reason='khong_den')).order_by('id').values_list('pk', flat=True)
    nxt = Appointment.objects.filter(customer_id=a.customer_id, status='pending', scheduled_at__gt=max(a.scheduled_at, timezone.now())).order_by('scheduled_at').first()
    return Response({
        **one(a, request), 'number': list(day).index(a.pk) + 1 if a.pk in day else None, 'lines': lines, 'last': _last(a), 'reaction': a.reaction, 'next_plan': a.next_plan,
        'dob': c.dob, 'gender': c.gender, 'visits': Appointment.objects.filter(customer_id=a.customer_id, status='done').exclude(pk=a.pk).count(),
        'unasked': health.unasked(state, qs), 'care_days': get_care_rule()[0],
        'courses': [{'id': x.pk, 'name': x.service.name, 'service': x.service_id, 'contract': x.contract.contract_no, 'left': x.buoi_con_lai, 'total': x.so_buoi, 'usable': x.usable, 'until': x.expires_on, 'con_lai': x.con_lai} for x in courses if x.buoi_con_lai > 0 or x.pk in (a.treatment_course_ids or [])],
        'next': nxt and {'id': nxt.pk, 'at': nxt.scheduled_at}, 'today': str(today),
        'log': list(ActivityLog.objects.filter(target_type='appointments.appointment', target_id=a.pk).values('id', 'actor_name', 'action', 'summary', 'changes', 'reason', 'created_at')[:60])})


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def line_view(request, pk):
    """PATCH /api/appointments/<id>/lines/ {service, add?, worker?, course?, done?, params?}: chỉ đổi ô được gửi. DELETE ?service=: bỏ khỏi buổi."""
    from .views import _get
    a, bad = _get(request, pk, 'appointments.update', 'Bạn không có quyền sửa buổi khám.')
    if bad:
        return bad
    with transaction.atomic():
        Appointment.objects.filter(pk=pk).update(service=F('service'))      # giữ chỗ ghi ngay từ đầu: hai ô lưu sát nhau thì xếp hàng, không báo khoá
        return _save_line(request, pk)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def material_view(request, pk):
    """PATCH /api/appointments/<id>/materials/ {service, product, qty}: số vật tư thực dùng. Buổi đã xong vẫn sửa được, kho đổi theo phần chênh."""
    from apps.inventory import visits as materials
    from .views import _get
    if not can(request.user, 'appointments.record'):
        raise _bad('Chỉ bác sĩ, KTV, Quản lý sửa được vật tư của buổi.')
    a, bad = _get(request, pk, 'appointments.update', 'Bạn không có quyền sửa buổi khám.')
    if bad:
        return bad
    Appointment.objects.filter(pk=pk).update(service=F('service'))
    a.refresh_from_db()
    if a.status in ('cancelled', 'chua_chot'):
        raise _bad('Buổi này đã huỷ.')
    ids, s = [x['service'] for x in lines_of(a)], request.data.get('service')
    if s not in ids:
        raise _bad('Dịch vụ này không có trong buổi.')
    materials.change(request.user, a, s, request.data)
    return Response({'service': s, 'materials': materials.rows(a, [s])[s]})


def _save_line(request, pk):
    from django.contrib.auth import get_user_model
    from apps.contracts.models import TreatmentCourse
    from apps.services.models import Service
    from .flow import sync_tua
    a, d, user = Appointment.objects.select_for_update().get(pk=pk), request.data, request.user
    if a.status in CLOSED:
        raise _bad('Buổi này đã kết thúc. Mở lại lượt trước rồi sửa.')
    raw = str(request.query_params.get('service') if request.method == 'DELETE' else d.get('service'))
    service = Service.objects.filter(pk=int(raw)).first() if raw.isdigit() else None
    if not service:
        raise _bad('Không tìm thấy dịch vụ.')
    here = {x['service']: x for x in lines_of(a)}
    own = [c for c in a.treatment_course_ids or [] if c in here.get(service.pk, {}).get('courses', [])]
    if request.method == 'DELETE':
        if service.pk not in here:
            raise _bad('Dịch vụ này không có trong buổi.')
        a.services.remove(service)
        a.lines.filter(service=service).delete()
        a.materials.filter(service=service).delete()
        a.treatment_course_ids = [c for c in a.treatment_course_ids or [] if c not in own]
        a.service = a.services.order_by('pk').first()
        a.save(update_fields=['treatment_course_ids', 'service'])
        log(user, 'visit.line', a, summary=f'Bỏ {service.name} khỏi buổi')
        return Response({'lines': lines_of(a)})
    if service.pk not in here:
        if not d.get('add'):
            raise _bad('Dịch vụ này không có trong buổi.')
        if not a.services.exists() and a.service_id:
            a.services.add(a.service_id)
        a.services.add(service)
        if not a.service_id:
            a.service = service
            a.save(update_fields=['service'])
        log(user, 'visit.line', a, summary=f'Thêm {service.name} vào buổi')
        here[service.pk] = next(x for x in lines_of(a) if x['service'] == service.pk)
    if {'done', 'params'} & set(d) and not can(user, 'appointments.record'):
        return Response({'detail': 'Bạn không có quyền ghi đã làm dịch vụ, thông số máy.'}, status=403)
    old, changes = here[service.pk], {}
    x, _ = VisitService.objects.get_or_create(appointment=a, service=service)
    if 'worker' in d:
        who = d['worker'] and get_user_model().objects.filter(pk=d['worker'], role__in=('BS', 'KTV'), is_active=True).first()
        if d['worker'] and not who:
            raise _bad('Người làm phải là bác sĩ hoặc KTV đang làm việc.')
        x.worker = who or None
        changes['Người làm'] = [old['worker_name'], who.display_name if who else '']
        field = who and {'KTV': 'ktv', 'BS': 'bs_dieu_tri'}[who.role]
        if field and not getattr(a, field) and a.status in ('waiting_treat', 'in_progress'):      # lịch chưa có người thì điền luôn, để chia tua
            setattr(a, field, who)
            a.save(update_fields=[field])
            sync_tua(a, user)
    if 'course' in d:
        c = d['course'] and TreatmentCourse.objects.filter(pk=d['course'], customer_id=a.customer_id, service=service, is_deleted=False).select_related('contract').first()
        if d['course'] and (not c or c.buoi_con_lai <= 0 or not c.usable):
            raise _bad('Gói này không trừ được: không phải của khách, đã hết buổi, hết hạn, hoặc đơn chưa duyệt.')
        a.treatment_course_ids = [i for i in a.treatment_course_ids or [] if i not in own] + ([c.pk] if c else [])
        a.save(update_fields=['treatment_course_ids'])
        no = lambda i: TreatmentCourse.objects.filter(pk=i).values_list('contract__contract_no', flat=True).first() or ''
        changes['Trừ vào gói'] = [', '.join(no(i) for i in own), c.contract.contract_no if c else '']
    if 'done' in d:
        if not isinstance(d['done'], bool) or a.status not in ('consulting', 'in_progress'):
            raise _bad('Khách chưa vào phòng nên chưa ghi đã làm được.')
        changes['Tình trạng'] = ['Đã làm' if y else 'Chưa làm' for y in (x.done, d['done'])]
        x.done = d['done']
    if 'params' in d:
        p = d['params']
        if not isinstance(p, dict) or any(k not in service.params and k not in x.params for k in p) or any(not isinstance(v, str) or len(v) > 60 for v in p.values()):
            raise _bad('Thông số không hợp lệ, mỗi ô tối đa 60 ký tự.')
        for k, v in p.items():
            changes[k] = [x.params.get(k, ''), v.strip()]
        x.params = {k: v for k, v in {**x.params, **{k: v.strip() for k, v in p.items()}}.items() if v}
    x.save()
    changes = {k: v for k, v in changes.items() if v[0] != v[1]}
    if changes:
        log(user, 'visit.line', a, summary=service.name, changes=changes)
    return Response({'lines': lines_of(a)})


def finish(appt, user, done, reason):
    """Chốt dịch vụ đã làm. Trả {course_ids, workers} để trừ buổi. Thiếu gì thì báo rõ, không lưu gì."""
    lines = {x['service']: x for x in lines_of(appt)}
    if not isinstance(done, list) or any(i not in lines for i in done):
        raise _bad('Danh sách dịch vụ đã làm không khớp với buổi này. Tải lại trang rồi thử lại.')
    did = [lines[i] for i in lines if i in done]
    if appt.is_treatment:
        free = [x['name'] for x in did if not x['courses']]
        if (free or not did) and not reason.strip() and get_setting('appt.session_reason', appt.clinic_id):
            raise _bad(f'{", ".join(free)}: chưa chọn gói để trừ. Chọn gói, hoặc ghi lý do.' if free else 'Chưa chọn dịch vụ nào đã làm. Chọn dịch vụ, hoặc ghi lý do.', need_reason=True)
        nobody = [x['name'] for x in did if not x['worker']]
        if nobody and get_setting('appt.need_operator', appt.clinic_id):
            raise _bad(f'Chưa chọn người làm cho {", ".join(nobody)}.')
        empty = [x['name'] for x in did if any(not x['params'].get(k) for k in x['param_names'])]
        if empty and get_setting('appt.need_params', appt.clinic_id):
            raise _bad(f'Chưa điền đủ thông số của {", ".join(empty)}.')
    for i, x in lines.items():
        VisitService.objects.update_or_create(appointment=appt, service_id=i, defaults={'done': i in done, 'worker_id': x['worker']})
    return {'course_ids': [c for x in did for c in x['courses']], 'workers': {c: _user(x['worker']) for x in did for c in x['courses']}}


def _user(pk):
    from django.contrib.auth import get_user_model
    return pk and get_user_model().objects.filter(pk=pk).first()


def chart_done(appt, user):
    ids = list(appt.lines.filter(done=True).values_list('service_id', flat=True))
    if ids:
        from apps.charts.services import mark_done
        mark_done(appt.customer_id, timezone.localtime(appt.scheduled_at).date(), ids, user)
