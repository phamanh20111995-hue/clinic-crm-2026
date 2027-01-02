from rest_framework import serializers
from django.utils import timezone
from .models import Appointment, DayNote
from apps.cauhinh.services import check_catalog_code, get_setting
from apps.customers.serializers import CustomerListSerializer, VisitCustomerSerializer
from apps.quyen.services import appointment_in_scope, can, scope


class DayNoteSerializer(serializers.ModelSerializer):
    updated_by_name = serializers.CharField(source='updated_by.display_name', read_only=True, default='')

    class Meta:
        model = DayNote
        fields = [
            'id', 'clinic', 'date', 'thong_bao',
            'updated_by_name', 'updated_at',
        ]
        read_only_fields = ['id', 'clinic', 'date', 'updated_by_name', 'updated_at']


class AppointmentListSerializer(serializers.ModelSerializer):
    customer_name      = serializers.CharField(source='customer.full_name', read_only=True)
    customer_phone     = serializers.CharField(source='customer.phone', read_only=True)
    status_display     = serializers.CharField(source='get_status_display', read_only=True)
    visit_type_display = serializers.CharField(source='get_visit_type_display', read_only=True)
    service_name       = serializers.CharField(source='service.name', read_only=True)
    room_name          = serializers.CharField(source='room.name', read_only=True)
    room_floor         = serializers.CharField(source='room.floor.name', read_only=True, default=None)
    treatment_room_name  = serializers.CharField(source='treatment_room.name', read_only=True, default=None)
    treatment_room_floor = serializers.CharField(source='treatment_room.floor.name', read_only=True, default=None)
    machine_names      = serializers.SerializerMethodField()
    service_names      = serializers.SerializerMethodField()
    clinic_name        = serializers.CharField(source='clinic.name', read_only=True, default=None)
    end_reason_name    = serializers.CharField(source='end_reason.name', read_only=True, default=None)

    def get_machine_names(self, obj):
        return [m.name for m in obj.machines.all()]

    def get_service_names(self, obj):
        return [s.name for s in obj.services.all()]
    booked_by_name     = serializers.CharField(source='booked_by.display_name', read_only=True)
    doctor_name        = serializers.CharField(source='doctor.display_name', read_only=True)
    bs_dieu_tri_name   = serializers.CharField(source='bs_dieu_tri.display_name', read_only=True)
    ktv_name           = serializers.CharField(source='ktv.display_name', read_only=True)
    sale_name          = serializers.CharField(source='sale.display_name', read_only=True)
    customer_detail    = CustomerListSerializer(source='customer', read_only=True)
    treatment_course_names = serializers.SerializerMethodField()
    tua_status         = serializers.SerializerMethodField()
    can_edit           = serializers.SerializerMethodField()

    def get_can_edit(self, obj):
        user = getattr(self.context.get('request'), 'user', None)
        return can(user, 'appointments.update') and appointment_in_scope(user, obj, scope(user, 'appointments.read'))

    def get_treatment_course_names(self, obj):
        ids = obj.treatment_course_ids or []
        if not ids:
            return []
        from apps.contracts.models import TreatmentCourse
        by_id = {c.id: (c.service.name if c.service else '') for c in TreatmentCourse.objects.filter(id__in=ids).select_related('service')}
        return [by_id[i] for i in ids if by_id.get(i)]

    def get_tua_status(self, obj):
        # {vai: trang_thai} cho tung vai co chia tua (bo 'huy'). KHONG tra tien — le tan chi thay trang thai.
        out = {}
        for a in obj.tua_allocations.all():
            if a.status != 'huy':
                out[a.role] = a.status
        return out

    class Meta:
        model = Appointment
        fields = [
            'id', 'customer', 'customer_detail', 'customer_name', 'customer_phone',
            'scheduled_at', 'service', 'service_name',
            'status', 'status_display',
            'visit_type', 'visit_type_display',
            'services', 'service_names',
            'room', 'room_name', 'room_floor',
            'treatment_room', 'treatment_room_name', 'treatment_room_floor',
            'machines', 'machine_names',
            'end_reason', 'end_reason_name', 'clinic', 'clinic_name',
            'doctor', 'doctor_name',
            'bs_dieu_tri', 'bs_dieu_tri_name',
            'ktv', 'ktv_name',
            'sale', 'sale_name',
            'booked_by_name', 'is_walkin', 'tua_confirmed', 'tua_status', 'can_edit',
            'tua_confirmed_via_zalo', 'notes', 'treatment_course_ids', 'treatment_course_names',
            'checked_out_at', 'created_at', 'status_changed_at',
            'cancel_reason', 'cancel_note',
        ]


class AppointmentRangeSerializer(AppointmentListSerializer):
    """Như danh sách, phần khách gọn hơn: dùng khi xem nhiều ngày."""
    customer_detail = VisitCustomerSerializer(source='customer', read_only=True)


