# Generated for cancel_note (ly do chi tiet khi huy / khong den)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('appointments', '0008_appointment_cancel_reason'),
    ]

    operations = [
        migrations.AddField(
            model_name='appointment',
            name='cancel_note',
            field=models.CharField(blank=True, default='', help_text='Ly do chi tiet (free text) khi huy / khong den — luu vao ho so', max_length=500),
        ),
    ]
