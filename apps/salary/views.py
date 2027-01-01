from decimal import Decimal
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db import transaction
from django.db.models import Sum

from apps.audit.services import diff, log, snapshot
from apps.cauhinh.period import in_period
from apps.cauhinh.services import get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can
from apps.quyen.views import needs
from . import rules
from .models import SalaryConfig, MonthlySalary, CommissionRate, COMMISSION_ROLE_CHOICES
from .serializers import (
    SalaryConfigSerializer, MonthlySalarySerializer,
    SalaryCalculateSerializer, SalaryApproveSerializer,
    CommissionRateSerializer,
)

# Vai tro an hoa hong qua ContractCredit (acquisition) thay vi nguoi_ban
ACQUISITION_ROLES = frozenset(['TELE', 'LEAD_TELE', 'MKT', 'LEAD_MKT', 'TRUC_PAGE', 'LEAD_TRUC_PAGE', 'SEEDING', 'LEAD_SEEDING'])
ROLE_TO_CREDIT = {
    'TELE': 'TELE', 'LEAD_TELE': 'TELE',
    'MKT': 'ADS', 'LEAD_MKT': 'ADS',
    'TRUC_PAGE': 'TRUC_PAGE', 'LEAD_TRUC_PAGE': 'TRUC_PAGE',
    'SEEDING': 'SEEDING', 'LEAD_SEEDING': 'SEEDING',
}


def _is_hr(user):
    return can(user, 'salary.manage')


def _log_change(user, action, obj, before, fields, summary):
    changes = diff(before, snapshot(obj, fields))
    if changes:
        log(user, action, obj, summary=summary, changes=changes)


# ─── Helpers tinh P3 (Performance) ────────────────────────────────────────────

def _thuc_thu_thang(contract, year, month):
    """Thuc thu cua 1 HD phat sinh trong thang (neo theo Payment.received_at, chi tinh phieu da xac nhan)."""
    total = 0
    for p in contract.payments.filter(received_at__year=year, received_at__month=month,
                                       verify_status='da_xac_nhan'):
        total += p.settled_total
    return total


def _is_first_contract(contract):
    """HD dau tien cua khach (de Tele chi an hoa hong HD dau)."""
    from apps.contracts.models import Contract
    first = Contract.objects.filter(
        customer_id=contract.customer_id, approval_status='approved', is_deleted=False,
    ).order_by('created_at', 'id').first()
    return bool(first and first.id == contract.id)


def _commission_for(user, year, month):
    """Hoa hong P3 theo thuc thu trong thang x rate vai tro (upsale rate rieng).
    - Acquisition (tele/mkt/page): theo ContractCredit (Tele chi HD dau).
    - Con lai (sale/cskh/bs/ktv): theo nguoi_ban."""
    from apps.contracts.models import Contract, ContractCredit
    rate = CommissionRate.objects.filter(role=user.role).first()
    if not rate:
        return Decimal('0')
    pct = float(rate.percent)
    pct_up = float(rate.percent_upsale)
    total = 0.0

    if user.role in ACQUISITION_ROLES:
        credit_role = ROLE_TO_CREDIT.get(user.role)
        credits = ContractCredit.objects.filter(
            user=user, role=credit_role,
            contract__approval_status='approved', contract__is_deleted=False,
        ).select_related('contract')
        for cr in credits:
            c = cr.contract
            if credit_role == 'TELE' and get_setting('comm.tele_first_only') and not _is_first_contract(c):
                continue
            tt = _thuc_thu_thang(c, year, month)
            if tt <= 0:
                continue
            r = pct_up if c.sale_round == 'upsale' else pct
            total += float(tt) * r / 100
    else:
        contracts = Contract.objects.filter(
            nguoi_ban=user, approval_status='approved', is_deleted=False,
        )
        for c in contracts:
            tt = _thuc_thu_thang(c, year, month)
            if tt <= 0:
                continue
            r = pct_up if c.sale_round == 'upsale' else pct
            total += float(tt) * r / 100

    return Decimal(str(round(total)))


