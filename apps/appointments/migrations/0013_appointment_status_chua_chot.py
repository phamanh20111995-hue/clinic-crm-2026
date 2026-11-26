# Them trang thai 'chua_chot' (khach da tu van nhung chua mua) + mo rong help_text cancel_note
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('appointments', '0012_appointment_services_alter_appointment_service'),
    ]

    operations = [
        migrations.AlterField(
            model_name='appointment',
            name='status',
            field=models.CharField(
                max_length=20,
                default='pending',
                choices=[
                    ('pending', 'Chờ đến'),
                    ('confirmed', 'Xác nhận đến'),
                    ('waiting_consult', 'Chờ tư vấn'),
                    ('waiting_treat', 'Chờ điều trị'),
                    ('consulting', 'Đang tư vấn'),
                    ('in_progress', 'Đang điều trị'),
                    ('done', 'Hoàn thành'),
                    ('cancelled', 'Hủy'),
                    ('chua_chot', 'Chưa chốt'),
                ],
            ),
        ),
        migrations.AlterField(
            model_name='appointment',
            name='cancel_note',
            field=models.CharField(
                max_length=500, blank=True, default='',
                help_text='Ly do chi tiet (free text) khi ket thuc luot: huy / khong den / chua chot — luu vao ho so',
            ),
        ),
    ]
