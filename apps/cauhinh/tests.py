"""Cài đặt: đọc/ghi, phạm vi cơ sở, quyền, danh mục, sinh mã — và từng quy tắc phải thật sự đổi hành vi."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Clinic, UserClinicAccess
from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.contracts.models import Contract, Deposit, Payment, TreatmentCourse
from apps.customers import care
from apps.customers.models import Customer
from apps.services.models import Service, ServiceCategory

from .catalog import KINDS, make_code, seed_catalogs
from .codes import next_code, preview_code
from .models import CatalogItem
from .services import clear_cache, get_setting

User = get_user_model()


class CauHinhTests(APITestCase):
    def setUp(self):
        clear_cache()
        seed_catalogs()
        self.hn = Clinic.objects.create(name='HN', address='HN', phone='1')
        self.sg = Clinic.objects.create(name='SG', address='SG', phone='2')
        self.u = {}
        for role in ('CHU_DN', 'QUAN_LY', 'LE_TAN', 'SALE', 'KTV', 'TELE', 'KE_TOAN'):
            self.u[role] = User.objects.create_user(username=role, email=f'{role}@t.local', password='x', role=role, home_clinic=self.hn)
            UserClinicAccess.objects.create(user=self.u[role], clinic=self.hn)
        self.customer = Customer.objects.create(full_name='A', phone='0911', source='zalo', customer_group='VIP', sale=self.u['SALE'])
        cat = ServiceCategory.objects.create(name='L', clinic_type='daLieu')
        self.service = Service.objects.create(category=cat, name='Laser', unit_price=100, sessions=1)
        self.n = 0

    def tearDown(self):
        clear_cache()

    def call(self, role, method, url, data=None, code=None):
        c = APIClient()
        c.force_authenticate(self.u[role])
        r = getattr(c, method)(f'/api/{url}', data, format='json')
        if code is not None:
            self.assertEqual(r.status_code, code, (role, method, url, getattr(r, 'data', None)))
        return r

    def put(self, clinic=None, role='CHU_DN', code=200, **values):
        return self.call(role, 'patch', 'cauhinh/settings/', {'clinic': clinic, 'values': {k.replace('__', '.'): v for k, v in values.items()}}, code)

    def course(self, status='approved', so_buoi=5):
        self.n += 1
        c = Contract.objects.create(contract_no=f'X-{self.n}', customer=self.customer, clinic=self.hn, total_amount=100, final_amount=100,
                                    approval_status=status, created_by=self.u['SALE'])
        return TreatmentCourse.objects.create(contract=c, customer=self.customer, service=self.service, so_buoi=so_buoi)

    def appt(self, status='in_progress', clinic=None, **kw):
        kw.setdefault('ktv', self.u['KTV'])
        return Appointment.objects.create(customer=self.customer, clinic=clinic or self.hn, scheduled_at=timezone.now(), status=status,
                                          visit_type='dieu_tri', **kw)

    def checkout(self, appt, course):
        return self.call('LE_TAN', 'post', f'appointments/{appt.id}/checkout/', {'course_ids': [course.id]}).status_code

    # ---- kho cài đặt
    def test_layers_and_audit(self):
        k = 'appt.need_operator'
        self.assertIs(get_setting(k, self.hn.id), True)
        self.put(appt__need_operator=False)
        self.assertEqual((get_setting(k, self.hn.id), get_setting(k, self.sg.id)), (False, False))
        self.put(clinic=self.sg.id, appt__need_operator=True)
        self.assertEqual((get_setting(k, self.hn.id), get_setting(k, self.sg.id)), (False, True))
        r = self.call('CHU_DN', 'get', f'cauhinh/settings/?clinic={self.sg.id}', code=200).data[k]
        self.assertEqual((r['value'], r['overridden']), (True, True))
        self.put(clinic=self.sg.id, appt__need_operator=None)
        self.assertIs(get_setting(k, self.sg.id), False)
        self.assertEqual(list(ActivityLog.objects.order_by('id').values_list('action', 'clinic')),
                         [('setting.update', None), ('setting.update', self.sg.id), ('setting.reset', self.sg.id)])
        c = APIClient()
        c.force_authenticate(self.u['CHU_DN'])
        self.assertEqual(c.get('/api/audit/', HTTP_X_ACTIVE_CLINIC=str(self.hn.id)).data['count'], 1)   # thấy thay đổi chung, không thấy của SG
        self.put(appt__need_operator=False)                     # không đổi gì -> không ghi vết
        self.assertEqual(ActivityLog.objects.count(), 3)

    def test_bad_values_save_nothing(self):
        for bad in ({'appt.need_operator': 'co'}, {'care.low_sessions': 99}, {'care.low_sessions': True}, {'khong.co': 1},
                    {'appt.need_operator': False, 'appt.session_usable': 'bua'}):
            self.call('CHU_DN', 'patch', 'cauhinh/settings/', {'values': bad}, 400)
        self.put(clinic=self.hn.id, code=400, care__low_sessions=3)  # chỉ cài chung
        self.assertIs(get_setting('appt.need_operator'), True)
        self.assertFalse(ActivityLog.objects.exists())

    def test_permissions(self):
        for role in ('LE_TAN', 'SALE', 'KTV', 'TELE', 'KE_TOAN'):
            self.assertFalse(self.call(role, 'get', 'cauhinh/bootstrap/', code=200).data['can_edit'])
            self.put(role=role, code=403, appt__need_operator=False)
            for url in ('settings/', 'codes/', 'care-rules/', 'catalog/source/'):
                self.call(role, 'get', f'cauhinh/{url}', code=403)
            self.call(role, 'post', 'cauhinh/catalog/source/', {'name': 'X'}, 403)
        self.put(role='QUAN_LY', clinic=self.hn.id, appt__need_operator=False)
        self.put(role='QUAN_LY', clinic=self.sg.id, code=400, appt__need_operator=False)   # ngoài phạm vi
        self.assertNotIn('code.contract', self.call('SALE', 'get', 'cauhinh/bootstrap/').data['settings'])

    # ---- từng quy tắc đổi hành vi thật
    def test_need_operator(self):
        c = self.course()
        self.assertEqual(self.checkout(self.appt(ktv=None), c), 400)
        self.put(clinic=self.sg.id, appt__need_operator=False)
        self.assertEqual(self.checkout(self.appt(ktv=None), c), 400)        # cơ sở HN vẫn theo luật chung
        self.put(clinic=self.hn.id, appt__need_operator=False)
        self.assertEqual(self.checkout(self.appt(ktv=None), c), 200)

    def test_session_usable(self):
        p, a = self.course('pending_kt'), self.course('approved')
        self.assertEqual(care.get_buoi_con_lai(self.customer), 10)
        self.put(appt__session_usable='approved')
        self.assertEqual((self.checkout(self.appt(), p), self.checkout(self.appt(), a)), (400, 200))
        self.assertEqual(care.get_buoi_con_lai(self.customer), 4)
        self.put(appt__session_usable='approved_paid')
        self.assertEqual(self.checkout(self.appt(), a), 400)
        Payment.objects.create(contract=a.contract, total=60, cash_amount=60)
        self.assertEqual(self.checkout(self.appt(), a), 400)
        Deposit.objects.create(code='D', customer=self.customer, amount=40, status='da_dung', applied_contract=a.contract)
        self.assertEqual(self.checkout(self.appt(), a), 200)

    def test_require_payment(self):
        c = self.course()
        self.put(appt__require_payment=True)
        self.assertEqual(self.checkout(self.appt(), c), 400)
        Payment.objects.create(contract=c.contract, total=10, cash_amount=10)
        self.assertEqual(self.checkout(self.appt(), c), 200)

    def test_walkin_settings(self):
        body = {'customer_id': self.customer.id, 'visit_type': 'tu_van', 'force': True}
        self.assertEqual(self.call('LE_TAN', 'post', 'appointments/walkin/', body, 201).data['appointment']['status'], 'confirmed')
        self.put(appt__walkin_confirmed=False)
        self.assertEqual(self.call('LE_TAN', 'post', 'appointments/walkin/', body, 201).data['appointment']['status'], 'pending')
        booked, t = self.appt('pending'), (timezone.now() + timedelta(days=1)).isoformat()
        url = f'appointments/{booked.id}/'
        self.call('LE_TAN', 'patch', url, {'scheduled_at': t}, 400)
        self.call('LE_TAN', 'patch', url, {'scheduled_at': booked.scheduled_at.isoformat(), 'notes': 'x'}, 200)
        self.call('QUAN_LY', 'patch', url, {'scheduled_at': t}, 200)
        self.put(appt__walkin_edit_only=False)
        self.call('LE_TAN', 'patch', url, {'scheduled_at': (timezone.now() + timedelta(days=2)).isoformat()}, 200)

    def test_end_reasons(self):
        items = {i.kind: i for i in CatalogItem.objects.filter(kind__startswith='end_').order_by('-order')}
        for status, extra, kind in (('cancelled', {'cancel_reason': 'huy'}, 'end_huy'), ('cancelled', {'cancel_reason': 'khong_den'}, 'end_khong_den'),
                                    ('chua_chot', {}, 'end_chua_chot')):
            a = self.appt('consulting')
            url, wrong = f'appointments/{a.id}/', items['end_huy' if kind != 'end_huy' else 'end_chua_chot']
            self.call('LE_TAN', 'patch', url, {'status': status, **extra}, 400)
            self.call('LE_TAN', 'patch', url, {'status': status, **extra, 'end_reason': wrong.id}, 400)
            r = self.call('LE_TAN', 'patch', url, {'status': status, **extra, 'end_reason': items[kind].id}, 200)
            self.assertEqual(r.data['end_reason_name'], items[kind].name)
            r = self.call('LE_TAN', 'patch', url, {'status': 'pending'}, 200)
            self.assertEqual((r.data['end_reason'], r.data['cancel_reason']), (None, ''))
            self.call('LE_TAN', 'patch', url, {'status': status, **extra, 'cancel_note': 'gõ tay'}, 200)
            self.put(**{f'end__require_{kind[4:]}': False})
            self.call('LE_TAN', 'patch', f'appointments/{self.appt("consulting").id}/', {'status': status, **extra}, 200)

    def test_care_rules(self):
        row = {'service': self.service.id, 'care_days': 2, 'rebook_days': 7, 'risk_days': 10}
        self.call('CHU_DN', 'put', 'cauhinh/care-rules/', {**row, 'risk_days': 7}, 400)
        self.call('CHU_DN', 'put', 'cauhinh/care-rules/', row, 200)
        self.assertEqual((care.get_care_rule(self.service), care.get_care_rule()), ((2, 7, 10), (1, 14, 21)))
        self.assertEqual(len(self.call('CHU_DN', 'delete', f'cauhinh/care-rules/?service={self.service.id}', code=200).data), 1)
        self.call('CHU_DN', 'delete', 'cauhinh/care-rules/', code=404)      # không xoá được dòng mặc định
        self.course(so_buoi=3)
        self.assertEqual(care.compute_care_flag(self.customer)['kind'], 'ok')
        self.put(care__low_sessions=3)
        self.assertEqual(care.compute_care_flag(self.customer)['kind'], 'low')

    # ---- danh mục
    def test_source_catalog(self):
        r = self.call('CHU_DN', 'post', 'cauhinh/catalog/source/', {'name': 'Biển quảng cáo'}, 201).data
        self.assertEqual(r['code'], 'bien_quang_cao')
        self.call('CHU_DN', 'post', 'cauhinh/catalog/source/', {'name': 'biển Quảng cáo'}, 400)
        self.call('CHU_DN', 'post', 'cauhinh/catalog/source/', {'name': '  '}, 400)
        url, cus = f"cauhinh/catalog/source/{r['id']}/", f'customers/{self.customer.id}/'
        self.call('CHU_DN', 'patch', cus, {'source': 'bien_quang_cao'}, 200)
        self.call('CHU_DN', 'patch', cus, {'source': 'referral'}, 400)
        self.call('CHU_DN', 'patch', url, {'name': 'Biển đường'}, 200)
        self.assertEqual(self.call('CHU_DN', 'get', cus).data['source_display'], 'Biển đường')
        self.call('CHU_DN', 'delete', url, code=400)                         # đang dùng
        self.call('CHU_DN', 'patch', url, {'is_active': False}, 200)
        self.call('CHU_DN', 'patch', cus, {'full_name': 'B', 'source': 'bien_quang_cao'}, 200)   # giá trị cũ vẫn lưu được
        self.call('CHU_DN', 'patch', cus, {'source': 'zalo'}, 200)
        self.call('CHU_DN', 'patch', cus, {'source': 'bien_quang_cao'}, 400)  # đã ngưng, không chọn mới được
        self.call('CHU_DN', 'delete', url, code=204)
        walkin = CatalogItem.objects.get(kind='source', code='walkin')
        self.call('CHU_DN', 'delete', f'cauhinh/catalog/source/{walkin.id}/', code=400)
        self.call('CHU_DN', 'patch', f'cauhinh/catalog/source/{walkin.id}/', {'is_active': False}, 400)
        self.call('CHU_DN', 'get', 'cauhinh/catalog/bay/', code=400)

    def test_group_rename_follows_customers(self):
        vip = CatalogItem.objects.get(kind='group', name='VIP')
        self.assertEqual(next(x for x in self.call('CHU_DN', 'get', 'cauhinh/catalog/group/').data if x['id'] == vip.id)['used'], 1)
        self.call('CHU_DN', 'patch', f'cauhinh/catalog/group/{vip.id}/', {'name': 'Vàng', 'color': '#ffcc00'}, 200)
        self.call('CHU_DN', 'patch', f'cauhinh/catalog/group/{vip.id}/', {'color': 'do'}, 400)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.customer_group, 'Vàng')
        self.call('CHU_DN', 'patch', f'customers/{self.customer.id}/', {'customer_group': 'Lạ'}, 400)
        self.call('CHU_DN', 'patch', f'customers/{self.customer.id}/', {'customer_group': ''}, 200)

    def test_wait_rule_data(self):
        good = {'from': 'qua_gio', 'minutes': 10, 'level': 'nhay', 'message': 'Gọi khách', 'clinic': self.hn.id}
        self.call('CHU_DN', 'post', 'cauhinh/catalog/wait_rule/', {'name': 'Trễ hẹn', 'data': good}, 201)
        for bad in ({'minutes': 0}, {'from': 'x'}, {'level': 'x'}, {'clinic': 999}, {'minutes': '5'}):
            self.call('CHU_DN', 'post', 'cauhinh/catalog/wait_rule/', {'name': 'Sai', 'data': {**good, **bad}}, 400)
        self.assertEqual(len(self.call('LE_TAN', 'get', 'cauhinh/bootstrap/').data['catalogs']['wait_rule']), 3)

    def test_seed_only_when_empty(self):
        CatalogItem.objects.filter(kind='source', code='tiktok').delete()
        CatalogItem.objects.filter(kind='group').delete()
        seed_catalogs()
        self.assertFalse(CatalogItem.objects.filter(kind='source', code='tiktok').exists())
        self.assertEqual(CatalogItem.objects.filter(kind='group').count(), len(KINDS['group'].seeds))
        self.assertEqual([make_code(x, {'khach_ban'}) for x in ('Khách bận', 'Đường phố!', '???')], ['khach_ban_2', 'duong_pho', 'muc'])

    # ---- sinh mã
    def test_codes_continue_old_data(self):
        y = timezone.localdate().year
        self.assertEqual(preview_code('contract'), f'HĐ-{y}-0001')
        Contract.objects.create(contract_no=f'HĐ-{y}-0041', customer=self.customer, total_amount=1, final_amount=1)
        Contract.objects.create(contract_no='HĐ-2020-0999', customer=self.customer, total_amount=1, final_amount=1)
        self.assertEqual([preview_code('contract'), next_code('contract'), next_code('contract'), preview_code('contract')],
                         [f'HĐ-{y}-00{n}' for n in (42, 42, 43, 44)])
        self.assertEqual((next_code('deposit'), next_code('expense')), ('DC-0001', 'DXC-0001'))
        self.assertEqual(next_code('stock_entry'), f'PN-{timezone.localdate():%Y%m%d}-001')
        self.assertEqual(next_code('contract', day=timezone.localdate() + timedelta(days=366)).split('-')[2], '0001')    # sang năm đếm lại

    def test_code_rule_per_clinic(self):
        rule = {'prefix': 'sg', 'date': 'YYMM', 'reset': 'month', 'digits': 5}
        self.put(clinic=self.sg.id, code__contract=rule)
        self.assertEqual(next_code('contract', self.sg.id), f'SG-{timezone.localdate():%y%m}-00001')
        self.assertTrue(next_code('contract', self.hn.id).startswith('HĐ-'))
        r = next(x for x in self.call('CHU_DN', 'get', 'cauhinh/codes/', code=200).data if x['kind'] == 'contract')
        self.assertEqual([c['name'] for c in r['clinics']], ['SG'])
        for bad in ({'prefix': ''}, {'prefix': 'A B'}, {'digits': 2}, {'date': '', 'reset': 'year'}, {'date': 'YY', 'reset': 'day'}, {'prefix': 'ABCDEF', 'date': 'YYYYMMDD', 'digits': 8}):
            self.put(code=400, code__contract={**rule, **bad})

    def test_real_documents_use_rules(self):
        self.put(code__contract={'prefix': 'RIO', 'date': '', 'reset': 'none', 'digits': 3}, code__deposit={'prefix': 'COC', 'date': 'YY', 'reset': 'year', 'digits': 3})
        body = {'customer': self.customer.id, 'items': [{'service_id': self.service.id, 'name': 'L', 'sessions': 1, 'price': 100}],
                'total_amount': 100, 'final_amount': 100, 'payment_method': 'transfer'}
        self.assertEqual([self.call('SALE', 'post', 'contracts/', body, 201).data['contract_no'] for _ in range(2)], ['RIO-001', 'RIO-002'])
        d = {'customer': self.customer.id, 'amount': 5, 'cash_amount': 5, 'method': 'cash'}
        self.call('SALE', 'post', 'contracts/deposits/', d)
        self.assertEqual(Deposit.objects.get().code, f'COC-{timezone.localdate():%y}-001')


class DanhMucDot5Tests(APITestCase):
    """Loại lượt, trạng thái data, loại chi, bên trả góp, giờ mở cửa: đổi trong Cài đặt là đổi hành vi."""
    setUp, tearDown = CauHinhTests.setUp, CauHinhTests.tearDown

    def api5(self, role='CHU_DN'):
        c = APIClient()
        c.force_authenticate(self.u[role])
        return c

    def add(self, kind, name, **data):
        r = self.api5().post(f'/api/cauhinh/catalog/{kind}/', {'name': name, 'color': '#112233', 'data': data}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def item(self, kind, code):
        return CatalogItem.objects.get(kind=kind, code=code)

    def patch5(self, kind, code, **body):
        return self.api5().patch(f'/api/cauhinh/catalog/{kind}/{self.item(kind, code).id}/', body, format='json')

    def appt5(self, **kw):
        kw = {'customer': self.customer, 'scheduled_at': timezone.now() + timedelta(hours=1), 'clinic': self.hn, 'status': 'confirmed', **kw}
        return Appointment.objects.create(**kw)

    def test_visit_type_treat_flag(self):
        v = self.add('visit_type', 'Chăm sóc da', minutes=45, treat=True)
        a = self.appt5()
        r = self.api5('LE_TAN').post(f'/api/appointments/{a.id}/enqueue/', {'visit_type': v['code']}, format='json')
        self.assertEqual((r.status_code, r.data['status'], r.data['visit_type_display']), (200, 'waiting_treat', 'Chăm sóc da'))
        r = self.api5('LE_TAN').post(f'/api/appointments/{a.id}/assign-room/', {}, format='json')
        self.assertEqual(r.data['status'], 'in_progress')
        b = self.appt5()
        r = self.api5('LE_TAN').post(f'/api/appointments/{b.id}/enqueue/', {'visit_type': 'tai_kham'}, format='json')
        self.assertEqual(r.data['status'], 'waiting_consult')
        self.assertEqual(self.api5('LE_TAN').post(f'/api/appointments/{self.appt5().id}/enqueue/', {'visit_type': 'la'}, format='json').status_code, 400)

    def test_visit_type_sessions(self):
        from apps.contracts.sessions import record_sessions
        contract = Contract.objects.create(contract_no='X1', customer=self.customer, total_amount=1, final_amount=1, payment_method='cash',
                                           approval_status='approved', created_by=self.u['SALE'])
        course = TreatmentCourse.objects.create(contract=contract, customer=self.customer, service=self.service, so_buoi=3)
        a = self.appt5(visit_type='tai_kham', ktv=self.u['KTV'])
        self.assertEqual(record_sessions(a, [course.id]), 0)
        self.assertEqual(self.patch5('visit_type', 'tai_kham', data={'minutes': 30, 'treat': True}).status_code, 200)
        self.assertEqual(record_sessions(a, [course.id]), 1)

    def test_locked_flags_and_disabled(self):
        self.patch5('visit_type', 'dieu_tri', data={'minutes': 90, 'treat': False})
        self.assertEqual(self.item('visit_type', 'dieu_tri').data, {'minutes': 90, 'treat': True})
        self.patch5('lead_status', 'chua_goi', data={'queue': False})
        self.assertTrue(self.item('lead_status', 'chua_goi').data['queue'])
        self.assertEqual(self.patch5('visit_type', 'tu_van', is_active=False).status_code, 400)
        self.assertEqual(self.patch5('visit_type', 'khieu_nai', is_active=False).status_code, 200)
        body = {'customer_id': self.customer.id, 'visit_type': 'khieu_nai', 'force': True}
        self.assertEqual(self.api5('LE_TAN').post('/api/appointments/walkin/', body, format='json').status_code, 400)
        for bad in ({'minutes': 0}, {'minutes': 30, 'treat': 'x'}, {}):
            self.assertEqual(self.patch5('visit_type', 'tai_kham', data=bad).status_code, 400, bad)

    def test_lead_status(self):
        s = self.add('lead_status', 'Hẹn cuối tháng', queue=True)
        Customer.objects.filter(pk=self.customer.pk).update(tele=self.u['TELE'])
        tele = self.api5('TELE')
        nxt = self.api5().post('/api/cauhinh/catalog/call_next/', {'name': 'Hẹn cuối tháng', 'data': {'kind': 'again', 'depts': ['tele'], 'status': s['code']}}, format='json').data
        at = (timezone.now() + timedelta(days=2)).isoformat()
        body = {'customer_id': self.customer.id, 'dept': 'tele', 'result': 'nghe', 'next': nxt['code'], 'again_at': at}
        r = tele.post('/api/calls/', body, format='json')
        self.assertEqual((r.status_code, r.data.get('status')), (201, 'Hẹn cuối tháng'))
        self.assertEqual(tele.post('/api/calls/', {**body, 'next': 'gõ bừa'}, format='json').status_code, 400)
        url = f'/api/customers/{self.customer.id}/'
        self.assertEqual(self.api5().patch(url, {'status': 'gõ bừa'}, format='json').status_code, 400)
        self.assertEqual(self.api5().patch(url, {'status': 'khong_qt'}, format='json').status_code, 200)
        self.assertEqual(self.api5().get('/api/customers/', {'status': 'khong_qt'}).data['count'], 1)

    def test_expense_category(self):
        c = self.add('expense', 'Điện nước')
        body = {'title': 'Tiền điện', 'amount': 500000, 'category': c['code']}
        r = self.api5('KE_TOAN').post('/api/contracts/expenses/', body, format='json')
        self.assertEqual((r.status_code, r.data['category_label']), (201, 'Điện nước'))
        self.assertEqual(self.api5().delete(f"/api/cauhinh/catalog/expense/{c['id']}/").status_code, 400)   # đang dùng
        self.patch5('expense', c['code'], is_active=False)
        self.assertEqual(self.api5('KE_TOAN').post('/api/contracts/expenses/', body, format='json').status_code, 400)
        r = self.api5('KE_TOAN').post(f"/api/contracts/expenses/{r.data['id']}/edit/", {'title': 'Tiền điện T12', 'amount': 500000}, format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_disbursement_date(self):
        from datetime import date
        from apps.contracts.payment_api import _disbursement_date as f
        thu, sat = date(2026, 12, 24), date(2026, 12, 26)
        self.assertEqual(f(thu, 1, (4, 5, 6)), date(2026, 12, 28))
        self.assertEqual(f(sat, 1, (4, 5, 6)), date(2026, 12, 28))
        self.assertEqual(f(thu, 3, (5, 6)), date(2026, 12, 29))
        self.assertEqual(f(thu, 0, ()), thu)

    def test_partner(self):
        from apps.contracts.models import Installment
        from apps.contracts.payment_api import build_installment
        self.add('instal_partner', 'Bên Mới', type='vay_tieu_dung', days=3, skip=[5, 6])
        contract = Contract.objects.create(contract_no='X2', customer=self.customer, total_amount=100, final_amount=100, payment_method='installment',
                                           created_by=self.u['SALE'], installment_info={'provider': 'Bên Mới'})
        pay = Payment.objects.create(contract=contract, installment_amount=100, received_at=timezone.localdate())
        day = timezone.localdate().replace(year=2026, month=12, day=24)
        i = build_installment(pay, {'provider': 'bên mới', 'principal': 100, 'provider_type': 'the_tin_dung'}, day)
        self.assertEqual((i.status, str(i.expected_date)), ('cho_giai_ngan', '2026-12-29'))
        self.assertEqual(build_installment(pay, {'provider': 'VNPAY', 'principal': 100}, day).status, 'da_ve')
        old = build_installment(pay, {'provider': 'Bên lạ', 'principal': 100}, day)
        self.assertEqual(str(old.expected_date), '2026-12-28')
        Installment.objects.filter(pk=i.pk).update(provider='Bên Mới')
        self.patch5('instal_partner', make_code('Bên Mới', set()), name='Bên Đổi Tên')
        contract.refresh_from_db()
        self.assertEqual((Installment.objects.get(pk=i.pk).provider, contract.installment_info['provider']), ('Bên Đổi Tên', 'Bên Đổi Tên'))

    def test_hours(self):
        url = '/api/cauhinh/settings/'
        self.assertEqual(self.api5().patch(url, {'values': {'appt.hours': [8, 21]}, 'clinic': self.sg.id}, format='json').status_code, 200)
        self.assertEqual((get_setting('appt.hours', self.sg.id), get_setting('appt.hours', self.hn.id)), ([8, 21], [7, 20]))
        for bad in ([20, 7], [7], [7, 25], ['7', 20]):
            self.assertEqual(self.api5().patch(url, {'values': {'appt.hours': bad}}, format='json').status_code, 400)


class ThongBaoThanhToanTests(APITestCase):
    setUp, tearDown = CauHinhTests.setUp, CauHinhTests.tearDown
    api5 = DanhMucDot5Tests.api5

    def rules(self, who='CHU_DN', **rules):
        return self.api5(who).patch('/api/cauhinh/settings/', {'values': {'notify.rules': rules}}, format='json')

    def got(self, type_):
        from apps.chat.models import Notification
        return sorted(Notification.objects.filter(notif_type=type_).values_list('recipient__username', flat=True))

    def test_defaults_then_changed(self):
        from apps.chat.notifications import notify_event
        fire = lambda: notify_event('walkin', 'x', people=[self.u['SALE'], None, self.u['SALE']])
        fire()
        self.assertEqual(self.got('walkin_arrived'), ['CHU_DN', 'QUAN_LY', 'SALE'])
        self.assertEqual(self.rules(walkin={'person': False, 'roles': ['LE_TAN', 'SALE']}).status_code, 200)
        fire()
        self.assertEqual(self.got('walkin_arrived'), ['CHU_DN', 'LE_TAN', 'QUAN_LY', 'SALE', 'SALE'])
        self.rules(walkin={'person': False, 'roles': []})
        fire()
        self.assertEqual(len(self.got('walkin_arrived')), 5)

    def test_bad_rules(self):
        self.assertEqual(self.rules(la={'person': True, 'roles': []}).status_code, 400)
        self.assertEqual(self.rules(walkin={'person': True, 'roles': ['X']}).status_code, 400)
        self.assertEqual(self.rules('SALE', walkin={'person': True, 'roles': []}).status_code, 403)

    def test_contract_notice_has_no_money(self):
        from apps.chat.models import Notification
        c = Contract.objects.create(contract_no='N1', customer=self.customer, total_amount=5000000, final_amount=5000000, payment_method='cash',
                                    approval_status='draft', created_by=self.u['SALE'])
        r = self.api5('SALE').post(f'/api/contracts/{c.id}/submit/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        n = Notification.objects.get(notif_type='hd_pending_kt')
        self.assertEqual(n.recipient, self.u['KE_TOAN'])
        self.assertNotIn('5,000', n.body)

    def test_methods(self):
        url = '/api/cauhinh/settings/'
        c = Contract.objects.create(contract_no='M1', customer=self.customer, total_amount=1000, final_amount=1000, payment_method='cash',
                                    approval_status='approved', created_by=self.u['SALE'], clinic=self.hn)
        pay = lambda **kw: self.api5('KE_TOAN').post(f'/api/contracts/{c.id}/payments/', kw, format='json').status_code
        self.assertEqual(self.api5().patch(url, {'values': {'pay.methods': []}}, format='json').status_code, 400)
        self.assertEqual(self.api5().patch(url, {'values': {'pay.methods': ['transfer']}, 'clinic': self.hn.id}, format='json').status_code, 200)
        self.assertEqual(pay(cash_amount=100), 400)
        self.assertEqual(pay(transfer_amount=100), 201)
        body = {'customer': self.customer.id, 'items': [{'service_id': self.service.id, 'sessions': 1}], 'total_amount': 100, 'final_amount': 100}
        self.assertEqual(self.api5('SALE').post('/api/contracts/', {**body, 'payment_method': 'cash'}, format='json').status_code, 400)
        self.assertEqual(self.api5('SALE').post('/api/contracts/', {**body, 'payment_method': 'transfer'}, format='json').status_code, 201)
        dep = {'customer': self.customer.id, 'amount': 50, 'method': 'cash'}
        self.assertEqual(self.api5('SALE').post('/api/contracts/deposits/', dep, format='json').status_code, 400)
        self.assertEqual(self.api5('SALE').post('/api/contracts/deposits/', {**dep, 'method': 'transfer'}, format='json').status_code, 201)

    def test_bank(self):
        save = lambda **v: self.api5().patch('/api/cauhinh/settings/', {'values': {'pay.bank': v}}, format='json').status_code
        self.assertEqual(save(bank='VCB'), 400)
        self.assertEqual(save(bank='VCB', number='01<b>', owner='A'), 400)
        self.assertEqual(save(bank='VCB', number='0123 456', owner='Cong ty A'), 200)
        self.assertEqual(save(), 200)
