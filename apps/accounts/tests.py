from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import security
from apps.accounts.models import AccountToken, Clinic, User, UserClinicAccess
from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.cauhinh import services as cfg
from apps.cauhinh.catalog import seed_catalogs
from apps.cauhinh.models import CatalogItem
from apps.chat.models import Notification
from apps.customers.models import Customer
from apps.quyen.services import clear_cache

PW = 'Hoasen88x'


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class Base(TestCase):
    def setUp(self):
        cfg.clear_cache(); clear_cache(); seed_catalogs()
        self.hn = Clinic.objects.create(name='HN', address='', phone='', code='HN', is_main=True)
        self.sg = Clinic.objects.create(name='SG', address='', phone='', code='SG')
        self.u = {}
        for i, r in enumerate(('CHU_DN', 'QUAN_LY', 'TELE', 'MKT', 'SALE', 'BS')):
            u = User.objects.create_user(username=r, email=f'{r.lower()}@t.vn', password=PW, role=r, first_name=r, phone=f'091200000{i}', home_clinic=self.hn)
            UserClinicAccess.objects.create(user=u, clinic=self.hn)
            self.u[r] = u

    def tearDown(self):
        cfg.clear_cache(); clear_cache()

    def call(self, who, method, url, data=None, code=None):
        c = APIClient()
        if who:
            c.force_authenticate(User.objects.get(pk=self.u[who].pk))
        with self.captureOnCommitCallbacks(execute=True):
            r = getattr(c, method)(f'/api/auth/{url}', data, format='json')
        if code:
            self.assertEqual(r.status_code, code, r.data)
        return r

    def login(self, ident, pw=PW, code=200):
        r = APIClient().post('/api/auth/login/', {'email': ident, 'password': pw}, format='json')
        self.assertEqual(r.status_code, code, r.data)
        return r.data

    def me(self, access):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        return c.get('/api/auth/me/').status_code

    def refresh(self, token):
        return APIClient().post('/api/auth/refresh/', {'refresh': token}, format='json').status_code

    def new(self, who='CHU_DN', code=201, **kw):
        return self.call(who, 'post', 'users/', {'name': 'Lê Thu', 'phone': '0987 000 111', 'role': 'TELE', 'clinic_ids': [self.hn.id], **kw}, code).data

    def set(self, **kw):
        self.assertTrue(kw)
        cfg.save_settings(self.u['CHU_DN'], {f'auth.{k}': v for k, v in kw.items()})