def _tua_for(user, year, month):
    """Tua P3: tong cac dong TuaAllocation DA XAC NHAN cua nguoi nay, neo theo thang check-out buoi.
    Dong cho_xac_nhan / tu_choi / huy KHONG tinh (maker-checker 2 lop)."""
    from apps.contracts.models import TuaAllocation
    agg = TuaAllocation.objects.filter(
        user=user, status='da_xac_nhan',
        appointment__checked_out_at__year=year,
        appointment__checked_out_at__month=month,
    ).aggregate(s=Sum('amount'))
    return Decimal(str(int(agg['s'] or 0)))


# ─── SalaryConfig ─────────────────────────────────────────────────────────────

class SalaryConfigListView(generics.ListAPIView):
    """GET /api/salary/configs/ — HR xem tất cả cấu hình lương."""
    permission_classes = [IsAuthenticated]
    serializer_class = SalaryConfigSerializer
    pagination_class = None      # trước đây chỉ trả 20 người đầu, người còn lại hiện mức 0

    def get_queryset(self):
        if not _is_hr(self.request.user):
            return SalaryConfig.objects.filter(user=self.request.user)
        return SalaryConfig.objects.select_related('user').all()


@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated])
def salary_config_detail(request, user_id):
    """GET/PUT /api/salary/configs/{user_id}/"""
    if not _is_hr(request.user) and request.user.id != int(user_id):
        return Response({'detail': 'Không có quyền.'}, status=403)
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user = User.objects.filter(pk=user_id).first()
    if not user:
        return Response({'detail': 'Nhân viên không tồn tại.'}, status=404)
    config, _ = SalaryConfig.objects.get_or_create(user=user, defaults={'base_salary': 0})
    if request.method == 'GET':
        return Response(SalaryConfigSerializer(config).data)
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền cập nhật.'}, status=403)
    fields = ('base_salary', 'competency_salary', 'allowance', 'late_deduct_per_minute', 'absent_deduct_per_day', 'bh_salary', 'dependents')
    before = snapshot(config, fields)
    s = SalaryConfigSerializer(config, data=request.data, partial=True)
    if s.is_valid():
        s.save()
        _log_change(request.user, 'salary.config', config, before, fields, f'Đổi mức lương của {user.display_name}')
        return Response(s.data)
    return Response(s.errors, status=400)


# ─── CommissionRate (% hoa hong theo vai tro) ─────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('salary.manage')])
def commission_rate_list(request):
    """GET /api/salary/commission-rates/ — tra ve day du 12 vai tro (tao row thieu voi 0)."""
    existing = {r.role: r for r in CommissionRate.objects.all()}
    rows = []
    for role, _label in COMMISSION_ROLE_CHOICES:
        obj = existing.get(role)
        if obj is None:
            obj = CommissionRate.objects.create(role=role)
        rows.append(obj)
    return Response(CommissionRateSerializer(rows, many=True).data)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def commission_rate_update(request, role):
    """PUT /api/salary/commission-rates/{role}/ — HR chinh % cho 1 vai tro."""
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền cập nhật tỷ lệ hoa hồng.'}, status=403)
    valid = {r for r, _ in COMMISSION_ROLE_CHOICES}
    if role not in valid:
        return Response({'detail': 'Vai trò không hợp lệ.'}, status=400)
    obj, _ = CommissionRate.objects.get_or_create(role=role)
    fields = ('percent', 'percent_upsale', 'note')
    before = snapshot(obj, fields)
    s = CommissionRateSerializer(obj, data=request.data, partial=True)
    if s.is_valid():
        s.save()
        _log_change(request.user, 'salary.rate', obj, before, fields, f'Đổi % hoa hồng {obj.get_role_display()}')
        return Response(s.data)
    return Response(s.errors, status=400)


