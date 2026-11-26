# Tuy chon UI luu theo tai khoan (cot bang le tan, tu dong lam moi...)
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0007_brand_organization_clinic_code_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='ui_prefs',
            field=models.JSONField(
                default=dict, blank=True,
                help_text='Tuy chon UI theo tai khoan (vd: letan_board = {cols, refresh_sec})',
            ),
        ),
    ]
