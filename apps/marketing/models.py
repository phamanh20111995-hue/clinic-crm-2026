"""Việc nội dung của Marketing và yêu cầu các bộ phận gửi sang.

Loại việc, bộ phận, kênh, loại lỗi... là danh mục (cauhinh.CatalogItem). Quy trình của việc được chép vào
TaskStep lúc tạo, nên sửa quy trình trong Cài đặt chỉ áp cho việc tạo sau. Lịch sử nằm ở audit.ActivityLog."""
import uuid
from pathlib import Path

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
    need = models.TextField(max_length=3000, blank=True, help_text='Yêu cầu. Chưa có thì việc chưa bắt đầu')
    urgent = models.BooleanField(default=False, help_text='Việc gấp')
    sizes = models.JSONField(default=list, blank=True, help_text='Mã kích thước (mkt_size)')
    pics = models.PositiveSmallIntegerField(null=True, blank=True, help_text='Số ảnh')
    length = models.CharField(max_length=60, blank=True, help_text='Mã thời lượng (mkt_length)')
    want = models.CharField(max_length=60, blank=True, help_text='Muốn khách làm gì (mkt_want)')
    must = models.CharField(max_length=300, blank=True, help_text='Bắt buộc có')
    avoid = models.CharField(max_length=300, blank=True, help_text='Không được có')
    refs = models.JSONField(default=list, blank=True, help_text='Bài tham khảo [{url, note}]')
    shots = models.JSONField(default=list, blank=True, help_text='Từng cảnh, từng ảnh [{sec, pic, text, src: id TaskSource}]')
    caption = models.TextField(max_length=5000, blank=True, help_text='Chữ đăng kèm bài, dùng chung mọi kênh')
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
    results = models.JSONField(default=dict, blank=True, help_text='{mã kênh: {view, react, msg, save, share, comment, hook, full, avg, len}} nhập tay hoặc tự kéo sau này')
    checks = models.JSONField(default=list, blank=True, help_text='Các mục đã xác nhận trước khi đăng')
    finished_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    ad_parent = models.ForeignKey('marketing.AdCreative', null=True, blank=True, on_delete=models.SET_NULL, related_name='remakes', help_text='Làm bản mới của mẫu quảng cáo nào')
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
    days = models.PositiveSmallIntegerField(default=1, help_text='Bản cũ tính theo ngày, chỉ còn dùng để chuyển dữ liệu')
    minutes = models.PositiveIntegerField(default=0, help_text='Thời gian làm, phút làm việc')
    strict = models.BooleanField(default=False, help_text='Chỉ người của bộ phận này được bấm, Lead không làm thay')
    shoot = models.BooleanField(default=False, help_text='Bước này cần xếp lịch quay')
    assignee = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='mkt_steps')
    src = models.BooleanField(default=False, help_text='Phải có tư liệu gốc mới chuyển sang bước này')
    due = models.DateField(help_text='Ngày của end, để lọc theo ngày')
    end = models.DateTimeField(null=True, blank=True, help_text='Phải xong trước giờ này')
    worked = models.PositiveIntegerField(null=True, blank=True, help_text='Đã làm bao nhiêu phút làm việc, cộng cả các lần phải sửa')
    warned = models.PositiveSmallIntegerField(default=0, help_text='1 đã báo sắp tới hạn, 2 đã báo trễ')
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['order']
        constraints = [models.UniqueConstraint(fields=['task', 'order'], name='mkt_step_order_uniq')]


def _source_path(_, name):
    """Tên ngẫu nhiên: có thể là ảnh khách nên đường dẫn không được đoán ra."""
    return f'marketing/nguon/{uuid.uuid4().hex}{Path(name).suffix.lower()}'


