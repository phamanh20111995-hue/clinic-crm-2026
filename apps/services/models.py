from django.db import models
class ServiceCategory(models.Model):
    name = models.CharField(max_length=100)
    clinic_type = models.CharField(max_length=20, choices=[('daLieu','Da liễu'),('nhaKhoa','Nha khoa')])
    class Meta: verbose_name='Danh mục DV'
    def __str__(self): return self.name
class Service(models.Model):
    category = models.ForeignKey(ServiceCategory, on_delete=models.CASCADE, related_name='services')
    name = models.CharField(max_length=200)
    unit_price = models.DecimalField(max_digits=15, decimal_places=0)
    sessions = models.IntegerField(default=1)
    tua_rate = models.DecimalField(max_digits=10, decimal_places=0, default=0,
                                   help_text='Tien tua tra BS/KTV moi buoi thuc hien dich vu nay (P3)')
    minutes = models.PositiveSmallIntegerField(default=0, help_text='So phut mot buoi, dung de tinh gio ket thuc. 0 = theo loai luot')
    machines = models.ManyToManyField('clinics.Machine', blank=True, related_name='services', help_text='May dung khi lam dich vu nay')
    params = models.JSONField(default=list, blank=True, help_text='Cac o thong so ghi moi buoi: nang luong, dau ban, so luot...')
    aftercare = models.TextField(blank=True, default='', help_text='Huong dan cham soc tai nha, in cho khach cam ve')
    tax_group = models.CharField(max_length=40, blank=True, default='', help_text="Ma danh muc 'tax_group'. Trong = theo cai dat 'tax.default'")
    photo_set = models.CharField(max_length=40, blank=True, default='', help_text="Ma bo goc chup (danh muc 'photo_set'). Trong = bo mac dinh, '-' = khong can chup")
    valid_months = models.PositiveSmallIntegerField(default=0, help_text='Goi mua xong dung trong may thang. 0 = khong het han')
    is_active = models.BooleanField(default=True)
    class Meta: verbose_name='Dịch vụ'
    def __str__(self): return self.name
