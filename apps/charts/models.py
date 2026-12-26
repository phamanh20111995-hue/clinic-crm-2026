from django.conf import settings
from django.db import models

MAPS = [('mat', 'Mặt'), ('cothe', 'Cơ thể'), ('rang', 'Răng')]
STATES = [('hien_tai', 'Hiện tại'), ('ke_hoach', 'Kế hoạch'), ('da_lam', 'Đã làm')]
SEVERITIES = [('nhe', 'Nhẹ'), ('vua', 'Vừa'), ('nang', 'Nặng')]
GROUPS = [('da', 'Da'), ('rang', 'Răng')]
PATTERNS = [('dots', 'Chấm'), ('solid', 'Đặc'), ('waves', 'Lượn sóng'), ('arrow', 'Mũi tên'), ('hatch', 'Gạch chéo')]
KINDS = [('tinh_trang', 'Tình trạng'), ('dich_vu', 'Dịch vụ')]
SURFACES = ['ngoai', 'trong', 'gan', 'xa', 'nhai']
BILLINGS = [('mot_lan', 'Tính 1 lần dù nhiều vùng'), ('theo_vung', 'Tính theo từng vùng')]
# Luật mặc định khi chưa cấu hình. Răng 'theo_vung' nghĩa là từng chiếc.
DEFAULT_BILLING = {'mat': 'mot_lan', 'cothe': 'theo_vung', 'rang': 'theo_vung'}
MAP_GROUP = {'mat': 'da', 'cothe': 'da', 'rang': 'rang'}


class ChartMapSetting(models.Model):
    """Cấu hình từng loại sơ đồ: có dùng không, tính tiền thế nào."""
    map = models.CharField('Loại sơ đồ', max_length=10, choices=MAPS, unique=True)
    is_active = models.BooleanField('Đang dùng', default=True)
    billing = models.CharField('Cách tính tiền', max_length=12, choices=BILLINGS)
    merge_sides = models.BooleanField('Trái + phải tính 1 lần', default=True)
    merge_front_back = models.BooleanField('Trước + sau tính 1 lần', default=True)

    class Meta:
        verbose_name = 'Cài đặt loại sơ đồ'
        verbose_name_plural = 'Cài đặt loại sơ đồ'
        ordering = ['id']

    def __str__(self):
        return self.get_map_display()


class ChartServiceRule(models.Model):
    """Dịch vụ có cách tính riêng, khác cách tính chung của loại sơ đồ."""
    service = models.OneToOneField('services.Service', on_delete=models.CASCADE, related_name='chart_rule',
                                   verbose_name='Dịch vụ')
    billing = models.CharField('Cách tính tiền', max_length=12, choices=BILLINGS)

    class Meta:
        verbose_name = 'Cách tính riêng của dịch vụ'
        verbose_name_plural = 'Cách tính riêng của dịch vụ'
        ordering = ['service__name']

    def __str__(self):
        return f'{self.service}: {self.get_billing_display()}'


class ChartCondition(models.Model):
    """Danh mục tình trạng, cấu hình được."""
    group = models.CharField(max_length=10, choices=GROUPS)
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    color = models.CharField(max_length=16)
    pattern = models.CharField(max_length=10, choices=PATTERNS, default='solid')
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Tình trạng sơ đồ'
        verbose_name_plural = 'Tình trạng sơ đồ'
        ordering = ['group', 'order', 'id']
        constraints = [
            models.UniqueConstraint(fields=['group', 'code'], name='chartcondition_group_code_uniq'),
        ]

    def __str__(self):
        return f'{self.name} ({self.get_group_display()})'


class ChartQuickTemplate(models.Model):
    """Mẫu nhanh 'Dùng nhiều nhất'."""
    group = models.CharField(max_length=10, choices=GROUPS)
    condition = models.ForeignKey(ChartCondition, on_delete=models.CASCADE, related_name='quick_templates')
    state = models.CharField(max_length=10, choices=STATES)
    severity = models.CharField(max_length=10, choices=SEVERITIES, blank=True, default='')
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Mẫu nhanh sơ đồ'
        verbose_name_plural = 'Mẫu nhanh sơ đồ'
        ordering = ['group', 'order', 'id']

    def __str__(self):
        return f'{self.condition.name} – {self.get_state_display()}'


class ChartNotePreset(models.Model):
    text = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Câu ghi chú mẫu'
        verbose_name_plural = 'Câu ghi chú mẫu'
        ordering = ['order', 'id']

    def __str__(self):
        return self.text


