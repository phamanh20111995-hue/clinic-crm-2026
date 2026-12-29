from django.db import models
from django.conf import settings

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


class CustomerImage(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='customer_images/%Y/%m/')
    IMAGE_TYPE_CHOICES = [('truoc','Trước ĐT'),('trong','Trong ĐT'),('sau','Sau ĐT'),('tinh_trang','Tình trạng')]
    image_type = models.CharField(max_length=20, choices=IMAGE_TYPE_CHOICES)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)


class CallHistory(models.Model):
    """Lịch sử gọi Tele — lần 1-20."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='calls')
    tele = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='call_histories')
    call_number = models.IntegerField()
    result = models.CharField(max_length=20, help_text="Ma trong danh muc 'lead_status'")
    consult_result = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)
    recording_file = models.FileField(upload_to='recordings/', blank=True)
    called_at = models.DateTimeField(auto_now_add=True)

    def get_result_display(self):
        from apps.cauhinh.services import catalog_name
        return catalog_name('lead_status', self.result)

    class Meta:
        verbose_name='Lịch sử gọi'; ordering=['-called_at']


class ReturnRequest(models.Model):
    """Yêu cầu hoàn số — cần Lead Tele duyệt."""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='return_requests')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name='return_requests')
    reason = models.TextField()
    recording_file = models.FileField(upload_to='recordings/')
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
