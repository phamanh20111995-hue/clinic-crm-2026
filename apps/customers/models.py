from django.db import models
from django.conf import settings
from django.utils import timezone

class Customer(models.Model):
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=15, unique=True)
    dob = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=[('M','Nam'),('F','Nữ')], blank=True)
    address = models.TextField(blank=True)
    # Ho so day du (walk-in + 360) — them 2026-11-19, tat ca optional
    email = models.EmailField(blank=True, default='')
    quoc_tich = models.CharField(max_length=100, blank=True, default='', help_text='Quoc tich')
    dan_toc = models.CharField(max_length=100, blank=True, default='', help_text='Dan toc')
    loai_giay_to = models.CharField(max_length=20, blank=True, default='',
        choices=[('cccd','CCCD'),('ho_chieu','Hộ chiếu')], help_text='Loai giay to')
    so_giay_to = models.CharField(max_length=50, blank=True, default='', help_text='So CCCD / ho chieu')
    nghe_nghiep = models.CharField(max_length=200, blank=True, default='')
    noi_lam_viec = models.CharField(max_length=300, blank=True, default='')
    phuong_xa = models.CharField(max_length=100, blank=True, default='', help_text='Xa / phuong')
    so_nha = models.CharField(max_length=100, blank=True, default='', help_text='So nha')
    duong = models.CharField(max_length=300, blank=True, default='', help_text='Duong')
    source = models.CharField(max_length=60, help_text="Ma trong danh muc 'source' (Cai dat > Nguon khach)")
    DATA_TYPE_CHOICES = [('nong','Nóng'),('am','Ấm'),('thuong','Thường')]
    data_type = models.CharField(max_length=10, choices=DATA_TYPE_CHOICES, default='thuong')
    sale = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='customers', limit_choices_to={'role':'SALE'})
    tele = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='tele_customers', limit_choices_to={'role':'TELE'})
    cskh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='cskh_customers', limit_choices_to={'role':'CSKH'})
    ads = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='ads_customers', limit_choices_to={'role':'MKT'})
    program = models.ForeignKey('marketing.Program', null=True, blank=True, on_delete=models.SET_NULL, related_name='customers', help_text='Chuong trinh quang cao mang khach ve')
    mkt_post = models.ForeignKey('marketing.ContentTask', null=True, blank=True, on_delete=models.SET_NULL, related_name='customers', help_text='Den tu bai dang nao')
    mkt_channel = models.CharField(max_length=60, blank=True, default='', help_text='Kenh cua bai dang do')
    mkt_ad = models.ForeignKey('marketing.AdCreative', null=True, blank=True, on_delete=models.SET_NULL, related_name='customers', help_text='Den tu mau quang cao nao')
    program_at = models.DateTimeField(null=True, blank=True, help_text='Luc nhan lai va doi chuong trinh; trong thi SDT tinh theo created_at')
    truc_page = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='trucpage_customers', limit_choices_to={'role':'TRUC_PAGE'})
    services_interest = models.ManyToManyField('services.Service', blank=True, related_name='interested_customers')
    status = models.CharField(max_length=20, default='chua_goi', help_text="Ma trong danh muc 'lead_status' (Cai dat > Trang thai data)")
    call_count = models.IntegerField(default=0)
    customer_group = models.CharField(max_length=200, blank=True)
    appointment_date = models.DateField(null=True, blank=True)
    tele_at = models.DateTimeField(null=True, blank=True, help_text='Luc giao cho Tele dang giu, de tinh bao lau chua goi')
    late_told_at = models.DateTimeField(null=True, blank=True, help_text='Da bao Lead data de qua lau')
    province = models.CharField(max_length=100, blank=True)
    is_customer = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    is_deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name='created_customers')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    CARE_STATUS_CHOICES = [
        ('dang_theo','Đang theo liệu trình'),
        ('khieu_nai','Khiếu nại/chưa hài lòng'),
        ('tam_dung','Tạm dừng'),
        ('hen_quay_lai','Hẹn quay lại'),
        ('ngung','Ngừng/bỏ liệu trình'),
        ('hoan_thanh','Hoàn thành'),
    ]
    care_status = models.CharField(max_length=20, choices=CARE_STATUS_CHOICES, default='dang_theo')

    class Meta:
        verbose_name='Khách hàng'; verbose_name_plural='Khách hàng'; ordering=['-created_at']

    def __str__(self):
        return f'{self.full_name} – {self.phone}'

    @classmethod
    def from_db(cls, db, field_names, values):
        obj = super().from_db(db, field_names, values)
        obj._tele0 = obj.__dict__.get('tele_id', False)          # False: chưa tải cột này
        return obj

    def refresh_from_db(self, *args, **kwargs):
        super().refresh_from_db(*args, **kwargs)
        self._tele0 = self.__dict__.get('tele_id', False)

    def save(self, *args, **kwargs):
        was = getattr(self, '_tele0', None)
        if was is not False and self.tele_id != was:             # đổi Tele thì đồng hồ chưa gọi chạy lại từ đầu
            self.tele_at, self.late_told_at = timezone.now() if self.tele_id else None, None
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = {*kwargs['update_fields'], 'tele_at', 'late_told_at'}
        super().save(*args, **kwargs)
        self._tele0 = self.tele_id

    def get_status_display(self):
        from apps.cauhinh.services import catalog_name
        return catalog_name('lead_status', self.status)

    def get_source_display(self):
        from apps.cauhinh.services import catalog_name
        return catalog_name('source', self.source)


