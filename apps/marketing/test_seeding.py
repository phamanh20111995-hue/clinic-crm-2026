"""Khách nhắn nick: của ai người đó thấy, có số thì tính cho seeding chứ không cho quảng cáo, hoa hồng về đúng người."""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.accounts.models import User
from apps.appointments.models import Appointment
from apps.chat.models import Notification
from apps.contracts.models import Contract, ContractCredit, Payment
from apps.customers.models import Customer, CustomerNote, CustomerTouch
from apps.quyen.models import RolePermission
from apps.quyen.services import clear_cache as clear_perms
from apps.salary.models import CommissionRate
from apps.salary.views import _commission_for

from . import results as R
from .models import Program, SeedChat, SeedLead
from .test_assets import C2Base

PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82')


class SeedChatTests(C2Base):
    def setUp(self):
        super().setUp()
        for k, r in (('sd', 'SEEDING'), ('sd2', 'SEEDING'), ('ld', 'LEAD_SEEDING'), ('tele', 'TELE'), ('ltele', 'LEAD_TELE'), ('kt', 'KE_TOAN')):
            self.u[k] = User.objects.create_user(username=k, email=f'{k}@t.local', password='x', role=r, first_name=k)
        self.n1, self.n2 = (self.call('ld', 'post', 'seeding/accounts/', {'name': n, 'kind': 'doctor', 'platform': p, 'owner': self.u[o].pk}, 201)['id']
                            for n, p, o in (('BS Kiên', 'facebook', 'sd'), ('BS Kiên', 'zalo', 'sd2')))
        self.now = timezone.now()

    def chat(self, who='sd', code=201, **kw):
        return self.call(who, 'post', 'seeding/chats/', {'name': 'Hoa', 'account': self.n1, 'text': 'Sẹo trị được không', **kw}, code)

    def act(self, who, c, action, code=200, **kw):
        return self.call(who, 'post', f"seeding/chats/{c['id']}/{action}/", kw, code)

    def lead(self, who='sd', code=201, **kw):
        return self.call(who, 'post', 'seeding/leads/', {'name': 'Nguyễn Hoa', 'phone': '0912345678', 'account': self.n1, **kw}, code, 'multipart')

    def test_nick_same_name_other_platform_only(self):
        self.call('ld', 'post', 'seeding/accounts/', {'name': 'bs kiên', 'kind': 'doctor', 'platform': 'zalo'}, 400)
        self.call('ld', 'post', 'seeding/accounts/', {'name': 'X', 'kind': 'doctor', 'platform': 'walkin'}, 400)
        self.call('ld', 'post', 'seeding/accounts/', {'name': 'X', 'kind': 'doctor', 'platform': 'zalo', 'owner': self.u['sale'].pk}, 400)

    def test_steps_and_who_sees(self):
        c = self.chat()
        self.assertEqual((c['step'], c['user_name']), ('moi', 'sd'))
        self.assertEqual(self.call('sd', 'get', 'seeding/base/')['counts']['chat'], 1)
        self.assertEqual(self.call('sd2', 'get', 'seeding/chats/')['results'], [])
        self.act('sd2', c, 'reply', 404)
        self.act('sd', c, 'reply')
        self.act('sd', c, 'reply', 400)
        self.act('sd', c, 'asked', 400, at=(self.now - timedelta(hours=1)).isoformat())
        c = self.act('sd', c, 'asked', at=(self.now + timedelta(days=2)).isoformat())
        self.assertEqual(c['step'], 'xin')
        self.assertEqual(self.call('sd', 'get', 'seeding/base/')['counts']['chat'], 0)
        self.act('sd', c, 'assign', 403, user=self.u['sd2'].pk)
        self.act('ld', c, 'assign', user=self.u['sd2'].pk)
        self.assertTrue(Notification.objects.filter(recipient=self.u['sd2'], notif_type='seed_chat').exists())
        self.act('sd', c, 'drop', 404, reason='xa')
        self.act('sd2', c, 'drop', 400, reason='khong_co')
        self.assertEqual(self.act('sd2', c, 'drop', reason='xa')['reason'], 'Ở xa')
        self.assertEqual(self.act('sd2', c, 'reopen')['step'], 'noi')
        for who in ('viet', 'sale', 'bs'):
            self.call(who, 'get', 'seeding/chats/', code=403)

    def test_new_owner_takes_open_chats_only(self):
        a, b = self.chat(), self.chat(name='B')
        self.lead(chat=b['id'])
        self.call('ld', 'patch', f'seeding/accounts/{self.n1}/', {'owner': self.u['sd2'].pk})
        self.assertEqual(SeedChat.objects.get(pk=a['id']).user, self.u['sd2'])
        self.assertEqual(SeedLead.objects.get().user, self.u['sd'])

    def test_ask_doctor(self):
        c = self.chat()
        self.act('sd', c, 'ask', 400, doctor=self.u['sale'].pk, text='?')
        c = self.act('sd', c, 'ask', doctor=self.u['bs'].pk, text='Uống thuốc này được không')
        self.assertTrue(c['asking'])
        q = self.call('bs', 'get', 'seeding/asks/')[0]
        self.assertEqual(self.call('bs', 'get', 'team/')['counts']['ask'], 1)
        self.call('bs2', 'post', f"seeding/asks/{q['id']}/", {'answer': 'x'}, 404)
        self.call('sd', 'post', f"seeding/asks/{q['id']}/", {'answer': 'x'}, 403)
        self.call('bs', 'post', f"seeding/asks/{q['id']}/", {'answer': 'Không nên'})
        self.call('bs', 'post', f"seeding/asks/{q['id']}/", {'answer': 'x'}, 400)
        self.assertEqual(self.call('sd', 'get', 'seeding/chats/')['results'][0]['asks'][0]['answer'], 'Không nên')
        self.assertTrue(Notification.objects.filter(recipient=self.u['sd'], body='Không nên').exists())

    def test_make_customer(self):
        c = self.chat()
        for bad in ({'phone': '123'}, {'name': ' '}, {'account': 999}):
            self.lead(code=400, chat=c['id'], **bad)
        self.lead(code=400, images=[SimpleUploadedFile('a.png', b'khong phai anh', 'image/png')])
        self.assertFalse(Customer.objects.exists())
        r = self.lead(chat=c['id'], phone='+84 912 345 678', note='Gọi buổi tối', images=[SimpleUploadedFile('a.png', PNG, 'image/png')])
        self.assertTrue(r['new'] and r['counted'])
        k = Customer.objects.get()
        self.assertEqual((k.phone, k.source, k.status, k.ads_id, k.seed_lead.user.username, k.images.count()), ('0912345678', 'facebook', 'chua_goi', None, 'sd', 1))
        self.assertIn('Gọi buổi tối', CustomerNote.objects.get().content)
        self.assertTrue(Notification.objects.filter(recipient=self.u['ltele'], title__contains='Seeding').exists())
        self.lead(code=400, chat=c['id'])
        row = self.call('sd', 'get', 'seeding/leads/')[0]
        self.assertEqual((row['label'], row['user_name']), ('Tele chưa gọi', 'sd'))
        self.assertFalse([k for k in row if 'pay' in k or 'money' in k])
        self.assertEqual(self.call('sd2', 'get', 'seeding/leads/'), [])
        self.assertEqual(self.call('sd', 'get', 'seeding/chats/')['stats']['got'], 1)

    def test_known_number_first_place_keeps(self):
        p = Program.objects.create(name='Sẹo')
        k = Customer.objects.create(full_name='Cũ', phone='0912345678', source='facebook', program=p)
        Customer.objects.filter(pk=k.pk).update(created_at=self.now - timedelta(days=60))
        d = self.call('sd', 'get', 'seeding/phone/?phone=0912345678')
        self.assertEqual((d['exists'], d['credit'], d['where']), (True, False, 'chương trình Sẹo'))
        r = self.lead()
        self.assertEqual((r['new'], r['counted'], SeedLead.objects.count(), CustomerTouch.objects.count(), Customer.objects.count()), (False, False, 0, 1, 1))
        self.set(seed_repeat='old', seed_repeat_days=90)
        self.assertFalse(self.lead()['counted'])
        self.set(seed_repeat_days=30)
        self.assertTrue(self.lead()['counted'])
        self.assertFalse(self.lead('sd2', account=self.n2)['counted'])          # đã của sd
        self.assertEqual(SeedLead.objects.get().user, self.u['sd'])

    def order(self, k, pay, at=None):
        self.call_contract = Contract.objects.create(contract_no=f'HD{Contract.objects.count()}', customer=k, total_amount=pay, final_amount=pay, approval_status='pending_kt', sale_round='sale', created_by=self.u['sale'], cash_amount=pay)
        from rest_framework.test import APIClient
        c = APIClient()
        c.force_authenticate(self.u['chu'])
        r = c.post(f'/api/contracts/{self.call_contract.pk}/approve/')
        self.assertEqual(r.status_code, 200, r.data)
        return self.call_contract

    def test_counts_for_seeding_not_ads_and_commission(self):
        p, month = Program.objects.create(name='Sẹo'), f'{timezone.localdate():%Y-%m}'
        ad = Customer.objects.create(full_name='QC', phone='0900000001', source='facebook', program=p, ads=self.u['viet'])
        self.chat()
        self.lead(program=p.pk)
        k = Customer.objects.get(phone='0912345678')
        self.assertEqual({c.pk for c in R.customers()}, {ad.pk})
        self.assertEqual({c.pk for c in R.customers(seed=True)}, {k.pk})
        Appointment.objects.create(customer=k, scheduled_at=timezone.now(), status='done')
        order = self.order(k, 10_000_000)
        self.order(ad, 5_000_000)
        self.assertEqual(sorted(ContractCredit.objects.filter(contract=order).values_list('role', 'user__username')), [('SALE', 'sale'), ('SEEDING', 'sd')])
        Payment.objects.update(verify_status='da_xac_nhan')
        CommissionRate.objects.create(role='SEEDING', percent=3)
        t = timezone.localdate()
        self.assertEqual(int(_commission_for(self.u['sd'], t.year, t.month)), 300_000)
        self.assertEqual(int(_commission_for(self.u['sd2'], t.year, t.month)), 0)
        d = self.call('ld', 'get', f'seeding/report/?month={month}&by=who')
        self.assertEqual([(x['name'], x['msg'], x['leads'], x['arrived'], x['closed'], x['pay']) for x in d['rows']], [('sd', 1, 1, 1, 1, 10_000_000)])
        d = self.call('sd', 'get', f'seeding/report/?month={month}&by=nick')
        self.assertEqual((d['money'], d['rows'][0]['pay'], d['rows'][0]['leads']), (False, None, 1))
        self.assertEqual(self.call('sd2', 'get', f'seeding/report/?month={month}')['rows'], [])
        m = self.call('lead', 'get', f'month/?month={month}')
        self.assertEqual((m['actual']['leads'], m['actual']['pay']), (1, 5_000_000))
        self.assertEqual({x['name']: (x['leads'], x['pay']) for x in m['sources']}, {'Quảng cáo': (1, 5_000_000), 'Seeding': (1, 10_000_000)})

    def test_old_number_split_between_ads_and_seeding(self):
        p = Program.objects.create(name='Sẹo')
        k = Customer.objects.create(full_name='Cũ', phone='0912345678', source='facebook', program=p, ads=self.u['viet'])
        Customer.objects.filter(pk=k.pk).update(created_at=self.now - timedelta(days=60))
        self.set(seed_repeat='old', event_month='event')
        self.lead()
        Appointment.objects.create(customer=k, scheduled_at=timezone.now(), status='done')
        self.order(k, 4_000_000)
        got = {}
        for pid, pf, s, day, v in R.Book().rows():
            x = got.setdefault('seed' if s == R.SEED else 'ads', dict.fromkeys(R.ALL, 0))
            for f in R.ALL:
                x[f] += v[f]
        self.assertEqual((got['ads']['leads'], got['ads']['arrived'], got['ads']['pay']), (1, 0, 0))
        self.assertEqual((got['seed']['leads'], got['seed']['arrived'], got['seed']['pay']), (1, 1, 4_000_000))
        self.assertTrue(ContractCredit.objects.filter(role='SEEDING', user=self.u['sd']).exists())
        self.assertFalse(ContractCredit.objects.filter(role='ADS').exists())

    def test_settings_part_and_money_permission(self):
        from rest_framework.test import APIClient
        c = APIClient()
        c.force_authenticate(self.u['ld'])
        self.assertTrue(all(k.startswith('mkt.seed_') for k in c.get('/api/cauhinh/settings/').data))
        self.assertEqual(c.patch('/api/cauhinh/settings/', {'values': {'mkt.seed_wait': 10}}, format='json').status_code, 200)
        self.assertEqual(c.patch('/api/cauhinh/settings/', {'values': {'mkt.capacity': 3}}, format='json').status_code, 403)
        self.assertEqual(c.get('/api/cauhinh/catalog/mkt_seed_drop/').status_code, 200)
        self.assertEqual(c.get('/api/cauhinh/catalog/mkt_dept/').status_code, 403)
        c.force_authenticate(self.u['sd'])
        self.assertEqual(c.get('/api/cauhinh/settings/').status_code, 403)
        RolePermission.objects.update_or_create(role='SEEDING', defaults={'perms': {'seed.money': 'mine'}})
        clear_perms()
        self.lead()
        self.assertEqual(self.call('sd', 'get', 'seeding/report/')['rows'][0]['pay'], 0)
        clear_perms()
