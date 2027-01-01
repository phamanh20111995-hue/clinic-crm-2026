"""Tắt một quyền là máy chủ chặn đúng việc đó; bật là làm được. Mặc định khớp bảng quyền đã chốt."""
import pathlib

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Clinic, UserClinicAccess
from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.clinics.models import Room
from apps.contracts.models import Contract, Deposit, Payment, TuaAllocation
from apps.customers.models import CallHistory, Customer, CustomerNote
from apps.services.models import Service, ServiceCategory

from .models import RolePermission
from .registry import PERMS, default_perms
from .services import can, clear_cache, role_perms, scope

User = get_user_model()
ALL_ON = {c: 'all' if p.scoped else True for c, p in PERMS.items()}


class Base(APITestCase):
    def setUp(self):
        clear_cache()
        self.addCleanup(clear_cache)
        self.clinic = Clinic.objects.create(name='Cơ sở 1', address='HN', phone='0900000000')
        self.u = {}
        for role in ('CHU_DN', 'QUAN_LY', 'KE_TOAN', 'LE_TAN', 'LEAD_SALE', 'SALE', 'SALE2', 'TELE', 'LEAD_TELE', 'CSKH',
                     'MKT', 'TRUC_PAGE', 'BS', 'KTV'):
            self.u[role] = User.objects.create_user(username=role, email=f'{role}@t.local', password='x',
                                                    role=role.rstrip('2'), home_clinic=self.clinic)
            UserClinicAccess.objects.create(user=self.u[role], clinic=self.clinic)
        self.service = Service.objects.create(category=ServiceCategory.objects.create(name='Laser', clinic_type='daLieu'),
                                              name='Laser', unit_price=100, sessions=1)
        self.customer = Customer.objects.create(full_name='Khách A', phone='0911111111', source='zalo', sale=self.u['SALE'])
        self.other = Customer.objects.create(full_name='Khách B', phone='0922222222', source='zalo', sale=self.u['SALE2'])
        self.contract = self.make_contract(self.customer, 'SALE')
        self.make_contract(self.other, 'SALE2')

    def make_contract(self, customer, by, status='approved'):
        n = Contract.objects.count() + 1
        return Contract.objects.create(contract_no=f'HD-{n}', customer=customer, clinic=self.clinic, total_amount=1000,
                                       final_amount=1000, cash_amount=300, approval_status=status, sale_round='sale',
                                       created_by=self.u[by])

    def appt(self, **kw):
        return Appointment.objects.create(**{'customer': self.customer, 'clinic': self.clinic, 'service': self.service,
                                             'scheduled_at': timezone.now(), 'status': 'pending', **kw})

    def set(self, role, **perms):
        RolePermission.objects.update_or_create(
            role=role, defaults={'perms': {**ALL_ON, **{k.replace('__', '.'): v for k, v in perms.items()}}})
        clear_cache()

    def call(self, who, method, url, data=None):
        c = APIClient()
        c.force_authenticate(self.u[who])
        return getattr(c, method)(url, data, format='json')