class TreatmentChart(models.Model):
    """Sơ đồ vùng điều trị: mỗi khách mỗi ngày 1 sơ đồ."""
    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='treatment_charts')
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='treatment_charts')
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='treatment_charts')
    chart_date = models.DateField()
    summary = models.TextField(blank=True, default='', help_text='Tóm tắt buổi')
    billing_rules = models.JSONField(default=dict, blank=True, help_text='Luật tính tiền chụp lại lúc lưu')
    version = models.PositiveIntegerField(default=0)
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='charts_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='charts_updated')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Sơ đồ điều trị'
        verbose_name_plural = 'Sơ đồ điều trị'
        ordering = ['-chart_date']
        constraints = [
            models.UniqueConstraint(fields=['customer', 'chart_date'], condition=models.Q(is_deleted=False),
                                    name='treatmentchart_customer_date_uniq'),
        ]

    def __str__(self):
        return f'Sơ đồ {self.customer} ({self.chart_date:%d/%m/%Y})'


class ChartMarker(models.Model):
    chart = models.ForeignKey(TreatmentChart, on_delete=models.CASCADE, related_name='markers')
    map = models.CharField(max_length=10, choices=MAPS)
    zone = models.CharField(max_length=40)
    zone_name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12, choices=KINDS)
    condition = models.ForeignKey(ChartCondition, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name='markers')
    service = models.ForeignKey('services.Service', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='chart_markers')
    item_name = models.CharField(max_length=200, help_text='Tên chụp lại lúc lưu')
    color = models.CharField(max_length=16)
    pattern = models.CharField(max_length=10, choices=PATTERNS, default='solid')
    severity = models.CharField(max_length=10, choices=SEVERITIES, blank=True, default='')
    state = models.CharField(max_length=10, choices=STATES)
    surfaces = models.JSONField(default=list, blank=True)
    product = models.CharField(max_length=200, blank=True, default='')
    dose = models.CharField(max_length=100, blank=True, default='', help_text='Liều theo vùng')
    note = models.TextField(blank=True, default='')
    unit_price = models.DecimalField(max_digits=15, decimal_places=0, null=True, blank=True,
                                     help_text='Giá chụp lại lúc lưu')
    order = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='chart_markers_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Mốc sơ đồ'
        verbose_name_plural = 'Mốc sơ đồ'
        ordering = ['order', 'id']
        indexes = [models.Index(fields=['chart', 'map', 'zone'], name='chartmarker_zone_idx')]

    def __str__(self):
        return f'{self.zone_name}: {self.item_name}'


class ChartStroke(models.Model):
    """Nét vẽ tay, chỉ có ở bản đồ mặt và cơ thể."""
    chart = models.ForeignKey(TreatmentChart, on_delete=models.CASCADE, related_name='strokes')
    map = models.CharField(max_length=10, choices=MAPS)
    side = models.CharField(max_length=10, blank=True, default='', help_text='front / back cho cơ thể')
    color = models.CharField(max_length=16)
    width = models.PositiveSmallIntegerField(default=3)
    points = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='chart_strokes_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Nét vẽ sơ đồ'
        verbose_name_plural = 'Nét vẽ sơ đồ'
        ordering = ['id']


class ChartMedia(models.Model):
    """Ảnh/video theo vùng, gắn theo (chart, map, zone) chứ không gắn vào mốc."""
    MEDIA_TYPES = [('image', 'Ảnh'), ('video', 'Video')]
    chart = models.ForeignKey(TreatmentChart, on_delete=models.CASCADE, related_name='media')
    map = models.CharField(max_length=10, choices=MAPS)
    zone = models.CharField(max_length=40)
    zone_name = models.CharField(max_length=80)
    file = models.FileField(upload_to='charts/%Y/%m/')
    media_type = models.CharField(max_length=10, choices=MEDIA_TYPES)
    caption = models.CharField(max_length=200, blank=True, default='')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='chart_media_uploaded')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Ảnh/video sơ đồ'
        verbose_name_plural = 'Ảnh/video sơ đồ'
        ordering = ['id']
        indexes = [models.Index(fields=['chart', 'map', 'zone'], name='chartmedia_zone_idx')]


class ChartRevision(models.Model):
    """Vết mỗi lần lưu, chỉ thêm không sửa."""
    chart = models.ForeignKey(TreatmentChart, on_delete=models.CASCADE, related_name='revisions')
    version = models.PositiveIntegerField()
    snapshot = models.JSONField(default=dict)
    saved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='chart_revisions_saved')
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lịch sử lưu sơ đồ'
        verbose_name_plural = 'Lịch sử lưu sơ đồ'
        ordering = ['-version', '-id']

    def __str__(self):
        return f'Sơ đồ #{self.chart_id} – bản {self.version}'
