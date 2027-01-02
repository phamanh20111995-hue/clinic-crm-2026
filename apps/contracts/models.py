from django.db import models
from django.conf import settings
from django.utils import timezone
class Contract(models.Model):
    contract_no = models.CharField(max_length=20, unique=True)
    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='contracts')
    appointment = models.ForeignKey('appointments.Appointment', null=True, blank=True, on_delete=models.SET_NULL)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='contracts')
    # Nguoi ban (duoc tinh doanh thu) - mac dinh = nguoi tao, chon tay khi le tan/KT nhap ho
    nguoi_ban = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='sold_contracts')
    items = models.JSONField(default=list)
    promotions = models.JSONField(default=list)
    gifts = models.JSONField(default=list)
    total_amount = models.DecimalField(max_digits=15, decimal_places=0)
    discount_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    final_amount = models.DecimalField(max_digits=15, decimal_places=0)
    PAYMENT_METHOD_CHOICES = [('cash','Tiền mặt'),('transfer','Chuyển khoản'),('combined','Kết hợp'),('card','Thẻ'),('installment','Trả góp')]
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    cash_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    transfer_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    # Tra gop luc tao HD: phan nha tai tro ganh (principal) + thong tin de vat chat hoa luc duyet
    installment_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phan tra gop (goc nha tai tro ganh) khi tao HD')
    installment_info = models.JSONField(default=dict, blank=True, help_text='provider, ref_no, phi, ben chiu... de tao Installment luc duyet')
    # The/QR (VNPAY): tinh thuc thu NGAY luc quet, PK chiu phi, net ve bank T+1 (quet so du)
    card_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Tien khach quet the (gross) khi tao HD')
    card_info = models.JSONField(default=dict, blank=True, help_text='provider (VNPAY), fee (phi PK chiu), ref (ma GD)')
    PAYMENT_STATUS_CHOICES = [('pending','Chưa nhận'),('received','Đã nhận'),('partial','Nhận một phần')]
    payment_status = models.CharField(max_length=10, choices=PAYMENT_STATUS_CHOICES, default='pending')
    APPROVAL_STATUS_CHOICES = [('draft','Nháp'),('pending_kt','Chờ KT duyệt'),('approved','Đã duyệt'),('rejected','Từ chối'),('cancelled','Đã huỷ')]
    approval_status = models.CharField(max_length=15, choices=APPROVAL_STATUS_CHOICES, default='draft')
    SALE_ROUND_CHOICES = [('sale', 'Sale (vòng 1)'), ('upsale', 'Upsale (vòng 2+)')]
    sale_round = models.CharField(max_length=10, choices=SALE_ROUND_CHOICES, default='sale')
    so_buoi = models.PositiveIntegerField(default=0, help_text='Tong so buoi lieu trinh mua')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='created_contracts')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_contracts')
    approved_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='cancelled_contracts')
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    due_date = models.DateField(null=True, blank=True, help_text='Khach hen tra phan con no (contracts/debt.py)')
    invoice_info = models.JSONField(default=dict, blank=True, help_text='Khach yeu cau hoa don: want, buyer, tax_code, address, email')
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)
    class Meta: verbose_name='Hợp đồng'; ordering=['-created_at']
    def __str__(self): return f'{self.contract_no} — {self.customer}'

    @property
    def paid_total(self):
        """Khach da tra (gom coc da tru). HD chua duyet thi chua co phieu thu -> lay so khai luc tao HD."""
        paid = [p.total for p in self.payments.all()]
        if paid or Payment.all_objects.filter(contract=self).exists():      # moi phieu deu da huy = chua tra dong nao
            money = sum(paid)
        else:
            money = self.cash_amount + self.transfer_amount + self.card_amount + self.installment_amount
        return money + sum(d.amount for d in self.applied_deposits.all() if d.status == 'da_dung' and not d.is_deleted)

    @property
    def held_amount(self):
        """Tien cua khach dang giu o phong kham: phieu thu that + coc da tru - da hoan (gom phi hoan)."""
        return int(sum(p.total for p in self.payments.all())
                   + sum(d.amount for d in self.applied_deposits.all() if d.status == 'da_dung' and not d.is_deleted)
                   - sum(r.amount + r.fee for r in self.paid_refunds))

    @property
    def paid_refunds(self):
        return [r for r in self.refunds.all() if r.status == 'paid']

    @property
    def returned_value(self):
        """Gia tri buoi khach da tra lai, bot khoi doanh thu cua don."""
        return int(sum(r.value for r in self.paid_refunds))

    @property
    def net_amount(self):
        return int(self.final_amount) - self.returned_value

    @property
    def active_refund(self):
        return next((r for r in self.refunds.all() if r.status in ('pending', 'approved')), None)