class TaskSource(models.Model):
    """Tư liệu gốc của một việc: link, file tải lên hoặc tư liệu trong kho. Có asset thì ContentTask.assets luôn đi theo."""
    task = models.ForeignKey(ContentTask, on_delete=models.CASCADE, related_name='sources')
    link = models.URLField(max_length=500, blank=True)
    file = models.FileField(upload_to=_source_path, blank=True)
    file_name = models.CharField(max_length=200, blank=True)
    asset = models.ForeignKey('marketing.Asset', null=True, blank=True, on_delete=models.CASCADE, related_name='+')
    note = models.CharField(max_length=300, blank=True, help_text='Dùng đoạn nào, ảnh nào')
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['task', 'asset'], condition=models.Q(asset__isnull=False), name='mkt_source_asset_uniq')]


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
    """Việc một bộ phận nhờ bộ phận khác làm (dept: bên nhận). Tên lớp giữ từ hồi chỉ có Marketing để khỏi chuyển bảng.
    Marketing: Lead chấm điểm rồi nhận bằng cách tạo việc (views.py). Bộ phận khác: nhận, giao người, báo xong (asks.py)."""
    NEW, LATER, ACCEPTED, FINISHED, REJECTED, WITHDRAWN = 'moi', 'sau', 'nhan', 'xong', 'tu_choi', 'rut'
    STATUS = [(NEW, 'Mới gửi'), (LATER, 'Để sau'), (ACCEPTED, 'Đang làm'), (FINISHED, 'Đã xong'), (REJECTED, 'Từ chối'), (WITHDRAWN, 'Đã rút')]
    MKT = 'mkt'

    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
    why = models.TextField()
    dept = models.CharField(max_length=60, default=MKT, db_index=True, help_text='Bộ phận nhận việc (danh mục work_dept)')
    kind = models.CharField(max_length=80, blank=True, help_text='Loại việc, giữ chữ lúc gửi')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    docs = models.JSONField(default=list, blank=True, help_text='Đính kèm: [{name, path}]')
    worker = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    promise = models.DateField(null=True, blank=True, help_text='Bên nhận hẹn xong ngày nào')
    result = models.CharField(max_length=500, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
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
        verbose_name = 'Nhờ bộ phận khác'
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
    auto = models.BooleanField(default=False, help_text='Cộng từ các chiến dịch, không sửa tay')
    kept = models.JSONField(null=True, blank=True, help_text='Số nhập tay trước khi số tự động thay vào, để trả lại khi bỏ số tự động')
    updated_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Chi phí quảng cáo ngày'
        ordering = ['date']
        constraints = [models.UniqueConstraint(fields=['program', 'platform', 'date'], name='mkt_cost_day_uniq')]


class ImportBatch(models.Model):
    """Một lần nhập số từ file. columns: cột nào ứng với ô nào, lần sau tự nhớ."""
    platform = models.CharField(max_length=60)
    file_name = models.CharField(max_length=200)
    columns = models.JSONField(default=dict)
    stats = models.JSONField(default=dict)
    user = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lần nhập số quảng cáo'
        ordering = ['-id']

    def __str__(self):
        return self.file_name


class Campaign(models.Model):
    """Chiến dịch trên trình quản lý quảng cáo: rất nhiều, lấy tự động hoặc từ file, không nhập tay. Gom vào chương trình thì chi phí mới tính."""
    platform = models.CharField(max_length=60, help_text='Mã nền tảng (mkt_platform)')
    external_id = models.CharField(max_length=60, blank=True, help_text='Trống khi file không có cột mã')
    account = models.CharField(max_length=60, blank=True)
    name = models.CharField(max_length=300)
    program = models.ForeignKey(Program, null=True, blank=True, on_delete=models.SET_NULL, related_name='campaigns')
    how = models.CharField(max_length=60, blank=True, help_text='Chữ của quy tắc đã gom; trống khi gom tay')
    is_skip = models.BooleanField(default=False, help_text='Không tính, ví dụ chiến dịch chạy thử')
    is_on = models.BooleanField(null=True, help_text='Trống: không rõ, file không ghi')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Chiến dịch quảng cáo'
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['platform', 'external_id'], condition=~models.Q(external_id=''), name='mkt_campaign_ext_uniq')]
        indexes = [models.Index(fields=['platform', 'name'], name='mkt_campaign_name_idx')]

    def __str__(self):
        return self.name


