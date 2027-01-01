from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db import transaction
from django.db.models import Exists, OuterRef, Q

from .models import Contract, ContractCredit, Payment
from .serializers import (
    ContractListSerializer, ContractDetailSerializer,
    ContractCreateSerializer, ContractUpdateSerializer,
)
from .cashday import check_open
from .debt import default_due
from .payment_api import build_installment
from apps.cauhinh.period import in_period
from apps.audit.services import log
from .ledger import close_contract, open_contract
from .verify import initial_status
from apps.quyen.services import can, contract_q, customer_q, scope
from apps.chat.notifications import notify_event
from apps.accounts.scoping import scope_by_clinic
from apps.customers.pagination import CustomerPagination
from apps.inventory.models import Product, StockMovement


def _contract_queryset(user):
    """Hop dong trong pham vi cua nguoi dung (quyen 'contracts.read')."""
    qs = Contract.objects.filter(is_deleted=False).select_related(
        'customer', 'created_by', 'approved_by', 'appointment'
    )
    qs = scope_by_clinic(qs, user).prefetch_related('payments__installments', 'applied_deposits', 'refunds', 'lines__service', 'lines__product', 'invoices')  # Dot 2C: loc theo co so
    return qs.filter(contract_q(user, scope(user, 'contracts.read')))


class ContractListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/contracts/      — Danh sách HĐ (filter theo role)
    POST /api/contracts/      — Tạo HĐ nháp (SALE / CSKH / Management)
    Query: approval_status, customer_id, payment_status
    """
    permission_classes = [IsAuthenticated]
    pagination_class = CustomerPagination      # nhan ?page_size=

    def get_serializer_class(self):
        return ContractCreateSerializer if self.request.method == 'POST' else ContractListSerializer

    def get_queryset(self):
        qs = _contract_queryset(self.request.user)
        p = self.request.query_params
        if p.get('approval_status'): qs = qs.filter(approval_status=p['approval_status'])
        if p.get('payment_status'):  qs = qs.filter(payment_status=p['payment_status'])
        if p.get('customer_id'):     qs = qs.filter(customer_id=p['customer_id'])
        # Tinh theo ngay tao don, hoac ngay ke toan duyet
        field = 'approved_at__date' if p.get('basis') == 'approved' else 'created_at__date'
        return in_period(qs, p, field).order_by('-created_at', '-id')

    def create(self, request, *args, **kwargs):
        if not can(request.user, 'contracts.create'):
            return Response({'detail': 'Không có quyền tạo hợp đồng.'}, status=403)
        return super().create(request, *args, **kwargs)


class ContractDetailView(generics.RetrieveUpdateAPIView):
    """GET / PATCH /api/contracts/{id}/"""
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _contract_queryset(self.request.user)

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            return ContractUpdateSerializer
        return ContractDetailSerializer

    def update(self, request, *args, **kwargs):
        if not can(request.user, 'contracts.create'):
            return Response({'detail': 'Bạn không có quyền sửa hợp đồng.'}, status=403)
        return super().update(request, *args, **kwargs)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_contract(request, pk):
    """
    POST /api/contracts/{id}/submit/
    Sale/CSKH submit HĐ lên KT duyệt.
    draft → pending_kt
    """
    if not can(request.user, 'contracts.create'):
        return Response({'detail': 'Không có quyền submit.'}, status=403)

    if not _contract_queryset(request.user).filter(pk=pk).exists():
        return Response({'detail': 'Không tìm thấy HĐ.'}, status=404)
    with transaction.atomic():
        contract = Contract.objects.select_for_update().get(pk=pk)     # bam hai lan chi an mot
        if contract.approval_status != 'draft':
            return Response({'detail': f'HĐ đang ở trạng thái {contract.get_approval_status_display()}, không thể submit.'}, status=400)
        contract.approval_status = 'pending_kt'
        contract.save(update_fields=['approval_status'])
        open_contract(contract, request.user)
        log(request.user, 'contract.submit', contract, summary=f'Gửi duyệt đơn {contract.contract_no}')

        # Cập nhật customer status
        contract.customer.status = 'dat_lich'
        contract.customer.save(update_fields=['status', 'updated_at'])

    notify_event('contract_pending', f'HĐ {contract.contract_no} cần duyệt',
                 body=f'KH: {contract.customer.full_name}', data={'contract_id': contract.id})
    return Response(ContractDetailSerializer(contract).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_contract(request, pk):
    """
    POST /api/contracts/{id}/approve/
    KT duyệt HĐ → pending_kt → approved.
    Ghi nhận approved_by, approved_at.
    """
    if not can(request.user, 'contracts.approve'):
        return Response({'detail': 'Chỉ Kế toán mới duyệt HĐ.'}, status=403)

    with transaction.atomic():
        # Khoa dong HD roi moi xet trang thai: 2 nguoi bam duyet cung luc chi 1 nguoi duoc
        contract = Contract.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
        if not contract:
            return Response({'detail': 'Không tìm thấy HĐ.'}, status=404)
        if contract.approval_status != 'pending_kt':
            return Response({'detail': 'HĐ chưa được submit hoặc đã xử lý.'}, status=400)

        contract.approval_status = 'approved'
        contract.approved_by = request.user
        contract.approved_at = timezone.now()
        contract.due_date = contract.due_date or default_due(contract, timezone.localdate())
        contract.save()
        open_contract(contract, None)          # don gui duyet truoc khi co so thi nap so luc nay
        log(request.user, 'contract.approve', contract, summary=f'Duyệt đơn {contract.contract_no}')

        # Chuyển KH vào hàng chờ CSKH hoặc đang chăm sóc nếu đã phân CSKH
        customer = contract.customer
        customer.is_customer = True
        if customer.cskh_id:
            customer.status = 'dang_cham_soc'
        else:
            customer.status = 'cho_phan_cskh'
        customer.save(update_fields=['status', 'is_customer', 'updated_at'])

        # --- Quy doanh thu: snapshot doi ngu an doanh thu (bat bien) ---
        if contract.clinic_id is None and contract.appointment_id:
            _room = getattr(contract.appointment, 'room', None)
            if _room and _room.clinic_id:
                contract.clinic_id = _room.clinic_id
                contract.save(update_fields=['clinic'])
        _region = contract.clinic.region if contract.clinic_id else ''
        # Vai tro "tro luc" an ke tren HD cua khach
        _seed = getattr(customer, 'seed_lead', None)
        _seed = _seed if _seed and _seed.at <= contract.created_at else None      # khach cua seeding thi khong tinh cho Ads, Truc page
        _credit_map = [
            ('TELE', customer.tele_id),
            ('SEEDING', _seed.user_id),
        ] if _seed else [
            ('TELE', customer.tele_id),
            ('ADS', customer.ads_id),
            # Quy uoc: nguoi TAO data chinh la truc page (uu tien truc_page neu da gan)
            ('TRUC_PAGE', getattr(customer, 'truc_page_id', None) or customer.created_by_id),
        ]
        # Nguoi BAN (duoc tinh doanh thu) -> credit theo VAI TRO cua ho
        _role_map = {'SALE': 'SALE', 'LEAD_SALE': 'SALE', 'CSKH': 'CSKH', 'LEAD_CSKH': 'CSKH', 'BS': 'BS', 'KTV': 'KTV'}
        _seller = contract.nguoi_ban or contract.created_by
        if _seller and _role_map.get(getattr(_seller, 'role', '')):
            _credit_map.append((_role_map[_seller.role], _seller.id))
        for _role, _uid in _credit_map:
            if _uid:
                ContractCredit.objects.get_or_create(
                    contract=contract, user_id=_uid, role=_role,
                    defaults={'clinic_id': contract.clinic_id, 'region': _region},
                )

        # --- HD != Thu tien: vat chat hoa "lan thu dau" (TM/CK ghi luc tao HD) thanh 1 Payment ---
        _fc = int(contract.cash_amount or 0)
        _ft = int(contract.transfer_amount or 0)
        _fcard = int(contract.card_amount or 0)
        _cinfo = dict(contract.card_info or {})
        if (_fc + _ft + _fcard) > 0 and not contract.payments.exists():
            if _fc:
                check_open(contract.clinic_id, timezone.localdate())
            Payment.objects.create(
                contract=contract, total=_fc + _ft + _fcard,
                cash_amount=_fc, transfer_amount=_ft,
                card_amount=_fcard, card_fee=int(_cinfo.get('fee') or 0), card_ref=_cinfo.get('ref', ''),
                installment_amount=0,
                received_at=timezone.localdate(), received_by=contract.created_by,
                **initial_status(request.user, contract.created_by_id),
                note='Thu lần đầu khi tạo đơn',
            )

        # --- Tra gop: vat chat hoa phan nha tai tro ganh thanh Payment (cho giai ngan) + Installment ---
        _ia = int(contract.installment_amount or 0)
        if _ia > 0 and not contract.payments.filter(installment_amount__gt=0).exists():
            _info = dict(contract.installment_info or {})
            _ip = Payment.objects.create(
                contract=contract, total=_ia,
                cash_amount=0, transfer_amount=0, installment_amount=_ia,
                received_at=None,  # tien chua ve ket -> set khi xac nhan giai ngan
                received_by=contract.created_by,
                **initial_status(request.user, contract.created_by_id),
                note='Trả góp khi tạo đơn',
            )
            if not _info.get('principal'):
                _info['principal'] = _ia
            build_installment(_ip, _info, timezone.localdate())

        # --- Track 2: xu ly dong SAN PHAM trong items (chi commit khi KT duyet) ---
        items = contract.items or []
        changed = False
        for item in items:
            product_id = item.get('product_id')
            if not product_id or item.get('service_id'):
                continue  # dong dich vu -> bo qua
            if item.get('delivery_status') == 'da_giao':
                continue  # da xu ly truoc do
            qty = int(item.get('qty', 1) or 1)
            is_gift = bool(item.get('is_gift'))
            delivery = item.get('delivery_status') or 'giao_ngay'
            product = Product.objects.select_for_update().filter(id=product_id).first()
            if not product:
                continue
            if is_gift:
                # hang tang: tru ton ngay, doanh thu 0, ghi chi phi khuyen mai
                product.stock = product.stock - qty
                product.save(update_fields=['stock'])
                StockMovement.objects.create(
                    product=product, change=-qty, reason='tang',
                    ref_type='contract', ref_id=contract.id,
                    cost_at_time=product.cost_price, created_by=request.user)
                item['cost_price'] = int(product.cost_price)
                item['delivery_status'] = 'da_giao'
                changed = True
            elif delivery == 'dat_truoc' or product.stock < qty:
                # hang chua ve / khong du ton -> dat truoc, cho giao, chua tru ton
                item['delivery_status'] = 'cho_giao'
                changed = True
            else:
                # co san + giao ngay -> tru ton ngay
                product.stock = product.stock - qty
                product.save(update_fields=['stock'])
                StockMovement.objects.create(
                    product=product, change=-qty, reason='ban',
                    ref_type='contract', ref_id=contract.id,
                    cost_at_time=product.cost_price, created_by=request.user)
                item['cost_price'] = int(product.cost_price)
                item['delivery_status'] = 'da_giao'
                changed = True
        if changed:
            contract.items = items
            contract.save(update_fields=['items'])

    notify_event('contract_approved', f'HĐ {contract.contract_no} đã được duyệt', people=[contract.created_by],
                 body=f'KH: {contract.customer.full_name}', data={'contract_id': contract.id})
    notify_event('contract_care', f'HĐ {contract.contract_no} đã duyệt — KH {contract.customer.full_name} sẵn sàng chăm sóc',
                 data={'contract_id': contract.id, 'customer_id': contract.customer.id})
    return Response(ContractDetailSerializer(contract).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def deliver_contract(request, pk):
    """
    POST /api/contracts/{id}/deliver/
    Giao hang cho dong SAN PHAM dat truoc (delivery_status='cho_giao') -> tru ton, chuyen 'da_giao'.
    Body tuy chon: {"product_id": N} de giao rieng 1 san pham; khong co -> giao tat ca dong du ton.
    Quyen: Sale tao HD hoac Management.
    """
    contract = Contract.objects.filter(pk=pk, is_deleted=False).first()
    if not contract:
        return Response({'detail': 'Không tìm thấy HĐ.'}, status=404)
    if not (contract.created_by_id == request.user.id or can(request.user, 'contracts.manage')):
        return Response({'detail': 'Chỉ Sale của HĐ hoặc Quản lý mới giao hàng.'}, status=403)
    if contract.approval_status != 'approved':
        return Response({'detail': 'HĐ chưa duyệt, không thể giao hàng.'}, status=400)

    only_product = request.data.get('product_id')
    items = contract.items or []
    delivered, thieu_ton = [], []
    with transaction.atomic():
        for item in items:
            product_id = item.get('product_id')
            if not product_id or item.get('service_id'):
                continue
            if item.get('delivery_status') != 'cho_giao':
                continue
            if only_product and str(product_id) != str(only_product):
                continue
            qty = int(item.get('qty', 1) or 1)
            product = Product.objects.select_for_update().filter(id=product_id).first()
            if not product:
                continue
            if product.stock < qty:
                thieu_ton.append(item.get('name') or str(product_id))
                continue
            product.stock = product.stock - qty
            product.save(update_fields=['stock'])
            StockMovement.objects.create(
                product=product, change=-qty, reason='ban',
                ref_type='contract', ref_id=contract.id,
                cost_at_time=product.cost_price, created_by=request.user)
            item['cost_price'] = int(product.cost_price)
            item['delivery_status'] = 'da_giao'
            delivered.append(product.name)
        contract.items = items
        contract.save(update_fields=['items'])
        if delivered:
            log(request.user, 'contract.deliver', contract, summary='Giao hàng: ' + ', '.join(delivered))

    msg = ('Đã giao: ' + ', '.join(delivered)) if delivered else 'Không có dòng nào được giao.'
    if thieu_ton:
        msg += ' | Thiếu tồn (cần nhập kho): ' + ', '.join(thieu_ton)
    return Response({'detail': msg, 'delivered': delivered, 'thieu_ton': thieu_ton})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reject_contract(request, pk):
    """
    POST /api/contracts/{id}/reject/
    KT từ chối HĐ. Body: {"reason": "..."}
    pending_kt → rejected
    """
    if not can(request.user, 'contracts.approve'):
        return Response({'detail': 'Chỉ Kế toán mới từ chối HĐ.'}, status=403)

    reason = str(request.data.get('reason') or '').strip()
    with transaction.atomic():
        contract = Contract.objects.select_for_update().filter(pk=pk, is_deleted=False).first()
        if not contract:
            return Response({'detail': 'Không tìm thấy HĐ.'}, status=404)
        if contract.approval_status != 'pending_kt':
            return Response({'detail': 'HĐ chưa được submit hoặc đã xử lý.'}, status=400)
        if not reason:
            return Response({'detail': 'Vui lòng nhập lý do từ chối.'}, status=400)

        open_contract(contract, None)          # don gui duyet truoc khi co so: nap so khi con dang cho duyet
        contract.approval_status = 'rejected'
        contract.approved_by = request.user
        contract.approved_at = timezone.now()
        contract.notes = (contract.notes + f'\n[Từ chối: {reason}]').strip()
        contract.save()
        close_contract(contract, 'huy', request.user, f'Đơn bị từ chối: {reason}'[:255])
        log(request.user, 'contract.reject', contract, summary=f'Từ chối đơn {contract.contract_no}', reason=reason)

    notify_event('contract_rejected', f'HĐ {contract.contract_no} bị từ chối', people=[contract.created_by],
                 body=reason, data={'contract_id': contract.id, 'customer_id': contract.customer_id})
    return Response(ContractDetailSerializer(contract).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def delete_contract(request, pk):
    """
    POST /api/contracts/{id}/delete/
    Soft delete — chỉ xóa được HĐ draft. CLAUDE.md: không xóa cứng.
    """
    if not can(request.user, 'contracts.create'):
        return Response({'detail': 'Bạn không có quyền xoá hợp đồng nháp.'}, status=403)
    contract = _contract_queryset(request.user).filter(pk=pk).first()
    if not contract:
        return Response({'detail': 'Không tìm thấy HĐ.'}, status=404)
    if contract.approval_status != 'draft':
        return Response({'detail': 'Chỉ xóa được HĐ ở trạng thái Nháp.'}, status=400)
    with transaction.atomic():
        contract.is_deleted = True
        contract.save(update_fields=['is_deleted'])
        contract.courses.filter(is_deleted=False).update(is_deleted=True)   # goi di theo HD
        log(request.user, 'contract.delete', contract, summary=f'Xoá HĐ nháp {contract.contract_no}')
    return Response({'detail': 'Đã xóa HĐ nháp.'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def pending_contracts(request):
    """
    GET /api/contracts/pending/
    KT xem danh sách HĐ chờ duyệt — realtime dashboard.
    """
    if not can(request.user, 'contracts.approve'):
        return Response({'detail': 'Không có quyền.'}, status=403)

    qs = Contract.objects.filter(
        is_deleted=False, approval_status='pending_kt'
    ).select_related('customer', 'created_by').order_by('created_at')

    return Response({
        'count': qs.count(),
        'results': ContractListSerializer(qs, many=True).data,
    })

from rest_framework.permissions import IsAuthenticated
from .models import SessionEntry, TreatmentCourse, TreatmentSession
from .serializers import SessionEntrySerializer, TreatmentCourseSerializer, TreatmentSessionSerializer


def _in_scope(qs, user, prefix):
    """Goi / buoi cua khach minh duoc xem ho so."""
    return qs.filter(customer_q(user, scope(user, 'customers.read'), prefix))


# Goi lieu trinh chi sinh ra tu hop dong, buoi chi ghi khi khach ve (contracts/sessions.py).
# Vi vay 4 API duoi day CHI DOC; dieu chinh buoi se di qua luong duyet rieng.
class TreatmentCourseListCreateView(generics.ListAPIView):
    serializer_class = TreatmentCourseSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CustomerPagination

    def get_queryset(self):
        qs = TreatmentCourse.objects.filter(is_deleted=False).select_related('service', 'customer', 'contract')
        customer_id = self.request.query_params.get('customer')
        contract_id = self.request.query_params.get('contract')
        qs = _in_scope(qs, self.request.user, 'customer__')
        if customer_id:
            qs = qs.filter(customer_id=customer_id)
        if contract_id:
            return qs.filter(contract_id=contract_id)
        # Goi cua HD nhap / tu choi / da xoa: an, tru khi lo da lam buoi (giu lich su)
        used = TreatmentSession.objects.filter(course=OuterRef('pk'), is_deleted=False)
        qs = qs.prefetch_related('entries')
        return qs.filter(Q(contract__is_deleted=False, contract__approval_status__in=(*TreatmentCourse.usable_statuses(), 'cancelled'))
                         | Exists(used))


class TreatmentCourseDetailView(generics.RetrieveAPIView):
    serializer_class = TreatmentCourseSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _in_scope(TreatmentCourse.objects.filter(is_deleted=False), self.request.user, 'customer__')


class TreatmentSessionListCreateView(generics.ListAPIView):
    serializer_class = TreatmentSessionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = _in_scope(TreatmentSession.objects.filter(is_deleted=False).select_related('ktv', 'course'),
                            self.request.user, 'course__customer__')
        course_id = self.request.query_params.get('course')
        if course_id:
            qs = qs.filter(course_id=course_id)
        return qs


class TreatmentSessionDetailView(generics.RetrieveAPIView):
    serializer_class = TreatmentSessionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _in_scope(TreatmentSession.objects.filter(is_deleted=False), self.request.user, 'course__customer__')


class SessionEntryListView(generics.ListAPIView):
    """GET /api/session-entries/?customer=&contract=  Lich su buoi, chi xem."""
    serializer_class = SessionEntrySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CustomerPagination

    def get_queryset(self):
        qs = _in_scope(SessionEntry.objects.select_related('course__service', 'course__contract', 'session'), self.request.user, 'course__customer__')
        for key, field in (('customer', 'course__customer_id'), ('contract', 'course__contract_id')):
            v = self.request.query_params.get(key) or ''
            if v:
                qs = qs.filter(**{field: int(v)}) if v.isdigit() else qs.none()
        return qs
