import logging
from decimal import Decimal

from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db import transaction
from django.db.models import Q
from django.contrib.auth import get_user_model

from apps.duyet.services import can_approve, current_step, notify, sign, signed_by, start
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.period import in_period
from apps.customers.pagination import CustomerPagination
from apps.quyen.services import can
from apps.quyen.views import needs
from .models import WorkShift, ShiftAssignment, AttendanceRecord, LeaveCancel, LeaveRequest
from .pagination import ShiftAssignmentPagination
from .serializers import (
    WorkShiftSerializer, ShiftAssignmentSerializer, ShiftAssignmentCreateSerializer,
    AttendanceRecordSerializer, ManualAttendanceSerializer, ZKTecoSyncSerializer,
    LeaveRequestSerializer, LeaveApproveSerializer,
)

User = get_user_model()
SHIFT_FIELDS = ('title', 'start_time', 'end_time', 'allowed_late_minutes', 'is_active')

def _notify_next(obj, notif_type, title, body, data):
    """Bao nguoi duyet buoc dang cho."""
    step = current_step(obj, 'leave')
    if step:
        notify('leave', step['role'], obj.user, obj.clinic_id, notif_type, title, body, data)


def _who(user):
    return user.get_full_name() or user.email


DEPARTMENT_GROUPS = {
    'Tele': ['TELE', 'LEAD_TELE'],
    'Sale': ['SALE', 'LEAD_SALE'],
    'CSKH': ['CSKH', 'LEAD_CSKH'],
    'MKT': ['MKT', 'LEAD_MKT'],
    'Trực page': ['TRUC_PAGE', 'LEAD_TRUC_PAGE'],
    'Seeding': ['SEEDING', 'LEAD_SEEDING'],
    'Y tế': ['BS', 'KTV'],
    'Lễ tân': ['LE_TAN'],
    'Kế toán': ['KE_TOAN'],
    'Thu ngân': ['THU_NGAN'],
    'Ban quản lý': ['QUAN_LY', 'CHU_DN'],
    'Khác': ['KHAC'],
}


def _user_department(user):
    for dept, roles in DEPARTMENT_GROUPS.items():
        if user.role in roles:
            return dept
    return None


def _department_roles(dept):
    return DEPARTMENT_GROUPS.get(dept, [])


def _is_hr(user):
    return can(user, 'attendance.manage')


# ─── Ca làm việc ──────────────────────────────────────────────────────────────

class ShiftListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/attendance/shifts/  — tất cả ca (mọi nhân viên xem được)
    POST /api/attendance/shifts/  — tạo ca mới (KE_TOAN / QUAN_LY)
    """
    permission_classes = [IsAuthenticated]
    queryset = WorkShift.objects.all()
    serializer_class = WorkShiftSerializer

    def create(self, request, *args, **kwargs):
        if not _is_hr(request.user):
            return Response({'detail': 'Không có quyền tạo ca.'}, status=403)
        return super().create(request, *args, **kwargs)


class ShiftDetailView(generics.UpdateAPIView):
    """PATCH /api/attendance/shifts/{id}/ — sửa giờ, tên, ngưng dùng. Không xoá: ca đã xếp còn trỏ tới."""
    permission_classes = [IsAuthenticated, needs('attendance.manage')]
    queryset = WorkShift.objects.all()
    serializer_class = WorkShiftSerializer

    @transaction.atomic
    def perform_update(self, serializer):
        before = snapshot(serializer.instance, SHIFT_FIELDS)
        shift = serializer.save()
        changes = diff(before, snapshot(shift, SHIFT_FIELDS))
        if changes:
            log(self.request.user, 'shift.update', shift, summary=shift.title, changes=changes)


class ShiftAssignmentListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/attendance/shift-assignments/  — phân ca (KE_TOAN/QUAN_LY xem tất, nhân viên xem của mình)
    POST /api/attendance/shift-assignments/  — phân ca (KE_TOAN / QUAN_LY)
    """
    permission_classes = [IsAuthenticated]
    pagination_class = ShiftAssignmentPagination

    def get_serializer_class(self):
        return ShiftAssignmentCreateSerializer if self.request.method == 'POST' else ShiftAssignmentSerializer

    def get_queryset(self):
        qs = ShiftAssignment.objects.select_related('user', 'shift')
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        user = self.request.user
        if not can(user, 'attendance.read_all'):
            if not _is_hr(user):
                own_ids = set(qs.filter(user=user).values_list('id', flat=True))
                approvable_ids = {
                    a.id for a in qs.exclude(user=user)
                    if can_approve(user, a, 'leave') or signed_by(user, a)
                }
                qs = qs.filter(id__in=own_ids | approvable_ids)
        user_id = self.request.query_params.get('user_id')
        if user_id and _is_hr(self.request.user):
            qs = qs.filter(user_id=user_id)
        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')
        if date_from:
            qs = qs.filter(date__gte=date_from)
        if date_to:
            qs = qs.filter(date__lte=date_to)
        return qs.order_by('-date', '-shift__start_time')

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx

    def perform_create(self, serializer):
        with transaction.atomic():
            assignment = serializer.save(user=self.request.user)
            start(assignment, 'leave')
            if not assignment.steps:          # khong can ai duyet
                assignment.status = 'approved'
                assignment.approved_at = timezone.now()
            assignment.save()
            _notify_next(assignment, 'shift_pending', f'Đăng ký ca mới từ {_who(assignment.user)}',
                         f'{assignment.shift} · {assignment.date}', {'shift_assignment_id': assignment.id})