class CampaignDay(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='days')
    date = models.DateField()
    cost = models.PositiveBigIntegerField(default=0)
    msg = models.PositiveIntegerField(default=0)
    view = models.PositiveBigIntegerField(default=0)
    click = models.PositiveIntegerField(default=0)
    batch = models.ForeignKey(ImportBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name='days', help_text='Trống: tự lấy qua kết nối')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['campaign', 'date'], name='mkt_campaign_day_uniq')]
        indexes = [models.Index(fields=['date'], name='mkt_campaign_day_idx')]


class NameRule(models.Model):
    """Tên chiến dịch có chữ này thì thuộc chương trình nào."""
    text = models.CharField(max_length=60, unique=True)
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='name_rules')
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Quy tắc gom chiến dịch'
        ordering = ['text']

    def __str__(self):
        return self.text


class AdCreative(models.Model):
    """Một mẫu quảng cáo đang chạy. Số là cộng dồn từ lúc chạy tới hôm nhập, chép từ trình quản lý quảng cáo; sau này tự kéo theo external_id."""
    VIDEO, IMAGE = 'video', 'anh'
    MEDIA = [(VIDEO, 'Video'), (IMAGE, 'Ảnh')]

    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name='ads')
    platform = models.CharField(max_length=60, help_text='Mã nền tảng (mkt_platform)')
    month = models.DateField(help_text='Ngày đầu tháng bắt đầu chạy')
    angle = models.CharField(max_length=100, help_text='Góc nội dung')
    media = models.CharField(max_length=5, choices=MEDIA, default=VIDEO)
    version = models.PositiveSmallIntegerField(default=1)
    external_id = models.CharField(max_length=60, blank=True, help_text='Mã quảng cáo trên nền tảng')
    task = models.ForeignKey(ContentTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='ads')
    maker = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Người dựng hoặc thiết kế')
    cost = models.PositiveBigIntegerField(null=True, blank=True)
    view = models.PositiveBigIntegerField(null=True, blank=True)
    click = models.PositiveIntegerField(null=True, blank=True)
    hook = models.PositiveSmallIntegerField(null=True, blank=True, help_text='% dừng xem 3 giây')
    hold = models.PositiveSmallIntegerField(null=True, blank=True, help_text='% xem tiếp')
    freq = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, help_text='Một người gặp lại mấy lần')
    leads = models.PositiveIntegerField(null=True, blank=True, help_text='Trống thì đếm khách đã gắn mẫu này')
    counted_at = models.DateField(null=True, blank=True, help_text='Số tính tới ngày')
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name='ads')
    auto = models.BooleanField(default=False, help_text='Số cộng từ AdDay, không nhập tay')
    kept = models.JSONField(null=True, blank=True, help_text='Số nhập tay trước khi có số tự động')
    is_off = models.BooleanField(default=False)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Mẫu quảng cáo'
        ordering = ['-month', '-id']
        constraints = [models.UniqueConstraint(fields=['program', 'platform', 'angle', 'version'], name='mkt_ad_version_uniq')]

    def __str__(self):
        return f'{self.angle}, bản {self.version}'


class AdDay(models.Model):
    """Số từng ngày của một mẫu, lấy từ file hoặc kết nối."""
    ad = models.ForeignKey(AdCreative, on_delete=models.CASCADE, related_name='days')
    date = models.DateField()
    cost = models.PositiveBigIntegerField(default=0)
    view = models.PositiveBigIntegerField(default=0)
    click = models.PositiveIntegerField(default=0)
    plays = models.PositiveBigIntegerField(null=True, blank=True, help_text='Số lượt dừng xem từ 3 giây')
    batch = models.ForeignKey(ImportBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name='ad_days')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['ad', 'date'], name='mkt_ad_day_uniq')]


