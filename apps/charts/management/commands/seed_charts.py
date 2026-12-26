from django.core.management.base import BaseCommand
from django.db import transaction

from apps.charts.models import (
    DEFAULT_BILLING, ChartCondition, ChartMapSetting, ChartNotePreset, ChartQuickTemplate,
)

CONDITIONS = {
    'da': [
        ('mun_viem', 'Mụn viêm', '#ef4444', 'dots'),
        ('mun_an', 'Mụn ẩn', '#f97316', 'dots'),
        ('tham_seo', 'Thâm và sẹo mụn', '#a855f7', 'solid'),
        ('nam_tan', 'Nám và tàn nhang', '#f59e0b', 'solid'),
        ('nep_nhan', 'Nếp nhăn', '#3b82f6', 'waves'),
        ('chay_xe', 'Da chảy xệ', '#64748b', 'arrow'),
        ('lo_chan_long', 'Lỗ chân lông to', '#14b8a6', 'dots'),
        ('du_mo', 'Dư mỡ', '#ec4899', 'solid'),
        ('ran_da', 'Rạn da', '#22c55e', 'hatch'),
    ],
    'rang': [
        ('sau_rang', 'Sâu răng', '#dc2626', 'solid'),
        ('da_tram', 'Đã trám', '#2563eb', 'solid'),
        ('mon_co', 'Mòn cổ răng', '#d97706', 'solid'),
        ('mat_rang', 'Mất răng', '#111827', 'solid'),
        ('boc_su', 'Bọc sứ', '#0891b2', 'solid'),
        ('cau_rang', 'Cầu răng', '#7c3aed', 'solid'),
        ('implant', 'Implant', '#059669', 'solid'),
        ('chua_tuy', 'Chữa tủy', '#be123c', 'solid'),
        ('nut_rang', 'Nứt răng', '#ea580c', 'solid'),
        ('mac_cai', 'Mắc cài', '#4f46e5', 'solid'),
        ('moc_lech', 'Răng mọc lệch', '#db2777', 'solid'),
        ('cao_rang', 'Cao răng', '#65a30d', 'solid'),
        ('viem_nuou', 'Viêm nướu', '#e11d48', 'solid'),
    ],
}
TEMPLATES = [('mun_viem', 'hien_tai'), ('nam_tan', 'ke_hoach'), ('tham_seo', 'hien_tai')]
NOTES = ['Da nhạy cảm', 'Đã chụp ảnh', 'Khách yêu cầu theo dõi', 'Đã tư vấn', 'Khách cân nhắc', 'Chờ báo giá',
         'Hẹn tái khám']


def _ensure(model, order, **lookup):
    """Như get_or_create, nhưng không lỗi khi người dùng đã tự thêm nhiều mục giống nhau."""
    if model.objects.filter(**lookup).exists():
        return 0
    model.objects.create(order=order, **lookup)
    return 1


class Command(BaseCommand):
    help = 'Nạp danh mục mặc định cho sơ đồ điều trị (chạy lại nhiều lần an toàn)'

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for key, billing in DEFAULT_BILLING.items():
            created += ChartMapSetting.objects.get_or_create(map=key, defaults={'billing': billing})[1]
        for group, rows in CONDITIONS.items():
            for order, (code, name, color, pattern) in enumerate(rows, 1):
                _, is_new = ChartCondition.objects.get_or_create(
                    group=group, code=code,
                    defaults={'name': name, 'color': color, 'pattern': pattern, 'order': order},
                )
                created += is_new
        for order, (code, state) in enumerate(TEMPLATES, 1):
            condition = ChartCondition.objects.get(group='da', code=code)
            created += _ensure(ChartQuickTemplate, order, group='da', condition=condition, state=state)
        for order, text in enumerate(NOTES, 1):
            created += _ensure(ChartNotePreset, order, text=text)
        self.stdout.write(self.style.SUCCESS(f'Đã thêm {created} mục danh mục sơ đồ.'))