# ─── Service tua rate (don gia tua moi dich vu) ───────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('tua.view_money')])
def service_tua_list(request):
    """GET /api/salary/service-tua/ — danh sach dich vu + don gia tua."""
    from apps.services.models import Service
    data = [
        {
            'id': s.id, 'name': s.name,
            'category': s.category.name if s.category_id else '',
            'unit_price': int(s.unit_price), 'tua_rate': int(s.tua_rate or 0),
            'is_active': s.is_active,
        }
        for s in Service.objects.select_related('category').filter(is_active=True).order_by('category__name', 'name')
    ]
    return Response(data)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def service_tua_update(request, service_id):
    """PUT /api/salary/service-tua/{service_id}/ — set don gia tua cho 1 dich vu."""
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền cập nhật đơn giá tua.'}, status=403)
    from apps.services.models import Service
    svc = Service.objects.filter(pk=service_id).first()
    if not svc:
        return Response({'detail': 'Dịch vụ không tồn tại.'}, status=404)
    before = snapshot(svc, ('tua_rate',))
    try:
        svc.tua_rate = int(request.data.get('tua_rate', 0) or 0)
    except (ValueError, TypeError):
        return Response({'detail': 'tua_rate không hợp lệ.'}, status=400)
    svc.save(update_fields=['tua_rate'])
    _log_change(request.user, 'salary.tua', svc, before, ('tua_rate',), f'Đổi đơn giá tua {svc.name}')
    return Response({'id': svc.id, 'name': svc.name, 'tua_rate': int(svc.tua_rate)})


# ─── Bảng tua / Chia tua (maker-checker 2 lớp, gắn Appointment) ────────────────

