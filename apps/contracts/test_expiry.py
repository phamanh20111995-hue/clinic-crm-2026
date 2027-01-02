"""Hạn dùng gói: chép từ dịch vụ, chặn khi hết hạn, gia hạn có duyệt, nhắc CSKH, giá trị còn lại."""
from datetime import timedelta

from django.utils import timezone

from apps.cauhinh.models import Setting
from apps.cauhinh.services import clear_cache
from apps.customers import calling, care

from .expense_api import _add_months
from .test_actions import ActionTests as _Base


class ExpiryTests(_Base):
    def put(self, key, value):
        Setting.objects.update_or_create(key=key, clinic=None, defaults={'value': value})
        clear_cache()

    def sell(self, months=6, **kw):
        c = self.approved(**kw)
        k = c.courses.get()
        k.service.valid_months = months
        k.service.save()
        k.valid_months, k.expires_on = 0, None
        k.save()
        from . import expiry
        expiry.start(c)
        k.refresh_from_db()
        return k

    def past(self, k, days=5):
        k.expires_on = timezone.localdate() - timedelta(days=days)
        k.save()
        return k

    def rows(self, role):
        return self.call(role, 'get', f'/api/treatment-courses/?customer={self.customer.id}').data['results'][0]

    def extend(self, k, role='SALE', day=None, **kw):
        return self.call(role, 'post', '/api/session-adjustments/', {'course': k.id, 'expires_on': str(day or timezone.localdate() + timedelta(days=60)), 'reason': 'khách đi công tác', **kw})

    def test_service_setting(self):
        k = self.approved().courses.get()
        self.assertEqual((k.valid_months, k.expires_on, k.usable), (0, None, True))                # mặc định không hết hạn
        url = f'/api/services/{k.service_id}/booking/'
        self.assertEqual(self.call('SALE', 'patch', url, {'valid_months': 6}).status_code, 403)
        self.assertEqual(self.call('QUAN_LY', 'patch', url, {'valid_months': 200}).status_code, 400)
        r = self.call('QUAN_LY', 'patch', url, {'valid_months': 6})
        self.assertEqual((r.status_code, r.data['valid_months']), (200, 6))
        new = self.approved().courses.get()
        k.refresh_from_db()
        self.assertEqual((new.valid_months, new.expires_on, k.expires_on), (6, _add_months(timezone.localdate(), 6), None))      # đơn cũ giữ nguyên

    def test_from_first_visit(self):
        self.put('pack.from', 'dau')
        k = self.sell()
        self.assertEqual((k.valid_months, k.expires_on), (6, None))
        a = self.appt()
        self.assertEqual(self.checkout(a, k).status_code, 200)
        k.refresh_from_db()
        self.assertEqual(k.expires_on, _add_months(timezone.localdate(), 6))
        from .sessions import cancel_sessions
        cancel_sessions(a, self.u['QUAN_LY'], 'nhầm')
        k.refresh_from_db()
        self.assertIsNone(k.expires_on)

    def test_block_then_extend(self):
        k = self.past(self.sell())
        self.assertEqual((k.usable, k.buoi_con_lai, k.con_lai), (False, 0, 3))
        r = self.checkout(self.appt(), k)
        self.assertEqual(r.status_code, 400)
        self.assertIn('hết hạn ngày', str(r.data))
        r = self.extend(k)
        self.assertEqual((r.status_code, r.data['status'], r.data['change']), (201, 'pending', 0))
        k.refresh_from_db()
        self.assertTrue(k.expired)                                                                 # chưa duyệt thì chưa đổi
        self.assertEqual(self.act(r.data['id'], 'approve', 'QUAN_LY').status_code, 200)
        k.refresh_from_db()
        self.assertEqual((k.usable, k.buoi_con_lai, self.book(k)[-1]), (True, 3, ('gia_han', 3, 0, 3)))
        self.assertEqual(self.checkout(self.appt(), k).status_code, 200)

    def test_extend_rules(self):
        k = self.past(self.sell())
        self.assertEqual(self.extend(k, 'KTV').status_code, 403)
        self.assertEqual(self.extend(k, day=timezone.localdate() - timedelta(days=1)).status_code, 400)
        self.assertEqual(self.extend(k, reason=' ').status_code, 400)
        self.assertEqual(self.extend(k, expires_on='abc').status_code, 400)
        self.assertEqual(self.extend(k, 'CHU_DN').data['status'], 'approved')                      # chủ doanh nghiệp không cần ai duyệt
        k.refresh_from_db()
        self.assertEqual(self.extend(k, day=k.expires_on).status_code, 400)
        k.expires_on = None
        k.save()
        self.assertEqual(self.extend(k).status_code, 400)

    def test_remind_only(self):
        self.put('pack.expired', 'nhac')
        k = self.past(self.sell())
        self.assertEqual((k.usable, k.buoi_con_lai), (True, 3))
        self.assertEqual(self.checkout(self.appt(), k).status_code, 200)

    def test_booking(self):
        k = self.sell()
        k.expires_on = timezone.localdate() + timedelta(days=10)
        k.save()
        from apps.appointments.serializers import check_expiry
        from rest_framework.exceptions import ValidationError
        check_expiry([k.pk], timezone.now() + timedelta(days=10))
        with self.assertRaises(ValidationError):
            check_expiry([k.pk], timezone.now() + timedelta(days=11))
        d = self.call('QUAN_LY', 'get', f'/api/appointments/customer/{self.customer.id}/').data
        self.assertEqual((len(d['courses']), d['expired']), (1, []))
        self.past(k)
        d = self.call('QUAN_LY', 'get', f'/api/appointments/customer/{self.customer.id}/').data
        self.assertEqual((d['courses'], d['expired'][0]['left']), ([], 3))

    def test_care_call(self):
        k = self.sell()
        flag = lambda: calling.care_of(self.customer)                                              # noqa: E731
        self.assertNotEqual(flag()[0], 'expire')
        k.expires_on = timezone.localdate() + timedelta(days=20)
        k.save()
        self.assertEqual(flag()[0], 'expire')
        self.assertIn('còn 3 buổi', flag()[1])
        self.customer.is_customer = True
        self.customer.save()
        for url in (f'/api/customers/{self.customer.id}/', '/api/customers/', '/api/appointments/'):
            self.assertEqual(self.call('QUAN_LY', 'get', url).status_code, 200)
        self.past(k)
        self.assertIn('đã hết hạn', flag()[1])
        self.past(k, 40)
        self.assertNotEqual(flag()[0], 'expire')                                                   # quá lâu thì thôi nhắc
        self.put('pack.warn', 0)
        self.past(k)
        self.assertNotEqual(flag()[0], 'expire')

    def test_value_and_refund(self):
        k = self.sell()
        whole = int(k.contract.final_amount)
        self.assertEqual(self.rows('QUAN_LY')['value'], whole)
        self.assertEqual(self.checkout(self.appt(), k).status_code, 200)
        self.assertEqual(self.rows('QUAN_LY')['value'], round(whole * 2 / 3))
        self.past(k)
        d = self.rows('QUAN_LY')
        self.assertEqual((d['value'], d['con_lai'], d['buoi_con_lai'], d['expired']), (round(whole * 2 / 3), 2, 0, True))
        self.assertIsNone(self.rows('LE_TAN')['value'])                                            # lễ tân không xem tiền đơn
        from .refunds import refund_block
        self.assertEqual(refund_block(k.contract), '')                                             # hết hạn vẫn lập phiếu hoàn được

    def test_profile_care(self):
        self.sell()
        self.assertEqual(self.call('QUAN_LY', 'get', f'/api/customers/{self.customer.id}/care/').data, {'timeline': None})


for _n in [n for n in dir(_Base) if n.startswith('test_') and n not in ExpiryTests.__dict__]:          # lớp cha chạy ở tệp của nó rồi
    setattr(ExpiryTests, _n, None)
del _Base
