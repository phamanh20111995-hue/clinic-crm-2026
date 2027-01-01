from django.db.models import Q
from django.utils import timezone
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.period import in_period
from apps.quyen.services import can
from apps.quyen.views import needs
from .models import Supplier, Product, StockEntry, StockMovement, SupplierPayment
from .serializers import (
    SupplierSerializer, ProductSerializer, StockEntrySerializer,
    StockEntryCreateSerializer, StockMovementSerializer, SupplierPaymentSerializer,
)

class Pages(PageNumberPagination):
    """Danh mục hàng, phiếu nhập: màn hình tự chia trang nên trả nhiều một lần, trước đây chỉ ra 20 dòng đầu."""
    page_size = 1000


def _can_manage(user):
    return can(user, 'inventory.manage')


class ProductListCreateView(generics.ListCreateAPIView):
    pagination_class = Pages
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Product.objects.filter(is_deleted=False)
        p = self.request.query_params
        if p.get('category'):
            qs = qs.filter(category=p['category'])
        if p.get('search'):
            qs = qs.filter(name__icontains=p['search'])
        if p.get('low_stock') == '1':
            ids = [x.id for x in qs if x.stock <= x.min_stock]
            qs = qs.filter(id__in=ids)
        return qs.order_by('-created_at')

    def create(self, request, *args, **kwargs):
        if not _can_manage(request.user):
            return Response({'detail': 'Không có quyền thêm sản phẩm.'}, status=403)
        return super().create(request, *args, **kwargs)


class ProductDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]
    queryset = Product.objects.filter(is_deleted=False)

    def update(self, request, *args, **kwargs):
        if not _can_manage(request.user):
            return Response({'detail': 'Không có quyền sửa sản phẩm.'}, status=403)
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        fields = ('name', 'sku', 'unit', 'category', 'sell_price', 'min_stock', 'is_prescription', 'is_active')
        before = snapshot(serializer.instance, fields)
        changes = diff(before, snapshot(serializer.save(), fields))
        if changes:
            log(self.request.user, 'product.edit', serializer.instance, summary=f'Sửa hàng {serializer.instance.name}', changes=changes)


class SupplierListCreateView(generics.ListCreateAPIView):
    pagination_class = Pages
    serializer_class = SupplierSerializer
    permission_classes = [IsAuthenticated, needs('inventory.manage')]
    queryset = Supplier.objects.filter(is_active=True).order_by('name')


class StockEntryListCreateView(generics.ListCreateAPIView):
    pagination_class = Pages
    permission_classes = [IsAuthenticated, needs('inventory.manage')]

    def get_serializer_class(self):
        return StockEntryCreateSerializer if self.request.method == 'POST' else StockEntrySerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = StockEntry.objects.filter(is_deleted=False).select_related('supplier', 'created_by').prefetch_related('lines__product').order_by('-created_at')
        if (p.get('supplier') or '').isdigit():
            qs = qs.filter(supplier_id=p['supplier'])
        return in_period(qs, p, 'date', keep=Q(date__isnull=True))


class SupplierPaymentListCreateView(generics.ListCreateAPIView):
    pagination_class = Pages
    serializer_class = SupplierPaymentSerializer
    permission_classes = [IsAuthenticated, needs('inventory.manage')]

    def get_queryset(self):
        qs = SupplierPayment.objects.select_related('supplier')
        supplier_id = self.request.query_params.get('supplier')
        if supplier_id:
            qs = qs.filter(supplier_id=supplier_id)
        return qs.order_by('-created_at')

    def perform_create(self, serializer):
        p = serializer.save(created_by=self.request.user)
        log(self.request.user, 'supplier.pay', p, summary=f'Ghi đã trả {p.supplier.name}, {int(p.amount):,}đ'.replace(',', '.'))


class StockMovementListView(generics.ListAPIView):
    """Sổ kho ?product=&from=&to=. Mỗi dòng có tồn sau lần đó, tính ngược từ tồn hiện tại."""
    serializer_class = StockMovementSerializer
    permission_classes = [IsAuthenticated, needs('inventory.manage')]

    def list(self, request, *args, **kwargs):
        qs = StockMovement.objects.select_related('product', 'created_by').order_by('-created_at', '-id')
        product_id = request.query_params.get('product')
        if product_id:
            qs = qs.filter(product_id=product_id) if product_id.isdigit() else qs.none()
        stock, out = {}, []
        a, b = request.query_params.get('from') or '', request.query_params.get('to') or '9999'
        for m in qs:
            m.after = stock.setdefault(m.product_id, m.product.stock)
            stock[m.product_id] -= m.change
            if a <= timezone.localtime(m.created_at).date().isoformat() <= b:
                out.append(m)
        return Response(StockMovementSerializer(out, many=True, context={'docs': _docs(out)}).data)


def _docs(moves):
    """Mã chứng từ của từng dòng sổ kho."""
    from apps.contracts.models import Contract
    out = {}
    for kind, model, field in (('contract', Contract, 'contract_no'), ('stock_entry', StockEntry, 'entry_no')):
        ids = {m.ref_id for m in moves if m.ref_type == kind}
        out.update({(kind, i): no for i, no in model.objects.filter(pk__in=ids).values_list('id', field)})
    return out


class SupplierDebtView(generics.GenericAPIView):
    """Còn phải trả từng nhà cung cấp = phiếu nhập chưa trả ngay − các lần đã trả. waiting: đề xuất chi đang chờ."""
    permission_classes = [IsAuthenticated, needs('inventory.manage')]
    serializer_class = SupplierSerializer

    def get(self, request):
        from apps.contracts.models import ExpenseRequest
        out = []
        for s in Supplier.objects.prefetch_related('entries', 'payments'):
            entries = [e for e in s.entries.all() if not e.is_deleted]
            if not entries:
                continue
            bought, now = sum(int(e.total_cost) for e in entries), sum(int(e.total_cost) for e in entries if e.payment_status == 'paid')
            later = sum(int(p.amount) for p in s.payments.all())
            wait = ExpenseRequest.objects.filter(supplier=s, is_deleted=False, status__in=('cho_duyet', 'da_duyet')).values_list('code', 'amount')
            last = max(entries, key=lambda e: (str(e.date or ''), e.id))
            out.append({'id': s.id, 'name': s.name, 'phone': s.phone, 'entries': len(entries), 'bought': bought, 'paid': now + later, 'debt': bought - now - later,
                        'last': last.date or timezone.localtime(last.created_at).date(), 'last_no': last.entry_no, 'waiting': [{'code': c, 'amount': int(a)} for c, a in wait]})
        return Response(sorted(out, key=lambda x: -x['debt']))
