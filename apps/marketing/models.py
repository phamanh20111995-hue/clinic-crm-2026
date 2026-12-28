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
    program = models.ForeignKey('marketing.Program', null=True, blank=True, on_delete=models.SET_NULL, related_name='tasks')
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
    captions = models.JSONField(default=dict, blank=True, help_text='{mã kênh: chữ đăng riêng}. Không có thì dùng bản chung')
    times = models.JSONField(default=dict, blank=True, help_text='{mã kênh: giờ đăng riêng HH:MM}')
    results = models.JSONField(default=dict, blank=True, help_text='{mã kênh: {view, react, msg}} nhập tay hoặc tự kéo sau này')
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
    shoot = models.BooleanField(default=False, help_text='Bước này cần xếp lịch quay')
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


class Shoot(models.Model):
    """Buổi quay. Trùng lịch bác sĩ, phòng, người quay thì báo chứ không chặn."""
    start = models.DateTimeField()
    minutes = models.PositiveSmallIntegerField(default=60)
    tasks = models.ManyToManyField(ContentTask, blank=True, related_name='shoots')
    room = models.ForeignKey('clinics.Room', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    place = models.CharField(max_length=150, blank=True, help_text='Quay ngoài phòng khám thì ghi ở đây')
    doctor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='mkt_shoots')
    talent = models.CharField(max_length=150, blank=True, help_text='Nhân vật, khách mẫu')
    crew = models.ManyToManyField(USER, blank=True, related_name='mkt_shoot_crew')
    note = models.CharField(max_length=500, blank=True)
    cancelled = models.BooleanField(default=False)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Buổi quay'
        ordering = ['start', 'id']

    def __str__(self):
        return f'Buổi quay {self.start:%d/%m %H:%M}'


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


# ---- chương trình, kế hoạch tháng, chi phí quảng cáo ----
class Program(models.Model):
    """Dòng quảng cáo của một dịch vụ lớn, ít thay đổi (Sẹo BS Kiên). Quà, ngân sách từng tháng nằm ở kế hoạch."""
    name = models.CharField(max_length=100, unique=True)
    service = models.ForeignKey('services.Service', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    doctor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Trống: mọi cơ sở')
    long_term = models.BooleanField(default=True, help_text='Lâu dài: tháng sau tự chép sang kế hoạch. Tắt: theo mùa')
    start = models.DateField(null=True, blank=True)
    end = models.DateField(null=True, blank=True, help_text='Chỉ chương trình theo mùa mới có ngày kết thúc')
    info = models.JSONField(default=dict, blank=True, help_text='{mã mục thông tin (mkt_program_info): nội dung}')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Chương trình'
        ordering = ['-is_active', 'name']

    def __str__(self):
        return self.name


class Plan(models.Model):
    """Kế hoạch marketing của một tháng. Đổi giữa tháng thì lập bản mới; bản đang chạy giữ tới khi bản mới được duyệt."""
    DRAFT, PENDING, RETURNED, APPROVED, OLD = 'draft', 'pending', 'returned', 'approved', 'old'
    STATUS = [(DRAFT, 'Đang soạn'), (PENDING, 'Chờ duyệt'), (RETURNED, 'Cần sửa'), (APPROVED, 'Đã duyệt'), (OLD, 'Bản cũ')]
    OPEN = (DRAFT, PENDING, RETURNED)

    month = models.DateField(help_text='Ngày đầu tháng')
    version = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=10, choices=STATUS, default=DRAFT)
    focus = models.TextField(blank=True, help_text='Trọng tâm tháng và lý do')
    goal = models.JSONField(default=dict, help_text='{arrive: % SĐT đến, close: % khách đến mua, aov: trung bình mỗi đơn, msg: % nhắn tin để số, book: % SĐT đặt lịch}')
    other = models.JSONField(default=list, help_text='Chi phí ngoài quảng cáo: [{name, amount}]')
    content = models.JSONField(default=dict, help_text='{mã loại việc: số bài}')
    notes = models.JSONField(default=dict, help_text='Góp ý của người duyệt: {mục: chữ}')
    back_note = models.CharField(max_length=500, blank=True)
    steps = models.JSONField(default=list, help_text='Các bước duyệt, chụp lúc gửi')
    user = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+', help_text='Người gửi duyệt')
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


    class Meta:
        verbose_name = 'Kế hoạch marketing'
        ordering = ['-month', '-version']
        constraints = [
            models.UniqueConstraint(fields=['month', 'version'], name='mkt_plan_version_uniq'),
            models.UniqueConstraint(fields=['month'], condition=models.Q(status__in=('draft', 'pending', 'returned')), name='mkt_plan_one_open'),
            models.UniqueConstraint(fields=['month'], condition=models.Q(status='approved'), name='mkt_plan_one_live'),
        ]

    clinic_id = None      # kế hoạch chung toàn hệ; luồng duyệt hỏi tới ô này

    def __str__(self):
        return f'Kế hoạch {self.month:%m/%Y} bản {self.version}'


class PlanItem(models.Model):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name='items')
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name='plan_items')
    order = models.PositiveSmallIntegerField(default=0)
    on = models.BooleanField(default=True)
    offer = models.CharField(max_length=200, blank=True, help_text='Ưu đãi, quà tặng')
    condition = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['order', 'id']
        constraints = [models.UniqueConstraint(fields=['plan', 'program'], name='mkt_plan_program_uniq')]


class PlanLine(models.Model):
    """Một chương trình trên một nền tảng: ai chạy, ngân sách, mục tiêu SĐT."""
    item = models.ForeignKey(PlanItem, on_delete=models.CASCADE, related_name='lines')
    platform = models.CharField(max_length=60, help_text='Mã nền tảng (mkt_platform)')
    runner = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    budget = models.PositiveBigIntegerField(default=0)
    leads = models.PositiveIntegerField(default=0)
    start = models.DateField(null=True, blank=True, help_text='Ngày bắt đầu chạy trong tháng, ghi lúc duyệt')

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['item', 'platform'], name='mkt_line_platform_uniq')]


class MonthClose(models.Model):
    """Tháng đã chốt: kết quả được khoá lại, đổi cách tính hay sửa khách về sau không làm số tháng này đổi theo."""
    month = models.DateField(unique=True)
    rows = models.JSONField(default=list, help_text='[[chương trình, nền tảng, nguồn, ngày, SĐT, đặt lịch, đến, chốt, tiền thu, SĐT ở tỉnh khác]]')
    closed_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    closed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Tháng marketing đã chốt'
        ordering = ['-month']


class AdCost(models.Model):
    """Số của một ngày. Có dòng với cost = 0 nghĩa là hôm đó không chạy; không có dòng nghĩa là chưa nhập."""
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name='costs')
    platform = models.CharField(max_length=60)
    date = models.DateField()
    cost = models.PositiveBigIntegerField(null=True, blank=True)
    msg = models.PositiveIntegerField(null=True, blank=True)
    view = models.PositiveBigIntegerField(null=True, blank=True)
    click = models.PositiveIntegerField(null=True, blank=True)
    updated_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Chi phí quảng cáo ngày'
        ordering = ['date']
        constraints = [models.UniqueConstraint(fields=['program', 'platform', 'date'], name='mkt_cost_day_uniq')]
