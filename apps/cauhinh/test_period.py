"""Bộ lọc thời gian dùng chung: đúng khoảng, không giấu việc đang chờ."""
from datetime import timedelta

from django.utils import timezone

from apps.appointments.models import Appointment
from apps.attendance.models import LeaveRequest
from apps.audit.tests import Dot0Tests as _Base
from apps.contracts.models import Contract, Deposit, ExpenseRequest
from apps.customers.models import Customer


class PeriodTests(_Base):
    def ago(self, days):
        return timezone.now() - timedelta(days=days)

    def rng(self, a, b):
        t = timezone.localdate()
        return f'from={t - timedelta(days=a)}&to={t - timedelta(days=b)}'

    def ids(self, role, url):
        r = self.call(role, 'get', url)
        self.assertEqual(r.status_code, 200, getattr(r, 'data', None))
        return [x['id'] for x in (r.data['results'] if isinstance(r.data, dict) else r.data)]

    def test_customer_basis(self):
        c = Customer.objects.create(full_name='Cũ', phone='0911')
        Customer.objects.filter(pk=c.pk).update(created_at=self.ago(400))
        for days, st in ((100, 'done'), (10, 'pending')):
            a = Appointment.objects.create(customer=c, status=st, booked_by=self.u['QUAN_LY'], scheduled_at=self.ago(days))
        q = lambda basis, a, b: c.id in self.ids('QUAN_LY', f'/api/customers/?basis={basis}&{self.rng(a, b)}&page_size=500')
        self.assertTrue(q('tao', 405, 395))
        self.assertFalse(q('tao', 50, 0))
        self.assertTrue(q('hen', 12, 8))
        self.assertFalse(q('hen', 60, 30))            # hai lịch nằm hai bên khoảng thì không tính
        self.assertTrue(q('den', 101, 99))
        self.assertFalse(q('den', 12, 8))             # mới hẹn, chưa đến
        a.status = 'cancelled'
        a.save()
        self.assertTrue(q('hen', 101, 99))            # một lịch huỷ không làm mất khách ở lịch khác
        self.assertEqual(self.call('QUAN_LY', 'get', '/api/customers/?basis=tao&from=bay').status_code, 400)

    def test_appointment_range(self):
        c = self.customer
        old = Appointment.objects.create(customer=c, booked_by=self.u['QUAN_LY'], scheduled_at=self.ago(40))
        new = Appointment.objects.create(customer=c, booked_by=self.u['QUAN_LY'], scheduled_at=self.ago(38))
        r = self.call('QUAN_LY', 'get', f'/api/appointments/today/?{self.rng(45, 35)}')
        self.assertEqual(([x['id'] for x in r.data['results']], r.data['count']), ([old.id, new.id], 2))
        self.assertEqual(self.ids('QUAN_LY', f'/api/appointments/today/?{self.rng(39, 35)}'), [new.id])

    def test_waiting_work_is_kept(self):
        me = self.u['QUAN_LY']
        mk = lambda st: ExpenseRequest.objects.create(code=f'X-{st}', title=st, amount=1, status=st, requested_by=me)
        wait, done = mk('cho_duyet'), mk('da_chi')
        ExpenseRequest.objects.update(created_at=self.ago(90))
        self.assertEqual(self.ids('QUAN_LY', f'/api/contracts/expenses/?{self.rng(30, 0)}'), [wait.id])
        self.assertEqual(set(self.ids('QUAN_LY', f'/api/contracts/expenses/?{self.rng(95, 85)}')), {wait.id, done.id})
        self.assertEqual(len(self.ids('QUAN_LY', '/api/contracts/expenses/')), 2)
        kw = {'customer': self.customer, 'amount': 5, 'received_by': me, 'verify_status': 'da_xac_nhan', 'received_at': timezone.localdate() - timedelta(days=90)}
        held = Deposit.objects.create(code='C1', status='giu', **kw)
        Deposit.objects.create(code='C2', status='da_dung', **kw)
        self.assertEqual(self.ids('QUAN_LY', f'/api/contracts/deposits/?{self.rng(30, 0)}'), [held.id])

    def test_contract_and_leave(self):
        k = Contract.objects.create(customer=self.customer, contract_no='K1', total_amount=1, final_amount=1, created_by=self.u['SALE'], approval_status='approved', approved_at=self.ago(5))
        Contract.objects.filter(pk=k.pk).update(created_at=self.ago(60))
        url = '/api/contracts/?page_size=1000&'
        self.assertIn(k.id, self.ids('QUAN_LY', f'{url}basis=approved&{self.rng(10, 0)}'))
        self.assertNotIn(k.id, self.ids('QUAN_LY', f'{url}basis=created&{self.rng(10, 0)}'))
        t = timezone.localdate()
        for i in range(25):
            LeaveRequest.objects.create(user=self.u['SALE'], leave_type='annual', start_date=t - timedelta(days=40), end_date=t - timedelta(days=20), status='approved')
        self.assertEqual(len(self.ids('QUAN_LY', f'/api/attendance/leaves/?page_size=1000&{self.rng(30, 25)}')), 25)      # đơn vắt qua khoảng vẫn tính
        self.assertEqual(self.ids('QUAN_LY', f'/api/attendance/leaves/?page_size=1000&{self.rng(10, 0)}'), [])