class EachPermissionTests(Base):
    """Mỗi dòng: quyền -> thao tác. Người thử có mọi quyền khác, chỉ tắt đúng quyền này."""

    def cases(self):
        a, cust, c = self.appt(), self.customer, self.contract
        inside, done = self.appt(status='in_progress'), self.appt(status='done')
        pay = Payment.objects.create(contract=c, cash_amount=100, received_by=self.u['KE_TOAN'], verify_status='cho_xac_nhan')
        dep = Deposit.objects.create(customer=cust, clinic=self.clinic, amount=50, cash_amount=50, received_by=self.u['KE_TOAN'])
        tua = TuaAllocation.objects.create(appointment=inside, user=self.u['KTV'], role='KTV', amount=90)
        room = Room.objects.create(name='P1', clinic=self.clinic)
        note = CustomerNote.objects.create(customer=cust, channel='noi_bo', content='x', author=self.u['KTV'])
        A, C, K, S = '/api/appointments/', f'/api/customers/{cust.id}/', '/api/contracts/', '/api/salary/'
        return {
            'appointments.create': ('post', A, {}),
            'appointments.update': ('patch', f'{A}{a.id}/', {'notes': 'x'}),
            'appointments.reception': ('post', f'{A}{a.id}/checkin/', {}),
            'appointments.to_treatment': ('post', f'{A}{a.id}/to-treatment/', {}),
            'appointments.checkout': ('post', f'{A}{inside.id}/checkout/', {}),
            'appointments.reopen': ('patch', f'{A}{done.id}/', {'status': 'in_progress'}),
            'appointments.reschedule': ('patch', f'{A}{a.id}/', {'scheduled_at': '2030-01-01T09:00:00+07:00'}),
            'customers.create': ('post', '/api/customers/', {}),
            'customers.update': ('patch', C, {'address': 'HN'}),
            'customers.photos': ('post', f'{C}images/', {}),
            'customers.merge': ('post', f'{C}merge/', {}),
            'assign.sale': ('patch', C, {'sale': self.u['SALE2'].id}),
            'assign.tele': ('patch', C, {'tele': self.u['TELE'].id}),
            'assign.cskh': ('patch', C, {'cskh': self.u['CSKH'].id}),
            'assign.ads': ('patch', C, {'ads': self.u['MKT'].id}),
            'leads.call': ('get', '/api/calls/viec/?dept=tele', None),
            'leads.return': ('get', '/api/calls/return-requests/', None),
            'sale.call': ('get', '/api/calls/viec/?dept=sale', None),
            'care.call': ('get', '/api/calls/viec/?dept=cskh', None),
            'contracts.create': ('post', K, {}),
            'contracts.approve': ('get', f'{K}pending/', None),
            'payments.create': ('post', f'{K}{c.id}/payments/', {}),
            'payments.verify': ('post', f'{K}payments/{pay.id}/verify/', {'action': 'confirm'}),
            'deposits.create': ('post', f'{K}deposits/', {}),
            'deposits.confirm': ('post', f'{K}deposits/{dep.id}/verify/', {'action': 'confirm'}),
            'deposits.manage': ('post', f'{K}deposits/{dep.id}/delete/', {}),
            'cashbook.manage': ('get', f'{K}cash-book/', None),
            'expense.pay': ('post', f'{K}expenses/999/pay/', {}),
            'reports.revenue': ('get', f'{K}doanh-thu-chi-tiet/', None),
            'tua.manage': ('put', f'{S}tua-allocations/{tua.id}/', {}),
            'tua.view_money': ('get', f'{S}service-tua/', None),
            'salary.manage': ('get', f'{S}commission-rates/', None),
            'attendance.manage': ('post', '/api/attendance/shifts/', {}),
            'notes.manage': ('delete', f'/api/customers/notes/{note.id}/', None),
            'charts.manage': ('post', '/api/charts/catalog/zones/', {}),
            'inventory.manage': ('put', '/api/inventory/norms/999/', {}),
            'inventory.read': ('get', '/api/inventory/stock/', None),
            'inventory.stock': ('post', '/api/inventory/docs/', {}),
            'reports.page': ('get', '/api/kpi/truc-page/', None),
            'reports.targets': ('post', '/api/kpi/targets/', {}),
            'users.manage': ('get', '/api/auth/users/', None),
            'branches.manage': ('patch', f'/api/rooms/manage/{room.id}/', {'name': 'P2'}),
            'settings.update': ('get', '/api/cauhinh/codes/', None),
            'mkt.read': ('get', '/api/marketing/tasks/', None),
            'mkt.plan': ('get', '/api/marketing/plans/', None),
            'mkt.cost': ('get', '/api/marketing/costs/', None),
            'mkt.create': ('post', '/api/marketing/tasks/', {}),
            'mkt.request': ('get', '/api/marketing/requests/', None),
            'roles.update': ('get', '/api/quyen/roles/', None),
            'audit.read': ('get', '/api/audit/', None),
            'support.manage': ('get', '/api/support/issues/', None),
            'zalo.logs': ('get', '/api/integrations/zalo/logs/', None),
            'customers.view_debt': ('get', f'{K}cong-no/', None),
            'contracts.read': ('get', f'{K}{c.id}/payments/', None),
            'deposits.read': ('get', f'{K}deposits/', None),
            'customers.read': ('get', C, None),
            'charts.read': ('get', f'/api/charts/customer/{cust.id}/', None),
            'charts.update': ('post', f'/api/charts/customer/{cust.id}/', {}),
        }

    def test_off_blocks_on_allows(self):
        for code, (method, url, data) in self.cases().items():
            with self.subTest(code):
                self.set('MKT', **{code: False})
                r = self.call('MKT', method, url, data)
                blocked = r.status_code in (403, 404) or (r.status_code == 400 and 'quyền' in str(r.data)) or (
                    r.status_code == 400 and code in ('appointments.reopen', 'appointments.reschedule'))
                self.assertTrue(blocked, (r.status_code, r.data))
                self.set('MKT')
                r = self.call('MKT', method, url, data)
                self.assertNotEqual(r.status_code, 403, r.data)
                self.assertNotIn('quyền', str(r.data) if r.status_code >= 400 else '')
                self.assertLess(r.status_code, 500)

    def test_every_permission_is_enforced_somewhere(self):
        """Không khai quyền suông: mỗi mã (trừ quyền mở màn hình) phải được máy chủ kiểm tra."""
        root = pathlib.Path(__file__).resolve().parents[1]
        code = '\n'.join(p.read_text(encoding='utf-8-sig') for p in root.rglob('*.py')
                         if 'test' not in p.name and p.name != 'registry.py')
        for c in PERMS:
            if not c.startswith(('screen.', 'assign.', 'col.')):
                self.assertIn(f"'{c}'", code, c)


