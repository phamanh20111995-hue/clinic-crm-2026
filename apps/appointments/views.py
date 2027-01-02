import logging
from datetime import timedelta

from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db import transaction
from django.db.models import Q

from . import booking, visit
from .flow import move, sync_tua as _sync_tua
from .models import Appointment, DayNote
from .rows import one, related, serialize
from .serializers import (
    AppointmentListSerializer, AppointmentCreateSerializer, BookSerializer,
    AppointmentUpdateSerializer, WalkInSerializer, AssignRoomSerializer,
    DayNoteSerializer,
)
from apps.customers.pagination import CustomerPagination
from apps.quyen.services import appointment_q, can, customer_q, scope
from apps.chat.notifications import notify_event
from apps.audit.services import diff, log, snapshot
from apps.contracts.models import TreatmentCourse
from apps.customers.models import CustomerNote
from apps.accounts.scoping import scope_by_clinic, get_active_clinic, accessible_clinic_ids
from apps.cauhinh.period import bounds, in_period
from apps.cauhinh.services import check_catalog_code, codes_with, get_setting

logger = logging.getLogger(__name__)
RANGE_LIMIT = 1500      # so lich toi da tra ve khi xem ca khoang dai


def _base_queryset(user):
    qs = Appointment.objects.select_related(
        'customer', 'service', 'room', 'booked_by', 'doctor', 'ktv', 'sale'
    )
    return scope_by_clinic(qs, user)   # Dot 2: loc theo co so (le tan HN chi thay lich HN)


def _appointment_queryset(user):
    """Lich trong pham vi cua nguoi dung (quyen 'appointments.read'). Dung cho danh sach va moi thao tac SUA."""
    return _base_queryset(user).filter(appointment_q(user, scope(user, 'appointments.read')))


def _appointment_read_queryset(user):
    """CHI DE XEM: them moi buoi (ke ca cua nguoi khac) cua khach minh duoc xem ho so."""
    if not can(user, 'appointments.read'):
        return Appointment.objects.none()
    if scope(user, 'appointments.read') == 'all':
        return _base_queryset(user)
    from apps.customers.models import Customer
    viewable = Customer.objects.filter(customer_q(user, scope(user, 'customers.read'))).values('id')
    return _base_queryset(user).filter(Q(customer_id__in=viewable) | appointment_q(user, scope(user, 'appointments.read')))


class AppointmentListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/appointments/  — Danh sách (filter theo role)
    POST /api/appointments/  — Tạo lịch hẹn mới
    Query: date (YYYY-MM-DD), status, customer_id, room_id
    """
    permission_classes = [IsAuthenticated]
    pagination_class = CustomerPagination      # nhận ?page_size=, trước đây khách trên 20 lịch bị thiếu

    def get_serializer_class(self):
        return AppointmentCreateSerializer if self.request.method == 'POST' else AppointmentListSerializer

    def create(self, request, *args, **kwargs):
        if not can(request.user, 'appointments.create'):
            return Response({'detail': 'Bạn không có quyền đặt lịch.'}, status=403)
        return super().create(request, *args, **kwargs)

    def get_queryset(self):
        p = self.request.query_params
        # Xem theo 1 khach -> du lich su; con lich lam viec chung thi van chi buoi cua minh.
        read = _appointment_read_queryset if p.get('customer_id') else _appointment_queryset
        qs = read(self.request.user)
        if p.get('date'):
            qs = qs.filter(scheduled_at__date=p['date'])
        if p.get('date_from'):
            qs = qs.filter(scheduled_at__date__gte=p['date_from'])
        if p.get('date_to'):
            qs = qs.filter(scheduled_at__date__lte=p['date_to'])
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('customer_id'):
            qs = qs.filter(customer_id=p['customer_id'])
        if p.get('room_id'):
            qs = qs.filter(room_id=p['room_id'])
        return qs.order_by('scheduled_at')


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def today_appointments(request):
    """GET /api/appointments/today/: lịch hôm nay, một ngày (?date=) hoặc một khoảng (?from=&to=). Gồm cả huỷ, không đến."""
    from datetime import date
    qs, p, raw = _appointment_queryset(request.user), request.query_params, request.query_params.get('date')
    if any(bounds(p)):
        day, qs = None, in_period(qs, p, 'scheduled_at__date')
    else:
        try:
            day = date.fromisoformat(raw) if raw else timezone.localdate()
        except ValueError:
            return Response({'detail': 'Ngày không hợp lệ, dùng YYYY-MM-DD.'}, status=400)
        qs = qs.filter(scheduled_at__date=day)
    if p.get('status'):
        qs = qs.filter(status=p['status'])
    rows = list(related(qs).order_by('-scheduled_at', '-id')[:RANGE_LIMIT])[::-1]     # qua nhieu thi giu cac lich muon nhat
    return Response({'date': day and str(day), 'count': qs.count(), 'results': serialize(rows, request), 'collected': _collected(request.user, p, day)})


def _collected(user, params, day):
    """Tiền đã thu trong khoảng đang xem. Chỉ người được xem doanh thu."""
    if not can(user, 'reports.revenue'):
        return None
    from django.db.models import Sum
    from apps.contracts.models import Payment
    qs = scope_by_clinic(Payment.objects.filter(contract__is_deleted=False).exclude(verify_status='lech'), user, 'contract__clinic')
    qs = qs.filter(received_at=day) if day else in_period(qs, params, 'received_at')
    return int(qs.aggregate(n=Sum('total'))['n'] or 0)


def _resolve_daynote_clinic(user):
    """Co so cho ghi chu ngay: co so dang xem (X-Active-Clinic), hoac neu user
    chi co dung 1 co so thi lay co so do, con lai NULL (ghi chu chung)."""
    cid = get_active_clinic()
    if cid is not None:
        return cid
    ids = accessible_clinic_ids(user)
    if ids and len(ids) == 1:
        return ids[0]
    return None


def _daynote_summary(user, d, cid):
    """Tom tat read-only cho ngay: nhan vien nghi (tu LeaveRequest da duyet, phu ngay d).
    May/giuong bao tri: CHUA co truong 'bao tri hom nay' -> de sau (man Phong realtime)."""
    nghi = []
    try:
        from apps.attendance.models import LeaveRequest
        qs = LeaveRequest.objects.filter(
            status='approved', start_date__lte=d, end_date__gte=d
        ).select_related('user')
        qs = scope_by_clinic(qs, user)
        for lv in qs:
            u = lv.user
            nghi.append({
                'name': getattr(u, 'display_name', None) or getattr(u, 'full_name', '') or str(u),
                'type': lv.get_leave_type_display(),
                'duration': lv.get_duration_type_display(),
            })
    except Exception:
        nghi = []
    return {'nhan_vien_nghi': nghi}


@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated])
def day_note(request):
    """GET/PUT /api/appointments/day-note/?date=YYYY-MM-DD
    Ghi chu ngay (ban gon): thong_bao + tom tat read-only (nhan vien nghi).
    GET khong co ghi chu ngay do -> tra thong_bao gan nhat truoc do (carried_from)
    de giu sang hom sau nhu Qub-X."""
    from datetime import datetime
    raw = request.query_params.get('date') or request.data.get('date')
    if raw:
        try:
            d = datetime.strptime(raw, '%Y-%m-%d').date()
        except ValueError:
            return Response({'detail': 'date khong hop le, dung YYYY-MM-DD.'}, status=400)
    else:
        d = timezone.localdate()
    cid = _resolve_daynote_clinic(request.user)

    if request.method == 'GET':
        note = DayNote.objects.filter(clinic_id=cid, date=d).first()
        if note:
            data = DayNoteSerializer(note).data
            data['carried_from'] = None
        else:
            prev = DayNote.objects.filter(clinic_id=cid, date__lt=d).order_by('-date').first()
            if prev:
                data = DayNoteSerializer(prev).data
                data['id'] = None
                data['date'] = str(d)
                data['carried_from'] = str(prev.date)
            else:
                data = {
                    'id': None, 'clinic': cid, 'date': str(d), 'thong_bao': '',
                    'updated_by_name': '', 'updated_at': None, 'carried_from': None,
                }
        data['summary'] = _daynote_summary(request.user, d, cid)
        return Response(data)

    # PUT — upsert thong bao cho ngay nay
    if not can(request.user, 'appointments.update'):
        return Response({'detail': 'Bạn không có quyền sửa ghi chú ngày.'}, status=403)
    note, _created = DayNote.objects.get_or_create(clinic_id=cid, date=d)
    if 'thong_bao' in request.data:
        note.thong_bao = (request.data.get('thong_bao') or '')[:2000]
    note.updated_by = request.user
    note.save()
    data = DayNoteSerializer(note).data
    data['carried_from'] = None
    data['summary'] = _daynote_summary(request.user, d, cid)
    return Response(data)


class AppointmentDetailView(generics.RetrieveUpdateAPIView):
    """GET/PUT/PATCH /api/appointments/{id}/"""
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if self.request.method == 'GET':
            return _appointment_read_queryset(self.request.user)
        return _appointment_queryset(self.request.user)

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            return AppointmentUpdateSerializer
        return AppointmentListSerializer

    @transaction.atomic
    def perform_update(self, serializer):
        appt, data, user = serializer.instance, serializer.validated_data, self.request.user
        before, old, new = _picture(appt), appt.status, data.pop('status', appt.status)
        appt = serializer.save()
        # Sale lan dau tu van (vd walk-in) -> lam CHU khach neu khach CHUA co Sale chu.
        # => khach khong chot thi chinh Sale do cham tiep; khach quay lai -> luong binh thuong.
        if 'sale' in data and appt.sale_id and not appt.customer.sale_id:
            appt.customer.sale = appt.sale
            appt.customer.save(update_fields=['sale', 'updated_at'])
        appt = Appointment.objects.get(pk=appt.pk)
        if new != old:
            move(appt, user, new, note=str(self.request.data.get('move_note') or '')[:300])
        elif {'doctor', 'bs_dieu_tri', 'ktv', 'sale'} & set(data):       # le tan gan nguoi thi bao tua ngay, khong doi cho ve
            _sync_tua(appt, user)
        changes = diff(before, _picture(appt))
        if changes:
            log(user, 'appointment.edit', appt, summary='Sửa lịch hẹn', changes=changes)
        self.warnings = []
        if (PLACE & set(data) or new in ('consulting', 'in_progress') and new != old) and new not in ('done', 'cancelled', 'chua_chot'):
            self.warnings = booking.check_appt(appt)
            if not booking.may_save(user, appt.clinic_id, self.warnings):
                raise ValidationError({'detail': 'Đang trùng nên chưa lưu: ' + '; '.join(w['text'] for w in self.warnings), 'conflicts': self.warnings})

    def retrieve(self, request, *args, **kwargs):
        return Response(one(self.get_object(), request))

    def update(self, request, *args, **kwargs):
        # Tra ve FULL data sau update de frontend dong bo dung status_changed_at (dong ho) + moi field hien thi.
        partial = kwargs.pop('partial', False)
        if not can(request.user, 'appointments.update'):
            return Response({'detail': 'Bạn không có quyền sửa lịch hẹn.'}, status=403)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response({**one(instance, request), 'warnings': self.warnings})


PLACE = {'scheduled_at', 'minutes', 'services', 'visit_type', 'room', 'treatment_room', 'machines', 'doctor', 'bs_dieu_tri', 'ktv', 'sale'}


def _picture(appt):
    """Ảnh chụp lịch để so trước sau, ghi bằng tên cho người đọc nhật ký."""
    a = Appointment.objects.select_related('room', 'treatment_room', 'doctor', 'bs_dieu_tri', 'ktv', 'sale').get(pk=appt.pk)
    out = {k: getattr(getattr(a, k), 'display_name', None) or getattr(getattr(a, k), 'name', '') for k in ('room', 'treatment_room', 'doctor', 'bs_dieu_tri', 'ktv', 'sale')}
    return {**out, **snapshot(a, ['notes', 'minutes']), 'visit_type': a.get_visit_type_display(),
            'scheduled_at': f'{timezone.localtime(a.scheduled_at):%H:%M %d/%m/%Y}',
            'services': ', '.join(x.name for x in a.services.all()), 'machines': ', '.join(x.name for x in a.machines.all()),
            'treatment_course_ids': ', '.join(TreatmentCourse.objects.filter(pk__in=a.treatment_course_ids or []).values_list('service__name', flat=True))}


def _get(request, pk, *perms):
    """Lịch trong phạm vi được sửa (đúng cơ sở, đúng người), hoặc phản hồi lỗi."""
    if not can(request.user, perms[0]):
        return None, Response({'detail': perms[1]}, status=403)
    appt = _appointment_queryset(request.user).filter(pk=pk).first()
    return appt, None if appt else Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)


def _clinic(user):
    """Cơ sở đóng dấu cho lịch mới: cơ sở đang xem nếu được vào, không thì cơ sở của mình."""
    from apps.accounts.models import Clinic
    active, ids = get_active_clinic(), accessible_clinic_ids(user)
    if active and (ids is None or active in ids):
        return Clinic.objects.filter(pk=active).first() or user.home_clinic
    return user.home_clinic


def _draft(request):
    """Lịch chưa lưu dựng từ form, để xét trùng và tìm giờ. Trả (lịch, dịch vụ, máy, khách ở quầy)."""
    d = {k: v for k, v in request.data.items() if v not in ('', None)}
    s = BookSerializer(data=d, partial=True)
    s.fields['treatment_course_ids'].read_only = True
    s.validate = lambda x: x
    s.is_valid(raise_exception=True)
    v = dict(s.validated_data)
    now, services, machines = v.pop('now', False), v.pop('services', []), v.pop('machines', [])
    old = _appointment_queryset(request.user).filter(pk=d['id']).first() if str(d.get('id', '')).isdigit() else None
    a = Appointment(**{'visit_type': 'tu_van', **v, 'clinic': old.clinic if old else _clinic(request.user)})
    a.minutes = a.minutes or booking.minutes_for(services, a.visit_type)
    if now or not v.get('scheduled_at'):
        a.scheduled_at = timezone.now()
    return a, services, machines, now, old


def _inputs(a, machines):
    treat = a.is_treatment
    return treat, dict(people=[u for u in ((a.bs_dieu_tri, a.ktv) if treat else (a.doctor, a.sale)) if u], room=a.treatment_room if treat else a.room, machines=machines if treat else ())


def _bookable(user):
    """Khách được chọn khi đặt lịch. Lễ tân: khách đã từng có lịch hoặc gói (khách lạ thì tạo mới). Bộ phận khác: khách mình được xem."""
    from apps.customers.models import Customer
    qs = Customer.objects.filter(is_deleted=False)
    if can(user, 'appointments.reception'):
        return qs.filter(Q(appointments__isnull=False) | Q(treatment_courses__is_deleted=False)).distinct()
    return qs.filter(customer_q(user, scope(user, 'customers.read'))).distinct()


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def customers_view(request):
    """GET /api/appointments/customers/?q=: tìm khách để đặt lịch."""
    if not can(request.user, 'appointments.create'):
        return Response({'detail': 'Bạn không có quyền đặt lịch.'}, status=403)
    q = (request.query_params.get('q') or '').strip()
    rows = _bookable(request.user).filter(Q(full_name__icontains=q) | Q(phone__icontains=q.replace(' ', '')))[:10] if len(q) >= 2 else []
    return Response({'results': [{'id': c.pk, 'name': c.full_name, 'phone': c.phone, 'group': c.customer_group} for c in rows]})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def customer_view(request, pk):
    """GET /api/appointments/customer/<id>/: gói còn buổi, công nợ, điều cần nhớ, lịch trước và sắp tới của khách đang đặt."""
    from apps.customers.complaints import reminders
    from apps.customers.health import alerts_for
    from apps.customers.models import Customer
    from apps.customers.serializers import VisitCustomerSerializer
    user = request.user
    if not (can(user, 'appointments.create') or can(user, 'appointments.update')):
        return Response({'detail': 'Bạn không có quyền đặt lịch.'}, status=403)
    c = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not c or not (can(user, 'appointments.reception') or Customer.objects.filter(customer_q(user, scope(user, 'customers.read')), pk=pk).exists()):
        return Response({'detail': 'Không tìm thấy khách.'}, status=404)
    courses = c.treatment_courses.filter(is_deleted=False, contract__is_deleted=False).select_related('service', 'contract')
    history = _base_queryset(user).filter(customer=c).order_by('-scheduled_at')[:8]
    return Response({
        'id': c.pk, 'name': c.full_name, 'phone': c.phone, 'group': c.customer_group, 'sale': c.sale_id,
        'debt': VisitCustomerSerializer(c, context={'request': request}).data.get('total_debt'),
        'alerts': alerts_for([pk]).get(pk, []), 'complain': c.care_status == 'khieu_nai', 'reminds': reminders([pk])[pk],
        'courses': [{'id': x.pk, 'name': x.service.name, 'service': x.service_id, 'contract': x.contract.contract_no, 'left': x.buoi_con_lai, 'total': x.so_buoi, 'until': x.expires_on} for x in courses if x.buoi_con_lai > 0],
        'expired': [{'id': x.pk, 'name': x.service.name, 'left': x.con_lai, 'until': x.expires_on} for x in courses if x.con_lai > 0 and x.buoi_con_lai <= 0],
        'history': [{'id': a.pk, 'at': a.scheduled_at, 'status': a.status, 'cancel_reason': a.cancel_reason, 'service': a.service.name if a.service else a.get_visit_type_display()} for a in history],
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def counts_view(request):
    """GET /api/appointments/counts/?from=&to=: số lịch từng ngày, cho lịch tháng nhỏ."""
    from django.db.models import Count
    from django.db.models.functions import TruncDate
    qs = in_period(_appointment_queryset(request.user), request.query_params, 'scheduled_at__date').exclude(status__in=('cancelled', 'chua_chot'))
    return Response({str(d): n for d, n in qs.order_by().annotate(d=TruncDate('scheduled_at')).values_list('d').annotate(n=Count('id'))})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def check_view(request):
    """POST /api/appointments/check/ (các ô của form, id nếu đang sửa): trùng gì, còn nhận được mấy khách, xong lúc nào."""
    if not (can(request.user, 'appointments.create') or can(request.user, 'appointments.update')):
        return Response({'detail': 'Bạn không có quyền đặt lịch.'}, status=403)
    a, _, machines, now, old = _draft(request)
    treat, kw = _inputs(a, machines)
    start, day = a.scheduled_at, timezone.localtime(a.scheduled_at).date()
    desk = booking.Desk(a.clinic_id, day, exclude=old and old.pk)
    found = desk.check(start, a.minutes, treat, customer_id=a.customer_id, now=now, **kw)
    end = start + timedelta(minutes=a.minutes)
    coming = None
    if a.customer_id and not old:
        x = _base_queryset(request.user).filter(customer_id=a.customer_id, status='pending', scheduled_at__gte=timezone.now()).order_by('scheduled_at').first()
        coming = x and {'id': x.pk, 'at': x.scheduled_at, 'by': x.booked_by.display_name if x.booked_by else '', 'in_scope': _appointment_queryset(request.user).filter(pk=x.pk).exists()}
    return Response({'conflicts': found, 'can_save': booking.may_save(request.user, a.clinic_id, found), 'mode': get_setting('appt.conflict', a.clinic_id),
                     'capacity': desk.capacity(treat, start, end), 'minutes': a.minutes, 'end': end, 'upcoming': coming})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def slots_view(request):
    """POST /api/appointments/slots/: giờ trống 7 ngày kể từ ngày đang chọn, theo dịch vụ, phòng, người, máy của form."""
    if not (can(request.user, 'appointments.create') or can(request.user, 'appointments.update')):
        return Response({'detail': 'Bạn không có quyền đặt lịch.'}, status=403)
    a, _, machines, _, old = _draft(request)
    treat, kw = _inputs(a, machines)
    first = max(timezone.localtime(a.scheduled_at).date(), timezone.localdate())
    desk, out = booking.Desk(a.clinic_id, first, first + timedelta(days=6), exclude=old and old.pk), []
    for i in range(7):
        day = first + timedelta(days=i)
        times, why = desk.slots(day, a.minutes, treat, **kw)
        out.append({'date': str(day), 'times': times, 'why': why})
    return Response({'days': out, 'minutes': a.minutes})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def book_view(request):
    """POST /api/appointments/book/: đặt lịch, dùng chung cho mọi bộ phận. now=true: khách đang ở quầy, vào hàng chờ luôn."""
    user, at_desk = request.user, request.data.get('now') is True
    if not can(user, 'appointments.reception' if at_desk else 'appointments.create'):
        return Response({'detail': 'Bạn không có quyền đón khách.' if at_desk else 'Bạn không có quyền đặt lịch.'}, status=403)
    s = BookSerializer(data={k: v for k, v in request.data.items() if v not in ('', None)})
    s.is_valid(raise_exception=True)
    v = dict(s.validated_data)
    now, services, machines, customer = v.pop('now'), v.pop('services', []), v.pop('machines', []), v['customer']
    from apps.customers.models import Customer
    if not can(user, 'appointments.reception') and not Customer.objects.filter(customer_q(user, scope(user, 'customers.read')), pk=customer.pk).exists():
        return Response({'detail': 'Bạn không phụ trách khách này.'}, status=403)
    clinic = _clinic(user)
    a = Appointment(**v, clinic=clinic, booked_by=user, service=services[0] if services else None,
                    is_walkin=now or not can(user, 'appointments.reschedule'))     # lich le tan tu dat thi le tan doi gio duoc
    a.minutes = a.minutes or booking.minutes_for(services, a.visit_type)
    treat, kw = _inputs(a, machines)
    found = booking.Desk(clinic and clinic.pk, timezone.localtime(a.scheduled_at).date()).check(a.scheduled_at, a.minutes, treat, customer_id=customer.pk, now=now, **kw)
    if not booking.may_save(user, clinic and clinic.pk, found):
        raise ValidationError({'detail': 'Đang trùng nên chưa lưu: ' + '; '.join(w['text'] for w in found), 'conflicts': found})
    if now and get_setting('appt.walkin_confirmed', clinic and clinic.pk):
        a.status = 'waiting_treat' if treat else 'waiting_consult'
    a.save()
    a.services.set(services)
    a.machines.set(machines)
    if customer.status in codes_with('lead_status', 'queue'):
        customer.status = 'dat_lich'
        customer.save(update_fields=['status', 'updated_at'])
    if a.doctor_id or a.bs_dieu_tri_id or a.ktv_id or a.sale_id:
        _sync_tua(a, user)
    log(user, 'appointment.create', a, summary='Khách đến, vào hàng chờ' if now else f'Đặt lịch {timezone.localtime(a.scheduled_at):%H:%M %d/%m/%Y}',
        reason='; '.join(w['text'] for w in found)[:500] if found else '')
    if now:
        notify_event('walkin', f'KH {customer.full_name} vừa đến (walk-in)', people=[customer.sale, customer.cskh],
                     data={'appointment_id': a.id, 'customer_id': customer.id})
    return Response({**one(a, request), 'warnings': found}, status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def checkin_view(request, pk):
    """
    POST /api/appointments/{id}/checkin/
    Lễ tân check-in KH đến → status = 'confirmed'.
    """
    appt, bad = _get(request, pk, 'appointments.reception', 'Chỉ Lễ tân mới check-in được.')
    if bad:
        return bad
    if appt.status not in ('pending', 'confirmed'):
        return Response({'detail': f'Không thể check-in khi trạng thái là {appt.get_status_display()}.'}, status=400)
    queue = 'waiting_treat' if appt.is_treatment else 'waiting_consult'
    with transaction.atomic():
        move(appt, request.user, queue if request.data.get('queue') else 'confirmed')
        appt.customer.status = 'dat_lich'
        appt.customer.save(update_fields=['status', 'updated_at'])

    notify_event(
        'checkin',
        f'KH {appt.customer.full_name} vừa check-in',
        body=f'Lịch hẹn #{appt.id} — {timezone.localtime(appt.scheduled_at):%H:%M %d/%m/%Y}',
        data={'appointment_id': appt.id, 'customer_id': appt.customer_id},
    )
    return Response(one(appt, request))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def enqueue(request, pk):
    """
    POST /api/appointments/{id}/enqueue/
    Lễ tân chọn loại lượt và đưa KH vào hàng chờ.
    Chỉ gọi được khi status='confirmed'.
    Body: { visit_type: mã trong danh mục Loại lượt hẹn }
    → loại điều trị : status='waiting_treat'
    → còn lại   : status='waiting_consult'
    """
    appt, bad = _get(request, pk, 'appointments.reception', 'Chỉ Lễ tân mới thực hiện được.')
    if bad:
        return bad
    if appt.status != 'confirmed':
        return Response({'detail': 'Khách chưa xác nhận đến.'}, status=400)

    try:
        appt.visit_type = check_catalog_code('visit_type', request.data.get('visit_type'), appt.visit_type)
    except ValidationError:
        return Response({'detail': 'Loại lượt này không có trong danh mục hoặc đã ngưng dùng.'}, status=400)
    move(appt, request.user, 'waiting_treat' if appt.is_treatment else 'waiting_consult')

    return Response(one(appt, request))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def to_treatment(request, pk):
    """
    POST /api/appointments/{id}/to-treatment/
    Sale/Lễ tân chốt liệu trình, chuyển KH từ tư vấn sang chờ điều trị.
    Chỉ gọi được khi status='consulting'.
    → visit_type='dieu_tri', status='waiting_treat'.
    """
    appt, bad = _get(request, pk, 'appointments.to_treatment', 'Không có quyền thực hiện.')
    if bad:
        return bad
    if appt.status != 'consulting':
        return Response({'detail': 'Chỉ chuyển điều trị khi đang tư vấn.'}, status=400)

    if not appt.is_treatment:
        appt.visit_type = 'dieu_tri'
    move(appt, request.user, 'waiting_treat')      # phong tu van tu trong vi khach khong con o chang tu van

    return Response(one(appt, request))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirm_tua(request, pk):
    """
    POST /api/appointments/{id}/confirm-tua/
    Xác nhận tua sau điều trị.
    Body: {"via_zalo": true/false}
    """
    appt, bad = _get(request, pk, 'appointments.checkout', 'Không có quyền xác nhận tua.')
    if bad:
        return bad
    if appt.status != 'done':
        return Response({'detail': 'Cho khách về (Hoàn thành) trước rồi mới xác nhận tua.'}, status=400)

    via_zalo = request.data.get('via_zalo', False)
    appt.tua_confirmed          = True
    appt.tua_confirmed_via_zalo = via_zalo
    appt.save(update_fields=['tua_confirmed', 'tua_confirmed_via_zalo'])

    return Response(one(appt, request))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_room(request, pk):
    """
    POST /api/appointments/{id}/assign-room/
    Lễ tân phân phòng: ghi room, doctor, ktv, sale, visit_type.
    Chỉ cho phân khi KH đang trong hàng chờ (waiting_consult / waiting_treat).
    Status tự động: dieu_tri → in_progress; còn lại → consulting.
    """
    appt, bad = _get(request, pk, 'appointments.reception', 'Chỉ Lễ tân mới phân phòng được.')
    if bad:
        return bad
    if appt.status not in ('waiting_consult', 'waiting_treat'):
        return Response({'detail': 'Khách chưa ở hàng chờ. Chỉ phân phòng khi trạng thái là "Chờ tư vấn" hoặc "Chờ điều trị".'}, status=400)

    s = AssignRoomSerializer(appt, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    with transaction.atomic():
        appt = s.save()
        move(appt, request.user, 'in_progress' if appt.is_treatment else 'consulting')

    notif_data = {'appointment_id': appt.id, 'customer_id': appt.customer_id}
    notif_title = f'Bạn được phân khám KH {appt.customer.full_name}'
    people = [u for u in (appt.doctor, appt.bs_dieu_tri, appt.ktv, appt.sale) if u]
    if people:
        notify_event('room_assigned', notif_title, data=notif_data, people=people,
                     role_title=f'KH {appt.customer.full_name} vừa được phân cho {", ".join(dict.fromkeys(u.display_name for u in people))}')

    return Response(one(appt, request))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def checkout(request, pk):
    """
    POST /api/appointments/{id}/checkout/
    KH về. Body: course_ids (gói trừ buổi), no_session_reason (vì sao không trừ, bắt buộc theo Cài đặt).
    Chỉ gọi được khi status in ('consulting', 'in_progress').
    Đổi trạng thái + trừ buổi + chia tua là MỘT việc: hỏng một khâu thì không khâu nào được lưu.
    """
    appt, bad = _get(request, pk, 'appointments.checkout', 'Bạn không có quyền cho khách về.')
    if bad:
        return bad
    appt = Appointment.objects.select_for_update().get(pk=appt.pk)
    if appt.status not in ('consulting', 'in_progress'):
        return Response({'detail': f'Không thể cho về khi trạng thái là {appt.get_status_display()}.'}, status=400)
    d = request.data
    kw = {'course_ids': d.get('course_ids') or (None if not d.get('no_session_reason') else [])}      # không chọn gói, không nêu lý do: lấy gói đã gắn ở lịch
    if 'done' in d:                    # màn hoàn thành 2 bước: gửi dịch vụ đã làm, máy chủ tự suy ra gói cần trừ
        kw = visit.finish(appt, request.user, d.get('done'), str(d.get('no_session_reason') or ''))
    appt.next_plan = d['next_plan'] if d.get('next_plan') in ('goi', 'khong') else ''
    reaction = str(d.get('reaction') or '').strip()[:500]
    if reaction:
        appt.reaction = reaction
        CustomerNote.objects.create(customer_id=appt.customer_id, appointment=appt, channel='dieu_tri', content=f'Phản ứng sau khi làm: {reaction}', author=request.user)
    n = move(appt, request.user, 'done', no_session=str(d.get('no_session_reason') or ''), **kw)
    return Response({**one(appt, request), 'ghi_buoi': n})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def walkin_create(request):
    """
    POST /api/appointments/walkin/
    Lễ tân tạo KH walk-in + lịch hẹn cùng lúc.
    """
    if not can(request.user, 'appointments.reception'):
        return Response({'detail': 'Chỉ Lễ tân mới tạo walk-in.'}, status=403)

    s = WalkInSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    data = s.validated_data

    from apps.customers.models import Customer
    from apps.services.models import Service

    # 1. Resolve khach: customer_id (da chon / vua tao) hoac find-or-create theo SDT
    created_customer = False
    if data.get('customer_id'):
        customer = Customer.objects.filter(pk=data['customer_id'], is_deleted=False).first()
        if not customer:
            return Response({'detail': 'Không tìm thấy khách.'}, status=404)
    else:
        customer = Customer.objects.filter(phone=data['phone'], is_deleted=False).first()
        if not customer:
            customer = Customer.objects.create(
                full_name=data['full_name'], phone=data['phone'], gender=data.get('gender', ''),
                source='walkin', status='dat_lich', created_by=request.user,
            )
            created_customer = True

    # 2. Chong trung: khach da co lich hom nay (chua huy/xong) -> canh bao, khong tao them
    today = timezone.localdate()
    dup = (customer.appointments.filter(scheduled_at__date=today)
           .exclude(status__in=['cancelled', 'done']).order_by('scheduled_at').first())
    if dup and not data.get('force'):
        lt = timezone.localtime(dup.scheduled_at)
        return Response({
            'duplicate': True,
            'detail': f'Khách đã có lịch hôm nay lúc {lt.strftime("%H:%M")} ({dup.get_status_display()}).',
            'appointment': {'id': dup.id, 'time': lt.strftime('%H:%M'),
                            'status': dup.status, 'status_display': dup.get_status_display()},
        }, status=409)

    # 3. Dich vu: nhieu (M2M) + service FK = cai dau
    svc_ids = list(data.get('services') or [])
    if not svc_ids and data.get('service'):
        svc_ids = [data['service'].id]
    primary = Service.objects.filter(id=svc_ids[0]).first() if svc_ids else data.get('service')

    with transaction.atomic():
        if not created_customer and customer.status in codes_with('lead_status', 'queue'):
            customer.status = 'dat_lich'
            customer.save(update_fields=['status', 'updated_at'])
        appt = Appointment.objects.create(
            customer=customer,
            scheduled_at=data.get('scheduled_at') or timezone.now(),
            service=primary,
            room=data.get('room'),
            notes=data.get('notes', ''),
            booked_by=request.user,
            clinic=request.user.home_clinic,  # Dot 2B: dong dau co so
            status='confirmed' if get_setting('appt.walkin_confirmed', request.user.home_clinic_id) else 'pending',
            is_walkin=True,
            visit_type=data.get('visit_type', 'tu_van'),
        )
        if svc_ids:
            appt.services.set(svc_ids)

    log(request.user, 'appointment.create', appt, summary='Khách vãng lai')
    # 4. Bao Sale chu + CSKH dang cham + Quan ly (KH cua ban vua den)
    notify_event('walkin', f'KH {customer.full_name} vừa đến (walk-in)', people=[customer.sale, customer.cskh],
                 data={'appointment_id': appt.id, 'customer_id': customer.id})

    return Response({
        'customer_created': created_customer,
        'customer_id': customer.id,
        'customer_name': customer.full_name,
        'customer_phone': customer.phone,
        'appointment': AppointmentListSerializer(appt, context={'request': request}).data,
    }, status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def available_staff(request):
    """
    GET /api/appointments/available-staff/?date=YYYY-MM-DD&role=BS
    Trả danh sách nhân sự có ca duyệt (ShiftAssignment status='approved') theo ngày.
    Chỉ LE_TAN / QUAN_LY / CHU_DN được gọi.
    """
    if not can(request.user, 'appointments.reception'):
        return Response({'detail': 'Không có quyền xem danh sách nhân sự.'}, status=403)

    from apps.attendance.models import ShiftAssignment
    from django.contrib.auth import get_user_model
    User = get_user_model()

    date_str = request.query_params.get('date')
    if date_str:
        try:
            from datetime import date as date_type
            query_date = date_type.fromisoformat(date_str)
        except ValueError:
            return Response({'detail': 'date không hợp lệ, dùng định dạng YYYY-MM-DD.'}, status=400)
    else:
        query_date = timezone.localdate()

    qs = ShiftAssignment.objects.filter(date=query_date, status='approved')
    role_filter = request.query_params.get('role')
    if role_filter:
        qs = qs.filter(user__role=role_filter)

    user_ids = qs.values_list('user_id', flat=True).distinct()
    users = User.objects.filter(id__in=user_ids, is_active=True).values('id', 'first_name', 'email', 'role')

    return Response({'date': str(query_date), 'results': list(users)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_sale(request, pk):
    appt, bad = _get(request, pk, 'assign.sale', 'Bạn không có quyền gán Sale.')
    if bad:
        return bad
    sale_id = request.data.get('sale_id')
    if not sale_id:
        return Response({'detail': 'Chưa chọn Sale.'}, status=400)
    from django.contrib.auth import get_user_model
    User = get_user_model()
    sale = User.objects.filter(pk=sale_id, role='SALE').first()
    if not sale:
        return Response({'detail': 'Sale không hợp lệ.'}, status=400)
    with transaction.atomic():
        before = _picture(appt)
        appt.sale = sale
        appt.save(update_fields=['sale'])
        log(request.user, 'appointment.edit', appt, summary='Gán Sale', changes=diff(before, _picture(appt)))
        appt.customer.sale = sale
        appt.customer.save(update_fields=['sale', 'updated_at'])
        # Chi doi cac luot sap toi. Luot da qua giu nguyen Sale: do la lich su va can cu tinh tua
        Appointment.objects.filter(customer=appt.customer, status__in=('pending', 'confirmed'), scheduled_at__date__gte=timezone.localdate()).exclude(pk=appt.pk).update(sale=sale)
    # Gan Sale -> ban thong bao lop 2 ngay cho Sale (khong doi check-out)
    try:
        from apps.contracts.tua_sync import sync_tua_allocations
        sync_tua_allocations(appt, actor=request.user)
    except Exception:
        logger.exception('Chia tua sau khi gan Sale that bai, lich %s', appt.pk)
    return Response(one(appt, request))
