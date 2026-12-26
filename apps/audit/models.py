from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    """Nhật ký dùng chung toàn hệ: ai, lúc nào, sửa gì, từ giá trị nào sang giá trị nào.
    Chỉ ghi thêm, không sửa, không xoá."""
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.SET_NULL, related_name='activity_logs')
    actor_name = models.CharField(max_length=150, blank=True, help_text='Tên lúc thao tác, giữ lại khi tài khoản bị xoá')
    action = models.CharField(max_length=60, db_index=True, help_text='Mã việc, vd payment.edit')
    summary = models.CharField(max_length=255, blank=True)
    target_type = models.CharField(max_length=60, help_text='app.model')
    target_id = models.PositiveBigIntegerField()
    changes = models.JSONField(default=dict, blank=True, help_text='{field: [cũ, mới]}')
    reason = models.TextField(blank=True)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True,
                               on_delete=models.SET_NULL, related_name='activity_logs')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Nhật ký thao tác'
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['target_type', 'target_id'], name='audit_target_idx')]

    def __str__(self):
        return f'{self.created_at:%d/%m/%Y %H:%M} {self.actor_name} {self.action}'
