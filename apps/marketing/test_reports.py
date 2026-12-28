"""Số Marketing: tiền thu, so với kế hoạch, phễu, quảng cáo, chi phí khác, chốt tháng, ai thấy tiền."""
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from apps.cauhinh.services import clear_cache
from apps.contracts.models import Contract, Deposit, ExpenseRequest, Payment, Refund

from . import planning as P
from . import results as R
from .models import AdCost, MonthClose
from . import test_results as base


class ReportTests(base.ResultTests):
    def paid(self, c, day, n=5_000_000, status='approved'):
        self.deal(c, day, status)
        k = Contract.objects.filter(customer=c).latest('pk')
        Payment.objects.create(contract=k, cash_amount=n, total=n, received_at=day)
        return k

    def pay(self, month):
        clear_cache()
        return sum(v['pay'] for v in R.tally(month)[0].values())

    def test_money_real(self):
        m = P.first_of(timezone.localdate())
        c = self.lead(m)
        k = self.paid(c, m)
        self.assertEqual(self.pay(m), 5_000_000)
        Refund.objects.create(contract=k, customer=c, amount=1_000_000, value=1_000_000, status='paid', paid_at=m)
        Deposit.objects.create(code='DC-1', customer=c, amount=700_000, status='da_dung', received_at=m, applied_contract=k)
        Deposit.objects.create(code='DC-2', customer=c, amount=900_000, status='giu', received_at=m)
        self.assertEqual(self.pay(m), 4_700_000)
        self.set(money_refund=False)
        self.assertEqual(self.pay(m), 5_700_000)
        other = self.lead(m)
        self.paid(other, m, status='pending_kt')
        self.assertEqual(self.pay(m), 5_700_000)                       # đơn chưa duyệt không tính

    def test_close_keeps_numbers(self):
        m = P.first_of(P.first_of(timezone.localdate()) - timedelta(days=1))
        c = self.lead(m)
        v = self.visit(c, m)
        type(v).objects.filter(pk=v.pk).update(created_at=base.at(m))
        self.paid(c, m)
        far = P.next_month(P.next_month(m))
        with patch('django.utils.timezone.localdate', return_value=far):
            self.call('lead', 'post', 'month/close/', {'month': f'{m:%Y-%m}'})
            self.call('lead', 'post', 'month/close/', {'month': f'{m:%Y-%m}'}, 400)
        self.assertEqual(self.pay(m), 5_000_000)
        self.lead(m)
        self.set(arrive_when='consult', money_refund=False)
        self.assertEqual(self.got(m), (1, 1, 1, 1))                     # thêm khách, đổi cách tính: số đã chốt giữ nguyên
        self.call('lead', 'put', 'costs/', {'month': f'{m:%Y-%m}', 'cells': [{'program': self.seo, 'platform': 'fb', 'date': m.isoformat(), 'cost': 1}]}, 400)
        self.call('viet', 'delete', 'month/close/', {'month': f'{m:%Y-%m}', 'reason': 'x'}, 403)
        self.call('lead', 'delete', 'month/close/', {'month': f'{m:%Y-%m}'}, 400)
        self.call('lead', 'delete', 'month/close/', {'month': f'{m:%Y-%m}', 'reason': 'nhập thiếu'})
        self.assertEqual(self.got(m)[0], 2)
        self.assertFalse(MonthClose.objects.exists())

    def test_close_too_early(self):
        self.call('lead', 'post', 'month/close/', {'month': f'{timezone.localdate():%Y-%m}'}, 400)

    def test_month_and_money_scope(self):
        m = P.first_of(timezone.localdate())
        c = self.lead(m)
        self.visit(c, m)
        self.paid(c, m)
        x = self.call('lead', 'get', f'month/?month={m:%Y-%m}')
        self.assertEqual((x['actual']['pay'], x['actual']['leads'], x['actual']['closed']), (5_000_000, 1, 1))
        x = self.call('viet', 'get', f'month/?month={m:%Y-%m}')
        self.assertIsNone(x['actual']['pay'])
        self.assertTrue(all(s['pay'] is None for s in x['sources']))
        self.assertEqual(x['todos'], [])
        self.call('bs', 'get', f'month/?month={m:%Y-%m}', code=403)
        self.call('bs', 'get', 'ads-report/', code=403)
        for by in ('pf', 'sv', 'run', 'cd', 'mo'):
            r = self.call('lead', 'get', f'ads-report/?by={by}')
            self.assertEqual(sum(v['pay'] or 0 for v in r['rows']), 5_000_000, by)
            self.assertEqual(r['total']['pay'], 5_000_000)

    def test_expenses(self):
        m = P.first_of(timezone.localdate())
        mk = lambda code, cat, status, n, paid=None: ExpenseRequest.objects.create(code=code, category=cat, title=code, amount=n, status=status, paid_at=paid, requested_by=self.u['lead'])
        mk('A', 'mkt', 'da_chi', 3_000_000, m)
        mk('B', 'mkt', 'cho_duyet', 1_000_000)
        mk('C', 'nap_ads', 'da_chi', 9_000_000, m)
        mk('D', 'mkt', 'tu_choi', 8_000_000)
        mk('E', 'khac', 'da_chi', 7_000_000, m)
        AdCost.objects.create(program_id=self.seo, platform='fb', date=m, cost=4_000_000)
        x = self.call('lead', 'get', f'expenses/?month={m:%Y-%m}')
        self.assertEqual((x['other_paid'], x['other_wait'], x['topup'], x['ads']), (3_000_000, 1_000_000, 9_000_000, 4_000_000))
        self.assertEqual({r['code'] for r in x['rows']}, {'A', 'B', 'C'})
        self.call('viet', 'get', 'expenses/', code=403)


for name in dir(base.ResultTests):
    if name.startswith('test_'):
        setattr(ReportTests, name, None)                               # đã chạy ở test_results
