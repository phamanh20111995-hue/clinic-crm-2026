"""Huỷ đơn, huỷ phiếu thu, điều chỉnh buổi (đợt 2, gói 2)."""
from django.utils import timezone

from apps.accounts.models import User, UserClinicAccess
from apps.cauhinh.models import Setting
from apps.cauhinh.services import clear_cache
from apps.chat.models import Notification
from apps.inventory.models import Product, StockMovement

from .models import CashReconciliation, Contract, Installment, Payment, SessionAdjustment
from .tests import LedgerTests as _Base


class ActionTests(_Base):
    def setUp(self):
        super().setUp()
        clear_cache()
        for name, role in (('CHU_DN', 'CHU_DN'), ('KT2', 'KE_TOAN')):
            u = User.objects.create_user(username=name, email=f'{name}@t.local', password='x', role=role, home_clinic=self.clinic)
            UserClinicAccess.objects.create(user=u, clinic=self.clinic)
            self.u[name] = u

    def approved(self, items=None, cash=100):
        r = self.make(items, cash_amount=cash)
        cid = r.data['id']
        self.call('SALE', 'post', f'/api/contracts/{cid}/submit/')
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{cid}/approve/').status_code, 200)
        return Contract.objects.get(pk=cid)

    def cancel(self, c, role='KE_TOAN', **data):
        return self.call(role, 'post', f'/api/contracts/{c.id}/cancel/', {'reason': 'khách đổi ý', **data})

    def order(self, c, role='QUAN_LY'):
        return self.call(role, 'get', f'/api/contracts/{c.id}/order/').data

    # ---- huỷ đơn
    def test_cancel(self):
        c = self.approved()
        course = c.courses.get()
        self.assertEqual(self.order(c)['cancel'], {'block': '', 'goods': []})
        self.assertEqual(self.cancel(c, reason=' ').status_code, 400)
        self.assertEqual(self.cancel(c, 'SALE').status_code, 403)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.cancel(c)
        self.assertEqual((r.status_code, r.data['held']), (200, 100))
        c.refresh_from_db()
        self.assertEqual((c.approval_status, c.cancel_reason, c.cancelled_by), ('cancelled', 'khách đổi ý', self.u['KE_TOAN']))
        self.assertEqual(self.book(course), [('mua', 0, 3, 3), ('huy', 3, -3, 0)])
        self.assertEqual(course.buoi_con_lai, 0)
        d = self.order(c)
        self.assertEqual((d['con_no'], d['held_amount'], d['cancel']['block']), (0, 100, 'Đơn đã huỷ rồi.'))
        self.assertEqual(self.cancel(c).status_code, 400)                                          # bấm lần hai
        self.assertEqual(self.checkout(self.appt(), course).status_code, 400)                      # không dùng buổi được nữa
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/payments/', {'cash_amount': 5}).status_code, 400)
        self.assertEqual({n.recipient for n in Notification.objects.filter(title__contains='đã huỷ')}, {self.u['SALE'], self.u['CHU_DN']})
        debts = self.call('KE_TOAN', 'get', '/api/contracts/cong-no/').data
        self.assertEqual([x for x in debts if x['contract_id'] == c.id], [])

    def test_cancel_refused_when_used(self):
        c = self.approved()
        self.assertEqual(self.checkout(self.appt(), c.courses.get()).status_code, 200)
        r = self.cancel(c)
        self.assertEqual(r.status_code, 400)
        self.assertIn('đã làm 1 buổi', str(r.data['detail']))
        Setting.objects.create(key='sell.cancel_unused', value=False)
        clear_cache()
        self.assertEqual(self.cancel(c).status_code, 200)
        self.assertEqual(self.book(c.courses.get())[-1], ('huy', 2, -2, 0))

    def test_cancel_only_approved(self):
        self.assertEqual(self.cancel(self.sold()).status_code, 400)

    def test_cancel_takes_goods_back(self):
        p = Product.objects.create(name='Kem', stock=5, cost_price=50)
        q = Product.objects.create(name='Sữa rửa mặt', stock=0)
        c = self.approved([{'service_id': self.service.id, 'name': 'Laser', 'sessions': 3, 'price': 270},
                           {'product_id': p.id, 'name': 'Kem', 'qty': 2, 'price': 0, 'is_gift': True},
                           {'product_id': q.id, 'name': 'Sữa', 'qty': 1, 'price': 0}])
        p.refresh_from_db()
        self.assertEqual(p.stock, 3)
        r = self.cancel(c)
        self.assertEqual(r.status_code, 400)
        self.assertIn('Kem', str(r.data['detail']))
        self.assertEqual(self.cancel(c, goods_returned=True).status_code, 200)
        p.refresh_from_db(), q.refresh_from_db(), c.refresh_from_db()
        self.assertEqual((p.stock, p.cost_price, q.stock), (5, 50, 0))
        self.assertEqual([i.get('delivery_status') for i in c.items], [None, 'da_tra', 'huy'])
        self.assertEqual(StockMovement.objects.filter(reason='khach_tra').get().change, 2)

    def test_cancel_waits_for_installment(self):
        c = self.approved()
        p = Payment.objects.create(contract=c, total=50, installment_amount=50, received_by=self.u['SALE'])
        i = Installment.objects.create(payment=p, provider='Home', principal=50, status='cho_giai_ngan')
        self.assertIn('trả góp', str(self.cancel(c).data['detail']))
        self.assertEqual(self.void(p).status_code, 200)
        self.assertFalse(Installment.objects.filter(pk=i.pk).exists())                             # không còn ở danh sách chờ tiền về
        self.assertEqual(self.cancel(c).status_code, 200)

    # ---- huỷ phiếu thu
    def void(self, p, role='KE_TOAN', reason='ghi nhầm khách'):
        return self.call(role, 'post', f'/api/contracts/payments/{p.id}/void/', {'reason': reason})

    def test_void(self):
        c = self.approved()
        p = c.payments.get()
        day = timezone.localdate()
        recon = CashReconciliation.objects.create(clinic=self.clinic, date=day, so_sach=100, tien_dem=0, lech=-100)
        self.assertEqual(self.void(p, 'SALE').status_code, 403)
        self.assertEqual(self.void(p, reason='').status_code, 400)
        self.assertEqual(self.void(p).status_code, 200)
        self.assertEqual(self.void(p).status_code, 404)
        self.assertEqual((c.payments.count(), Payment.objects.count(), Payment.all_objects.count()), (0, 0, 1))
        c.refresh_from_db(), recon.refresh_from_db()
        self.assertEqual((c.payment_status, c.paid_total, recon.so_sach, recon.lech), ('pending', 0, 0, 0))
        d = self.order(c)
        self.assertEqual((d['con_no'], d['payments'][0]['void_reason'], d['payments'][0]['void_by_name']), (270, 'ghi nhầm khách', 'KE_TOAN@t.local'))
        self.assertIn('Huỷ phiếu thu 100đ', d['history'][0]['what'])
        book = self.call('KE_TOAN', 'get', '/api/contracts/cash-book/').data
        self.assertEqual(book['summary']['tong_thu'], 0)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/payments/{p.id}/verify/', {'action': 'confirm'}).status_code, 404)

    def test_void_needs_second_person(self):
        c = self.approved()
        r = self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/payments/', {'cash_amount': 20})
        p = Payment.objects.get(pk=r.data['id'])
        self.assertEqual(self.void(p, 'QUAN_LY').status_code, 200)                                 # chưa xác nhận: ai có quyền cũng huỷ được
        r = self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/payments/', {'cash_amount': 20})
        p = Payment.objects.get(pk=r.data['id'])
        self.assertEqual(self.call('KT2', 'post', f'/api/contracts/payments/{p.id}/verify/', {'action': 'confirm'}).status_code, 200)
        self.assertIn('người khác', str(self.void(p).data['detail']))
        self.assertEqual(self.void(p, 'KT2').status_code, 200)

    def test_void_not_for_real_bank_money(self):
        c = self.approved()
        p = Payment.objects.create(contract=c, total=50, card_amount=50, card_settled=True, received_at=timezone.localdate())
        self.assertIn('Hoàn tiền', str(self.void(p).data['detail']))

    # ---- điều chỉnh buổi
    def ask(self, course, change=1, role='SALE', reason='máy hỏng'):
        return self.call(role, 'post', '/api/session-adjustments/', {'course': course.id, 'change': change, 'reason': reason})

    def act(self, a, what, role, **data):
        return self.call(role, 'post', f'/api/session-adjustments/{a}/{what}/', data)

    def test_adjust_flow(self):
        course = self.approved().courses.get()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.ask(course)
        self.assertEqual((r.status_code, r.data['status'], r.data['waiting'], r.data['can_withdraw']), (201, 'pending', 'Quản lý cơ sở', True))
        self.assertTrue(Notification.objects.filter(recipient=self.u['QUAN_LY'], notif_type='session_adjust').exists())
        self.assertEqual(course.so_du, 3)
        self.assertEqual(self.ask(course).status_code, 400)                                        # đang có yêu cầu chờ
        a = r.data['id']
        self.assertEqual(self.act(a, 'approve', 'SALE').status_code, 403)
        self.assertEqual(self.act(a, 'approve', 'KE_TOAN').status_code, 403)
        self.assertEqual([x['id'] for x in self.call('QUAN_LY', 'get', '/api/session-adjustments/?to_approve=1').data], [a])
        self.assertEqual(self.call('KE_TOAN', 'get', '/api/session-adjustments/?to_approve=1').data, [])
        self.assertEqual(self.act(a, 'approve', 'QUAN_LY').status_code, 200)
        self.assertEqual(self.act(a, 'approve', 'QUAN_LY').status_code, 400)
        self.assertEqual(self.book(course)[-1], ('dieu_chinh', 3, 1, 4))
        self.assertEqual((course.entries.first().doc, course.buoi_con_lai), (f'DC-{a:05d}', 4))
        rows = self.call('LE_TAN', 'get', f'/api/treatment-courses/?customer={self.customer.id}').data['results']
        self.assertEqual((rows[0]['adjusted'], rows[0]['buoi_con_lai'], rows[0]['contract_status']), (1, 4, 'approved'))
        self.assertEqual(len(self.call('SALE', 'get', f'/api/session-adjustments/?customer={self.customer.id}').data), 1)
        self.assertEqual(len(self.call('TELE', 'get', f'/api/session-adjustments/?customer={self.customer.id}').data), 0)

    def test_adjust_reject_and_withdraw(self):
        course = self.approved().courses.get()
        a = self.ask(course, -1).data['id']
        self.assertEqual(self.act(a, 'reject', 'QUAN_LY').status_code, 400)                        # thiếu lý do
        self.assertEqual(self.act(a, 'reject', 'QUAN_LY', reason='không đúng').data['close_note'], 'không đúng')
        b = self.ask(course, -1).data['id']
        self.assertEqual(self.act(b, 'withdraw', 'QUAN_LY').status_code, 403)
        self.assertEqual(self.act(b, 'withdraw', 'SALE').data['status'], 'withdrawn')
        self.assertEqual(course.so_du, 3)

    def test_adjust_limits(self):
        course = self.approved().courses.get()
        for bad in (0, -4, 101, 1.5, True, 'x', None):
            self.assertEqual(self.ask(course, bad).status_code, 400, bad)
        self.assertEqual(self.ask(course, reason='').status_code, 400)
        self.assertEqual(self.ask(course, role='KTV').status_code, 403)
        a = self.ask(course, -3).data['id']
        self.assertEqual(self.checkout(self.appt(), course).status_code, 200)                      # trong lúc chờ khách dùng mất 1 buổi
        self.assertEqual(self.act(a, 'approve', 'QUAN_LY').status_code, 400)
        self.assertEqual((course.so_du, SessionAdjustment.objects.get(pk=a).status), (2, 'pending'))

    def test_adjust_by_managers(self):
        course = self.approved().courses.get()
        a = self.ask(course, role='QUAN_LY').data
        self.assertEqual((a['status'], a['waiting']), ('pending', 'Chủ doanh nghiệp'))
        self.assertEqual(self.act(a['id'], 'approve', 'QUAN_LY').status_code, 403)
        self.assertEqual(self.act(a['id'], 'approve', 'CHU_DN').status_code, 200)
        self.assertEqual(self.ask(course, role='CHU_DN').data['status'], 'approved')
        self.assertEqual(course.so_du, 5)

    def test_cancel_closes_pending_adjustment(self):
        c = self.approved()
        a = self.ask(c.courses.get()).data['id']
        self.assertEqual(self.cancel(c).status_code, 200)
        self.assertEqual(self.act(a, 'approve', 'QUAN_LY').status_code, 400)
        self.assertEqual(self.ask(c.courses.get()).status_code, 400)


