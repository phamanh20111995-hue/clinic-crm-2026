from django.core.management.base import BaseCommand

from apps.integrations.sync import run_due


class Command(BaseCommand):
    help = 'Lấy số từ các nơi đã nối nếu tới giờ. Đặt lịch chạy mỗi 15 phút trên máy chủ.'

    def handle(self, *args, **options):
        for ok, text in run_due():
            self.stdout.write(f'{"Xong" if ok else "Hong"}: {text}')