class ContractLine(models.Model):
    """Mot dong cua don hang: dich vu, san pham hoac qua tang. Chi doi duoc khi don con nhap (contracts/ledger.py)."""
    KIND_CHOICES = [('service', 'Dịch vụ'), ('product', 'Sản phẩm')]
    contract = models.ForeignKey('Contract', on_delete=models.CASCADE, related_name='lines')
    position = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='service')
    service = models.ForeignKey('services.Service', null=True, blank=True, on_delete=models.PROTECT, related_name='contract_lines')
    product = models.ForeignKey('inventory.Product', null=True, blank=True, on_delete=models.PROTECT, related_name='contract_lines')
    name = models.CharField(max_length=200, help_text='Ten luc ban')
    qty = models.PositiveIntegerField(default=1, help_text='So buoi hoac so luong')
    price = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Thanh tien truoc giam')
    discount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    is_gift = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Dong don hang'
        ordering = ['position', 'id']

    def __str__(self):
        return f'{self.contract_id} - {self.name}'

    @property
    def amount(self):
        return max(0, int(self.price) - int(self.discount))


class TreatmentCourse(models.Model):
    """Lieu trinh theo tung dich vu, sinh ra khi chot HD."""
    contract = models.ForeignKey('Contract', on_delete=models.CASCADE, related_name='courses')
    line = models.ForeignKey('ContractLine', null=True, blank=True, on_delete=models.SET_NULL, related_name='courses')
    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='treatment_courses')
    service = models.ForeignKey('services.Service', on_delete=models.PROTECT, related_name='courses')
    so_buoi = models.PositiveIntegerField(default=0, help_text='Tong so buoi mua cho dich vu nay')
    note = models.TextField(blank=True)
    valid_months = models.PositiveSmallIntegerField(default=0, help_text='So thang dung duoc, chep tu dich vu luc duyet don. 0 = khong het han')
    expires_on = models.DateField(null=True, blank=True, help_text='Ngay cuoi con dung duoc (contracts/expiry.py)')
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lieu trinh'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.customer} - {self.service} ({self.so_buoi} buoi)'

    @property
    def so_buoi_da_dung(self):
        return self.sessions.filter(is_deleted=False).count()

    # HD o trang thai nay thi goi moi duoc dung (tru buoi, tinh vao 'con lai')
    # (Cai dat > Lich hen > Quy dinh: 'appt.session_usable')
    @staticmethod
    def usable_statuses():
        from apps.cauhinh.services import get_setting
        return ('pending_kt', 'approved') if get_setting('appt.session_usable') == 'submitted' else ('approved',)

    @property
    def expired(self):
        return bool(self.expires_on) and self.expires_on < timezone.localdate()

    @property
    def usable(self):
        """Trừ buổi được ngay: đơn hợp lệ và gói chưa hết hạn (hết hạn chỉ nhắc hay chặn: cài đặt 'pack.expired')."""
        from apps.cauhinh.services import get_setting
        return self.order_ok and not (self.expired and get_setting('pack.expired') == 'chan')

    @property
    def order_ok(self):
        from apps.cauhinh.services import get_setting
        c = self.contract
        if self.is_deleted or c.is_deleted or c.approval_status not in self.usable_statuses():
            return False
        return get_setting('appt.session_usable') != 'approved_paid' or c.paid_total - sum(r.amount + r.fee for r in c.paid_refunds) >= c.net_amount

    @property
    def buoi_con_lai(self):
        """Buổi dùng được ngay. Gói hết hạn bị chặn thì là 0, số buổi khách còn xem ở con_lai."""
        return self.con_lai if self.usable else 0

    @property
    def con_lai(self):
        return max(0, self.so_du - self.locked) if self.order_ok else 0

    @property
    def locked(self):
        """Buoi dang khoa vi nam trong phieu hoan tien chua xong."""
        r = self.contract.active_refund
        return sum(i['k'] for i in r.items if i['course'] == self.pk) if r else 0

    @property
    def so_du(self):
        """So du theo so buoi. Goi chua mo so (don nhap, du lieu cu chua nap): tam tinh mua - da dung."""
        total = self.entries.aggregate(s=models.Sum('change'))['s']
        return self.so_buoi - self.so_buoi_da_dung if total is None else total


