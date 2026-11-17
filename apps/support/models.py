from django.db import models
from django.conf import settings


class IssueReport(models.Model):
    """Báo cáo sự cố / góp ý (gộp cả 'liên hệ hỗ trợ').

    context chỉ chứa metadata AN TOÀN do frontend đính kèm
    (route / app_version / browser / os / screen) — tuyệt đối không có
    token, cookie, mật khẩu hay dữ liệu khách hàng.
    """
    TYPE_CHOICES = [
        ('bug', 'Lỗi phần mềm'),
        ('support', 'Cần hỗ trợ'),
        ('idea', 'Góp ý / đề xuất'),
    ]
    SEVERITY_CHOICES = [
        ('low', 'Nhẹ'),
        ('medium', 'Vừa'),
        ('high', 'Nghiêm trọng'),
    ]
    STATUS_CHOICES = [
        ('new', 'Mới'),
        ('in_progress', 'Đang xử lý'),
        ('resolved', 'Đã xử lý'),
        ('closed', 'Đóng'),
    ]

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='issue_reports',
    )
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='bug')
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default='medium')
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='new')
    description = models.TextField()
    context = models.JSONField(default=dict, blank=True)

    handler = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='handled_issues',
    )
    resolution_note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Báo cáo sự cố'
        verbose_name_plural = 'Báo cáo sự cố'

    def __str__(self):
        return f'[{self.get_type_display()}] {self.description[:50]}'
