from django.contrib.auth.models import AbstractUser
from django.db import models
from django.conf import settings

ROLE_CHOICES = [
    ('QUAN_LY','Quản lý'),('CHU_DN','Chủ doanh nghiệp'),
    ('LEAD_SALE','Lead Sale'),('LEAD_TELE','Lead Tele'),('LEAD_CSKH','Lead CSKH'),
    ('SALE','Sale'),('TELE','Tele'),('CSKH','CSKH'),('LE_TAN','Lễ tân'),('KE_TOAN','Kế toán'),('THU_NGAN','Thu ngân'),
    ('MKT','Marketing'),('LEAD_MKT','Lead Marketing'),
    ('TRUC_PAGE','Trực page'),('LEAD_TRUC_PAGE','Lead Trực page'),
    ('SEEDING','Seeding'),('LEAD_SEEDING','Lead Seeding'),
    ('BS','Bác sĩ'),('KTV','Kỹ thuật viên'),('KHAC','Nhân viên khác'),
]
FULL_ACCESS_ROLES = frozenset(['QUAN_LY','CHU_DN','LEAD_SALE','LEAD_TELE','KE_TOAN','LE_TAN','LEAD_CSKH','CSKH'])
MANAGEMENT_ROLES = frozenset(['QUAN_LY','CHU_DN'])
LEAD_ROLES = frozenset(['LEAD_SALE','LEAD_TELE','LEAD_CSKH','QUAN_LY','CHU_DN'])

class User(AbstractUser):
    email = models.EmailField(unique=True, null=True, blank=True, help_text='Khong bat buoc: khong co thi dang nhap bang so dien thoai')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    custom_role = models.CharField(max_length=20, blank=True, default='', help_text='Ma vai tu tao (quyen.CustomRole). Co thi dung ten va bo quyen cua vai do, con lai theo role')
    phone = models.CharField(max_length=15, blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True)
    # Ho so ca nhan nhan vien tu cap nhat
    dob = models.DateField(null=True, blank=True, help_text='Ngay sinh')
    address = models.CharField(max_length=255, blank=True, help_text='Dia chi')
    bank_account = models.CharField(max_length=40, blank=True, help_text='So tai khoan nhan luong')
    bank_name = models.CharField(max_length=120, blank=True, help_text='Ngan hang')
    emergency_contact = models.CharField(max_length=160, blank=True, help_text='Nguoi lien he khan cap (ten + SDT)')
    # Nguoi phu trach IT/ky thuat: nhan thong bao & xu ly bao cao su co (ngoai QL/Chu DN)
    is_tech_support = models.BooleanField(default=False, help_text='Phu trach ky thuat / nhan bao cao su co')
    # Ma khoa man hinh (PIN) — moi nguoi tu dat, LUU DANG HASH, tach biet mat khau dang nhap
    lock_pin_hash = models.CharField(max_length=255, blank=True, default='', help_text='Hash ma khoa man hinh (khong phai mat khau)')
    # Tuy chon giao dien luu THEO TAI KHOAN (doi may/trinh duyet van giu): cot bang, tu dong lam moi...
    ui_prefs = models.JSONField(default=dict, blank=True, help_text='Tuy chon UI theo tai khoan (vd: letan_board = {cols, refresh_sec})')
    # Tai khoan (apps/accounts/people.py, security.py)
    is_slot = models.BooleanField(default=False, help_text='Vi tri tao san, chua co nguoi that')
    locked_at = models.DateTimeField(null=True, blank=True, help_text='Luc khoa tai khoan')
    session_no = models.PositiveIntegerField(default=0, help_text='Tang mot thi moi phien dang nhap cu het hieu luc')
    login_fails = models.PositiveSmallIntegerField(default=0)
    login_until = models.DateTimeField(null=True, blank=True, help_text='Nhap sai nhieu lan: tam chan dang nhap toi luc nay')
    pin_fails = models.PositiveSmallIntegerField(default=0)
    pin_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    home_clinic = models.ForeignKey('Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='home_users', help_text='Co so chinh cua user')
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'role']
    class Meta:
        verbose_name='Người dùng'; verbose_name_plural='Người dùng'; ordering=['-created_at']
    def __str__(self):
        return f'{self.get_full_name() or self.email} [{self.get_role_display()}]'
    def save(self, *args, **kwargs):
        self.email = self.email or None                 # o trong khong duoc trung nhau
        fields = kwargs.get('update_fields')
        # Doi mat khau o bat ky dau (ca trang quan tri) thi moi may dang dang nhap deu bi thoat
        if self.pk and self._password is not None and (fields is None or 'password' in fields):
            self.session_no += 1
            if fields is not None:
                kwargs['update_fields'] = {*fields, 'session_no'}
        super().save(*args, **kwargs)

    @property
    def role_key(self):
        """Mã vai dùng để tra quyền: vai tự tạo nếu có, không thì role."""
        from apps.quyen.services import custom_roles
        return self.custom_role if self.custom_role and self.custom_role in custom_roles() else self.role

    def get_role_display(self):
        from apps.quyen.services import custom_roles
        custom = custom_roles().get(self.custom_role) if self.custom_role else None
        return custom.name if custom else dict(ROLE_CHOICES).get(self.role, self.role)

    @property
    def display_name(self): return self.get_full_name() or self.email or self.username
    @property
    def has_full_customer_access(self): return self.role in FULL_ACCESS_ROLES
    @property
    def is_management(self): return self.role in MANAGEMENT_ROLES