class Refund(models.Model):
    """Phieu hoan tien: gui -> duyet -> chi. Buoi, cong no, so quy chi doi khi da chi (contracts/refunds.py)."""
    STATUS_CHOICES = [('pending', 'Chờ duyệt'), ('approved', 'Đã duyệt, chờ chi'), ('paid', 'Đã hoàn'),
                      ('rejected', 'Từ chối'), ('withdrawn', 'Đã rút')]
    METHOD_CHOICES = [('cash', 'Tiền mặt'), ('transfer', 'Chuyển khoản')]
    code = models.CharField(max_length=20, unique=True)
    contract = models.ForeignKey('Contract', null=True, blank=True, on_delete=models.PROTECT, related_name='refunds')
    deposit = models.ForeignKey('Deposit', null=True, blank=True, on_delete=models.PROTECT, related_name='refunds')
    customer = models.ForeignKey('customers.Customer', on_delete=models.PROTECT, related_name='refunds')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='refunds')
    items = models.JSONField(default=list, blank=True, help_text='[{course, line, name, k, value}] buoi tra lai')
    value = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Gia tri buoi tra lai, bot khoi doanh thu')
    calc = models.JSONField(default=dict, blank=True, help_text='Cach tinh, chup luc gui')
    fee = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phan phong kham giu lai')
    amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Tien tra khach')
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='transfer')
    payee = models.CharField(max_length=200, blank=True, help_text='Tai khoan nhan cua khach')
    reason = models.CharField(max_length=255)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='refunds_requested')
    steps = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    close_note = models.CharField(max_length=255, blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='refunds_paid')
    paid_at = models.DateField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Phieu hoan tien'
        ordering = ['-id']

    def __str__(self):
        return f'{self.code} {self.amount}'


class SessionAdjustment(models.Model):
    """Yeu cau cong / tru buoi (ghi nham, bu cho khach). Duyet xong moi vao so buoi."""
    STATUS_CHOICES = [('pending', 'Chờ duyệt'), ('approved', 'Đã duyệt'), ('rejected', 'Từ chối'), ('withdrawn', 'Đã rút')]
    course = models.ForeignKey('TreatmentCourse', on_delete=models.PROTECT, related_name='adjustments')
    change = models.IntegerField()
    old_expiry = models.DateField(null=True, blank=True)
    new_expiry = models.DateField(null=True, blank=True, help_text='Co ngay nay la phieu gia han, change = 0')
    reason = models.CharField(max_length=255)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='session_adjustments')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='session_adjustments')
    steps = models.JSONField(default=list, blank=True, help_text='Cac buoc duyet, chup luc gui (apps/duyet)')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    close_note = models.CharField(max_length=255, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Dieu chinh buoi'
        ordering = ['-id']

    def __str__(self):
        return f'{self.code} {self.change:+d}'

    @property
    def code(self):
        return f'DC-{self.pk:05d}' if self.pk else 'DC'

    @property
    def what(self):
        return f'dùng tới {self.new_expiry:%d/%m/%Y}' if self.new_expiry else f'{self.change:+d} buổi'


class SessionEntry(models.Model):
    """So buoi: moi lan cong / tru mot dong. Chi ghi qua contracts/ledger.py, khong sua, khong xoa."""
    KIND_CHOICES = [
        ('mua', 'Mua'), ('dung', 'Dùng'), ('hoan_buoi', 'Trả lại buổi'), ('dieu_chinh', 'Điều chỉnh'),
        ('thu_hoi', 'Thu hồi do hoàn tiền'), ('huy', 'Huỷ đơn'), ('gia_han', 'Gia hạn'),
    ]
    course = models.ForeignKey('TreatmentCourse', on_delete=models.PROTECT, related_name='entries')
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    before = models.IntegerField()
    change = models.IntegerField()
    after = models.IntegerField()
    session = models.ForeignKey('TreatmentSession', null=True, blank=True, on_delete=models.PROTECT, related_name='entries')
    doc = models.CharField(max_length=60, blank=True, help_text='Ma don / lich hen / phieu')
    reason = models.CharField(max_length=255, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='session_entries')
    actor_name = models.CharField(max_length=150, blank=True)
    date = models.DateField()
    is_backfill = models.BooleanField(default=False, help_text='Nap bu tu du lieu truoc khi co so')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'So buoi'
        ordering = ['-id']

    def __str__(self):
        return f'{self.course_id} {self.kind} {self.change:+d}'

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError('So buoi khong sua duoc, hay ghi dong nguoc lai.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('So buoi khong xoa duoc, hay ghi dong nguoc lai.')


class TreatmentSession(models.Model):
    """Tung buoi thuc hien lieu trinh."""
    course = models.ForeignKey('TreatmentCourse', on_delete=models.CASCADE, related_name='sessions')
    appointment = models.ForeignKey('appointments.Appointment', null=True, blank=True, on_delete=models.SET_NULL, related_name='treatment_sessions')
    date = models.DateField(null=True, blank=True)
    ktv = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='treatment_sessions')
    notes = models.TextField(blank=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # ── Xac nhan tua 2 lop (maker=le tan check-out, checker=BS/KTV xac nhan/tu choi qua Zalo) ──
    TUA_STATUS_CHOICES = [
        ('cho_xac_nhan', 'Chờ xác nhận'),
        ('da_xac_nhan', 'Đã xác nhận'),
        ('tu_choi', 'Từ chối'),
    ]
    tua_status = models.CharField(max_length=15, choices=TUA_STATUS_CHOICES, default='cho_xac_nhan',
                                  help_text='Chi buoi da_xac_nhan moi tinh tua vao luong')
    tua_confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                         on_delete=models.SET_NULL, related_name='tua_confirmations')
    tua_confirmed_at = models.DateTimeField(null=True, blank=True)
    tua_reject_reason = models.TextField(blank=True)

    class Meta:
        verbose_name = 'Buoi dieu tri'
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f'Buoi {self.date} - {self.course}'


class TuaAllocation(models.Model):
    """Chia tua 1 buoi cho tung nguoi (BS tu van / BS dieu tri / KTV / Sale) — maker-checker 2 lop.
    Le tan chia (tao luc check-out) = lop 1; moi nguoi tu xac nhan/tu choi = lop 2.
    Chi dong da_xac_nhan moi tinh tua vao luong."""
    ROLE_CHOICES = [
        ('BS_TU_VAN', 'BS tư vấn'),
        ('BS_DIEU_TRI', 'BS điều trị'),
        ('KTV', 'KTV'),
        ('SALE', 'Sale'),
    ]
    STATUS_CHOICES = [
        ('cho_xac_nhan', 'Chờ xác nhận'),
        ('da_xac_nhan', 'Đã xác nhận'),
        ('tu_choi', 'Từ chối'),
        ('huy', 'Đã hủy'),
    ]
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.CASCADE, related_name='tua_allocations')
    session = models.ForeignKey('TreatmentSession', null=True, blank=True, on_delete=models.SET_NULL, related_name='tua_allocations')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tua_allocations')
    role = models.CharField(max_length=15, choices=ROLE_CHOICES)
    service_name = models.CharField(max_length=200, blank=True, help_text='Snapshot ten DV luc chia')
    amount = models.DecimalField(max_digits=10, decimal_places=0, default=0, help_text='Tien tua nguoi nay duoc chia')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='cho_xac_nhan')
    confirmed_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='tua_allocations_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['appointment', 'user', 'role']
        verbose_name = 'Chia tua'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_role_display()} {self.user} — {self.amount} ({self.get_status_display()})'