class MatrixTests(Base):
    """Bảng quyền đã chốt."""

    def rows(self, r):
        d = r.data
        return d.get('results', d) if isinstance(d, dict) else d

    def test_assign_defaults(self):
        want = {'tele': {'LEAD_TELE', 'QUAN_LY', 'TRUC_PAGE'}, 'sale': {'LEAD_SALE', 'QUAN_LY', 'LE_TAN'},
                'cskh': {'LEAD_CSKH', 'QUAN_LY'}, 'ads': {'LEAD_MKT', 'QUAN_LY', 'TRUC_PAGE'}}
        roles = [r for r, _ in User._meta.get_field('role').choices if r != 'CHU_DN']
        for f, allowed in want.items():
            self.assertEqual({r for r in roles if default_perms(r)[f'assign.{f}']}, allowed, f)
        self.assertEqual({r for r in roles if default_perms(r)['charts.update']}, {'BS', 'SALE', 'LEAD_SALE', 'QUAN_LY'})
        self.assertEqual({r for r in roles if default_perms(r)['screen.customers']}, {'QUAN_LY', 'KE_TOAN'})
        self.assertEqual({r for r in roles if default_perms(r)['tua.view_money']}, {'QUAN_LY', 'KE_TOAN'})

    def money(self, who, cust=None):
        r = self.call(who, 'get', f'/api/customers/{(cust or self.customer).id}/')
        return None if r.status_code == 404 else (r.data['total_paid'] is not None, r.data['total_debt'] is not None)

    def test_customer_money_by_role(self):
        self.appt(ktv=self.u['KTV'], doctor=self.u['BS'])
        for who, want in (('CHU_DN', (True, True)), ('KE_TOAN', (True, True)), ('SALE', (True, True)), ('LEAD_SALE', (True, True)),
                          ('LE_TAN', (False, True)), ('SALE2', None), ('CSKH', (False, False)), ('TRUC_PAGE', (False, False)),
                          ('KTV', (False, False)), ('BS', (False, False))):
            self.assertEqual(self.money(who), want, who)
        lead = self.rows(self.call('SALE', 'get', '/api/customers/'))
        self.assertEqual([c['id'] for c in lead], [self.customer.id])

    def test_stats_hide_money(self):
        for who, seen in (('LE_TAN', False), ('QUAN_LY', True)):
            for url, key in (('page-stats', 'round1_value'), ('customers-stats', 'revenue')):
                self.assertEqual(self.call(who, 'get', f'/api/customers/{url}/').data[key] is not None, seen, (who, url))

    def test_debt_deposit_installment_closed(self):
        K = '/api/contracts/'
        for who in ('TELE', 'MKT', 'TRUC_PAGE', 'BS', 'KTV'):
            for url in ('cong-no/', 'deposits/', 'installments/', f'{self.contract.id}/payments/', 'cash-book/',
                        'bank-settlement/', 'payments/pending/', 'doanh-thu-chi-tiet/'):
                self.assertEqual(self.call(who, 'get', K + url).status_code, 403, (who, url))
            self.assertEqual(self.call(who, 'post', f'{K}deposits/', {'customer': self.customer.id}).status_code, 403, who)
        self.assertEqual(len(self.rows(self.call('SALE', 'get', f'{K}cong-no/'))), 1)
        self.assertEqual(len(self.rows(self.call('KE_TOAN', 'get', f'{K}cong-no/'))), 2)
        self.assertEqual(self.call('SALE2', 'get', f'{K}{self.contract.id}/payments/').status_code, 404)
        self.assertEqual(self.call('LE_TAN', 'get', f'{K}cong-no/').status_code, 200)

    def test_tua_money_only_accounting(self):
        TuaAllocation.objects.create(appointment=self.appt(ktv=self.u['KTV']), user=self.u['KTV'], role='KTV', amount=90)
        for who, seen in (('KTV', False), ('LE_TAN', False), ('KE_TOAN', True)):
            d = self.call(who, 'get', '/api/salary/tua-allocations/').data
            self.assertEqual((d['results'][0]['amount'], d['tong_tua'] is not None), (90 if seen else None, seen), who)

    def test_calls_and_consult_notes_need_permission(self):
        CallHistory.objects.create(customer=self.customer, tele=self.u['TELE'], result='nghe_may', call_number=1)
        self.appt(ktv=self.u['KTV'])
        url = f'/api/customers/{self.customer.id}/'
        self.assertEqual(len(self.call('SALE', 'get', url).data['calls']), 1)
        self.assertEqual(self.call('KTV', 'get', url).data['calls'], [])

    def test_scope_team(self):
        c = Customer.objects.create(full_name='C', phone='0933333333', source='zalo')
        self.set('LEAD_SALE', customers__read='team')
        self.assertEqual({x['id'] for x in self.rows(self.call('LEAD_SALE', 'get', '/api/customers/'))},
                         {self.customer.id, self.other.id, c.id})
        self.set('LEAD_SALE', customers__read='mine')
        self.assertEqual(self.rows(self.call('LEAD_SALE', 'get', '/api/customers/')), [])


