from rest_framework import serializers
from django.utils import timezone
from apps.duyet.services import can_approve, steps_of
from .models import WorkShift, ShiftAssignment, AttendanceRecord, LeaveRequest


class WorkShiftSerializer(serializers.ModelSerializer):
    name_display = serializers.CharField(source='title', read_only=True)
    label = serializers.CharField(max_length=50, write_only=True, error_messages={'blank': 'Nhập tên ca.'})

    class Meta:
        model = WorkShift
        fields = ('id', 'name', 'name_display', 'label', 'start_time', 'end_time', 'allowed_late_minutes', 'is_active')
        read_only_fields = ('name',)

    def validate(self, attrs):
        get = lambda f: attrs.get(f, getattr(self.instance, f, None))
        if get('end_time') <= get('start_time'):
            raise serializers.ValidationError({'detail': 'Giờ kết thúc phải sau giờ bắt đầu.'})
        if not 0 <= (get('allowed_late_minutes') if get('allowed_late_minutes') is not None else 5) <= 240:
            raise serializers.ValidationError({'detail': 'Số phút cho phép muộn từ 0 đến 240.'})
        if 'label' in attrs and any(s.title.lower() == attrs['label'].strip().lower() for s in WorkShift.objects.all() if s != self.instance):
            raise serializers.ValidationError({'detail': 'Đã có ca tên này.'})
        return attrs

    def create(self, validated_data):
        n = 1
        while WorkShift.objects.filter(name=f'ca{n}').exists():
            n += 1
        return super().create({**validated_data, 'name': f'ca{n}'})


class ShiftAssignmentSerializer(serializers.ModelSerializer):
    shift_detail = WorkShiftSerializer(source='shift', read_only=True)
    user_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    department_display = serializers.SerializerMethodField()
    clinic_name = serializers.SerializerMethodField()

    can_approve = serializers.SerializerMethodField()
    steps = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ShiftAssignment
        fields = (
            'id', 'user', 'user_name', 'clinic', 'clinic_name', 'shift', 'shift_detail', 'date',
            'status', 'status_display', 'approved_by', 'approved_at', 'reject_reason',
            'department_display', 'can_approve', 'approved_by_name', 'steps',
        )
        read_only_fields = ('id',)

    def get_clinic_name(self, obj):
        return obj.clinic.name if obj.clinic_id else ''

    def get_steps(self, obj):
        return steps_of(obj, 'leave')

    def get_can_approve(self, obj):
        return can_approve(getattr(self.context.get('request'), 'user', None), obj, 'leave')

    def get_approved_by_name(self, obj):
        if obj.approved_by:
            return obj.approved_by.get_full_name() or obj.approved_by.email
        return None

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.email

    def get_department_display(self, obj):
        return obj.user.get_role_display() if hasattr(obj.user, 'get_role_display') else (obj.user.role or '')


class ShiftAssignmentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShiftAssignment
        fields = ('user', 'clinic', 'shift', 'date')
        read_only_fields = ('user',)

    def validate(self, attrs):
        user = self.context['request'].user
        if not attrs['shift'].is_active:
            raise serializers.ValidationError({'detail': 'Ca này đã ngưng dùng.'})
        if ShiftAssignment.objects.filter(
            user=user, shift=attrs['shift'], date=attrs['date']
        ).exists():
            raise serializers.ValidationError('Nhân viên đã được phân ca này trong ngày.')
        return attrs


class AttendanceRecordSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    source_display = serializers.CharField(source='get_source_display', read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = (
            'id', 'user', 'user_name', 'date', 'check_in', 'check_out',
            'late_minutes', 'early_minutes', 'status', 'status_display',
            'source', 'source_display', 'manual_reason', 'created_at',
        )
        read_only_fields = ('id', 'created_at')

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.email


class ManualAttendanceSerializer(serializers.Serializer):
    user_id = serializers.IntegerField()
    date = serializers.DateField()
    check_in = serializers.TimeField(required=False, allow_null=True)
    check_out = serializers.TimeField(required=False, allow_null=True)
    status = serializers.ChoiceField(choices=AttendanceRecord.STATUS_CHOICES)
    manual_reason = serializers.CharField()

    def validate(self, attrs):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        if not User.objects.filter(id=attrs['user_id'], is_active=True).exists():
            raise serializers.ValidationError({'user_id': 'Nhân viên không tồn tại.'})
        return attrs


class ZKTecoSyncSerializer(serializers.Serializer):
    """
    Body gửi từ ZKTeco server / middleware:
    {
      "records": [
        {"employee_id": "EMP001", "timestamp": "2026-05-29T08:05:00", "device_id": "DEVICE_01"}
      ]
    }
    """
    records = serializers.ListField(
        child=serializers.DictField(),
        min_length=1,
    )

    def validate_records(self, records):
        required = {'employee_id', 'timestamp'}
        for i, rec in enumerate(records):
            missing = required - rec.keys()
            if missing:
                raise serializers.ValidationError(f'Record {i}: thiếu trường {missing}.')
        return records


class LeaveRequestSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    clinic_name = serializers.SerializerMethodField()
    leave_type_display = serializers.CharField(source='get_leave_type_display', read_only=True)
    duration_type_display = serializers.CharField(source='get_duration_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    approved_by_name = serializers.SerializerMethodField()
    department_display = serializers.SerializerMethodField()
    can_approve = serializers.SerializerMethodField()
    steps = serializers.SerializerMethodField()

    class Meta:
        model = LeaveRequest
        fields = (
            'id', 'user', 'user_name', 'department_display', 'clinic', 'clinic_name',
            'start_date', 'end_date',
            'leave_type', 'leave_type_display',
            'duration_type', 'duration_type_display',
            'start_time', 'end_time',
            'reason', 'days', 'skipped',
            'status', 'status_display',
            'approved_by', 'approved_by_name', 'approved_at', 'reject_reason',
            'can_approve', 'steps',
            'created_at',
        )
        read_only_fields = ('id', 'user', 'days', 'skipped', 'status', 'approved_by', 'approved_at', 'reject_reason', 'created_at')

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.email

    def get_clinic_name(self, obj):
        return obj.clinic.name if obj.clinic_id else ''

    def get_approved_by_name(self, obj):
        if obj.approved_by:
            return obj.approved_by.get_full_name() or obj.approved_by.email
        return None

    def get_department_display(self, obj):
        return obj.user.get_role_display() if hasattr(obj.user, 'get_role_display') else (obj.user.role or '')

    def get_steps(self, obj):
        return steps_of(obj, 'leave')

    def get_can_approve(self, obj):
        return can_approve(getattr(self.context.get('request'), 'user', None), obj, 'leave')

    def validate(self, attrs):
        get = lambda f: attrs.get(f, getattr(self.instance, f, None))
        fail = lambda text: serializers.ValidationError({'detail': text})
        first, last, user = get('start_date'), get('end_date'), self.instance.user if self.instance else self.context['request'].user
        if last < first:
            raise fail('Đến ngày phải sau từ ngày.')
        if (last - first).days > 366:
            raise fail('Mỗi đơn nghỉ tối đa một năm.')
        if first < timezone.localdate():
            raise fail('Không thể đăng ký nghỉ phép ngày đã qua.')
        kind = get('duration_type') or 'full_day'
        if kind == 'hourly':
            if not get('start_time') or not get('end_time'):
                raise fail('Nghỉ theo giờ thì nhập từ giờ, đến giờ.')
            if get('end_time') <= get('start_time'):
                raise fail('Đến giờ phải sau từ giờ.')
        else:
            attrs['start_time'] = attrs['end_time'] = None
        same = LeaveRequest.objects.filter(user=user, status__in=('pending', 'approved'), start_date__lte=last, end_date__gte=first).exclude(pk=getattr(self.instance, 'pk', None))
        if any(kind == 'full_day' or x.duration_type in ('full_day', kind) and kind != 'hourly' or x.duration_type == 'full_day' for x in same):
            raise fail('Bạn đã có đơn nghỉ trùng ngày này.')
        return attrs

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)


class LeaveApproveSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['approve', 'reject'])
    reason = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs['action'] == 'reject' and not attrs.get('reason', '').strip():
            raise serializers.ValidationError({'reason': 'Vui lòng nhập lý do từ chối.'})
        return attrs



