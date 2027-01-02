import re

from django.db import transaction
from rest_framework import serializers
from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import check_methods
from apps.quyen.services import customer_in_scope, scope
from .ledger import rebuild_lines
from .money import order_debt
from .models import Contract, ContractLine, SessionEntry, TreatmentCourse, TreatmentSession


REJECTED = re.compile(r'^\[Từ chối: (.*)\]$', re.M)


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
    item_names = serializers.SerializerMethodField()
    reject_reason = serializers.SerializerMethodField()     # lần từ chối gần nhất
    reject_count = serializers.SerializerMethodField()
    held_amount = serializers.IntegerField(read_only=True)   # tiền của khách đang giữ
    returned_value = serializers.IntegerField(read_only=True)
    refunded = serializers.SerializerMethodField()           # tiền đã trả lại khách
    waiting_refund = serializers.SerializerMethodField()
    tax_groups = serializers.SerializerMethodField()         # nhóm thuế có trong đơn
    invoice_no = serializers.SerializerMethodField()
    created_by_role = serializers.CharField(source='created_by.role', read_only=True, default='')

    class Meta:
        model = Contract
        fields = [
            'id', 'contract_no', 'customer', 'customer_name', 'customer_phone', 'item_names',
            'total_amount', 'discount_amount', 'final_amount',
            'payment_method', 'payment_method_display',
            'cash_amount', 'transfer_amount',
            'payment_status', 'payment_status_display',
            'thuc_thu', 'cho_giai_ngan', 'con_no', 'phi', 'thuc_ve_bank', 'httt_thuc_te',
            'nguoi_ban', 'nguoi_ban_name',
            'clinic', 'clinic_name',
            'approval_status', 'approval_status_display',
            'created_by_name', 'approved_by_name', 'approved_at',
            'created_at', 'cancel_reason', 'held_amount', 'returned_value', 'refunded', 'waiting_refund', 'sale_round', 'reject_reason', 'reject_count', 'created_by_role',
            'due_date', 'tax_groups', 'invoice_no', 'invoice_info',
        ]

    # view tu choi ghi '[Từ chối: ly do]' vao cuoi notes
    def get_reject_reason(self, obj):
        found = REJECTED.findall(obj.notes or '')
        return found[-1] if found else ''

    def get_reject_count(self, obj):
        return len(REJECTED.findall(obj.notes or ''))

    def get_tax_groups(self, obj):
        from .taxes import split
        return sorted(split(obj))

    def get_invoice_no(self, obj):
        return ', '.join(i.number for i in obj.invoices.all() if not i.void_at)

    def get_refunded(self, obj):
        return int(sum(r.amount for r in obj.paid_refunds))

    def get_waiting_refund(self, obj):
        r = obj.active_refund
        return r.code if r else ''

    def get_item_names(self, obj):
        return ', '.join(str(i.get('name')) for i in (obj.items or []) if isinstance(i, dict) and i.get('name'))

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
        return order_debt(obj)          # dinh nghia: contracts/money.py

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
            'installment_amount', 'installment_info', 'card_amount', 'card_info',
        ]


