import logging

from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db import transaction
from django.db.models import Q

from .models import Appointment, DayNote
from .serializers import (
    AppointmentListSerializer, AppointmentRangeSerializer, AppointmentCreateSerializer,
    AppointmentUpdateSerializer, WalkInSerializer, AssignRoomSerializer,
    DayNoteSerializer,
)
from apps.quyen.services import appointment_q, can, customer_q, scope
from apps.chat.notifications import notify_event
from apps.accounts.scoping import scope_by_clinic, get_active_clinic, accessible_clinic_ids
from apps.cauhinh.period import bounds, in_period
from apps.cauhinh.services import check_catalog_code, codes_with, get_setting

logger = logging.getLogger(__name__)
RANGE_LIMIT = 1500      # so lich toi da tra ve khi xem ca khoang dai


def _sync_tua(appt, actor):
    """Chia tua. Hong thi bao loi ro + huy ca thao tac, khong luu nua voi."""
    from apps.contracts.tua_sync import sync_tua_allocations
    try:
        sync_tua_allocations(appt, actor=actor)
    except Exception:
        logger.exception('Chia tua that bai, lich hen %s', appt.pk)
        raise ValidationError({'detail': 'Không chia được tua nên chưa lưu gì. Thử lại, vẫn lỗi thì báo kỹ thuật.'})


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
    """GET /api/appointments/today/ — Lịch hẹn hôm nay, một ngày (?date=) hoặc một khoảng (?from=&to=)."""
    if any(bounds(request.query_params)):
        qs = in_period(_appointment_queryset(request.user), request.query_params, 'scheduled_at__date')
        rows = list(qs.select_related(
            'clinic', 'end_reason', 'bs_dieu_tri', 'room__floor', 'treatment_room__floor',
            'customer__tele', 'customer__sale', 'customer__cskh', 'customer__ads',
        ).prefetch_related('services', 'machines', 'tua_allocations', 'customer__services_interest', 'customer__contracts')
            .order_by('-scheduled_at', '-id')[:RANGE_LIMIT])[::-1]     # qua nhieu thi giu cac lich muon nhat
        return Response({'count': qs.count(), 'results': AppointmentRangeSerializer(rows, many=True, context={'request': request}).data})
    date_param = request.query_params.get('date')
    if date_param:
        from datetime import datetime
        try:
            today = datetime.strptime(date_param, '%Y-%m-%d').date()
        except ValueError:
            return Response({'detail': 'date khong hop le, dung YYYY-MM-DD.'}, status=400)
    else:
        today = timezone.localdate()
    # Giu ca cancelled (huy/khong den) de Kanban co cot Da huy/Khong den;
    # frontend tu loai cancelled khoi KPI "Lich hom nay".
    qs = _appointment_queryset(request.user).filter(
        scheduled_at__date=today
    ).order_by('scheduled_at')

    status_filter = request.query_params.get('status')
    if status_filter:
        qs = qs.filter(status=status_filter)

    return Response({
        'date': str(today),
        'count': qs.count(),
        'results': AppointmentListSerializer(qs, many=True, context={'request': request}).data,
    })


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
        old_status = serializer.instance.status
        appt = serializer.save()
        if old_status == 'done' and appt.status != 'done':   # serializer da chan: chi QL/Chu DN
            from apps.audit.services import log
            from apps.contracts.sessions import cancel_sessions
            undone = cancel_sessions(appt, self.request.user, 'Mở lại lượt đã về')
            appt.checked_out_at = None
            appt.save(update_fields=['checked_out_at'])
            log(self.request.user, 'appointment.reopen', appt,
                summary=f'Mở lại lượt đã về, hoàn {undone} buổi',
                changes={'status': [old_status, appt.status]})
        # Sale lan dau tu van (vd walk-in) -> lam CHU khach neu khach CHUA co Sale chu.
        # => khach khong chot thi chinh Sale do cham tiep; khach quay lai -> luong binh thuong.
        if 'sale' in self.request.data and appt.sale_id and not appt.customer.sale_id:
            appt.customer.sale = appt.sale
            appt.customer.save(update_fields=['sale', 'updated_at'])
        # Khach KHONG toi chang dieu tri (chua chot / huy / khong den) -> KHONG duoc co phan dieu tri:
        # xoa phong dieu tri + BS dieu tri + KTV. (Chua chot van GIU phan tu van lam ghi nhan.)
        if appt.status in ('chua_chot', 'cancelled') and (appt.treatment_room_id or appt.bs_dieu_tri_id or appt.ktv_id):
            appt.treatment_room = None
            appt.bs_dieu_tri = None
            appt.ktv = None
            appt.save(update_fields=['treatment_room', 'bs_dieu_tri', 'ktv'])
        # Le tan gan/sua nguoi inline -> BAN THONG BAO LOP 2 NGAY (khong doi check-out).
        # Check-out sau do chi la chot tua thuc te (idempotent).
        # Doi nguoi HOAC doi status -> dong bo tua (sang dieu tri thi tao tua dieu tri;
        # chua chot/huy/khong den -> tu huy tua dieu tri vi chua toi chang dieu tri).
        changed = set(self.request.data.keys()) & {'doctor', 'bs_dieu_tri', 'ktv', 'sale', 'status'}
        if changed:
            _sync_tua(appt, self.request.user)

    def update(self, request, *args, **kwargs):
        # Tra ve FULL data (AppointmentListSerializer) sau update de frontend dong bo dung
        # status_changed_at (dong ho) + moi field hien thi (id, ten, customer_detail...).
        partial = kwargs.pop('partial', False)
        if not can(request.user, 'appointments.update'):
            return Response({'detail': 'Bạn không có quyền sửa lịch hẹn.'}, status=403)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        instance.refresh_from_db()
        return Response(AppointmentListSerializer(instance, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def checkin_view(request, pk):
    """
    POST /api/appointments/{id}/checkin/
    Lễ tân check-in KH đến → status = 'confirmed'.
    """
    if not can(request.user, 'appointments.reception'):
        return Response({'detail': 'Chỉ Lễ tân mới check-in được.'}, status=403)

    appt = Appointment.objects.filter(pk=pk).select_related('customer').first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    if appt.status not in ('pending', 'confirmed'):
        return Response({'detail': f'Không thể check-in khi trạng thái là {appt.get_status_display()}.'}, status=400)

    with transaction.atomic():
        appt.status = 'confirmed'
        appt.notes = (appt.notes + f'\n[Check-in {timezone.now():%H:%M %d/%m/%Y} bởi {request.user.display_name}]').strip()
        appt.save()
        appt.customer.status = 'dat_lich'
        appt.customer.save(update_fields=['status', 'updated_at'])

    notify_event(
        'checkin',
        f'KH {appt.customer.full_name} vừa check-in',
        body=f'Lịch hẹn #{appt.id} — {appt.scheduled_at:%H:%M %d/%m/%Y}',
        data={'appointment_id': appt.id, 'customer_id': appt.customer_id},
    )
    return Response(AppointmentListSerializer(appt, context={'request': request}).data)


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
    if not can(request.user, 'appointments.reception'):
        return Response({'detail': 'Chỉ Lễ tân mới thực hiện được.'}, status=403)

    appt = Appointment.objects.filter(pk=pk).select_related('customer').first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    if appt.status != 'confirmed':
        return Response({'detail': 'Khách chưa xác nhận đến.'}, status=400)

    try:
        appt.visit_type = check_catalog_code('visit_type', request.data.get('visit_type'), appt.visit_type)
    except ValidationError:
        return Response({'detail': 'Loại lượt này không có trong danh mục hoặc đã ngưng dùng.'}, status=400)
    appt.status = 'waiting_treat' if appt.is_treatment else 'waiting_consult'
    appt.save(update_fields=['visit_type', 'status'])

    return Response(AppointmentListSerializer(appt, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def to_treatment(request, pk):
    """
    POST /api/appointments/{id}/to-treatment/
    Sale/Lễ tân chốt liệu trình, chuyển KH từ tư vấn sang chờ điều trị.
    Chỉ gọi được khi status='consulting'.
    → visit_type='dieu_tri', status='waiting_treat', room=None (giải phóng phòng tư vấn).
    """
    if not can(request.user, 'appointments.to_treatment'):
        return Response({'detail': 'Không có quyền thực hiện.'}, status=403)

    appt = Appointment.objects.filter(pk=pk).first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    if appt.status != 'consulting':
        return Response({'detail': 'Chỉ chuyển điều trị khi đang tư vấn.'}, status=400)

    if not appt.is_treatment:
        appt.visit_type = 'dieu_tri'
    appt.status     = 'waiting_treat'
    appt.room       = None   # giải phóng phòng tư vấn
    appt.save(update_fields=['visit_type', 'status', 'room'])

    return Response(AppointmentListSerializer(appt, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirm_tua(request, pk):
    """
    POST /api/appointments/{id}/confirm-tua/
    Xác nhận tua sau điều trị.
    Body: {"via_zalo": true/false}
    """
    if not can(request.user, 'appointments.checkout'):
        return Response({'detail': 'Không có quyền xác nhận tua.'}, status=403)

    appt = Appointment.objects.filter(pk=pk).first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    if appt.status != 'done':
        return Response({'detail': 'Cho khách về (Hoàn thành) trước rồi mới xác nhận tua.'}, status=400)

    via_zalo = request.data.get('via_zalo', False)
    appt.tua_confirmed          = True
    appt.tua_confirmed_via_zalo = via_zalo
    appt.save(update_fields=['tua_confirmed', 'tua_confirmed_via_zalo'])

    return Response(AppointmentListSerializer(appt, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_room(request, pk):
    """
    POST /api/appointments/{id}/assign-room/
    Lễ tân phân phòng: ghi room, doctor, ktv, sale, visit_type.
    Chỉ cho phân khi KH đang trong hàng chờ (waiting_consult / waiting_treat).
    Status tự động: dieu_tri → in_progress; còn lại → consulting.
    """
    if not can(request.user, 'appointments.reception'):
        return Response({'detail': 'Chỉ Lễ tân mới phân phòng được.'}, status=403)

    appt = Appointment.objects.select_related(
        'customer', 'service', 'room', 'booked_by', 'doctor', 'ktv', 'sale'
    ).filter(pk=pk).first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    if appt.status not in ('waiting_consult', 'waiting_treat'):
        return Response({'detail': 'Khách chưa ở hàng chờ. Chỉ phân phòng khi trạng thái là "Chờ tư vấn" hoặc "Chờ điều trị".'}, status=400)

    s = AssignRoomSerializer(appt, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    s.save()
    appt.refresh_from_db()

    notif_data = {'appointment_id': appt.id, 'customer_id': appt.customer_id}
    notif_title = f'Bạn được phân khám KH {appt.customer.full_name}'
    people = [u for u in (appt.doctor, appt.bs_dieu_tri, appt.ktv, appt.sale) if u]
    if people:
        notify_event('room_assigned', notif_title, data=notif_data, people=people,
                     role_title=f'KH {appt.customer.full_name} vừa được phân cho {", ".join(dict.fromkeys(u.display_name for u in people))}')

    return Response(AppointmentListSerializer(appt, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def checkout(request, pk):
    """
    POST /api/appointments/{id}/checkout/
    KH về: set status='done', checked_out_at=now(), room=None (giải phóng phòng).
    Chỉ gọi được khi status in ('consulting', 'in_progress').
    Đổi trạng thái + trừ buổi + chia tua là MỘT việc: hỏng một khâu thì không khâu nào được lưu.
    """
    if not can(request.user, 'appointments.checkout'):
        return Response({'detail': 'Bạn không có quyền cho khách về.'}, status=403)

    appt = Appointment.objects.select_for_update().filter(pk=pk).first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    if appt.status not in ('consulting', 'in_progress'):
        return Response({'detail': f'Không thể cho về khi trạng thái là {appt.get_status_display()}.'}, status=400)

    now = timezone.now()
    appt.status         = 'done'
    appt.checked_out_at = now
    appt.room           = None   # giải phóng phòng
    appt.notes = (appt.notes + f'\n[Khách về {now:%H:%M %d/%m/%Y} — ghi bởi {request.user.display_name}]').strip()
    appt.save(update_fields=['status', 'checked_out_at', 'room', 'notes'])

    from apps.contracts.sessions import record_sessions
    ghi_buoi = record_sessions(appt, request.data.get('course_ids') or appt.treatment_course_ids,
                               date=timezone.localdate(now), actor=request.user)
    _sync_tua(appt, request.user)

    data = AppointmentListSerializer(appt, context={'request': request}).data
    data['ghi_buoi'] = ghi_buoi
    return Response(data)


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
    if not can(request.user, 'assign.sale'):
        return Response({'detail': 'Bạn không có quyền gán Sale.'}, status=403)
    appt = Appointment.objects.filter(pk=pk).select_related('customer').first()
    if not appt:
        return Response({'detail': 'Không tìm thấy lịch hẹn.'}, status=404)
    sale_id = request.data.get('sale_id')
    if not sale_id:
        return Response({'detail': 'Chưa chọn Sale.'}, status=400)
    from django.contrib.auth import get_user_model
    User = get_user_model()
    sale = User.objects.filter(pk=sale_id, role='SALE').first()
    if not sale:
        return Response({'detail': 'Sale không hợp lệ.'}, status=400)
    with transaction.atomic():
        appt.sale = sale
        appt.save(update_fields=['sale'])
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
    return Response(AppointmentListSerializer(appt, context={'request': request}).data)