# ─── Chấm công ────────────────────────────────────────────────────────────────

def _compute_status(check_in, check_out, shift):
    """Tính trạng thái và số phút muộn/về sớm dựa vào ca làm việc."""
    late_minutes = 0
    early_minutes = 0
    sts = 'on_time'

    if check_in and shift:
        from datetime import datetime, timedelta
        allowed = (
            datetime.combine(datetime.today(), shift.start_time)
            + timedelta(minutes=shift.allowed_late_minutes)
        ).time()
        if check_in > allowed:
            delta = datetime.combine(datetime.today(), check_in) - datetime.combine(datetime.today(), shift.start_time)
            late_minutes = int(delta.total_seconds() // 60)
            sts = 'late'

    if check_out and shift:
        from datetime import datetime
        if check_out < shift.end_time:
            delta = datetime.combine(datetime.today(), shift.end_time) - datetime.combine(datetime.today(), check_out)
            early_minutes = int(delta.total_seconds() // 60)
            sts = 'early'

    return sts, late_minutes, early_minutes


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def today_attendance(request):
    """
    GET /api/attendance/today/
    KE_TOAN/QUAN_LY → tất cả nhân viên hôm nay.
    Nhân viên thường → chỉ của mình.
    """
    today = timezone.now().date()
    qs = AttendanceRecord.objects.filter(date=today).select_related('user')
    if not _is_hr(request.user):
        qs = qs.filter(user=request.user)
    return Response(AttendanceRecordSerializer(qs, many=True).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def monthly_attendance(request):
    """
    GET /api/attendance/monthly/?year=2026&month=5&user_id=3
    user_id chỉ HR mới truyền được; nhân viên thường → chỉ xem của mình.
    """
    try:
        year = int(request.query_params.get('year', timezone.now().year))
        month = int(request.query_params.get('month', timezone.now().month))
    except ValueError:
        return Response({'detail': 'year/month không hợp lệ.'}, status=400)

    qs = AttendanceRecord.objects.filter(date__year=year, date__month=month).select_related('user')

    if _is_hr(request.user):
        user_id = request.query_params.get('user_id')
        if user_id:
            qs = qs.filter(user_id=user_id)
    else:
        qs = qs.filter(user=request.user)

    records = AttendanceRecordSerializer(qs, many=True).data
    summary = {
        'year': year,
        'month': month,
        'total_days': qs.count(),
        'on_time': qs.filter(status='on_time').count(),
        'late': qs.filter(status='late').count(),
        'early': qs.filter(status='early').count(),
        'absent': qs.filter(status='absent').count(),
        'leave': qs.filter(status='leave').count(),
        'records': records,
    }
    return Response(summary)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def sync_zkteco(request):
    """
    POST /api/attendance/sync/
    Nhận dữ liệu từ ZKTeco middleware và lưu vào DB.
    Chỉ KE_TOAN / QUAN_LY mới gọi được (hoặc service account).
    Body: {"records": [{"employee_id": "EMP001", "timestamp": "2026-05-29T08:05:00"}]}
    employee_id phải khớp với User.username hoặc User.employee_id nếu có.
    """
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền đồng bộ chấm công.'}, status=403)

    s = ZKTecoSyncSerializer(data=request.data)
    if not s.is_valid():
        return Response(s.errors, status=400)

    from datetime import datetime
    results = {'created': 0, 'updated': 0, 'errors': []}

    with transaction.atomic():
        for rec in s.validated_data['records']:
            emp_id = rec['employee_id']
            try:
                ts = datetime.fromisoformat(rec['timestamp'])
            except (ValueError, TypeError):
                results['errors'].append({'employee_id': emp_id, 'error': 'timestamp không hợp lệ'})
                continue

            user = User.objects.filter(username=emp_id, is_active=True).first()
            if not user:
                results['errors'].append({'employee_id': emp_id, 'error': 'Không tìm thấy nhân viên'})
                continue

            date = ts.date()
            time_val = ts.time()

            # Lấy ca của nhân viên hôm đó (nếu có)
            assignment = ShiftAssignment.objects.filter(user=user, date=date).select_related('shift').first()
            shift = assignment.shift if assignment else None

            record, created = AttendanceRecord.objects.get_or_create(
                user=user, date=date,
                defaults={'check_in': time_val, 'status': 'on_time', 'source': 'machine'},
            )
            if created:
                # Lần chấm đầu tiên = check_in
                sts, late_min, _ = _compute_status(time_val, None, shift)
                record.status = sts
                record.late_minutes = late_min
                record.save(update_fields=['status', 'late_minutes'])
                results['created'] += 1
            else:
                # Lần chấm thứ hai trở đi = check_out (nếu sau check_in)
                if record.check_in and time_val > record.check_in:
                    sts, late_min, early_min = _compute_status(record.check_in, time_val, shift)
                    record.check_out = time_val
                    record.status = sts
                    record.late_minutes = late_min
                    record.early_minutes = early_min
                    record.save(update_fields=['check_out', 'status', 'late_minutes', 'early_minutes'])
                    results['updated'] += 1

    return Response(results)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def manual_attendance(request):
    """
    POST /api/attendance/manual/
    KE_TOAN / QUAN_LY nhập tay chấm công cho nhân viên.
    """
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền nhập tay chấm công.'}, status=403)

    s = ManualAttendanceSerializer(data=request.data)
    if not s.is_valid():
        return Response(s.errors, status=400)

    d = s.validated_data
    user = User.objects.get(id=d['user_id'])

    record, _ = AttendanceRecord.objects.update_or_create(
        user=user, date=d['date'],
        defaults={
            'check_in': d.get('check_in'),
            'check_out': d.get('check_out'),
            'status': d['status'],
            'source': 'manual',
            'manual_reason': d['manual_reason'],
        },
    )
    return Response(AttendanceRecordSerializer(record).data, status=status.HTTP_200_OK)


# ─── Nghỉ phép ────────────────────────────────────────────────────────────────

class LeaveRequestListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/attendance/leaves/  — nhân viên xem của mình + những đơn mình được duyệt
    POST /api/attendance/leaves/  — nhân viên đăng ký nghỉ phép
    """
    permission_classes = [IsAuthenticated]
    serializer_class = LeaveRequestSerializer
    pagination_class = CustomerPagination      # nhan ?page_size=, truoc day chi tra 20 don

    def get_queryset(self):
        user = self.request.user
        qs = LeaveRequest.objects.select_related('user', 'approved_by')
        qs = in_period(qs, self.request.query_params, 'start_date', keep=Q(status='pending'), end_field='end_date')
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        # QUAN_LY/CHU_DN see everything; others see own + approvable
        if can(user, 'attendance.read_all'):
            return qs
        own_ids = set(qs.filter(user=user).values_list('id', flat=True))
        approvable_ids = {
            leave.id for leave in qs.exclude(user=user)
            if can_approve(user, leave, 'leave') or signed_by(user, leave)
        }
        return qs.filter(id__in=own_ids | approvable_ids)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx

    def perform_create(self, serializer):
        with transaction.atomic():
            _submit_leave(serializer.save(), 'Đơn nghỉ mới từ')


def _submit_leave(leave, title):
    """Chup so ngay phep, cac buoc duyet va bao nguoi duyet dau tien. Khong can ai duyet thi thong qua luon."""
    from .off import leave_days
    leave.clinic_id = _clinic(leave.user, leave.clinic_id)
    days, leave.skipped = leave_days(leave.user, leave.start_date, leave.end_date, leave.duration_type)
    if days == 0:
        raise ValidationError({'detail': 'Những ngày này đã nghỉ sẵn, không cần gửi đơn.'})
    leave.days = None if days is None else Decimal(str(days))
    start(leave, 'leave')
    if leave.steps:
        leave.save()
        _notify_next(leave, 'leave_pending', f'{title} {_who(leave.user)}',
                     f'{leave.get_leave_type_display()} · {leave.start_date} → {leave.end_date}', {'leave_id': leave.id})
    else:
        _finish_leave(leave, None)


def _finish_leave(leave, user):
    """Duyet xong: xoa ca trung, ghi cong "nghi phep" cho tung ngay."""
    from datetime import timedelta
    leave.status = 'approved'
    leave.approved_by = user
    leave.approved_at = timezone.now()
    leave.save()
    _delete_overlapping_shifts(leave)
    if leave.duration_type == 'hourly' and leave.start_time and leave.end_time:
        note = f'Nghỉ phép theo giờ {leave.start_time:%H:%M}-{leave.end_time:%H:%M}'
    else:
        note = {'half_morning': 'Nghỉ phép nửa ngày sáng', 'half_afternoon': 'Nghỉ phép nửa ngày chiều'}.get(
            leave.duration_type, f'Nghỉ phép: {leave.get_leave_type_display()}')
    day = leave.start_date
    while day <= leave.end_date:
        AttendanceRecord.objects.get_or_create(
            user=leave.user, date=day, defaults={'status': 'leave', 'source': 'manual', 'manual_reason': note})
        day += timedelta(days=1)
    _move_tasks(leave, user)


def _move_tasks(leave, user):
    """Viec Marketing co han trung ngay nghi thi xep lai. Loi phan nay khong lam hong viec duyet don."""
    from apps.cauhinh.services import get_setting
    if not (get_setting('work.leave_off') and get_setting('mkt.holiday')):
        return
    from apps.marketing.flow import avoid_off
    try:
        with transaction.atomic():
            avoid_off([leave.user_id], leave.start_date, leave.end_date, user or leave.user)
    except Exception:
        logging.getLogger(__name__).exception('Xep lai han viec khi duyet nghi that bai')


def _delete_overlapping_shifts(leave):
    """Xóa các ShiftAssignment trùng khung giờ với đơn nghỉ phép đã duyệt."""
    from datetime import time, timedelta

    try:
        duration = leave.duration_type
        if duration == 'half_morning':
            nghi_start, nghi_end = time(0, 0), time(12, 0)
        elif duration == 'half_afternoon':
            nghi_start, nghi_end = time(12, 0), time(23, 59)
        elif duration == 'hourly':
            if leave.start_time and leave.end_time:
                nghi_start, nghi_end = leave.start_time, leave.end_time
            else:
                nghi_start, nghi_end = time(0, 0), time(23, 59)
        else:
            nghi_start, nghi_end = time(0, 0), time(23, 59)

        current = leave.start_date
        while current <= leave.end_date:
            assignments = ShiftAssignment.objects.filter(user=leave.user, date=current).select_related('shift')
            for a in assignments:
                if a.shift.start_time < nghi_end and a.shift.end_time > nghi_start:
                    a.delete()
            current += timedelta(days=1)
    except Exception:
        pass


def _my_leave(request, pk):
    """Khoá đơn của mình. Trả (đơn, lỗi)."""
    leave = LeaveRequest.objects.select_for_update(of=('self',)).filter(pk=pk).select_related('user').first()
    if not leave:
        return None, Response({'detail': 'Không tìm thấy đơn nghỉ phép.'}, status=404)
    if leave.user_id != request.user.id:
        return None, Response({'detail': 'Chỉ người gửi sửa, rút hoặc xin huỷ được đơn này.'}, status=403)
    return leave, None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def resubmit_leave(request, pk):
    """Người gửi sửa đơn đang chờ mà chưa ai duyệt, hoặc đơn bị từ chối, rồi gửi lại từ đầu luồng duyệt."""
    leave, bad = _my_leave(request, pk)
    if bad:
        return bad
    if leave.status not in ('pending', 'rejected') or (leave.status == 'pending' and any(x['status'] == 'duyet' for x in leave.steps)):
        return Response({'detail': 'Đơn đã có người duyệt nên không sửa được. Rút đơn rồi gửi đơn mới.'}, status=400)
    s = LeaveRequestSerializer(leave, data=request.data, partial=True, context={'request': request})
    s.is_valid(raise_exception=True)
    again = leave.status == 'rejected'
    leave = s.save()
    leave.status, leave.reject_reason, leave.approved_by, leave.approved_at = 'pending', '', None, None
    _submit_leave(leave, 'Đơn nghỉ sửa và gửi lại từ' if again else 'Đơn nghỉ vừa sửa của')
    return Response(LeaveRequestSerializer(leave, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def withdraw_leave(request, pk):
    leave, bad = _my_leave(request, pk)
    if bad:
        return bad
    if leave.status != 'pending':
        return Response({'detail': 'Chỉ rút được đơn đang chờ duyệt.'}, status=400)
    leave.status = 'withdrawn'
    leave.save(update_fields=['status'])
    log(request.user, 'leave.withdraw', leave, summary=f'Rút đơn nghỉ {leave.start_date:%d/%m/%Y}')
    return Response(LeaveRequestSerializer(leave, context={'request': request}).data)


# ---- xin huỷ đơn nghỉ đã duyệt ----
@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def cancel_leave(request, pk):
    """{reason}. Gửi xin huỷ; người giữ quyền duyệt nghỉ xác nhận xong mới tính là đi làm lại."""
    leave, bad = _my_leave(request, pk)
    if bad:
        return bad
    reason = ' '.join(str(request.data.get('reason') or '').split())[:300]
    if leave.status != 'approved' or leave.start_date <= timezone.localdate():
        return Response({'detail': 'Chỉ xin huỷ được đơn đã duyệt và chưa tới ngày nghỉ.'}, status=400)
    if not reason:
        return Response({'detail': 'Ghi lý do huỷ.'}, status=400)
    if leave.cancels.filter(status='pending').exists():
        return Response({'detail': 'Đơn này đang chờ xác nhận huỷ.'}, status=400)
    c = LeaveCancel(leave=leave, user=leave.user, clinic=leave.clinic, reason=reason)
    start(c, 'leave')
    c.save()
    if c.steps:
        _notify_next(c, 'leave_pending', f'{_who(c.user)} xin huỷ nghỉ', f'{leave.start_date:%d/%m} đến {leave.end_date:%d/%m/%Y}. {reason}', {'leave_id': leave.id})
    else:
        _finish_cancel(c, request.user)
    return Response({'ok': True}, status=201)


def _finish_cancel(c, user):
    c.status, c.approved_by, c.approved_at = 'approved', user, timezone.now()
    c.save()
    leave = c.leave
    leave.status = 'cancelled'
    leave.save(update_fields=['status'])
    AttendanceRecord.objects.filter(user=leave.user, date__range=(leave.start_date, leave.end_date), status='leave', source='manual', check_in__isnull=True).delete()
    log(user, 'leave.cancel', leave, summary=f'Huỷ đơn nghỉ {leave.start_date:%d/%m/%Y} của {_who(leave.user)}', reason=c.reason)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def answer_cancel(request, pk):
    """{action: approve | reject | withdraw, reason}"""
    c = LeaveCancel.objects.select_for_update(of=('self',)).select_related('user', 'leave').filter(pk=pk).first()
    if c and request.data.get('action') == 'withdraw':
        if c.user_id != request.user.id or c.status != 'pending':
            return Response({'detail': 'Không rút được yêu cầu này.'}, status=400)
        c.status = 'withdrawn'
        c.save(update_fields=['status'])
        return Response({'ok': True})
    s = LeaveApproveSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    ok, reason = s.validated_data['action'] == 'approve', s.validated_data.get('reason', '')
    blocked = _check_sign(request.user, c, 'yêu cầu huỷ nghỉ')
    if blocked:
        return blocked
    done, days = sign(c, 'leave', request.user, ok, reason), f'{c.leave.start_date:%d/%m} đến {c.leave.end_date:%d/%m/%Y}'
    if done and ok:
        _finish_cancel(c, request.user)
    elif done:
        _reject(c, request.user, reason)
    else:
        c.save(update_fields=['steps'])
        _notify_next(c, 'leave_pending', f'{_who(c.user)} xin huỷ nghỉ, chờ bạn duyệt', days, {'leave_id': c.leave_id})
    if done:
        _tell(c.user, ok, 'Xin huỷ nghỉ', days, reason, {'leave_id': c.leave_id, 'mine': True})
    return Response({'ok': True})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_leave(request, pk):
    """
    POST /api/attendance/leaves/{id}/approve/
    Người giữ bước hiện tại (Cài đặt > Luồng duyệt) duyệt hoặc từ chối.
    Body: {"action": "approve" | "reject", "reason": "..."}
    """
    s = LeaveApproveSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    ok, reason = s.validated_data['action'] == 'approve', s.validated_data.get('reason', '')
    with transaction.atomic():
        leave = LeaveRequest.objects.select_for_update(of=('self',)).filter(pk=pk).select_related('user').first()
        blocked = _check_sign(request.user, leave, 'đơn nghỉ phép')
        if blocked:
            return blocked
        done = sign(leave, 'leave', request.user, ok, reason)
        if done and ok:
            _finish_leave(leave, request.user)
        elif done:
            _reject(leave, request.user, reason)
        else:
            leave.save(update_fields=['steps'])
            _notify_next(leave, 'leave_pending', f'Đơn nghỉ của {_who(leave.user)} chờ bạn duyệt',
                         f'{leave.get_leave_type_display()} · {leave.start_date} → {leave.end_date}', {'leave_id': leave.id})
        if done:
            _tell(leave.user, ok, 'Đơn nghỉ phép', f'{leave.start_date:%d/%m} đến {leave.end_date:%d/%m/%Y}', reason, {'leave_id': leave.id, 'mine': True})
    return Response(LeaveRequestSerializer(leave, context={'request': request}).data)


def _check_sign(user, obj, name):
    if not obj:
        return Response({'detail': f'Không tìm thấy {name}.'}, status=404)
    if obj.status != 'pending':
        return Response({'detail': f'Phiếu đã ở trạng thái {obj.get_status_display()}, không xử lý lại được.'}, status=400)
    if not can_approve(user, obj, 'leave'):
        step = current_step(obj, 'leave')
        return Response({'detail': f'Bước này do {step["label"]} duyệt.' if user.id != obj.user_id else 'Không tự duyệt phiếu của mình được.'}, status=403)


def _reject(obj, user, reason):
    obj.status = 'rejected'
    obj.approved_by = user
    obj.approved_at = timezone.now()
    obj.reject_reason = reason
    obj.save()


def _tell(user, ok, name, body, reason, data):
    """Bao ket qua cho nguoi de xuat."""
    from apps.chat.notifications import send_notification
    args = ('general', f'{name} được duyệt', body) if ok else ('absence_alert', f'{name} bị từ chối', reason)
    transaction.on_commit(lambda: send_notification(user, *args, data=data), robust=True)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_shift(request, pk):
    """
    POST /api/attendance/shift-assignments/{id}/approve/
    Lead/quản lý duyệt hoặc từ chối đơn đăng ký ca.
    Body: {"action": "approve" | "reject", "reason": "..."}
    """
    s = LeaveApproveSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    ok, reason = s.validated_data['action'] == 'approve', s.validated_data.get('reason', '')
    with transaction.atomic():
        a = ShiftAssignment.objects.select_for_update(of=('self',)).filter(pk=pk).select_related('user', 'shift').first()
        blocked = _check_sign(request.user, a, 'đơn đăng ký ca')
        if blocked:
            return blocked
        done = sign(a, 'leave', request.user, ok, reason)
        if done and ok:
            a.status, a.approved_by, a.approved_at = 'approved', request.user, timezone.now()
            a.save()
        elif done:
            _reject(a, request.user, reason)
        else:
            a.save(update_fields=['steps'])
            _notify_next(a, 'shift_pending', f'Đăng ký ca của {_who(a.user)} chờ bạn duyệt', f'{a.shift} · {a.date}',
                         {'shift_assignment_id': a.id})
        if done:
            _tell(a.user, ok, 'Đăng ký ca', f'{a.shift} · {a.date}', reason, {'shift_assignment_id': a.id})
    return Response(ShiftAssignmentSerializer(a, context={'request': request}).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def department_week_shifts(request):
    """
    GET /api/attendance/shift-assignments/department-week/?week_start=YYYY-MM-DD&department=...
    Trả lịch ca làm việc của một phòng trong 7 ngày kể từ week_start.
    QUAN_LY/CHU_DN có thể truyền department để xem phòng khác; còn lại chỉ xem phòng của mình.
    """
    from datetime import datetime, timedelta

    week_start_str = request.query_params.get('week_start')
    if not week_start_str:
        return Response({'detail': 'week_start không hợp lệ'}, status=400)
    try:
        week_start = datetime.strptime(week_start_str, '%Y-%m-%d').date()
    except ValueError:
        return Response({'detail': 'week_start không hợp lệ'}, status=400)
    week_end = week_start + timedelta(days=6)

    department = request.query_params.get('department')
    if can(request.user, 'attendance.read_all') and department:
        if department not in DEPARTMENT_GROUPS:
            return Response({'detail': 'department không hợp lệ'}, status=400)
        dept = department
    else:
        dept = _user_department(request.user)
        if dept is None:
            return Response({'department': None, 'week_start': str(week_start), 'assignments': []})

    roles = _department_roles(dept)
    qs = ShiftAssignment.objects.filter(
        user__role__in=roles, date__gte=week_start, date__lte=week_end,
    ).select_related('user', 'shift', 'approved_by')

    serializer = ShiftAssignmentSerializer(qs, many=True, context={'request': request})
    return Response({'department': dept, 'week_start': str(week_start), 'assignments': serializer.data})


# ─── Đăng ký nhiều ca trong một đơn ───────────────────────────────────────────

def batch_q(gid):
    """Các ca của một đơn. Ca gửi từ trước khi có đơn nhiều ca thì mỗi ca là một đơn."""
    return Q(batch=gid) | Q(pk=gid, batch__isnull=True)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def shift_batch(request):
    """{clinic, items: [{shift, date}], batch?}. batch: sửa đơn cũ của mình (chưa ai duyệt hoặc bị từ chối)."""
    from django.utils.dateparse import parse_date

    from .off import OffDays
    d, user = request.data, request.user
    items, gid = d.get('items'), d.get('batch')
    if not isinstance(items, list) or not 1 <= len(items) <= 60:
        raise ValidationError({'detail': 'Chọn ít nhất một ca.'})
    old = list(ShiftAssignment.objects.select_for_update().filter(batch_q(gid), user=user)) if isinstance(gid, int) else []
    if gid and not old:
        return Response({'detail': 'Không tìm thấy đơn đăng ký ca.'}, status=404)
    if any(a.status not in ('pending', 'rejected') or (a.status == 'pending' and any(x['status'] == 'duyet' for x in a.steps)) for a in old):
        raise ValidationError({'detail': 'Đơn đã có người duyệt nên không sửa được.'})
    shifts, off, seen = {s.pk: s for s in WorkShift.objects.filter(is_active=True)}, OffDays(leaves=True), set()
    for x in items:
        day, shift = parse_date(str(x.get('date') or '')) if isinstance(x, dict) else None, shifts.get(x.get('shift')) if isinstance(x, dict) else None
        if day is None or shift is None:
            raise ValidationError({'detail': 'Có ca không hợp lệ hoặc đã ngưng dùng. Tải lại để xem.'})
        if day < timezone.localdate():
            raise ValidationError({'detail': f'Ngày {day:%d/%m} đã qua.'})
        if (day, shift.pk) in seen:
            continue
        part, row = off.common(user.pk, day)
        if part == 'ca' or any(v.duration_type == 'full_day' for v in off.leave(user.pk, day)):
            raise ValidationError({'detail': f'Ngày {day:%d/%m} bạn đang nghỉ{f" ({row.name})" if row and part else ""}.'})
        seen.add((day, shift.pk))
    ShiftAssignment.objects.filter(pk__in=[a.pk for a in old]).delete()
    for day, sid in seen:                                         # ca từng bị từ chối, đã rút thì được đăng ký lại
        ShiftAssignment.objects.filter(user=user, date=day, shift_id=sid, status__in=('rejected', 'withdrawn')).delete()
        if ShiftAssignment.objects.filter(user=user, date=day, shift_id=sid).exists():
            raise ValidationError({'detail': f'Bạn đã có ca {shifts[sid].title} ngày {day:%d/%m}.'})
    rows, first = [], old and (old[0].batch or old[0].pk) or None         # sửa đơn thì giữ mã cũ
    for day, sid in sorted(seen):
        a = ShiftAssignment(user=user, clinic_id=_clinic(user, d.get('clinic')), shift=shifts[sid], date=day)
        start(a, 'leave')
        if not a.steps:
            a.status, a.approved_at = 'approved', timezone.now()
        a.save()
        first = first or a.pk
        rows.append(a)
    ShiftAssignment.objects.filter(pk__in=[a.pk for a in rows]).update(batch=first)
    _notify_next(rows[0], 'shift_pending', f'{_who(user)} đăng ký {len(rows)} ca', ', '.join(f'{a.shift.title} {a.date:%d/%m}' for a in rows[:6]), {'shift_batch': first})
    return Response({'batch': first, 'count': len(rows)}, status=201)


def _clinic(user, raw):
    from apps.accounts.scoping import accessible_clinic_ids
    if raw in (None, ''):
        return user.home_clinic_id
    allowed = accessible_clinic_ids(user)
    if not str(raw).isdigit() or (allowed is not None and int(raw) not in {*allowed, user.home_clinic_id}):
        raise ValidationError({'detail': 'Cơ sở ngoài phạm vi của bạn.'})
    return int(raw)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def answer_batch(request, gid):
    """{action: approve | reject | withdraw, reason} cho cả đơn."""
    rows = list(ShiftAssignment.objects.select_for_update(of=('self',)).filter(batch_q(gid), status='pending').select_related('user', 'shift').order_by('date'))
    if not rows:
        return Response({'detail': 'Đơn này không còn chờ duyệt.'}, status=400)
    if request.data.get('action') == 'withdraw':
        if rows[0].user_id != request.user.id:
            return Response({'detail': 'Chỉ người gửi rút được đơn.'}, status=403)
        ShiftAssignment.objects.filter(pk__in=[a.pk for a in rows]).update(status='withdrawn')
        return Response({'ok': True})
    s = LeaveApproveSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    ok, reason, done = s.validated_data['action'] == 'approve', s.validated_data.get('reason', ''), False
    for a in rows:
        blocked = _check_sign(request.user, a, 'đơn đăng ký ca')
        if blocked:
            return blocked
    for a in rows:
        done = sign(a, 'leave', request.user, ok, reason)
        if done and ok:
            a.status, a.approved_by, a.approved_at = 'approved', request.user, timezone.now()
            a.save()
        elif done:
            _reject(a, request.user, reason)
        else:
            a.save(update_fields=['steps'])
    text = ', '.join(f'{a.shift.title} {a.date:%d/%m}' for a in rows[:6])
    if done:
        _tell(rows[0].user, ok, 'Đăng ký ca', text, reason, {'shift_batch': gid, 'mine': True})
    else:
        _notify_next(rows[0], 'shift_pending', f'Đăng ký ca của {_who(rows[0].user)} chờ bạn duyệt', text, {'shift_batch': gid})
    return Response({'ok': True})
