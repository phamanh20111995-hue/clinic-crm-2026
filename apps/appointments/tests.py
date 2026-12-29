"""Màn Lịch hẹn: một cửa đổi trạng thái, đặt lịch, xét trùng, sức chứa, giờ trống."""
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Clinic, UserClinicAccess
from apps.attendance.models import LeaveRequest, ShiftAssignment, WorkShift
from apps.audit.models import ActivityLog
from apps.cauhinh.models import Setting
from apps.cauhinh.services import clear_cache
from apps.clinics.models import Machine, Room
from apps.contracts.models import Contract, Payment, TreatmentCourse
from apps.customers.models import Customer, CustomerNote, IntakeForm
from apps.services.models import Service, ServiceCategory

from .models import Appointment

U = get_user_model()
A = '/api/appointments/'


class LichHenTests(APITestCase):
    def setUp(self):
        clear_cache()
        self.addCleanup(clear_cache)
        self.hn, self.sg = Clinic.objects.create(name='RIO HN', code='HN'), Clinic.objects.create(name='RIO SG', code='SG')
        self.u = {}
        for key, role, c in (('lt', 'LE_TAN', self.hn), ('lt2', 'LE_TAN', self.sg), ('ql', 'QUAN_LY', self.hn), ('bs', 'BS', self.hn), ('bs2', 'BS', self.hn),
                             ('ktv', 'KTV', self.hn), ('ktv2', 'KTV', self.hn), ('sale', 'SALE', self.hn), ('cskh', 'CSKH', self.hn), ('kt', 'KE_TOAN', self.hn), ('truc', 'MKT', self.hn)):
            self.u[key] = U.objects.create_user(username=key, email=f'{key}@t.vn', password='x', role=role, home_clinic=c, first_name=key.upper())
            UserClinicAccess.objects.create(user=self.u[key], clinic=c)
        self.tv = Room.objects.create(clinic=self.hn, name='Tư vấn 1', room_type='consultation')
        self.p = Room.objects.create(clinic=self.hn, name='Thủ thuật', room_type='treatment', capacity=2)
        self.co2 = Machine.objects.create(room=self.p, name='CO2')
        cat = ServiceCategory.objects.create(name='Da', clinic_type='daLieu')
        self.seo = Service.objects.create(category=cat, name='Trị sẹo', unit_price=100, minutes=60)
        self.seo.machines.add(self.co2)
        self.nam = Service.objects.create(category=cat, name='Trị nám', unit_price=100, minutes=45)
        self.c = [Customer.objects.create(full_name=f'Khách {i}', phone=f'09000000{i:02}', source='zalo', sale=self.u['sale']) for i in range(6)]
        self.day = timezone.localdate() + timedelta(days=7)

    def at(self, h, m=0, day=None):
        return timezone.make_aware(datetime.combine(day or self.day, time(h, m)))

    def call(self, who, method, url, data=None, clinic=None):
        c = APIClient()
        c.force_authenticate(self.u[who])
        return getattr(c, method)(A + url, data, format='json', **({'HTTP_X_ACTIVE_CLINIC': str(clinic)} if clinic else {}))

    def book(self, who='lt', c=0, h=10, m=0, kind='dieu_tri', **kw):
        body = {'customer': self.c[c].pk, 'visit_type': kind, 'services': [self.seo.pk] if kind == 'dieu_tri' else [], **kw}
        if not body.get('now'):
            body.setdefault('scheduled_at', self.at(h, m).isoformat())
        return self.call(who, 'post', 'book/', body)

    def put(self, **kw):
        for k, v in kw.items():
            Setting.objects.update_or_create(key='appt.' + k, clinic=None, defaults={'value': v})
        clear_cache()

    def course(self, c=0, n=5):
        k = Contract.objects.create(contract_no=f'HD-{Contract.objects.count()}', customer=self.c[c], clinic=self.hn, total_amount=100, final_amount=100, approval_status='approved', created_by=self.u['sale'])
        return TreatmentCourse.objects.create(contract=k, customer=self.c[c], service=self.seo, so_buoi=n)

    def kinds(self, r):
        return [w['kind'] for w in r.data['warnings']]

    # ---- đặt lịch
    def test_book(self):
        r = self.book(ktv=self.u['ktv'].pk, treatment_room=self.p.pk, machines=[self.co2.pk])
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data['status'], r.data['minutes'], r.data['service_name'], r.data['clinic'], r.data['warnings']), ('pending', 60, 'Trị sẹo', self.hn.pk, []))
        self.assertEqual(r.data['code'], f'LH-{r.data["id"]}')
        self.assertTrue(ActivityLog.objects.filter(action='appointment.create', target_id=r.data['id']).exists())
        self.assertEqual(self.book(services=[self.seo.pk, self.nam.pk], h=14, c=1).data['minutes'], 105)
        self.assertEqual(self.book(minutes=20, h=16, c=2).data['minutes'], 20)
        self.assertEqual(self.book('ktv').status_code, 403)
        self.assertEqual(self.book(scheduled_at=self.at(10, day=timezone.localdate() - timedelta(days=1)).isoformat()).status_code, 400)
        self.assertEqual(self.book(scheduled_at=None).status_code, 400)

    def test_book_checks_owner_and_course(self):
        Customer.objects.filter(pk=self.c[1].pk).update(sale=None)
        self.assertEqual(self.book('sale', c=1).status_code, 403)
        self.assertEqual(self.book('sale', c=0).status_code, 201)
        self.assertEqual(self.book(c=2, treatment_course_ids=[self.course(0).pk]).status_code, 400)

    def test_at_desk(self):
        r = self.book(now=True)
        self.assertEqual((r.status_code, r.data['status'], r.data['is_walkin']), (201, 'waiting_treat', True), r.data)
        self.assertIsNotNone(r.data['arrived_at'])
        self.assertEqual(self.book(c=1, now=True, kind='tu_van').data['status'], 'waiting_consult')
        self.assertEqual(self.book('cskh', c=2, now=True).status_code, 403)

    def test_receptionist_can_move_own_booking_only(self):
        mine, theirs = self.book().data['id'], self.book('cskh', c=1, h=14).data['id']
        new = {'scheduled_at': self.at(17).isoformat()}
        self.assertEqual(self.call('lt', 'patch', f'{mine}/', new).status_code, 200)
        self.assertEqual(self.call('lt', 'patch', f'{theirs}/', new).status_code, 400)
        self.assertEqual(self.call('cskh', 'patch', f'{theirs}/', new).status_code, 200)

    # ---- trùng
    def test_conflicts(self):
        self.book(ktv=self.u['ktv'].pk, bs_dieu_tri=self.u['bs'].pk, treatment_room=self.p.pk, machines=[self.co2.pk])
        r = self.book(c=1, h=10, m=30, ktv=self.u['ktv'].pk, treatment_room=self.p.pk, machines=[self.co2.pk])
        self.assertEqual((r.status_code, sorted(self.kinds(r))), (201, ['machine', 'person']), r.data)     # phòng 2 giường nên còn chỗ
        self.assertIn('10:00 đến 11:00', str(r.data['warnings']))
        r = self.book(c=2, h=10, m=45, treatment_room=self.p.pk, services=[self.nam.pk])
        self.assertEqual(sorted(self.kinds(r)), ['full', 'room'])
        self.assertEqual(self.kinds(self.book(c=3, h=12, ktv=self.u['ktv'].pk, treatment_room=self.p.pk)), [])
        self.assertIn('customer', self.kinds(self.book(c=3, h=15)))

    def test_conflict_policy(self):
        self.book(ktv=self.u['ktv'].pk)
        self.put(conflict='block')
        r = self.book(c=1, ktv=self.u['ktv'].pk)
        self.assertEqual((r.status_code, Appointment.objects.count()), (400, 1))
        self.assertTrue(r.data['conflicts'])
        self.put(conflict='manager')
        self.assertEqual(self.book('lt', c=1, ktv=self.u['ktv'].pk).status_code, 400)
        self.assertEqual(self.book('ql', c=1, ktv=self.u['ktv'].pk).status_code, 201)
        free = self.book(c=2, h=15).data['id']
        self.assertEqual(self.call('lt', 'patch', f'{free}/', {'scheduled_at': self.at(10, 15).isoformat(), 'ktv': self.u['ktv'].pk}).status_code, 400)
        self.assertEqual(timezone.localtime(Appointment.objects.get(pk=free).scheduled_at).hour, 15)

    def test_leave_hours_closed(self):
        LeaveRequest.objects.create(user=self.u['ktv'], start_date=self.day, end_date=self.day, leave_type='annual', reason='x', status='approved')
        self.assertEqual(self.kinds(self.book(ktv=self.u['ktv'].pk)), ['off'])
        self.assertEqual(self.kinds(self.book(c=1, h=6)), ['hours'])
        self.put(week={str(self.day.weekday()): None})
        self.assertEqual(self.kinds(self.book(c=2, h=14)), ['closed'])
        self.put(week={str(self.day.weekday()): ['13:00', '18:00']})
        self.assertEqual((self.kinds(self.book(c=3, h=16)), self.kinds(self.book(c=4, h=9))), ([], ['hours']))

    def test_other_clinic_name_hidden(self):
        Appointment.objects.create(customer=self.c[5], clinic=self.sg, scheduled_at=self.at(10), visit_type='dieu_tri', ktv=self.u['ktv'])
        r = self.book(ktv=self.u['ktv'].pk)
        self.assertEqual(self.kinds(r), ['person'])
        self.assertNotIn('Khách 5', str(r.data['warnings']))

    # ---- sức chứa
    def cap(self, h=10, **kw):
        return self.call('lt', 'post', 'check/', {'scheduled_at': self.at(h).isoformat(), 'visit_type': 'dieu_tri', 'services': [self.seo.pk], **kw}).data['capacity']

    def test_capacity(self):
        self.assertEqual((self.cap()['dang'], self.cap()['nhan']), (0, 2))
        shift = WorkShift.objects.create(name='sang', start_time=time(8), end_time=time(12))
        ShiftAssignment.objects.create(user=self.u['ktv'], clinic=self.hn, shift=shift, date=self.day, status='approved')
        self.assertEqual((self.cap()['nhan'], self.cap(h=14)['nhan']), (1, 0))          # chỉ một KTV trực sáng, chiều không ai
        self.put(overbook=50)
        ShiftAssignment.objects.create(user=self.u['ktv2'], clinic=self.hn, shift=shift, date=self.day, status='approved')
        self.assertEqual(self.cap()['nhan'], 3)
        self.put(capacity='fixed', capacity_fixed=1)
        self.book()
        self.assertEqual((self.cap()['dang'], self.cap()['nhan']), (1, 1))
        self.assertEqual(self.kinds(self.book(c=1, h=10, m=30)), ['full'])
        self.put(capacity='none')
        self.assertIsNone(self.cap())

    def test_capacity_counts_time_not_start(self):
        for i, h in enumerate((9, 10)):                                  # 9:00-10:00 và 10:00-11:00 không chồng nhau
            self.book(c=i, h=h)
        r = self.call('lt', 'post', 'check/', {'scheduled_at': self.at(9, 30).isoformat(), 'visit_type': 'dieu_tri', 'services': [self.seo.pk]})
        self.assertEqual(r.data['capacity']['dang'], 1)

    def test_check_reports_upcoming_and_end(self):
        x = self.book('cskh').data['id']
        r = self.call('lt', 'post', 'check/', {'customer': self.c[0].pk, 'scheduled_at': self.at(10, day=self.day + timedelta(days=2)).isoformat(), 'visit_type': 'dieu_tri', 'services': [self.nam.pk]})
        self.assertEqual((r.data['upcoming']['id'], r.data['upcoming']['by'], r.data['minutes'], r.data['conflicts']), (x, self.u['cskh'].display_name, 45, []))
        self.assertEqual(self.call('lt', 'post', 'check/', {'id': x, 'customer': self.c[0].pk, 'scheduled_at': self.at(10).isoformat(), 'visit_type': 'dieu_tri'}).data['conflicts'], [])
        self.assertEqual(self.call('truc', 'post', 'check/', {}).status_code, 403)

    def test_customer_panel(self):
        k = self.course()
        self.book()
        r = self.call('lt', 'get', f'customer/{self.c[0].pk}/')
        self.assertEqual((r.data['courses'][0]['id'], r.data['courses'][0]['left'], len(r.data['history'])), (k.pk, 5, 1))
        self.assertIn('debt', r.data)
        self.assertEqual([x['id'] for x in self.call('lt', 'get', 'customers/?q=khách').data['results']], [self.c[0].pk])       # lễ tân: khách đã từng có lịch hoặc gói
        Customer.objects.filter(pk=self.c[1].pk).update(sale=None)
        self.assertEqual(len(self.call('sale', 'get', 'customers/?q=khách').data['results']), 5)
        self.assertEqual(self.call('sale', 'get', f'customer/{self.c[1].pk}/').status_code, 404)
        self.assertEqual(self.call('truc', 'get', 'customers/?q=khách').status_code, 403)

    def test_slots(self):
        self.book(ktv=self.u['ktv'].pk)
        r = self.call('lt', 'post', 'slots/', {'scheduled_at': self.at(10).isoformat(), 'visit_type': 'dieu_tri', 'services': [self.seo.pk], 'ktv': self.u['ktv'].pk})
        d = r.data['days'][0]
        self.assertEqual((len(r.data['days']), d['date']), (7, str(self.day)))
        self.assertIn('09:00', d['times'])
        self.assertIn('11:00', d['times'])
        self.assertFalse({'09:30', '10:00', '10:30', '19:30'} & set(d['times']))
        self.put(week={str(self.day.weekday()): None})
        d = self.call('lt', 'post', 'slots/', {'scheduled_at': self.at(10).isoformat(), 'visit_type': 'dieu_tri'}).data['days'][0]
        self.assertEqual((d['times'], d['why']), ([], 'Không nhận lịch'))

    # ---- một cửa trạng thái
    def test_flow(self):
        x = self.book(now=False, kind='tu_van', services=[]).data['id']
        r = self.call('lt', 'post', f'{x}/checkin/', {'queue': True})
        self.assertEqual((r.data['status'], r.data['notes']), ('waiting_consult', ''))
        self.assertEqual(self.call('lt', 'patch', f'{x}/', {'status': 'consulting', 'room': self.tv.pk, 'doctor': self.u['bs'].pk}).data['status'], 'consulting')
        self.assertIsNotNone(Appointment.objects.get(pk=x).started_at)
        r = self.call('lt', 'post', f'{x}/to-treatment/')
        self.assertEqual((r.data['status'], r.data['room'], r.data['visit_type']), ('waiting_treat', self.tv.pk, 'dieu_tri'))
        self.call('lt', 'patch', f'{x}/', {'status': 'in_progress', 'treatment_room': self.p.pk, 'ktv': self.u['ktv'].pk, 'machines': [self.co2.pk]})
        self.assertEqual(self.call('lt', 'patch', f'{x}/', {'status': 'pending'}).data['arrived_at'], None)
        self.assertGreaterEqual(ActivityLog.objects.filter(action='appointment.status', target_id=x).count(), 5)

    def test_checkout_needs_reason(self):
        k = self.course()
        x = Appointment.objects.create(customer=self.c[0], clinic=self.hn, scheduled_at=timezone.now(), visit_type='dieu_tri', status='in_progress', ktv=self.u['ktv'])
        r = self.call('lt', 'post', f'{x.pk}/checkout/', {})
        self.assertEqual((r.status_code, bool(r.data.get('need_reason'))), (400, True))
        self.assertEqual(self.call('lt', 'post', f'{x.pk}/checkout/', {'no_session_reason': '  '}).status_code, 400)
        r = self.call('lt', 'post', f'{x.pk}/checkout/', {'no_session_reason': 'Làm bù'})
        self.assertEqual((r.status_code, r.data['no_session_reason'], r.data['ghi_buoi']), (200, 'Làm bù', 0))
        self.assertIn('không trừ buổi: Làm bù', ActivityLog.objects.filter(action='appointment.status', target_id=x.pk).last().summary)
        self.call('ql', 'patch', f'{x.pk}/', {'status': 'in_progress'})
        r = self.call('lt', 'post', f'{x.pk}/checkout/', {'course_ids': [k.pk]})
        self.assertEqual((r.data['ghi_buoi'], r.data['no_session_reason'], r.data['course_progress'][0]['used']), (1, '', 1))
        self.put(session_reason=False)
        y = Appointment.objects.create(customer=self.c[1], clinic=self.hn, scheduled_at=timezone.now(), visit_type='dieu_tri', status='in_progress', ktv=self.u['ktv'])
        self.assertEqual(self.call('lt', 'post', f'{y.pk}/checkout/', {}).status_code, 200)

    def test_other_clinic_cannot_act(self):
        x = self.book().data['id']
        for url in ('checkin', 'enqueue', 'assign-room', 'to-treatment', 'checkout', 'confirm-tua'):
            self.assertEqual(self.call('lt2', 'post', f'{x}/{url}/').status_code, 404, url)
        self.assertEqual(self.call('lt2', 'patch', f'{x}/', {'notes': 'x'}).status_code, 404)

    def test_edit_logs_names(self):
        x = self.book().data['id']
        self.call('lt', 'patch', f'{x}/', {'treatment_room': self.p.pk, 'services': [self.nam.pk], 'minutes': 30})
        ch = ActivityLog.objects.filter(action='appointment.edit', target_id=x).last().changes
        self.assertEqual((ch['treatment_room'], ch['services'], ch['minutes']), (['', 'Thủ thuật'], ['Trị sẹo', 'Trị nám'], [60, 30]))
        self.assertEqual(Appointment.objects.get(pk=x).service, self.nam)

    # ---- danh sách
    def test_list(self):
        k = self.course()
        IntakeForm.objects.create(customer=self.c[0], token='t', status='submitted', submitted_at=timezone.now(), expires_at=timezone.now(), answers={'ts_di_ung_te': 'co', 'di_ung': 'tôm'})
        CustomerNote.objects.create(customer=self.c[0], channel='dieu_tri', content='Da khô')
        self.book(treatment_course_ids=[k.pk])
        Payment.objects.create(contract=k.contract, total=500, received_at=self.day)
        r = self.call('lt', 'get', f'today/?date={self.day}')
        x = r.data['results'][0]
        self.assertEqual((x['alerts'], x['last_note'], x['is_new'], x['course_progress'][0]['total']), (['Dị ứng thuốc tê', 'Dị ứng: tôm'], 'Da khô', True, 5))
        self.assertIsNone(r.data['collected'])
        self.assertEqual(self.call('ql', 'get', f'today/?date={self.day}').data['collected'], 500)
        self.assertEqual(self.call('ql', 'get', f'today/?from={self.day}&to={self.day}').data['collected'], 500)
        self.assertEqual(self.call('bs', 'get', f'today/?date={self.day}').data['count'], 0)

    def test_counts(self):
        self.book()
        self.book(c=1, h=14)
        self.assertEqual(self.call('lt', 'get', f'counts/?from={self.day}&to={self.day}').data, {str(self.day): 2})

    def test_list_queries_do_not_grow(self):
        def count():
            from django.db import connection
            from django.test.utils import CaptureQueriesContext
            with CaptureQueriesContext(connection, ) as q:
                self.call('lt', 'get', f'today/?date={self.day}')
            return len(q)
        self.book()
        one = count()
        for i in range(1, 6):
            self.book(c=i, h=10 + i, ktv=self.u['ktv'].pk, treatment_room=self.p.pk, machines=[self.co2.pk])
        self.assertLessEqual(count() - one, 12)

    def test_service_setting(self):
        c = APIClient()
        url = f'/api/services/{self.nam.pk}/booking/'
        c.force_authenticate(self.u['lt'])
        self.assertEqual(c.patch(url, {'minutes': 50}, format='json').status_code, 403)
        c.force_authenticate(self.u['ql'])
        self.assertEqual(c.patch(url, {'minutes': 50, 'machines': [self.co2.pk]}, format='json').status_code, 200)
        self.nam.refresh_from_db()
        self.assertEqual((self.nam.minutes, list(self.nam.machines.all())), (50, [self.co2]))
        self.assertTrue(ActivityLog.objects.filter(action='service.booking').exists())