def _tua_alloc_row(a, me=None):
    appt = a.appointment
    cust = appt.customer if (appt and appt.customer_id) else None
    show_money = bool(me) and can(me, 'tua.view_money')   # chi Ke toan/quan ly thay so tien, ke ca nguoi duoc chia
    checked_out = bool(appt and appt.checked_out_at)
    counts_salary = (a.status == 'da_xac_nhan') and checked_out  # chỉ cái này mới vào lương P3
    return {
        'id': a.id,
        'appointment': a.appointment_id,
        'checked_out': checked_out,
        'counts_salary': counts_salary,
        'date': appt.checked_out_at.date().isoformat() if (appt and appt.checked_out_at) else (appt.scheduled_at.date().isoformat() if appt and appt.scheduled_at else None),
        'customer': cust.full_name if cust else '',
        'phone': cust.phone if cust else '',
        'source': cust.source if cust else '',
        'source_display': cust.get_source_display() if (cust and cust.source) else '',
        'customer_group': cust.customer_group if cust else '',
        'province': cust.province if cust else '',
        'data_type': cust.data_type if cust else '',
        'data_type_display': cust.get_data_type_display() if (cust and cust.data_type) else '',
        'visit_type': appt.visit_type if appt else '',
        'visit_type_display': appt.get_visit_type_display() if (appt and appt.visit_type) else '',
        'service': a.service_name,
        'user': a.user_id,
        'user_name': (a.user.get_full_name() or a.user.email) if a.user_id else '',
        'role': a.role,
        'role_display': a.get_role_display(),
        'amount': int(a.amount or 0) if show_money else None,
        'status': a.status,
        'status_display': a.get_status_display(),
        'reject_reason': a.reject_reason,
        'confirmed_at': a.confirmed_at,
        'can_i_confirm': bool(me and a.user_id == me.id and a.status in ('cho_xac_nhan', 'tu_choi')),
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tua_alloc_list(request):
    """GET /api/salary/tua-allocations/?year=&month=&date=&status=&mine=1
    Lễ tân/KT/QL thấy tất cả; nhân sự khác chỉ thấy phần tua của mình."""
    from apps.contracts.models import TuaAllocation
    qs = TuaAllocation.objects.select_related('appointment__customer', 'user').all()

    # Loc theo NGAY HEN (scheduled_at) de le tan thay ca phan tua CHUA check-out (dang cho xac nhan).
    # Luong van neo rieng theo checked_out_at (xem _tua_for).
    date_f = request.query_params.get('date')
    if date_f:
        qs = qs.filter(appointment__scheduled_at__date=date_f)
    elif request.query_params.get('from') or request.query_params.get('to') or request.query_params.get('all'):
        qs = in_period(qs, request.query_params, 'appointment__scheduled_at__date')
    else:
        try:
            year = int(request.query_params.get('year', timezone.now().year))
            month = int(request.query_params.get('month', timezone.now().month))
        except ValueError:
            return Response({'detail': 'year/month không hợp lệ.'}, status=400)
        qs = qs.filter(appointment__scheduled_at__year=year, appointment__scheduled_at__month=month)

    mine = request.query_params.get('mine') in ('1', 'true', 'True')
    can_manage = can(request.user, 'tua.manage')
    if mine or not can_manage:
        qs = qs.filter(user=request.user)

    status_f = request.query_params.get('status')
    if status_f:
        qs = qs.filter(status=status_f)

    rows = [_tua_alloc_row(a, request.user) for a in qs]
    show_money = can(request.user, 'tua.view_money')
    summary = {
        'total': len(rows),
        'cho_xac_nhan': sum(1 for r in rows if r['status'] == 'cho_xac_nhan'),
        'da_xac_nhan': sum(1 for r in rows if r['status'] == 'da_xac_nhan'),
        'tu_choi': sum(1 for r in rows if r['status'] == 'tu_choi'),
        'huy': sum(1 for r in rows if r['status'] == 'huy'),
        # da_xac_nhan nhung CHUA check-out -> chua tinh luong
        'cho_checkout': sum(1 for r in rows if r['status'] == 'da_xac_nhan' and not r['counts_salary']),
        'da_tinh_luong': sum(1 for r in rows if r['counts_salary']),
        'tong_tua': sum(r['amount'] for r in rows if r['status'] == 'da_xac_nhan') if show_money else None,
        # CHI tua da xac nhan + DA check-out moi vao luong (khop _tua_for)
        'tong_tinh_luong': sum(r['amount'] for r in rows if r['counts_salary']) if show_money else None,
        'results': rows,
    }
    return Response(summary)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def tua_alloc_confirm(request, pk):
    """POST /api/salary/tua-allocations/{id}/confirm/ — {action:'confirm'|'reject', reason}
    Lớp 2: chỉ người được chia (hoặc QL/Chủ DN) xác nhận — checker ≠ lễ tân chia."""
    from apps.contracts.models import TuaAllocation
    a = TuaAllocation.objects.filter(pk=pk).select_related('user', 'appointment').first()
    if not a:
        return Response({'detail': 'Không tìm thấy phần tua.'}, status=404)
    if a.status == 'huy':
        return Response({'detail': 'Phần tua này đã bị hủy.'}, status=400)

    is_mgmt = can(request.user, 'tua.confirm_any')
    if not (is_mgmt or a.user_id == request.user.id):
        return Response({'detail': 'Chỉ người được chia tua mới được xác nhận.'}, status=403)

    action = request.data.get('action')
    if action == 'confirm':
        a.status = 'da_xac_nhan'
        a.reject_reason = ''
    elif action == 'reject':
        a.status = 'tu_choi'
        a.reject_reason = request.data.get('reason', '') or ''
    else:
        return Response({'detail': "action phải là 'confirm' hoặc 'reject'."}, status=400)
    a.confirmed_at = timezone.now()
    a.save(update_fields=['status', 'reject_reason', 'confirmed_at'])

    # Cap nhat trang thai tin tua trong cuoc tro chuyen He thong + ghi nhat ky giam sat
    try:
        from apps.chat.tua_messages import update_tua_message_status, log_tua
        update_tua_message_status(a)
        log_tua(a, 'xac_nhan' if action == 'confirm' else 'tu_choi', reason=a.reject_reason or '')
    except Exception:
        pass

    # Tu choi -> bao nguoc cho le tan da chia + QL/CDN/KT (chuong noi bat) de chia lai
    if action == 'reject':
        khach = a.appointment.customer.full_name if (a.appointment and a.appointment.customer_id) else ''
        notify_event('tua_rejected', 'Tua bị từ chối', people=[a.created_by], data={'appointment': a.appointment_id, 'tua_id': a.id},
                     body=f'{a.user.display_name} TỪ CHỐI tua {a.get_role_display()} buổi "{khach}". Lý do: {a.reject_reason or "—"}. Cần chia lại.')

    return Response(_tua_alloc_row(a, request.user))


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def tua_alloc_edit(request, pk):
    """PUT /api/salary/tua-allocations/{id}/ — lễ tân/KT sửa số tua → reset về chờ xác nhận + báo lại."""
    from apps.contracts.models import TuaAllocation
    if not can(request.user, 'tua.manage'):
        return Response({'detail': 'Không có quyền sửa tua.'}, status=403)
    a = TuaAllocation.objects.filter(pk=pk).select_related('user', 'appointment__customer').first()
    if not a:
        return Response({'detail': 'Không tìm thấy phần tua.'}, status=404)
    if a.status == 'huy':
        return Response({'detail': 'Phần tua đã hủy, không sửa được.'}, status=400)
    if 'amount' in request.data and not can(request.user, 'tua.view_money'):
        return Response({'detail': 'Bạn không có quyền sửa số tiền tua.'}, status=403)
    try:
        new_amount = int(request.data.get('amount', a.amount) or 0)
    except (ValueError, TypeError):
        return Response({'detail': 'amount không hợp lệ.'}, status=400)

    changed = new_amount != int(a.amount or 0)
    a.amount = new_amount
    if changed:
        a.status = 'cho_xac_nhan'   # doi so -> can xac nhan lai (chong lech ngam)
        a.reject_reason = ''
        a.confirmed_at = None
    a.save(update_fields=['amount', 'status', 'reject_reason', 'confirmed_at'])
    if changed:
        # Dong bo lai the tua trong chat (ve cho_xac_nhan -> hien lai nut) + log giam sat
        try:
            from apps.chat.tua_messages import update_tua_message_status, log_tua
            update_tua_message_status(a)
            log_tua(a, 'sua')
        except Exception:
            pass
        try:
            from apps.contracts.tua_sync import _notify
            khach = a.appointment.customer.full_name if a.appointment and a.appointment.customer_id else ''
            # KHONG kem so tien (chi ke toan thay gia) — chi bao can xac nhan lai
            _notify(a.user, 'Tua cập nhật',
                    f'Phần tua {a.get_role_display()} buổi "{khach}" vừa được điều chỉnh. Vui lòng xác nhận lại.',
                    {'appointment': a.appointment_id, 'tua_id': a.id})
        except Exception:
            pass
    return Response(_tua_alloc_row(a, request.user))


# ─── Bảng lương tháng ─────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def monthly_salary(request):
    """
    GET /api/salary/monthly/?year=2026&month=5
    HR → tất cả nhân viên. Nhân viên thường → chỉ của mình.
    """
    try:
        year = int(request.query_params.get('year', timezone.now().year))
        month = int(request.query_params.get('month', timezone.now().month))
    except ValueError:
        return Response({'detail': 'year/month không hợp lệ.'}, status=400)

    qs = MonthlySalary.objects.filter(year=year, month=month).select_related('user', 'approved_by', 'paid_by')
    if not _is_hr(request.user):
        qs = qs.filter(user=request.user)

    data = MonthlySalarySerializer(qs, many=True, context={'user': request.user}).data
    summary = {
        'year': year, 'month': month,
        'total_staff': qs.count(),
        'total_payout': sum(float(r['total']) for r in data),
        'total_advance': sum(float(r.get('advance_deduct') or 0) for r in data),
        'total_thuc_lanh': sum(float(r.get('thuc_lanh') or 0) for r in data),
        'approved': qs.filter(status='approved').count(),
        'paid': qs.filter(status='paid').count(),
        'draft': qs.filter(status='draft').count(),
        'records': data,
    }
    return Response(summary)


# ─── Tính lương tự động (3P + BH + TNCN → net) ────────────────────────────────

def _advance_for(user, year, month):
    """Tong tam ung luong DA CHI cua user trong thang (de xuat chi loai 'luong_ung', status da_chi).
    Ung cho ai = advance_for; neu khong set thi mac dinh = nguoi tao (requested_by)."""
    from apps.contracts.models import ExpenseRequest
    from django.db.models import Q
    qs = ExpenseRequest.objects.filter(
        category='luong_ung', status='da_chi', is_deleted=False,
        paid_at__year=year, paid_at__month=month,
    ).filter(Q(advance_for=user) | (Q(advance_for__isnull=True) & Q(requested_by=user)))
    return sum(int(e.amount) for e in qs)


def _leave_by_day(user, year, month, hours_per_day):
    """{ngày: phần công nghỉ} của các đơn ĐÃ DUYỆT trong tháng. Cả ngày = 1, nửa ngày = 0.5, theo giờ = giờ / giờ một công.
    Chốt 2026-11: nghỉ phần nào thì không tính công phần đó (chưa có phép năm hưởng lương), và không bị phạt vắng."""
    import calendar, datetime as dt
    from apps.attendance.models import LeaveRequest
    first = dt.date(year, month, 1)
    last = dt.date(year, month, calendar.monthrange(year, month)[1])
    days = {}
    for lv in LeaveRequest.objects.filter(user=user, status='approved', start_date__lte=last, end_date__gte=first):
        part = 1.0
        if lv.duration_type in ('half_morning', 'half_afternoon'):
            part = 0.5
        elif lv.duration_type == 'hourly':
            part = 0.5
            if lv.start_time and lv.end_time:
                minutes = (lv.end_time.hour - lv.start_time.hour) * 60 + lv.end_time.minute - lv.start_time.minute
                part = max(0.0, minutes / 60 / hours_per_day)
        d = max(lv.start_date, first)
        while d <= min(lv.end_date, last):
            days[d] = min(days.get(d, 0) + part, 1.0)
            d += dt.timedelta(days=1)
    return days


def _calculate_one(user, month, year, overwrite=False):
    """Tính lương 3P cho 1 nhân viên. Returns (instance, created) hoặc (None, False)."""
    existing = MonthlySalary.objects.filter(user=user, month=month, year=year).first()
    if existing and existing.status != 'draft':
        return None, False
    if existing and not overwrite:
        return existing, False

    try:
        cfg = user.salary_config
    except SalaryConfig.DoesNotExist:
        return None, False

    # 1. Chấm công + nghỉ phép
    from apps.attendance.models import AttendanceRecord, ShiftAssignment
    import calendar, datetime as dt
    clinic_id = user.home_clinic_id
    leave = _leave_by_day(user, year, month, get_setting('salary.hours_per_day', clinic_id))
    records = list(AttendanceRecord.objects.filter(user=user, date__year=year, date__month=month))
    PRESENT = ('on_time', 'late', 'early')
    # Vắng KHÔNG phép: đã có đơn nghỉ duyệt thì không tính
    absent_days = sum(1 for r in records if r.status == 'absent' and r.date not in leave)
    late_by_day = [r.late_minutes for r in records if r.status in PRESENT and r.late_minutes > 0]
    late_minutes_total = sum(late_by_day)

    # Ngày công chuẩn: ngày có ca đã duyệt; chưa xếp ca thì mọi ngày trừ ngày nghỉ trong tuần
    workdays = set(ShiftAssignment.objects.filter(
        user=user, date__year=year, date__month=month, status='approved').values_list('date', flat=True))
    if not workdays:
        off = get_setting('salary.days_off', clinic_id)
        month_days = (dt.date(year, month, d) for d in range(1, calendar.monthrange(year, month)[1] + 1))
        workdays = {d for d in month_days if d.weekday() not in off}
    working_days = len(workdays)

    # Công thực tế: đi làm = 1, trừ phần đã nghỉ trong ngày. Chưa chấm công ngày nào trong tháng thì coi như
    # đi đủ, chỉ trừ ngày nghỉ (nếu không, một đơn nghỉ sẽ làm mất cả tháng lương).
    came = {r.date for r in records if r.status in PRESENT} if records else workdays
    actual_days = round(sum(1 - leave.get(d, 0) for d in came), 2)
    ratio = min(actual_days / working_days, 1.0)

    # 2. P1 — Lương vị trí (chia theo công)
    base = Decimal(str(round(float(cfg.base_salary) * ratio)))
    # 3. P2 — Năng lực + phụ cấp (chia theo công)
    competency = Decimal(str(round(float(cfg.competency_salary) * ratio)))
    allowance = Decimal(str(round(float(cfg.allowance) * ratio)))

    # 4. P3 — Hiệu suất (KHÔNG chia công): hoa hồng thực thu + tua + thưởng tay
    commission = _commission_for(user, year, month)
    tua_income = _tua_for(user, year, month)
    bonus = existing.bonus if existing else Decimal('0')  # giu thuong tay da nhap

    # 5. Trừ đi muộn / vắng
    late_deduct = rules.late_fine(late_by_day, cfg.late_deduct_per_minute, clinic_id)
    absent_deduct = int(cfg.absent_deduct_per_day) * absent_days
    deductions = Decimal(late_deduct + absent_deduct)

    # 6. Bảo hiểm NV đóng trên lương đóng BH (mặc định = P1, KHÔNG chia công)
    ins = rules.insurance(cfg.bh_salary or cfg.base_salary or 0, year, month)
    bh_deduct = Decimal(ins['total'])

    # 7. Thuế TNCN
    gross = base + competency + allowance + commission + tua_income + bonus
    tax = rules.income_tax(gross - bh_deduct, cfg.dependents, year, month)
    tncn_deduct = Decimal(tax['total'])

    # 8. Thực nhận (net) = gross − khấu trừ kỷ luật − BH − TNCN
    total = max(gross - deductions - bh_deduct - tncn_deduct, Decimal('0'))

    # 9. Tạm ứng đã chi trong tháng (trừ ra Thực lãnh, KHÔNG đổi Thực nhận)
    advance_deduct = Decimal(str(_advance_for(user, year, month)))

    salary, created = MonthlySalary.objects.update_or_create(
        user=user, month=month, year=year,
        defaults={
            'working_days': working_days, 'actual_days': Decimal(str(actual_days)),
            'late_minutes_total': late_minutes_total, 'absent_days': absent_days,
            'base': base, 'competency': competency, 'allowance': allowance,
            'commission': commission, 'tua_income': tua_income, 'bonus': bonus,
            'advance_deduct': advance_deduct,
            'deductions': deductions, 'bh_deduct': bh_deduct, 'tncn_deduct': tncn_deduct,
            'total': total, 'status': 'draft',
            'calc': {'insurance': ins, 'tax': tax, 'late': late_deduct, 'absent': absent_deduct, 'gross': int(gross)},
        },
    )
    return salary, created


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('settings.update')])
def salary_rules(request):
    """GET /api/salary/rules/?salary=&dependents= — mức thuế, bảo hiểm theo từng mốc hiệu lực, kèm thử tính."""
    def num(name, top):
        raw = request.query_params.get(name) or '0'
        return min(int(raw), top) if raw.isdigit() else 0
    today = timezone.localdate().strftime('%Y-%m')
    rows = rules.timeline(num('salary', 10 ** 10), num('dependents', 50))
    current = max((r['from'] for r in rows if r['from'] <= today), default=rows[0]['from'])
    return Response({'current': current, 'periods': rows})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def calculate_salary(request):
    """
    POST /api/salary/calculate/
    Body: {"month": 5, "year": 2026, "user_ids": [], "overwrite": false}
    """
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền tính lương.'}, status=403)

    s = SalaryCalculateSerializer(data=request.data)
    if not s.is_valid():
        return Response(s.errors, status=400)

    from django.contrib.auth import get_user_model
    User = get_user_model()
    month = s.validated_data['month']
    year = s.validated_data['year']
    overwrite = s.validated_data['overwrite']
    user_ids = s.validated_data.get('user_ids')

    users = (
        User.objects.filter(id__in=user_ids, is_active=True)
        if user_ids
        else User.objects.filter(salary_config__isnull=False, is_active=True)
    )

    results = {'calculated': 0, 'skipped': 0, 'errors': []}
    with transaction.atomic():
        for user in users:
            try:
                sal, _ = _calculate_one(user, month, year, overwrite)
                if sal:
                    results['calculated'] += 1
                else:
                    results['skipped'] += 1
            except Exception as e:
                results['errors'].append({'user_id': user.id, 'error': str(e)})

    return Response(results)


