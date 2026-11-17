from django.db import models


class Floor(models.Model):
    """Tang trong mot co so (gom phong). Chi nhanh -> Tang -> Phong."""
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.CASCADE, related_name='floors')
    name = models.CharField(max_length=50, help_text='VD: Tang 1, Tang 2, Tang tret')
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Tang'
        ordering = ['order', 'id']

    def __str__(self):
        return f'{self.clinic.name} — {self.name}'


class Room(models.Model):
    clinic = models.ForeignKey('accounts.Clinic', on_delete=models.CASCADE, related_name='rooms')
    floor = models.ForeignKey('Floor', null=True, blank=True, on_delete=models.SET_NULL, related_name='rooms')
    name = models.CharField(max_length=50)
    ROOM_TYPE_CHOICES = [('consultation', 'Tư vấn'), ('treatment', 'Điều trị'), ('dental', 'Nha khoa')]
    room_type = models.CharField(max_length=20, choices=ROOM_TYPE_CHOICES)
    capacity = models.IntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Phòng'

    def __str__(self):
        return f'{self.clinic.name} — {self.name}'


class Machine(models.Model):
    """May/thiet bi dieu tri = tai nguyen xep lich (moi may 1 hang cho). VD: HIFU, laser, RF.
    'est_minutes' de danh cho xep lich tai nguyen (Kanban lich hen - Phase B)."""
    room = models.ForeignKey('Room', on_delete=models.CASCADE, related_name='machines')
    name = models.CharField(max_length=80)
    est_minutes = models.PositiveIntegerField(default=0, help_text='Uoc tinh phut moi luot')
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'May'
        ordering = ['name']

    def __str__(self):
        return f'{self.room.name} — {self.name}'
