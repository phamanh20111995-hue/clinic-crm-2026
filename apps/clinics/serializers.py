from rest_framework import serializers
from .models import Room, Floor, Machine
from django.utils import timezone


class FloorSerializer(serializers.ModelSerializer):
    room_count = serializers.SerializerMethodField()

    class Meta:
        model = Floor
        fields = ['id', 'clinic', 'name', 'order', 'is_active', 'room_count']

    def get_room_count(self, obj):
        return obj.rooms.filter(is_active=True).count()


class RoomSerializer(serializers.ModelSerializer):
    clinic_name = serializers.CharField(source='clinic.name', read_only=True)
    floor_name = serializers.CharField(source='floor.name', read_only=True, default=None)
    room_type_display = serializers.CharField(source='get_room_type_display', read_only=True)
    current_appointment = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = ['id', 'clinic', 'clinic_name', 'floor', 'floor_name', 'name', 'room_type',
                  'room_type_display', 'capacity', 'is_active', 'current_appointment']

    def get_current_appointment(self, obj):
        """Lịch hẹn đang diễn ra trong phòng này hôm nay."""
        from apps.appointments.models import Appointment
        today = timezone.localdate()
        appt = Appointment.objects.filter(
            room=obj,
            scheduled_at__date=today,
            status__in=['confirmed', 'in_progress'],
        ).select_related('customer').first()
        if appt:
            return {
                'id': appt.id,
                'customer_name': appt.customer.full_name,
                'customer_phone': appt.customer.phone,
                'status': appt.status,
                'status_display': appt.get_status_display(),
                'scheduled_at': appt.scheduled_at,
            }
        return None


class RoomWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ['id', 'clinic', 'floor', 'name', 'room_type', 'capacity', 'is_active']
        extra_kwargs = {'floor': {'required': False, 'allow_null': True}}


class MachineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Machine
        fields = ['id', 'room', 'name', 'est_minutes', 'is_active']
