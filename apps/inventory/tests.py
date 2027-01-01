from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.accounts.models import Clinic, UserClinicAccess
from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.cauhinh.services import save_settings
from apps.chat.models import Notification
from apps.contracts.models import Contract, ExpenseRequest, Payment
from apps.contracts import tests as sales
from . import alerts, stock
from .models import Product, ServiceMaterial, StockEntry, StockLot, StockMovement, Supplier, VisitMaterial

User = get_user_model()
E = '/api/inventory/'


class KhoTest(sales.LedgerTests):
    def setUp(self):
        super().setUp()
        self.sg = Clinic.objects.create(name='RIO SG', address='SG', phone='0900000001')
        for r in ('THU_NGAN', 'CHU_DN'):
            self.u[r] = User.objects.create_user(username=r, email=f'{r}@t.local', password='x', role=r, home_clinic=self.clinic)
            UserClinicAccess.objects.create(user=self.u[r], clinic=self.clinic)
        UserClinicAccess.objects.get_or_create(user=self.u['QUAN_LY'], clinic=self.sg)
        self.s = Supplier.objects.create(name='An Bình')
        self.p = Product.objects.create(name='Tê bôi', unit='Tuýp', pack_unit='Hộp', pack_size=10, track_lot=True, category='vat_tu')
        self.q = Product.objects.create(name='Kem', sell_price=500)
        self.today = timezone.localdate()

    def day(self, n):
        return str(self.today + timedelta(days=n))

    def do(self, role, url, ok=200, method='post', **d):
        r = self.call(role, method, E + url, d or None)
        self.assertEqual(r.status_code, ok, getattr(r, 'data', r))
        return r.data

    def buy(self, *lines, role='THU_NGAN', ok=201, **d):
        return self.do(role, 'docs/', ok, kind='nhap', supplier=self.s.id, payment_status='debt', lines=list(lines), **d)

    def line(self, p=None, qty=10, cost=100, lot='', days=None, **k):
        return {'product': (p or self.q).id, 'qty': qty, 'cost_price': cost, **({'lot': lot, 'expiry': self.day(days)} if lot else {}), **k}

    def qty(self, p=None, clinic=None):
        return stock.on_hand(p or self.q, (clinic or self.clinic).id)

    def same(self):
        """Tồn tổng luôn bằng tổng các lô, sổ kho cộng lại cũng bằng tồn."""
        for p in Product.objects.all():
            self.assertEqual(p.stock, sum(p.lots.values_list('qty', flat=True)))
            self.assertEqual(p.stock, sum(p.movements.values_list('change', flat=True)), p.name)

    # ---- nhập
    def test_receive_pack_lot_gift(self):
        self.assertIn('số lô', str(self.buy(self.line(self.p), ok=400)))
        d = self.buy(self.line(self.p, 2, 1000, 'A1', 200, pack=True), self.line(self.p, 5, 0, 'A1', 200, is_gift=True))
        self.p.refresh_from_db()
        self.assertEqual((self.p.stock, int(self.p.cost_price), d['total']), (25, 80, 2000))           # 2 hộp x 10, tặng 5: 2000 / 25
        self.assertEqual(StockLot.objects.get(product=self.p).qty, 25)
        self.buy(self.line(qty=0), ok=400)
        self.buy(self.line(cost=-1), ok=400)
        self.buy(self.line(), date=self.day(1), ok=400)
        self.assertEqual(self.qty(), 0)
        self.same()

    def test_edit_and_undo_receipt(self):
        d = self.buy(self.line(qty=10, cost=100))
        self.buy(self.line(qty=10, cost=200))
        self.do('THU_NGAN', f"docs/{d['id']}/edit/", 400, supplier=self.s.id, payment_status='debt', lines=[self.line(qty=6, cost=100)])
        r = self.do('THU_NGAN', f"docs/{d['id']}/edit/", supplier=self.s.id, payment_status='debt', why='gõ nhầm', lines=[self.line(qty=6, cost=100), self.line(self.p, 1, 50, 'B', 90)])
        self.q.refresh_from_db()
        self.assertEqual((self.q.stock, int(self.q.cost_price), r['total'], r['edits']), (16, 162, 650, 1))      # (6x100 + 10x200) / 16
        self.assertEqual(self.qty(self.p), 1)
        self.do('THU_NGAN', f"docs/{d['id']}/undo/", 400)
        self.do('THU_NGAN', f"docs/{d['id']}/undo/", reason='nhập trùng')
        self.q.refresh_from_db()
        self.assertEqual((self.q.stock, self.qty(self.p)), (10, 0))
        self.assertAlmostEqual(int(self.q.cost_price), 200, delta=1)                                    # giá vốn làm tròn tới đồng
        self.do('THU_NGAN', f"docs/{d['id']}/undo/", 400, reason='lần nữa')
        self.same()

    def test_receipt_partly_used_cannot_be_undone(self):
        d = self.buy(self.line(qty=10))
        self.do('THU_NGAN', 'docs/', 201, kind='xuat', reason='noi_bo', lines=[self.line(qty=4)])
        self.assertIn('đã dùng', str(self.do('THU_NGAN', f"docs/{d['id']}/undo/", 400, reason='x')))
        self.do('THU_NGAN', f"docs/{d['id']}/edit/", 400, why='x', supplier=self.s.id, payment_status='debt', lines=[self.line(qty=3)])
        self.do('THU_NGAN', f"docs/{d['id']}/edit/", why='x', supplier=self.s.id, payment_status='debt', lines=[self.line(qty=4)])
        self.assertEqual(self.qty(), 0)
        self.same()

    def test_part_payment_on_receipt(self):
        d = {'kind': 'nhap', 'supplier': self.s.id, 'payment_status': 'partial', 'lines': [self.line(qty=10, cost=100)]}
        self.do('THU_NGAN', 'docs/', 400, **d)
        self.do('THU_NGAN', 'docs/', 400, **d, paid=1000)
        self.assertEqual(self.qty(), 0)
        self.do('THU_NGAN', 'docs/', 201, **d, paid=300, pay_method='cash')
        self.assertEqual(self.do('KE_TOAN', 'suppliers/debt/', method='get')[0]['debt'], 700)

    def test_me(self):
        r = self.do('THU_NGAN', 'me/', method='get')
        self.assertEqual(([c['id'] for c in r['clinics']], len(r['all']), r['home']), ([self.clinic.id], 2, self.clinic.id))

    # ---- xuất, lô
    def test_first_expiring_goes_first_and_expired_is_skipped(self):
        self.buy(self.line(self.p, 5, 10, 'MUON', 300), self.line(self.p, 5, 10, 'SOM', 40), self.line(self.p, 5, 10, 'QUA', 1))
        StockLot.objects.filter(code='QUA').update(expiry=self.today - timedelta(days=1))
        r = self.do('THU_NGAN', 'docs/', 201, kind='xuat', reason='phong_lam', lines=[self.line(self.p, 7)])
        self.assertEqual([(x['lot'], x['qty']) for x in r['lines']], [('SOM', 5), ('MUON', 2)])
        self.assertIn('chỉ còn 3', str(self.do('THU_NGAN', 'docs/', 400, kind='xuat', reason='phong_lam', lines=[self.line(self.p, 4)])))
        self.assertEqual(StockEntry.objects.filter(kind='xuat').count(), 1)
        self.do('THU_NGAN', 'docs/', 400, kind='xuat', lines=[self.line(self.p, 1)])                   # thiếu lý do
        n = self.do('THU_NGAN', 'stock/', method='get')
        self.assertEqual((n['numbers']['expired'], n['numbers']['value'] > 0), (1, True))
        self.do('THU_NGAN', f"docs/{r['id']}/undo/", reason='nhầm')
        self.assertEqual(StockLot.objects.get(code='SOM').qty, 5)

    # ---- huỷ, trả
    def test_scrap_needs_approval(self):
        self.buy(self.line(self.p, 5, 10, 'A', 100))
        r = self.do('THU_NGAN', 'docs/', 201, kind='huy', reason='hong', lines=[self.line(self.p, 2)])
        self.assertEqual((r['status'], self.qty(self.p), r['acts']), ('pending', 5, ['withdraw', 'file']))
        self.do('THU_NGAN', f"docs/{r['id']}/approve/", 403)
        self.do('KE_TOAN', f"docs/{r['id']}/approve/", 403)
        todo = self.call('QUAN_LY', 'get', '/api/don/todo/').data
        self.assertIn(r['code'], str(todo))
        self.do('QUAN_LY', f"docs/{r['id']}/reject/", 400)
        self.assertEqual(self.do('QUAN_LY', f"docs/{r['id']}/approve/")['status'], 'done')
        self.assertEqual(self.qty(self.p), 3)
        self.do('QUAN_LY', f"docs/{r['id']}/approve/", 400)
        save_settings(self.u['CHU_DN'], {'stock.approve_out': False})
        self.assertEqual(self.do('THU_NGAN', 'docs/', 201, kind='huy', reason='hong', lines=[self.line(self.p, 1)])['status'], 'done')
        self.assertEqual(self.qty(self.p), 2)
        self.same()

    def test_scrap_takes_expired_first(self):
        self.buy(self.line(self.p, 5, 10, 'A', 100), self.line(self.p, 2, 10, 'CU', 1))
        StockLot.objects.filter(code='CU').update(expiry=self.today - timedelta(days=3))
        save_settings(self.u['CHU_DN'], {'stock.approve_out': False})
        r = self.do('THU_NGAN', 'docs/', 201, kind='huy', reason='het_han', lines=[self.line(self.p, 2)])
        self.assertEqual(r['lines'][0]['lot'], 'CU')

    def test_return_lowers_debt(self):
        self.buy(self.line(qty=10, cost=100))
        self.buy(self.line(qty=10, cost=300))
        r = self.do('THU_NGAN', 'docs/', 201, kind='tra', supplier=self.s.id, reason='loi', lines=[self.line(qty=2)])
        debt = lambda: self.do('KE_TOAN', 'suppliers/debt/', method='get')[0]['debt']
        self.assertEqual(debt(), 4000)
        self.do('QUAN_LY', f"docs/{r['id']}/approve/")
        self.assertEqual((debt(), self.qty()), (3400, 18))                                               # trừ theo giá nhập gần nhất, không theo bình quân
        self.same()

    # ---- chuyển kho
    def test_transfer(self):
        self.buy(self.line(self.p, 10, 50, 'A', 100))
        r = self.do('THU_NGAN', 'docs/', 201, kind='chuyen', to_clinic=self.sg.id, lines=[self.line(self.p, 6)])
        self.assertEqual((r['status'], self.qty(self.p), self.qty(self.p, self.sg)), ('moving', 4, 0))
        self.do('THU_NGAN', f"docs/{r['id']}/receive/", 403)
        i = str(r['lines'][0]['id'])
        self.do('QUAN_LY', f"docs/{r['id']}/receive/", 400, got={i: 5})
        self.do('QUAN_LY', f"docs/{r['id']}/receive/", 400, got={i: 7}, reason='x')
        d = self.do('QUAN_LY', f"docs/{r['id']}/receive/", got={i: 5}, reason='vỡ một')
        self.assertIn('Nhận thiếu Tê bôi 1', d['close_note'])
        self.assertEqual((self.qty(self.p), self.qty(self.p, self.sg)), (4, 5))
        self.same()
        self.do('THU_NGAN', f"docs/{r['id']}/undo/", 403, reason='x')
        self.do('QUAN_LY', f"docs/{r['id']}/undo/", reason='gửi nhầm')
        self.assertEqual((self.qty(self.p), self.qty(self.p, self.sg)), (10, 0))
        self.do('THU_NGAN', 'docs/', 400, kind='chuyen', to_clinic=self.clinic.id, lines=[self.line(self.p, 1)])

    # ---- kiểm kho
    def test_count(self):
        self.buy(self.line(qty=10), self.line(self.p, 4, 50, 'A', 100))
        c = self.do('THU_NGAN', 'counts/', 201, clinic=self.clinic.id)
        self.do('THU_NGAN', 'counts/', 400, clinic=self.clinic.id)
        url = f"counts/{c['id']}/"
        self.assertTrue(all(x['system'] is None for x in c['lines']))
        self.do('THU_NGAN', url + 'send/', 400)
        for x in c['lines']:
            self.do('THU_NGAN', url + 'line/', line=x['id'], counted=8 if x['product'] == self.q.id else 5)
        self.do('THU_NGAN', 'docs/', 201, kind='xuat', reason='noi_bo', lines=[self.line(qty=3)])         # đang đếm vẫn dùng được
        d = self.do('THU_NGAN', url + 'send/')
        self.assertEqual((d['status'], d['wrong'], self.qty()), ('pending', 2, 7))
        self.assertEqual({x['system'] for x in d['lines']}, {10, 4})
        self.do('THU_NGAN', url + 'approve/', 403)
        self.do('QUAN_LY', url + 'reject/', 400)
        self.assertEqual(self.do('QUAN_LY', url + 'reject/', reason='đếm lại kem')['status'], 'recount')
        self.do('THU_NGAN', url + 'send/')
        self.do('QUAN_LY', url + 'approve/')
        self.assertEqual((self.qty(), self.qty(self.p)), (5, 5))                                          # 7 còn lại, trừ phần lệch 2
        self.same()

    # ---- phạm vi, quyền
    def test_cashier_only_sees_own_clinic(self):
        self.do('CHU_DN', 'docs/', 201, kind='nhap', clinic=self.sg.id, supplier=self.s.id, payment_status='debt', lines=[self.line(qty=9)])
        self.assertEqual([r['qty'] for r in self.do('THU_NGAN', 'stock/', method='get')['rows']], [0, 0])
        self.assertEqual((self.do('THU_NGAN', 'docs/', method='get'), self.do('THU_NGAN', 'movements/', method='get')), ([], []))
        self.do('THU_NGAN', f'stock/?clinic={self.sg.id}', 403, method='get')
        self.do('THU_NGAN', f'docs/{StockEntry.objects.get().id}/', 403, method='get')
        self.do('THU_NGAN', 'docs/', 403, kind='xuat', reason='noi_bo', clinic=self.sg.id, lines=[self.line(qty=1)])
        self.do('SALE', 'stock/', 403, method='get')
        self.do('KTV', 'docs/', 403, kind='xuat', reason='noi_bo', lines=[self.line(qty=1)])
        self.do('THU_NGAN', f'products/{self.q.id}/', 403, method='patch', sell_price=1)
        self.assertIsNone(self.do('SALE', f'products/{self.q.id}/', method='get')['cost_price'])
        self.assertEqual(self.do('SALE', f'products/?clinic={self.sg.id}', method='get')['results'][0]['here'], 9)

    def test_cashier_money_is_own_clinic_only(self):
        K = '/api/contracts/'
        a, b = self.sold(), self.sold()
        for c in (a, b):
            self.call('KE_TOAN', 'post', f'{K}{c.id}/approve/')
        Contract.objects.filter(pk=b.pk).update(clinic=self.sg)
        Payment.objects.all().delete()
        pa, pb = (Payment.objects.create(contract=c, total=10, transfer_amount=10, received_by=self.u['SALE'], received_at=self.today) for c in (a, b))
        self.assertEqual([x['id'] for x in self.call('THU_NGAN', 'get', f'{K}payments/pending/').data], [pa.id])
        self.assertEqual(self.call('THU_NGAN', 'post', f'{K}payments/{pb.id}/verify/', {'action': 'confirm'}).status_code, 404)
        self.assertEqual(self.call('THU_NGAN', 'post', f'{K}payments/{pa.id}/verify/', {'action': 'confirm'}).status_code, 200)
        self.assertEqual(self.call('THU_NGAN', 'post', f'{K}{b.id}/payments/', {'cash_amount': 5}).status_code, 404)
        self.assertEqual(self.call('THU_NGAN', 'get', f'{K}cash-book/?clinic_id={self.sg.id}').status_code, 403)
        dep = lambda c: self.call('THU_NGAN', 'post', f'{K}deposits/', {'customer': self.customer.id, 'amount': 5, 'method': 'cash', 'clinic_id': c.id}).status_code
        self.assertEqual((dep(self.sg), dep(self.clinic)), (403, 201))
        self.assertEqual(self.call('THU_NGAN', 'get', f'{K}doanh-thu-chi-tiet/').status_code, 403)
        self.assertEqual({x['id'] for x in self.call('KE_TOAN', 'get', f'{K}payments/pending/').data}, {pb.id})

    # ---- bán hàng
    def test_sale_uses_order_clinic_and_lot(self):
        self.q.track_lot = True
        self.q.save()
        self.buy(self.line(qty=1, lot='A', days=50), self.line(qty=3, lot='B', days=90))
        c = self.sold([{'product_id': self.q.id, 'name': 'Kem', 'qty': 2, 'price': 500}, {'product_id': self.q.id, 'name': 'Kem', 'qty': 5, 'price': 0, 'is_gift': True}])
        self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/')
        c.refresh_from_db()
        self.assertEqual(([i['delivery_status'] for i in c.items], self.qty()), (['da_giao', 'cho_giao'], 2))      # tặng mà thiếu thì chờ giao, không âm kho
        t = self.do('THU_NGAN', f'lots/?product={self.q.id}&lot=A&expiry={self.day(50)}', method='get')
        self.assertEqual((t[0]['change'], t[0]['doc'], t[0]['customer']), (-1, c.contract_no, c.customer.full_name))
        r = self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/cancel/', {'reason': 'x', 'goods_returned': True})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(StockLot.objects.get(code='A').qty, 1)
        self.same()

    # ---- buổi khám
    def visit(self, have=10):
        ServiceMaterial.objects.create(service=self.service, product=self.p, qty=2)
        self.buy(self.line(self.p, have, 50, 'A', 100))
        c = self.sold()
        self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/')
        a = Appointment.objects.create(customer=c.customer, clinic=self.clinic, scheduled_at=timezone.now(), status='in_progress', visit_type='dieu_tri', service=self.service, ktv=self.u['KTV'],
                                       treatment_course_ids=[c.courses.get().id])
        a.services.add(self.service)
        return a

    def leave(self, a):
        r = self.call('LE_TAN', 'post', f'/api/appointments/{a.id}/checkout/', {'done': [self.service.id]})
        self.assertEqual(r.status_code, 200, r.data)

    def test_visit_uses_materials(self):
        a = self.visit()
        V = f'/api/appointments/{a.id}/'
        m = self.call('KTV', 'get', V + 'visit/').data['lines'][0]['materials'][0]
        self.assertEqual((m['plan'], m['qty'], m['have'], m['lot']['code'], 'cost' in m), (2, 2, 10, 'A', False))
        put = lambda role='KTV', **d: self.call(role, 'patch', V + 'materials/', {'service': self.service.id, **d})
        self.assertEqual(put(product=self.p.id, qty=3).status_code, 200)
        self.assertEqual(put(product=self.p.id, qty=-1).status_code, 400)
        self.assertEqual(put('LE_TAN', product=self.p.id, qty=1).status_code, 400)
        self.assertEqual(self.qty(self.p), 10)                                                                # chưa xong buổi thì chưa trừ
        self.leave(a)
        self.assertEqual(self.qty(self.p), 7)
        put(product=self.p.id, qty=1)                                                                          # xong rồi mới nhớ ra: kho đổi phần chênh
        self.assertEqual(self.qty(self.p), 9)
        r = self.call('QUAN_LY', 'patch', f'/api/appointments/{a.id}/', {'status': 'in_progress'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.qty(self.p), 10)
        self.leave(a)
        self.assertEqual(self.qty(self.p), 9)
        self.same()
        x = self.do('KE_TOAN', 'norms/', method='get')['actual'][0]
        self.assertEqual((x['plan'], x['used'], x['visits']), (2, 1, 1))

    def test_visit_short_then_made_up(self):
        a = self.visit(have=1)
        with self.captureOnCommitCallbacks(execute=True):
            self.leave(a)
        self.assertEqual((self.qty(self.p), a.__class__.objects.get(pk=a.pk).status), (0, 'done'))
        self.assertTrue(Notification.objects.filter(recipient=self.u['THU_NGAN'], notif_type='stock_miss').exists())
        s = self.do('THU_NGAN', 'shorts/', method='get')[0]
        self.assertEqual((s['left'], s['have']), (1, 0))
        self.do('THU_NGAN', f"shorts/{s['id']}/", 400)
        self.buy(self.line(self.p, 5, 50, 'B', 200))
        self.do('THU_NGAN', f"shorts/{s['id']}/")
        self.assertEqual((self.qty(self.p), self.do('THU_NGAN', 'shorts/', method='get')), (4, []))
        self.same()

    def test_auto_use_can_be_off(self):
        a = self.visit()
        save_settings(self.u['CHU_DN'], {'stock.auto_use': False})
        self.leave(a)
        self.assertEqual((self.qty(self.p), VisitMaterial.objects.count()), (10, 0))

    def test_norm_edit(self):
        U = f'norms/{self.service.id}/'
        self.do('THU_NGAN', U, 403, method='put', lines=[])
        self.do('KE_TOAN', U, 400, method='put', lines=[{'product': self.p.id, 'qty': 1}, {'product': self.p.id, 'qty': 2}])
        self.do('KE_TOAN', U, method='put', lines=[{'product': self.p.id, 'qty': 3}])
        row = next(x for x in self.do('KE_TOAN', 'norms/', method='get')['rows'] if x['id'] == self.service.id)
        self.assertEqual(row['lines'][0]['qty'], 3)
        self.assertTrue(ActivityLog.objects.filter(action='service.material').exists())

    # ---- mua, báo
    def test_buy_request_then_receive(self):
        r = self.do('THU_NGAN', 'buy/', 201, supplier=self.s.id, amount=900000, lines=[{'product': self.p.id, 'qty': 2, 'pack': True}])
        e = ExpenseRequest.objects.get(pk=r['id'])
        self.assertEqual((e.stock_lines, e.category, e.clinic_id), ([{'product': self.p.id, 'qty': 20}], 'vat_tu', self.clinic.id))
        self.buy(self.line(self.p, 20, 45000, 'A', 100), request=e.id, ok=400)
        ExpenseRequest.objects.filter(pk=e.pk).update(status='da_duyet')
        self.assertEqual(self.do('THU_NGAN', 'buy/', method='get')[0]['lines'][0]['qty'], 20)
        self.buy(self.line(self.p, 20, 45000, 'A', 100), request=e.id)
        self.assertEqual(self.do('THU_NGAN', 'buy/', method='get'), [])

    def test_alerts_once(self):
        self.q.min_by = {str(self.clinic.id): 5}
        self.q.save()
        self.buy(self.line(qty=8), self.line(self.p, 1, 5, 'A', 20))
        n = lambda t: Notification.objects.filter(recipient=self.u['THU_NGAN'], notif_type='stock_low', title__contains=t).count()
        with self.captureOnCommitCallbacks(execute=True):
            for k in (2, 1, 1):
                self.do('THU_NGAN', 'docs/', 201, kind='xuat', reason='noi_bo', lines=[self.line(qty=k)])
        self.assertEqual(n('Kem sắp hết'), 1)
        alerts.run_due(), alerts.run_due()
        self.assertEqual(n('lô A còn 20 ngày'), 1)
        self.assertEqual(self.do('THU_NGAN', 'stock/', method='get')['rows'][0]['low'], [self.clinic.name])

    def test_old_data_goes_to_main_clinic(self):
        a, b = Product.objects.create(name='Cũ', stock=7), Product.objects.create(name='Âm', stock=-2)
        stock.split_old(), stock.split_old()
        b.refresh_from_db()
        self.assertEqual((self.qty(a), b.stock, StockMovement.objects.filter(product=b).count()), (7, 0, 1))

    def test_product_rules(self):
        self.buy(self.line())
        self.do('KE_TOAN', f'products/{self.q.id}/', 400, method='patch', unit='Hộp')
        self.do('KE_TOAN', f'products/{self.q.id}/', 400, method='patch', pack_unit='Hộp', pack_size=1)
        self.do('KE_TOAN', f'products/{self.q.id}/', method='patch', pack_unit='Hộp', pack_size=12, min_by={str(self.clinic.id): 3}, cost_price=1)
        self.q.refresh_from_db()
        self.assertEqual((self.q.pack_size, int(self.q.cost_price)), (12, 100))
        self.do('KE_TOAN', f'products/{self.q.id}/delete/', 400)
        self.do('KE_TOAN', f'products/{self.p.id}/delete/', 204)


for _n in dir(sales.LedgerTests):                     # mượn cách dựng đơn, không chạy lại bài của nó
    if _n.startswith('test_') and _n not in KhoTest.__dict__:
        setattr(KhoTest, _n, None)