class CustomerTouch(models.Model):
    """Khach da co so nay nhan lai: lan nao, tu nguon va chuong trinh nao."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='touches')
    program = models.ForeignKey('marketing.Program', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    source = models.CharField(max_length=60, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lần nhắn lại'
        ordering = ['-created_at']


class _LivePhotos(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class CustomerImage(models.Model):
    """Ảnh, video của khách. Ảnh chưa biết của ai thì customer trống, nằm ở mục Ảnh chưa gắn khách. Xử lý: customers/photos.py."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, null=True, blank=True, related_name='images')
    image = models.FileField(upload_to='customer_images/%Y/%m/', max_length=200)
    thumb = models.FileField(upload_to='customer_images/%Y/%m/', max_length=200, blank=True, help_text='Ban nho de xem danh sach; trong thi dung ban goc')
    media = models.CharField(max_length=5, default='anh', choices=[('anh', 'Ảnh'), ('video', 'Video')])
    IMAGE_TYPE_CHOICES = [('truoc','Trước'),('trong','Trong lúc làm'),('sau','Sau'),('tinh_trang','Tình trạng'),('soi','Máy soi'),('khac','Khác')]
    image_type = models.CharField(max_length=20, choices=IMAGE_TYPE_CHOICES)
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.SET_NULL, null=True, blank=True, related_name='photos')
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    angle = models.CharField(max_length=40, blank=True, help_text="Ma danh muc 'photo_angle'")
    zone = models.CharField(max_length=80, blank=True)
    marks = models.JSONField(default=list, blank=True, help_text='Khoanh vung, ghim, thuoc do, che. Anh goc giu nguyen')
    source = models.CharField(max_length=10, default='tai', choices=[('tai', 'Tải lên'), ('chup', 'Chụp trong phần mềm'), ('may', 'Máy ảnh, máy soi'), ('tin', 'Khách gửi tin nhắn'), ('drive', 'Bỏ thẳng vào Drive')])
    file_name = models.CharField(max_length=200, blank=True, help_text='Ten file goc tren may nguoi tai')
    file_hash = models.CharField(max_length=64, blank=True, db_index=True, help_text='De bao anh trung')
    original = models.FileField(upload_to='customer_originals/%Y/%m/', max_length=200, blank=True, help_text='Ban goc nguyen ven. Trong: image chinh la ban goc (video, anh cu)')
    size = models.PositiveBigIntegerField(default=0, help_text='Dung luong ban goc')
    md5 = models.CharField(max_length=32, blank=True, help_text='De doi chieu voi ban tren Drive')
    drive_id = models.CharField(max_length=100, blank=True, db_index=True, help_text='Ma file tren Google Drive')
    drive_at = models.DateTimeField(null=True, blank=True, help_text='Luc chep xong va doi chieu dung')
    drive_try = models.DateTimeField(null=True, blank=True)
    drive_error = models.CharField(max_length=200, blank=True)
    drive_move = models.BooleanField(default=False, help_text='Da doi buoi, loai hoac khach: phai chuyen thu muc')
    freed = models.BooleanField(default=False, help_text='Ban goc chi con tren Drive')
    taken_at = models.DateTimeField(null=True, blank=True, help_text='Luc chup, doc tu file; khong co thi lay luc tai len')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)
    complaint = models.ForeignKey('Complaint', on_delete=models.SET_NULL, null=True, blank=True, related_name='photos')
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    delete_reason = models.CharField(max_length=255, blank=True)

    objects = _LivePhotos()
    all_objects = models.Manager()

    class Meta:
        base_manager_name = 'all_objects'
        verbose_name = 'Ảnh khách'
        ordering = ['id']

    def save(self, *args, **kwargs):
        if not self.taken_at:
            self.taken_at = self.uploaded_at or timezone.now()
        super().save(*args, **kwargs)


