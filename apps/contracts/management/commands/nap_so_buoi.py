"""python manage.py nap_so_buoi
Nạp dòng đơn hàng và sổ buổi cho dữ liệu có từ trước, rồi đối chiếu từng gói. Chạy lại nhiều lần không ghi trùng."""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.contracts.ledger import attach_lines, open_ledger
from apps.contracts.models import Contract, TreatmentCourse


class Command(BaseCommand):
    help = 'Nap so buoi cho don cu va doi chieu'

    @transaction.atomic
    def handle(self, *args, **options):
        lines = sum(attach_lines(c) for c in Contract.objects.filter(is_deleted=False))
        courses = TreatmentCourse.objects.filter(is_deleted=False, contract__is_deleted=False).exclude(
            contract__approval_status='draft').select_related('contract', 'customer', 'service')
        opened = sum(open_ledger(c) for c in courses)
        ok = 0
        for c in courses:
            used, balance = c.so_buoi_da_dung, c.so_du
            note = ''
            if used > c.so_buoi:
                note = f'dung {used} buoi, mua {c.so_buoi}'
            elif c.contract.approval_status != 'rejected' and not c.entries.exclude(kind__in=('mua', 'dung', 'hoan_buoi')).exists() \
                    and balance != c.so_buoi - used:
                note = f'so ghi con {balance}, dem lai con {c.so_buoi - used}'
            if note:
                self.stdout.write(f'LECH {c.contract.contract_no} goi {c.id}: {note}')
            else:
                ok += 1
        self.stdout.write(f'Tach dong: {lines} don. Mo so: {opened} goi. Khop {ok}/{len(courses)} goi.')
