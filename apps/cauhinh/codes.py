"""Cấp mã chứng từ theo quy tắc trong Cài đặt. Hai người tạo cùng lúc vẫn ra hai mã khác nhau."""
from django.apps import apps as django_apps
from django.db import transaction
from django.utils import timezone

from .models import CodeCounter
from .registry import DATE_PARTS, RESETS
from .services import get_setting, is_overridden

# loại mã -> (model, ô chứa mã)
TARGETS = {
    'contract': ('contracts', 'Contract', 'contract_no'),
    'deposit': ('contracts', 'Deposit', 'code'),
    'refund': ('contracts', 'Refund', 'code'),
    'cash_in': ('contracts', 'CashEntry', 'code'),
    'expense': ('contracts', 'ExpenseRequest', 'code'),
    'mkt_task': ('marketing', 'ContentTask', 'code'),
    'mkt_request': ('marketing', 'MktRequest', 'code'),
    'mkt_seed': ('marketing', 'SeedPost', 'code'),
    'complaint': ('customers', 'Complaint', 'code'),
    'stock_entry': ('inventory', 'StockEntry', 'entry_no'),
    'stock_use': ('inventory', 'StockEntry', 'entry_no'),
    'stock_move': ('inventory', 'StockEntry', 'entry_no'),
    'stock_scrap': ('inventory', 'StockEntry', 'entry_no'),
    'stock_return': ('inventory', 'StockEntry', 'entry_no'),
    'stock_count': ('inventory', 'StockCount', 'code'),
}


def _stem(rule, day):
    date = day.strftime(DATE_PARTS[rule['date']]) if rule['date'] else ''
    return '-'.join(x for x in (rule['prefix'], date) if x) + '-'


def _last_existing(model, field, stem):
    """Số lớn nhất đã có của đúng kiểu mã này (để nối tiếp dữ liệu cũ)."""
    tails = (c[len(stem):] for c in model.objects.filter(**{f'{field}__startswith': stem}).values_list(field, flat=True))
    return max((int(t) for t in tails if t.isascii() and t.isdigit()), default=0)


def _plan(kind, clinic_id, day):
    app, name, field = TARGETS[kind]
    key = f'code.{kind}'
    rule = get_setting(key, clinic_id)
    scope = str(clinic_id) if clinic_id is not None and is_overridden(key, clinic_id) else 'all'
    period = day.strftime(RESETS[rule['reset']]) if rule['reset'] != 'none' else ''
    return django_apps.get_model(app, name), field, rule, scope, period, _stem(rule, day)


def _free(model, field, rule, stem, n):
    while True:
        code = f"{stem}{n:0{rule['digits']}d}"
        if not model.objects.filter(**{field: code}).exists():
            return code, n
        n += 1


def next_code(kind, clinic_id=None, day=None):
    model, field, rule, scope, period, stem = _plan(kind, clinic_id, day or timezone.localdate())
    with transaction.atomic():
        counter, _ = CodeCounter.objects.select_for_update().get_or_create(kind=kind, scope=scope, period=period)
        code, n = _free(model, field, rule, stem, max(counter.last, _last_existing(model, field, stem)) + 1)
        counter.last = n
        counter.save(update_fields=['last'])
    return code


def preview_code(kind, clinic_id=None):
    """Mã sẽ cấp tiếp theo, không tăng bộ đếm."""
    model, field, rule, scope, period, stem = _plan(kind, clinic_id, timezone.localdate())
    last = CodeCounter.objects.filter(kind=kind, scope=scope, period=period).values_list('last', flat=True).first() or 0
    return _free(model, field, rule, stem, max(last, _last_existing(model, field, stem)) + 1)[0]