class PhotoFolder(models.Model):
    """Thư mục của khách trên Google Drive. Nhận theo mã của Drive nên đổi tên, chuyển chỗ vẫn đúng."""
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name='photo_folder')
    drive_id = models.CharField(max_length=100, db_index=True)
    name = models.CharField(max_length=250)
    dirs = models.JSONField(default=dict, blank=True, help_text='{buoi hoac ngay: ma, buoi|loai: ma}')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Thư mục ảnh trên Drive'


class PhotoConsent(models.Model):
    """Khách đồng ý cho dùng ảnh tới mức nào. Lần ký mới nhất chưa rút là lần có hiệu lực."""
    LEVELS = [('dieu_tri', 'Chỉ lưu hồ sơ điều trị'), ('noi_bo', 'Cho khách khác xem khi tư vấn tại phòng khám'), ('quang_cao', 'Cho dùng quảng cáo')]
    FACES = [('che', 'Phải che mắt'), ('ro', 'Được để rõ mặt')]
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='photo_consents')
    level = models.CharField(max_length=10, choices=LEVELS)
    face = models.CharField(max_length=3, choices=FACES, default='che')
    until = models.DateField(null=True, blank=True, help_text='Trong: khong thoi han')
    signature = models.TextField(help_text='base64 PNG')
    signer_name = models.CharField(max_length=200)
    signed_at = models.DateTimeField(auto_now_add=True)
    witness = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    revoke_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = 'Đồng ý dùng ảnh'
        ordering = ['-id']


class PhotoLink(models.Model):
    """Mã mở máy chụp trên điện thoại không cần đăng nhập: chỉ đúng một buổi, có hạn ngắn."""
    token = models.CharField(max_length=64, unique=True)
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.CASCADE, related_name='+')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = 'Mã chụp ảnh'


class PhotoRequest(models.Model):
    """Marketing dùng một cặp ảnh, hoặc một ảnh, video riêng. Duyệt xong thì bản sao vào Kho tư liệu."""
    STATUS = [('cho', 'Chờ duyệt'), ('duyet', 'Đã vào Kho tư liệu'), ('tu_choi', 'Không duyệt'), ('go', 'Đã gỡ')]
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='photo_requests')
    before = models.ForeignKey(CustomerImage, on_delete=models.CASCADE, related_name='+')
    after = models.ForeignKey(CustomerImage, on_delete=models.CASCADE, null=True, blank=True, related_name='+', help_text='Trong: dung mot anh, video rieng')
    note = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=8, choices=STATUS, default='cho')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    closed_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True)
    asset = models.OneToOneField('marketing.Asset', on_delete=models.SET_NULL, null=True, blank=True, related_name='photo_request')

    class Meta:
        verbose_name = 'Xin dùng ảnh khách'
        ordering = ['-id']


