"""BS/KTV: xem hồ sơ + mọi buổi của khách có lịch với mình, không sửa, không thấy tiền."""
import json
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Clinic, User, UserClinicAccess
from apps.appointments.models import Appointment
from apps.contracts.models import Contract, TreatmentCourse
from apps.services.models import Service, ServiceCategory

from .models import Customer, CustomerNote


class ClinicalAccessTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.clinic = Clinic.objects.create(name='Cơ sở 1', address='HN', phone='0900000000')
        cls.u = {}
        for name, role in (('hung', 'BS'), ('lan', 'BS'), ('khac', 'BS'), ('ktv', 'KTV'), ('ql', 'QUAN_LY')):
            cls.u[name] = User.objects.create_user(username=name, email=f'{name}@test.local', password='x', role=role)
            UserClinicAccess.objects.create(user=cls.u[name], clinic=cls.clinic)
        cls.customer = Customer.objects.create(full_name='Khách A', phone='0911111111', source='zalo')
        cls.stranger = Customer.objects.create(full_name='Khách B', phone='0922222222', source='zalo')
        now = timezone.now()

        def appt(customer, days, **who):
            return Appointment.objects.create(customer=customer, clinic=cls.clinic,
                                              scheduled_at=now + timedelta(days=days), **who)
        cls.by_hung = appt(cls.customer, -30, doctor=cls.u['hung'])
        cls.by_lan = appt(cls.customer, 0, bs_dieu_tri=cls.u['lan'], ktv=cls.u['ktv'])
        cls.other = appt(cls.stranger, 0, doctor=cls.u['khac'])
        cls.contract = Contract.objects.create(
            customer=cls.customer, created_by=cls.u['ql'], contract_no='HD-1', final_amount=7654321,
            total_amount=7654321, approval_status='approved')
        category = ServiceCategory.objects.create(name='Laser', clinic_type='daLieu')
        service = Service.objects.create(category=category, name='Laser', unit_price=1000000)
        for c in (cls.customer, cls.stranger):
            TreatmentCourse.objects.create(contract=cls.contract, customer=c, service=service, so_buoi=5)
            CustomerNote.objects.create(customer=c, channel='dieu_tri', content='da đáp ứng tốt')
        CustomerNote.objects.create(customer=cls.customer, channel='khai_thac', content='sale')

    def get(self, who, url, code=200):
        self.client.force_authenticate(self.u[who])
        r = self.client.get(url)
        self.assertEqual(r.status_code, code, (who, url))
        return r.data

    def rows(self, data):
        return data.get('results', data) if isinstance(data, dict) else data

    def test_profile_visible_only_with_appointment(self):
        for who in ('hung', 'lan', 'ktv', 'ql'):
            self.assertEqual(self.get(who, f'/api/customers/{self.customer.id}/')['full_name'], 'Khách A')
        self.get('khac', f'/api/customers/{self.customer.id}/', 404)
        self.get('lan', f'/api/customers/{self.stranger.id}/', 404)

    def test_profile_read_only(self):
        for who in ('lan', 'ktv'):
            self.client.force_authenticate(self.u[who])
            r = self.client.patch(f'/api/customers/{self.customer.id}/', {'full_name': 'X'}, format='json')
            self.assertEqual(r.status_code, 403)
            self.assertEqual([c['id'] for c in self.rows(self.get(who, '/api/customers/'))], [self.customer.id])   # chỉ khách có lịch với mình
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.full_name, 'Khách A')

    def test_all_sessions_visible_but_only_own_editable(self):
        ids = lambda data: {a['id'] for a in self.rows(data)}
        both = {self.by_hung.id, self.by_lan.id}
        self.assertEqual(ids(self.get('lan', f'/api/appointments/?customer_id={self.customer.id}')), both)
        self.assertEqual(ids(self.get('lan', '/api/appointments/')), {self.by_lan.id})
        self.assertEqual(ids(self.get('lan', f'/api/appointments/?customer_id={self.stranger.id}')), set())
        self.get('lan', f'/api/appointments/{self.by_hung.id}/')
        self.get('lan', f'/api/appointments/{self.other.id}/', 404)
        for appt, code in ((self.by_hung, 404), (self.by_lan, 200)):
            r = self.client.patch(f'/api/appointments/{appt.id}/', {'notes': 'x'}, format='json')
            self.assertEqual(r.status_code, code)

    def test_no_money_leaks(self):
        urls = [f'/api/customers/{self.customer.id}/', f'/api/appointments/?customer_id={self.customer.id}',
                '/api/appointments/', '/api/appointments/today/', f'/api/appointments/{self.by_hung.id}/',
                f'/api/contracts/?customer_id={self.customer.id}']
        for who in ('lan', 'ktv'):
            for url in urls:
                self.assertNotIn('7654321', json.dumps(self.get(who, url), default=str), (who, url))
            for url in ('/api/contracts/cong-no/', '/api/contracts/deposits/', '/api/contracts/installments/',
                        f'/api/contracts/deposits/customer-contracts/?customer_id={self.customer.id}',
                        f'/api/contracts/{self.contract.id}/payments/'):
                self.get(who, url, 403)
        r = self.client.patch(f'/api/appointments/{self.by_lan.id}/', {'notes': 'y'}, format='json')
        self.assertNotIn('7654321', json.dumps(r.data, default=str))
        for url in urls[:2] + ['/api/contracts/cong-no/']:
            self.assertIn('7654321', json.dumps(self.get('ql', url), default=str), url)

    def test_notes_and_courses(self):
        notes = self.rows(self.get('lan', '/api/customers/notes/'))
        self.assertEqual([(n['customer'], n['channel']) for n in notes], [(self.customer.id, 'dieu_tri')])
        self.assertEqual([c['customer'] for c in self.rows(self.get('lan', '/api/treatment-courses/'))],
                         [self.customer.id])
        self.assertEqual(len(self.rows(self.get('ql', '/api/treatment-courses/'))), 2)

        def note(customer, appt=None):
            self.client.force_authenticate(self.u['lan'])
            return self.client.post('/api/customers/notes/', {
                'customer': customer.id, 'channel': 'dieu_tri', 'content': 'x',
                'appointment': appt.id if appt else None}, format='json').status_code
        self.assertEqual([note(self.customer), note(self.customer, self.by_lan), note(self.customer, self.by_hung),
                          note(self.stranger)], [201, 201, 403, 403])

    def test_intake(self):
        self.get('lan', f'/api/customers/{self.customer.id}/intake/')
        self.get('lan', f'/api/customers/{self.stranger.id}/intake/', 404)