class LoginTests(Base):
    def test_login_by_email_phone_username(self):
        for ident in ('tele@t.vn', 'TELE@T.VN', '0912000002', '0912 000 002', '+84912000002', 'tele'):
            self.assertEqual(self.login(ident)['user']['id'], self.u['TELE'].id, ident)
        self.login('0999999999', code=401)
        User.objects.filter(pk=self.u['SALE'].pk).update(phone='0912000002')
        self.login('0912000002', code=401)              # trùng số thì không đoán

    def test_brute_force_is_stopped(self):
        for _ in range(4):
            self.login('tele@t.vn', 'sai', 401)
        self.login('tele@t.vn')                         # đúng thì đếm lại
        for _ in range(4):
            self.login('tele@t.vn', 'sai', 401)
        self.login('0912000002', 'sai', 429)
        self.login('tele@t.vn', PW, 429)                # đang chặn thì đúng cũng không vào
        self.login('sale@t.vn')
        self.assertTrue(ActivityLog.objects.filter(action='user.blocked', target_id=self.u['TELE'].pk).exists())
        User.objects.filter(pk=self.u['TELE'].pk).update(login_until=timezone.now() - timedelta(seconds=1))
        self.login('tele@t.vn')

    def test_pin_is_limited_too(self):
        self.call('TELE', 'post', 'lock-pin/', {'pin': '1234'}, 200)
        for _ in range(4):
            self.call('TELE', 'post', 'lock-pin/verify/', {'pin': '0000'}, 400)
        self.call('TELE', 'post', 'lock-pin/verify/', {'pin': '0000'}, 429)
        self.call('TELE', 'post', 'lock-pin/verify/', {'pin': '1234'}, 429)
        self.login('tele@t.vn')

    def test_old_sessions_die_on_password_change(self):
        a, b = self.login('tele@t.vn'), self.login('tele@t.vn')
        c = APIClient(); c.credentials(HTTP_AUTHORIZATION=f"Bearer {a['access']}")
        body = {'old_password': PW, 'new_password': 'Senvang99q', 'new_password_confirm': 'Senvang99q'}
        self.assertEqual(c.post('/api/auth/change-password/', {**body, 'old_password': 'x'}, format='json').status_code, 400)
        self.assertEqual(c.post('/api/auth/change-password/', {**body, 'new_password_confirm': 'x'}, format='json').status_code, 400)
        r = c.post('/api/auth/change-password/', body, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((self.me(a['access']), self.me(b['access']), self.refresh(b['refresh']), self.me(r.data['access'])), (401, 401, 401, 200))

    def test_password_set_anywhere_ends_sessions(self):
        a = self.login('tele@t.vn')
        u = User.objects.get(pk=self.u['TELE'].pk)
        u.set_password('Senvang99q'); u.save()          # như trang quản trị Django
        self.assertEqual(self.me(a['access']), 401)

    def test_tokens_from_before_upgrade_still_work(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        t = RefreshToken.for_user(self.u['TELE'])       # chưa có 'sn'
        self.assertEqual((self.me(str(t.access_token)), self.refresh(str(t))), (200, 200))

    def test_change_own_phone_needs_password(self):
        self.call('TELE', 'patch', 'me/', {'address': 'HN', 'phone': '0912 000 002'}, 200)      # số cũ thì không hỏi
        self.call('TELE', 'patch', 'me/', {'phone': '0912999999'}, 400)
        self.call('TELE', 'patch', 'me/', {'phone': '0912000003', 'password': PW}, 400)          # số của người khác
        self.call('TELE', 'patch', 'me/', {'phone': '0912999999', 'password': PW}, 200)
        self.login('0912999999')


class PeopleTests(Base):
    def test_create_invite_accept(self):
        d = self.new(email='Thu@T.vn')
        self.assertEqual((d['status'], d['phone'], d['email'], d['assigned_clinics'][0]['id']), ('moi', '0987000111', 'thu@t.vn', self.hn.id))
        self.login('0987000111', '', 400)
        self.login('0987000111', 'gi do', 401)
        token = d['link']['token']
        self.assertEqual(self.call(None, 'post', 'link/check/', {'token': token}, 200).data['name'], 'Lê Thu')
        self.assertEqual(self.call('CHU_DN', 'get', f"users/{d['id']}/link/", code=200).data['token'], token)
        for bad in ('ngan', '12345678901', '0987000111abc', 'password123'):
            self.call(None, 'post', 'link/accept/', {'token': token, 'password': bad}, 400)
        r = self.call(None, 'post', 'link/accept/', {'token': token, 'password': PW}, 200).data
        self.assertEqual(self.me(r['access']), 200)
        self.call(None, 'post', 'link/accept/', {'token': token, 'password': PW}, 400)           # dùng một lần
        self.login('0987000111')
        row = next(x for x in self.call('CHU_DN', 'get', 'users/').data if x['id'] == d['id'])
        self.assertEqual((row['status'], bool(row['last_login'])), ('on', True))

    def test_link_cannot_be_forged_or_outlive(self):
        d = self.new()
        pk, sig = d['link']['token'].split('-')
        other = AccountToken.objects.create(user=self.u['CHU_DN'], kind='dat_lai', secret='x', expires_at=timezone.now() + timedelta(days=1))
        for bad in ('', 'abc', pk, f'{pk}-{sig[:-1]}0' if sig[-1] != '0' else f'{pk}-{sig[:-1]}1', f'{other.pk}-{sig}', '9' * 30 + '-x'):
            self.call(None, 'post', 'link/check/', {'token': bad}, 400)
        new = self.call('CHU_DN', 'post', f"users/{d['id']}/link/", code=201).data['token']
        self.call(None, 'post', 'link/check/', {'token': d['link']['token']}, 400)               # link cũ hỏng
        self.call(None, 'post', 'link/check/', {'token': new}, 200)
        AccountToken.objects.filter(user_id=d['id']).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.call(None, 'post', 'link/check/', {'token': new}, 400)
        self.assertEqual(self.call('CHU_DN', 'get', f"users/{d['id']}/").data['status'], 'het')

    def test_validation(self):
        for kw in ({'name': ' '}, {'phone': '123'}, {'phone': ''}, {'phone': '0912000002'}, {'email': 'x'}, {'email': 'TELE@t.vn'}, {'role': 'XX'}, {'role': ''},
                   {'clinic_ids': []}, {'clinic_ids': [999]}, {'clinic_ids': 'a'}, {'home_clinic': self.sg.id}, {'role': 'MKT'}, {'role': 'MKT', 'depts': ['bs']},
                   {'role': 'MKT', 'depts': ['content'], 'channels': ['khong']}, {'depts': 'content'}):
            self.new(code=400, **kw)
        self.assertEqual(User.objects.count(), 6)

    def test_only_owner_touches_managers(self):
        self.new('QUAN_LY', 403, role='QUAN_LY')
        self.new('QUAN_LY', 403, role='CHU_DN')
        self.new('TELE', 403)
        d = self.new('CHU_DN', role='QUAN_LY')
        for m, url, body in (('patch', '', {'name': 'X'}), ('delete', '', None), ('post', 'link/', None), ('get', 'link/', None), ('post', 'lock/', {})):
            self.call('QUAN_LY', m, f"users/{d['id']}/{url}", body, 403)
        self.call('QUAN_LY', 'patch', f"users/{self.u['TELE'].id}/", {'role': 'QUAN_LY'}, 403)
        self.new('QUAN_LY', 201, phone='0987000222')
        self.new('QUAN_LY', 400, phone='0987000333', clinic_ids=[self.sg.id])                    # cơ sở mình không quản lý
        self.call('CHU_DN', 'patch', f"users/{self.u['CHU_DN'].id}/", {'role': 'TELE'}, 400)

    def test_login_info_change_needs_password_and_tells(self):
        url, tele = f"users/{self.u['TELE'].id}/", self.u['TELE']
        self.call('QUAN_LY', 'patch', url, {'phone': '0912000002', 'email': 'tele@t.vn', 'name': 'Tele Một'}, 200)   # không đổi thì không hỏi
        self.call('QUAN_LY', 'patch', url, {'phone': '0911111111'}, 400)
        for _ in range(4):
            self.call('QUAN_LY', 'patch', url, {'phone': '0911111111', 'password': 'sai'}, 400)
        self.call('QUAN_LY', 'patch', url, {'phone': '0911111111', 'password': 'sai'}, 429)
        self.call('CHU_DN', 'patch', url, {'email': 'moi@t.vn', 'password': PW}, 200)
        self.assertTrue(Notification.objects.filter(recipient=tele, title__contains='đăng nhập').exists())
        self.assertEqual({m.to[0] for m in mail.outbox}, {'tele@t.vn', 'moi@t.vn'})
        self.assertEqual(ActivityLog.objects.filter(action='user.update', target_id=tele.pk).first().changes, {'Email': ['tele@t.vn', 'moi@t.vn']})

    def test_reset_link_keeps_old_password_until_used_and_tells(self):
        d = self.call('QUAN_LY', 'post', f"users/{self.u['TELE'].id}/link/", code=201).data
        a = self.login('tele@t.vn')
        self.assertTrue(Notification.objects.filter(recipient=self.u['TELE']).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.u['CHU_DN']).exists())
        self.call(None, 'post', 'link/accept/', {'token': d['token'], 'password': 'Senvang99q'}, 200)
        self.assertEqual((self.me(a['access']), self.refresh(a['refresh'])), (401, 401))
        self.login('tele@t.vn', PW, 401)

    def test_slot_trial_give(self):
        d = self.new(is_slot=True, name='Lễ tân 1', role='LE_TAN', phone='', email='')
        self.assertEqual((d['status'], d['link'], d['phone'], d['username']), ('cho', None, '', 'letan1'))
        t = self.call('CHU_DN', 'post', f"users/{d['id']}/link/", code=201).data['token']
        r = self.call(None, 'post', 'link/accept/', {'token': t, 'password': PW}, 200).data
        self.login('letan1')
        self.assertTrue(self.call('CHU_DN', 'get', f"users/{d['id']}/").data['trial'])
        self.call('CHU_DN', 'post', f"users/{d['id']}/give/", {'name': 'Hà'}, 400)
        self.assertTrue(User.objects.get(pk=d['id']).is_slot)
        g = self.call('CHU_DN', 'post', f"users/{d['id']}/give/", {'name': 'Hà', 'phone': '0987000999'}, 200).data
        self.assertEqual((g['status'], g['role'], g['name'], self.me(r['access'])), ('moi', 'LE_TAN', 'Hà', 401))
        self.login('letan1', PW, 401)
        self.call('CHU_DN', 'post', f"users/{d['id']}/give/", {'name': 'Hà', 'phone': '0987000998'}, 400)

    def test_bulk_all_or_nothing(self):
        row = lambda n, **k: {'name': f'N{n}', 'phone': f'098700011{n}', 'role': 'CSKH', 'clinic_ids': [self.hn.id], **k}
        r = self.call('CHU_DN', 'post', 'users/bulk/', {'rows': [row(1), row(2, phone='0987000111'), row(3, role='MKT')]}, 400).data
        self.assertEqual(set(r['rows']), {1, 2})
        self.assertEqual(User.objects.count(), 6)
        r = self.call('CHU_DN', 'post', 'users/bulk/', {'rows': [row(1), row(2), row(3, is_slot=True, phone='', role='MKT')]}, 201).data
        self.assertEqual([bool(x['link']) for x in r], [True, True, False])

    def test_delete_only_unused(self):
        d = self.new()
        self.call('CHU_DN', 'delete', f"users/{self.u['TELE'].id}/", code=400)
        Customer.objects.create(full_name='K', phone='0900000001', source='facebook', tele_id=d['id'])
        self.call('CHU_DN', 'delete', f"users/{d['id']}/", code=400)
        Customer.objects.all().delete()
        self.call('CHU_DN', 'delete', f"users/{d['id']}/", code=204)
        self.assertFalse(User.objects.filter(pk=d['id']).exists())


class MktTests(Base):
    def members(self, code):
        return set(CatalogItem.objects.get(kind='mkt_dept', code=code).data['members'])

    def test_adding_one_does_not_drop_the_others(self):
        old = self.u['MKT'].id                                        # đang ở mọi bộ phận vì chưa ghi tên ai
        d = self.new(role='MKT', depts=['content'], channels=['fb'])
        self.assertEqual((set(d['depts']), d['channels']), ({'content'}, ['fb']))
        self.assertEqual(set(self.call('CHU_DN', 'get', f'users/{old}/').data['depts']), {'content', 'design', 'video', 'social', 'ads', 'seo'})
        self.assertEqual(self.members('design'), {old})
        # kênh chuyển chủ
        self.call('CHU_DN', 'patch', f'users/{old}/', {'channels': ['fb', 'tt']}, 200)
        self.assertEqual(self.call('CHU_DN', 'get', f"users/{d['id']}/").data['channels'], [])
        # người duy nhất thì phải có người thay
        self.call('CHU_DN', 'patch', f'users/{old}/', {'depts': ['content']}, 400)
        self.call('CHU_DN', 'patch', f"users/{d['id']}/", {'depts': ['content', 'design']}, 200)
        # đổi vai thì rời bộ phận, kênh, và phiên cũ hết hiệu lực
        self.call('CHU_DN', 'patch', f"users/{d['id']}/", {'role': 'SALE'}, 200)
        self.assertNotIn(d['id'], self.members('content') | self.members('design'))
        self.assertEqual(self.call('CHU_DN', 'get', f"users/{d['id']}/").data['depts'], [])

    def test_doctor_joins_by_role(self):
        CatalogItem.objects.filter(kind='mkt_dept', code='bs').update(data={'members': [self.u['BS'].id], 'default': None, 'roles': ['BS']})
        cfg.clear_cache()
        d = self.new(role='BS')
        self.assertEqual(self.members('bs'), {self.u['BS'].id, d['id']})
        self.assertEqual(d['depts'], ['bs'])


class LockTests(Base):
    def setUp(self):
        super().setUp()
        self.other = User.objects.create_user(username='t2', email='t2@t.vn', password=PW, role='TELE', first_name='Tele Hai')
        self.c = [Customer.objects.create(full_name=f'K{i}', phone=f'090000000{i}', source='facebook', tele=self.u['TELE']) for i in range(3)]

    def test_handover(self):
        pk = self.u['TELE'].id
        a = self.login('tele@t.vn')
        h = self.call('QUAN_LY', 'get', f'users/{pk}/holdings/', code=200).data
        self.assertEqual([(x['key'], x['count'], [p['id'] for p in x['people']]) for x in h], [('kh_tele', 3, [self.other.id])])
        self.call('QUAN_LY', 'post', f'users/{pk}/lock/', {}, 400)
        self.call('QUAN_LY', 'post', f'users/{pk}/lock/', {'moves': {'kh_tele': self.u['SALE'].id}}, 400)
        self.assertTrue(User.objects.get(pk=pk).is_active)
        d = self.call('QUAN_LY', 'post', f'users/{pk}/lock/', {'moves': {'kh_tele': self.other.id}}, 200).data
        self.assertEqual((d['status'], Customer.objects.filter(tele=self.other).count()), ('khoa', 3))
        self.assertEqual((self.me(a['access']), self.refresh(a['refresh'])), (401, 401))
        self.login('tele@t.vn', PW, 401)
        self.assertTrue(Notification.objects.filter(recipient=self.other).exists())
        self.call('QUAN_LY', 'post', f'users/{pk}/unlock/', code=200)
        self.assertEqual(self.me(a['access']), 401)                    # mở lại thì phiên cũ vẫn hỏng
        self.login('tele@t.vn')

    def test_later_and_setting_off(self):
        pk = self.u['TELE'].id
        self.call('CHU_DN', 'post', f'users/{pk}/lock/', {'moves': {'kh_tele': 'later'}}, 200)
        self.assertEqual(Customer.objects.filter(tele__isnull=True).count(), 3)
        Customer.objects.update(tele=self.other)
        self.set(need_handover=False)
        self.call('CHU_DN', 'post', f'users/{self.other.id}/lock/', {}, 200)
        self.assertEqual(Customer.objects.filter(tele=self.other).count(), 3)

    def test_every_kind_of_work_moves(self):
        from apps.marketing.models import ContentTask, Plan, PlanItem, PlanLine, Program, Shoot, TaskStep
        bs, m = self.u['BS'], self.u['MKT']
        bs2 = User.objects.create_user(username='b2', email='b2@t.vn', password=PW, role='BS')
        m2 = User.objects.create_user(username='m2', email='m2@t.vn', password=PW, role='MKT')
        now = timezone.now()
        ap = Appointment.objects.create(customer=self.c[0], scheduled_at=now + timedelta(days=1), doctor=bs, bs_dieu_tri=bs)
        past = Appointment.objects.create(customer=self.c[0], scheduled_at=now - timedelta(days=1), doctor=bs)
        sh = Shoot.objects.create(start=now + timedelta(days=1), doctor=bs)
        sh.crew.add(m)
        t = ContentTask.objects.create(code='A', title='a', type='x', due=now.date(), step_since=now)
        s = TaskStep.objects.create(task=t, order=0, key='a', name='a', dept='content', kind='lam', assignee=m, due=now.date())
        line = PlanLine.objects.create(item=PlanItem.objects.create(plan=Plan.objects.create(month=timezone.localdate().replace(day=1), status='approved'), program=Program.objects.create(name='P')), platform='fb', runner=m)
        self.call('CHU_DN', 'patch', f'users/{m.id}/', {'channels': ['tt']}, 200)
        for who, to in ((bs, bs2), (m, m2)):
            h = self.call('CHU_DN', 'get', f'users/{who.id}/holdings/', code=200).data
            self.call('CHU_DN', 'post', f'users/{who.id}/lock/', {'moves': {x['key']: to.id for x in h}}, 200)
        for o in (ap, past, sh, s, line):
            o.refresh_from_db()
        self.assertEqual((ap.doctor, ap.bs_dieu_tri, past.doctor, sh.doctor, list(sh.crew.all()), s.assignee, line.runner), (bs2, bs2, bs, bs2, [m2], m2, m2))
        self.assertEqual(CatalogItem.objects.get(kind='mkt_channel', code='tt').data['owner'], m2.id)

    def test_guards(self):
        self.call('CHU_DN', 'post', f"users/{self.u['CHU_DN'].id}/lock/", {}, 400)
        self.call('QUAN_LY', 'post', f"users/{self.u['CHU_DN'].id}/lock/", {}, 403)

    def test_socket_refuses_ended_session(self):
        from asgiref.sync import async_to_sync
        from apps.chat.middleware import get_user_from_token
        a = self.login('tele@t.vn')['access']
        get = lambda: async_to_sync(get_user_from_token)(a)
        self.assertTrue(get().is_authenticated)
        User.objects.filter(pk=self.u['TELE'].pk).update(is_active=False)
        self.assertFalse(get().is_authenticated)
        User.objects.filter(pk=self.u['TELE'].pk).update(is_active=True, session_no=9)
        self.assertFalse(get().is_authenticated)


class ForgotTests(Base):
    def ask(self, ident, code=200):
        return self.call(None, 'post', 'forgot/', {'login': ident}, code)

    def code(self):
        import re
        return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

    def test_flow(self):
        a = self.login('tele@t.vn')
        self.ask('0912000002')
        self.assertEqual(mail.outbox[0].to, ['tele@t.vn'])
        code = self.code()
        self.assertFalse(AccountToken.objects.filter(secret__contains=code).exists())
        self.call(None, 'post', 'forgot/check/', {'login': 'sale@t.vn', 'code': code}, 400)
        t = self.call(None, 'post', 'forgot/check/', {'login': 'tele@t.vn', 'code': code}, 200).data['token']
        self.call(None, 'post', 'forgot/check/', {'login': 'tele@t.vn', 'code': code}, 400)
        self.call(None, 'post', 'link/accept/', {'token': t, 'password': 'Senvang99q'}, 200)
        self.login('tele@t.vn', 'Senvang99q')
        self.assertEqual(self.me(a['access']), 401)

    def test_does_not_reveal_and_limits(self):
        d = self.new(email='thu@t.vn')
        for ident in ('khong@co.vn', '0999999999', 'thu@t.vn'):       # người chưa nhận lời mời thì dùng link mời
            self.ask(ident)
        self.assertEqual(mail.outbox, [])
        self.ask('tele@t.vn'); self.ask('tele@t.vn')                  # xin lại trong 60 giây thì không gửi thêm
        self.assertEqual(len(mail.outbox), 1)
        code = self.code()
        wrong = '000000' if code != '000000' else '111111'
        for _ in range(5):
            self.call(None, 'post', 'forgot/check/', {'login': 'tele@t.vn', 'code': wrong}, 400)
        self.call(None, 'post', 'forgot/check/', {'login': 'tele@t.vn', 'code': code}, 400)
        for _ in range(6):
            AccountToken.objects.filter(kind='ma').update(created_at=timezone.now() - timedelta(minutes=2))
            self.ask('tele@t.vn')
        self.assertEqual(len(mail.outbox), 5)

    def test_expired_locked_off(self):
        self.ask('tele@t.vn')
        AccountToken.objects.update(expires_at=timezone.now())
        self.call(None, 'post', 'forgot/check/', {'login': 'tele@t.vn', 'code': self.code()}, 400)
        self.set(forgot=False)
        self.ask('tele@t.vn', 400)
        with override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend', EMAIL_HOST_USER=''):
            self.set(forgot=True)
            self.ask('tele@t.vn', 400)
            self.assertFalse(self.call('CHU_DN', 'get', 'email/').data['ready'])

    def test_rules_owner_only(self):
        c = APIClient(); c.force_authenticate(self.u['QUAN_LY'])
        self.assertEqual(c.patch('/api/cauhinh/settings/', {'values': {'auth.tries': 20}}, format='json').status_code, 403)
        self.call('CHU_DN', 'post', 'email/', code=200)
        self.assertEqual(mail.outbox[-1].to, ['chu_dn@t.vn'])