class RoleScreenTests(Base):
    def put(self, who, role, **perms):
        return self.call(who, 'put', f'/api/quyen/roles/{role}/', {'perms': {k.replace('__', '.'): v for k, v in perms.items()}})

    def test_save_reset_and_log(self):
        self.assertEqual(self.put('QUAN_LY', 'SALE', customers__create=False).status_code, 200)
        self.assertFalse(can(self.u['SALE'], 'customers.create'))
        self.assertEqual(ActivityLog.objects.get(action='role.update').changes, {'Khách hàng: Tạo': [True, False]})
        self.assertNotIn('customers.create', self.call('SALE', 'get', '/api/cauhinh/bootstrap/').data['perms'])
        self.assertEqual(self.call('QUAN_LY', 'delete', '/api/quyen/roles/SALE/').status_code, 200)
        self.assertEqual(role_perms('SALE'), default_perms('SALE'))

    def test_locks(self):
        self.assertEqual(self.put('CHU_DN', 'CHU_DN', customers__create=False).status_code, 400)
        self.assertEqual(self.put('QUAN_LY', 'QUAN_LY', roles__update=False).status_code, 400)
        self.assertEqual(self.put('QUAN_LY', 'SALE', branches__all=True).status_code, 403)     # Quản lý không có quyền này
        self.assertEqual(self.put('CHU_DN', 'QUAN_LY', roles__update=False).status_code, 200)
        self.assertEqual(self.put('QUAN_LY', 'SALE', customers__create=False).status_code, 403)
        for bad in ({'khong.co': True}, {'customers.read': True}, {'customers.create': 'all'}, {}):
            r = self.call('CHU_DN', 'put', '/api/quyen/roles/SALE/', {'perms': bad})
            self.assertEqual(r.status_code, 200 if bad == {} else 400, bad)
        self.assertEqual(scope(self.u['CHU_DN'], 'branches.all'), True)

    def test_manager_cannot_become_or_touch_owner(self):
        url = lambda r: f"/api/auth/users/{self.u[r].id}/"
        self.assertEqual(self.call('QUAN_LY', 'patch', url('SALE'), {'role': 'CHU_DN'}).status_code, 403)
        self.assertEqual(self.call('QUAN_LY', 'patch', url('CHU_DN'), {'role': 'SALE'}).status_code, 403)
        self.assertEqual(self.call('QUAN_LY', 'delete', url('CHU_DN')).status_code, 403)
        self.assertEqual(self.call('QUAN_LY', 'patch', url('SALE'), {'first_name': 'A'}).status_code, 200)
        self.assertEqual(self.call('CHU_DN', 'patch', url('SALE'), {'role': 'CHU_DN'}).status_code, 200)


