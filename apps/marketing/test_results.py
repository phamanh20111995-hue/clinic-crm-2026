"""Khách gắn chương trình; SĐT, đến, chốt tính đúng quy tắc trong Cài đặt."""
from datetime import datetime, time, timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.cauhinh.models import CatalogItem
from apps.cauhinh.services import clear_cache, save_settings
from apps.contracts.models import Contract
from apps.customers.models import Customer

from . import planning as P
from . import results as R
from .models import Program
from .test_plans import PlanTests


def at(d, h=10):
    return timezone.make_aware(datetime.combine(d, time(h)))


class ResultTests(PlanTests):
    def setUp(self):
        super().setUp()
        self.u['truc'] = User.objects.create_user(username='truc', email='truc@t.local', password='x', role='TRUC_PAGE', first_name='truc')
        self.u['tele'] = User.objects.create_user(username='tele', email='tele@t.local', password='x', role='TELE', first_name='tele')

    def crm(self, who, method, url, data=None, code=200):
        c = APIClient()
        c.force_authenticate(self.u[who])
        r = getattr(c, method)(f'/api/customers/{url}', data, format='json')
        self.assertEqual(r.status_code, code, (url, r.data))
        return r.data

    def lead(self, day, program=None, source='facebook', phone=None, **kw):
        c = Customer.objects.create(full_name='K', phone=phone or f'09{Customer.objects.count():08d}', source=source, program_id=program or self.seo, **kw)
        Customer.objects.filter(pk=c.pk).update(created_at=at(day, 9))
        return c

    def visit(self, c, day, status='done'):
        return Appointment.objects.create(customer=c, scheduled_at=at(day), status=status)

    def deal(self, c, day, status='approved'):
        k = Contract.objects.create(contract_no=f'HD{Contract.objects.count()}', customer=c, total_amount=1, final_amount=1, approval_status=status, approved_at=at(day, 12) if status == 'approved' else None)
        Contract.objects.filter(pk=k.pk).update(created_at=at(day, 11))

    def got(self, month, **kw):
        clear_cache()
        t = R.tally(month)[0].get((kw.get('p', self.seo), kw.get('pf', 'fb')), {})
        return tuple(t.get(k, 0) for k in R.KEYS)

    def set(self, **kw):
        save_settings(self.u['chu'], {'mkt.' + k: v for k, v in kw.items()})
        clear_cache()

    # ---- cách tính ----
    def test_cutoff_rule(self):
        nov, dec = self.m.replace(year=2026, month=11), self.m.replace(year=2026, month=12)
        early, late, none = (self.lead(nov.replace(day=28)) for _ in range(3))
        self.visit(early, dec.replace(day=10)); self.deal(early, dec.replace(day=10))
        self.visit(late, dec.replace(day=12)); self.deal(late, dec.replace(day=12))
        self.visit(none, dec.replace(day=5), 'cancelled')
        self.assertEqual((self.got(nov)[0], self.got(nov)[2:], self.got(dec)[0], self.got(dec)[2:]), (3, (1, 1), 0, (1, 1)))
        self.set(event_month='lead')
        self.assertEqual((self.got(nov)[2:], self.got(dec)[2:]), ((2, 2), (0, 0)))
        self.set(event_month='event')
        self.assertEqual((self.got(nov)[2:], self.got(dec)[2:]), ((0, 0), (2, 2)))
        self.set(event_month='cutoff', cutoff_day=12)
        self.assertEqual(self.got(nov)[2:], (2, 2))

    def test_what_counts(self):
        d = self.m
        a, b, c = self.lead(d), self.lead(d), self.lead(d, status='hoan_so')
        self.visit(a, d, 'confirmed'); self.visit(a, d, 'done'); self.visit(b, d, 'pending'); self.visit(c, d)
        self.deal(a, d, 'pending_kt'); self.deal(b, d, 'rejected')
        self.assertEqual(self.got(d), (2, 2, 1, 0))                         # hoàn số không tính; một khách đến hai lần đếm một
        self.set(close_when='submitted', lead_skip=[])
        self.assertEqual(self.got(d), (3, 3, 2, 1))
        self.set(arrive_when='consult')
        Appointment.objects.filter(customer=a, status='done').delete()
        self.assertEqual(self.got(d)[2], 1)                                 # mới báo đến thì chưa tính là đã tư vấn
        old = self.lead(d.replace(day=20))
        self.visit(old, d.replace(day=2))                                   # đến trước khi để lại số
        self.assertEqual(self.got(d)[2], 1)

    def test_screens_agree(self):
        self.approve()
        k = self.lead(T := timezone.localdate(), created_by=self.u['truc'])
        self.lead(T, source='google')
        self.visit(k, T)
        p = next(x for x in self.call('lead', 'get', f'programs/?month={self.key}')['results'] if x['id'] == self.seo)
        self.assertEqual({x['platform']: (x['got'], x['arrived']) for x in p['lines']}, {'fb': (1, 1), 'gg': (1, 0)})
        self.assertIn(p['lines'][0]['health']['level'], ('ok', 'wa', 'rd'))
        d = self.call('lead', 'get', f'programs/{self.seo}/?month={self.key}')
        self.assertEqual((d['result']['got'], d['result']['arrived'], d['months'][0]['got']), (2, 1, 2))
        rows = self.call('viet', 'get', f'leads/?month={self.key}&program={self.seo}')['results']
        self.assertEqual((len(rows), sum(x['arrived'] for x in rows)), (2, 1))
        self.assertIn('***', rows[0]['phone'])
        self.assertFalse(any('paid' in k or 'amount' in k for k in rows[0]))
        self.assertEqual({(x['platform'], x['leads']) for x in self.call('lead', 'get', f'costs/?month={self.key}')['got']}, {('fb', 1), ('gg', 1)})
        self.assertEqual({x['platform'] for x in self.call('viet', 'get', f'costs/?month={self.key}')['got']}, {'fb'})     # nhân viên chỉ dòng mình chạy
        self.call('bs', 'get', f'leads/?month={self.key}&program={self.seo}', code=403)

    # ---- tạo khách, nhắn lại ----
    def test_create_customer(self):
        self.approve()
        ch = self.call('truc', 'get', 'choices/')
        self.assertEqual([(x['name'], sorted(x['sources'])) for x in ch['items'] if x['id'] == self.seo], [('Sẹo BS Kiên', ['facebook', 'google', 'instagram'])])
        c = self.crm('truc', 'post', '', {'full_name': 'A', 'phone': '0911111111', 'source': 'facebook', 'program': self.seo}, 201)
        k = Customer.objects.get(pk=c['id'])
        self.assertEqual((k.program_id, k.ads), (self.seo, self.u['viet']))                 # Ads phụ trách tự điền theo người chạy
        self.crm('tele', 'patch', f'{k.pk}/', {'program': self.tet}, 404)                   # khách của người khác
        Customer.objects.filter(pk=k.pk).update(tele=self.u['tele'])
        self.assertIn('Lead Marketing', str(self.crm('tele', 'patch', f'{k.pk}/', {'program': self.tet}, 400)))
        self.crm('tele', 'patch', f'{k.pk}/', {'full_name': 'B', 'program': self.seo})      # gửi lại như cũ thì được
        self.crm('truc', 'patch', f'{k.pk}/', {'program': self.tet})
        self.assertEqual(ActivityLog.objects.get(action='customer.program').changes, {'program': ['Sẹo BS Kiên', 'Đón Tết']})
        self.set(lead_need_program=True)
        self.crm('truc', 'post', '', {'full_name': 'C', 'phone': '0922222222', 'source': 'facebook'}, 400)
        self.crm('truc', 'post', '', {'full_name': 'C', 'phone': '0922222222', 'source': 'gioi_thieu'}, 201)
        self.call('lead', 'delete', f'programs/{self.tet}/', code=400)

    def test_touch_again(self):
        old = self.lead(self.m - timedelta(days=40))
        r = self.call('truc', 'post', 'touches/', {'customer': old.pk, 'program': self.tet, 'source': 'tiktok'}, 201)
        self.assertEqual((r['moved'], r['program']), (False, 'Sẹo BS Kiên'))
        self.set(lead_first=False)
        self.assertTrue(self.call('truc', 'post', 'touches/', {'customer': old.pk, 'program': self.tet, 'source': 'tiktok'}, 201)['moved'])
        self.assertEqual(self.got(P.first_of(timezone.localdate()), p=self.tet, pf='tt')[0], 1)
        self.assertEqual(len(self.crm('truc', 'get', f'{old.pk}/')['touches']), 2)
        self.call('viet', 'post', 'touches/', {'customer': old.pk}, 403)

    def test_walkin_comes_back_from_facebook(self):
        self.approve()
        c = self.lead(self.m - timedelta(days=40), source='walkin')
        Customer.objects.filter(pk=c.pk).update(program=None)
        self.assertTrue(self.call('truc', 'post', 'touches/', {'customer': c.pk, 'program': self.seo, 'source': 'facebook'}, 201)['moved'])
        self.assertEqual((self.got(self.m)[0], self.got(self.m, pf='')[0], Customer.objects.get(pk=c.pk).ads), (1, 0, self.u['viet']))
        self.crm('truc', 'patch', f'{c.pk}/', {'program': None})
        self.assertIsNone(Customer.objects.get(pk=c.pk).program_at)                          # gỡ ra thì ngày nhắn lại cũng bỏ

    def test_assign(self):
        day = timezone.localdate()
        a = Customer.objects.create(full_name='A', phone='0933333331', source='facebook')
        Customer.objects.create(full_name='B', phone='0933333332', source='gioi_thieu')
        self.assertEqual(self.call('lead', 'get', f'programs/?month={self.key}')['unassigned'], 1)
        self.assertEqual([x['id'] for x in self.call('lead', 'get', f'leads/?month={self.key}&program=none')['results']], [a.pk])
        self.call('viet', 'post', 'leads/assign/', {'items': [{'id': a.pk, 'program': self.seo}]}, 403)
        self.call('lead', 'post', 'leads/assign/', {'items': [{'id': a.pk, 'program': self.seo}]})
        self.assertEqual((Customer.objects.get(pk=a.pk).program_id, self.got(P.first_of(day))[0]), (self.seo, 1))

    def test_source_belongs_to_one_platform(self):
        c = APIClient(); c.force_authenticate(self.u['chu'])
        i = CatalogItem.objects.get(kind='mkt_platform', code='tt')
        r = c.patch(f'/api/cauhinh/catalog/mkt_platform/{i.pk}/', {'data': {**i.data, 'sources': ['tiktok', 'instagram']}}, format='json')
        self.assertIn('Facebook', r.data['detail'])
        r = c.patch(f'/api/cauhinh/catalog/mkt_platform/{i.pk}/', {'data': {'cols': i.data['cols']}}, format='json')
        self.assertEqual(r.data['data']['sources'], ['tiktok'])

    def test_program_end_window(self):
        today = timezone.localdate()
        Program.objects.filter(pk=self.tet).update(start=today - timedelta(days=30), end=today - timedelta(days=5))
        self.assertIn(self.tet, [x['id'] for x in R.choices()])
        self.set(program_after_days=3)
        self.assertNotIn(self.tet, [x['id'] for x in R.choices()])


for _n in [n for n in dir(PlanTests) if n.startswith('test_')]:
    setattr(ResultTests, _n, None)
del PlanTests
