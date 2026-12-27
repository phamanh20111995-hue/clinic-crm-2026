"""Hoàn tiền, đặt cọc, sổ quỹ (đợt 2, gói 3)."""
from datetime import timedelta

from django.utils import timezone

from apps.audit.models import ActivityLog
from apps.cauhinh.models import Setting
from apps.cauhinh.services import clear_cache
from apps.chat.models import Notification

from .models import CashReconciliation, Deposit, ExpenseRequest, Installment, Payment, Refund
from .test_actions import ActionTests as _Base

R = '/api/contracts/refunds/'


class RefundTests(_Base):
    def setting(self, key, value):
        Setting.objects.update_or_create(key=key, clinic=None, defaults={'value': value})
        clear_cache()

    def line(self, c):
        return c.lines.get().id

    def ask(self, c, k=2, role='SALE', **data):
        lines = {str(self.line(c)): k} if k else {}
        return self.call(role, 'post', R, {'contract': c.id, 'lines': lines, 'method': 'cash', 'reason': 'khách chuyển nhà', **data})

    def act(self, r, what, role, **data):
        return self.call(role, 'post', f'{R}{r}/{what}/', data)

    def quote(self, c, k=2, role='SALE'):
        return self.call(role, 'post', f'/api/contracts/{c.id}/refund-quote/', {'lines': {str(self.line(c)): k}})

    def book(self, role='KE_TOAN', **q):
        return self.call(role, 'get', '/api/contracts/cash-book/?' + '&'.join(f'{k}={v}' for k, v in q.items())).data

    def entries(self, course):
        return super().book(course)

    def used_once(self, cash=270):
        c = self.approved(cash=cash)
        self.assertEqual(self.checkout(self.appt(), c.courses.get()).status_code, 200)
        return c

    def test_full_flow(self):
        c = self.used_once()
        course = c.courses.get()
        q = self.quote(c).data
        self.assertEqual([q[k] for k in ('have', 'value', 'keep', 'back', 'fee', 'amount', 'debt')], [270, 180, 90, 180, 0, 180, 0])
        self.assertEqual(Refund.objects.count(), 0)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.ask(c)
        self.assertEqual((r.status_code, r.data['status'], r.data['amount'], r.data['waiting']), (201, 'pending', 180, 'Quản lý cơ sở'))
        self.assertTrue(Notification.objects.filter(recipient=self.u['QUAN_LY'], notif_type='refund').exists())
        i = r.data['id']
        # khoá buổi, khoá thu tiền, huỷ đơn, huỷ phiếu, phiếu thứ hai
        self.assertEqual((course.so_du, course.buoi_con_lai), (2, 0))
        self.assertIn('chờ hoàn tiền', str(self.checkout(self.appt(), course).data))
        self.assertEqual(self.ask(c, 1).status_code, 400)
        self.assertEqual(self.cancel(c).status_code, 400)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/payments/', {'cash_amount': 5}).status_code, 400)
        self.assertEqual(self.void(c.payments.get()).status_code, 400)
        # chưa duyệt chưa chi được; duyệt đúng người
        self.assertEqual(self.act(i, 'pay', 'KE_TOAN').status_code, 400)
        self.assertEqual(self.act(i, 'approve', 'KE_TOAN').status_code, 403)
        self.assertEqual(self.act(i, 'approve', 'SALE').status_code, 403)
        self.assertEqual([x['id'] for x in self.call('QUAN_LY', 'get', R + '?to_approve=1').data], [i])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.act(i, 'approve', 'QUAN_LY').data['status'], 'approved')
        self.assertTrue(Notification.objects.filter(recipient=self.u['KE_TOAN'], title__contains='chờ chi').exists())
        self.assertEqual((c.net_amount, c.held_amount), (270, 270))                                 # chưa chi thì chưa đổi gì
        self.assertEqual(self.act(i, 'pay', 'QUAN_LY').status_code, 403)                            # người duyệt không tự chi
        self.assertEqual(self.act(i, 'pay', 'SALE').status_code, 403)
        before = self.book()['summary']['ton_cuoi']
        self.assertEqual(self.act(i, 'pay', 'KE_TOAN').data['status'], 'paid')
        self.assertEqual(self.act(i, 'pay', 'KE_TOAN').status_code, 400)                            # bấm lần hai
        self.assertEqual(self.entries(course)[-1], ('thu_hoi', 2, -2, 0))
        d = self.order(c)
        self.assertEqual((d['con_no'], d['returned_value'], d['refunded'], d['held_amount'], d['refunds'][0]['status']), (0, 180, 180, 90, 'paid'))
        s = self.book()['summary']
        self.assertEqual((s['tong_hoan'], before - s['ton_cuoi']), (180, 180))
        self.assertEqual({a.action for a in ActivityLog.objects.filter(action__startswith='refund')}, {'refund.create', 'refund.approve', 'refund.pay'})
        row = self.row()
        self.assertEqual((row['total_value'], row['total_paid'], row['total_debt']), (90, 90, 0))

    def row(self):
        return [x for x in self.call('QUAN_LY', 'get', '/api/customers/').data['results'] if x['id'] == self.customer.id][0]

    def test_debt_first(self):
        c = self.used_once(cash=100)                                       # nợ 170, trả lại 180
        self.assertEqual(self.quote(c).data['amount'], 10)
        q = self.quote(c, 1).data
        self.assertEqual((q['value'], q['amount'], q['debt']), (90, 0, 80))  # chỉ bớt nợ
        i = self.ask(c, 1).data['id']
        self.act(i, 'approve', 'QUAN_LY'), self.act(i, 'pay', 'KE_TOAN')
        c.refresh_from_db()
        self.assertEqual((self.order(c)['con_no'], c.courses.get().so_du, c.payment_status), (80, 1, 'partial'))

    def test_partial_twice_sums_to_whole(self):
        # tổng các dòng 100, tổng đơn 200 (đơn cũ lệch), chia 3 không chẵn: hoàn hết vẫn đúng bằng tiền đã trả
        c = self.approved([{'service_id': self.service.id, 'name': 'Laser', 'sessions': 3, 'price': 100}], cash=200)
        c.final_amount = 200
        c.save(update_fields=['final_amount'])
        got = 0
        for _ in range(3):
            r = self.ask(c, 1).data
            got += r['amount']
            self.act(r['id'], 'approve', 'QUAN_LY')
            self.assertEqual(self.act(r['id'], 'pay', 'KE_TOAN').status_code, 200)
        self.assertEqual((got, c.held_amount, c.net_amount), (200, 0, 0))
        self.assertIn('Không còn buổi', self.order(c, 'KE_TOAN')['refund']['block'])

    def test_fee_and_approver_lowers(self):
        self.setting('sell.refund_fee', 10)
        c = self.used_once()
        r = self.ask(c).data
        self.assertEqual((r['fee'], r['amount']), (18, 162))
        self.assertEqual(self.act(r['id'], 'approve', 'QUAN_LY', amount=200, reason='x').status_code, 400)
        self.assertEqual(self.act(r['id'], 'approve', 'QUAN_LY', amount=100).status_code, 400)
        r2 = self.act(r['id'], 'approve', 'QUAN_LY', amount=100, reason='đã tặng quà').data
        self.assertEqual((r2['fee'], r2['amount'], r2['status']), (80, 100, 'approved'))
        self.assertIn('đã tặng quà', r2['close_note'])
        self.act(r['id'], 'pay', 'KE_TOAN')
        self.assertEqual((self.order(c)['con_no'], c.held_amount), (0, 90))
        self.setting('sell.refund_adjust', False)

    def test_limits(self):
        c = self.used_once()
        for bad in (3, -1, 1.5, True, 'x'):
            self.assertEqual(self.ask(c, bad).status_code, 400, bad)
        self.assertEqual(self.ask(c, 0).status_code, 400)
        self.assertEqual(self.ask(c, reason=' ').status_code, 400)
        self.assertEqual(self.ask(c, method='gold').status_code, 400)
        self.assertEqual(self.ask(c, role='TELE').status_code, 403)
        self.assertEqual(self.ask(self.sold()).status_code, 400)
        p = Payment.objects.create(contract=c, total=50, installment_amount=50, received_by=self.u['SALE'])
        Installment.objects.create(payment=p, provider='Home', principal=50, status='cho_giai_ngan')
        self.assertIn('chưa được kế toán xác nhận', str(self.ask(c).data['detail']))
        Payment.objects.filter(pk=p.pk).update(verify_status='da_xac_nhan')
        self.assertIn('trả góp', str(self.ask(c).data['detail']))

    def test_reject_withdraw_unlock(self):
        c = self.used_once()
        course = c.courses.get()
        i = self.ask(c).data['id']
        self.assertEqual(self.act(i, 'reject', 'QUAN_LY').status_code, 400)
        self.assertEqual(self.act(i, 'reject', 'QUAN_LY', reason='chưa đủ hồ sơ').data['status'], 'rejected')
        self.assertEqual(course.buoi_con_lai, 2)
        i = self.ask(c).data['id']
        self.assertEqual(self.act(i, 'withdraw', 'QUAN_LY').status_code, 403)
        self.assertEqual(self.act(i, 'withdraw', 'SALE').data['status'], 'withdrawn')
        i = self.ask(c).data['id']
        self.act(i, 'approve', 'QUAN_LY')
        self.assertEqual(self.act(i, 'reject', 'KE_TOAN', reason='sai tài khoản').data['status'], 'rejected')
        self.assertEqual(course.buoi_con_lai, 2)

    def test_cancelled_order(self):
        c = self.approved(cash=100)
        self.cancel(c)
        q = self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/refund-quote/', {}).data
        self.assertEqual((q['amount'], q['value']), (100, 0))
        i = self.ask(c, 0, 'KE_TOAN').data['id']
        self.assertEqual(self.act(i, 'approve', 'QUAN_LY').status_code, 200)
        self.assertEqual(self.act(i, 'pay', 'KE_TOAN').status_code, 403)                            # người gửi không tự chi
        self.assertEqual(self.act(i, 'pay', 'KT2').status_code, 200)
        self.assertEqual((c.held_amount, self.order(c)['con_no']), (0, 0))
        self.assertEqual(self.row()['total_value'], 0)

    # ---- cọc
    def deposit(self, **data):
        r = self.call('SALE', 'post', '/api/contracts/deposits/', {'customer': self.customer.id, 'amount': 30, 'method': 'cash', **data})
        self.assertEqual(r.status_code, 201, r.data)
        return r.data['id']

    def dep(self, i, what, role='KE_TOAN', **data):
        return self.call(role, 'post', f'/api/contracts/deposits/{i}/{what}/', data)

    def test_deposit_delete(self):
        i = self.deposit()
        self.assertEqual([x['id'] for x in self.call('KE_TOAN', 'get', '/api/contracts/deposits/').data], [i])   # kế toán thấy cọc người khác ghi
        self.assertEqual(self.call('TELE', 'get', '/api/contracts/deposits/').status_code, 403)
        self.assertEqual(self.dep(i, 'verify', action='lech').status_code, 400)
        self.assertEqual(self.dep(i, 'verify', action='xac_nhan').status_code, 200)
        self.assertEqual(self.dep(i, 'verify', action='xac_nhan').status_code, 400)
        self.assertEqual(self.dep(i, 'delete', 'SALE', reason='x').status_code, 403)
        self.assertEqual(self.dep(i, 'delete').status_code, 400)
        self.assertEqual(self.dep(i, 'delete', reason='ghi nhầm').status_code, 200)
        self.assertEqual(self.book()['summary']['tong_coc'], 0)
        j = self.deposit()
        self.assertEqual(self.dep(j, 'delete', 'SALE').status_code, 200)
        self.assertEqual(ActivityLog.objects.filter(action='deposit.delete').count(), 2)

    def test_deposit_refund_and_forfeit(self):
        i = self.deposit()
        ask = {'deposit': i, 'method': 'cash', 'reason': 'khách không làm nữa'}
        self.assertEqual(self.call('SALE', 'post', R, ask).status_code, 400)
        self.dep(i, 'verify', action='xac_nhan')
        self.assertEqual(self.dep(i, 'settle', action='hoan').status_code, 400)
        r = self.call('SALE', 'post', R, ask).data
        self.assertEqual((r['kind'], r['amount']), ('deposit', 30))
        self.assertEqual(self.dep(i, 'settle', action='mat', note='x').status_code, 400)
        self.act(r['id'], 'approve', 'QUAN_LY')
        self.assertEqual(self.act(r['id'], 'pay', 'KE_TOAN').status_code, 200)
        self.assertEqual(Deposit.objects.get(pk=i).status, 'hoan')
        s = self.book()['summary']
        self.assertEqual((s['tong_coc'], s['tong_hoan'], s['ton_cuoi']), (30, 30, 0))
        j = self.deposit()
        self.dep(j, 'verify', action='xac_nhan')
        self.assertEqual(self.dep(j, 'settle', action='mat').status_code, 400)
        self.assertEqual(self.dep(j, 'settle', action='mat', note='quá hạn').status_code, 200)

    # ---- sổ quỹ, đối soát
    def test_combined_deposit_and_recon(self):
        day = timezone.localdate()
        self.deposit(method='combined', amount=50, cash_amount=20, transfer_amount=30)
        self.assertEqual(self.book()['summary']['tong_coc'], 20)
        CashReconciliation.objects.create(date=day - timedelta(days=1), so_sach=500, tien_dem=500, counted_by=self.u['KE_TOAN'])
        url = '/api/contracts/cash-recon/'
        body = {'date': day.isoformat(), 'tien_dem': 520}
        got = self.call('KE_TOAN', 'post', url, body)
        self.assertEqual(got.status_code, 201, got.data)
        rec = CashReconciliation.objects.get(date=day)
        self.assertEqual((rec.so_sach, rec.lech), (520, 0))
        self.assertEqual(self.call('KE_TOAN', 'post', url, {**body, 'tien_dem': 500}).status_code, 400)
        self.assertEqual(self.call('KE_TOAN', 'post', url, {**body, 'tien_dem': 500, 'note': 'thiếu 20'}).status_code, 201)
        self.assertEqual(ActivityLog.objects.filter(action='cash_recon.save').first().changes['tien_dem'], [520, 500])

    # ---- đề xuất chi
    def test_expense_rules(self):
        r = self.call('LE_TAN', 'post', '/api/contracts/expenses/', {'title': 'Mua bông', 'amount': 100, 'category': 'khac', 'payment_method': 'cash'})
        self.assertEqual(r.status_code, 201, r.data)
        i, url = r.data['id'], '/api/contracts/expenses/'
        self.assertEqual(self.call('CHU_DN', 'post', f'{url}{i}/reject/', {}).status_code, 400)
        e = ExpenseRequest.objects.get(pk=i)
        while e.status == 'cho_duyet':
            role = e.approvals.filter(status='cho').order_by('step_order').first().role
            self.assertEqual(self.call(role, 'post', f'{url}{i}/approve/', {}).status_code, 200)
            e.refresh_from_db()
        self.assertEqual(self.call('KE_TOAN', 'post', f'{url}{i}/pay/', {}).status_code, 200)
        self.assertEqual(self.call('KE_TOAN', 'post', f'{url}{i}/pay/', {}).status_code, 400)
        self.assertEqual(self.call('LE_TAN', 'post', f'{url}{i}/delete/', {}).status_code, 400)
        self.assertTrue(ActivityLog.objects.filter(action='expense.pay').exists())


for _n in dir(_Base):
    if _n.startswith('test_'):
        setattr(RefundTests, _n, None)
del _Base
