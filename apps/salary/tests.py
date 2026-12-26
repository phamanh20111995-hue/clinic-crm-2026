"""Tính lương theo Cài đặt: mức thuế, bảo hiểm theo ngày hiệu lực, đi muộn, công, hoa hồng."""
import datetime as dt
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Clinic
from apps.appointments.models import Appointment
from apps.attendance.models import AttendanceRecord, LeaveRequest, ShiftAssignment, WorkShift
from apps.audit.models import ActivityLog
from apps.cauhinh.services import clear_cache, save_settings
from apps.contracts.models import TuaAllocation
from apps.contracts.tua_sync import sync_tua_allocations
from apps.customers.models import Customer
from apps.services.models import Service, ServiceCategory

from . import rules
from .models import MonthlySalary, SalaryConfig
from .views import _calculate_one

User = get_user_model()
TR = 1_000_000


class SalaryTests(APITestCase):
    def setUp(self):
        clear_cache()
        self.hn = Clinic.objects.create(name='HN', address='HN', phone='1')
        self.u = {r: User.objects.create_user(username=r, email=f'{r}@t.local', password='x', role=r, home_clinic=self.hn)
                  for r in ('CHU_DN', 'KE_TOAN', 'SALE', 'LE_TAN')}
        self.nv = self.u['LE_TAN']
        self.cfg = SalaryConfig.objects.create(user=self.nv, base_salary=26 * TR, dependents=0)

    def tearDown(self):
        clear_cache()

    def api(self, role):
        c = APIClient()
        c.force_authenticate(self.u[role])
        return c

    def set(self, **kw):
        save_settings(self.u['CHU_DN'], {k.replace('__', '.'): v for k, v in kw.items()})

    def calc(self, year=2026, month=8):
        return _calculate_one(self.nv, month, year, overwrite=True)[0]

    def come(self, day, status='on_time', late=0, month=8):
        AttendanceRecord.objects.create(user=self.nv, date=dt.date(2026, month, day), status=status, late_minutes=late)

    def leave(self, day, kind='full_day', to=None, **kw):
        LeaveRequest.objects.create(user=self.nv, start_date=dt.date(2026, 8, day), end_date=dt.date(2026, 8, to or day),
                                    duration_type=kind, status='approved', reason='x', **kw)

    # ---- thuế, bảo hiểm ----
    def test_tax_by_period(self):
        # 30 triệu, 1 phụ thuộc, đã trừ BH 3.150.000 -> 26.850.000
        self.assertEqual(rules.income_tax(26_850_000, 1, 2025, 12)['total'], 967_500)
        self.assertEqual(rules.income_tax(26_850_000, 1, 2026, 1)['total'], 257_500)
        # đủ 5 bậc: 120tr tính thuế = 0,5 + 2 + 6 + 12 + 7
        self.assertEqual(rules.income_tax(135_500_000, 0, 2026, 5)['total'], 27_500_000)
        self.assertEqual(rules.income_tax(15_500_000, 0, 2026, 5)['total'], 0)

    def test_insurance_cap(self):
        self.assertEqual(rules.insurance(30 * TR, 2026, 8)['total'], 3_150_000)
        self.assertEqual(rules.insurance(60 * TR, 2026, 6)['total'], 3_744_000 + 702_000 + 600_000)
        self.assertEqual(rules.insurance(60 * TR, 2026, 7)['total'], 4_048_000 + 759_000 + 600_000)
        self.assertEqual(rules.insurance(200 * TR, 2026, 12)['bhtn'], 1_062_000)
        self.assertEqual(rules.insurance(200 * TR, 2027, 1)['bhtn'], 1_140_000)

    def test_custom_period(self):
        row = {'from': '2027-05', 'self': 20 * TR, 'dependent': 8 * TR, 'brackets': [[None, 10]], 'law': 'NQ mới'}
        self.set(salary__tax=[row])
        self.assertEqual(rules.income_tax(30 * TR, 0, 2027, 5)['total'], TR)
        self.assertEqual(rules.income_tax(30 * TR, 0, 2027, 4)['total'], 950_000)
        r = self.api('CHU_DN').get('/api/salary/rules/', {'salary': '30000000', 'dependents': '1'}).data
        self.assertEqual([p['from'] for p in r['periods']], ['2024-07', '2026-01', '2026-07', '2027-01', '2027-05'])
        self.assertTrue(r['periods'][-1]['tax']['custom'])
        self.assertFalse(r['periods'][-1]['insurance']['custom'])
        self.assertEqual(r['periods'][1]['trial'], {'insurance': 3_150_000, 'taxable': 5_150_000, 'total': 257_500})

    def test_bad_values(self):
        api = self.api('CHU_DN')
        good = {'from': '2027-05', 'self': 1, 'dependent': 1, 'brackets': [[10, 5], [None, 10]]}
        for patch_ in ({'from': '2027-13'}, {'from': 5}, {'self': -1}, {'self': None}, {'brackets': []}, {'brackets': [[10, 5]]},
                       {'brackets': [[10, 5], [5, 6], [None, 7]]}, {'brackets': [[None, 5], [None, 6]]}, {'brackets': [[None, 101]]}):
            with self.subTest(patch_):
                r = api.patch('/api/cauhinh/settings/', {'values': {'salary.tax': [{**good, **patch_}]}}, format='json')
                self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(api.patch('/api/cauhinh/settings/', {'values': {'salary.tax': [good, good]}}, format='json').status_code, 400)
        for key, bad in (('salary.days_off', [0, 1, 2, 3, 4, 5, 6]), ('salary.days_off', [7]), ('salary.late_tiers', [[5, -1], [None, 1]]),
                         ('salary.late_mode', 'x'), ('salary.hours_per_day', 0), ('salary.insurance', [{'from': '2027-01'}])):
            with self.subTest(key):
                self.assertEqual(api.patch('/api/cauhinh/settings/', {'values': {key: bad}}, format='json').status_code, 400)
        self.assertEqual(self.api('KE_TOAN').get('/api/salary/rules/').status_code, 403)

    def test_salary_and_snapshot(self):
        s = self.calc()
        self.assertEqual((s.working_days, float(s.actual_days), int(s.base)), (26, 26, 26 * TR))   # chưa chấm công: đủ lương
        self.assertEqual(int(s.bh_deduct), 2_730_000)
        self.assertEqual(int(s.tncn_deduct), 388_500)
        self.assertEqual(int(s.total), 26 * TR - 2_730_000 - 388_500)
        self.assertEqual((s.calc['tax']['from'], s.calc['insurance']['from']), ('2026-01', '2026-07'))

    def test_approved_month_not_recalculated(self):
        s = self.calc()
        MonthlySalary.objects.filter(pk=s.pk).update(status='approved')
        self.assertIsNone(_calculate_one(self.nv, 8, 2026, overwrite=True)[0])

    # ---- công ----
    def test_leave_without_timekeeping_only_costs_the_leave(self):
        self.leave(3)
        self.leave(4, 'half_morning')
        self.leave(5, 'hourly', start_time=dt.time(8), end_time=dt.time(10))
        self.leave(9)   # Chủ nhật: không phải ngày công, không trừ
        self.assertEqual(float(self.calc().actual_days), 24.25)
        self.set(salary__hours_per_day=4)
        self.assertEqual(float(self.calc().actual_days), 24.0)

    def test_timekeeping(self):
        for d in (3, 4, 5):
            self.come(d)
        self.come(6, 'absent')
        self.come(7, 'absent')
        self.leave(4, 'half_afternoon')
        self.leave(7)
        s = self.calc()
        self.assertEqual((float(s.actual_days), s.absent_days), (2.5, 1))
        self.assertEqual(int(s.base), 2_500_000)

    def test_working_days(self):
        self.set(salary__days_off=[5, 6])
        self.assertEqual(self.calc().working_days, 21)
        shift = WorkShift.objects.create(name='sang', start_time=dt.time(8), end_time=dt.time(12))
        for d, st in ((3, 'approved'), (4, 'approved'), (5, 'rejected'), (6, 'pending')):
            ShiftAssignment.objects.create(user=self.nv, shift=shift, date=dt.date(2026, 8, d), status=st)
        self.assertEqual(self.calc().working_days, 2)

    # ---- đi muộn ----
    def test_late(self):
        self.come(3, 'late', 12)
        self.come(4, 'late', 3)
        self.assertEqual(int(self.calc().deductions), 0)          # mặc định: chỉ người có mức riêng
        self.set(salary__late_mode='all')
        self.assertEqual(int(self.calc().deductions), 25_000 + 350_000 + 15_000)   # từng ngày một
        SalaryConfig.objects.filter(pk=self.cfg.pk).update(late_deduct_per_minute=1000)
        self.nv = User.objects.get(pk=self.nv.pk)
        self.assertEqual(int(self.calc().deductions), 15_000)
        self.set(salary__late_mode='off')
        s = self.calc()
        self.assertEqual((int(s.deductions), s.late_minutes_total), (0, 15))

    # ---- hoa hồng, tua ----
    def test_sale_tua(self):
        cat = ServiceCategory.objects.create(name='L', clinic_type='daLieu')
        svc = Service.objects.create(category=cat, name='Laser', unit_price=100, sessions=1, tua_rate=50_000)
        cus = Customer.objects.create(full_name='A', phone='0911')
        def amount(status):
            a = Appointment.objects.create(customer=cus, clinic=self.hn, service=svc, sale=self.u['SALE'], status=status,
                                           scheduled_at=dt.datetime(2026, 8, 3, 9, tzinfo=dt.timezone.utc))
            sync_tua_allocations(a)
            return int(TuaAllocation.objects.get(appointment=a, role='SALE').amount)
        self.assertEqual(amount('confirmed'), 0)
        self.set(comm__sale_tua=True)
        self.assertEqual(amount('confirmed'), 50_000)

    def test_payslip_notice_has_no_money(self):
        s = self.calc()
        with patch('apps.chat.notifications.send_notification') as send:
            r = self.api('KE_TOAN').post(f'/api/salary/{s.pk}/approve/', {'action': 'approve'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('VN', send.call_args.kwargs['body'])
        self.assertFalse(any(ch.isdigit() for ch in send.call_args.kwargs['body']))

    # ---- ca làm ----
    def test_shifts(self):
        api = self.api('CHU_DN')
        body = {'label': 'Ca gãy', 'start_time': '09:00', 'end_time': '15:30', 'allowed_late_minutes': 10}
        r = api.post('/api/attendance/shifts/', body, format='json')
        self.assertEqual((r.status_code, r.data['name'], r.data['name_display']), (201, 'ca1', 'Ca gãy'))
        url = f"/api/attendance/shifts/{r.data['id']}/"
        self.assertEqual(api.post('/api/attendance/shifts/', body, format='json').status_code, 400)
        self.assertEqual(api.patch(url, {'end_time': '08:00'}, format='json').status_code, 400)
        self.assertEqual(api.patch(url, {'label': ''}, format='json').status_code, 400)
        self.assertEqual(self.api('SALE').patch(url, {'label': 'x'}, format='json').status_code, 403)
        self.assertEqual(api.patch(url, {'end_time': '16:00', 'is_active': False}, format='json').status_code, 200)
        self.assertEqual(ActivityLog.objects.get(action='shift.update').changes['end_time'], ['15:30', '16:00'])
        r = self.api('SALE').post('/api/attendance/shift-assignments/', {'shift': r.data['id'], 'date': '2026-08-03'}, format='json')
        self.assertEqual(r.status_code, 400)