class LivePayments(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(void_at__isnull=True)


class LiveInstallments(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(payment__void_at__isnull=True)


class Payment(models.Model):
    """Mot lan thu tien cho hop dong. 1 HD co the co nhieu Payment (tra gop)."""
    contract = models.ForeignKey('Contract', on_delete=models.CASCADE, related_name='payments')
    total = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Tong lan thu = tien mat + chuyen khoan + the + tra gop')
    cash_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    transfer_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    card_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Quet the/QR (VNPAY) - tinh thuc thu ngay')
    card_fee = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phi VNPAY PK chiu (gross - net)')
    card_ref = models.CharField(max_length=50, blank=True, help_text='Ma GD VNPAY de doi soat')
    card_settled = models.BooleanField(default=False, help_text='The: net da ve bank chua (quet so du) - cho doi soat')
    card_settled_at = models.DateField(null=True, blank=True, help_text='Ngay tien the thuc ve bank')
    installment_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phan tra gop qua don vi tai chinh')
    received_at = models.DateField(null=True, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='payments_received')
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    VERIFY_STATUS_CHOICES = [
        ('cho_xac_nhan', 'Chờ xác nhận'),
        ('da_xac_nhan', 'Đã xác nhận'),
        ('lech', 'Lệch - cần sửa'),
    ]
    verify_status = models.CharField(max_length=15, choices=VERIFY_STATUS_CHOICES, default='cho_xac_nhan')
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='payments_verified')
    verified_at = models.DateTimeField(null=True, blank=True)
    verify_note = models.TextField(blank=True)
    # Huy phieu ghi nham (order_actions.void_payment). Phieu nam lai nhung khong vao phep cong nao.
    void_at = models.DateTimeField(null=True, blank=True)
    void_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='payments_voided')
    void_reason = models.CharField(max_length=255, blank=True)

    objects = LivePayments()             # mac dinh (ca contract.payments): chi phieu con hieu luc
    all_objects = models.Manager()

    class Meta:
        verbose_name = 'Phieu thu tien'
        ordering = ['-received_at', '-created_at']

    def __str__(self):
        return f'{self.contract.contract_no} - {self.total}'

    @property
    def is_installment_settled(self):
        """True neu khong co tra gop, hoac tat ca khoan tra gop da ve ket."""
        insts = list(self.installments.all())
        return all(i.status == 'da_ve' for i in insts) if insts else True

    @property
    def settled_total(self):
        """KHACH DA TRA (gross): TM + CK + The luon tinh (the quet la thu ngay); tra gop chi tinh khi da giai ngan.
        Day la so cho CONG NO (con no = doanh thu - khach da tra). Phi KHONG tru o day."""
        base = int(self.cash_amount) + int(self.transfer_amount) + int(self.card_amount)
        if self.is_installment_settled:
            base += int(self.installment_amount)
        return base

    @property
    def fee_total(self):
        """Phi PK chiu da phat sinh (phi the VNPAY + phi tra gop da giai ngan). = chi phi PK, khong dung doanh thu."""
        fee = int(self.card_fee)
        for i in self.installments.all():
            if i.status == 'da_ve':
                fee += int(i.fee_pk)
        return fee

    @property
    def net_settled(self):
        """TIEN THUC VE KET/BANK = khach da tra (gross) - phi."""
        return self.settled_total - self.fee_total

    @property
    def card_net(self):
        """Tien the thuc ve bank sau phi VNPAY (gross - phi)."""
        return int(self.card_amount) - int(self.card_fee)

    @property
    def pending_total(self):
        """Tien tra gop DANG CHO giai ngan (chua ve ket)."""
        return 0 if self.is_installment_settled else int(self.installment_amount)


