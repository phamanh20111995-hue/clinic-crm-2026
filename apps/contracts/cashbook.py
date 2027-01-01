"""Sổ quỹ tiền mặt: MỘT danh sách dòng tiền vào, ra. Màn Sổ quỹ, số đầu kỳ và đối soát két đều cộng từ đây.

Mỗi cơ sở một két. Phiếu cũ chưa ghi cơ sở thì tính vào két của cơ sở chính."""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Q

from apps.cauhinh.services import catalog_name

from .models import CashDeposit, CashEntry, CashReconciliation, Deposit, ExpensePayout, ExpenseRequest, Payment, Refund

SIGN = {'thu': 1, 'coc': 1, 'khac': 1, 'chi': -1, 'hoan': -1, 'hoan_don': -1, 'nop': -1}
ORDER = {k: i for i, k in enumerate(SIGN)}


def main_clinic_id():
    from apps.accounts.models import Clinic
    return Clinic.objects.order_by('-is_main', 'id').values_list('id', flat=True).first()


def clinic_q(field, clinic_id):
    """Đúng cơ sở; cơ sở chính thì gồm cả phiếu cũ chưa ghi cơ sở."""
    if not clinic_id:
        return Q()
    q = Q(**{field: clinic_id})
    return q | Q(**{f'{field}__isnull': True}) if clinic_id == main_clinic_id() else q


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
    return qs.filter(clinic_q(clinic_field, clinic_id))


def rows(clinic_id=None, start=None, end=None):
    """Các dòng tiền mặt trong [start, end], mỗi dòng: kind, date, amount, label, ref, by_name, at, wait (chưa ai xác nhận)."""
    out = []

    def add(kind, day, amount, label, ref, by, at=None, wait=False, **extra):
        if amount:
            out.append({'kind': kind, 'date': day, 'amount': int(amount), 'label': label, 'ref': ref, 'by_name': _name(by), 'at': at, 'wait': wait, **extra})

    for p in _range(Payment.objects.filter(cash_amount__gt=0), 'received_at', 'contract__clinic_id', clinic_id, start, end).select_related('contract__customer', 'received_by'):
        add('thu', p.received_at, p.cash_amount, f'Thu đơn {p.contract.contract_no}, {p.contract.customer.full_name}', p.contract.contract_no, p.received_by, p.created_at, p.verify_status != 'da_xac_nhan', contract_id=p.contract_id)
    for d in _range(Deposit.objects.filter(is_deleted=False), 'received_at', 'clinic_id', clinic_id, start, end).select_related('customer', 'received_by'):
        add('coc', d.received_at, deposit_cash(d), f'Nhận cọc, {d.customer.full_name}', d.code, d.received_by, d.created_at, d.verify_status != 'da_xac_nhan')
    for e in _range(CashEntry.objects.filter(void_at__isnull=True), 'date', 'clinic_id', clinic_id, start, end).select_related('created_by'):
        add('khac', e.date, e.amount, catalog_name('cash_in', e.kind) + (f': {e.note}' if e.note else ''), e.code, e.created_by, e.created_at, entry_id=e.id)
    for d in _range(Deposit.objects.filter(is_deleted=False, status='hoan'), 'settled_at', 'clinic_id', clinic_id, start, end).select_related('customer', 'settled_by'):
        cash = {'cash': int(d.amount), 'combined': deposit_cash(d)}.get(d.settle_method, 0)
        add('hoan', d.settled_at, cash, f'Hoàn cọc, {d.customer.full_name}', d.code, d.settled_by)
    for r in _range(Refund.objects.filter(status='paid', method='cash', contract__isnull=False), 'paid_at', 'clinic_id', clinic_id, start, end).select_related('customer', 'paid_by'):
        add('hoan_don', r.paid_at, r.amount, f'Hoàn tiền, {r.customer.full_name}', r.code, r.paid_by, r.closed_at)
    exps = ExpenseRequest.objects.filter(status='da_chi', paid_method='cash', is_deleted=False).exclude(payment_method='installment')
    for e in _range(exps, 'paid_at', 'clinic_id', clinic_id, start, end).select_related('paid_by'):
        add('chi', e.paid_at, e.amount, f'{e.get_category_display()}: {e.title}', e.code, e.paid_by)
    pos = ExpensePayout.objects.filter(status='da_chi', method='cash', request__is_deleted=False)
    for x in _range(pos, 'paid_at', 'request__clinic_id', clinic_id, start, end).select_related('request', 'paid_by'):
        add('chi', x.paid_at, x.amount, f'Trả góp kỳ {x.ky_no}/{x.request.so_ky}: {x.request.title}', x.request.code, x.paid_by)
    for n in _range(CashDeposit.objects.all(), 'date', 'clinic_id', clinic_id, start, end).select_related('deposited_by'):
        add('nop', n.date, n.amount, 'Nộp quỹ ngân hàng' + (f', {n.bank_note}' if n.bank_note else ''), '', n.deposited_by, n.created_at)
    out.sort(key=lambda r: (r['date'], -ORDER[r['kind']]), reverse=True)
    return out