class SmokeTests(Base):
    def test_every_list_url_answers_for_every_role(self):
        """Mọi đường dẫn GET không tham số: vai nào gọi cũng không được lỗi máy chủ."""
        from django.urls import get_resolver

        def walk(patterns, prefix=''):
            for p in patterns:
                path = prefix + str(p.pattern)
                if hasattr(p, 'url_patterns'):
                    yield from walk(p.url_patterns, path)
                elif path.startswith('api/') and '<' not in path and 'sync' not in path:
                    yield '/' + path
        self.appt(ktv=self.u['KTV'], doctor=self.u['BS'])
        urls = sorted(set(walk(get_resolver().url_patterns)))
        self.assertGreater(len(urls), 60)
        for who in ('QUAN_LY', 'KE_TOAN', 'LE_TAN', 'LEAD_SALE', 'SALE', 'LEAD_TELE', 'TELE', 'CSKH', 'MKT', 'TRUC_PAGE', 'KTV'):
            for url in urls:
                with self.subTest(who=who, url=url):
                    self.assertLess(self.call(who, 'get', url).status_code, 500)

    def test_kpi_scope(self):
        rows = lambda who, url: self.call(who, 'get', url).data
        for who, n in (('KE_TOAN', 3), ('LEAD_SALE', 3), ('SALE', 1), ('LEAD_TELE', 0), ('KTV', 0)):
            d = rows(who, '/api/kpi/sale/')
            d = next((v for v in d.values() if isinstance(v, list)), []) if isinstance(d, dict) else d
            self.assertEqual(len(d), n, who)


