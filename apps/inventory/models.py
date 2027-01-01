from django.db import models
from django.conf import settings


class Supplier(models.Model):
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20, blank=True)
    tax_code = models.CharField(max_length=20, blank=True, default='')
    email = models.CharField(max_length=120, blank=True, default='')
    address = models.CharField(max_length=255, blank=True, default='')
    bank = models.CharField(max_length=160, blank=True, default='', help_text='Tai khoan nhan tien')
    note = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Nhà cung cấp'
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    """stock là tổng mọi cơ sở, luôn bằng tổng các lô (StockLot). Chỉ stock.py được đổi stock, cost_price và lô."""
    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=50, blank=True)
    barcode = models.CharField(max_length=50, blank=True, default='')
    unit = models.CharField(max_length=20, default='Cái', help_text='Don vi tinh ton')
    pack_unit = models.CharField(max_length=20, blank=True, default='', help_text='Don vi lon khi nhap, vi du hop')
    pack_size = models.PositiveIntegerField(default=1, help_text='1 don vi lon = may don vi tinh ton')
    category = models.CharField(max_length=40, default='my_pham', help_text="Ma danh muc 'stock_group'")
    cost_price = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Giá vốn bình quân gia quyền')
    sell_price = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='0 = chi dung noi bo')
    stock = models.IntegerField(default=0, help_text='Tồn mọi cơ sở')
    min_stock = models.IntegerField(default=0, help_text='Định mức cảnh báo chung')
    min_by = models.JSONField(default=dict, blank=True, help_text='Muc toi thieu rieng tung co so {ma co so: so}')
    track_lot = models.BooleanField(default=False, help_text='Theo doi so lo, han dung')
    is_prescription = models.BooleanField(default=False, help_text='Thuốc kê đơn')
    tax_group = models.CharField(max_length=40, blank=True, default='', help_text="Mã danh mục 'tax_group'. Trống = Bán hàng")
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Sản phẩm'
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def min_at(self, clinic_id):
        return int((self.min_by or {}).get(str(clinic_id), self.min_stock))