class Decision(models.Model):
    """Việc chốt ở họp tuần: ai làm, trước ngày nào."""
    text = models.CharField(max_length=300)
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='mkt_decisions')
    due = models.DateField()
    done_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Quyết định họp tuần'
        ordering = ['due', 'id']

    def __str__(self):
        return self.text[:80]


class Lesson(models.Model):
    """Bài học để lần sau dùng lại. Ngưng chương trình thì bắt buộc ghi."""
    text = models.CharField(max_length=1000)
    source = models.CharField(max_length=100, blank=True, help_text='Rút ra từ đâu, khi không thuộc chương trình')
    program = models.ForeignKey(Program, null=True, blank=True, on_delete=models.SET_NULL, related_name='lessons')
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Bài học'
        ordering = ['-id']

    def __str__(self):
        return self.text[:80]


# ---- kho tư liệu ----
class PostBatch(models.Model):
    """Một lần ghi số bài đăng: nhập từ file hoặc tự lấy. undo: số trước đó của từng bài, để bỏ được cả lần nhập."""
    channel = models.CharField(max_length=60)
    file_name = models.CharField(max_length=200)
    columns = models.JSONField(default=dict)
    as_of = models.DateField(help_text='Số tính tới ngày')
    undo = models.JSONField(default=list, help_text='[[id việc, số cũ]]')
    made = models.JSONField(default=list, help_text='id các bài ghi thêm ngoài kế hoạch')
    user = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lần nhập số bài đăng'
        ordering = ['-id']

    def __str__(self):
        return self.file_name


class PostMatch(models.Model):
    """Bài trên kênh ứng với việc nào, lần sau gặp lại thì tự nhớ. task trống: người nhập đã chọn bỏ qua."""
    channel = models.CharField(max_length=60)
    key = models.CharField(max_length=200)
    task = models.ForeignKey(ContentTask, null=True, on_delete=models.CASCADE, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['channel', 'key'], name='mkt_post_match_uniq')]


class ChannelRow(models.Model):
    """Số riêng của từng kênh, mỗi tháng một dòng cho mỗi từ khoá, cơ sở; mỗi tin gửi, buổi phát một dòng."""
    FAN, WORD, MAP, SEND, LIVE = 'fan', 'tk', 'bd', 'tin', 'live'

    channel = models.CharField(max_length=60)
    board = models.CharField(max_length=5)
    month = models.DateField()
    name = models.CharField(max_length=150, blank=True)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.CASCADE, related_name='+')
    task = models.ForeignKey(ContentTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    day = models.DateField(null=True, blank=True)
    data = models.JSONField(default=dict)
    user = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Số riêng của kênh'
        ordering = ['day', 'id']
        indexes = [models.Index(fields=['channel', 'board', 'month'], name='mkt_chrow_idx')]

    def __str__(self):
        return self.name or self.board


def _asset_path(obj, name):
    """Tên ngẫu nhiên: có ảnh khách nên đường dẫn không được đoán ra."""
    return f'marketing/kho/{uuid.uuid4().hex}{Path(name).suffix.lower()}'


def _thumb_path(obj, name):
    return f'marketing/xem/{uuid.uuid4().hex}.jpg'


class DriveMail(models.Model):
    """Một Gmail đang giữ tư liệu. Mail chia sẻ thư mục cho tài khoản của phần mềm, phần mềm chỉ xem."""
    mail = models.EmailField(unique=True)
    name = models.CharField(max_length=100, blank=True, help_text='Dùng để làm gì')
    keeper = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='drive_mails', help_text='Ai giữ mail này')
    quota = models.CharField(max_length=40, blank=True, help_text='Dung lượng, người giữ mail tự ghi')
    is_active = models.BooleanField(default=True)
    lost_at = models.DateTimeField(null=True, blank=True, help_text='Mất quyền xem từ lúc nào')
    last_ok = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Mail kho tư liệu'
        ordering = ['id']

    def __str__(self):
        return self.mail