class CustomRoleTests(Base):
    """Vai tự tạo: tên và quyền riêng, còn lại theo vai gốc."""

    def make(self, who='CHU_DN', **kw):
        return self.call(who, 'post', '/api/quyen/custom/', {'name': 'Trợ lý bác sĩ', 'base': 'KTV', **kw})

    def test_lifecycle(self):
        r = self.make()
        self.assertEqual((r.status_code, r.data['base'], r.data['users']), (201, 'KTV', 0))
        code, ktv = r.data['role'], self.u['KTV']
        self.assertEqual(self.make(name='trợ lý  bác sĩ').status_code, 400)
        self.assertEqual(self.make(name='Kế toán').status_code, 400)
        self.assertEqual(self.make(name='X', base='CHU_DN').status_code, 400)
        # gán cho người dùng: role giữ vai gốc
        r = self.call('CHU_DN', 'patch', f'/api/auth/users/{ktv.id}/', {'role': code})
        self.assertEqual(r.status_code, 200, r.data)
        ktv.refresh_from_db()
        self.assertEqual((ktv.role, ktv.custom_role, ktv.get_role_display()), ('KTV', code, 'Trợ lý bác sĩ'))
        me = [u for u in self.rows_of('/api/auth/users/') if u['id'] == ktv.id][0]
        self.assertEqual((me['role_key'], me['role_display']), (code, 'Trợ lý bác sĩ'))
        # quyền riêng, không ảnh hưởng vai gốc
        self.call('CHU_DN', 'put', f'/api/quyen/roles/{code}/', {'perms': {'charts.update': True, 'screen.bskt': False}})
        self.assertTrue(can(ktv, 'charts.update'))
        self.assertFalse(can(ktv, 'screen.bskt'))
        self.assertFalse(role_perms('KTV')['charts.update'])
        self.assertEqual(self.call('KTV', 'get', '/api/cauhinh/bootstrap/').data['role_name'], 'Trợ lý bác sĩ')
        rows = {x['role']: x for x in self.call('CHU_DN', 'get', '/api/quyen/roles/').data['roles']}
        self.assertEqual((rows[code]['users'], rows['KTV']['users']), (1, 0))
        # đổi tên; đang có người giữ thì không xoá
        self.assertEqual(self.call('CHU_DN', 'patch', f'/api/quyen/custom/{code}/', {'name': 'Phụ tá'}).data['label'], 'Phụ tá')
        self.assertEqual(self.call('CHU_DN', 'delete', f'/api/quyen/custom/{code}/').status_code, 400)
        self.call('CHU_DN', 'patch', f'/api/auth/users/{ktv.id}/', {'role': 'KTV'})
        ktv.refresh_from_db()
        self.assertEqual((ktv.role, ktv.custom_role), ('KTV', ''))
        self.assertEqual(self.call('CHU_DN', 'delete', f'/api/quyen/custom/{code}/').status_code, 204)
        self.assertFalse(RolePermission.objects.filter(role=code).exists())
        self.assertEqual(set(ActivityLog.objects.values_list('action', flat=True)) & {'role.create', 'role.rename', 'role.delete'},
                         {'role.create', 'role.rename', 'role.delete'})

    def rows_of(self, url):
        d = self.call('CHU_DN', 'get', url).data
        return d.get('results', d) if isinstance(d, dict) else d

    def test_cannot_escalate(self):
        self.set('MKT', **{'users.manage': False})
        RolePermission.objects.filter(role='MKT').update(perms={**default_perms('MKT'), 'roles.update': True})
        clear_cache()
        self.assertEqual(self.make('MKT', base='QUAN_LY').status_code, 403)
        self.assertEqual(self.make('MKT', base='KHAC').status_code, 201)
        self.assertEqual(self.make('SALE').status_code, 403)

    def test_other_role_has_nothing(self):
        from apps.duyet.services import build_chain
        self.assertFalse(any(default_perms('KHAC').values()))
        self.assertEqual([s['role'] for s in build_chain('leave', 'KHAC')], ['QUAN_LY'])

    def test_users_with(self):
        from .services import users_with_q
        code = self.make(name='IT', base='KHAC').data['role']
        self.call('CHU_DN', 'put', f'/api/quyen/roles/{code}/', {'perms': {'support.manage': True}})
        User.objects.filter(pk=self.u['MKT'].pk).update(role='KHAC', custom_role=code)
        got = set(User.objects.filter(users_with_q('support.manage')).values_list('username', flat=True))
        self.assertEqual(got, {'CHU_DN', 'QUAN_LY', 'MKT'})

    def test_columns_follow_old_table(self):
        self.assertTrue(role_perms('CSKH')['col.can_lien_he'])
        self.assertFalse(role_perms('TELE')['col.can_lien_he'])
        self.assertFalse(role_perms('SALE')['col.tele_name'])
        self.assertTrue(role_perms('LE_TAN')['col.last_bs_name'])