PAY_BLOCK = 'Bạn đã duyệt bảng lương này nên người khác phải ghi đã trả.'


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def approve_salary(request, pk):
    """
    POST /api/salary/{id}/approve/
    Body: {"action": "approve" | "pay", "notes": "..."}
    """
    if not _is_hr(request.user):
        return Response({'detail': 'Không có quyền duyệt lương.'}, status=403)

    salary = MonthlySalary.objects.select_for_update().filter(pk=pk).select_related('user').first()
    if not salary:
        return Response({'detail': 'Không tìm thấy bản lương.'}, status=404)

    s = SalaryApproveSerializer(data=request.data)
    if not s.is_valid():
        return Response(s.errors, status=400)

    action = s.validated_data['action']
    if action == 'approve':
        if salary.status != 'draft':
            return Response({'detail': 'Chỉ duyệt được bản nháp.'}, status=400)
        salary.status, salary.approved_by, salary.approved_at = 'approved', request.user, timezone.now()
    else:
        if salary.status != 'approved':
            return Response({'detail': 'Phải duyệt trước khi thanh toán.'}, status=400)
        if get_setting('salary.separate_pay') and salary.approved_by_id == request.user.id:
            return Response({'detail': PAY_BLOCK}, status=403)
        salary.status, salary.paid_by, salary.paid_at = 'paid', request.user, timezone.localdate()

    if s.validated_data.get('notes'):
        salary.notes = s.validated_data['notes']
    salary.save()

    label = 'đã được duyệt' if action == 'approve' else 'đã được thanh toán'
    log(request.user, f'salary.{action}', salary, summary=f'Lương {salary.month}/{salary.year} của {salary.user.display_name}: {"duyệt" if action == "approve" else "ghi đã trả"}', reason=salary.notes if s.validated_data.get('notes') else '')
    notify_event('salary_done', f'Lương {salary.month}/{salary.year} {label}', people=[salary.user], data={'salary_id': salary.id},
                 role_title=f'Lương {salary.month}/{salary.year} của {salary.user.display_name} {label}', role_body='',
                 body='Mở Hồ sơ của tôi, tab Thu nhập & Bảng lương để xem.')   # không gửi số tiền qua thông báo

    return Response(MonthlySalarySerializer(salary).data)
