from rest_framework import generics, serializers
from rest_framework.permissions import BasePermission, IsAuthenticated

from apps.accounts.models import MANAGEMENT_ROLES
from apps.accounts.scoping import scope_by_clinic

from .models import ActivityLog


class IsManagement(BasePermission):
    message = 'Chỉ Quản lý / Chủ doanh nghiệp xem được nhật ký.'

    def has_permission(self, request, view):
        return getattr(request.user, 'role', None) in MANAGEMENT_ROLES


class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = ['id', 'actor', 'actor_name', 'action', 'summary', 'target_type', 'target_id',
                  'changes', 'reason', 'clinic', 'created_at']


class ActivityLogListView(generics.ListAPIView):
    """GET /api/audit/?action=&target_type=&target_id=&actor=&from=&to="""
    permission_classes = [IsAuthenticated, IsManagement]
    serializer_class = ActivityLogSerializer

    def get_queryset(self):
        # Dang xem 1 co so van phai thay cac thay doi chung toan he (clinic trong)
        qs = scope_by_clinic(ActivityLog.objects.all(), self.request.user) | ActivityLog.objects.filter(clinic__isnull=True)
        p = self.request.query_params
        for key in ('action', 'target_type'):
            if p.get(key):
                qs = qs.filter(**{key: p[key]})
        for key in ('target_id', 'actor'):
            if (p.get(key) or '').isdigit():
                qs = qs.filter(**{key: int(p[key])})
        date_field = serializers.DateField()
        for key, lookup in (('from', 'created_at__date__gte'), ('to', 'created_at__date__lte')):
            if p.get(key):
                qs = qs.filter(**{lookup: date_field.run_validation(p[key])})
        return qs
