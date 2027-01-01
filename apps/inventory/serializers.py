from rest_framework import serializers

from apps.cauhinh.services import catalog_items, catalog_name, check_catalog_code
from apps.quyen.services import can

from .models import Product, StockEntry, StockEntryLine, Supplier, SupplierPayment


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ['id', 'name', 'phone', 'tax_code', 'email', 'address', 'bank', 'note', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']

    def validate_name(self, v):
        if Supplier.objects.filter(name__iexact=v.strip()).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError('Nhà cung cấp này đã có.')
        return v.strip()


class ProductSerializer(serializers.ModelSerializer):
    category_display = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()
    here = serializers.SerializerMethodField()          # tồn còn dùng được ở cơ sở đang hỏi (?clinic=)

    class Meta:
        model = Product
        fields = ['id', 'name', 'sku', 'barcode', 'unit', 'pack_unit', 'pack_size', 'category', 'category_display', 'cost_price', 'sell_price', 'stock', 'here', 'min_stock', 'min_by',
                  'track_lot', 'is_low_stock', 'is_prescription', 'is_active', 'tax_group', 'created_at']
        read_only_fields = ['id', 'cost_price', 'stock', 'created_at']

    def get_category_display(self, obj):
        return catalog_name('stock_group', obj.category)

    def get_is_low_stock(self, obj):
        return obj.stock <= obj.min_stock

    def get_here(self, obj):
        here = self.context.get('here')
        return None if here is None else here.get(obj.pk, 0)

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if not can(getattr(self.context.get('request'), 'user', None), 'inventory.cost'):   # nguoi ban khong thay gia von
            data['cost_price'] = None
        return data

    def validate_category(self, v):
        return check_catalog_code('stock_group', v, getattr(self.instance, 'category', None))

    def validate_tax_group(self, v):
        return check_catalog_code('tax_group', v, getattr(self.instance, 'tax_group', None)) if v else ''

    def validate_min_by(self, v):
        if not isinstance(v, dict) or any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in v.values()):
            raise serializers.ValidationError('Mức tối thiểu phải là số nguyên, không âm.')
        return {str(k): n for k, n in v.items()}

    def validate(self, d):
        old = self.instance
        get = lambda k: d.get(k, getattr(old, k, None) if old else None)
        for k in ('sell_price', 'min_stock'):
            if k in d and d[k] < 0:
                raise serializers.ValidationError({'detail': 'Giá và mức tối thiểu không được âm.'})
        names = {i.name for i in catalog_items('stock_unit')}
        for k in ('unit', 'pack_unit'):
            if k in d and d[k] and d[k] not in names and d[k] != getattr(old, k, None) and old is not None:
                raise serializers.ValidationError({'detail': 'Chọn đơn vị trong danh mục.'})
        if old and 'unit' in d and d['unit'] != old.unit and old.movements.exists():
            raise serializers.ValidationError({'detail': 'Hàng đã có nhập xuất nên không đổi đơn vị tính được.'})
        if 'pack_size' in d or 'pack_unit' in d:
            if get('pack_unit') and (get('pack_size') or 0) < 2:
                raise serializers.ValidationError({'detail': 'Một đơn vị lớn phải bằng ít nhất 2 đơn vị tính.'})
            if not get('pack_unit'):
                d['pack_size'] = 1
        for k, what in (('sku', 'Mã hàng'), ('barcode', 'Mã vạch')):
            v = (d.get(k) or '').strip()
            if k in d:
                d[k] = v
            if v and (not old or v != getattr(old, k)) and Product.objects.filter(is_deleted=False, **{k: v}).exclude(pk=getattr(old, 'pk', None)).exists():
                raise serializers.ValidationError({'detail': f'{what} này đã có ở hàng khác.'})
        return d


class StockEntryLineSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = StockEntryLine
        fields = ['id', 'product', 'product_name', 'qty', 'cost_price', 'is_gift']


class StockEntrySerializer(serializers.ModelSerializer):
    """Phiếu nhập cho màn công nợ nhà cung cấp."""
    lines = StockEntryLineSerializer(many=True, read_only=True)
    supplier_name = serializers.CharField(source='supplier.name', read_only=True, default='')
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)
    created_by_name = serializers.CharField(source='created_by.display_name', read_only=True, default='')

    class Meta:
        model = StockEntry
        fields = ['id', 'kind', 'entry_no', 'supplier', 'supplier_name', 'date', 'attachment', 'payment_status', 'payment_status_display', 'total_cost', 'note',
                  'lines', 'created_by_name', 'created_at']


class SupplierPaymentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source='supplier.name', read_only=True)

    class Meta:
        model = SupplierPayment
        fields = ['id', 'supplier', 'supplier_name', 'entry', 'amount', 'method', 'date', 'note', 'created_at']
        read_only_fields = ['id', 'created_at']