class StockLot(models.Model):
    """Tồn của một lô tại một cơ sở. Hàng không theo dõi lô thì chỉ có một dòng mã trống."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='lots')
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.PROTECT, related_name='stock_lots')
    code = models.CharField(max_length=40, blank=True, default='')
    expiry = models.DateField(null=True, blank=True)
    qty = models.PositiveIntegerField(default=0)
    told = models.PositiveSmallIntegerField(default=0, help_text='Da bao het han: 1 sap het, 2 gap, 3 qua han')

    class Meta:
        verbose_name = 'Lô hàng'
        ordering = ['expiry', 'id']
        constraints = [models.UniqueConstraint(fields=['product', 'clinic', 'code', 'expiry'], name='lo_moi_co_so')]

    def __str__(self):
        return f'{self.product} {self.code}'


class StockEntry(models.Model):
    """Một phiếu kho. Trước đây chỉ có phiếu nhập nên giữ tên bảng."""
    KINDS = [('nhap', 'Nhập hàng'), ('dau', 'Tồn đầu kỳ'), ('xuat', 'Xuất dùng'), ('chuyen', 'Chuyển kho'), ('huy', 'Huỷ hàng'), ('tra', 'Trả nhà cung cấp')]
    STATUS = [('done', 'Xong'), ('pending', 'Chờ duyệt'), ('moving', 'Đang đi đường'), ('rejected', 'Không duyệt'), ('withdrawn', 'Đã rút'), ('undone', 'Đã hoàn tác')]
    PAYMENT_STATUS_CHOICES = [
        ('paid', 'Đã trả'),
        ('debt', 'Còn nợ'),
        ('partial', 'Trả một phần'),
    ]
    kind = models.CharField(max_length=10, choices=KINDS, default='nhap')
    status = models.CharField(max_length=10, choices=STATUS, default='done')
    entry_no = models.CharField(max_length=30, unique=True)
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='stock_entries')
    to_clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='stock_arrivals')
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name='entries')
    request = models.ForeignKey('contracts.ExpenseRequest', null=True, blank=True, on_delete=models.SET_NULL, related_name='stock_entries', help_text='De nghi mua')
    date = models.DateField(null=True, blank=True)
    attachment = models.FileField(upload_to='stock_entries/%Y/%m/', blank=True)
    payment_status = models.CharField(max_length=10, choices=PAYMENT_STATUS_CHOICES, default='debt')
    total_cost = models.DecimalField(max_digits=15, decimal_places=0, default=0, help_text='Nhap: tien phai tra. Loai khac: gia von')
    reason = models.CharField(max_length=40, blank=True, default='', help_text="Ma danh muc 'stock_use', 'stock_scrap'")
    note = models.TextField(blank=True)
    steps = models.JSONField(default=list, blank=True)
    close_note = models.CharField(max_length=255, blank=True, default='', help_text='Ly do khong duyet, hoan tac, nhan thieu')
    edits = models.PositiveSmallIntegerField(default=0)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    received_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='stock_entries')
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Phiếu kho'
        ordering = ['-created_at']

    def __str__(self):
        return self.entry_no

    @property
    def user(self):                      # luồng duyệt gọi người lập phiếu là user
        return self.created_by


class StockEntryLine(models.Model):
    entry = models.ForeignKey(StockEntry, on_delete=models.CASCADE, related_name='lines')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='entry_lines')
    qty = models.IntegerField(default=0)
    cost_price = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text='0 nếu NCC tặng')
    is_gift = models.BooleanField(default=False, help_text='Hàng NCC tặng (giá vốn 0)')
    lot_code = models.CharField(max_length=40, blank=True, default='')
    expiry = models.DateField(null=True, blank=True)
    got = models.IntegerField(null=True, blank=True, help_text='Chuyen kho: so nhan thuc te')

    class Meta:
        verbose_name = 'Dòng phiếu kho'

    def __str__(self):
        return f'{self.product} x{self.qty}'


class StockFile(models.Model):
    entry = models.ForeignKey(StockEntry, on_delete=models.CASCADE, related_name='files')
    file = models.FileField(upload_to='stock_entries/%Y/%m/')
    name = models.CharField(max_length=200)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)


class StockMovement(models.Model):
    """Sổ kho, chỉ thêm."""
    REASON_CHOICES = [
        ('nhap', 'Nhập hàng'),
        ('ton_dau', 'Tồn đầu kỳ'),
        ('ban', 'Bán'),
        ('tang', 'Tặng KH'),
        ('dich_vu', 'Dùng cho dịch vụ'),
        ('xuat_dung', 'Xuất dùng'),
        ('chuyen_di', 'Chuyển đi'),
        ('chuyen_den', 'Chuyển đến'),
        ('huy', 'Hủy'),
        ('tra_ncc', 'Trả nhà cung cấp'),
        ('kiem_ke', 'Điều chỉnh kiểm kho'),
        ('khach_tra', 'Khách trả'),
        ('hoan_tac', 'Hoàn tác'),
        ('sua', 'Sửa phiếu'),
    ]
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='movements')
    clinic = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='stock_movements')
    lot_code = models.CharField(max_length=40, blank=True, default='')
    expiry = models.DateField(null=True, blank=True)
    change = models.IntegerField(default=0, help_text='+ nhập / - xuất')
    after = models.IntegerField(null=True, blank=True, help_text='Ton cua co so sau lan nay. Trong: dong cu')
    reason = models.CharField(max_length=10, choices=REASON_CHOICES)
    ref_type = models.CharField(max_length=20, blank=True, help_text='contract / stock_entry / appointment / stock_count')
    ref_id = models.IntegerField(null=True, blank=True)
    cost_at_time = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='stock_movements')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Biến động kho'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['ref_type', 'ref_id'], name='so_kho_chung_tu')]

    def __str__(self):
        return f'{self.product} {self.change:+d}'


class StockCount(models.Model):
    """Phiếu kiểm kho."""
    STATUS = [('counting', 'Đang đếm'), ('pending', 'Chờ duyệt'), ('done', 'Đã duyệt'), ('recount', 'Đếm lại'), ('withdrawn', 'Đã huỷ')]
    code = models.CharField(max_length=30, unique=True)
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.PROTECT, related_name='+')
    category = models.CharField(max_length=40, blank=True, default='', help_text='Trong = moi nhom')
    status = models.CharField(max_length=10, choices=STATUS, default='counting')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    steps = models.JSONField(default=list, blank=True)
    close_note = models.CharField(max_length=255, blank=True, default='')
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    done_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Phiếu kiểm kho'
        ordering = ['-id']

    def __str__(self):
        return self.code


class StockCountLine(models.Model):
    """system: số phần mềm đúng lúc gõ số đếm, nên trong lúc đếm vẫn bán, vẫn dùng được."""
    count = models.ForeignKey(StockCount, on_delete=models.CASCADE, related_name='lines')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='+')
    lot_code = models.CharField(max_length=40, blank=True, default='')
    expiry = models.DateField(null=True, blank=True)
    system = models.IntegerField(null=True, blank=True)
    counted = models.IntegerField(null=True, blank=True)
    reason = models.CharField(max_length=200, blank=True, default='')

    class Meta:
        ordering = ['product__name', 'expiry', 'id']


class ServiceMaterial(models.Model):
    """Định mức: một buổi làm dịch vụ này dùng bao nhiêu."""
    service = models.ForeignKey('services.Service', on_delete=models.CASCADE, related_name='materials')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='used_in')
    qty = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['service', 'product'], name='dinh_muc_mot_dong')]


class VisitMaterial(models.Model):
    """Vật tư thực dùng của một buổi. taken < qty: kho thiếu lúc khách về, chờ trừ bù."""
    appointment = models.ForeignKey('appointments.Appointment', on_delete=models.CASCADE, related_name='materials')
    service = models.ForeignKey('services.Service', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='+')
    plan = models.PositiveIntegerField(default=0, help_text='Dinh muc luc do')
    qty = models.PositiveIntegerField(default=0)
    taken = models.PositiveIntegerField(default=0)
    day = models.DateField(null=True, blank=True, help_text='Ngay tru kho, trong la chua lam xong')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['appointment', 'service', 'product'], name='vat_tu_mot_dong')]


class SupplierPayment(models.Model):
    METHOD_CHOICES = [
        ('cash', 'Tiền mặt'),
        ('transfer', 'Chuyển khoản'),
    ]
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name='payments')
    entry = models.ForeignKey(StockEntry, null=True, blank=True, on_delete=models.SET_NULL, related_name='payments')
    amount = models.DecimalField(max_digits=15, decimal_places=0, default=0)
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='transfer')
    date = models.DateField(null=True, blank=True)
    note = models.TextField(blank=True)
    expense = models.ForeignKey('contracts.ExpenseRequest', null=True, blank=True, on_delete=models.SET_NULL, related_name='supplier_payments')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='supplier_payments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Trả nhà cung cấp'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.supplier} - {self.amount}'
