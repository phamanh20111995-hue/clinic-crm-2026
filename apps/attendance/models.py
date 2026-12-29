from django.db import models
from django.conf import settings


class WorkShift(models.Model):
    BUILT_IN = {'sang': 'Sáng', 'chieu': 'Chiều', 'toi': 'Tối', 'full': 'Cả ngày'}
    name = models.CharField(max_length=10, unique=True, help_text='Ma ca, khong doi sau khi tao')
    label = models.CharField(max_length=50, blank=True, help_text='Ten hien thi')
    is_active = models.BooleanField(default=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    allowed_late_minutes = models.IntegerField(default=5)

    class Meta:
        verbose_name = 'Ca làm việc'
        ordering = ['start_time']

    @property
    def title(self):
        return self.label or self.BUILT_IN.get(self.name, self.name)

    def __str__(self):
        return f'{self.title} {self.start_time:%H:%M}-{self.end_time:%H:%M}'


class ShiftAssignment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Chờ duyệt'),
        ('approved', 'Đã duyệt'),
        ('rejected', 'Từ chối'),
        ('withdrawn', 'Đã rút'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shift_assignments')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='shift_assignments')
    shift = models.ForeignKey(WorkShift, on_delete=models.CASCADE, related_name='assignments')
    batch = models.PositiveIntegerField(null=True, blank=True, db_index=True, help_text='Các ca gửi cùng một đơn: id của ca đầu tiên. Trống thì mỗi ca là một đơn')
    date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='shift_approvals',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.TextField(blank=True, default='')
    steps = models.JSONField(default=list, blank=True, help_text='Cac buoc duyet, chup luc tao phieu (apps/duyet)')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'date', 'shift']
        ordering = ['date', 'shift__start_time']

    def __str__(self):
        return f"{self.user} — {self.shift} — {self.date}"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = [
        ('on_time', 'Đúng giờ'),
        ('late', 'Đi muộn'),
        ('early', 'Về sớm'),
        ('absent', 'Vắng mặt'),
        ('leave', 'Nghỉ phép'),
    ]
    SOURCE_CHOICES = [('machine', 'Máy chấm công'), ('manual', 'Thủ công')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='attendances')
    date = models.DateField()
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    late_minutes = models.IntegerField(default=0)
    early_minutes = models.IntegerField(default=0)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default='machine')
    manual_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'date']
        ordering = ['-date']

    def __str__(self):
        return f"{self.user} — {self.date} — {self.get_status_display()}"


class LeaveRequest(models.Model):
    LEAVE_TYPE_CHOICES = [
        ('annual', 'Phép năm'),
        ('unpaid', 'Không lương'),
        ('sick', 'Phép bệnh'),
    ]
    DURATION_CHOICES = [
        ('full_day',        'Cả ngày'),
        ('half_morning',    'Nửa ngày sáng'),
        ('half_afternoon',  'Nửa ngày chiều'),
        ('hourly',          'Theo giờ'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Chờ duyệt'),
        ('approved', 'Đã duyệt'),
        ('rejected', 'Từ chối'),
        ('withdrawn', 'Đã rút'),
        ('cancelled', 'Đã huỷ'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='leave_requests')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='leave_requests')
    start_date = models.DateField()
    end_date = models.DateField()
    leave_type = models.CharField(max_length=10, choices=LEAVE_TYPE_CHOICES)
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    duration_type = models.CharField(max_length=20, choices=DURATION_CHOICES, default='full_day')
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    days = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text='Số ngày phép, chụp lúc gửi. Trống: đơn cũ hoặc nghỉ theo giờ')
    skipped = models.JSONField(default=list, blank=True, help_text='Ngày đã nghỉ sẵn nên không tính phép: [[tên, số ngày]]')
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='approved_leaves',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.TextField(blank=True)
    steps = models.JSONField(default=list, blank=True, help_text='Cac buoc duyet, chup luc tao phieu (apps/duyet)')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user} — {self.leave_type} — {self.start_date}~{self.end_date}"


class LeaveCancel(models.Model):
    """Xin huỷ một đơn nghỉ đã duyệt. Người giữ quyền duyệt nghỉ xác nhận thì ngày đó mới tính là đi làm lại."""
    STATUS_CHOICES = [('pending', 'Chờ duyệt'), ('approved', 'Đã duyệt'), ('rejected', 'Từ chối'), ('withdrawn', 'Đã rút')]

    leave = models.ForeignKey(LeaveRequest, on_delete=models.CASCADE, related_name='cancels')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    steps = models.JSONField(default=list, blank=True, help_text='Các bước duyệt, chụp lúc gửi (apps/duyet)')
    reject_reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Xin huỷ nghỉ'
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['leave'], condition=models.Q(status='pending'), name='leave_cancel_one_open')]

    def __str__(self):
        return f'Huỷ {self.leave}'


class Holiday(models.Model):
    """Ngày nghỉ chung hoặc đi làm bù. Áp cho ai: đúng cơ sở VÀ đúng bộ phận (bỏ trống là tất cả), cộng người thêm riêng, trừ người loại ra."""
    OFF, WORK = 'nghi', 'bu'
    KINDS = [(OFF, 'Nghỉ'), (WORK, 'Đi làm bù')]
    PARTS = [('ca', 'Cả ngày'), ('sang', 'Buổi sáng'), ('chieu', 'Buổi chiều')]

    kind = models.CharField(max_length=5, choices=KINDS, default=OFF)
    name = models.CharField(max_length=100)
    start = models.DateField()
    end = models.DateField()
    part = models.CharField(max_length=5, choices=PARTS, default='ca')
    clinics = models.JSONField(default=list, blank=True, help_text='id cơ sở')
    depts = models.JSONField(default=list, blank=True, help_text='mã bộ phận (danh mục work_dept)')
    everyone = models.BooleanField(default=False, help_text='Chọn thẳng Mọi người (không chọn cơ sở, bộ phận)')
    add = models.JSONField(default=list, blank=True, help_text='id người thêm riêng')
    minus = models.JSONField(default=list, blank=True, help_text='id người trừ ra')
    closed = models.BooleanField(default=False, help_text='Cơ sở đóng cửa, không nhận lịch hẹn')
    called = models.JSONField(default=list, blank=True, help_text='id lịch hẹn đã chuyển CSKH gọi dời')
    told = models.BooleanField(default=False, help_text='Đã báo người được nghỉ')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Ngày nghỉ chung'
        ordering = ['start', 'id']

    def __str__(self):
        return self.name
