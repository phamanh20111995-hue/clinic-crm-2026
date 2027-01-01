"""Kế toán: chốt két, bàn giao ca, phiếu thu khác, hẹn trả nợ, sổ thu, ngân hàng, thuế, hoá đơn, nhà cung cấp, lương hai người."""
from datetime import date, timedelta

from django.utils import timezone

from apps.accounts.models import Clinic
from apps.audit.models import ActivityLog
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification
from apps.inventory.models import Product, Supplier, SupplierPayment
from apps.salary.models import MonthlySalary

from . import taxes
from .models import CashEntry, CashReconciliation, Contract, Deposit, Payment
from .test_actions import ActionTests as _Base

K = '/api/contracts/'


VAT = 20 if timezone.localdate().year < 2027 else 25            # thuế dịch vụ 8% tới hết 2026, từ 2027 là 10%


class KetoanTests(_Base):
    def setUp(self):
        super().setUp()
        self.day = timezone.localdate()
        self.d = self.day.isoformat()

    def tearDown(self):
        clear_cache()

    def post(self, role, url, **data):
        return self.call(role, 'post', url if url.startswith('/') else K + url, data)

    def get(self, role, url):
        r = self.call(role, 'get', url if url.startswith('/') else K + url)
        self.assertEqual(r.status_code, 200, getattr(r, 'data', r))
        return r.data

    def close(self, **kw):
        return self.post('KE_TOAN', 'cash-recon/', **{'date': self.d, 'close': True, **kw})

    # ---- chốt két
    def test_close_locks_cash_of_that_day(self):
        c = self.approved(cash=100)
        got = self.get('KE_TOAN', f'cash-recon/?date={self.d}')
        self.assertEqual((got['so_sach'], got['wait']['count'], got['can_reopen']), (100, 0, False))
        self.assertEqual(self.close(counts={'50000': 1}).status_code, 400)                          # lệch mà không lý do
        self.assertEqual(self.close(counts={'50000': -1}, note='x').status_code, 400)
        r = self.close(tien_dem=100)
        self.assertEqual((r.status_code, r.data['is_closed'], r.data['lech']), (201, True, 0), r.data)
        self.assertEqual(self.close(tien_dem=100).status_code, 400)
        p, pay = c.payments.get(), f'{c.id}/payments/'
        for r in (self.post('SALE', pay, cash_amount=20), self.post('KE_TOAN', f'payments/{p.id}/void/', reason='nhầm'),
                  self.post('KE_TOAN', 'cash-deposit/', amount=10), self.post('KE_TOAN', 'cash-entry/', amount=10, kind='khac')):
            self.assertEqual(r.status_code, 400, r.data)
            self.assertIn('đã chốt', str(r.data['detail']))
        self.assertEqual(self.post('SALE', pay, transfer_amount=20).status_code, 201)               # chuyển khoản không dính két
        self.assertEqual(self.post('KE_TOAN', 'cash-recon/reopen/', date=self.d, reason='x').status_code, 403)
        self.assertEqual(self.post('QUAN_LY', 'cash-recon/reopen/', date=self.d).status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.post('QUAN_LY', 'cash-recon/reopen/', date=self.d, reason='ghi sót').status_code, 200)
        self.assertTrue(Notification.objects.filter(recipient=self.u['KE_TOAN'], title__contains='mở lại').exists())
        self.assertEqual(self.post('SALE', pay, cash_amount=20).status_code, 201)
        self.assertEqual(self.close(tien_dem=70, note='thiếu').data['lech'], -50)
        log = self.get('KE_TOAN', 'cash-log/')
        self.assertEqual([x['what'].split(' ')[0] for x in log], ['Chốt', 'Mở', 'Chốt'])

    def test_lock_covers_edit_deposit_approve(self):
        c = self.approved(cash=0)
        p = Payment.objects.get(pk=self.post('SALE', f'{c.id}/payments/', transfer_amount=30).data['id'])
        dep = self.post('SALE', 'deposits/', customer=c.customer_id, amount=10, method='cash').data
        r = self.make(cash_amount=5)
        self.post('SALE', f"{r.data['id']}/submit/")
        self.assertEqual(self.close(tien_dem=10).status_code, 201)
        for x in (self.post('SALE', f'payments/{p.id}/edit/', cash_amount=30), self.post('SALE', f"deposits/{dep['id']}/edit/", amount=5, method='cash'),
                  self.post('SALE', f"deposits/{dep['id']}/delete/"), self.post('SALE', 'deposits/', customer=c.customer_id, amount=10, method='cash'),
                  self.post('KE_TOAN', f"{r.data['id']}/approve/")):
            self.assertEqual(x.status_code, 400, x.data)
        self.assertEqual(Contract.objects.get(pk=r.data['id']).approval_status, 'pending_kt')
        self.assertEqual(self.post('SALE', f"deposits/{dep['id']}/edit/", so_phieu='A1').status_code, 200)   # không đụng tiền thì được
        self.assertEqual(self.post('SALE', 'deposits/', customer=c.customer_id, amount=10, method='transfer').status_code, 201)
        save_settings(self.u['CHU_DN'], {'cash.lock_day': False})
        self.assertEqual(self.post('KE_TOAN', f"{r.data['id']}/approve/").status_code, 200)

    def test_two_tills_and_old_rows(self):
        sg = Clinic.objects.create(name='SG', address='x', phone='2')
        CashEntry.objects.create(code='A', clinic=None, date=self.day, amount=7, kind='khac')          # phiếu cũ không ghi cơ sở
        CashEntry.objects.create(code='B', clinic=sg, date=self.day, amount=50, kind='khac')
        self.assertEqual(self.get('CHU_DN', f'cash-book/?clinic_id={self.clinic.id}')['summary']['ton_cuoi'], 7)
        self.assertEqual(self.get('CHU_DN', f'cash-book/?clinic_id={sg.id}')['summary']['ton_cuoi'], 50)
        self.assertEqual(self.call('KE_TOAN', 'get', f'{K}cash-book/?clinic_id={sg.id}').status_code, 403)
        self.assertEqual(self.post('CHU_DN', 'cash-recon/', date=self.d, clinic_id=sg.id, tien_dem=50, close=True).status_code, 201)
        self.assertEqual(self.post('KE_TOAN', 'cash-entry/', amount=3, kind='khac').status_code, 201)   # két kia vẫn mở

    def test_days_and_opening_follow_count(self):
        y = self.day - timedelta(days=1)
        CashEntry.objects.create(code='A', clinic=self.clinic, date=y, amount=100, kind='khac')
        self.assertEqual(self.post('KE_TOAN', 'cash-recon/', date=y.isoformat(), tien_dem=90, note='thiếu', close=True).status_code, 201)
        CashEntry.objects.create(code='B', clinic=self.clinic, date=self.day, amount=5, kind='khac')
        days = self.get('KE_TOAN', 'cash-days/')
        self.assertEqual([(d['dau'], d['con'], d['dem'], d['closed']) for d in days], [(90, 95, None, False), (0, 100, 90, True)])
        book = self.get('KE_TOAN', f'cash-book/?from={y}&to={self.d}')['summary']
        self.assertEqual((book['so_du_dau'], book['ton_cuoi'], book['lech_dem']), (0, 95, -10))
        self.assertEqual(self.post('KE_TOAN', 'cash-recon/', date=(self.day + timedelta(days=1)).isoformat(), tien_dem=0).status_code, 400)

    def test_handover_and_entry(self):
        a, b = self.u['KE_TOAN'].id, self.u['LE_TAN'].id
        r = self.post('KE_TOAN', 'cash-entry/', amount=1000, kind='dau_quy', note='mở két')
        self.assertEqual(r.status_code, 201, r.data)
        for bad in ({'amount': 0}, {'amount': 5, 'kind': 'la'}, {'amount': True}):
            self.assertEqual(self.post('KE_TOAN', 'cash-entry/', **bad).status_code, 400)
        self.assertEqual(self.post('SALE', 'cash-entry/', amount=5).status_code, 403)
        self.assertEqual(self.post('KE_TOAN', 'cash-handover/', giver=a, receiver=a, counts={'1000': 1}).status_code, 400)
        self.assertEqual(self.post('KE_TOAN', 'cash-handover/', giver=a, receiver=b, counts={}, counted=5).status_code, 400)
        h = self.post('KE_TOAN', 'cash-handover/', giver=a, receiver=b, counts={'1000': 1}, shift='Ca sáng')
        self.assertEqual((h.status_code, h.data['expected'], h.data['counted']), (201, 1000, 1000), h.data)
        self.assertEqual(len(self.get('KE_TOAN', f'cash-recon/?date={self.d}')['handovers']), 1)
        self.assertEqual(self.post('KE_TOAN', f"cash-entry/{r.data['id']}/void/").status_code, 400)
        self.assertEqual(self.post('KE_TOAN', f"cash-entry/{r.data['id']}/void/", reason='nhầm').status_code, 200)
        self.assertEqual(self.get('KE_TOAN', 'cash-book/')['summary']['ton_cuoi'], 0)

    # ---- nợ, sổ thu
    def test_due_date(self):
        c = self.approved(cash=100)
        self.assertEqual(c.due_date, self.day + timedelta(days=30))
        row = next(x for x in self.get('KE_TOAN', 'cong-no/') if x['contract_id'] == c.id)
        self.assertEqual((row['remaining'], row['due_date'], row['last_paid'][1]), (170, c.due_date, 100))
        self.assertEqual(self.post('SALE', f'{c.id}/due/', due_date='2027-02-01').status_code, 200)
        self.assertEqual(self.post('SALE', f'{c.id}/due/', due_date='hôm nào').status_code, 400)
        self.assertEqual(self.post('LE_TAN', f'{c.id}/due/', due_date=None).status_code, 403)
        self.assertEqual(ActivityLog.objects.get(action='contract.due').changes['due_date'][1], '2027-02-01')
        save_settings(self.u['CHU_DN'], {'pay.due_days': 0})
        self.assertIsNone(self.approved().due_date)

    def test_receipts(self):
        c = self.approved(cash=100)
        p = c.payments.get()
        self.post('KE_TOAN', f'payments/{p.id}/void/', reason='nhầm')
        self.post('SALE', f'{c.id}/payments/', cash_amount=40, transfer_amount=20)
        self.post('SALE', 'deposits/', customer=c.customer_id, amount=10, method='transfer')
        rows = self.get('KE_TOAN', f'receipts/?from={self.d}&to={self.d}')
        self.assertEqual({(r['kind'], r['code'], r['total'], r['cash']) for r in rows},
                         {('thu', f'{c.contract_no}/2', 60, 40), ('coc', Deposit.objects.get().code, 10, 0)})
        self.assertEqual(self.call('SALE', 'get', K + 'receipts/').status_code, 403)

    def test_unearned(self):
        c = self.approved(cash=100)                      # đơn 270, 3 buổi, mới trả 100
        got = self.get('KE_TOAN', 'deposits/unearned/')
        self.assertEqual((got['value'], got['sessions'], got['customers']), (100, 3, 1))
        self.post('SALE', f'{c.id}/payments/', cash_amount=170)
        self.assertEqual(self.get('KE_TOAN', 'deposits/unearned/')['value'], 270)

    # ---- ngân hàng
    def test_bank(self):
        c = self.approved(cash=0)
        pay = self.post('SALE', f'{c.id}/payments/', transfer_amount=50).data['id']
        rows = self.get('KE_TOAN', 'bank-settlement/?ck=1&status=cho')['rows']
        self.assertEqual([(r['kind'], r['net'], r['can_i_verify']) for r in rows], [('ck', 50, True)])
        self.assertEqual(self.post('KE_TOAN', 'bank-txns/', amount=50, payment=pay).data['group'], 'xong')
        self.assertEqual(self.post('KE_TOAN', 'bank-txns/', amount=60, payment=pay).data['group'], 'du')
        self.assertEqual(self.post('KE_TOAN', 'bank-txns/', amount=40, payment=pay).data['group'], 'lech')
        t = self.post('KE_TOAN', 'bank-txns/', amount=50, content='A ck').data
        self.assertEqual(t['group'], 'chua')
        self.assertEqual(self.post('KE_TOAN', f"bank-txns/{t['id']}/resolve/", result='khac').status_code, 400)
        self.assertEqual(self.post('KE_TOAN', f"bank-txns/{t['id']}/resolve/", payment=pay).data['group'], 'xong')
        self.assertEqual(self.post('KE_TOAN', f"bank-txns/{t['id']}/resolve/", result='khac', note='x').status_code, 404)
        self.assertEqual(len(self.get('KE_TOAN', 'bank-txns/')), 2)
        self.assertEqual(self.call('SALE', 'get', K + 'bank-txns/').status_code, 403)

    # ---- thuế
    def test_tax_math(self):
        d26, d27 = date(2026, 12, 30), date(2027, 1, 2)
        self.assertEqual(taxes.tax_of(1080, 'tham_my', d26, None), {'rate': 8, 'vat': 80, 'pit': 0})
        self.assertEqual(taxes.tax_of(1100, 'tham_my', d27, None)['vat'], 100)
        self.assertEqual(taxes.tax_of(-1080, 'tham_my', d26, None)['vat'], -80)
        self.assertEqual(taxes.tax_of(1080, 'chua_benh', d26, None), {'rate': None, 'vat': 0, 'pit': 0})
        save_settings(self.u['CHU_DN'], {'tax.regime': 'household'}, self.clinic.id)
        self.assertEqual(taxes.tax_of(1000, 'tham_my', d26, self.clinic.id), {'rate': 5, 'vat': 50, 'pit': 20})
        self.assertEqual(taxes.tax_of(1080, 'tham_my', d26, None)['vat'], 80)
        r = self.call('CHU_DN', 'patch', '/api/cauhinh/settings/', {'values': {'tax.rates': [{'from': 'x'}]}})
        self.assertEqual(r.status_code, 400)

    def test_revenue_book_and_groups(self):
        c = self.approved(cash=270)
        svc = c.lines.get(kind='service').service
        rows = self.get('KE_TOAN', 'revenue-book/')
        self.assertEqual([(r['group'], r['amount'], r['vat']) for r in rows], [('tham_my', 270, VAT)])
        self.assertEqual(self.post('SALE', 'tax-groups/', kind='service', ids=[svc.id], group='chua_benh').status_code, 403)
        self.assertEqual(self.post('KE_TOAN', 'tax-groups/', kind='service', ids=[svc.id], group='sai').status_code, 400)
        self.assertEqual(self.post('KE_TOAN', 'tax-groups/', kind='service', ids=[svc.id], group='chua_benh').status_code, 200)
        self.assertEqual([(r['group'], r['vat']) for r in self.get('KE_TOAN', 'revenue-book/')], [('chua_benh', 0)])
        f = self.get('KE_TOAN', 'medical-files/')[0]
        self.assertEqual((f['cccd'], f['photos'], f['signed'], f['invoice']), (False, False, False, False))

    def test_invoice(self):
        c = self.approved(cash=270)
        url = f'{c.id}/invoice/'
        self.assertEqual(self.post('KE_TOAN', f'{c.id}/invoice-want/', want=True, tax_code='01a').status_code, 400)
        self.assertEqual(self.post('KE_TOAN', f'{c.id}/invoice-want/', want=True, buyer='Cty A').status_code, 200)
        self.assertEqual(self.get('KE_TOAN', 'invoices/?from=2020-01-01&to=2020-01-02')[0]['state'], 'yeu_cau')
        self.assertEqual(self.post('KE_TOAN', url, number='', date=self.d, amount=270).status_code, 400)
        self.assertEqual(self.post('KE_TOAN', url, number='001', date=self.d, amount=270, vat=20).status_code, 201)
        self.assertEqual(self.post('KE_TOAN', url, number='001', date=self.d, amount=270).status_code, 400)
        row = self.get('KE_TOAN', 'invoices/')[0]
        self.assertEqual((row['state'], row['vat'], row['paid']), ('xong', VAT, True))
        i = row['invoices'][0]['id']
        self.assertEqual(self.post('KE_TOAN', f'invoices/{i}/void/', reason='sai').status_code, 200)
        self.assertEqual(self.get('KE_TOAN', 'invoices/')[0]['state'], 'yeu_cau')
        self.assertEqual(self.call('KE_TOAN', 'get', f'{K}?approval_status=approved').data['results'][0]['tax_groups'], ['tham_my'])

    # ---- kho, nhà cung cấp
    def test_supplier_debt_paid_through_expense(self):
        s, p = Supplier.objects.create(name='An Bình'), Product.objects.create(name='Kem')
        E = '/api/inventory/'
        line = {'product': p.id, 'qty': 2, 'cost_price': 100}
        for st in ('debt', 'paid'):
            r = self.call('KE_TOAN', 'post', E + 'docs/', {'kind': 'nhap', 'supplier': s.id, 'date': self.d, 'payment_status': st, 'lines': [line, line]})
            self.assertEqual(r.status_code, 201, r.data)
        p.refresh_from_db()
        self.assertEqual((p.stock, int(p.cost_price)), (8, 100))                                    # một hàng hai dòng vẫn cộng đủ
        self.assertEqual([m['after'] for m in self.get('KE_TOAN', E + 'movements/')], [8, 6, 4, 2])
        d = self.get('KE_TOAN', E + 'suppliers/debt/')[0]
        self.assertEqual((d['bought'], d['paid'], d['debt']), (800, 400, 400))
        e = self.post('KE_TOAN', 'expenses/', title='Trả An Bình', amount=300, category='khac', payment_method='transfer', supplier=s.id).data
        self.assertEqual(e['supplier_name'], 'An Bình')
        while True:
            row = next(x for x in self.get('CHU_DN', 'expenses/') if x['id'] == e['id'])
            if row['status'] != 'cho_duyet':
                break
            self.assertEqual(self.post('CHU_DN', f"expenses/{e['id']}/approve/").status_code, 200)
        self.assertEqual(self.get('KE_TOAN', E + 'suppliers/debt/')[0]['waiting'][0]['amount'], 300)
        self.assertEqual(self.post('KE_TOAN', f"expenses/{e['id']}/pay/").status_code, 200)
        self.assertEqual((SupplierPayment.objects.get().amount, self.get('KE_TOAN', E + 'suppliers/debt/')[0]['debt']), (300, 100))
        self.assertEqual(self.call('KE_TOAN', 'patch', f'{E}products/{p.id}/', {'sell_price': 900}).status_code, 200)
        self.assertTrue(ActivityLog.objects.filter(action='product.edit').exists())

    # ---- lương
    def test_salary_two_people(self):
        s = MonthlySalary.objects.create(user=self.u['SALE'], month=12, year=2026, total=5)
        url = f'/api/salary/{s.id}/approve/'
        self.assertEqual(self.post('KE_TOAN', url, action='approve').status_code, 200)
        self.assertEqual(self.post('KE_TOAN', url, action='pay').status_code, 403)
        rec = self.get('KE_TOAN', '/api/salary/monthly/?year=2026&month=12')['records'][0]
        self.assertIn('người khác', rec['pay_block'])
        r = self.post('KT2', url, action='pay')
        self.assertEqual((r.status_code, r.data['status'], r.data['approved_by']), (200, 'paid', self.u['KE_TOAN'].id))
        self.assertEqual(ActivityLog.objects.filter(action__startswith='salary.').count(), 2)
        s2 = MonthlySalary.objects.create(user=self.u['LE_TAN'], month=12, year=2026, total=5)
        save_settings(self.u['CHU_DN'], {'salary.separate_pay': False})
        self.post('KE_TOAN', f'/api/salary/{s2.id}/approve/', action='approve')
        self.assertEqual(self.post('KE_TOAN', f'/api/salary/{s2.id}/approve/', action='pay').status_code, 200)

    def test_accountant_cannot_change_tax_regime(self):
        self.assertIn(self.call('QUAN_LY', 'patch', '/api/cauhinh/settings/', {'values': {'tax.regime': 'household'}}).status_code, (400, 403))
        self.assertEqual(self.call('CHU_DN', 'patch', '/api/cauhinh/settings/', {'values': {'tax.regime': 'household'}}).status_code, 200)
        self.assertEqual(self.call('KE_TOAN', 'patch', '/api/cauhinh/settings/', {'values': {'tax.regime': 'household'}}).status_code, 403)
        self.get('KE_TOAN', 'tax-groups/')

    def test_big_lists_are_complete(self):
        for i in range(25):
            Product.objects.create(name=f'H{i}', sell_price=1)
        self.assertGreaterEqual(len(self.get('KE_TOAN', '/api/inventory/products/')['results']), 25)



for _n in dir(_Base):
    if _n.startswith('test_'):
        setattr(KetoanTests, _n, None)
del _Base