class DriveFolder(models.Model):
    """Thư mục đang lấy. File trong đó, gồm cả thư mục con, vào kho theo loại và dịch vụ ghi ở đây."""
    mail = models.ForeignKey(DriveMail, on_delete=models.CASCADE, related_name='folders')
    drive_id = models.CharField(max_length=120, unique=True)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=60, help_text='Mã loại tư liệu (mkt_asset)')
    service = models.ForeignKey('services.Service', null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Trống: dùng chung')
    has_customer = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True)
    skipped = models.PositiveIntegerField(default=0, help_text='File trùng với tư liệu đã có nên không thêm')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name


class Asset(models.Model):
    """Ảnh, video, câu trả lời mẫu, bộ nhận diện dùng lại nhiều lần. Nội dung nằm ở AssetVersion."""
    kind = models.CharField(max_length=60, help_text='Mã loại tư liệu (mkt_asset)')
    name = models.CharField(max_length=150)
    service = models.ForeignKey('services.Service', null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Trống: dùng chung')
    has_customer = models.BooleanField(default=False, help_text='Có hình khách: phải theo hạn khách đồng ý')
    consent_until = models.DateField(null=True, blank=True, help_text='Khách cho dùng đến ngày này')
    consent_open = models.BooleanField(default=False, help_text='Khách cho dùng không thời hạn')
    tasks = models.ManyToManyField(ContentTask, blank=True, related_name='assets')
    source = models.OneToOneField(ContentTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='stored', help_text='Tự vào kho khi việc này đăng xong')
    is_active = models.BooleanField(default=True)
    fresh = models.BooleanField(default=False, help_text='Mới về từ Drive, chưa ai sắp xếp')
    folder = models.ForeignKey(DriveFolder, null=True, blank=True, on_delete=models.SET_NULL, related_name='assets')
    drive_id = models.CharField(max_length=120, blank=True, db_index=True, help_text='File nằm trên Drive, kho chỉ giữ ảnh xem nhanh')
    drive_name = models.CharField(max_length=250, blank=True)
    drive_mime = models.CharField(max_length=120, blank=True)
    drive_md5 = models.CharField(max_length=40, blank=True, db_index=True)
    drive_size = models.BigIntegerField(default=0)
    drive_gone = models.BooleanField(default=False, help_text='File đã bị xoá hoặc chuyển khỏi thư mục trên Drive')
    thumb = models.FileField(upload_to=_thumb_path, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Tư liệu'
        ordering = ['-id']

    def __str__(self):
        return self.name


class AssetVersion(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name='versions')
    no = models.PositiveSmallIntegerField()
    file = models.FileField(upload_to=_asset_path, blank=True)
    file_name = models.CharField(max_length=200, blank=True)
    link = models.URLField(max_length=500, blank=True)
    text = models.TextField(max_length=2000, blank=True)
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Chỉ câu trả lời mẫu mới cần duyệt')
    approved_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-no']
        constraints = [models.UniqueConstraint(fields=['asset', 'no'], name='mkt_asset_version_uniq')]


# ---- seeding ----
class SeedGroup(models.Model):
    name = models.CharField(max_length=150, unique=True)
    platform = models.CharField(max_length=60, help_text='Mã nơi đăng (mkt_seed_place)')
    link = models.URLField(max_length=500, blank=True)
    members = models.PositiveIntegerField(null=True, blank=True)
    rule = models.CharField(max_length=300, blank=True, help_text='Quy định của nhóm')
    allow_ads = models.BooleanField(default=True, help_text='Tắt: chỉ trả lời khi có người hỏi')
    fee = models.PositiveBigIntegerField(default=0, help_text='Phí mỗi bài')
    gap_days = models.PositiveSmallIntegerField(null=True, blank=True, help_text='Trống: theo Cài đặt')
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Nhóm seeding'
        ordering = ['-is_active', 'name']

    def __str__(self):
        return self.name


class SeedAccount(models.Model):
    """Chỉ có tài khoản thật. Không thêm loại đóng vai khách hàng: lời khen giả là quảng cáo sai sự thật."""
    KIND = [('page', 'Trang chính thức'), ('doctor', 'Bác sĩ, tên thật'), ('staff', 'Nhân viên, ghi rõ nơi làm'), ('partner', 'Người ảnh hưởng, có hợp đồng, gắn nhãn hợp tác')]
    name = models.CharField(max_length=100)
    platform = models.CharField(max_length=60, default='facebook', help_text='Mã nguồn khách (source): khách nhắn vào nick này mang nguồn đó')
    owner = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='seed_accounts', help_text='Người phụ trách: trả lời khách nhắn vào nick')
    kind = models.CharField(max_length=10, choices=KIND)
    link = models.URLField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Tài khoản đăng seeding'
        ordering = ['-is_active', 'name', 'platform']
        constraints = [models.UniqueConstraint(fields=['name', 'platform'], name='mkt_seed_account_uniq')]

    def __str__(self):
        return self.name


class SeedPost(models.Model):
    DRAFT, REVIEW, WAIT, LIVE, DONE, GONE = 'viet', 'duyet', 'cho', 'hien', 'xong', 'go'
    STATUS = [(DRAFT, 'Soạn bài'), (REVIEW, 'Chờ Lead duyệt'), (WAIT, 'Chờ nhóm duyệt'), (LIVE, 'Đang hiện'), (DONE, 'Kết thúc'), (GONE, 'Bị gỡ, từ chối')]
    OPEN = (DRAFT, REVIEW, WAIT, LIVE)

    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
    text = models.TextField(max_length=5000, blank=True)
    group = models.ForeignKey(SeedGroup, on_delete=models.PROTECT, related_name='posts')
    account = models.ForeignKey(SeedAccount, on_delete=models.PROTECT, related_name='posts')
    program = models.ForeignKey(Program, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    task = models.ForeignKey(ContentTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='seeds', help_text='Lấy lại từ bài đã duyệt')
    is_reply = models.BooleanField(default=False, help_text='Trả lời khi có người hỏi: không tính là bài đăng mới')
    date = models.DateField()
    status = models.CharField(max_length=6, choices=STATUS, default=DRAFT)
    note = models.CharField(max_length=300, blank=True, help_text='Lý do trả lại hoặc bị gỡ')
    link = models.URLField(max_length=500, blank=True)
    comments = models.PositiveIntegerField(default=0)
    fee = models.PositiveBigIntegerField(default=0)
    expense = models.ForeignKey('contracts.ExpenseRequest', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Bài seeding'
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.code} {self.title}'


# ---- cộng tác viên ----
class Freelancer(models.Model):
    """Người ngoài làm theo việc, không cần tài khoản phần mềm."""
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True)
    skills = models.CharField(max_length=200, blank=True, help_text='Chuyên môn')
    rate = models.PositiveBigIntegerField(default=0, help_text='Đơn giá')
    unit = models.CharField(max_length=40, blank=True, help_text='mỗi video, mỗi bài')
    payee_name = models.CharField(max_length=200, blank=True)
    payee_account = models.CharField(max_length=50, blank=True)
    payee_bank = models.CharField(max_length=120, blank=True)
    contract = models.URLField(max_length=500, blank=True, help_text='Link hợp đồng')
    note = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Cộng tác viên'
        ordering = ['-is_active', 'name']

    def __str__(self):
        return self.name


class Hire(models.Model):
    """Một việc thuê ngoài. Nghiệm thu xong thì sinh đề xuất chi, từ đó trạng thái đi theo đề xuất."""
    DOING, SENT, OK, CANCELLED = 'lam', 'nop', 'dat', 'huy'
    STATUS = [(DOING, 'Đang làm'), (SENT, 'Chờ nghiệm thu'), (OK, 'Đã nghiệm thu'), (CANCELLED, 'Đã huỷ')]

    freelancer = models.ForeignKey(Freelancer, on_delete=models.PROTECT, related_name='hires')
    task = models.ForeignKey(ContentTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='hires')
    title = models.CharField(max_length=200)
    amount = models.PositiveBigIntegerField()
    due = models.DateField()
    status = models.CharField(max_length=5, choices=STATUS, default=DOING)
    link = models.URLField(max_length=500, blank=True, help_text='Sản phẩm bàn giao')
    note = models.CharField(max_length=300, blank=True)
    expense = models.ForeignKey('contracts.ExpenseRequest', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    accepted_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Việc thuê ngoài'
        ordering = ['-id']

    def __str__(self):
        return self.title


class SeedChat(models.Model):
    """Một khách đang nhắn vào nick. Có số thì sinh khách và SeedLead."""
    NEW, TALK, ASKED, GOT, DROP = 'moi', 'noi', 'xin', 'co', 'bo'
    STEP = [(NEW, 'Mới nhắn'), (TALK, 'Đang nói chuyện'), (ASKED, 'Đã xin số, chờ khách'), (GOT, 'Đã có số'), (DROP, 'Không tiềm năng')]
    OPEN = (NEW, TALK, ASKED)

    name = models.CharField(max_length=100)
    account = models.ForeignKey(SeedAccount, on_delete=models.PROTECT, related_name='chats')
    post = models.ForeignKey(SeedPost, null=True, blank=True, on_delete=models.SET_NULL, related_name='chats')
    text = models.CharField(max_length=500, blank=True, help_text='Khách hỏi gì')
    link = models.URLField(max_length=500, blank=True)
    step = models.CharField(max_length=5, choices=STEP, default=NEW)
    step_at = models.DateTimeField()
    user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name='seed_chats', help_text='Người lo')
    remind_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=60, blank=True, help_text='Mã lý do không tiềm năng (mkt_seed_drop)')
    customer = models.ForeignKey('customers.Customer', null=True, blank=True, on_delete=models.SET_NULL, related_name='seed_chats')
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Khách nhắn nick'
        ordering = ['step_at', 'id']

    def __str__(self):
        return self.name


