from rest_framework import generics, status, filters
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser
from django.utils import timezone
from django.db import transaction
import secrets
from datetime import timedelta
from django_filters.rest_framework import DjangoFilterBackend
import django_filters

from .models import Customer, CustomerImage, CallHistory, ReturnRequest
from .serializers import (
    CustomerListSerializer, CustomerDetailSerializer,
    CustomerCreateSerializer, CustomerAssignSerializer,
    CustomerImageSerializer, CallHistorySerializer,
    ReturnRequestSerializer, CustomerCskhAssignSerializer,
)
from .access import clinical_customer_ids, get_viewable_customer, in_charge_q, is_clinical
from .pagination import CustomerPagination
from apps.accounts.permissions import IsLeadTele, IsLeadOrAbove, HasFullCustomerAccess
from apps.chat.notifications import send_notification, send_notification_to_roles


def _customer_queryset(user, detail=False):
    """
    RBAC filter theo CLAUDE.md:
    - FULL_ACCESS_ROLES → tất cả KH chưa xoá
    - SALE → chỉ KH do mình phụ trách
    - TELE → KH được assign (hàng chờ)
    """
    from apps.accounts.models import FULL_ACCESS_ROLES
    qs = Customer.objects.filter(is_deleted=False)
    if detail:
        qs = qs.select_related('tele','sale','cskh','created_by').prefetch_related('calls','images')
    else:
        qs = qs.select_related('tele','sale','cskh')

    if user.role in FULL_ACCESS_ROLES:
        return qs
    if user.role == 'SALE':
        return qs.filter(sale=user)
    if user.role == 'TELE':
        return qs.filter(tele=user)
    if user.role == 'CSKH':
        return qs.filter(cskh=user)
    if user.role == 'LEAD_CSKH':
        return qs
    if user.role == 'TRUC_PAGE':
        return qs
    # Vai trò khác không có quyền xem hồ sơ KH
    return qs.none()


class CustomerFilter(django_filters.FilterSet):
    created_after = django_filters.DateFilter(field_name='created_at', lookup_expr='date__gte')
    created_before = django_filters.DateFilter(field_name='created_at', lookup_expr='date__lte')
    unassigned = django_filters.BooleanFilter(method='filter_unassigned')
    services_interest = django_filters.NumberFilter(field_name='services_interest', lookup_expr='exact')
    assigned_to = django_filters.NumberFilter(method='filter_assigned_to')
    unassigned_role = django_filters.CharFilter(method='filter_unassigned_role')
    appt_after = django_filters.DateFilter(method='filter_appt_after')
    appt_before = django_filters.DateFilter(method='filter_appt_before')

    class Meta:
        model = Customer
        fields = ['source', 'status', 'care_status', 'data_type', 'gender', 'province', 'sale', 'tele', 'cskh', 'is_customer', 'customer_group', 'ads']

    def filter_unassigned(self, queryset, name, value):
        if value:
            return queryset.filter(sale__isnull=True, tele__isnull=True, cskh__isnull=True)
        return queryset

    def filter_assigned_to(self, queryset, name, value):
        from django.db.models import Q
        return queryset.filter(Q(tele_id=value) | Q(sale_id=value) | Q(cskh_id=value) | Q(ads_id=value))

    def filter_unassigned_role(self, queryset, name, value):
        m = {'tele': 'tele__isnull', 'sale': 'sale__isnull', 'cskh': 'cskh__isnull', 'ads': 'ads__isnull'}
        if value in m:
            return queryset.filter(**{m[value]: True})
        return queryset

    def filter_appt_after(self, queryset, name, value):
        return queryset.filter(appointments__scheduled_at__date__gte=value).exclude(appointments__status='cancelled').distinct()

    def filter_appt_before(self, queryset, name, value):
        return queryset.filter(appointments__scheduled_at__date__lte=value).exclude(appointments__status='cancelled').distinct()


class CustomerListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/customers/        – Danh sách KH (filter theo role tự động)
    POST /api/customers/        – Tạo KH mới
    """
    permission_classes = [IsAuthenticated]
    pagination_class = CustomerPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = CustomerFilter
    search_fields = ['full_name', 'phone']
    ordering = ['-created_at']
    ordering_fields = ['full_name', 'phone', 'created_at', 'status', 'source']

    def get_serializer_class(self):
        return CustomerCreateSerializer if self.request.method == 'POST' else CustomerListSerializer

    def perform_create(self, serializer):
        customer = serializer.save()
        try:
            if self.request.user.role == 'TRUC_PAGE':
                send_notification_to_roles(
                    ['LEAD_TELE'], 'new_lead_from_page',
                    f'KH mới từ Trực page: {customer.full_name}',
                    data={'customer_id': customer.id},
                )
        except Exception:
            pass

    def get_queryset(self):
        return _customer_queryset(self.request.user)


class CustomerDetailView(generics.RetrieveUpdateAPIView):
    """
    GET   /api/customers/{id}/  – Chi tiết KH
    PATCH /api/customers/{id}/  – Cập nhật
    """
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if self.request.method == 'GET' and is_clinical(user):
            # BS/KTV: CHI XEM ho so khach co lich gan cho minh (sua van bi chan ben duoi).
            return (Customer.objects.filter(is_deleted=False, pk__in=clinical_customer_ids(user))
                    .select_related('tele', 'sale', 'cskh', 'created_by').prefetch_related('images'))
        return _customer_queryset(user, detail=True)

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            return CustomerCreateSerializer
        return CustomerDetailSerializer


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def check_phone(request):
    """GET /api/customers/check-phone/?phone= – Kiểm tra trùng SĐT."""
    phone = request.query_params.get('phone', '').strip()
    if not phone:
        return Response({'detail': 'Thiếu tham số phone.'}, status=400)
    existing = Customer.objects.filter(phone=phone, is_deleted=False).first()
    if existing:
        return Response({
            'exists': True,
            'customer': {'id': existing.id, 'full_name': existing.full_name,
                         'phone': existing.phone, 'status': existing.status,
                         'status_display': existing.get_status_display()}
        })
    return Response({'exists': False})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_customer(request, pk):
    """POST /api/customers/{id}/assign/ – Phân công Tele/Sale (Lead+)."""
    if request.user.role not in ('LEAD_TELE','LEAD_SALE','QUAN_LY','CHU_DN'):
        return Response({'detail': 'Không có quyền phân công.'}, status=403)
    customer = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not customer:
        return Response({'detail': 'Không tìm thấy KH.'}, status=404)
    s = CustomerAssignSerializer(customer, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    s.save()
    customer.refresh_from_db()
    try:
        notif_data = {'customer_id': customer.id}
        notif_title = f'Bạn được giao KH {customer.full_name}'
        if customer.tele:
            send_notification(customer.tele, 'customer_assigned', notif_title, data=notif_data)
        if customer.sale:
            send_notification(customer.sale, 'customer_assigned', notif_title, data=notif_data)
    except Exception:
        pass
    return Response(s.data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_cskh(request, pk):
    """POST /api/customers/{id}/assign-cskh/ – Phân công CSKH (Lead CSKH+)."""
    if request.user.role not in ('LEAD_CSKH', 'QUAN_LY', 'CHU_DN'):
        return Response({'detail': 'Không có quyền phân công CSKH.'}, status=403)
    customer = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not customer:
        return Response({'detail': 'Không tìm thấy KH.'}, status=404)
    s = CustomerCskhAssignSerializer(customer, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    s.save()
    customer.refresh_from_db()
    if customer.cskh_id and customer.status == 'cho_phan_cskh':
        customer.status = 'dang_cham_soc'
        customer.save(update_fields=['status', 'updated_at'])
    try:
        if customer.cskh:
            send_notification(
                customer.cskh, 'cskh_assigned',
                f'Bạn được giao chăm sóc KH {customer.full_name}',
                data={'customer_id': customer.id},
            )
    except Exception:
        pass
    return Response(CustomerDetailSerializer(customer).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upload_image(request, pk):
    """POST /api/customers/{id}/images/ – Upload ảnh KH."""
    customer = _customer_queryset(request.user).filter(pk=pk).first()
    if not customer:
        return Response({'detail': 'Không tìm thấy KH.'}, status=404)
    s = CustomerImageSerializer(data=request.data)
    if s.is_valid():
        s.save(customer=customer, uploaded_by=request.user)
        return Response(s.data, status=201)
    return Response(s.errors, status=400)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def page_stats(request):
    """GET /api/customers/page-stats/ - So tong cho StatCard (tinh tren toan queryset, khong phan trang)."""
    from django.db.models import Sum, Count, Q, DecimalField
    from django.db.models.functions import Coalesce
    from django.utils import timezone

    qs = _customer_queryset(request.user)
    qs = CustomerFilter(request.GET, queryset=qs).qs

    today = timezone.localdate()

    total = qs.count()
    dat_lich = qs.filter(appointment_date__isnull=False).count()
    nong_today = qs.filter(data_type='nong', created_at__date=today).count()

    zero = Coalesce(Sum('contracts__final_amount', filter=Q(contracts__sale_round='sale')), 0, output_field=DecimalField())
    paid = Coalesce(
        Sum('contracts__cash_amount', filter=Q(contracts__sale_round='sale')), 0, output_field=DecimalField()
    ) + Coalesce(
        Sum('contracts__transfer_amount', filter=Q(contracts__sale_round='sale')), 0, output_field=DecimalField()
    )
    agg = qs.aggregate(round1_value=zero, round1_paid=paid)
    r1_value = float(agg['round1_value'] or 0)
    r1_paid = float(agg['round1_paid'] or 0)
    r1_debt = r1_value - r1_paid

    return Response({
        'total': total,
        'dat_lich': dat_lich,
        'nong_today': nong_today,
        'round1_value': r1_value,
        'round1_paid': r1_paid,
        'round1_debt': r1_debt,
    })

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cskh_stats(request):
    """GET /api/customers/cskh-stats/ - 4 the nhac viec cho man CSKH."""
    from django.utils import timezone
    from apps.appointments.models import Appointment

    user = request.user
    today = timezone.localdate()

    qs = _customer_queryset(user).filter(is_customer=True)
    if user.role == 'CSKH':
        qs = qs.filter(cskh=user)

    total = qs.count()

    appts = Appointment.objects.filter(customer__in=qs)
    cham_soc_today = appts.filter(scheduled_at__date=today).count()
    nhac_lich_today = appts.filter(scheduled_at__date__gt=today).count()
    tai_kham_due = appts.filter(visit_type='tai_kham', scheduled_at__date__lte=today).count()

    # TODO: sap_het_lieu_trinh can field dem buoi tren Contract; cho_danh_gia can model danh gia
    sap_het_lt = 0
    cho_danh_gia = 0

    from . import care
    flags = [care.compute_care_flag(c, today) for c in qs]
    goi_cham_soc = sum(1 for f in flags if f['kind'] == 'care')
    nhac_dat_lich = sum(1 for f in flags if f['kind'] in ('book', 'risk'))
    sap_het = sum(1 for f in flags if f['kind'] == 'low')
    co_lich = sum(1 for c in qs if c.appointments.filter(scheduled_at__date__gte=today).exclude(status='cancelled').exists())

    return Response({
        'total': total,
        'cham_soc_today': cham_soc_today,
        'nhac_lich_today': nhac_lich_today,
        'tai_kham_due': tai_kham_due,
        'sap_het_lt': sap_het_lt,
        'cho_danh_gia': cho_danh_gia,
        'goi_cham_soc': goi_cham_soc,
        'nhac_dat_lich': nhac_dat_lich,
        'sap_het': sap_het,
        'co_lich': co_lich,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def customers_stats(request):
    from django.utils import timezone
    from django.db.models import Sum, Value, DecimalField
    from django.db.models.functions import Coalesce
    from apps.contracts.models import Contract

    user = request.user
    today = timezone.localdate()

    qs = _customer_queryset(user).filter(is_customer=True)
    total = qs.count()
    new_month = qs.filter(created_at__year=today.year, created_at__month=today.month).count()
    cham_soc = qs.filter(status='dang_cham_soc').count()

    con = Contract.objects.filter(customer__in=qs, approval_status='approved', is_deleted=False)
    agg = con.aggregate(
        revenue=Coalesce(Sum('final_amount'),    Value(0), output_field=DecimalField()),
        paid_ck=Coalesce(Sum('transfer_amount'), Value(0), output_field=DecimalField()),
        paid_tm=Coalesce(Sum('cash_amount'),     Value(0), output_field=DecimalField()),
    )
    revenue = float(agg['revenue'])
    paid    = float(agg['paid_ck'] + agg['paid_tm'])
    debt    = revenue - paid

    return Response({
        'total':     total,
        'new_month': new_month,
        'cham_soc':  cham_soc,
        'revenue':   revenue,
        'paid':      paid,
        'debt':      debt,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sale_stats(request):
    from django.utils import timezone
    from django.db.models import Sum
    from django.db.models.functions import Coalesce
    from django.db.models import DecimalField, Value
    from apps.contracts.models import Contract

    user = request.user
    today = timezone.localdate()

    qs = _customer_queryset(user).filter(is_customer=True)
    total = qs.count()

    approved_qs = Contract.objects.filter(
        created_by=user,
        approval_status='approved',
        is_deleted=False,
    )

    chot_today = approved_qs.filter(approved_at__date=today).count()

    hd_pending = Contract.objects.filter(
        created_by=user,
        approval_status__in=['draft', 'pending_kt'],
        is_deleted=False,
    ).count()

    month_qs = approved_qs.filter(
        approved_at__year=today.year,
        approved_at__month=today.month,
    )

    agg = month_qs.aggregate(
        revenue=Coalesce(Sum('final_amount'),    Value(0), output_field=DecimalField()),
        paid_ck=Coalesce(Sum('transfer_amount'), Value(0), output_field=DecimalField()),
        paid_tm=Coalesce(Sum('cash_amount'),     Value(0), output_field=DecimalField()),
    )

    revenue_month = float(agg['revenue'])
    paid          = float(agg['paid_ck'] + agg['paid_tm'])
    debt          = revenue_month - paid

    return Response({
        'total':         total,
        'chot_today':    chot_today,
        'hd_pending':    hd_pending,
        'revenue_month': revenue_month,
        'paid':          paid,
        'debt':          debt,
    })

def _hidden_channels(user):
    """Phan quyen kenh ghi chu theo vai. BS/KTV khong xem/ghi kenh Khai thac."""
    role = getattr(user, 'role', None)
    if role in ('BS', 'KTV'):
        return {'khai_thac'}
    return set()


class CustomerNoteListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        from .serializers import CustomerNoteSerializer
        return CustomerNoteSerializer

    def get_queryset(self):
        from .models import CustomerNote
        qs = CustomerNote.objects.filter(is_deleted=False).select_related('author')
        cid = self.request.query_params.get('customer')
        channel = self.request.query_params.get('channel')
        appointment = self.request.query_params.get('appointment')
        if cid:         qs = qs.filter(customer_id=cid)
        if channel:     qs = qs.filter(channel=channel)
        if appointment: qs = qs.filter(appointment_id=appointment)
        hidden = _hidden_channels(self.request.user)
        if hidden:
            qs = qs.exclude(channel__in=hidden)
        if is_clinical(self.request.user):
            qs = qs.filter(customer_id__in=clinical_customer_ids(self.request.user))
        return qs

    def perform_create(self, serializer):
        from rest_framework.exceptions import PermissionDenied
        channel = serializer.validated_data.get('channel', 'khai_thac')
        if channel in _hidden_channels(self.request.user):
            raise PermissionDenied('Bạn không có quyền ghi vào kênh này.')
        user = self.request.user
        if is_clinical(user):
            if not get_viewable_customer(user, serializer.validated_data['customer'].id):
                raise PermissionDenied('Khách này không có lịch với bạn.')
            appt = serializer.validated_data.get('appointment')
            if appt and not type(appt).objects.filter(in_charge_q(user), pk=appt.pk).exists():
                raise PermissionDenied('Buổi khám của người khác, bạn chỉ được xem.')
        serializer.save(author=self.request.user)


class CustomerNoteDeleteView(generics.DestroyAPIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        from .models import CustomerNote
        return CustomerNote.objects.filter(is_deleted=False)

    def delete(self, request, *args, **kwargs):
        note = self.get_object()
        u = request.user
        if note.author_id != u.id and u.role not in ('QUAN_LY', 'CHU_DN'):
            return Response({'detail': 'Chỉ người tạo ghi chú hoặc quản lý mới được xóa.'}, status=403)
        note.is_deleted = True
        note.save(update_fields=['is_deleted'])
        return Response(status=204)


# ===== LE TAN: tim khach (chi khach DA CO LIEU TRINH) + context khi dat lich =====
_LETAN_ROLES = ('LE_TAN', 'QUAN_LY', 'CHU_DN')


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def letan_search(request):
    """GET /api/customers/letan-search/?q=  — Le tan tim khach DA TUNG TOI CO SO
    (co >=1 luot hen) HOAC da co lieu trinh. KHONG tra lead cold cua Tele (chua tung
    co luot hen -> tranh mau thuan quy trinh). Nho vay khach 'chua chot' (co luot hen,
    chua co lieu trinh) van tim lai duoc de mo lai ho so, khoi nhap lai."""
    if request.user.role not in _LETAN_ROLES:
        return Response({'detail': 'Không có quyền.'}, status=403)
    q = (request.query_params.get('q') or '').strip()
    if len(q) < 2:
        return Response({'results': []})
    from django.db.models import Q
    qs = (Customer.objects
          .filter(is_deleted=False)
          .filter(Q(appointments__isnull=False) | Q(treatment_courses__is_deleted=False))
          .filter(Q(full_name__icontains=q) | Q(phone__icontains=q))
          .distinct()[:15])
    results = [{
        'id': c.id, 'full_name': c.full_name, 'phone': c.phone,
        'gender': c.gender, 'customer_group': c.customer_group or '',
        'is_customer': c.is_customer,
    } for c in qs]
    return Response({'results': results})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def booking_context(request, pk):
    """GET /api/customers/{id}/booking-context/ — khi le tan chon khach:
    lich hom nay (chong trung) + goi dang theo/con buoi + luu y (khieu nai)."""
    if request.user.role not in _LETAN_ROLES:
        return Response({'detail': 'Không có quyền.'}, status=403)
    c = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not c:
        return Response({'detail': 'Không tìm thấy khách.'}, status=404)
    today = timezone.localdate()
    appt_today = (c.appointments.filter(scheduled_at__date=today)
                  .exclude(status__in=['cancelled', 'done']).order_by('scheduled_at').first())
    today_appt = None
    if appt_today:
        lt = timezone.localtime(appt_today.scheduled_at)
        today_appt = {'id': appt_today.id, 'time': lt.strftime('%H:%M'),
                      'status': appt_today.status, 'status_display': appt_today.get_status_display()}
    goi_names = []
    for tc in c.treatment_courses.filter(is_deleted=False).select_related('service'):
        if tc.service and tc.service.name not in goi_names:
            goi_names.append(tc.service.name)
    try:
        from apps.customers import care
        con_buoi = care.get_buoi_con_lai(c)
    except Exception:
        con_buoi = None
    luu_y = None
    if c.care_status == 'khieu_nai':
        luu_y = {'type': 'khieu_nai', 'text': 'Khách đang có khiếu nại / chưa hài lòng — hỏi lại khách.'}
    return Response({
        'customer': {'id': c.id, 'full_name': c.full_name, 'phone': c.phone,
                     'gender': c.gender, 'customer_group': c.customer_group or ''},
        'today_appointment': today_appt,
        'goi_dang_theo': goi_names,
        'buoi_con_lai': con_buoi,
        'luu_y': luu_y,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def merge_customer(request, pk):
    """POST /api/customers/{pk}/merge/  body {source_id}
    Gop khach SOURCE vao khach TARGET (pk). Chuyen toan bo du lieu lien quan
    tu source -> target roi AN (soft-delete) source. Chi QUAN_LY / CHU_DN.
    Khong doi phone (source giu phone cu, chi is_deleted=True)."""
    if request.user.role not in ('QUAN_LY', 'CHU_DN'):
        return Response({'detail': 'Chỉ Quản lý / Chủ DN được gộp khách.'}, status=403)

    target = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not target:
        return Response({'detail': 'Không tìm thấy khách đích.'}, status=404)

    source_id = request.data.get('source_id')
    if not source_id:
        return Response({'detail': 'Thiếu khách cần gộp (source_id).'}, status=400)
    if str(source_id) == str(pk):
        return Response({'detail': 'Không thể gộp một khách với chính nó.'}, status=400)

    source = Customer.objects.filter(pk=source_id, is_deleted=False).first()
    if not source:
        return Response({'detail': 'Không tìm thấy khách cần gộp.'}, status=404)

    with transaction.atomic():
        moved = {
            'lich_hen':   source.appointments.update(customer=target),
            'hop_dong':   source.contracts.update(customer=target),
            'goi':        source.treatment_courses.update(customer=target),
            'coc':        source.deposits.update(customer=target),
            'anh':        source.images.update(customer=target),
            'lich_su_goi': source.calls.update(customer=target),
            'hoan_so':    source.return_requests.update(customer=target),
            'ghi_chu':    source.note_entries.update(customer=target),
        }
        # Dich vu quan tam (M2M)
        target.services_interest.add(*source.services_interest.all())
        # Zalo binding (OneToOne) — chi chuyen neu target chua co
        try:
            src_zb = source.zalo_binding
        except Exception:
            src_zb = None
        try:
            tgt_has_zb = target.zalo_binding is not None
        except Exception:
            tgt_has_zb = False
        if src_zb and not tgt_has_zb:
            src_zb.customer = target
            src_zb.save(update_fields=['customer'])
        # Cong don so lan goi
        target.call_count = (target.call_count or 0) + (source.call_count or 0)
        target.save(update_fields=['call_count'])
        # An source + ghi dau vet
        stamp = timezone.localdate().strftime('%d/%m/%Y')
        source.is_deleted = True
        source.notes = (source.notes or '') + f'\n[Đã gộp vào KH #{target.id} {target.full_name} ngày {stamp}]'
        source.save(update_fields=['is_deleted', 'notes'])

    return Response({
        'detail': f'Đã gộp "{source.full_name}" ({source.phone}) vào "{target.full_name}".',
        'moved': moved,
    })


# ===== Phiếu tự khai (QR) =====
_INTAKE_PREFILL_FIELDS = [
    'full_name', 'phone', 'gender', 'quoc_tich', 'dan_toc',
    'so_giay_to', 'nghe_nghiep', 'noi_lam_viec', 'phuong_xa', 'so_nha', 'duong', 'province',
]
# Field ca nhan dong bo nguoc ve Customer (KHONG gom phone de tranh dung unique)
_INTAKE_SYNC_FIELDS = [
    'full_name', 'gender', 'quoc_tich', 'dan_toc',
    'so_giay_to', 'nghe_nghiep', 'noi_lam_viec', 'phuong_xa', 'so_nha', 'duong', 'province',
]


def _intake_row(f):
    return {
        'id': f.id, 'token': f.token, 'lang': f.lang,
        'status': f.status, 'status_display': f.get_status_display(),
        'expires_at': f.expires_at, 'expired': f.is_expired,
        'created_at': f.created_at, 'submitted_at': f.submitted_at,
        'data': f.data if f.status == 'submitted' else None,
    }


@api_view(['POST', 'GET'])
@permission_classes([IsAuthenticated])
def customer_intake(request, pk):
    """POST /api/customers/{pk}/intake/  -> tao phieu tu khai (token + han).
    GET  /api/customers/{pk}/intake/  -> list phieu cua khach."""
    from .models import IntakeForm
    customer = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not customer:
        return Response({'detail': 'Không tìm thấy khách.'}, status=404)

    if request.method == 'GET':
        return Response({'results': [_intake_row(f) for f in customer.intake_forms.all()]})

    lang = request.data.get('lang') or 'vi'
    if lang not in ('vi', 'en', 'ko'):
        lang = 'vi'
    try:
        hours = int(request.data.get('hours'))
    except (TypeError, ValueError):
        hours = 48
    hours = max(1, min(hours, 24 * 30))
    form = IntakeForm.objects.create(
        customer=customer, lang=lang,
        token=secrets.token_urlsafe(24),
        expires_at=timezone.now() + timedelta(hours=hours),
        created_by=request.user,
    )
    return Response(_intake_row(form), status=201)


@api_view(['GET'])
@permission_classes([AllowAny])
def intake_public(request, token):
    """GET /api/customers/intake/{token}/ — KHACH mo link tu khai (khong can dang nhap).
    Tra ten phong kham + ngon ngu + data da co de dien san. KHONG lo du lieu khac."""
    from .models import IntakeForm
    f = IntakeForm.objects.filter(token=token).select_related('customer').first()
    if not f:
        return Response({'detail': 'Phiếu không tồn tại.'}, status=404)
    if f.is_expired:
        return Response({'expired': True, 'detail': 'Link đã hết hạn.'}, status=410)
    c = f.customer
    prefill = {k: (getattr(c, k, None) or '') for k in _INTAKE_PREFILL_FIELDS}
    if c.dob:
        prefill['dob'] = c.dob.strftime('%Y-%m-%d')
    return Response({
        'clinic_name': 'Phòng khám Da liễu RIO',
        'lang': f.lang,
        'status': f.status,
        'already_submitted': f.status == 'submitted',
        'prefill': prefill,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def intake_submit(request, token):
    """POST /api/customers/intake/{token}/submit/ — KHACH gui phieu.
    Luu toan bo data vao phieu + dong bo phan ca nhan ve Customer."""
    from .models import IntakeForm
    from datetime import date
    f = IntakeForm.objects.filter(token=token).select_related('customer').first()
    if not f:
        return Response({'detail': 'Phiếu không tồn tại.'}, status=404)
    if f.is_expired:
        return Response({'detail': 'Link đã hết hạn.'}, status=410)
    data = request.data.get('data')
    if not isinstance(data, dict):
        return Response({'detail': 'Dữ liệu không hợp lệ.'}, status=400)
    if not data.get('consent'):
        return Response({'detail': 'Cần đồng ý xử lý dữ liệu cá nhân.'}, status=400)

    c = f.customer
    with transaction.atomic():
        for k in _INTAKE_SYNC_FIELDS:
            v = data.get(k)
            if v not in (None, ''):
                setattr(c, k, v)
        if data.get('so_giay_to'):
            c.loai_giay_to = 'cccd'
        if data.get('dob'):
            try:
                c.dob = date.fromisoformat(data['dob'])
            except (ValueError, TypeError):
                pass
        c.save()
        f.data = data
        f.status = 'submitted'
        f.submitted_at = timezone.now()
        f.consent_at = timezone.now()
        f.save(update_fields=['data', 'status', 'submitted_at', 'consent_at'])

    return Response({'detail': 'Đã gửi phiếu. Cảm ơn bạn!'})