class Installment(models.Model):
    """Chi tiet phan tra gop cua mot Payment: nha tai tro, phi chuyen doi, lai, giai ngan."""
    PROVIDER_TYPE_CHOICES = [
        ('vay_tieu_dung', 'Vay tiêu dùng'),
        ('the_tin_dung', 'Thẻ tín dụng'),
    ]
    BEARER_CHOICES = [
        ('pk', 'Phòng khám chịu'),
        ('khach', 'Khách chịu'),
        ('chia', 'Chia'),
    ]
    STATUS_CHOICES = [
        ('cho_duyet', 'Chờ duyệt hồ sơ'),
        ('cho_giai_ngan', 'Chờ giải ngân'),
        ('da_ve', 'Đã giải ngân'),
    ]
    payment = models.ForeignKey('Payment', on_delete=models.CASCADE, related_name='installments')
    provider = models.CharField(max_length=100, help_text='Home Credit / FE Credit / VNPAY...')
    ref_no = models.CharField(max_length=50, blank=True, help_text='So HD tra gop / ma GD de doi soat')
    provider_type = models.CharField(max_length=20, choices=PROVIDER_TYPE_CHOICES, default='vay_tieu_dung')
    principal = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Goc - khau tru no khach')
    conversion_fee = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phi chuyen doi')
    fee_bearer = models.CharField(max_length=10, choices=BEARER_CHOICES, default='khach')
    fee_pk = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    fee_khach = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    interest = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Lai tra gop')
    interest_bearer = models.CharField(max_length=10, choices=BEARER_CHOICES, default='khach')
    interest_pk = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Lai PK chiu (hoan khach)')
    interest_khach = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    pk_net = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='PK thuc nhan')
    pk_cost = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Chi phi PK = fee_pk + interest_pk')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='cho_giai_ngan')
    expected_date = models.DateField(null=True, blank=True, help_text='Ngay du kien ve ket (T+1 tru T6/7/CN)')
    actual_date = models.DateField(null=True, blank=True, help_text='Ngay thuc ve ket')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = LiveInstallments()
    all_objects = models.Manager()

    class Meta:
        verbose_name = 'Khoan tra gop'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.provider} - {self.principal}'


class ContractCredit(models.Model):
    """Quy doanh thu HD cho tung nguoi theo vai tro (snapshot bat bien luc duyet HD).
    KHONG chua % chia (them sau o man Luong). BS/KTV khong vao day (da co o TreatmentSession)."""
    ROLE_CHOICES = [
        ('SALE', 'Sale'), ('TELE', 'Tele'), ('CSKH', 'CSKH'),
        ('ADS', 'Marketing/Ads'), ('TRUC_PAGE', 'Truc page'), ('SEEDING', 'Seeding'),
        ('BS', 'Bac si'), ('KTV', 'KTV'),
    ]
    contract = models.ForeignKey('Contract', on_delete=models.CASCADE, related_name='credits')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='revenue_credits')
    role = models.CharField(max_length=15, choices=ROLE_CHOICES)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL)
    region = models.CharField(max_length=20, blank=True, help_text='Snapshot mien luc duyet HD')
    share_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text='Dien sau o man Luong')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['contract', 'user', 'role']
        verbose_name = 'Quy doanh thu HD'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.contract.contract_no} - {self.get_role_display()} - {self.user}'