class AccountToken(models.Model):
    """Link moi, link dat lai mat khau, ma xac thuc. Khong luu link va ma: chi luu phan de tinh lai hoac so khop."""
    INVITE, RESET, CODE = 'moi', 'dat_lai', 'ma'
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='account_tokens')
    kind = models.CharField(max_length=10, choices=[(INVITE, 'Link mời'), (RESET, 'Đặt lại mật khẩu'), (CODE, 'Mã xác thực')])
    secret = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    tries = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        verbose_name = 'Link và mã tài khoản'; ordering = ['-id']
    def __str__(self): return f'{self.get_kind_display()} {self.user_id}'

class Clinic(models.Model):
    name = models.CharField(max_length=200)
    address = models.TextField()
    phone = models.CharField(max_length=15)
    REGION_CHOICES = [('mien_bac','Miền Bắc'),('mien_trung','Miền Trung'),('mien_nam','Miền Nam')]
    region = models.CharField(max_length=20, blank=True, choices=REGION_CHOICES)
    is_active = models.BooleanField(default=True)
    organization = models.ForeignKey('Organization', null=True, blank=True, on_delete=models.SET_NULL, related_name='clinics')
    brand = models.ForeignKey('Brand', null=True, blank=True, on_delete=models.SET_NULL, related_name='clinics')
    code = models.CharField(max_length=20, blank=True, default='', help_text='Ma co so bat bien, dung lam tien to ma/scope')
    is_main = models.BooleanField(default=False, help_text='Co so chinh')
    status = models.CharField(max_length=10, choices=[('open','Dang mo'),('closed','Da dong')], default='open')
    email = models.EmailField(blank=True)
    province = models.CharField(max_length=60, blank=True, help_text='Tinh/thanh')
    timezone = models.CharField(max_length=40, default='Asia/Ho_Chi_Minh')
    daily_seq_start = models.PositiveIntegerField(default=1, help_text='So thu tu khach bat dau moi ngay, rieng tung co so')
    class Meta: verbose_name='Phòng khám'
    def __str__(self): return self.name

class Organization(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: verbose_name='To chuc'
    def __str__(self): return self.name

class Brand(models.Model):
    organization = models.ForeignKey('Organization', on_delete=models.CASCADE, related_name='brands')
    name = models.CharField(max_length=200)
    slug = models.SlugField()
    is_active = models.BooleanField(default=True)
    class Meta: verbose_name='Thuong hieu'
    def __str__(self): return self.name

class UserClinicAccess(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='clinic_access')
    clinic = models.ForeignKey('Clinic', on_delete=models.CASCADE, related_name='user_access')
    class Meta:
        unique_together = ['user', 'clinic']
        verbose_name = 'Quyen truy cap co so'
    def __str__(self): return f'{self.user} @ {self.clinic}'
