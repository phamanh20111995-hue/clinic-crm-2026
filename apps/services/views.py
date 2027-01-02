from django.db import transaction
from rest_framework import generics, permissions
from rest_framework.exceptions import PermissionDenied

from apps.audit.services import log
from apps.quyen.services import can

from .models import Service
from .serializers import ServiceBookingSerializer, ServiceSerializer


class ServiceListView(generics.ListAPIView):
    queryset = Service.objects.filter(is_active=True).prefetch_related('machines')
    serializer_class = ServiceSerializer
    permission_classes = [permissions.IsAuthenticated]


class ServiceBookingView(generics.UpdateAPIView):
    """PATCH /api/services/<id>/booking/ {minutes, machines, params, aftercare, valid_months}"""
    queryset = Service.objects.all()
    serializer_class = ServiceBookingSerializer
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def perform_update(self, serializer):
        if not can(self.request.user, 'settings.update'):
            raise PermissionDenied('Bạn không có quyền sửa cài đặt.')
        s = serializer.instance
        names = lambda: [s.minutes, ', '.join(m.name for m in s.machines.all()), ', '.join(s.params), s.aftercare, s.valid_months]
        old = names()
        serializer.save()
        s = Service.objects.get(pk=s.pk)
        new = names()
        if old != new:
            log(self.request.user, 'service.booking', s, summary=f'{s.name}: ' + ('hạn dùng gói' if old[:-1] == new[:-1] else 'số phút, máy, thông số'), changes={k: [a, b] for k, a, b in zip(('minutes', 'machines', 'params', 'aftercare', 'valid_months'), old, new) if a != b})
