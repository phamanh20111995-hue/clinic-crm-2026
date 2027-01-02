from django.conf import settings
from django.db import models


class Goal(models.Model):
    """Chỉ tiêu của một người hoặc một cơ sở, có hiệu lực từ đầu tháng này tới khi có dòng mới hơn. value = 0: bỏ chỉ tiêu."""
    CODES = {'ty_le': 'Khách đến trên data', 'chot': 'Tỷ lệ chốt', 'bill': 'Trung bình bill', 'quay_lai': 'Khách quay lại', 'thu': 'Thực thu'}

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name='goals')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.CASCADE, related_name='goals')
    code = models.CharField(max_length=10, choices=list(CODES.items()))
    month = models.DateField(help_text='Ngày đầu tháng bắt đầu áp dụng')
    value = models.PositiveBigIntegerField(default=0)
    set_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Chỉ tiêu'
        ordering = ['month', 'id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'code', 'month'], condition=models.Q(user__isnull=False), name='kpi_goal_nguoi'),
            models.UniqueConstraint(fields=['clinic', 'code', 'month'], condition=models.Q(clinic__isnull=False), name='kpi_goal_co_so'),
        ]

    def __str__(self):
        return f'{self.code} {self.user or self.clinic} {self.month:%m/%Y}'


class DayReport(models.Model):
    """Đã gửi tóm tắt của ngày nào, để không gửi hai lần."""
    day = models.DateField(unique=True)
    sent_at = models.DateTimeField(auto_now_add=True)