class CashReconciliation(models.Model):
    """Doi soat ket tien mat cuoi ngay theo co so: so sach (tong TM ghi CRM) vs tien dem thuc."""
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='cash_recons')
    date = models.DateField(help_text='Ngay doi soat')
    so_sach = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Tong TM ghi trong CRM (snapshot luc chot)')
    tien_dem = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Tien mat thuc dem trong ket')
    lech = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='tien_dem - so_sach (am = thieu ket)')
    counted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='cash_recons')
    note = models.TextField(blank=True)
    counts = models.JSONField(default=dict, blank=True, help_text='{menh gia: so to}')
    is_closed = models.BooleanField(default=False, help_text='Da chot: phieu tien mat ngay do bi khoa (contracts/cashday.py)')
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['clinic', 'date']
        verbose_name = 'Doi soat ket TM'
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f'Ket {self.date} - lech {self.lech}'


class CashHandover(models.Model):
    """Ban giao ca: dem ket, in phieu. Chi ghi them, khong khoa ngay."""
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='cash_handovers')
    date = models.DateField()
    shift = models.CharField(max_length=60, blank=True)
    giver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='cash_given')
    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='cash_taken')
    expected = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    counted = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    counts = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Ban giao ca thu ngan'
        ordering = ['-id']


class CashEntry(models.Model):
    """Phieu thu tien mat ngoai don hang."""
    code = models.CharField(max_length=20, unique=True)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='cash_entries')
    date = models.DateField()
    amount = models.DecimalField(max_digits=15, decimal_places=0)
    kind = models.CharField(max_length=40, help_text="Ma trong danh muc 'cash_in'")
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='cash_entries')
    void_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Phieu thu khac'
        ordering = ['-id']


class BankTxn(models.Model):
    """Khoan chuyen khoan thay trong sao ke ma khong khop phieu thu nao (contracts/bank.py)."""
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='bank_txns')
    date = models.DateField()
    amount = models.DecimalField(max_digits=15, decimal_places=0)
    content = models.CharField(max_length=255, blank=True)
    ref = models.CharField(max_length=60, blank=True)
    payment = models.ForeignKey('Payment', null=True, blank=True, on_delete=models.SET_NULL, related_name='bank_txns')
    result = models.CharField(max_length=20, blank=True, help_text='Rong = chua xu ly. khop, coc, tra_lai, khac')
    result_note = models.CharField(max_length=255, blank=True)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    done_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Khoan ngan hang can xu ly'
        ordering = ['-date', '-id']