def total(items):
    return sum(SIGN[r['kind']] * r['amount'] for r in items)


def recons(clinic_id):
    return CashReconciliation.objects.filter(clinic_q('clinic_id', clinic_id))


def opening(start, clinic_id=None):
    """(số dư ngay trước ngày start, lần đếm két gần nhất làm mốc). Không chọn cơ sở = cộng két của mọi cơ sở."""
    if not start:
        return 0, None
    if not clinic_id:
        from apps.accounts.models import Clinic
        each = [opening(start, c) for c in Clinic.objects.values_list('id', flat=True)]
        if len(each) == 1:
            return each[0]
        if each:
            return sum(x[0] for x in each), None
    before = start - timedelta(days=1)
    anchor = recons(clinic_id).filter(date__lt=start).order_by('-date', '-clinic_id').first()
    if anchor and anchor.date == before:
        return int(anchor.tien_dem), anchor
    if anchor:
        return int(anchor.tien_dem) + total(rows(clinic_id, anchor.date + timedelta(days=1), before)), anchor
    return total(rows(clinic_id, None, before)), None


def balance(day, clinic_id=None):
    """Tiền mặt phải có trong két cuối ngày: đầu ngày + vào − ra."""
    return opening(day, clinic_id)[0] + total(rows(clinic_id, day, day))


def by_day(clinic_id, start, end):
    """Từng ngày có phát sinh hoặc có đếm két: đầu ngày, thu, chi, còn lại. Ngày đã đếm thì hôm sau tính tiếp từ số đếm được."""
    items, days = rows(clinic_id, start, end), defaultdict(list)
    for r in items:
        days[r['date']].append(r)
    counted = {r.date: r for r in recons(clinic_id).filter(date__gte=start, date__lte=end).select_related('counted_by')} if clinic_id else {}
    left, out = opening(start, clinic_id)[0], []
    for day in sorted({*days, *counted}):
        s = {k: sum(r['amount'] for r in days[day] if r['kind'] in ks) for k, ks in
             (('thu', ('thu', 'coc')), ('khac', ('khac',)), ('chi', ('chi', 'hoan', 'hoan_don')), ('nop', ('nop',)))}
        first, left, rec = left, left + total(days[day]), counted.get(day)
        out.append({'date': day.isoformat(), 'dau': first, **s, 'con': left, 'dem': int(rec.tien_dem) if rec else None,
                    'lech': int(rec.tien_dem) - left if rec else None, 'closed': bool(rec and rec.is_closed),
                    'by_name': _name(rec.counted_by) if rec else '', 'note': rec.note if rec else ''})
        if rec:
            left = int(rec.tien_dem)
    return out[::-1]