# chỉ chạy lại phần của lớp này, không chạy lại bài thử của lớp cha
for _n in dir(_Base):
    if _n.startswith('test_'):
        setattr(ActionTests, _n, None)
del _Base


class MoneyTests(ActionTests):
    def row(self, role='QUAN_LY'):
        return [c for c in self.call(role, 'get', '/api/customers/').data['results'] if c['id'] == self.customer.id][0]

    def test_one_definition_everywhere(self):
        ok = self.approved(cash=100)                                                     # 270, đã trả 100
        self.make(), self.sold()                                                         # nháp, chờ duyệt: không tính
        gone = self.approved(cash=50)
        self.assertEqual(self.cancel(gone).status_code, 200)
        self.call('KE_TOAN', 'post', f'/api/contracts/{ok.id}/payments/', {'transfer_amount': 20})
        d = self.call('SALE', 'post', '/api/contracts/deposits/', {'customer': self.customer.id, 'amount': 30, 'method': 'cash'}).data
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/deposits/{d["id"]}/verify/', {'action': 'xac_nhan'}).status_code, 200)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/deposits/{d["id"]}/apply/', {'contract_id': gone.id}).status_code, 400)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/deposits/{d["id"]}/apply/', {'contract_id': ok.id}).status_code, 200)
        r = self.row()
        self.assertEqual([r[k] for k in ('total_value', 'total_paid', 'total_debt', 'round1_value', 'round1_paid', 'round1_debt', 'upsale_value')],
                         [270, 150, 120, 270, 150, 120, 0])
        c = self.call('QUAN_LY', 'get', f'/api/customers/{self.customer.id}/').data
        self.assertEqual((c['total_paid'], c['total_debt']), (150, 120))
        self.assertEqual(self.order(ok)['con_no'], 120)
        debts = self.call('KE_TOAN', 'get', '/api/contracts/cong-no/').data
        self.assertEqual([(x['contract_id'], x['remaining']) for x in debts], [(ok.id, 120)])
        s = self.call('QUAN_LY', 'get', '/api/customers/page-stats/').data
        self.assertEqual((s['round1_value'], s['round1_paid'], s['round1_debt']), (270, 150, 120))


for _n in dir(ActionTests):
    if _n.startswith('test_'):
        setattr(MoneyTests, _n, None)
