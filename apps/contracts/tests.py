"""Dòng đơn hàng, sổ buổi, chi tiết đơn (đợt 2, gói 1)."""
from io import StringIO

from django.core.management import call_command
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import Clinic
from apps.audit.tests import Dot0Tests as _Base
from apps.customers import care
from apps.customers.models import Customer
from apps.inventory.models import Product

from .models import Contract, ContractLine, Payment, SessionEntry, TreatmentSession


class LedgerTests(_Base):
    def make(self, items=None, **kw):
        items = items or [{'service_id': self.service.id, 'name': 'Laser', 'sessions': 3, 'price': 300, 'discount': 30}]
        data = {'customer': self.customer.id, 'items': items, 'total_amount': 270, 'final_amount': 270, 'payment_method': 'cash', **kw}
        return self.call('SALE', 'post', '/api/contracts/', data)

    def sold(self, items=None):
        cid = self.make(items).data['id']
        self.assertEqual(self.call('SALE', 'post', f'/api/contracts/{cid}/submit/').status_code, 200)
        return Contract.objects.get(pk=cid)

    def book(self, course):
        return [(e.kind, e.before, e.change, e.after) for e in course.entries.order_by('id')]

    def test_draft_has_lines_but_no_ledger(self):
        c = Contract.objects.get(pk=self.make().data['id'])
        line = c.lines.get()
        self.assertEqual((line.kind, line.qty, line.amount, line.courses.get().so_buoi), ('service', 3, 270, 3))
        self.assertFalse(SessionEntry.objects.exists())
        items = [{'service_id': self.service.id, 'name': 'Laser', 'sessions': 5, 'price': 500}, {'name': 'Dịch vụ tay', 'sessions': 1, 'price': 50}]
        self.assertEqual(self.call('SALE', 'patch', f'/api/contracts/{c.id}/', {'items': items}).status_code, 200)
        self.assertEqual([(x.name, x.qty) for x in c.lines.all()], [('Laser', 5), ('Dịch vụ tay', 1)])
        self.assertEqual(c.courses.filter(is_deleted=False).get().so_buoi, 5)

    def test_full_life(self):
        c = self.sold()
        course = c.courses.get()
        self.assertEqual(self.book(course), [('mua', 0, 3, 3)])
        self.call('SALE', 'post', f'/api/contracts/{c.id}/submit/')                 # bấm lại lần hai
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/').status_code, 200)
        appt = self.appt()
        self.assertEqual(self.checkout(appt, course).status_code, 200)
        self.assertEqual(self.patch('QUAN_LY', appt, status='in_progress').status_code, 200)
        self.assertEqual(self.checkout(appt, course).status_code, 200)
        self.assertEqual(self.book(course), [('mua', 0, 3, 3), ('dung', 3, -1, 2), ('hoan_buoi', 2, 1, 3), ('dung', 3, -1, 2)])
        self.assertEqual((course.buoi_con_lai, course.so_buoi_da_dung), (2, 1))
        e = course.entries.first()
        self.assertEqual((e.actor, e.session.appointment_id), (self.u['LE_TAN'], appt.id))
        self.assertIn('KTV', e.reason)

    def test_reject_closes_ledger(self):
        c = self.sold()
        r = self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/reject/', {'reason': 'sai giá'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.book(c.courses.get()), [('mua', 0, 3, 3), ('huy', 3, -3, 0)])
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/reject/', {'reason': 'lại'}).status_code, 400)

    def test_ledger_is_append_only(self):
        e = self.sold().courses.get().entries.get()
        e.change = 99
        with self.assertRaises(ValueError):
            e.save()
        with self.assertRaises(ValueError):
            e.delete()

    def test_failed_checkout_writes_nothing(self):
        a, b = self.sold().courses.get(), self.course('approved', 0)
        self.assertEqual(self.checkout(self.appt(), a, b).status_code, 400)
        self.assertEqual(self.book(a), [('mua', 0, 3, 3)])
        self.assertEqual(self.book(b), [])

    def test_unknown_service_refused(self):
        r = self.make([{'service_id': 999, 'name': 'Ma', 'sessions': 3, 'price': 300}])
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Contract.objects.exists())

    def old(self, status='approved', so_buoi=5, used=0, **kw):
        course = self.course(status, so_buoi)
        Contract.objects.filter(pk=course.contract_id).update(items=[
            {'service_id': self.service.id, 'name': 'Laser', 'sessions': so_buoi, 'price': 100},
            {'product_id': 12345, 'name': 'Kem', 'qty': 2, 'price': 0, 'is_gift': True}], **kw)
        for _ in range(used):
            TreatmentSession.objects.create(course=course, date=timezone.localdate(), ktv=self.u['KTV'])
        return course

    def run_cmd(self):
        out = StringIO()
        call_command('nap_so_buoi', stdout=out)
        return out.getvalue()

    def test_old_data_backfill(self):
        a, b, c = self.old(used=2), self.old('rejected'), self.old('draft')
        before = a.buoi_con_lai
        text = self.run_cmd()
        self.assertIn('Tach dong: 3 don. Mo so: 2 goi. Khop 2/2 goi.', text)
        self.assertEqual(self.book(a), [('mua', 0, 5, 5), ('dung', 5, -1, 4), ('dung', 4, -1, 3)])
        self.assertEqual((a.buoi_con_lai, before), (3, 3))
        self.assertEqual(self.book(b), [('mua', 0, 5, 5), ('huy', 5, -5, 0)])
        self.assertEqual(self.book(c), [])
        a.refresh_from_db()
        self.assertEqual([(x.kind, x.product_id, x.is_gift) for x in a.contract.lines.all()], [('service', None, False), ('product', None, True)])
        self.assertEqual(a.line.kind, 'service')
        self.assertIn('Tach dong: 0 don. Mo so: 0 goi. Khop 2/2', self.run_cmd())   # chạy lại không ghi trùng
        self.assertEqual((SessionEntry.objects.count(), ContractLine.objects.count()), (5, 6))

    def test_overused_is_reported_not_hidden(self):
        course = self.old(so_buoi=1, used=3)
        self.assertIn('LECH', self.run_cmd())
        self.assertEqual((course.so_du, course.buoi_con_lai), (-2, 0))

    def test_old_course_opens_itself_on_first_use(self):
        course = self.old(used=1)
        appt = self.appt()
        self.assertEqual(self.checkout(appt, course).status_code, 200)
        self.assertEqual(self.book(course), [('mua', 0, 5, 5), ('dung', 5, -1, 4), ('dung', 4, -1, 3)])
        self.assertEqual(course.entries.aggregate(s=Sum('change'))['s'], 3)
        self.assertEqual(self.patch('QUAN_LY', appt, status='in_progress').status_code, 200)
        self.assertEqual(course.so_du, 4)

    def test_old_pending_reject(self):
        course = self.old('pending_kt', used=1)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{course.contract_id}/reject/', {'reason': 'x'}).status_code, 200)
        self.assertEqual([k for k, *_ in self.book(course)], ['mua', 'dung', 'huy'])
        self.assertEqual(course.so_du, 0)

    def test_order_detail(self):
        c = self.sold()
        Payment.objects.create(contract=c, total=100, cash_amount=100, received_at=timezone.localdate(), received_by=self.u['SALE'])
        self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/')
        d = self.call('SALE', 'get', f'/api/contracts/{c.id}/order/').data
        self.assertEqual((d['lines'][0]['used'], d['lines'][0]['left'], d['con_no'], len(d['payments']), len(d['entries'])), (0, 3, 170, 1, 1))
        what = [h['what'] for h in d['history']]
        self.assertEqual([w.split()[0] for w in what], ['Duyệt', 'Ghi', 'Gửi', 'Tạo'])
        for role in ('TELE', 'KTV', 'LE_TAN'):
            self.assertEqual(self.call(role, 'get', f'/api/contracts/{c.id}/order/').status_code, 404, role)

    def test_entries_scope_and_read_only(self):
        c = self.sold()
        other = Customer.objects.create(full_name='B', phone='0922222222', source='zalo')
        url = '/api/session-entries/'
        rows = lambda r: r.data['results'] if isinstance(r.data, dict) else r.data
        self.assertEqual(len(rows(self.call('LE_TAN', 'get', f'{url}?customer={self.customer.id}'))), 1)
        self.assertEqual(len(rows(self.call('LE_TAN', 'get', f'{url}?customer={other.id}'))), 0)
        self.assertEqual(len(rows(self.call('LE_TAN', 'get', f'{url}?customer=abc'))), 0)
        self.assertEqual(len(rows(self.call('TELE', 'get', url))), 0)                # khách không phải của Tele này
        self.assertEqual(self.call('QUAN_LY', 'post', url, {}).status_code, 405)
        self.assertNotIn('price', rows(self.call('LE_TAN', 'get', f'{url}?contract={c.id}'))[0])

    def test_clinic_follows_visit(self):
        sg = Clinic.objects.create(name='SG', address='b', phone='2')
        appt = self.appt('consulting')
        appt.clinic = sg
        appt.save()
        self.assertEqual(Contract.objects.get(pk=self.make(appointment=appt.id).data['id']).clinic, sg)
        self.assertEqual(Contract.objects.get(pk=self.make().data['id']).clinic, self.clinic)

    def test_gift_sessions_and_products(self):
        p = Product.objects.create(name='Kem', stock=5)
        c = self.sold([{'service_id': self.service.id, 'name': 'Laser', 'sessions': 2, 'price': 270},
                       {'service_id': self.service.id, 'name': 'Tặng', 'sessions': 1, 'price': 0, 'is_gift': True},
                       {'product_id': p.id, 'name': 'Kem', 'qty': 2, 'price': 0, 'is_gift': True}])
        self.assertEqual(sum(x.so_du for x in c.courses.all()), 3)
        self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/')
        d = self.call('SALE', 'get', f'/api/contracts/{c.id}/order/').data['lines']
        self.assertEqual([(x['kind'], x['is_gift'], x['delivery']) for x in d],
                         [('service', False, None), ('service', True, None), ('product', True, 'da_giao')])

    def test_rejected_order_can_be_fixed_and_resent(self):
        c = self.sold()
        self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/reject/', {'reason': 'sai giá'})
        row = [r for r in self.call('SALE', 'get', '/api/contracts/?page_size=100').data['results'] if r['id'] == c.id][0]
        self.assertEqual((row['reject_reason'], row['reject_count'], row['item_names'], row['created_by_role']), ('sai giá', 1, 'Laser', 'SALE'))
        items = [{'service_id': self.service.id, 'name': 'Laser', 'sessions': 4, 'price': 400}]
        self.assertEqual(self.call('SALE', 'patch', f'/api/contracts/{c.id}/', {'items': items, 'final_amount': 400, 'notes': 'mới'}).status_code, 200)
        c.refresh_from_db()
        self.assertEqual((c.approval_status, c.approved_by, c.notes), ('draft', None, 'mới\n[Từ chối: sai giá]'))
        self.assertEqual(self.call('SALE', 'post', f'/api/contracts/{c.id}/submit/').status_code, 200)
        self.assertEqual(self.book(c.courses.get(is_deleted=False)), [('mua', 0, 4, 4)])
        self.assertEqual(self.call('SALE', 'patch', f'/api/contracts/{c.id}/', {'final_amount': 1}).status_code, 400)   # đã gửi: khoá
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/').status_code, 200)
        self.assertEqual(care.get_buoi_con_lai(self.customer), 4)

    def test_rejected_after_use_cannot_be_rewritten(self):
        c = self.sold()
        self.assertEqual(self.checkout(self.appt(), c.courses.get()).status_code, 200)
        self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/reject/', {'reason': 'x'})
        r = self.call('SALE', 'patch', f'/api/contracts/{c.id}/', {'final_amount': 1})
        self.assertEqual(r.status_code, 400)
        self.assertIn('đã làm buổi', str(r.data['detail']))


for _n in dir(_Base):
    if _n.startswith("test_"):
        setattr(LedgerTests, _n, None)
del _Base