class Invoice(models.Model):
    """So hoa don da xuat o phan mem hoa don (MISA...). Chi ghi lai, khong phat hanh."""
    contract = models.ForeignKey('Contract', on_delete=models.PROTECT, related_name='invoices')
    number = models.CharField(max_length=40)
    date = models.DateField()
    amount = models.DecimalField(max_digits=15, decimal_places=0, help_text='Tong tien tren hoa don, gom thue')
    vat = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    buyer = models.CharField(max_length=200, blank=True)
    tax_code = models.CharField(max_length=20, blank=True)
    file = models.FileField(upload_to='invoices/%Y/%m/', blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    void_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Hoa don da xuat'
        ordering = ['-date', '-id']


# ===== DE XUAT CHI (cac buoc duyet: apps/duyet) + DUYET NHIEU TANG + SO QUY (cum "tien ra") =====

class ExpenseRequest(models.Model):
    """De xuat chi cua cac bo phan: tao -> duyet nhieu tang theo han muc -> chi -> ghi so quy chi."""
    PAYMENT_METHOD_CHOICES = [('cash', 'Tiền mặt'), ('transfer', 'Chuyển khoản'), ('installment', 'Trả góp')]
    STATUS_CHOICES = [
        ('cho_duyet', 'Chờ duyệt'),
        ('da_duyet', 'Đã duyệt - chờ chi'),
        ('da_chi', 'Đã chi'),
        ('tu_choi', 'Từ chối'),
    ]
    code = models.CharField(max_length=20, unique=True, help_text='Ma phieu de xuat chi, vd DXC-0001')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='expense_requests')
    category = models.CharField(max_length=20, default='khac', help_text="Ma trong danh muc 'expense' (Cai dat > Loai chi)")
    program = models.ForeignKey('marketing.Program', null=True, blank=True, on_delete=models.SET_NULL, related_name='expenses', help_text='Chuong trinh quang cao, chi dung cho loai chi cua Marketing')
    plan_month = models.DateField(null=True, blank=True, help_text='Ngay dau thang cua ke hoach Marketing ma khoan nay tinh vao (contracts/budget.py)')
    title = models.CharField(max_length=200, help_text='Noi dung chi')
    reason = models.TextField(blank=True, help_text='Ly do / dien giai chi tiet')
    amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    payment_method = models.CharField(max_length=15, choices=PAYMENT_METHOD_CHOICES, default='cash', help_text='De xuat chi bang TM / CK / Tra gop')
    co_hoa_don_vat = models.BooleanField(default=False, help_text='Co hoa don VAT dau vao (de doi soat MISA)')
    # Thong tin nguoi nhan tien (de chuyen khoan)
    payee_name = models.CharField(max_length=200, blank=True, help_text='Nha cung cap / nguoi nhan tien')
    payee_phone = models.CharField(max_length=20, blank=True, help_text='SDT nguoi nhan tien')
    payee_account = models.CharField(max_length=50, blank=True, help_text='So tai khoan nhan tien')
    payee_bank = models.CharField(max_length=120, blank=True, help_text='Ngan hang / chi nhanh')
    payee_qr = models.CharField(max_length=500, blank=True, help_text='URL anh ma QR nhan tien (tuy chon)')
    due_date = models.DateField(null=True, blank=True, help_text='Han can chi (tuy chon)')
    is_urgent = models.BooleanField(default=False, help_text='Chi gap / uu tien')
    supplier = models.ForeignKey('inventory.Supplier', null=True, blank=True, on_delete=models.SET_NULL, related_name='expenses', help_text='Tra tien nha cung cap: ghi chi xong thi tru cong no')
    stock_lines = models.JSONField(default=list, blank=True, help_text='De nghi mua hang: [{product, qty}] theo don vi tinh ton')
    # Mua tra gop (PK tra dan hang thang): so ky + ngay ky dau -> sinh lich ExpensePayout khi duyet xong
    so_ky = models.PositiveIntegerField(default=0, help_text='So ky tra gop (chi khi payment_method=installment)')
    ky_dau = models.DateField(null=True, blank=True, help_text='Ngay ky tra dau tien')
    chung_tu = models.JSONField(default=list, blank=True, help_text='Danh sach anh/URL chung tu dinh kem')
    chung_tu_note = models.CharField(max_length=255, blank=True, help_text='Mo ta chung tu neu chua upload anh')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='cho_duyet')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='expense_requests')
    # Tam ung luong: nguoi duoc ung (de tru vao Thuc lanh thang do). Trong = chinh nguoi de xuat
    advance_for = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='advances_received', help_text='Nguoi duoc tam ung (chi khi category=luong_ung)')
    # Chi (payout) khi da duyet xong
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='expenses_paid')
    paid_at = models.DateField(null=True, blank=True)
    paid_method = models.CharField(max_length=15, choices=PAYMENT_METHOD_CHOICES, blank=True, help_text='Thuc te chi TM/CK')
    paid_note = models.TextField(blank=True)
    # Tu choi
    reject_reason = models.TextField(blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='expenses_rejected')
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def get_category_display(self):
        from apps.cauhinh.services import catalog_name
        return catalog_name('expense', self.category)

    class Meta:
        verbose_name = 'De xuat chi'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.code} - {self.title} ({self.amount})'

    @property
    def current_step(self):
        """Buoc dang cho ky dau tien (status='cho'), hoac None neu xong/tu choi."""
        return self.approvals.filter(status='cho').order_by('step_order').first()

    @property
    def is_fully_approved(self):
        steps = list(self.approvals.all())
        return bool(steps) and all(s.status == 'duyet' for s in steps)

    @property
    def is_installment(self):
        return self.payment_method == 'installment'

    @property
    def paid_amount(self):
        """So tien da chi thuc te. Tra gop = tong cac ky da chi; chi 1 lan = amount khi da_chi."""
        if self.is_installment:
            return int(sum(p.amount for p in self.payouts.filter(status='da_chi')))
        return int(self.amount) if self.status == 'da_chi' else 0

    @property
    def remaining(self):
        """Con phai tra (dung cho tra gop)."""
        return int(self.amount) - self.paid_amount


class ExpensePayout(models.Model):
    """Mot ky chi cua de xuat mua TRA GOP (PK tra dan). Chi 1 lan -> khong dung bang nay."""
    STATUS_CHOICES = [('cho_chi', 'Chờ chi'), ('da_chi', 'Đã chi')]
    METHOD_CHOICES = [('cash', 'Tiền mặt'), ('transfer', 'Chuyển khoản')]
    request = models.ForeignKey('ExpenseRequest', on_delete=models.CASCADE, related_name='payouts')
    ky_no = models.PositiveIntegerField(default=1, help_text='Ky thu may')
    due_date = models.DateField(null=True, blank=True, help_text='Ngay den han ky nay')
    amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='transfer')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='cho_chi')
    paid_at = models.DateField(null=True, blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='expense_payouts_paid')
    note = models.TextField(blank=True)

    class Meta:
        unique_together = ['request', 'ky_no']
        verbose_name = 'Ky tra gop chi'
        ordering = ['ky_no']

    def __str__(self):
        return f'{self.request.code} - ky {self.ky_no}/{self.request.so_ky} ({self.amount})'


