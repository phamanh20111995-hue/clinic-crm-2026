"""Chương trình, kế hoạch tháng, chi phí: duyệt, mượn tháng trước, quyền, khoá ngày."""
from datetime import timedelta

from django.test import override_settings
from django.utils import timezone

from apps.audit.models import ActivityLog
from apps.cauhinh.models import CatalogItem
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification

from . import planning
from .models import AdCost, Plan, Program
from .tests import MarketingTests

T = timezone.localdate


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class PlanTests(MarketingTests):
    def setUp(self):
        super().setUp()
        self.m = planning.first_of(T())
        self.key, self.nxt = f'{self.m:%Y-%m}', f'{planning.next_month(self.m):%Y-%m}'
        self.seo = self.call('lead', 'post', 'programs/', {'name': 'Sẹo BS Kiên', 'doctor': self.u['bs'].pk}, 201)['id']
        self.tet = self.call('lead', 'post', 'programs/', {'name': 'Đón Tết', 'long_term': False}, 201)['id']

    def body(self, d, **kw):
        base = {'stamp': d['plan']['stamp'], 'focus': 'Đẩy sẹo', 'goal': {'arrive': 40, 'close': 50, 'aov': 8000000}, 'other': [{'name': 'Quay dựng', 'amount': 5000000}],
                'content': {'video': 4}, 'items': [
                    {'program': self.seo, 'on': True, 'offer': 'Tặng chiếu đèn', 'condition': 'Đơn từ 10 buổi', 'lines': [
                        {'platform': 'fb', 'runner': self.u['viet'].pk, 'budget': 30000000, 'leads': 40}, {'platform': 'gg', 'runner': self.u['anh'].pk, 'budget': 10000000, 'leads': 10}]},
                    {'program': self.tet, 'on': True, 'offer': 'Lì xì', 'condition': '', 'lines': [{'platform': 'tt', 'runner': None, 'budget': 5000000, 'leads': 5}]}]}
        return {**base, **kw}

    def draft(self, month=None, **kw):
        d = self.call('lead', 'post', 'plans/', {'month': month or self.key})
        return self.call('lead', 'patch', f'plans/{d["plan"]["id"]}/', self.body(d, **kw))

    def act(self, who, d, action, code=200, **kw):
        return self.call(who, 'post', f'plans/{d["plan"]["id"]}/{action}/', kw, code)

    def approve(self, month=None, **kw):
        return self.act('chu', self.act('lead', self.draft(month, **kw), 'submit'), 'approve')

    def cost(self, who, cells, code=200, month=None):
        return self.call(who, 'put', 'costs/', {'month': month or self.key, 'cells': cells}, code)

    def cell(self, day=None, pf='fb', **kw):
        return {'program': self.seo, 'platform': pf, 'date': str(day or T()), **kw}

    # ---- kế hoạch ----
    def test_run_through(self):
        d = self.draft()
        t = d['plan']['totals']
        self.assertEqual((t['ads'], t['all'], t['leads'], t['arrive'], t['close'], t['revenue'], t['cpl']), (45000000, 50000000, 55, 22, 11, 88000000, 818182))
        self.assertEqual((d['missing'], d['can']['edit'], d['can']['approve']), ([], True, False))
        d = self.act('lead', d, 'submit')
        self.assertTrue(Notification.objects.filter(recipient=self.u['chu'], notif_type='mkt_plan').exists())
        self.act('lead', d, 'approve', 400)
        self.assertTrue(self.call('chu', 'get', f'plans/?month={self.key}')['can']['approve'])
        self.act('chu', d, 'note', key='focus', text='Rõ hơn')
        self.act('chu', d, 'approve', 400)                                           # còn góp ý thì không duyệt
        d = self.act('chu', d, 'back', note='Sửa lại')
        self.assertEqual((d['plan']['status'], d['plan']['notes']), ('returned', {'focus': 'Rõ hơn'}))
        self.assertTrue(Notification.objects.filter(recipient=self.u['lead'], title__startswith='Bị trả lại').exists())
        d = self.call('lead', 'get', f'plans/?month={self.key}')
        d = self.act('chu', self.act('lead', d, 'submit'), 'approve')
        self.assertEqual((d['plan']['status'], len(d['log'])), ('approved', 5))
        p = {x['name']: x for x in self.call('viet', 'get', f'programs/?month={self.key}')['results']}
        self.assertEqual((p['Sẹo BS Kiên']['offer'], len(p['Sẹo BS Kiên']['lines'])), ('Tặng chiếu đèn', 2))

    def test_cannot_send_incomplete(self):
        d = self.draft(focus='')
        self.assertIn('trọng tâm', self.act('lead', d, 'submit', 400)['detail'])
        body = self.body(d)
        body['items'][0]['lines'][0]['leads'] = 0
        d = self.call('lead', 'patch', f'plans/{d["plan"]["id"]}/', body)
        self.assertEqual(d['missing'], ['Sẹo BS Kiên, Facebook: thiếu ngân sách hoặc số SĐT.'])
        self.act('lead', d, 'submit', 400)

    def test_bad_input(self):
        d = self.draft()
        url, ok = f'plans/{d["plan"]["id"]}/', self.body(d)
        dup = {**ok, 'items': [{**ok['items'][0], 'lines': [ok['items'][0]['lines'][0]] * 2}]}
        self.assertIn('hai lần', self.call('lead', 'patch', url, dup, 400)['detail'])
        self.call('lead', 'patch', url, {**ok, 'items': [ok['items'][0]] * 2}, 400)
        self.call('lead', 'patch', url, {**ok, 'goal': {'arrive': 400}}, 400)
        self.call('lead', 'patch', url, {**ok, 'items': [{**ok['items'][0], 'lines': [{'platform': 'fb', 'runner': self.u['sale'].pk, 'budget': 1, 'leads': 1}]}]}, 400)
        self.assertIn('Người khác', self.call('lead', 'patch', url, {**ok, 'stamp': 'x'}, 400)['detail'])
        self.assertEqual(len(self.call('lead', 'get', f'plans/?month={self.key}')['plan']['items']), 2)      # lỗi thì bản cũ còn nguyên

    def test_change_mid_month_keeps_old_until_approved(self):
        self.approve()
        d = self.call('lead', 'post', 'plans/', {'month': self.key})
        self.call('lead', 'post', 'plans/', {'month': self.key}, 400)
        self.assertEqual((d['plan']['version'], d['changes'], d['plan']['focus']), (2, [], 'Đẩy sẹo'))
        body = self.body(d)
        body['items'][0]['lines'][0]['budget'] = 35000000
        body['items'][0]['lines'].append({'platform': 'zl', 'runner': None, 'budget': 2000000, 'leads': 3})
        body['items'][1]['on'] = False
        d = self.call('lead', 'patch', f'plans/{d["plan"]["id"]}/', body)
        self.assertEqual(d['changes'], ['Sẹo BS Kiên, Facebook: ngân sách 30.000.000đ sang 35.000.000đ', 'Sẹo BS Kiên: thêm Zalo, ngân sách 2.000.000đ, chưa giao chạy',
                                        'Dừng chương trình Đón Tết'])
        self.assertEqual(len(self.call('lead', 'get', 'costs/')['lines']), 3)
        self.assertIsNone(self.call('chu', 'get', f'programs/?month={self.key}')['from'] and None)
        self.act('chu', self.act('lead', d, 'submit'), 'approve')
        self.assertEqual({(x['name'], x['platform']) for x in self.call('lead', 'get', 'costs/')['lines']},
                         {('Sẹo BS Kiên', 'fb'), ('Sẹo BS Kiên', 'gg'), ('Sẹo BS Kiên', 'zl')})
        self.assertEqual(Plan.objects.filter(status='old').count(), 1)

    def test_next_month_borrows_long_term_only(self):
        """Chưa duyệt kịp: chương trình lâu dài chạy tiếp ngân sách cũ, không quà; theo mùa thì dừng."""
        self.approve()
        Plan.objects.update(month=planning.first_of(self.m - timedelta(days=1)))
        rows = planning.running(self.m)
        self.assertEqual([(i.program.name, x.platform, x.budget, offer) for i, x, offer in rows], [('Sẹo BS Kiên', 'fb', 30000000, ''), ('Sẹo BS Kiên', 'gg', 10000000, '')])
        self.assertTrue(self.call('lead', 'get', f'programs/?month={self.key}')['borrowed'])
        self.assertEqual(planning.running(planning.next_month(self.m)), [])               # tháng chưa tới thì chưa chạy
        save_settings(self.u['chu'], {'mkt.plan_carry': False})
        self.assertEqual(planning.running(self.m), [])
        d = self.call('lead', 'post', 'plans/', {'month': self.key})
        self.assertEqual([(i['name'], i['offer']) for i in d['plan']['items']], [('Sẹo BS Kiên', 'Tặng chiếu đèn')])
        self.assertEqual((d['plan']['focus'], d['changes']), ('', ['Dừng chương trình Đón Tết']))

    def test_owner_plan_goes_live_at_once(self):
        """Chủ doanh nghiệp tự lập thì không phải chờ ai duyệt."""
        d = self.call('chu', 'post', 'plans/', {'month': self.key})
        d = self.call('chu', 'patch', f'plans/{d["plan"]["id"]}/', self.body(d))
        self.assertEqual(self.act('chu', d, 'submit')['plan']['status'], 'approved')

    def test_plan_permissions(self):
        d = self.act('lead', self.draft(), 'submit')
        for who in ('viet', 'sale', 'bs'):
            self.call(who, 'get', 'plans/', code=403)
        self.call('viet', 'post', 'programs/', {'name': 'X'}, 403)
        self.call('lead', 'patch', f'plans/{d["plan"]["id"]}/', self.body(d), 400)
        d = self.act('lead', d, 'pull')
        self.assertEqual(d['plan']['status'], 'draft')
        self.act('lead', d, 'note', 400, key='focus', text='x')
        self.assertIsNone(self.call('lead', 'delete', f'plans/{d["plan"]["id"]}/')['plan'])
        past = f'{planning.first_of(self.m - timedelta(days=1)):%Y-%m}'
        self.call('lead', 'post', 'plans/', {'month': past}, 400)

    # ---- chi phí ----
    def test_costs(self):
        self.approve()
        d = self.cost('viet', [self.cell(cost=850000, msg=12, view=5000)])
        self.assertEqual([x['platform'] for x in d['lines']], ['fb'])                       # chỉ thấy dòng mình chạy
        self.assertEqual((d['cells'][0]['cost'], d['cells'][0]['click']), (850000, None))
        self.cost('viet', [self.cell(cost=0)])
        self.assertEqual((AdCost.objects.get().cost, AdCost.objects.get().msg), (0, 12))      # chỉ đụng ô có gửi
        self.cost('viet', [self.cell(cost=None, msg=None, view=None)])
        self.assertEqual(AdCost.objects.count(), 0)
        self.assertGreaterEqual(ActivityLog.objects.filter(action='mkt.cost').count(), 3)

    def test_cost_guards(self):
        self.approve()
        self.cost('viet', [self.cell(pf='gg', cost=1)], 400)                                  # dòng của người khác
        self.cost('lead', [self.cell(pf='gg', msg=1)], 400)                                   # Google không nhập tin nhắn
        self.cost('lead', [self.cell(T() + timedelta(days=1), cost=1)], 400)
        for bad in (-1, 'a', 1.5, True):
            self.cost('lead', [self.cell(cost=bad)], 400)
        self.cost('lead', [], 400)
        self.cost('sale', [self.cell(cost=1)], 403)
        self.assertEqual(AdCost.objects.count(), 0)

    def test_cost_lock(self):
        self.approve()
        save_settings(self.u['chu'], {'mkt.cost_lock_days': 0})
        yesterday = T() - timedelta(days=1)
        if yesterday.month != T().month:
            self.skipTest('ngày đầu tháng')
        self.assertIn('quá hạn', self.cost('viet', [self.cell(yesterday, cost=1)], 400)['detail'])
        self.cost('viet', [self.cell(cost=1)])
        self.cost('lead', [self.cell(yesterday, cost=1)])

    def test_dropped_line_keeps_its_numbers(self):
        self.approve()
        self.cost('lead', [self.cell(pf='gg', cost=5)])
        d = self.call('lead', 'post', 'plans/', {'month': self.key})
        body = self.body(d)
        body['items'][0]['lines'].pop()
        self.act('chu', self.act('lead', self.call('lead', 'patch', f'plans/{d["plan"]["id"]}/', body), 'submit'), 'approve')
        d = self.call('lead', 'get', 'costs/')
        self.assertEqual([x['start'] for x in d['lines'] if x['platform'] == 'gg'], [None])
        row = next(x for x in self.call('lead', 'get', 'programs/')['results'] if x['id'] == self.seo)
        self.assertEqual([(x['platform'], x['on'], x['cost']) for x in row['lines']], [('fb', True, 0), ('gg', False, 5)])

    # ---- chương trình, nền tảng ----
    def test_program_rules(self):
        self.call('lead', 'post', 'programs/', {'name': 'sẹo bs kiên'}, 400)
        self.approve()
        url = f'programs/{self.seo}/'
        self.assertIn('đang chạy', self.call('lead', 'patch', url, {'is_active': False}, 400)['detail'])
        self.call('lead', 'delete', url, code=400)
        self.assertEqual(self.call('lead', 'patch', url, {'name': 'Sẹo rỗ BS Kiên'})['name'], 'Sẹo rỗ BS Kiên')
        extra = self.call('lead', 'post', 'programs/', {'name': 'Tạm'}, 201)['id']
        self.call('lead', 'delete', f'programs/{extra}/', code=204)
        self.assertEqual(Program.objects.count(), 2)

    def test_platform_rules(self):
        from rest_framework.test import APIClient
        self.approve()
        self.cost('lead', [self.cell(msg=3)])
        c = APIClient()
        c.force_authenticate(self.u['lead'])
        put = lambda code, d: c.patch(f'/api/cauhinh/catalog/mkt_platform/{CatalogItem.objects.get(kind="mkt_platform", code=code).pk}/', d, format='json')
        self.assertIn('đang chạy', put('fb', {'is_active': False}).data['detail'])
        self.assertIn('Tin nhắn', put('fb', {'data': {'cols': ['view']}}).data['detail'])
        self.assertEqual(put('zl', {'is_active': False}).status_code, 200)
        self.assertEqual(c.post('/api/cauhinh/catalog/mkt_platform/', {'name': 'Instagram', 'color': '#be185d', 'data': {'cols': ['msg']}}, format='json').status_code, 201)

    # ---- thông tin chương trình, đặt cho tháng ngay trong form ----
    def test_program_info_and_month(self):
        run = {'month': self.key, 'offer': 'Tặng chiếu đèn', 'condition': '', 'lines': [{'platform': 'fb', 'runner': self.u['viet'].pk, 'budget': 5000000, 'leads': 9}]}
        pid = self.call('lead', 'post', 'programs/', {'name': 'Trẻ hoá', 'info': {'khach': 'Nữ 30 đến 45', 'la': 'bỏ'}, 'start': str(self.m), 'run': run}, 201)['id']
        d = self.call('lead', 'get', f'programs/{pid}/?month={self.key}')
        self.assertEqual((d['info'], d['run']['offer'], d['run']['lines'][0]['budget'], d['plan'], d['months']), ({'khach': 'Nữ 30 đến 45'}, 'Tặng chiếu đèn', 5000000, 'draft', []))
        self.assertEqual({x['name']: x['draft'] for x in self.call('lead', 'get', f'programs/?month={self.key}')['results']}['Trẻ hoá'], 'draft')
        self.assertIsNone(self.call('viet', 'get', f'programs/{pid}/?month={self.key}')['run'])           # nháp thì nhân viên chưa thấy
        self.call('viet', 'patch', f'programs/{pid}/', {'name': 'x'}, 403)
        self.call('lead', 'patch', f'programs/{pid}/', {'info': {'khach': 'Nữ 25 đến 45'}, 'run': {**run, 'offer': 'Quà mới'}})
        self.assertEqual(Plan.objects.count(), 1)
        self.assertEqual(self.call('lead', 'get', f'programs/{pid}/?month={self.key}')['run']['offer'], 'Quà mới')
        self.assertEqual(ActivityLog.objects.get(action='mkt.program.edit').changes, {'Thông tin: Khách phù hợp': ['Nữ 30 đến 45', 'Nữ 25 đến 45']})
        d = self.call('lead', 'get', f'plans/?month={self.key}')
        self.act('lead', self.call('lead', 'patch', f'plans/{d["plan"]["id"]}/', self.body(d)), 'submit')
        self.assertIn('chờ duyệt', self.call('lead', 'patch', f'programs/{pid}/', {'name': 'Đổi tên', 'run': run}, 400)['detail'])
        self.assertEqual(Program.objects.get(pk=pid).name, 'Trẻ hoá')                                 # hỏng phần tháng thì không lưu nửa vời

    def test_program_form_fills_month_goal(self):
        run = {'month': self.key, 'offer': '', 'condition': '', 'lines': [{'platform': 'fb', 'runner': None, 'budget': 5000000, 'leads': 9}]}
        self.call('lead', 'patch', f'programs/{self.seo}/', {'run': run})
        d = self.call('lead', 'get', f'programs/?month={self.key}')
        self.assertEqual({g['at'] for g in d['plan_draft']['gaps']}, {'focus', 'goal'})
        self.call('lead', 'patch', f'programs/{self.seo}/', {'run': {**run, 'common': {'focus': 'Đẩy sẹo', 'goal': {'arrive': 40, 'close': 50, 'aov': 8000000}}}})
        d = self.call('lead', 'get', f'programs/?month={self.key}')
        self.assertEqual((d['plan_draft']['gaps'], d['common']['focus'], d['common']['goal']['aov'], d['plan_draft']['leads'], d['direct']), ([], 'Đẩy sẹo', 8000000, 9, False))
        self.call('lead', 'patch', f'programs/{self.seo}/', {'run': run})                              # không gửi phần chung thì giữ nguyên
        self.assertEqual(self.call('lead', 'get', f'programs/?month={self.key}')['common']['focus'], 'Đẩy sẹo')
        self.assertTrue(self.call('chu', 'get', f'plans/?month={self.key}')['direct'])
        self.assertIsNone(self.call('viet', 'get', f'programs/?month={self.key}')['common'])

    def test_program_change_after_approved(self):
        self.approve()
        run = {'month': self.key, 'offer': 'Quà khác', 'condition': '', 'lines': [{'platform': 'fb', 'runner': None, 'budget': 1000000, 'leads': 2}]}
        self.call('lead', 'patch', f'programs/{self.seo}/', {'run': run})
        d = self.call('lead', 'get', f'plans/?month={self.key}')
        self.assertEqual((d['plan']['version'], len(d['plan']['items'])), (2, 2))                      # bản 2 còn đủ chương trình khác
        self.assertEqual({x['name']: x for x in self.call('viet', 'get', f'programs/?month={self.key}')['results']}['Sẹo BS Kiên']['offer'], 'Tặng chiếu đèn')
        self.assertEqual([x['offer'] for x in self.call('lead', 'get', f'programs/{self.seo}/?month={self.key}')['months']], ['Tặng chiếu đèn'])

    def test_program_dates_and_required(self):
        self.call('lead', 'patch', f'programs/{self.tet}/', {'start': '2026-02-10', 'end': '2026-02-01'}, 400)
        self.call('lead', 'patch', f'programs/{self.tet}/', {'start': '2020-01-01', 'end': '2020-02-01'})
        self.assertTrue(any('thời gian chạy' in x for x in self.draft()['missing']))
        CatalogItem.objects.filter(kind='mkt_program_info', code='khach').update(data={'need': True})
        clear_cache()
        self.assertIn('Khách phù hợp', self.call('lead', 'patch', f'programs/{self.seo}/', {'info': {}}, 400)['detail'])
        self.call('lead', 'patch', f'programs/{self.seo}/', {'is_active': True})
        self.assertIsNone(self.call('lead', 'patch', f'programs/{self.tet}/', {'long_term': True})['end'])


for _n in [n for n in dir(MarketingTests) if n.startswith('test_')]:       # chỉ mượn setUp, không chạy lại bài của lớp cha
    setattr(PlanTests, _n, None)
del MarketingTests
