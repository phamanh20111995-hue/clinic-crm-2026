from django.core.management.base import BaseCommand

from apps.integrations.sync import run_due


class Command(BaseCommand):
    help = 'Lấy số từ các nơi đã nối nếu tới giờ, báo Lead khi khách nhắn chờ quá lâu. Đặt lịch chạy mỗi 15 phút trên máy chủ.'

    def handle(self, *args, **options):
        from apps.attendance.holidays import tell_soon
        from apps.customers.calling import run_due as run_calls
        from apps.inbox.core import warn_late
        from apps.marketing.flow import remind
        run_calls(force=True)
        warn_late()
        remind()
        tell_soon()
        from apps.customers.photo_drive import run as copy_photos
        ok, text = copy_photos()
        if text:
            self.stdout.write(f'Anh khach: {text}')
        from apps.marketing import drive
        if drive.due(drive.linked()):
            self.stdout.write(f'Kho tu lieu: {drive.run()[1]}')
        for ok, text in run_due():
            self.stdout.write(f'{"Xong" if ok else "Hong"}: {text}')
