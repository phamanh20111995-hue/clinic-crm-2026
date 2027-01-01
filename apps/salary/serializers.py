from rest_framework import serializers
from .models import SalaryConfig, MonthlySalary, CommissionRate


class SalaryConfigSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    user_role = serializers.CharField(source='user.role', read_only=True)

    class Meta:
        model = SalaryConfig
        fields = ('id', 'user', 'user_name', 'user_role',
                  'base_salary', 'competency_salary', 'allowance',
                  'late_deduct_per_minute', 'absent_deduct_per_day',
                  'bh_salary', 'dependents')

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.email


class CommissionRateSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = CommissionRate
        fields = ('id', 'role', 'role_display', 'percent', 'percent_upsale', 'note', 'updated_at')
        read_only_fields = ('id', 'role_display', 'updated_at')


class MonthlySalarySerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    user_role = serializers.CharField(source='user.role', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    approved_by_name = serializers.SerializerMethodField()
    actual_days = serializers.FloatField(read_only=True)
    # Gop 3P de hien thi
    p1_position = serializers.DecimalField(source='base', max_digits=12, decimal_places=0, read_only=True)
    p2_person = serializers.SerializerMethodField()
    p3_performance = serializers.SerializerMethodField()
    paid_by_name = serializers.CharField(source='paid_by.display_name', read_only=True, default='')
    pay_block = serializers.SerializerMethodField()   # vì sao người đang xem chưa ghi đã trả được
    thuc_lanh = serializers.SerializerMethodField()   # Thực lãnh = Thực nhận (total) − tạm ứng

    class Meta:
        model = MonthlySalary
        fields = (
            'id', 'user', 'user_name', 'user_role',
            'month', 'year',
            'working_days', 'actual_days', 'late_minutes_total', 'absent_days',
            'base', 'competency', 'allowance',
            'commission', 'tua_income', 'deductions', 'bh_deduct', 'tncn_deduct', 'advance_deduct', 'bonus', 'total', 'thuc_lanh',
            'p1_position', 'p2_person', 'p3_performance',
            'status', 'status_display',
            'approved_by', 'approved_by_name', 'approved_at', 'paid_by_name', 'paid_at', 'pay_block',
            'calc', 'notes', 'created_at',
        )
        read_only_fields = fields

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.email

    def get_pay_block(self, obj):
        from apps.cauhinh.services import get_setting
        from .views import PAY_BLOCK
        me = self.context.get('user')
        return PAY_BLOCK if me and obj.status == 'approved' and obj.approved_by_id == me.id and get_setting('salary.separate_pay') else ''

    def get_p2_person(self, obj):
        return int(obj.competency or 0) + int(obj.allowance or 0)

    def get_p3_performance(self, obj):
        return int(obj.commission or 0) + int(obj.tua_income or 0) + int(obj.bonus or 0)

    def get_thuc_lanh(self, obj):
        return max(int(obj.total or 0) - int(obj.advance_deduct or 0), 0)

    def get_approved_by_name(self, obj):
        if obj.approved_by:
            return obj.approved_by.get_full_name() or obj.approved_by.email
        return None


class SalaryCalculateSerializer(serializers.Serializer):
    month = serializers.IntegerField(min_value=1, max_value=12)
    year = serializers.IntegerField(min_value=2020, max_value=2100)
    user_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        help_text='Để trống = tính cho tất cả nhân viên có SalaryConfig',
    )
    overwrite = serializers.BooleanField(default=False,
                                         help_text='True = tính lại nếu đã tồn tại bản nháp')


class SalaryApproveSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['approve', 'pay'])
    notes = serializers.CharField(required=False, allow_blank=True)
