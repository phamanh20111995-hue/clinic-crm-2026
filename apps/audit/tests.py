"""Khoá các lỗi đã sửa ở Đợt 0: trừ buổi, cho khách về, nhật ký sửa tiền, xoá/duyệt HĐ."""
import base64
import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import signing
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Clinic, UserClinicAccess
from apps.appointments.models import Appointment
from apps.contracts.models import Contract, ContractCredit, Deposit, Payment, TreatmentCourse, TuaAllocation
from apps.customers import care
from apps.customers.models import Customer
from apps.integrations.views import TUA_CONFIRM_SALT
from apps.services.models import Service, ServiceCategory

from .models import ActivityLog

User = get_user_model()


class Dot0Tests(APITestCase):
    def setUp(self):
        self.clinic = Clinic.objects.create(name='Cơ sở 1', address='HN', phone='0900000000')
        self.u = {}
        for role in ('LE_TAN', 'QUAN_LY', 'KE_TOAN', 'SALE', 'CSKH', 'KTV', 'BS', 'TELE'):
            user = User.objects.create_user(username=role, email=f'{role}@t.local', password='x', role=role,
                                            home_clinic=self.clinic)
            UserClinicAccess.objects.create(user=user, clinic=self.clinic)
            self.u[role] = user
        self.customer = Customer.objects.create(full_name='Khách A', phone='0911111111', source='zalo', sale=self.u['SALE'])
        cat = ServiceCategory.objects.create(name='Laser', clinic_type='daLieu')
        self.service = Service.objects.create(category=cat, name='Laser', unit_price=100, sessions=1)
        self.n = 0

    # ---- tiện ích
    def call(self, role, method, url, data=None):
        c = APIClient()
        c.force_authenticate(self.u[role])
        return getattr(c, method)(url, data, format='json')

    def course(self, status='approved', so_buoi=1):
        self.n += 1
        contract = Contract.objects.create(contract_no=f'HD-{self.n}', customer=self.customer, clinic=self.clinic,
                                           total_amount=100, final_amount=100, approval_status=status,
                                           created_by=self.u['SALE'])
        return TreatmentCourse.objects.create(contract=contract, customer=self.customer, service=self.service, so_buoi=so_buoi)

    def appt(self, status='in_progress', **kw):
        kw.setdefault('visit_type', 'dieu_tri')
        kw.setdefault('ktv', self.u['KTV'])
        return Appointment.objects.create(customer=self.customer, clinic=self.clinic, service=self.service,
                                          scheduled_at=timezone.now(), status=status, **kw)

    def checkout(self, appt, *courses, role='LE_TAN'):
        return self.call(role, 'post', f'/api/appointments/{appt.id}/checkout/', {'course_ids': [c.id for c in courses]})

    def used(self, course):
        return course.sessions.filter(is_deleted=False).count()

    def assertNothingSaved(self, appt, *courses):
        appt.refresh_from_db()
        self.assertEqual((appt.status, appt.checked_out_at), ('in_progress', None))
        self.assertFalse(TuaAllocation.objects.filter(appointment=appt).exists())
        for c in courses:
            self.assertEqual(self.used(c), 0)

    # ---- trừ buổi
    def test_checkout_ok(self):
        for status in ('approved', 'pending_kt'):
            course, appt = self.course(status, 2), self.appt()
            r = self.checkout(appt, course)
            self.assertEqual((r.status_code, r.data['ghi_buoi'], r.data['status']), (200, 1, 'done'))
            self.assertEqual((self.used(course), course.buoi_con_lai), (1, 1))
            self.assertEqual(TuaAllocation.objects.get(appointment=appt, role='KTV').status, 'cho_xac_nhan')

    def test_checkout_uses_courses_saved_on_appointment(self):
        course = self.course()
        self.checkout(self.appt(treatment_course_ids=[course.id]))
        self.assertEqual(self.used(course), 1)

    def test_unusable_contract_refused(self):
        for status in ('draft', 'rejected'):
            course, appt = self.course(status), self.appt()
            r = self.checkout(appt, course)
            self.assertEqual(r.status_code, 400)
            self.assertIn('HD-', str(r.data['detail']))
            self.assertNothingSaved(appt, course)

    def test_cannot_exceed_bought_sessions(self):
        course = self.course(so_buoi=1)
        self.assertEqual(self.checkout(self.appt(), course).status_code, 200)
        other, appt = self.course(so_buoi=5), self.appt()
        r = self.checkout(appt, other, course)          # 1 gói còn + 1 gói hết -> không gói nào được trừ
        self.assertEqual(r.status_code, 400)
        self.assertIn('đã dùng hết', str(r.data['detail']))
        self.assertNothingSaved(appt, other)
        self.assertEqual(self.used(course), 1)

    def test_double_checkout_counts_once(self):
        course, appt = self.course(so_buoi=5), self.appt()
        self.checkout(appt, course, course)
        self.assertEqual(self.checkout(appt, course).status_code, 400)
        self.assertEqual(self.used(course), 1)

    def test_only_treatment_visit_counts(self):
        course = self.course()
        self.assertEqual(self.checkout(self.appt('consulting', visit_type='tu_van'), course).status_code, 200)
        self.assertEqual(self.used(course), 0)

    def test_treatment_needs_operator(self):
        course, appt = self.course(), self.appt(ktv=None)
        self.assertEqual(self.checkout(appt, course).status_code, 400)
        self.assertNothingSaved(appt, course)

    def test_tua_failure_rolls_back(self):
        course, appt = self.course(), self.appt()
        with mock.patch('apps.contracts.tua_sync.sync_tua_allocations', side_effect=ValueError('hỏng')), \
                self.assertLogs('apps.appointments.flow', 'ERROR'):
            r = self.checkout(appt, course)
        self.assertEqual(r.status_code, 400)
        self.assertIn('tua', str(r.data['detail']))
        self.assertNothingSaved(appt, course)

    def test_message_failure_does_not_block(self):
        with mock.patch('apps.chat.tua_messages.post_tua_message', side_effect=ValueError('hỏng')), \
                self.assertLogs('apps.contracts.tua_sync', 'ERROR'), self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.checkout(self.appt(), self.course()).status_code, 200)

    # ---- đổi trạng thái
    def patch(self, role, appt, **data):
        return self.call(role, 'patch', f'/api/appointments/{appt.id}/', data)

    def test_done_only_via_checkout(self):
        for status in ('pending', 'consulting', 'in_progress'):
            appt = self.appt(status)
            for role in ('LE_TAN', 'QUAN_LY'):
                self.assertEqual(self.patch(role, appt, status='done').status_code, 400)
            appt.refresh_from_db()
            self.assertEqual(appt.status, status)

    def test_normal_moves_still_work(self):
        appt = self.appt('pending')
        for s in ('confirmed', 'waiting_consult', 'consulting', 'waiting_treat', 'in_progress', 'consulting', 'pending'):
            self.assertEqual(self.patch('LE_TAN', appt, status=s).status_code, 200, s)
        for data in ({'status': 'chua_chot', 'cancel_note': 'x'}, {'status': 'pending'},
                     {'status': 'cancelled', 'cancel_reason': 'huy', 'cancel_note': 'x'}):
            self.assertEqual(self.patch('LE_TAN', appt, **data).status_code, 200, data)

    def test_reopen_done(self):
        course, appt = self.course(), self.appt()
        self.checkout(appt, course)
        self.assertEqual(self.patch('LE_TAN', appt, status='in_progress').status_code, 400)
        self.assertEqual(self.patch('LE_TAN', appt, treatment_course_ids=[course.id]).status_code, 200)   # đúng gói vừa trừ, không đổi
        self.assertEqual(self.patch('LE_TAN', appt, treatment_course_ids=[]).status_code, 400)
        self.assertEqual(self.patch('LE_TAN', appt, ktv=self.u['KTV'].id).status_code, 200)
        self.assertEqual(self.used(course), 1)
        self.assertEqual(self.patch('QUAN_LY', appt, status='in_progress').status_code, 200)
        appt.refresh_from_db()
        self.assertEqual((appt.status, appt.checked_out_at, self.used(course)), ('in_progress', None, 0))
        self.assertEqual(ActivityLog.objects.get(action='appointment.reopen').changes, {'status': ['done', 'in_progress']})
        self.assertEqual(self.checkout(appt, course).status_code, 200)
        self.assertEqual(self.used(course), 1)

    def test_confirm_tua_cannot_finish_visit(self):
        course = self.course()
        appt = self.appt(treatment_course_ids=[course.id])
        url = f'/api/appointments/{appt.id}/confirm-tua/'
        self.assertEqual(self.call('LE_TAN', 'post', url).status_code, 400)
        self.checkout(appt)
        self.assertEqual(self.call('LE_TAN', 'post', url).status_code, 200)

    def test_public_zalo_link_cannot_be_forged(self):
        appt = self.appt()
        url = '/api/integrations/zalo/confirm-tua/'
        forged = base64.urlsafe_b64encode(json.dumps({'appt_id': appt.id, 'action': 'tua_confirm'}).encode()).decode()
        good = signing.dumps(appt.id, salt=TUA_CONFIRM_SALT)
        for token, code in ((forged, 400), ('', 400), (good, 400)):      # link thật nhưng buổi chưa xong -> chặn
            self.assertEqual(APIClient().post(url, {'token': token}, format='json').status_code, code)
        appt.refresh_from_db()
        self.assertEqual((appt.status, appt.tua_confirmed), ('in_progress', False))
        self.checkout(appt, self.course())
        self.assertEqual(APIClient().post(url, {'token': good}, format='json').status_code, 200)

    # ---- hợp đồng / gói
    def test_delete_draft_removes_courses(self):
        course = self.course('draft')
        self.assertEqual(self.call('SALE', 'post', f'/api/contracts/{course.contract_id}/delete/').status_code, 200)
        course.refresh_from_db()
        self.assertTrue(course.is_deleted)
        self.assertTrue(ActivityLog.objects.filter(action='contract.delete').exists())

    def test_remaining_ignores_draft_and_rejected(self):
        self.course('draft', 10), self.course('rejected', 10), self.course('approved', 3)
        self.assertEqual(care.get_buoi_con_lai(self.customer), 3)
        r = self.call('LE_TAN', 'get', f'/api/treatment-courses/?customer={self.customer.id}').data
        rows = r['results'] if isinstance(r, dict) else r
        self.assertEqual([c['buoi_con_lai'] for c in rows], [3])

    def test_courses_and_sessions_read_only(self):
        course = self.course()
        self.checkout(self.appt(), course)
        for url in (f'/api/treatment-courses/{course.id}/', f'/api/treatment-sessions/{course.sessions.get().id}/'):
            self.assertEqual(self.call('LE_TAN', 'get', url).status_code, 200)
            for method in ('patch', 'delete'):
                self.assertEqual(self.call('TELE', method, url, {'so_buoi': 99}).status_code, 405)
            self.assertEqual(self.call('BS', 'get', url).status_code, 404)      # khách không có lịch với BS này
        self.assertEqual(self.call('LE_TAN', 'post', '/api/treatment-sessions/', {'course': course.id}).status_code, 405)

    def test_approve_once(self):
        c = self.course('pending_kt').contract
        Contract.objects.filter(pk=c.pk).update(cash_amount=100)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/').status_code, 200)
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/').status_code, 400)
        self.assertEqual((c.payments.count(), ContractCredit.objects.filter(contract=c, role='SALE').count()), (1, 1))

    # ---- nhật ký sửa tiền
    def test_payment_edit_logged(self):
        c = self.course().contract
        p = Payment.objects.create(contract=c, total=80, cash_amount=50, card_amount=30, received_by=self.u['SALE'])
        r = self.call('SALE', 'post', f'/api/contracts/payments/{p.id}/edit/', {'cash_amount': 40, 'transfer_amount': 5})
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertEqual((int(p.total), int(p.card_amount)), (75, 30))      # phần quẹt thẻ không bị rơi
        row = ActivityLog.objects.get(action='payment.edit')
        self.assertEqual(row.changes, {'total': [80, 75], 'cash_amount': [50, 40], 'transfer_amount': [0, 5]})
        self.assertEqual((row.actor, row.clinic), (self.u['SALE'], self.clinic))

    def test_deposit_edit_logged_and_readable_by_management_only(self):
        d = Deposit.objects.create(code='DC-1', customer=self.customer, clinic=self.clinic, amount=100, cash_amount=100,
                                   received_by=self.u['SALE'])
        url = f'/api/contracts/deposits/{d.id}/edit/'
        r = self.call('SALE', 'post', url, {'cash_amount': 70, 'method': 'cash', 'amount': 70})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ActivityLog.objects.get(action='deposit.edit').changes['amount'], [100, 70])
        self.assertEqual(self.call('SALE', 'get', '/api/audit/').status_code, 403)
        r = self.call('QUAN_LY', 'get', f'/api/audit/?target_type=contracts.deposit&target_id={d.id}')
        self.assertEqual((r.status_code, len(r.data['results'] if isinstance(r.data, dict) else r.data)), (200, 1))
        self.assertEqual(self.call('QUAN_LY', 'get', '/api/audit/?from=bay').status_code, 400)