class SeedAsk(models.Model):
    """Câu hỏi chuyên môn: bác sĩ trả lời, nhân viên chép lại gửi khách."""
    chat = models.ForeignKey(SeedChat, on_delete=models.CASCADE, related_name='asks')
    doctor = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='seed_asks')
    text = models.CharField(max_length=500)
    answer = models.TextField(max_length=2000, blank=True)
    asked_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-id']


class SeedLead(models.Model):
    """Khách này do seeding xin được số. Có dòng này thì khách tính cho seeding, không tính cho quảng cáo; hoa hồng cũng đọc ở đây."""
    customer = models.OneToOneField('customers.Customer', on_delete=models.CASCADE, related_name='seed_lead')
    user = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL, related_name='seed_leads', help_text='Người xin được số; đổi người phụ trách nick thì vẫn giữ')
    account = models.ForeignKey(SeedAccount, on_delete=models.PROTECT, related_name='leads')
    post = models.ForeignKey(SeedPost, null=True, blank=True, on_delete=models.SET_NULL, related_name='seed_leads')
    is_new = models.BooleanField(default=True, help_text='False: số cũ của nơi khác, tính cho seeding từ lúc nhắn nick')
    at = models.DateTimeField()

    class Meta:
        verbose_name = 'Khách từ seeding'
        ordering = ['-at']
