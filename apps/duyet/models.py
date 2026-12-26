from django.conf import settings
from django.db import models


class ApprovalFlow(models.Model):
    """Các bước duyệt đã chỉnh của một loại phiếu. Không có dòng nào = dùng mặc định trong registry."""
    code = models.CharField(max_length=30, unique=True)
    groups = models.JSONField(default=dict, help_text='{mã nhóm: [{who, min}]}')
    manager_override = models.BooleanField(default=False, help_text='Quản lý được duyệt thay mọi bước')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Luồng duyệt'

    def __str__(self):
        return self.code
