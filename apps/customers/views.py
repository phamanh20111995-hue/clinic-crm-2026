from rest_framework import generics, status, filters
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser
from django.utils import timezone
from django.db import transaction
from django.db.models import Exists, OuterRef, Prefetch, Q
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
from . import calling
from .access import get_viewable_customer
from .pagination import CustomerPagination
from apps.appointments.models import Appointment
from apps.cauhinh.period import bounds, in_period
from apps.cauhinh.services import codes_with
from apps.contracts import money
from apps.quyen.services import appointment_q, can, customer_q, department, scope
from apps.chat.notifications import notify_event


def _customer_queryset(user, detail=False):
    """Khach trong pham vi cua nguoi dung (quyen 'customers.read'). Dung cho moi noi dong toi ho so khach."""
    qs = Customer.objects.filter(is_deleted=False).select_related('tele', 'sale', 'cskh', 'ads', 'truc_page', 'program')
    if detail:
        qs = qs.select_related('created_by').prefetch_related('calls', 'images')
    sc = scope(user, 'customers.read')
    return qs if sc == 'all' else qs.filter(customer_q(user, sc))


class CustomerFilter(django_filters.FilterSet):
    created_after = django_filters.DateFilter(field_name='created_at', lookup_expr='date__gte')
    created_before = django_filters.DateFilter(field_name='created_at', lookup_expr='date__lte')
    unassigned = django_filters.BooleanFilter(method='filter_unassigned')
    services_interest = django_filters.NumberFilter(field_name='services_interest', lookup_expr='exact')
    assigned_to = django_filters.NumberFilter(method='filter_assigned_to')
    unassigned_role = django_filters.CharFilter(method='filter_unassigned_role')
    basis = django_filters.CharFilter(method='filter_period')      # tao | hen | den, kem ?from= &to=
    man = django_filters.CharFilter(method='filter_man')            # sale: khach da mua, da giao Sale hoac da toi tu van
    step = django_filters.CharFilter(method='filter_step')          # mua, don, cc, cho
    don = django_filters.BooleanFilter(method='filter_don')         # co don nhap, cho duyet, bi tra lai (ca khach da mua)
    hen = django_filters.CharFilter(method='filter_hen')            # tele | sale | cskh: dang co hen goi lai
    can = django_filters.CharFilter(method='filter_can')            # viec CSKH can lam, vd care,book; 'all' la moi viec
    no = django_filters.BooleanFilter(method='filter_no')
    moi = django_filters.BooleanFilter(method='filter_moi')
    ids = django_filters.CharFilter(method='filter_ids')

    class Meta:
        model = Customer
        fields = ['source', 'status', 'care_status', 'data_type', 'gender', 'province', 'sale', 'tele', 'cskh', 'is_customer', 'customer_group', 'ads', 'program']

    def filter_man(self, queryset, name, value):
        return calling.with_step(queryset).filter(calling.SALE_SEES) if value == 'sale' else queryset

    def filter_step(self, queryset, name, value):
        return calling.with_step(queryset).filter(step__in=value.split(','))

    def filter_don(self, queryset, name, value):
        return calling.with_step(queryset).filter(_order=True) if value else queryset

    def filter_hen(self, queryset, name, value):
        return queryset.filter(pk__in=calling.open_callbacks(value).values('customer'))

    def filter_can(self, queryset, name, value):
        want = value.split(',')
        rows = queryset.filter(is_customer=True)
        return queryset.filter(pk__in=[c.pk for c in rows if (calling.care_kind(c) not in ('ok', 'muted', 'wait') if value == 'all' else calling.care_kind(c) in want)])

    def filter_no(self, queryset, name, value):
        rows = queryset.filter(contracts__approval_status='approved', contracts__is_deleted=False).distinct()
        return queryset.filter(pk__in=[c.pk for c in rows if money.totals(money.customer_orders(c))['debt'] > 0]) if value and can(self.request.user, 'customers.view_debt') else queryset

    def filter_moi(self, queryset, name, value):
        d = timezone.localdate()
        return queryset.filter(created_at__year=d.year, created_at__month=d.month) if value else queryset

    def filter_ids(self, queryset, name, value):
        return queryset.filter(pk__in=[int(x) for x in value.split(',') if x.isdigit()])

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

    def filter_period(self, queryset, name, value):
        """tao: ngay de lai so. hen: co lich trong khoang. den: da den trong khoang. Phai CUNG mot lich nam trong khoang."""
        if value == 'tao':
            return in_period(queryset, self.data, 'created_at__date')
        if value not in ('hen', 'den') or not any(bounds(self.data)):
            return queryset
        visits = Appointment.objects.filter(customer=OuterRef('pk')).exclude(status='cancelled')
        if value == 'den':
            visits = visits.exclude(status='pending')
        return queryset.filter(Exists(in_period(visits, self.data, 'scheduled_at__date')))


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
    ordering_fields = ['full_name', 'phone', 'created_at', 'status', 'source', 'customer_group', 'province', 'call_count', 'data_type', 'care_status', 'step']

    def get_serializer_class(self):
        return CustomerCreateSerializer if self.request.method == 'POST' else CustomerListSerializer

    def create(self, request, *args, **kwargs):
        if not can(request.user, 'customers.create'):
            return Response({'detail': 'Bạn không có quyền tạo khách.'}, status=403)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        customer = serializer.save()
        if self.request.user.role == 'TRUC_PAGE':
            notify_event('lead_new', f'KH mới từ Trực page: {customer.full_name}', data={'customer_id': customer.id})

    def get_queryset(self):
        return calling.with_step(_customer_queryset(self.request.user)).select_related('created_by').prefetch_related(
            'services_interest', Prefetch('callbacks', queryset=calling.open_callbacks(), to_attr='open_calls'))