class CallHistory(models.Model):
    """Lịch sử gọi của Tele, Sale, CSKH. result, consult_result: mã danh mục call_result, call_next (cuộc gọi cũ: mã lead_status)."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='calls')
    tele = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='call_histories')
    call_number = models.IntegerField()
    result = models.CharField(max_length=20, help_text="Ma trong danh muc 'lead_status'")
    consult_result = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)
    recording_file = models.FileField(upload_to='recordings/', blank=True)
    called_at = models.DateTimeField(auto_now_add=True)
    dept = models.CharField(max_length=10, default='tele')
    kind = models.CharField(max_length=10, blank=True, default='', help_text='talk, miss, wrong, issue')
    next_kind = models.CharField(max_length=10, blank=True, default='', help_text='book, again, order, lost, none')
    reason = models.CharField(max_length=40, blank=True, default='', help_text="Ma trong danh muc 'lost_reason'")
    wait_minutes = models.PositiveIntegerField(null=True, blank=True, help_text='Cuoc goi dau: so phut tu luc nhan so')

    def get_result_display(self):
        from apps.cauhinh.services import catalog_name
        return catalog_name('lead_status', self.result)

    class Meta:
        verbose_name='Lịch sử gọi'; ordering=['-called_at']


class CallBack(models.Model):
    """Hẹn gọi lại, có ngày giờ thật. Mỗi khách mỗi bộ phận chỉ một hẹn đang mở."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='callbacks')
    dept = models.CharField(max_length=10)
    due_at = models.DateTimeField(db_index=True)
    note = models.CharField(max_length=300, blank=True, default='')
    auto = models.BooleanField(default=False, help_text='Phan mem tu hen vi khach khong nghe')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    done_at = models.DateTimeField(null=True, blank=True)
    told_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Hẹn gọi lại'
        ordering = ['due_at']


