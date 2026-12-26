from django.db import transaction
from rest_framework import serializers
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import check_methods
from apps.quyen.services import customer_in_scope, scope
from .models import Contract, TreatmentCourse, TreatmentSession


class ContractItemSerializer(serializers.Serializer):
    """Dịch vụ trong HĐ — lưu vào JSONField items."""
    service_id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(max_length=200)
    sessions = serializers.IntegerField(min_value=1, default=1)
    price = serializers.DecimalField(max_digits=15, decimal_places=0)
    discount = serializers.DecimalField(max_digits=15, decimal_places=0, default=0)

    def validate(self, attrs):
        if attrs.get('discount', 0) > attrs['price']:
            raise serializers.ValidationError('Chiết khấu không được vượt giá dịch vụ.')
        return attrs


class ContractListSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    created_by_name = serializers.CharField(source='created_by.display_name', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.display_name', read_only=True)
    approval_status_display = serializers.CharField(source='get_approval_status_display', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)
    payment_method_display = serializers.CharField(source='get_payment_method_display', read_only=True)
    nguoi_ban_name = serializers.CharField(source='nguoi_ban.display_name', read_only=True)
    clinic_name = serializers.CharField(source='clinic.name', read_only=True, default=None)
    # Tính sẵn từ Payment thật (đối soát) — KHÔNG dùng field cố định payment_status/payment_method
    thuc_thu = serializers.SerializerMethodField()          # Khách đã trả (gross) — cho công nợ
    cho_giai_ngan = serializers.SerializerMethodField()     # Trả góp đang chờ giải ngân
    con_no = serializers.SerializerMethodField()            # Khách còn nợ PK
    phi = serializers.SerializerMethodField()               # Phí (VNPAY/trả góp) — chi phí PK
    thuc_ve_bank = serializers.SerializerMethodField()      # Tiền thực về két/bank (net = khách trả − phí)
    httt_thuc_te = serializers.SerializerMethodField()

    class Meta:
        model = Contract
        fields = [
            'id', 'contract_no', 'customer', 'customer_name', 'customer_phone',
            'total_amount', 'discount_amount', 'final_amount',
            'payment_method', 'payment_method_display',
            'cash_amount', 'transfer_amount',
            'payment_status', 'payment_status_display',
            'thuc_thu', 'cho_giai_ngan', 'con_no', 'phi', 'thuc_ve_bank', 'httt_thuc_te',
            'nguoi_ban', 'nguoi_ban_name',
            'clinic', 'clinic_name',
            'approval_status', 'approval_status_display',
            'created_by_name', 'approved_by_name', 'approved_at',
            'created_at',
        ]

    def _applied_deposit(self, obj):
        # Coc da tru vao HD nay (da_dung) — tinh nhu khach da tra, KHONG doi doanh thu
        return int(sum(d.amount for d in obj.applied_deposits.filter(status='da_dung')))

    def get_thuc_thu(self, obj):
        # KHÁCH ĐÃ TRẢ (gross): TM+CK+Thẻ + trả góp đã giải ngân + CỌC đã trừ. Phí KHÔNG trừ ở đây (dùng cho công nợ).
        return int(sum(p.settled_total for p in obj.payments.all())) + self._applied_deposit(obj)

    def get_cho_giai_ngan(self, obj):
        # Trả góp đã chốt nhưng tiền chưa về két
        return int(sum(p.pending_total for p in obj.payments.all()))

    def get_con_no(self, obj):
        # Khách CÒN NỢ PK = final − (đã chốt thu TM+CK+Thẻ+trả góp + CỌC đã trừ).
        return int(obj.final_amount) - int(sum(p.total for p in obj.payments.all())) - self._applied_deposit(obj)

    def get_phi(self, obj):
        # Phí VNPAY/trả góp PK chịu — CHI PHÍ PK, không đụng doanh thu/lương
        return int(sum(p.fee_total for p in obj.payments.all()))

    def get_thuc_ve_bank(self, obj):
        # Tiền thực về két/bank = khách đã trả (gross) − phí
        return int(sum(p.net_settled for p in obj.payments.all()))

    def get_httt_thuc_te(self, obj):
        ps = obj.payments.all()
        tm = sum(p.cash_amount for p in ps)
        ck = sum(p.transfer_amount for p in ps)
        card = sum(p.card_amount for p in ps)
        tg = sum(p.installment_amount for p in ps)
        labels = []
        if tm:
            labels.append('Tiền mặt')
        if ck:
            labels.append('Chuyển khoản')
        if card:
            labels.append('Thẻ')
        if tg:
            labels.append('Trả góp')
        if not labels:
            return '—'
        if len(labels) == 1:
            return labels[0]
        short = {'Tiền mặt': 'TM', 'Chuyển khoản': 'CK', 'Thẻ': 'Thẻ', 'Trả góp': 'Trả góp'}
        return ' + '.join(short[l] for l in labels)


class ContractDetailSerializer(ContractListSerializer):
    items_detail = serializers.JSONField(source='items', read_only=True)
    promotions_detail = serializers.JSONField(source='promotions', read_only=True)
    gifts_detail = serializers.JSONField(source='gifts', read_only=True)

    class Meta(ContractListSerializer.Meta):
        fields = ContractListSerializer.Meta.fields + [
            'appointment', 'items_detail', 'promotions_detail', 'gifts_detail', 'notes',
        ]


def _check_methods(attrs, clinic_id):
    pm = attrs.get('payment_method')
    check_methods(clinic_id, {
        'cash': pm in ('cash', 'combined') or attrs.get('cash_amount'), 'transfer': pm in ('transfer', 'combined') or attrs.get('transfer_amount'),
        'card': pm == 'card' or attrs.get('card_amount'), 'installment': pm == 'installment' or attrs.get('installment_amount')})


class ContractCreateSerializer(serializers.ModelSerializer):
    """Tạo HĐ nháp — Sale/CSKH."""
    items = serializers.ListField(child=serializers.DictField(), min_length=1)
    promotions = serializers.ListField(child=serializers.DictField(), required=False, default=list)
    gifts = serializers.ListField(child=serializers.DictField(), required=False, default=list)

    class Meta:
        model = Contract
        fields = [
            'id', 'contract_no',
            'customer', 'appointment', 'items', 'promotions', 'gifts',
            'total_amount', 'discount_amount', 'final_amount', 'sale_round', 'so_buoi',
            'payment_method', 'cash_amount', 'transfer_amount',
            'installment_amount', 'installment_info',
            'card_amount', 'card_info', 'notes', 'nguoi_ban',
        ]
        read_only_fields = ['id', 'contract_no']

    def validate(self, attrs):
        pm = attrs.get('payment_method')
        _check_methods(attrs, self.context['request'].user.home_clinic_id)
        if pm == 'cash' and attrs.get('transfer_amount', 0) > 0:
            raise serializers.ValidationError('Thanh toán tiền mặt không có chuyển khoản.')
        if pm == 'transfer' and attrs.get('cash_amount', 0) > 0:
            raise serializers.ValidationError('Thanh toán CK không có tiền mặt.')
        if pm == 'combined':
            total = attrs.get('cash_amount', 0) + attrs.get('transfer_amount', 0)
            if total != attrs.get('final_amount', 0):
                raise serializers.ValidationError('Tiền mặt + CK phải bằng tổng thanh toán.')
        return attrs

    def validate_customer(self, customer):
        user = self.context['request'].user
        if not customer_in_scope(user, customer, scope(user, 'contracts.read')):
            raise serializers.ValidationError('Bạn chỉ tạo HĐ cho khách trong phạm vi mình phụ trách.')
        return customer

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        validated_data['clinic'] = self.context['request'].user.home_clinic  # Dot 2C: dong dau co so
        validated_data['contract_no'] = next_code('contract', self.context['request'].user.home_clinic_id)
        # Nguoi ban mac dinh = nguoi tao neu khong chon
        if not validated_data.get('nguoi_ban'):
            validated_data['nguoi_ban'] = self.context['request'].user
        validated_data['approval_status'] = 'draft'

        with transaction.atomic():
            contract = super().create(validated_data)
            for item in (contract.items or []):
                service_id = item.get('service_id')
                if service_id:
                    TreatmentCourse.objects.create(
                        contract=contract,
                        customer=contract.customer,
                        service_id=service_id,
                        so_buoi=item.get('sessions', 1),
                    )

        return contract


class ContractUpdateSerializer(serializers.ModelSerializer):
    """Cập nhật HĐ nháp (chỉ khi draft)."""
    class Meta:
        model = Contract
        fields = [
            'items', 'promotions', 'gifts',
            'total_amount', 'discount_amount', 'final_amount', 'sale_round', 'so_buoi',
            'payment_method', 'cash_amount', 'transfer_amount',
            'installment_amount', 'installment_info',
            'card_amount', 'card_info', 'notes', 'nguoi_ban',
        ]
        read_only_fields = ['id', 'contract_no']

    def validate(self, attrs):
        if self.instance and self.instance.approval_status != 'draft':
            raise serializers.ValidationError('Chỉ cập nhật được HĐ ở trạng thái Nháp.')
        if attrs.get('payment_method', self.instance.payment_method) != self.instance.payment_method:
            _check_methods(attrs, self.instance.clinic_id)
        return attrs

    def update(self, instance, validated_data):
        with transaction.atomic():
            contract = super().update(instance, validated_data)
            # Soft-delete các TreatmentCourse cũ
            TreatmentCourse.objects.filter(contract=contract, is_deleted=False).update(is_deleted=True)
            # Tạo lại từ items mới
            for item in (contract.items or []):
                service_id = item.get('service_id')
                if service_id:
                    TreatmentCourse.objects.create(
                        contract=contract,
                        customer=contract.customer,
                        service_id=service_id,
                        so_buoi=item.get('sessions', 1),
                    )
        return contract


class TreatmentSessionSerializer(serializers.ModelSerializer):
    ktv_name = serializers.CharField(source='ktv.display_name', read_only=True)
    time           = serializers.SerializerMethodField()
    bs_dieu_tri_name = serializers.SerializerMethodField()
    room_name      = serializers.SerializerMethodField()

    class Meta:
        model = TreatmentSession
        fields = ['id', 'course', 'appointment', 'date', 'time', 'ktv', 'ktv_name',
                  'bs_dieu_tri_name', 'room_name', 'notes', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_time(self, obj):
        appt = obj.appointment
        if not appt:
            return None
        dt = appt.checked_out_at or appt.scheduled_at
        if not dt:
            return None
        from django.utils import timezone as _tz
        local = _tz.localtime(dt)
        return local.strftime('%H:%M')

    def get_bs_dieu_tri_name(self, obj):
        appt = obj.appointment
        if appt and appt.bs_dieu_tri:
            return appt.bs_dieu_tri.display_name
        return None

    def get_room_name(self, obj):
        appt = obj.appointment
        if appt and appt.room:
            return appt.room.name
        return None


class TreatmentCourseSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='service.name', read_only=True)
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)
    so_buoi_da_dung = serializers.IntegerField(read_only=True)
    buoi_con_lai = serializers.IntegerField(read_only=True)
    sessions = TreatmentSessionSerializer(many=True, read_only=True)

    class Meta:
        model = TreatmentCourse
        fields = ['id', 'contract', 'customer', 'customer_name', 'service', 'service_name',
                  'so_buoi', 'so_buoi_da_dung', 'buoi_con_lai', 'note', 'sessions', 'created_at']
        read_only_fields = ['id', 'created_at']
