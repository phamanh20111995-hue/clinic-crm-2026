from django.db import models
from django.conf import settings
from django.utils import timezone


class Appointment(models.Model):
    STATUS_CHOICES = [
        ('pending',         'Chờ đến'),
        ('confirmed',       'Xác nhận đến'),
        ('waiting_consult', 'Chờ tư vấn'),
        ('waiting_treat',   'Chờ điều trị'),
        ('consulting',      'Đang tư vấn'),
        ('in_progress',     'Đang điều trị'),
        ('done',            'Hoàn thành'),
        ('cancelled',       'Hủy'),
        ('chua_chot',       'Chưa chốt'),   # khach da tu van nhung chua mua — terminal, ly do luu cancel_note
    ]

    customer     = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='appointments')
    scheduled_at = models.DateTimeField()
    service      = models.ForeignKey('services.Service', on_delete=models.SET_NULL, null=True, blank=True,
                                     help_text='Dich vu chinh (= cai dau trong services) — giu de khong vo code cu')
    services     = models.ManyToManyField('services.Service', blank=True, related_name='appointments_multi',
                                          help_text='Nhieu dich vu/luot (walk-in); service FK = cai dau')
    booked_by    = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     related_name='booked_appointments')

    status       = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    visit_type   = models.CharField(max_length=20, default='tu_van', help_text="Ma trong danh muc 'visit_type' (Cai dat > Loai luot hen)")

    room         = models.ForeignKey('clinics.Room', null=True, blank=True, on_delete=models.SET_NULL, help_text='Phong tu van (chang tu van)')
    treatment_room = models.ForeignKey('clinics.Room', null=True, blank=True, on_delete=models.SET_NULL, related_name='treatment_appointments', help_text='Phong dieu tri (chang dieu tri)')
    machines     = models.ManyToManyField('clinics.Machine', blank=True, related_name='appointments', help_text='May dung trong buoi (nhieu, khong bat buoc)')
    clinic       = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.SET_NULL, related_name='appointments', help_text='Co so dong dau luc tao lich')
    doctor       = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name='doctor_appointments')
    bs_dieu_tri     = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name='bsdt_appointments')
    ktv          = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name='ktv_appointments')
    sale         = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name='sale_appointments',
                                     limit_choices_to={'role': 'SALE'})

    notes        = models.TextField(blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    is_walkin    = models.BooleanField(default=False)
    tua_confirmed          = models.BooleanField(default=False)
    tua_confirmed_via_zalo = models.BooleanField(default=False)
    treatment_course_ids = models.JSONField(default=list, blank=True, help_text='Cac goi lieu trinh lam trong buoi nay')
    status_changed_at = models.DateTimeField(null=True, blank=True, help_text='Thoi diem chuyen sang trang thai hien tai (cho dong ho cho)')
    CANCEL_REASON_CHOICES = [('huy', 'Huỷ lịch hẹn'), ('khong_den', 'Không đến')]
    cancel_reason = models.CharField(max_length=20, blank=True, default='', choices=CANCEL_REASON_CHOICES, help_text='Ly do khi trang thai cancelled: huy / khong_den')
    cancel_note = models.CharField(max_length=500, blank=True, default='', help_text='Ly do chi tiet (free text) khi ket thuc luot: huy / khong den / chua chot — luu vao ho so')
    minutes = models.PositiveSmallIntegerField(null=True, blank=True, help_text='So phut du kien. Trong thi tinh theo dich vu, loai luot')
    arrived_at = models.DateTimeField(null=True, blank=True, help_text='Khach den luc')
    started_at = models.DateTimeField(null=True, blank=True, help_text='Bat dau tu van hoac dieu tri luc')
    no_session_reason = models.CharField(max_length=300, blank=True, default='', help_text='Vi sao buoi dieu tri nay khong tru buoi')
    reaction = models.CharField(max_length=500, blank=True, default='', help_text='Phan ung cua khach sau khi lam')
    next_plan = models.CharField(max_length=10, blank=True, default='', choices=[('goi', 'Khách chưa chốt ngày'), ('khong', 'Không cần hẹn')], help_text='Khi khach ve ma chua dat lich buoi sau')
    end_reason = models.ForeignKey('cauhinh.CatalogItem', null=True, blank=True, on_delete=models.SET_NULL, related_name='+', help_text='Ly do chon tu danh muc (Cai dat > Ly do ket thuc luot)')

    def save(self, *args, **kwargs):
        # Dong ho cho: moi lan doi trang thai thi dong dau lai thoi diem (reset dong ho)
        track = False
        if self.pk:
            old_status = type(self).objects.filter(pk=self.pk).values_list('status', flat=True).first()
            if old_status is not None and old_status != self.status:
                track = True
        elif self.status_changed_at is None:
            track = True
        if track:
            now = self.status_changed_at = timezone.now()
            if self.status == 'pending':
                self.arrived_at = self.started_at = None
            elif self.status not in ('cancelled', 'chua_chot'):
                self.arrived_at = self.arrived_at or now
                if self.status in ('consulting', 'in_progress'):
                    self.started_at = now
            uf = kwargs.get('update_fields')
            if uf is not None:
                kwargs['update_fields'] = set(uf) | {'status_changed_at', 'arrived_at', 'started_at'}
        super().save(*args, **kwargs)

    def get_visit_type_display(self):
        from apps.cauhinh.services import catalog_name
        return catalog_name('visit_type', self.visit_type)

    @property
    def code(self):
        return f'LH-{self.pk}'

    @property
    def duration(self):
        """Số phút dự kiến."""
        from .booking import minutes_for
        return self.minutes or minutes_for(self.services.all() if self.pk else (), self.visit_type)

    @property
    def is_treatment(self):
        """Lượt đi vào hàng chờ điều trị và được trừ buổi."""
        from apps.cauhinh.services import catalog_data
        return catalog_data('visit_type', self.visit_type).get('treat', self.visit_type == 'dieu_tri')

    class Meta:
        verbose_name = 'Lịch hẹn'
        ordering = ['-scheduled_at']


class VisitService(models.Model):
    """Một dịch vụ làm trong buổi: ai làm, đã làm chưa, thông số máy. Trừ gói nào thì xem treatment_course_ids của lịch."""
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='lines')
    service = models.ForeignKey('services.Service', on_delete=models.PROTECT, related_name='visit_lines')
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='visit_lines')
    done = models.BooleanField(default=False)
    params = models.JSONField(default=dict, blank=True, help_text='{ten o: gia tri}')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Dịch vụ trong buổi'
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['appointment', 'service'], name='visitservice_uniq')]


class DayNote(models.Model):
    """Ghi chu ngay (ban gon) — THONG BAO / QUY DINH trong NGAY theo CO SO.
    Phan 'ai nghi / may-giuong' KHONG luu o day: lay tu LeaveRequest + Phong realtime
    (read-only). Qub-X: noi dung GIU sang hom sau toi khi sua. clinic NULL = chung toan he."""
    clinic   = models.ForeignKey('accounts.Clinic', null=True, blank=True, on_delete=models.CASCADE,
                                 related_name='day_notes', help_text='Co so; NULL = chung toan he')
    date     = models.DateField(db_index=True)
    thong_bao = models.CharField(max_length=2000, blank=True, default='', help_text='Thong bao / quy dinh trong ngay (free text)')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name='day_notes_updated')
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Ghi chú ngày'
        unique_together = [('clinic', 'date')]
        ordering = ['-date']

    def __str__(self):
        return f'DayNote clinic={self.clinic_id} {self.date}'
