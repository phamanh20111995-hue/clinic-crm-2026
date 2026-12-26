from django.conf import settings
from django.db import models
from django.db.models import Q


class Setting(models.Model):
    """Một giá trị cài đặt. clinic trống = dùng chung toàn hệ; có clinic = cài riêng cho cơ sở đó.
    Không có dòng nào thì dùng mặc định khai trong registry.py."""
    key = models.CharField(max_length=80)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.CASCADE, related_name='settings')
    value = models.JSONField()
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Cài đặt'
        constraints = [
            models.UniqueConstraint(fields=['key'], condition=Q(clinic__isnull=True), name='setting_global_uniq'),
            models.UniqueConstraint(fields=['key', 'clinic'], name='setting_clinic_uniq'),
        ]

    def __str__(self):
        return f'{self.key} ({self.clinic or "toàn hệ"})'


class CatalogItem(models.Model):
    """Một mục của danh mục dùng chung (nguồn khách, nhóm khách, lý do...). Loại danh mục khai ở catalog.py.
    `code` là mã lưu trong dữ liệu, không đổi sau khi tạo; đổi tên thoải mái."""
    kind = models.CharField(max_length=40)
    code = models.CharField(max_length=60)
    name = models.CharField(max_length=100)
    color = models.CharField(max_length=7, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False, help_text='Hệ thống cần mục này: không ngưng, không xoá')
    data = models.JSONField(default=dict, blank=True, help_text='Ô riêng của từng loại danh mục')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Danh mục'
        ordering = ['kind', 'order', 'id']
        constraints = [models.UniqueConstraint(fields=['kind', 'code'], name='catalog_code_uniq')]

    def __str__(self):
        return f'{self.kind}: {self.name}'


class CodeCounter(models.Model):
    """Số đã cấp gần nhất của từng loại mã, theo kỳ đếm và (nếu cài riêng) theo cơ sở."""
    kind = models.CharField(max_length=30)
    scope = models.CharField(max_length=20, default='all', help_text="'all' hoặc id cơ sở")
    period = models.CharField(max_length=8, blank=True, help_text='Rỗng = không đếm lại')
    last = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'Bộ đếm mã'
        constraints = [models.UniqueConstraint(fields=['kind', 'scope', 'period'], name='code_counter_uniq')]
