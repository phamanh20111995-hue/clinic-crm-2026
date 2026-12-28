"""Việc nội dung của Marketing và yêu cầu các bộ phận gửi sang.

Loại việc, bộ phận, kênh, loại lỗi... là danh mục (cauhinh.CatalogItem). Quy trình của việc được chép vào
TaskStep lúc tạo, nên sửa quy trình trong Cài đặt chỉ áp cho việc tạo sau. Lịch sử nằm ở audit.ActivityLog."""
from django.conf import settings
from django.db import models

USER = settings.AUTH_USER_MODEL


class ContentTask(models.Model):
    WAIT, DOING, DONE, CANCELLED = 'cho', 'lam', 'xong', 'huy'
    STATUS = [(WAIT, 'Chờ đề bài'), (DOING, 'Đang chạy'), (DONE, 'Đã đăng'), (CANCELLED, 'Đã huỷ')]
    OPEN = (WAIT, DOING)

    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
    type = models.CharField(max_length=60, help_text='Mã loại việc (mkt_type)')
    channels = models.JSONField(default=list, help_text='Mã kênh (mkt_channel)')
    pillar = models.CharField(max_length=60, blank=True)
    stage = models.CharField(max_length=60, blank=True)
    brief = models.JSONField(default=dict, blank=True, help_text='{mã mục đề bài: nội dung}')
    medical = models.BooleanField(default=False, help_text='Có nội dung chuyên môn')
    has_customer = models.BooleanField(default=False, help_text='Có ảnh, video của khách')
    consent = models.BooleanField(default=False, help_text='Khách đã đồng ý cho dùng ảnh')
    due = models.DateField(help_text='Ngày đăng')
    time = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=5, choices=STATUS, default=WAIT)
    current = models.PositiveSmallIntegerField(default=0, help_text='Thứ tự bước đang làm')
    step_since = models.DateTimeField()
    back_count = models.PositiveSmallIntegerField(default=0)
    links = models.JSONField(default=dict, blank=True, help_text='{mã kênh: link bài đã đăng}')
    checks = models.JSONField(default=list, blank=True, help_text='Các mục đã xác nhận trước khi đăng')
    finished_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Việc nội dung'
        ordering = ['due', 'id']
        indexes = [models.Index(fields=['status', 'due'], name='mkt_task_status_idx')]

    def __str__(self):
        return f'{self.code} {self.title}'


class TaskStep(models.Model):
    WORK, REVIEW, PUBLISH = 'lam', 'duyet', 'dang'

    task = models.ForeignKey(ContentTask, on_delete=models.CASCADE, related_name='steps')
    order = models.PositiveSmallIntegerField()
    key = models.CharField(max_length=20)
    name = models.CharField(max_length=60)
    dept = models.CharField(max_length=60, help_text='Mã bộ phận (mkt_dept)')
    kind = models.CharField(max_length=5)
    days = models.PositiveSmallIntegerField(default=1)
    strict = models.BooleanField(default=False, help_text='Chỉ người của bộ phận này được bấm, Lead không làm thay')
    assignee = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='mkt_steps')
    due = models.DateField()
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['order']
        constraints = [models.UniqueConstraint(fields=['task', 'order'], name='mkt_step_order_uniq')]


class TaskVersion(models.Model):
    task = models.ForeignKey(ContentTask, on_delete=models.CASCADE, related_name='versions')
    no = models.PositiveSmallIntegerField()
    file = models.FileField(upload_to='marketing/%Y/%m/', blank=True)
    file_name = models.CharField(max_length=200, blank=True)
    link = models.URLField(max_length=500, blank=True)
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-no']
        constraints = [models.UniqueConstraint(fields=['task', 'no'], name='mkt_version_uniq')]


class FixNote(models.Model):
    """Việc phải sửa khi bị trả lại. Còn ghi chú chưa xong thì bước Làm không chuyển tiếp được."""
    task = models.ForeignKey(ContentTask, on_delete=models.CASCADE, related_name='fixes')
    error = models.CharField(max_length=60, help_text='Mã loại lỗi (mkt_error)')
    at = models.CharField(max_length=80, blank=True)
    text = models.CharField(max_length=500)
    from_step = models.CharField(max_length=60)
    is_done = models.BooleanField(default=False)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_done', 'id']


class TaskComment(models.Model):
    task = models.ForeignKey(ContentTask, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']


class MktRequest(models.Model):
    """Bộ phận khác nhờ Marketing làm. Lead chấm điểm rồi nhận, để sau hoặc từ chối."""
    NEW, LATER, ACCEPTED, REJECTED, WITHDRAWN = 'moi', 'sau', 'nhan', 'tu_choi', 'rut'
    STATUS = [(NEW, 'Mới gửi'), (LATER, 'Để sau'), (ACCEPTED, 'Đã nhận'), (REJECTED, 'Từ chối'), (WITHDRAWN, 'Đã rút')]

    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
    why = models.CharField(max_length=500)
    need_by = models.DateField()
    impact = models.PositiveSmallIntegerField(default=3)
    urgent = models.PositiveSmallIntegerField(default=3)
    effort = models.PositiveSmallIntegerField(null=True, blank=True, help_text='Lead chấm')
    status = models.CharField(max_length=8, choices=STATUS, default=NEW)
    answer = models.CharField(max_length=300, blank=True)
    task = models.OneToOneField(ContentTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='request')
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='mkt_requests')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Yêu cầu Marketing'
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.code} {self.title}'
