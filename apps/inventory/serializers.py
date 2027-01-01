from django.db import transaction
from rest_framework import serializers
from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.quyen.services import can
from .models import Supplier, Product, StockEntry, StockEntryLine, StockMovement, SupplierPayment


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ['id', 'name', 'phone', 'note', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']


class ProductSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    profit = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ['id', 'name', 'sku', 'unit', 'category', 'category_display',
                  'cost_price', 'sell_price', 'profit', 'stock', 'min_stock',
                  'is_low_stock', 'is_prescription', 'is_active', 'tax_group', 'created_at']
        read_only_fields = ['id', 'tax_group', 'cost_price', 'stock', 'created_at']

    def get_profit(self, obj):
        return obj.sell_price - obj.cost_price

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if not can(getattr(self.context.get('request'), 'user', None), 'inventory.manage'):   # nguoi ban khong thay gia von
            data['cost_price'] = data['profit'] = None
        return data

    def get_is_low_stock(self, obj):
        return obj.stock <= obj.min_stock


class StockMovementSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)
    reason_display = serializers.CharField(source='get_reason_display', read_only=True)
    after = serializers.IntegerField(read_only=True, default=None)      # tồn sau lần này
    doc = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source='created_by.display_name', read_only=True, default='')

    class Meta:
        model = StockMovement
        fields = ['id', 'product', 'product_name', 'change', 'reason', 'reason_display',
                  'ref_type', 'ref_id', 'cost_at_time', 'note', 'created_at', 'after', 'doc', 'created_by_name']
        read_only_fields = fields

    def get_doc(self, obj):
        return self.context.get('docs', {}).get((obj.ref_type, obj.ref_id), '')


class StockEntryLineSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = StockEntryLine
        fields = ['id', 'product', 'product_name', 'qty', 'cost_price', 'is_gift']


class StockEntrySerializer(serializers.ModelSerializer):
    lines = StockEntryLineSerializer(many=True, read_only=True)
    supplier_name = serializers.CharField(source='supplier.name', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)
    created_by_name = serializers.CharField(source='created_by.display_name', read_only=True, default='')

    class Meta:
        model = StockEntry
        fields = ['id', 'entry_no', 'supplier', 'supplier_name', 'date', 'attachment',
                  'payment_status', 'payment_status_display', 'total_cost', 'note',
                  'lines', 'created_by_name', 'created_at']
        read_only_fields = ['id', 'entry_no', 'total_cost', 'created_at']


class StockEntryCreateSerializer(serializers.ModelSerializer):
    lines = StockEntryLineSerializer(many=True)

    class Meta:
        model = StockEntry
        fields = ['id', 'entry_no', 'supplier', 'date', 'attachment', 'payment_status', 'note', 'lines']
        read_only_fields = ['id', 'entry_no']

    def validate_lines(self, lines):
        if not lines:
            raise serializers.ValidationError('Phiếu nhập phải có ít nhất 1 dòng.')
        if any(x['qty'] <= 0 or x.get('cost_price', 0) < 0 for x in lines):
            raise serializers.ValidationError('Số lượng phải lớn hơn 0, giá không được âm.')
        return lines

    def create(self, validated_data):
        lines_data = validated_data.pop('lines')
        validated_data['entry_no'] = next_code('stock_entry')
        validated_data['created_by'] = self.context['request'].user

        total_cost = 0
        with transaction.atomic():
            entry = StockEntry.objects.create(**validated_data)
            for ld in lines_data:
                product = Product.objects.select_for_update().get(pk=ld['product'].pk)      # một hàng nhiều dòng: đọc lại tồn mới nhất
                qty = ld['qty']
                line_cost = ld.get('cost_price', 0)
                is_gift = ld.get('is_gift', False)
                # Gia von binh quan gia quyen tren TONG SL nhan (gom ca hang NCC tang)
                old_stock = product.stock
                old_cost = product.cost_price
                new_stock = old_stock + qty
                if new_stock > 0:
                    new_cost = (old_stock * old_cost + qty * line_cost) / new_stock
                    product.cost_price = round(new_cost)
                product.stock = new_stock
                product.save(update_fields=['cost_price', 'stock'])
                StockEntryLine.objects.create(entry=entry, product=product, qty=qty,
                                              cost_price=line_cost, is_gift=is_gift)
                StockMovement.objects.create(product=product, change=qty, reason='nhap',
                                             ref_type='stock_entry', ref_id=entry.id,
                                             cost_at_time=line_cost,
                                             created_by=validated_data['created_by'])
                if not is_gift:
                    total_cost += qty * line_cost
            entry.total_cost = total_cost
            entry.save(update_fields=['total_cost'])
            log(validated_data['created_by'], 'stock.entry', entry, summary=f'Nhập kho {entry.entry_no}, {len(lines_data)} mặt hàng')
        return entry


class SupplierPaymentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source='supplier.name', read_only=True)

    class Meta:
        model = SupplierPayment
        fields = ['id', 'supplier', 'supplier_name', 'entry', 'amount', 'method', 'date', 'note', 'created_at']
        read_only_fields = ['id', 'created_at']
