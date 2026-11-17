from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import generics, permissions

from apps.accounts.models import MANAGEMENT_ROLES
from apps.chat.notifications import send_notification
from .models import IssueReport
from .serializers import IssueReportSerializer

User = get_user_model()

# Chỉ nhận đúng các khóa metadata AN TOÀN; bỏ mọi khóa lạ client cố gửi thêm.
ALLOWED_CONTEXT_KEYS = {'route', 'app_version', 'browser', 'os', 'screen'}


def _can_handle(user):
    return bool(user and user.is_authenticated and (
        getattr(user, 'role', None) in MANAGEMENT_ROLES
        or getattr(user, 'is_tech_support', False)
    ))


class CanHandleIssues(permissions.BasePermission):
    """Xem/sửa báo cáo: Quản lý, Chủ DN hoặc người phụ trách IT."""
    def has_permission(self, request, view):
        return _can_handle(request.user)


def _issue_recipients(exclude_user_id=None):
    qs = User.objects.filter(is_active=True).filter(
        Q(role__in=MANAGEMENT_ROLES) | Q(is_tech_support=True)
    )
    if exclude_user_id:
        qs = qs.exclude(id=exclude_user_id)
    return qs.distinct()


class IssueReportListCreateView(generics.ListCreateAPIView):
    serializer_class = IssueReportSerializer

    def get_permissions(self):
        # Ai cũng được GỬI báo cáo; chỉ người phụ trách mới XEM danh sách.
        if self.request.method == 'POST':
            return [permissions.IsAuthenticated()]
        return [CanHandleIssues()]

    def get_queryset(self):
        qs = IssueReport.objects.select_related('reporter', 'handler')
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('type'):
            qs = qs.filter(type=p['type'])
        if p.get('severity'):
            qs = qs.filter(severity=p['severity'])
        return qs

    def perform_create(self, serializer):
        raw_ctx = serializer.validated_data.get('context') or {}
        clean_ctx = {k: v for k, v in raw_ctx.items() if k in ALLOWED_CONTEXT_KEYS}
        issue = serializer.save(reporter=self.request.user, context=clean_ctx, status='new')

        sev = issue.get_severity_display()
        title = f'Báo cáo sự cố ({sev}): {issue.get_type_display()}'
        body = f'{issue.reporter.display_name} • {clean_ctx.get("route", "")}\n{issue.description[:140]}'
        for u in _issue_recipients(exclude_user_id=self.request.user.id):
            send_notification(
                u, 'general', title, body=body,
                data={'kind': 'issue_report', 'issue_id': issue.id, 'severity': issue.severity},
            )


class IssueReportDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = IssueReportSerializer
    permission_classes = [CanHandleIssues]
    queryset = IssueReport.objects.select_related('reporter', 'handler')

    def perform_update(self, serializer):
        # Khi chuyển sang "đang xử lý" mà chưa có người nhận → gán người thao tác.
        issue = serializer.save()
        if issue.status == 'in_progress' and issue.handler is None:
            issue.handler = self.request.user
            issue.save(update_fields=['handler'])
