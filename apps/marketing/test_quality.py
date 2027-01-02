"""Mẫu quảng cáo, chấm bài, quay dựng, họp tuần, bộ nội dung mẫu."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import ActivityLog
from apps.cauhinh.models import CatalogItem
from apps.cauhinh.services import clear_cache
from apps.chat.models import Notification
from apps.customers.models import Customer

from . import planning as P
from . import test_plans, tests as base
from .models import AdCreative, ContentTask, Decision, Lesson
from .test_assets import C2Base

T = timezone.localdate
PLAN = {k: getattr(test_plans.PlanTests, k) for k in ('body', 'draft', 'act', 'approve')}
LINKS = {'fb': 'https://a.vn/1', 'zl': 'https://a.vn/2'}


class QBase(C2Base):
    body, draft, act, approve = PLAN.values()

    def setUp(self):
        super().setUp()
        self.m = P.first_of(T())
        self.key = f'{self.m:%Y-%m}'
        self.seo = self.call('lead', 'post', 'programs/', {'name': 'Sẹo BS Kiên', 'info': {'khach': 'Nam 20 tuổi', 'manh': 'Bác sĩ tự làm'}}, 201)['id']
        self.tet = self.call('lead', 'post', 'programs/', {'name': 'Đón Tết', 'long_term': False}, 201)['id']

    def ad(self, who='lead', code=201, **kw):
        return self.call(who, 'post', 'ads/', {'program': self.seo, 'platform': 'fb', 'angle': 'Nỗi lo sẹo sâu', 'media': 'video', **kw}, code)

    def post(self, ago=10, r=None, **kw):
        """Một bài đã đăng cách đây mấy ngày, có số trên Facebook."""
        t = self.new(channels=['fb'], **kw)
        ContentTask.objects.filter(pk=t['id']).update(status='xong', due=T() - timedelta(days=ago), finished_at=timezone.now() - timedelta(days=ago), results={'fb': r} if r else {})
        return t['id']

    def crm(self, who, method, url, data=None, code=200):
        c = APIClient()
        c.force_authenticate(self.u[who])
        r = getattr(c, method)(f'/api/customers/{url}', data, format='json')
        self.assertEqual(r.status_code, code, (url, r.data))
        return r.data


class AdTests(QBase):
    def test_verdict_follows_plan_and_settings(self):
        self.approve()                                                                  # Facebook 30 triệu, 40 SĐT: tối đa 825.000đ mỗi SĐT
        a = self.ad()
        self.assertEqual((a['name'], a['verdict'][0], round(a['cap'])), (f'{self.m:%y%m}_SeoBSKien_NoiLoSeoSau_Video_V1', 'Chưa đủ số', 825000))
        put = lambda **kw: self.call('lead', 'patch', f'ads/{a["id"]}/', kw)
        d = put(cost=8000000, leads=10, hook=34, hold=20, view=100000, click=1900, freq=2.1)
        self.assertEqual((d['verdict'][0], d['counted_at'], d['freq']), ('Thắng', T(), 2.1))
        self.assertEqual(put(leads=5)['verdict'][0], 'Nên dừng')
        self.assertEqual(put(hook=20)['verdict'][0], 'Mở đầu yếu')
        self.assertEqual(put(freq=3.4)['verdict'][0], 'Đã nhàm')
        self.set(ad_freq=4, ad_hook=15)
        self.assertEqual(self.call('lead', 'get', 'ads/')['results'][0]['verdict'][0], 'Nên dừng')
        self.set(ad_min_cost=9000000)
        self.assertEqual(self.call('lead', 'get', 'ads/')['results'][0]['verdict'][0], 'Chưa đủ số')
        d = put(media='anh')
        self.assertIsNone(d['hook'])
        for bad in ({'hook': 120}, {'cost': -1}, {'click': 200000}, {'platform': 'x'}, {'angle': ' '}, {'counted_at': str(T() + timedelta(days=1))}, {'program': 0}):
            self.call('lead', 'patch', f'ads/{a["id"]}/', bad, 400)
        self.call('lead', 'delete', f'ads/{a["id"]}/', code=400)                          # đã có số thì chỉ tắt
        self.assertTrue(put(is_off=True)['is_off'])

    def test_no_plan_no_verdict_on_price(self):
        self.assertEqual(self.ad(cost=5000000, leads=3)['verdict'][0], 'Chưa có mức')

    def test_version_and_code(self):
        self.ad(external_id='123')
        self.assertEqual(self.ad()['version'], 2)
        self.assertIn('đã gắn', self.ad(code=400, external_id='123')['detail'])
        b = self.ad(angle='Khác')
        self.call('lead', 'delete', f'ads/{b["id"]}/', code=204)

    def test_runner_only_own(self):
        self.approve()                                                                  # viet chạy Facebook, anh chạy Google
        a = self.ad('viet')
        self.ad('viet', 403, platform='gg')
        self.call('anh', 'patch', f'ads/{a["id"]}/', {'cost': 1}, 403)
        self.call('viet', 'patch', f'ads/{a["id"]}/', {'platform': 'gg'}, 403)
        d = self.call('anh', 'get', 'ads/')
        self.assertEqual((d['only'], d['results'][0]['can_edit']), ([f'{self.seo}|gg'], False))
        self.call('bs', 'get', 'ads/', code=403)
        self.call('sale', 'get', 'ads/', code=403)

    def make(self, **kw):
        t = self.new(type='qc', channels=['fb'], program=self.seo, title='Nỗi lo', **kw)
        for _ in range(4):
            t = self.go('chu', t)
        return self.go('chu', t, links={'fb': 'https://a.vn/1'}, checks=base.CHECKS)

    def test_task_becomes_ad_and_remake_is_next_version(self):
        CatalogItem.objects.filter(kind='mkt_dept', code='ads').update(data={'members': [self.u['viet'].pk], 'default': None, 'roles': []})
        clear_cache()
        t = self.make()
        self.assertEqual(t['status'], 'xong')
        a = AdCreative.objects.get()
        self.assertEqual((a.angle, a.version, a.media, a.maker, a.platform, a.task_id), ('Nỗi lo', 1, 'anh', self.u['anh'], 'fb', t['id']))
        self.make(ad_parent=a.pk)
        self.assertEqual(sorted(AdCreative.objects.values_list('angle', 'version')), [('Nỗi lo', 1), ('Nỗi lo', 2)])
        self.go('lead', t, 'reopen', reason='x')
        t = self.call('lead', 'get', f'tasks/{t["id"]}/')
        self.go('chu', t, links={'fb': 'https://a.vn/1'}, checks=base.CHECKS)
        self.assertEqual(AdCreative.objects.count(), 2)                                 # đăng lại không sinh mẫu trùng

    def test_customer_from_ad(self):
        a, b = self.ad(), self.ad(platform='fb', program=self.tet, angle='Tết')
        self.u['truc'] = User.objects.create_user(username='truc', email='truc@t.local', password='x', role='TRUC_PAGE', first_name='truc')
        c = self.crm('truc', 'post', '', {'full_name': 'K', 'phone': '0912345678', 'source': 'facebook', 'origin': f'ad:{a["id"]}'}, 201)
        k = Customer.objects.get(pk=c['id'])
        self.assertEqual((k.program_id, k.mkt_ad_id), (self.seo, a['id']))                # biết mẫu thì biết chương trình
        self.crm('truc', 'post', '', {'full_name': 'K', 'phone': '0912345679', 'source': 'facebook', 'program': self.seo, 'origin': f'ad:{b["id"]}'}, 400)
        self.crm('truc', 'post', '', {'full_name': 'K', 'phone': '0912345679', 'source': 'facebook', 'origin': 'ad:9999'}, 400)
        rows = {x['id']: x for x in self.call('lead', 'get', 'ads/')['results']}
        self.assertEqual((rows[a['id']]['leads'], rows[a['id']]['linked'], rows[b['id']]['leads']), (1, 1, 0))
        self.assertEqual(self.call('lead', 'patch', f'ads/{a["id"]}/', {'leads': 7})['leads'], 7)
        self.call('lead', 'delete', f'ads/{a["id"]}/', code=400)
        self.assertEqual(self.crm('chu', 'get', f'{k.pk}/')['origin']['key'], f'ad:{a["id"]}')
        keys = [x['key'] for x in self.call('truc', 'get', 'choices/')['origins']]
        self.assertIn(f'ad:{a["id"]}', keys)


class PostTests(QBase):
    def test_score_against_same_channel_and_type(self):
        full = {'view': 1000, 'save': 5, 'share': 3, 'comment': 2, 'msg': 1}
        a, b = self.post(r=full, stage='qt'), self.post(r={**full, 'save': 15}, stage='qt')
        rows = lambda: {x['id']: x for x in self.call('viet', 'get', 'posts/')['results']}
        self.assertEqual(rows()[a]['verdict'][0], 'Ít bài để so')
        c = self.post(r={**full, 'save': 0, 'share': 0}, stage='qt')
        d = self.post(ago=2, r={**full, 'save': 99}, stage='qt')
        e, f = self.post(), self.post(r={'view': 9000}, stage='qd')
        v = rows()
        self.assertEqual([v[x]['verdict'][0] for x in (a, b, c, d, e, f)], ['Bình thường', 'Tốt', 'Kém', 'Chưa đủ 7 ngày', 'Chưa nhập số', 'Thiếu số để chấm'])
        self.assertEqual((round(v[b]['value']), round(v[b]['ratio'], 1)), (20, 3.3))        # 20 so với giữa của 10 và 2
        i = CatalogItem.objects.get(kind='mkt_stage', code='qt')
        i.data = {'by': 'view'}
        i.save()
        clear_cache()
        self.assertEqual(rows()[b]['by_name'], 'Xem')
        self.assertEqual((v[a]['writer_name'], v[a]['maker_name']), ('viet', 'anh'))
        self.assertEqual(len(self.call('viet', 'get', f'posts/?from={T() - timedelta(days=3)}&to={T()}')['results']), 1)
        self.call('viet', 'get', 'posts/?from=x', code=400)

    def test_result_keeps_fields_not_sent(self):
        t = self.post(type='video')
        put = lambda code=200, **r: self.call('viet', 'post', f'tasks/{t}/channel/', {'channel': 'fb', 'result': r}, code)
        put(view=1000, hook=20, full=30, avg=8, len=40)
        d = put(view=1200)
        self.assertEqual(d['results']['fb'], {'view': 1200, 'hook': 20, 'full': 30, 'avg': 8, 'len': 40, 'at': T().isoformat()})
        put(400, hook=101)
        put(400, avg=90)
        put(full=None)
        m = self.call('lead', 'get', 'media/')
        self.assertEqual((m['videos'][0]['video'][0], m['people'][0]['name'], m['people'][0]['points']), ('Mở đầu yếu', 'Chưa giao ai', 3))

    def test_media_counts_one_design_once(self):
        t = self.post()
        ContentTask.objects.filter(pk=t).update(back_count=2)
        k = self.post(type='qc', program=self.seo)
        for pf in ('fb', 'tt'):
            AdCreative.objects.create(program_id=self.seo, platform=pf, month=self.m, angle='A', media='anh', task_id=k, maker=self.u['anh'], cost=9000000)
        p = self.call('lead', 'get', 'media/')['people']
        self.assertEqual([(x['name'], x['image'], x['points'], x['back'], x['won'], x['judged']) for x in p], [('anh', 2, 2, 2, 0, 2)])

    def test_customer_from_post(self):
        t = self.post(r={'view': 100})
        self.u['truc'] = User.objects.create_user(username='truc', email='truc@t.local', password='x', role='TRUC_PAGE', first_name='truc')
        self.crm('truc', 'post', '', {'full_name': 'K', 'phone': '0912345678', 'source': 'facebook', 'origin': f'post:{t}:fb'}, 201)
        self.crm('truc', 'post', '', {'full_name': 'K', 'phone': '0912345677', 'source': 'facebook', 'origin': f'post:{t}:tt'}, 400)
        self.assertEqual(self.call('lead', 'get', 'posts/')['results'][0]['leads'], 1)
        x = next(o for o in self.call('truc', 'get', 'choices/')['origins'] if o['key'].startswith('post'))
        self.assertEqual(x['sources'], ['facebook'])


class MeetingTests(QBase):
    def test_decisions(self):
        body = {'text': 'Thay 3 giây đầu', 'user': self.u['viet'].pk, 'due': str(T())}
        self.call('viet', 'post', 'decisions/', body, 403)
        self.call('lead', 'post', 'decisions/', {**body, 'user': self.u['sale'].pk}, 400)
        self.call('lead', 'post', 'decisions/', {**body, 'text': ' '}, 400)
        x = self.call('lead', 'post', 'decisions/', body, 201)['id']
        self.assertTrue(Notification.objects.filter(recipient=self.u['viet'], notif_type='mkt_decision').exists())
        n = self.call('viet', 'get', 'team/')
        self.assertEqual((n['counts']['my'], n['decisions'][0]['text']), (1, 'Thay 3 giây đầu'))
        self.call('anh', 'patch', f'decisions/{x}/', {'done': True}, 403)
        self.call('viet', 'patch', f'decisions/{x}/', {'text': 'Khác'}, 403)
        self.assertTrue(self.call('viet', 'patch', f'decisions/{x}/', {'done': True})['done'])
        self.assertEqual(len(self.call('viet', 'get', 'meeting/')['decisions']), 1)
        Decision.objects.update(done_at=None, due=T() - timedelta(days=2))
        self.assertIn('Họp tuần', [t['label'] for t in self.call('lead', 'get', f'month/?month={self.key}')['todos']])
        self.call('lead', 'delete', f'decisions/{x}/', code=204)

    def test_meeting_numbers(self):
        self.approve()
        c = Customer.objects.create(full_name='K', phone='0900000001', source='facebook', program_id=self.seo)
        Customer.objects.filter(pk=c.pk).update(created_at=timezone.now() - timedelta(days=1))
        self.ad(cost=9000000)
        d = self.call('lead', 'get', 'meeting/')
        self.assertEqual((d['now']['leads'], d['prev']['leads'], d['ads'][0]['verdict'][0], d['latest'], (T() - d['end']).days), (1, 0, 'Nên dừng', True, 1))
        self.assertEqual((d['end'] - d['start'], d['start'] - d['prev_end']), (timedelta(days=6), timedelta(days=1)))
        self.assertEqual(self.call('lead', 'get', f'meeting/?week={d["prev_end"]}')['now']['leads'], 0)
        self.call('bs', 'get', 'meeting/', code=403)

    def test_stop_needs_lesson(self):
        url = f'programs/{self.tet}/'
        self.call('lead', 'patch', url, {'is_active': False}, 400)
        self.call('lead', 'patch', url, {'is_active': False, 'reason': 'Hết Tết'}, 400)
        self.call('lead', 'patch', url, {'is_active': False, 'reason': 'Hết Tết', 'lesson': 'Đăng sớm hơn 10 ngày'})
        x = Lesson.objects.get()
        self.assertEqual((x.text, x.program_id), ('Đăng sớm hơn 10 ngày', self.tet))
        self.assertEqual(ActivityLog.objects.get(action='mkt.program.stop').reason, 'Hết Tết')
        d = self.call('lead', 'get', url)
        self.assertEqual((d['lessons'][0]['source'], d['used']), ('Đón Tết', 1))
        self.call('lead', 'patch', url, {'is_active': True})
        self.call('viet', 'post', 'lessons/', {'text': 'a'}, 403)
        y = self.call('lead', 'post', 'lessons/', {'text': 'Đăng 19 giờ', 'source': 'Kênh TikTok'}, 201)
        self.assertEqual(self.call('lead', 'patch', f'lessons/{y["id"]}/', {'text': 'Đăng 20 giờ'})['text'], 'Đăng 20 giờ')
        self.call('lead', 'delete', f'lessons/{y["id"]}/', code=204)


class TemplateTests(QBase):
    def items(self, **kw):
        return [{'title': 'Hiểu đúng về sẹo', 'type': 'video', 'channels': ['tt', 'fb'], 'due': str(T() + timedelta(days=14)), 'time': '19:00', 'stage': 'biet', 'pillar': 'kt'},
                {'title': 'Ca thực tế', 'type': 'anh', 'channels': ['fb'], 'due': str(T() + timedelta(days=16)), **kw}]

    def test_batch(self):
        d = self.call('lead', 'post', 'tasks/batch/', {'program': self.seo, 'items': self.items()}, 201)
        t = ContentTask.objects.get(pk=d['ids'][0])
        self.assertEqual((d['n'], t.status, t.brief, t.program_id, t.steps.count() > 3), (2, 'cho', {'aud': 'Nam 20 tuổi', 'proof': 'Bác sĩ tự làm'}, self.seo, True))
        e = self.call('lead', 'post', 'tasks/batch/', {'program': self.seo, 'items': self.items(channels=[])}, 400)
        self.assertIn('Việc 2: Chọn ít nhất một kênh', e['detail'])
        self.call('lead', 'post', 'tasks/batch/', {'program': self.seo, 'items': self.items(due=str(T() - timedelta(days=1)))}, 400)
        self.call('bs', 'post', 'tasks/batch/', {'program': self.seo, 'items': self.items()}, 403)
        self.assertEqual(ContentTask.objects.count(), 2)

    def test_with_program(self):
        p = self.call('lead', 'post', 'programs/', {'name': 'Mụn', 'tasks': self.items()}, 201)
        self.assertEqual((p['made'], ContentTask.objects.filter(program=p['id']).count()), (2, 2))
        self.call('lead', 'post', 'programs/', {'name': 'Nám', 'tasks': self.items(type='x')}, 400)
        self.assertNotIn('Nám', [x['name'] for x in self.call('lead', 'get', 'programs/')['results']])
        self.assertEqual(self.call('lead', 'patch', f'programs/{self.seo}/', {'tasks': self.items()})['made'], 2)
        self.assertEqual(self.call('lead', 'get', f'programs/{self.seo}/')['stages'], {'biet': 1, '': 1})

    def test_catalog(self):
        c = APIClient()
        c.force_authenticate(self.u['lead'])
        url = '/api/cauhinh/catalog/mkt_template/'
        rows = c.get(url).data
        self.assertEqual([len(r['data']['items']) for r in rows], [6, 4, 2])
        one = {'title': 'A {dv}', 'type': 'anh', 'stage': 'qd', 'pillar': 'ud', 'days': 9, 'channels': ['fb']}
        put = lambda **kw: c.patch(f'{url}{rows[0]["id"]}/', {'data': {'items': [{**one, **kw}]}}, format='json')
        self.assertEqual(put().status_code, 200)
        for bad in ({'title': ''}, {'type': 'x'}, {'channels': []}, {'stage': 'x'}, {'days': -1}):
            self.assertEqual(put(**bad).status_code, 400, bad)
        # sửa quy trình không làm mất ô tính sản lượng
        i = CatalogItem.objects.get(kind='mkt_type', code='video')
        self.assertEqual(c.patch(f'/api/cauhinh/catalog/mkt_type/{i.pk}/', {'data': {'steps': i.data['steps']}}, format='json').data['data']['out'], 'video')

    def test_old_catalog_gets_new_fields(self):
        from apps.cauhinh.catalog import seed_catalogs
        for i in CatalogItem.objects.filter(kind__in=('mkt_type', 'mkt_stage', 'mkt_channel')):
            i.data = {k: v for k, v in i.data.items() if k not in ('out', 'by', 'sources')}
            i.save()
        seed_catalogs()
        get = lambda k, c: CatalogItem.objects.get(kind=k, code=c).data
        self.assertEqual((get('mkt_type', 'qc')['out'], get('mkt_stage', 'qd')['by'], get('mkt_channel', 'ig')['sources'], get('mkt_type', 'web')['out']), ('qc', 'msg', ['instagram'], ''))