def _check_items(items):
    """Dich vu / san pham trong don phai con that, neu khong khach mat buoi ma khong ai biet."""
    from apps.inventory.models import Product
    from apps.services.models import Service
    for key, model, label in (('service_id', Service, 'Dịch vụ'), ('product_id', Product, 'Sản phẩm')):
        for i in items:
            v = i.get(key)
            if v and not (str(v).isdigit() and model.objects.filter(pk=int(v)).exists()):
                raise serializers.ValidationError(f'{label} "{i.get("name") or v}" không còn trong danh mục, chọn lại.')
    return items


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
    complaint_offer = serializers.IntegerField(required=False, allow_null=True, write_only=True)      # mức giảm đền bù khiếu nại

    class Meta:
        model = Contract
        fields = [
            'id', 'contract_no', 'complaint_offer',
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

    def validate_items(self, items):
        return _check_items(items)

    def validate_customer(self, customer):
        user = self.context['request'].user
        if not customer_in_scope(user, customer, scope(user, 'contracts.read')):
            raise serializers.ValidationError('Bạn chỉ tạo HĐ cho khách trong phạm vi mình phụ trách.')
        return customer

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        # Dong dau co so: noi khach den (lich hen), khong co lich thi co so cua nguoi tao
        appt = validated_data.get('appointment')
        validated_data['clinic'] = (appt.clinic if appt else None) or self.context['request'].user.home_clinic
        validated_data['contract_no'] = next_code('contract', validated_data['clinic'].id if validated_data['clinic'] else None)
        # Nguoi ban mac dinh = nguoi tao neu khong chon
        if not validated_data.get('nguoi_ban'):
            validated_data['nguoi_ban'] = self.context['request'].user
        validated_data['approval_status'] = 'draft'

        offer = validated_data.pop('complaint_offer', None)
        with transaction.atomic():
            contract = super().create(validated_data)
            if offer:
                from apps.customers.complaints import use_discount
                use_discount(contract.created_by, contract.customer, offer, contract, contract.discount_amount)
            rebuild_lines(contract)
            log(contract.created_by, 'contract.create', contract, summary=f'Tạo đơn {contract.contract_no}')

        return contract


EDITABLE = ('draft', 'rejected')


class ContractUpdateSerializer(serializers.ModelSerializer):
    """Cập nhật đơn nháp hoặc đơn bị từ chối (sửa xong thành nháp, gửi duyệt lại)."""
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

    def validate_items(self, items):
        if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
            raise serializers.ValidationError('Đơn phải có ít nhất một dòng.')
        return _check_items(items)

    def validate(self, attrs):
        if self.instance.approval_status not in EDITABLE:
            raise serializers.ValidationError({'detail': 'Đơn đã gửi duyệt thì không sửa được. Kế toán từ chối kèm lý do, người bán sửa rồi gửi lại.'})
        if TreatmentSession.objects.filter(course__contract=self.instance, course__is_deleted=False, is_deleted=False).exists():
            raise serializers.ValidationError({'detail': 'Đơn này đã làm buổi cho khách nên không sửa được. Tạo đơn mới cho phần thay đổi.'})
        if attrs.get('payment_method', self.instance.payment_method) != self.instance.payment_method:
            _check_methods(attrs, self.instance.clinic_id)
        return attrs

    def update(self, instance, validated_data):
        with transaction.atomic():
            was = instance.approval_status
            instance = Contract.objects.select_for_update().get(pk=instance.pk)
            if instance.approval_status != was:
                raise serializers.ValidationError({'detail': 'Đơn vừa được người khác xử lý, tải lại rồi thử tiếp.'})
            if was == 'rejected':
                instance.approval_status, instance.approved_by, instance.approved_at = 'draft', None, None
                if 'notes' in validated_data and '[Từ chối: ' not in validated_data['notes']:     # giu vet cac lan tu choi
                    validated_data['notes'] = '\n'.join([validated_data['notes']] + [f'[Từ chối: {r}]' for r in REJECTED.findall(instance.notes)]).strip()
            before = int(instance.final_amount)
            contract = super().update(instance, validated_data)
            log(self.context['request'].user, 'contract.edit', contract, summary=f'Sửa đơn {contract.contract_no}',
                changes={'final_amount': [before, int(contract.final_amount)]} if before != int(contract.final_amount) else {})
            rebuild_lines(contract)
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
    contract_status = serializers.CharField(source='contract.approval_status', read_only=True)
    contract_no = serializers.CharField(source='contract.contract_no', read_only=True)
    usable = serializers.BooleanField(read_only=True)
    locked = serializers.IntegerField(read_only=True)     # buổi khoá chờ hoàn tiền
    adjusted = serializers.SerializerMethodField()        # tổng buổi đã điều chỉnh
    con_lai = serializers.IntegerField(read_only=True)    # buổi khách còn, kể cả gói đã hết hạn
    expired = serializers.BooleanField(read_only=True)
    value = serializers.SerializerMethodField()

    class Meta:
        model = TreatmentCourse
        fields = ['id', 'contract', 'customer', 'customer_name', 'service', 'service_name',
                  'so_buoi', 'so_buoi_da_dung', 'buoi_con_lai', 'adjusted', 'locked', 'contract_status', 'contract_no', 'usable', 'con_lai', 'valid_months', 'expires_on', 'expired', 'value', 'note', 'sessions', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_value(self, obj):
        """Tiền của các buổi còn lại, chỉ cho người xem được đơn này."""
        from .refunds import left_value
        from .views import _contract_queryset
        if not hasattr(self, '_seen'):
            self._seen = {}
        if obj.contract_id not in self._seen:
            self._seen[obj.contract_id] = _contract_queryset(self.context['request'].user).filter(pk=obj.contract_id).exists()
        return left_value(obj) if self._seen[obj.contract_id] else None

    def get_adjusted(self, obj):
        return sum(e.change for e in obj.entries.all() if e.kind == 'dieu_chinh')


class ContractLineSerializer(serializers.ModelSerializer):
    amount = serializers.IntegerField(read_only=True)
    used = serializers.SerializerMethodField()
    left = serializers.SerializerMethodField()
    locked = serializers.SerializerMethodField()
    delivery = serializers.SerializerMethodField()

    class Meta:
        model = ContractLine
        fields = ['id', 'kind', 'name', 'qty', 'price', 'discount', 'amount', 'is_gift', 'used', 'left', 'locked', 'delivery']

    def _course(self, obj):
        return next((c for c in obj.courses.all() if not c.is_deleted), None)

    def get_used(self, obj):
        c = self._course(obj)
        return c.so_buoi_da_dung if c else None

    def get_left(self, obj):
        c = self._course(obj)
        return max(0, c.so_du) if c else None

    def get_locked(self, obj):
        c = self._course(obj)
        return c.locked if c else 0

    def get_delivery(self, obj):
        items = obj.contract.items or []
        if obj.kind != 'product' or obj.position >= len(items):
            return None
        return items[obj.position].get('delivery_status')


class SessionEntrySerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    service_name = serializers.CharField(source='course.service.name', read_only=True)
    contract_no = serializers.CharField(source='course.contract.contract_no', read_only=True)
    appointment = serializers.IntegerField(source='session.appointment_id', read_only=True, default=None)

    class Meta:
        model = SessionEntry
        fields = ['id', 'course', 'contract_no', 'service_name', 'kind', 'kind_display', 'before', 'change', 'after',
                  'doc', 'appointment', 'reason', 'actor_name', 'date', 'is_backfill']