class CustomerDetailView(generics.RetrieveUpdateAPIView):
    """
    GET   /api/customers/{id}/  – Chi tiết KH
    PATCH /api/customers/{id}/  – Cập nhật
    """
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _customer_queryset(self.request.user, detail=True)

    def update(self, request, *args, **kwargs):
        if not can(request.user, 'customers.update'):
            return Response({'detail': 'Bạn không có quyền sửa hồ sơ khách.'}, status=403)
        return super().update(request, *args, **kwargs)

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
                         'status_display': existing.get_status_display(), 'created_at': existing.created_at,
                         'program_name': existing.program.name if existing.program else ''}
        })
    return Response({'exists': False})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_customer(request, pk):
    """POST /api/customers/{id}/assign/ – Phân công Tele/Sale (Lead+)."""
    if not all(can(request.user, f'assign.{f}') for f in ('tele', 'sale') if f in request.data):
        return Response({'detail': 'Không có quyền phân công.'}, status=403)
    customer = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not customer:
        return Response({'detail': 'Không tìm thấy KH.'}, status=404)
    s = CustomerAssignSerializer(customer, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    s.save()
    customer.refresh_from_db()
    notify_event('customer_assigned', f'Bạn được giao KH {customer.full_name}', data={'customer_id': customer.id},
                 people=[customer.tele, customer.sale], role_title=f'KH {customer.full_name} vừa được giao')
    return Response(s.data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_cskh(request, pk):
    """POST /api/customers/{id}/assign-cskh/ – Phân công CSKH (Lead CSKH+)."""
    if not can(request.user, 'assign.cskh'):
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
    if customer.cskh:
        notify_event('cskh_assigned', f'Bạn được giao chăm sóc KH {customer.full_name}', data={'customer_id': customer.id},
                     people=[customer.cskh], role_title=f'KH {customer.full_name} vừa được giao cho {customer.cskh.display_name} chăm sóc')
    return Response(CustomerDetailSerializer(customer, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upload_image(request, pk):
    """POST /api/customers/{id}/images/ – Upload ảnh KH."""
    if not can(request.user, 'customers.photos'):
        return Response({'detail': 'Bạn không có quyền tải ảnh lên hồ sơ.'}, status=403)
    customer = _customer_queryset(request.user).filter(pk=pk).first()
    if not customer:
        return Response({'detail': 'Không tìm thấy KH.'}, status=404)
    from .photos import add_photo
    img = add_photo(request.FILES.get('image') or request.FILES.get('file'), request.user, customer=customer, image_type=request.data.get('image_type') or 'tinh_trang', notes=request.data.get('notes') or '')
    return Response(CustomerImageSerializer(img, context={'request': request}).data, status=201)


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
    lead = qs.filter(is_customer=False)

    sc = scope(request.user, 'customers.view_round1')
    r1 = money.sums(money.sold(sale_round='sale', customer__in=qs.filter(customer_q(request.user, sc)).order_by().values('pk')))
    r1_value, r1_paid, r1_debt = r1['value'], r1['paid'], r1['debt']

    return Response({
        'total': total,
        'dat_lich': dat_lich,
        'nong_today': nong_today,
        'nong': lead.filter(data_type='nong').count(),
        'chua_goi': lead.filter(status='chua_goi').count(),
        'da_dat': qs.filter(status='dat_lich').count(),
        'chua_giao': lead.filter(status__in=codes_with('lead_status', 'queue'), tele__isnull=True, sale__isnull=True).count(),
        'dang_hen': qs.filter(pk__in=calling.open_callbacks('tele').values('customer')).count(),
        'round1_value': r1_value if sc else None,
        'round1_paid': r1_paid if sc else None,
        'round1_debt': r1_debt if sc else None,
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
    if department(user.role) and not user.role.startswith('LEAD_'):   # nhan vien: so cua khach minh cham
        qs = qs.filter(**{department(user.role)[0]: user})

    total = qs.count()

    appts = Appointment.objects.filter(customer__in=qs)
    cham_soc_today = appts.filter(scheduled_at__date=today).count()
    nhac_lich_today = appts.filter(scheduled_at__date__gt=today).count()
    tai_kham_due = appts.filter(visit_type='tai_kham', scheduled_at__date__lte=today).count()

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
        'goi_cham_soc': goi_cham_soc,
        'nhac_dat_lich': nhac_dat_lich,
        'sap_het': sap_het,
        'co_lich': co_lich,
        'khieu_nai': qs.filter(care_status='khieu_nai').count(),
        'dang_theo': qs.filter(care_status='dang_theo').count(),
        'can': sum(1 for f in flags if f['kind'] not in ('ok', 'muted', 'wait')),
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

    see = scope(user, 'customers.view_money')
    m = money.sums(money.sold(customer__in=qs.order_by().values('pk')).filter(customer_q(user, see, 'customer__')))

    return Response({
        'total':     total,
        'new_month': new_month,
        'cham_soc':  cham_soc,
        'can':       sum(1 for c in qs if calling.care_kind(c) not in ('ok', 'muted', 'wait')),
        'revenue':   m['value'] if see else None,
        'paid':      m['paid'] if see else None,
        'debt':      m['debt'] if see else None,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sale_stats(request):
    """Số trên đầu màn Sale. Nhân viên: khách và đơn của mình. Lead: bộ phận. Quản lý: tất cả. Đơn tính cho người bán, không có thì người lập."""
    from apps.contracts.models import Contract
    user, today, sc = request.user, timezone.localdate(), scope(request.user, 'sale.call')
    if sc is None:
        return Response({'detail': 'Bạn không có quyền xem số của Sale.'}, status=403)
    qs = calling.with_step(calling.visible(user, 'sale')).filter(calling.SALE_SEES)
    orders = Contract.objects.filter(is_deleted=False)
    if sc != 'all':
        who = Q(nguoi_ban=user) | Q(nguoi_ban__isnull=True, created_by=user) if sc == 'mine' else Q(nguoi_ban__role__in=calling.ROLES['sale']) | Q(nguoi_ban__isnull=True, created_by__role__in=calling.ROLES['sale'])
        orders = orders.filter(who)
    approved = orders.filter(approval_status='approved')
    month = approved.filter(approved_at__year=today.year, approved_at__month=today.month)
    see = scope(user, 'customers.view_money') is not None
    m = money.sums(month) if see else {}
    steps = [x for x in qs.values_list('step', flat=True)]
    return Response({'total': len(steps), **{k: steps.count(k) for k in ('cho', 'cc', 'mua')}, 'don': qs.filter(_order=True).count(), 'chot_today': approved.filter(approved_at__date=today).count(),
                     'hd_pending': orders.filter(approval_status__in=['draft', 'pending_kt']).count(), 'hen': qs.filter(pk__in=calling.open_callbacks('sale').values('customer')).count(),
                     'revenue_month': m.get('value'), 'paid': m.get('paid'), 'debt': m.get('debt')})


def _hidden_channels(user):
    """Kenh Khai thac (tu van, gia) can quyen 'notes.consult'."""
    return set() if can(user, 'notes.consult') else {'khai_thac'}


class CustomerNoteListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def paginate_queryset(self, queryset):
        return None if self.request.query_params.get('customer') else super().paginate_queryset(queryset)      # một khách thì trả đủ, không sót ghi chú cũ

    def get_serializer_class(self):
        from .serializers import CustomerNoteSerializer
        return CustomerNoteSerializer

    def get_queryset(self):
        from .models import CustomerNote
        xoa = self.request.query_params.get('deleted') == '1'      # xem lại ghi chú đã xoá: quản lý xem hết, người khác chỉ xem của mình viết
        qs = CustomerNote.objects.filter(is_deleted=xoa).select_related('author', 'deleted_by')
        if xoa and not can(self.request.user, 'notes.manage'):
            qs = qs.filter(author=self.request.user)
        cid = self.request.query_params.get('customer')
        channel = self.request.query_params.get('channel')
        appointment = self.request.query_params.get('appointment')
        if cid:         qs = qs.filter(customer_id=cid)
        if channel:     qs = qs.filter(channel=channel)
        if appointment: qs = qs.filter(appointment_id=appointment)
        hidden = _hidden_channels(self.request.user)
        if hidden:
            qs = qs.exclude(channel__in=hidden)
        return qs.filter(customer__in=_customer_queryset(self.request.user))

    def perform_create(self, serializer):
        from rest_framework.exceptions import PermissionDenied
        channel = serializer.validated_data.get('channel', 'khai_thac')
        if channel in _hidden_channels(self.request.user):
            raise PermissionDenied('Bạn không có quyền ghi vào kênh này.')
        user = self.request.user
        if not get_viewable_customer(user, serializer.validated_data['customer'].id):
            raise PermissionDenied('Khách này ngoài phạm vi của bạn.')
        appt = serializer.validated_data.get('appointment')
        if appt and not type(appt).objects.filter(appointment_q(user, scope(user, 'appointments.read')), pk=appt.pk).exists():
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
        if note.author_id != u.id and not can(u, 'notes.manage'):
            return Response({'detail': 'Chỉ người tạo ghi chú hoặc quản lý mới được xóa.'}, status=403)
        note.is_deleted, note.deleted_by, note.deleted_at = True, u, timezone.now()
        note.save(update_fields=['is_deleted', 'deleted_by', 'deleted_at'])
        return Response(status=204)


# ===== LE TAN: tim khach (chi khach DA CO LIEU TRINH) + context khi dat lich =====


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def letan_search(request):
    """GET /api/customers/letan-search/?q=  — Le tan tim khach DA TUNG TOI CO SO
    (co >=1 luot hen) HOAC da co lieu trinh. KHONG tra lead cold cua Tele (chua tung
    co luot hen -> tranh mau thuan quy trinh). Nho vay khach 'chua chot' (co luot hen,
    chua co lieu trinh) van tim lai duoc de mo lai ho so, khoi nhap lai."""
    if not can(request.user, 'appointments.reception'):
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
    if not can(request.user, 'appointments.reception'):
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
    from .complaints import reminders
    nhac = reminders([c.pk])[c.pk]
    if c.care_status == 'khieu_nai' or nhac:
        luu_y = {'type': 'khieu_nai', 'text': '. '.join(x['text'] for x in nhac) or 'Khách đang có khiếu nại, hỏi thăm khách trước.'}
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
    if not can(request.user, 'customers.merge'):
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
            'anh':        CustomerImage.all_objects.filter(customer=source).update(customer=target, drive_move=True),
            'lich_su_goi': source.calls.update(customer=target),
            'hen_goi':    source.callbacks.update(customer=target),
            'hoan_so':    source.return_requests.update(customer=target),
            'ghi_chu':    source.note_entries.update(customer=target),
            'nhan_lai':   source.touches.update(customer=target),
            'dong_y_anh': source.photo_consents.update(customer=target),
            'khieu_nai':  source.complaints.update(customer=target),
            'xin_anh':    source.photo_requests.update(customer=target),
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
        if target.program_id is None and source.program_id:
            target.program, target.program_at = source.program, source.program_at
        if not (target.mkt_ad_id or target.mkt_post_id):
            target.mkt_ad, target.mkt_post, target.mkt_channel = source.mkt_ad, source.mkt_post, source.mkt_channel
        target.save(update_fields=['call_count', 'program', 'program_at', 'mkt_ad', 'mkt_post', 'mkt_channel'])
        from .complaints import sync_care
        sync_care(target, request.user)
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