class AppointmentRowSerializer(AppointmentRangeSerializer):
    """Dòng của màn Lịch hẹn (rows.py nạp sẵn context)."""
    code = serializers.CharField(read_only=True)
    minutes = serializers.IntegerField(source='duration', read_only=True)
    is_new = serializers.SerializerMethodField()
    alerts = serializers.SerializerMethodField()
    reminds = serializers.SerializerMethodField()
    last_note = serializers.SerializerMethodField()
    course_progress = serializers.SerializerMethodField()
    treatment_course_names = serializers.SerializerMethodField()

    def get_is_new(self, obj):
        return not self.context['visits'].get(obj.customer_id)

    def get_alerts(self, obj):
        return self.context['alerts'].get(obj.customer_id, [])

    def get_reminds(self, obj):
        return self.context['reminds'].get(obj.customer_id, [])

    def get_last_note(self, obj):
        return self.context['notes'].get(obj.customer_id, '')

    def _courses(self, obj):
        return [c for c in (self.context['courses'].get(i) for i in obj.treatment_course_ids or []) if c]

    def get_course_progress(self, obj):
        return self._courses(obj)

    def get_treatment_course_names(self, obj):
        return [c['name'] for c in self._courses(obj)]

    class Meta(AppointmentRangeSerializer.Meta):
        fields = AppointmentRangeSerializer.Meta.fields + ['code', 'booked_by', 'minutes', 'arrived_at', 'started_at', 'no_session_reason', 'is_new', 'alerts', 'reminds', 'last_note', 'course_progress']


class BookSerializer(serializers.ModelSerializer):
    """Một form đặt lịch cho mọi bộ phận. now: khách đang ở quầy, vào thẳng hàng chờ."""
    now = serializers.BooleanField(required=False, default=False, write_only=True)
    minutes = serializers.IntegerField(required=False, allow_null=True, min_value=5, max_value=720)

    class Meta:
        model = Appointment
        fields = ['customer', 'scheduled_at', 'minutes', 'services', 'visit_type', 'room', 'doctor', 'sale', 'treatment_room', 'bs_dieu_tri', 'ktv',
                  'machines', 'treatment_course_ids', 'notes', 'now']
        extra_kwargs = {'scheduled_at': {'required': False}, 'services': {'required': False}, 'machines': {'required': False}}

    def validate_visit_type(self, value):
        return check_catalog_code('visit_type', value)

    def validate_treatment_course_ids(self, value):
        return check_courses(self.initial_data.get('customer'), value)

    def validate(self, data):
        if data['customer'].is_deleted:
            raise serializers.ValidationError({'detail': 'Khách này đã xoá.'})
        if data['now']:
            data['scheduled_at'] = timezone.now()
        elif not data.get('scheduled_at'):
            raise serializers.ValidationError({'detail': 'Chọn ngày giờ hẹn.'})
        elif data['scheduled_at'] < timezone.now():
            raise serializers.ValidationError({'detail': 'Giờ hẹn đã qua. Chọn giờ khác.'})
        check_expiry(data.get('treatment_course_ids'), data['scheduled_at'])
        return data


def check_expiry(ids, at):
    """Gói hết hạn trước ngày hẹn thì không đặt được, phải gia hạn trước."""
    from apps.contracts.expiry import clash
    c = clash(ids, timezone.localtime(at).date()) if ids else None
    if c:
        raise serializers.ValidationError({'detail': f'Gói "{c.service.name}" chỉ dùng được tới {c.expires_on:%d/%m/%Y}. Chọn ngày sớm hơn hoặc xin gia hạn ở hồ sơ khách.'})


def check_courses(customer_id, value):
    from apps.contracts.models import TreatmentCourse
    if not isinstance(value, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in value):
        raise serializers.ValidationError('Danh sách gói không hợp lệ.')
    if TreatmentCourse.objects.filter(pk__in=value, customer_id=customer_id, is_deleted=False).count() != len(set(value)):
        raise serializers.ValidationError('Có gói không phải của khách này.')
    return value


class AppointmentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Appointment
        fields = [
            'customer', 'scheduled_at', 'service', 'notes',
            'visit_type', 'room', 'doctor', 'ktv', 'sale',
        ]

    def validate_visit_type(self, value):
        return check_catalog_code('visit_type', value)

    def validate_scheduled_at(self, value):
        if value < timezone.now():
            raise serializers.ValidationError('Không thể đặt lịch trong quá khứ.')
        return value

    def create(self, validated_data):
        validated_data['booked_by'] = self.context['request'].user
        validated_data['clinic'] = self.context['request'].user.home_clinic  # Dot 2B: dong dau co so
        return super().create(validated_data)


class AppointmentUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Appointment
        fields = [
            'scheduled_at', 'minutes', 'service', 'services', 'status', 'visit_type',
            'room', 'treatment_room', 'machines',
            'doctor', 'bs_dieu_tri', 'ktv', 'sale', 'notes',
            'treatment_course_ids', 'cancel_reason', 'cancel_note', 'end_reason',
        ]

    def validate_visit_type(self, value):
        return check_catalog_code('visit_type', value, self.instance.visit_type)

    def validate_treatment_course_ids(self, value):
        return check_courses(self.instance.customer_id, value)

    def validate(self, attrs):
        """'done' chi vao bang checkout (tru buoi + chia tua). Mo lai can quyen 'appointments.reopen'."""
        old, new = self.instance.status, attrs.get('status', self.instance.status)
        if new == 'done' and old != 'done':
            raise serializers.ValidationError({'detail': 'Dùng nút "Hoàn thành" để cho khách về, hệ thống mới trừ buổi và chia tua.'})
        if old == 'done':
            if new != 'done' and not can(self.context['request'].user, 'appointments.reopen'):
                raise serializers.ValidationError({'detail': 'Khách đã về. Muốn mở lại lượt này, nhờ Quản lý.'})
            ids = attrs.get('treatment_course_ids')
            if new == 'done' and ids is not None and ids != self.instance.treatment_course_ids:
                raise serializers.ValidationError({'detail': 'Khách đã về, buổi đã trừ nên không đổi gói được. Nhờ Quản lý mở lại lượt này.'})
        if ('scheduled_at' in attrs and attrs['scheduled_at'] != self.instance.scheduled_at and not self.instance.is_walkin
                and not can(self.context['request'].user, 'appointments.reschedule')
                and get_setting('appt.walkin_edit_only', self.instance.clinic_id)):
            raise serializers.ValidationError({'detail': 'Lịch này do bộ phận khác đặt, bộ phận đó mới đổi giờ được. Bạn chỉ đổi giờ được lịch khách vãng lai.'})
        ids, at = attrs.get('treatment_course_ids'), attrs.get('scheduled_at', self.instance.scheduled_at)
        if new not in ('done', 'cancelled', 'chua_chot') and at != self.instance.scheduled_at:
            check_expiry(self.instance.treatment_course_ids if ids is None else ids, at)
        elif ids:
            check_expiry([i for i in ids if i not in (self.instance.treatment_course_ids or [])], at)
        if 'services' in attrs and 'service' not in attrs:      # dich vu chinh = cai dau trong danh sach
            attrs['service'] = next(iter(attrs['services']), None)
        return self._validate_end(attrs, old, new)

    def _validate_end(self, attrs, old, new):
        """Ket thuc luot (huy / khong den / chua chot): ly do theo danh muc trong Cai dat."""
        reason = attrs.get('end_reason', self.instance.end_reason)
        if new not in ('cancelled', 'chua_chot'):
            if new != old:                      # luot duoc mo lai -> bo ly do cu
                attrs.update(end_reason=None, cancel_reason='', cancel_note='')
            return attrs
        kind = 'chua_chot' if new == 'chua_chot' else (attrs.get('cancel_reason', self.instance.cancel_reason) or 'huy')
        if reason and reason.kind != f'end_{kind}':
            raise serializers.ValidationError({'detail': 'Lý do không thuộc đúng nhóm.'})
        note = attrs.get('cancel_note', self.instance.cancel_note)
        if new != old and not reason and not (note or '').strip() and get_setting(f'end.require_{kind}'):
            raise serializers.ValidationError({'detail': 'Chọn hoặc nhập lý do trước khi kết thúc lượt.'})
        return attrs


class AssignRoomSerializer(serializers.ModelSerializer):
    """
    Used by the assign-room endpoint.
    Accepts room, doctor, ktv, sale, visit_type.
    Automatically derives status from visit_type.
    """
    class Meta:
        model = Appointment
        fields = ['room', 'doctor', 'bs_dieu_tri', 'ktv', 'sale', 'visit_type']

    def validate_visit_type(self, value):
        return check_catalog_code('visit_type', value, self.instance.visit_type)

    def update(self, instance, validated_data):
        instance.visit_type = validated_data.get('visit_type', instance.visit_type)
        return super().update(instance, validated_data)


class WalkInSerializer(serializers.Serializer):
    """Tạo lịch walk-in. Hoặc customer_id (khách đã có / vừa tạo), hoặc full_name+phone (tạo nhanh)."""
    customer_id = serializers.IntegerField(required=False)
    full_name  = serializers.CharField(max_length=200, required=False, allow_blank=True)
    phone      = serializers.CharField(max_length=15, required=False, allow_blank=True)
    gender     = serializers.ChoiceField(choices=[('M', 'Nam'), ('F', 'Nữ')], required=False, allow_blank=True)
    service    = serializers.PrimaryKeyRelatedField(
        queryset=__import__('apps.services.models', fromlist=['Service']).Service.objects.filter(is_active=True),
        required=False, allow_null=True,
    )
    services   = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    room = serializers.PrimaryKeyRelatedField(
        queryset=__import__('apps.clinics.models', fromlist=['Room']).Room.objects.filter(is_active=True),
        required=False, allow_null=True,
    )
    visit_type = serializers.CharField(default='tu_van', required=False)
    scheduled_at = serializers.DateTimeField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    force = serializers.BooleanField(required=False, default=False)  # bo qua canh bao trung lich hom nay

    def validate_visit_type(self, value):
        return check_catalog_code('visit_type', value)

    def validate(self, data):
        if not data.get('customer_id') and not (data.get('full_name') and data.get('phone')):
            raise serializers.ValidationError('Cần chọn khách (customer_id) hoặc nhập họ tên + SĐT.')
        return data
