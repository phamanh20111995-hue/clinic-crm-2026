from django.conf import settings
from django.db import models


class CustomRole(models.Model):
    """Vai phòng khám tự tạo. base = vai có sẵn mà nó dựa vào: chia khách, luồng duyệt, thông báo, danh sách chọn người
    đều theo base; tên và bộ quyền thì riêng."""
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=60, unique=True)
    base = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Vai tự tạo'
        ordering = ['id']

    def __str__(self):
        return self.name


class RolePermission(models.Model):
    """Bộ quyền đã chỉnh của một vai trò. Chưa có dòng nào thì dùng mặc định trong registry.py.
    perms: {mã quyền: False | True | 'mine' | 'team' | 'all'}. Quyền mới thêm về sau chưa có ở đây thì theo mặc định."""
    role = models.CharField(max_length=20, unique=True)
    perms = models.JSONField(default=dict)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Quyền theo vai trò'

    def __str__(self):
        return self.role