class ReturnRequest(models.Model):
    """Yêu cầu hoàn số — cần Lead Tele duyệt."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='return_requests')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name='return_requests')
    reason = models.TextField(blank=True, default='')
    recording_file = models.FileField(upload_to='recordings/', blank=True)
    review_note = models.CharField(max_length=300, blank=True, default='')
    REASON_CHOICES = [
        ('treu','KH trêu / số ảo'),('khong_ton_tai','Số không tồn tại'),
        ('nham_so','Không nhớ để lại số'),('trung','Số trùng KH cũ'),
    ]
    reason_type = models.CharField(max_length=20, choices=REASON_CHOICES)
    STATUS_CHOICES = [('pending','Chờ duyệt'),('approved','Đã duyệt'),('rejected','Từ chối')]
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='reviewed_returns')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name='Yêu cầu hoàn số'; ordering=['-created_at']

class CustomerNote(models.Model):
    """Ghi chu khach hang da-kenh (kieu Getfly). Ai cung them; chi tac gia + QL/CDN xoa."""
    CHANNEL_CHOICES = [
        ('khai_thac', 'Khai thác'),
        ('cham_soc',  'Chăm sóc'),
        ('dieu_tri',  'Điều trị'),
        ('noi_bo',    'Nội bộ'),
    ]
    customer   = models.ForeignKey('Customer', on_delete=models.CASCADE, related_name='note_entries')
    author     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='customer_notes')
    channel    = models.CharField(max_length=20, choices=CHANNEL_CHOICES, default='khai_thac')
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.SET_NULL, null=True, blank=True, related_name='visit_notes', help_text='Buoi kham gan voi ghi chu (neu co)')
    content    = models.TextField()
    is_deleted = models.BooleanField(default=False)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Ghi chú khách hàng'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_channel_display()} – {self.customer} ({self.created_at:%d/%m %H:%M})'


class CareRule(models.Model):
    """Nhip cham soc cau hinh duoc. service=null -> quy tac mac dinh toan he."""
    service = models.ForeignKey('services.Service', null=True, blank=True,
        on_delete=models.CASCADE, related_name='care_rules')
    care_days = models.PositiveIntegerField(default=1)
    rebook_days = models.PositiveIntegerField(default=14)
    risk_days = models.PositiveIntegerField(default=21)
    touches = models.JSONField(default=list, blank=True, help_text='Cac moc hoi tham [{days, name, way, text}], trong thi chi co moc care_days')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Quy tac cham soc'

    def __str__(self):
        ten = self.service.name if self.service else 'MAC DINH'
        return f'CareRule({ten}: {self.care_days}/{self.rebook_days}/{self.risk_days})'


class IntakeForm(models.Model):
    """Phieu tu khai QR — khach quet QR / mo link cong khai tu dien thong tin + tien su benh."""
    customer     = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='intake_forms')
    token        = models.CharField(max_length=64, unique=True)
    language     = models.CharField(max_length=5, default='vi')
    status       = models.CharField(max_length=12, default='pending')  # pending | submitted
    answers      = models.JSONField(default=dict, blank=True)
    consent      = models.BooleanField(default=False)
    consent_at   = models.DateTimeField(null=True, blank=True)
    expires_at   = models.DateTimeField()
    created_by   = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='intake_forms_created')
    created_at   = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Phieu tu khai'
        ordering = ['-created_at']

    def __str__(self):
        return f'IntakeForm({self.customer} - {self.status})'


class MedicalHistory(models.Model):
    """Tiền sử của khách. Câu hỏi nằm ở danh mục 'health_q'. Câu không có trong answers nghĩa là chưa hỏi."""
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name='medical_history')
    answers = models.JSONField(default=dict, blank=True, help_text='{ma cau hoi: co | khong}')
    allergy = models.CharField(max_length=500, blank=True, default='')
    drugs = models.CharField(max_length=500, blank=True, default='')
    other = models.CharField(max_length=500, blank=True, default='')
    skin_type = models.CharField(max_length=3, blank=True, default='')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tiền sử'


class ConsentForm(models.Model):
    """Phieu bieu mau TT51 + dong y — dien tai cho + ky dien tu. Dung chung 360 & ho so kham (E5)."""
    FORM_TYPES = [
        ('tien_su_di_ung', 'Phiếu khai thác tiền sử dị ứng'),
    ]
    STATUS = [('chua_lap', 'Chưa lập'), ('nhap', 'Nháp'), ('da_ky', 'Đã ký')]
    customer    = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='consent_forms')
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.SET_NULL, null=True, blank=True, related_name='consent_forms')
    form_type   = models.CharField(max_length=30, choices=FORM_TYPES, default='tien_su_di_ung')
    so_phieu    = models.CharField(max_length=30, blank=True, default='', help_text='DU-YYMMDD-xxxx, tu sinh')
    status      = models.CharField(max_length=12, choices=STATUS, default='nhap')
    answers     = models.JSONField(default=dict, blank=True)
    signature   = models.TextField(blank=True, default='', help_text='base64 PNG chu ky')
    signer_name = models.CharField(max_length=200, blank=True, default='')
    place       = models.CharField(max_length=120, blank=True, default='Hà Nội')
    witness     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='consent_witnessed')
    signed_at   = models.DateTimeField(null=True, blank=True)
    created_by  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='consent_forms_created')
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Phieu bieu mau TT51'
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.so_phieu:
            from django.utils import timezone
            d = timezone.localtime(self.created_at)
            code = f'DU-{d:%y%m%d}-{self.pk:04d}'
            ConsentForm.objects.filter(pk=self.pk).update(so_phieu=code)
            self.so_phieu = code

    def __str__(self):
        return f'ConsentForm({self.customer} - {self.get_status_display()})'


class Complaint(models.Model):
    """Khiếu nại, góp ý của khách. Mọi luật ở customers/complaints.py."""
    KINDS = [('khieu_nai', 'Khiếu nại'), ('gop_y', 'Góp ý')]
    LEVELS = [('nang', 'Nghiêm trọng'), ('vua', 'Trung bình'), ('nhe', 'Nhẹ')]
    STATUS = [('moi', 'Mới, chưa giao'), ('dang', 'Đang xử lý'), ('xong', 'Đã xong')]
    VERDICTS = [('binh_thuong', 'Phản ứng bình thường'), ('theo_doi', 'Cần theo dõi'), ('kham_lai', 'Cần khám lại ngay')]
    code = models.CharField(max_length=30, unique=True)
    kind = models.CharField(max_length=10, choices=KINDS, default='khieu_nai')
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, null=True, blank=True, related_name='complaints')
    contact = models.CharField(max_length=200, blank=True, help_text='Ten, so dien thoai khi khach chua co ho so')
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.SET_NULL, null=True, blank=True, related_name='complaints')
    types = models.JSONField(default=list, blank=True, help_text="Ma danh muc 'complaint_type'")
    level = models.CharField(max_length=5, choices=LEVELS, default='vua')
    channel = models.CharField(max_length=40, blank=True, help_text="Ma danh muc 'complaint_channel'")
    content = models.TextField()
    status = models.CharField(max_length=5, choices=STATUS, default='moi')
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='complaints_held')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    received_at = models.DateTimeField()
    due_at = models.DateTimeField(null=True, blank=True)
    contacted_at = models.DateTimeField(null=True, blank=True, help_text='Lan dau lien he khach')
    need_doctor = models.BooleanField(default=False)
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='complaints_opinion')
    verdict = models.CharField(max_length=12, choices=VERDICTS, blank=True)
    opinion = models.TextField(blank=True)
    opinion_at = models.DateTimeField(null=True, blank=True)
    result = models.TextField(blank=True, help_text='Da lam gi, da hua gi')
    cause = models.CharField(max_length=40, blank=True, help_text="Ma danh muc 'complaint_cause'")
    remind = models.BooleanField(default=False, help_text='Nhac khi khach quay lai')
    remind_text = models.CharField(max_length=300, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    follow_on = models.DateField(null=True, blank=True, help_text='Ngay hoi lai khach sau khi xong')
    followed_at = models.DateTimeField(null=True, blank=True)
    care_before = models.CharField(max_length=20, blank=True, help_text='Tinh trang cham soc truoc khi khieu nai, xong thi tra ve')
    told_new = models.BooleanField(default=False, help_text='Da bao co khieu nai moi')
    told_contact_at = models.DateTimeField(null=True, blank=True)
    told_late_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Khiếu nại'
        ordering = ['-id']
        indexes = [models.Index(fields=['status', 'due_at'], name='khieu_nai_han')]

    def __str__(self):
        return self.code


class ComplaintLog(models.Model):
    """Quá trình xử lý, chỉ thêm."""
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name='logs')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    text = models.CharField(max_length=1000)
    by_hand = models.BooleanField(default=False, help_text='Nguoi xu ly tu ghi, khac voi dong phan mem ghi')
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']


class ComplaintOffer(models.Model):
    """Đền bù. Tặng buổi: phiếu điều chỉnh buổi. Hoàn tiền: phiếu hoàn. Giảm giá: duyệt ngay ở đây rồi dùng cho một đơn."""
    KINDS = [('buoi', 'Tặng buổi'), ('giam', 'Giảm giá'), ('hoan', 'Hoàn tiền')]
    STATUS = [('pending', 'Chờ duyệt'), ('approved', 'Đã duyệt'), ('rejected', 'Không duyệt'), ('withdrawn', 'Đã rút')]
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name='offers')
    kind = models.CharField(max_length=4, choices=KINDS)
    amount = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=255, blank=True)
    adjustment = models.OneToOneField('contracts.SessionAdjustment', on_delete=models.SET_NULL, null=True, blank=True, related_name='complaint_offer')
    refund = models.OneToOneField('contracts.Refund', on_delete=models.SET_NULL, null=True, blank=True, related_name='complaint_offer')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    steps = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default='pending')
    close_note = models.CharField(max_length=255, blank=True)
    contract = models.ForeignKey('contracts.Contract', on_delete=models.SET_NULL, null=True, blank=True, related_name='complaint_offers', help_text='Don da dung muc giam')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
