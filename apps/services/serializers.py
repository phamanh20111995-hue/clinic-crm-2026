from rest_framework import serializers
from .models import Service


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ['id', 'name', 'unit_price', 'sessions', 'is_active', 'category', 'minutes', 'machines', 'params', 'aftercare', 'valid_months']


class ServiceBookingSerializer(serializers.ModelSerializer):
    """Số phút, máy, ô thông số của dịch vụ, sửa ở Cài đặt > Lịch hẹn."""
    minutes = serializers.IntegerField(min_value=0, max_value=600)
    valid_months = serializers.IntegerField(min_value=0, max_value=120, required=False)
    aftercare = serializers.CharField(max_length=3000, allow_blank=True, required=False)
    params = serializers.ListField(child=serializers.CharField(max_length=60), max_length=12, required=False)

    class Meta:
        model = Service
        fields = ['id', 'minutes', 'machines', 'params', 'aftercare', 'valid_months']

    def validate_params(self, value):
        if len({x.lower() for x in value}) != len(value):
            raise serializers.ValidationError('Có hai ô trùng tên.')
        return value
