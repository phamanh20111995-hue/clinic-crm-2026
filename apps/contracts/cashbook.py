"""Sổ quỹ tiền mặt: MỘT danh sách dòng tiền vào, ra. Màn Sổ quỹ, số đầu kỳ và đối soát két đều cộng từ đây."""
from .models import CashDeposit, CashReconciliation, Deposit, ExpensePayout, ExpenseRequest, Payment, Refund

SIGN = {'thu': 1, 'coc': 1, 'chi': -1, 'hoan': -1, 'hoan_don': -1, 'nop': -1}
ORDER = {k: i for i, k in enumerate(SIGN)}


def deposit_cash(d):
    """Phần tiền mặt của phiếu cọc. Phiếu cũ chưa tách cột thì cả phiếu theo hình thức."""
    if int(d.cash_amount) or int(d.transfer_amount):
        return int(d.cash_amount)
    return int(d.amount) if d.method == 'cash' else 0


def _name(u):
    return u.display_name if u else ''


def _range(qs, field, clinic_field, clinic_id, start, end):
    qs = qs.filter(**{f'{field}__isnull': False})
    if start:
        qs = qs.filter(**{f'{field}__gte': start})
    if end:
        qs = qs.filter(**{f'{field}__lte': end})
    return qs.filter(**{clinic_field: clinic_id}) if clinic_id else qs


def rows(clinic_id=None, start=None, end=None):
    """Các dòng tiền mặt trong [start, end], mỗi dòng: kind, date, amount, label, ref, by_name."""
    out = []

    def add(kind, day, amount, label, ref, by):
        if amount:
            out.append({'kind': kind, 'date': day, 'amount': int(amount), 'label': label, 'ref': ref, 'by_name': _name(by)})

    for p in _range(Payment.objects.filter(cash_amount__gt=0), 'received_at', 'contract__clinic_id', clinic_id, start, end).select_related('contract', 'received_by'):
        add('thu', p.received_at, p.cash_amount, f'Thu đơn {p.contract.contract_no}', p.contract.contract_no, p.received_by)
    for d in _range(Deposit.objects.filter(is_deleted=False), 'received_at', 'clinic_id', clinic_id, start, end).select_related('customer', 'received_by'):
        add('coc', d.received_at, deposit_cash(d), f'Nhận cọc, {d.customer.full_name}', d.code, d.received_by)
    for d in _range(Deposit.objects.filter(is_deleted=False, status='hoan'), 'settled_at', 'clinic_id', clinic_id, start, end).select_related('customer', 'settled_by'):
        cash = {'cash': int(d.amount), 'combined': deposit_cash(d)}.get(d.settle_method, 0)
        add('hoan', d.settled_at, cash, f'Hoàn cọc, {d.customer.full_name}', d.code, d.settled_by)
    for r in _range(Refund.objects.filter(status='paid', method='cash', contract__isnull=False), 'paid_at', 'clinic_id', clinic_id, start, end).select_related('customer', 'paid_by'):
        add('hoan_don', r.paid_at, r.amount, f'Hoàn tiền, {r.customer.full_name}', r.code, r.paid_by)
    exps = ExpenseRequest.objects.filter(status='da_chi', paid_method='cash', is_deleted=False).exclude(payment_method='installment')
    for e in _range(exps, 'paid_at', 'clinic_id', clinic_id, start, end).select_related('paid_by'):
        add('chi', e.paid_at, e.amount, f'{e.get_category_display()}: {e.title}', e.code, e.paid_by)
    pos = ExpensePayout.objects.filter(status='da_chi', method='cash', request__is_deleted=False)
    for x in _range(pos, 'paid_at', 'request__clinic_id', clinic_id, start, end).select_related('request', 'paid_by'):
        add('chi', x.paid_at, x.amount, f'Trả góp kỳ {x.ky_no}/{x.request.so_ky}: {x.request.title}', x.request.code, x.paid_by)
    for n in _range(CashDeposit.objects.all(), 'date', 'clinic_id', clinic_id, start, end).select_related('deposited_by'):
        add('nop', n.date, n.amount, 'Nộp quỹ ngân hàng' + (f', {n.bank_note}' if n.bank_note else ''), '', n.deposited_by)
    out.sort(key=lambda r: (r['date'], ORDER[r['kind']]), reverse=True)
    return out


def total(items):
    return sum(SIGN[r['kind']] * r['amount'] for r in items)


def opening(start, clinic_id=None):
    """(số dư ngay trước ngày start, lần đếm két gần nhất làm mốc)."""
    if not start:
        return 0, None
    from datetime import timedelta
    before = start - timedelta(days=1)
    anchor = CashReconciliation.objects.filter(date__lt=start, clinic_id=clinic_id).order_by('-date').first()
    if anchor and anchor.date == before:
        return int(anchor.tien_dem), anchor
    if anchor:
        return int(anchor.tien_dem) + total(rows(clinic_id, anchor.date + timedelta(days=1), before)), anchor
    return total(rows(clinic_id, None, before)), None


def balance(day, clinic_id=None):
    """Tiền mặt phải có trong két cuối ngày: đầu ngày + vào − ra."""
    return opening(day, clinic_id)[0] + total(rows(clinic_id, day, day))