class ExpenseApproval(models.Model):
    """Mot buoc ky trong chuoi duyet cua mot de xuat chi. Ky TUAN TU theo step_order."""
    STATUS_CHOICES = [
        ('cho', 'Chờ'),
        ('duyet', 'Đã duyệt'),
        ('tu_choi', 'Từ chối'),
    ]
    request = models.ForeignKey('ExpenseRequest', on_delete=models.CASCADE, related_name='approvals')
    step_order = models.PositiveIntegerField(default=1)
    role = models.CharField(max_length=20, help_text='Role code nguoi phai ky buoc nay')
    label = models.CharField(max_length=80, help_text='Nhan hien thi, vd Truong bo phan / Ke toan / Chu DN')
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='expense_approvals')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='cho')
    acted_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        unique_together = ['request', 'step_order']
        verbose_name = 'Buoc duyet chi'
        ordering = ['step_order']

    def __str__(self):
        return f'{self.request.code} - B{self.step_order} {self.label} [{self.status}]'


class CashDeposit(models.Model):
    """Phieu nop quy ngan hang: tien mat tu ket -> tai khoan ngan hang (giam ton quy TM)."""
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='cash_deposits')
    date = models.DateField(help_text='Ngay nop quy')
    amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    bank_note = models.CharField(max_length=255, blank=True, help_text='TK/ngan hang/so GD nop')
    deposited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='cash_deposits')
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Phieu nop quy ngan hang'
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f'Nop quy {self.date} - {self.amount}'


class Deposit(models.Model):
    """Dat coc (giu cho) o cap KHACH - chua la doanh thu. Tat toan: tru vao HD / hoan / mat coc."""
    STATUS_CHOICES = [
        ('giu', 'Đang giữ'),
        ('da_dung', 'Đã trừ vào HĐ'),
        ('hoan', 'Đã hoàn'),
        ('mat', 'Mất cọc'),
    ]
    METHOD_CHOICES = [('cash', 'Tiền mặt'), ('transfer', 'Chuyển khoản'), ('combined', 'TM + CK')]
    code = models.CharField(max_length=20, unique=True, help_text='Ma phieu coc, vd DC-0001')
    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='deposits')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='deposits')
    amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Tong coc = TM + CK')
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cash', help_text='Khach nop coc bang TM/CK/ca hai')
    cash_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phan tien mat')
    transfer_amount = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Phan chuyen khoan')
    reason = models.CharField(max_length=255, blank=True, help_text='Giu cho dich vu/goi gi')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='giu')
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='deposits_received', help_text='Nguoi NHAP phieu tren he thong')
    received_at = models.DateField(null=True, blank=True, help_text='Ngay nhan coc')
    # Nguoi NHAN coc thuc te (khi KT nhap ho BS/KTV theo phieu giay) + so phieu giay
    nguoi_nhan = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='deposits_collected', help_text='Nguoi thuc su nhan coc (theo phieu giay)')
    so_phieu = models.CharField(max_length=50, blank=True, help_text='So phieu coc giay (chung tu)')
    # Xac nhan thu (maker-checker): nguoi ghi -> KT xac nhan/bao lech -> nguoi ghi sua -> cho xac nhan
    VERIFY_STATUS_CHOICES = [
        ('cho_xac_nhan', 'Chờ xác nhận'),
        ('da_xac_nhan', 'Đã xác nhận'),
        ('lech', 'Lệch - cần sửa'),
    ]
    verify_status = models.CharField(max_length=15, choices=VERIFY_STATUS_CHOICES, default='cho_xac_nhan')
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='deposits_verified')
    verified_at = models.DateTimeField(null=True, blank=True)
    verify_note = models.TextField(blank=True)
    # Tat toan
    applied_contract = models.ForeignKey('Contract', null=True, blank=True, on_delete=models.SET_NULL, related_name='applied_deposits', help_text='HD ma coc duoc tru vao (co the la DV/SP khach doi sang)')
    settled_at = models.DateField(null=True, blank=True)
    settled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='deposits_settled')
    settle_method = models.CharField(max_length=10, choices=METHOD_CHOICES, blank=True, help_text='Khi HOAN: hoan bang TM/CK')
    settle_note = models.TextField(blank=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Dat coc'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.code} - {self.customer} - {self.amount} [{self.status}]'
