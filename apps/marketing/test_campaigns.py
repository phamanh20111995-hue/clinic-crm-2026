"""Chiến dịch: nhập từ file, quy tắc gom, cộng lên chương trình, kết nối Facebook (gọi giả)."""
import io
import json
import zipfile
from datetime import date, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.chat.models import Notification
from apps.integrations import providers, sync
from apps.integrations.models import Connection, SyncLog

from . import campaigns as C
from . import importer as I
from . import planning as P
from .models import AdCost, AdCreative, Campaign, CampaignDay, ImportBatch, MonthClose, NameRule, PlanLine
from .test_quality import QBase

T = timezone.localdate
HEAD = 'Bắt đầu báo cáo,Kết thúc báo cáo,Tên chiến dịch,Số tiền đã chi tiêu (VND),Lượt hiển thị,Lượt click vào liên kết,Lượt bắt đầu cuộc trò chuyện qua tin nhắn'


def xlsx(rows):
    """File Excel tối giản: chữ dùng chung, số, ngày kiểu số."""
    words, body = [], ''
    for n, r in enumerate(rows, 1):
        cells = ''
        for i, v in enumerate(r):
            ref = f'{chr(65 + i)}{n}'
            if isinstance(v, str):
                words.append(v)
                cells += f'<c r="{ref}" t="s"><v>{len(words) - 1}</v></c>'
            elif v is not None:
                cells += f'<c r="{ref}"><v>{v}</v></c>'
        body += f'<row r="{n}">{cells}</row>'
    ns, f = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"', io.BytesIO()
    with zipfile.ZipFile(f, 'w') as z:
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet {ns}><sheetData>{body}</sheetData></worksheet>')
        z.writestr('xl/sharedStrings.xml', f'<sst {ns}>' + ''.join(f'<si><t>{w}</t></si>' for w in words) + '</sst>')
    return f.getvalue()


class CampBase(QBase):
    def setUp(self):
        super().setUp()
        self.d = [T() - timedelta(days=n) for n in range(3)]
        self.call('lead', 'post', 'campaigns/rules/', {'text': 'SEORO', 'program': self.seo}, 201)

    def csv(self, *rows, head=HEAD):
        return '\n'.join([head, *rows]).encode('utf-8-sig')

    def line(self, day, name, cost=100000, view=1000, click=10, msg=2):
        return f'{day},{day},{name},{cost},{view},{click},{msg}'

    def up(self, raw, save=True, code=None, who='lead', name='bc.csv', **kw):
        return self.call(who, 'post', 'campaigns/import/', {'platform': 'fb', 'file': SimpleUploadedFile(name, raw), **({'save': '1'} if save else {}), **kw}, code or (201 if save else 200), 'multipart')

    def cost(self, day, program=None):
        x = AdCost.objects.filter(program=program or self.seo, platform='fb', date=day).first()
        return x and (x.cost, x.auto)


class FileTests(CampBase):
    def test_parse_values(self):
        for v, want in (('1.234.567', 1234567), ('1,234,567', 1234567), ('1234.56', 1235), ('45.000 ₫', 45000), ('', 0), ('-', 0), ('1.234,5', 1234), (12.0, 12), ('abc', None)):
            self.assertEqual(I.number(v), want, v)
        for v in ('2026-12-21', '21/12/2026', 46377.0, '2026-12-21 00:00:00'):
            self.assertEqual(I.day(v), date(2026, 12, 21), v)
        self.assertEqual((I._id(1.2e17), I._id('c:120211234567890'), I._id('abc')), ('', '120211234567890', ''))

    def test_preview_writes_nothing_then_save(self):
        raw = self.csv(self.line(self.d[1], 'SEORO_Video_V1', 500000), self.line(self.d[1], 'seoro_anh', 200000), self.line(self.d[1], 'test 27/12', 90000), f'{self.d[1]},{self.d[1]},,790000,3000,30,6', self.line('hôm qua', 'SEORO_x'))
        d = self.up(raw, save=False)
        self.assertEqual((d['campaigns'], d['grouped'], d['loose'], d['bad'], d['total'], d['errors'][0]['row']), (3, {'rows': 2, 'cost': 700000}, {'rows': 1, 'cost': 90000, 'names': ['test 27/12']}, 1, 1, 6))
        self.assertEqual((Campaign.objects.count(), AdCost.objects.count(), ImportBatch.objects.count()), (0, 0, 0))
        self.up(raw)
        self.assertEqual(self.cost(self.d[1]), (700000, True))
        x = AdCost.objects.get()
        self.assertEqual((x.view, x.click, x.msg), (2000, 20, 4))
        self.up(raw)                                                                    # nhập lại không cộng đôi
        self.assertEqual((self.cost(self.d[1]), Campaign.objects.count(), CampaignDay.objects.count()), ((700000, True), 3, 3))

    def test_xlsx_and_column_choice(self):
        serial = (self.d[1] - date(1899, 12, 30)).days
        raw = xlsx([['Báo cáo tuần'], ['Day', 'Campaign name', 'Tiêu', 'Impressions'], [serial, 'SEORO_1', 150000, 900], [serial, None, 150000, 900]])
        d = self.up(raw, save=False, name='a.xlsx')
        self.assertEqual((d['lack'], d['columns']['campaign']), (['Chi phí'], 'Campaign name'))
        self.up(raw, name='a.xlsx', code=400)
        cols = {'date': 'Day', 'campaign': 'Campaign name', 'cost': 'Tiêu', 'view': 'Impressions'}
        self.assertEqual(self.up(raw, name='a.xlsx', columns=json.dumps(cols))['total'], 1)
        self.assertEqual(self.cost(self.d[1]), (150000, True))
        self.assertNotIn('lack', self.up(raw, save=False, name='a.xlsx'))                # lần sau tự nhớ cột

    def test_bad_files(self):
        week = f'{self.d[2]},{self.d[0]},SEORO,1,1,1,1'
        self.assertIn('chia theo ngày', self.up(self.csv(week), code=400)['detail'])
        for raw, name in ((b'', 'a.csv'), (b'xx', 'a.xlsx'), (b'a', 'a.pdf'), (b'a', 'a.xls'), (self.csv(), 'a.csv')):
            self.up(raw, code=400, name=name)
        self.up(self.csv(self.line(T() + timedelta(days=3), 'SEORO')), code=400)
        self.up(self.csv(self.line(self.d[1], 'SEORO')), code=400, platform='x')
        self.up(self.csv(self.line(self.d[1], 'SEORO')), who='sale', code=403)

    def test_manual_number_kept_and_restored(self):
        AdCost.objects.create(program_id=self.seo, platform='fb', date=self.d[1], cost=999, msg=7)
        self.assertEqual(self.up(self.csv(self.line(self.d[1], 'SEORO', 5000)))['hand'], 1)
        self.assertEqual(self.cost(self.d[1]), (5000, True))
        b = ImportBatch.objects.get()
        self.assertEqual(self.call('lead', 'get', 'campaigns/import/')[0]['left'], 1)
        self.call('lead', 'delete', f'campaigns/import/{b.pk}/')
        x = AdCost.objects.get()
        self.assertEqual((x.cost, x.msg, x.auto, x.kept), (999, 7, False, None))
        self.assertFalse(ImportBatch.objects.exists())

    def test_closed_month_untouched(self):
        old = P.first_of(P.first_of(T()) - timedelta(days=1))
        MonthClose.objects.create(month=old, rows=[])
        d = self.up(self.csv(self.line(old, 'SEORO', 5000), self.line(self.d[0], 'SEORO', 6000)))
        self.assertEqual((d['locked'], self.cost(old), self.cost(self.d[0])), (1, None, (6000, True)))

    def test_auto_day_cannot_be_typed(self):
        self.approve()
        self.up(self.csv(self.line(self.d[0], 'SEORO', 5000)))
        put = lambda **kw: {'month': self.key, 'cells': [{'program': self.seo, 'platform': 'fb', 'date': str(self.d[0]), **kw}]}
        self.assertIn('không sửa tay', self.call('lead', 'put', 'costs/', put(cost=1), 400)['detail'])
        cells = self.call('lead', 'get', f'costs/?month={self.key}')['cells']
        self.assertTrue(cells[0]['auto'])

    def test_ads_matched_by_id_or_name(self):
        a, b = self.ad(external_id='120210000001'), self.ad(angle='Góc hai', cost=9000000, hook=40)
        head = 'Ngày,Tên chiến dịch,Tên quảng cáo,ID quảng cáo,Chi phí,Lượt hiển thị,Clicks,Lượt phát video trong 3 giây'
        raw = self.csv(f'{self.d[1]},SEORO_1,bất kỳ,120210000001,300000,1000,20,250', f'{self.d[0]},SEORO_1,bất kỳ,120210000001,100000,1000,5,350', f'{self.d[0]},SEORO_1,{b["name"]},,50000,500,1,50', f'{self.d[0]},SEORO_1,lạ,999999999,1,1,1,1', head=head)
        d = self.up(raw)
        self.assertEqual((d['ads'], d['ads_miss']), (2, 1))
        rows = {x['id']: x for x in self.call('lead', 'get', 'ads/')['results']}
        self.assertEqual((rows[a['id']]['cost'], rows[a['id']]['hook'], rows[a['id']]['auto'], rows[b['id']]['cost'], rows[b['id']]['hook']), (400000, 30, True, 50000, 10))
        self.call('lead', 'patch', f'ads/{a["id"]}/', {'cost': 1}, 400)
        self.assertEqual(self.call('lead', 'patch', f'ads/{a["id"]}/', {'cost': 400000, 'freq': 2})['freq'], 2)
        self.call('lead', 'delete', f'campaigns/import/{ImportBatch.objects.get().pk}/')
        b = AdCreative.objects.get(pk=b['id'])
        self.assertEqual((b.cost, b.hook, b.auto), (9000000, 40, False))


class GroupTests(CampBase):
    def test_assign_moves_money(self):
        self.up(self.csv(self.line(self.d[1], 'TET_1', 5000), self.line(self.d[1], 'SEORO_1', 7000)))
        d = self.call('viet', 'get', f'campaigns/?from={self.d[2]}&to={self.d[0]}')
        self.assertEqual((d['loose'], [x['name'] for x in d['results']], d['results'][1]['how']), ({'n': 1, 'cost': 5000}, ['TET_1', 'SEORO_1'], 'SEORO'))
        tet, seo = (x['id'] for x in d['results'])
        go = lambda ids, code=200, **kw: self.call('lead', 'post', 'campaigns/assign/', {'ids': ids, **kw}, code)
        go([tet], program=self.tet)
        self.assertEqual(self.cost(self.d[1], self.tet), (5000, True))
        go([tet, seo], program=self.seo)
        self.assertEqual((self.cost(self.d[1]), self.cost(self.d[1], self.tet)), ((12000, True), None))
        go([tet], skip=True)
        self.assertEqual((self.cost(self.d[1]), C.loose()), ((7000, True), (0, 0)))
        go([tet], program=None)
        self.assertEqual(C.loose(), (1, 5000))
        go([], 400), go([999], 400), go([tet], 400, program=999)
        self.call('bs', 'get', 'campaigns/', code=403)
        self.assertIn('Chưa gom', [t['label'] for t in self.call('lead', 'get', f'month/?month={P.first_of(self.d[1]):%Y-%m}')['todos']])

    def test_rules(self):
        self.up(self.csv(self.line(self.d[1], 'Trẻ Hoá video', 5000), self.line(self.d[1], 'SEORO TREHOA', 100)))
        d = self.call('lead', 'post', 'campaigns/rules/', {'text': 'tre hoa', 'program': self.tet}, 201)
        self.assertEqual((d['n'], {r['text']: r['n'] for r in d['results']}), (1, {'SEORO': 1, 'tre hoa': 1}))
        self.assertEqual(self.cost(self.d[1], self.tet), (5000, True))
        for bad in ({'text': 'ab'}, {'text': 'seoro'}, {'program': 0}, {'text': 'Tré hoá'}):
            self.call('lead', 'post', 'campaigns/rules/', {'text': 'moi', 'program': self.tet, **bad}, 400)
        r = NameRule.objects.get(text='tre hoa')
        self.call('lead', 'patch', f'campaigns/rules/{r.pk}/', {'program': self.seo})
        self.assertEqual((self.cost(self.d[1]), self.cost(self.d[1], self.tet)), ((5100, True), None))
        self.call('lead', 'patch', f'campaigns/rules/{r.pk}/', {'text': 'khong co'})
        self.assertEqual(C.loose(), (1, 5000))
        self.call('lead', 'delete', f'campaigns/rules/{NameRule.objects.get(text="SEORO").pk}/')
        self.assertEqual(Campaign.objects.get(name='SEORO TREHOA').program_id, self.seo)      # đã gom thì giữ
        self.call('sale', 'post', 'campaigns/rules/', {'text': 'moi', 'program': self.tet}, 403)

    def test_longest_rule_wins_and_stopped_program_ignored(self):
        self.call('lead', 'post', 'campaigns/rules/', {'text': 'SEORO_TET', 'program': self.tet}, 201)
        self.up(self.csv(self.line(self.d[1], 'SEORO_TET_1', 10)))
        self.assertEqual(Campaign.objects.get().program_id, self.tet)
        self.call('lead', 'patch', f'programs/{self.tet}/', {'is_active': False, 'reason': 'a', 'lesson': 'b'})
        self.up(self.csv(self.line(self.d[1], 'SEORO_TET_2', 10)))
        self.assertEqual(Campaign.objects.get(name='SEORO_TET_2').program_id, self.seo)


def graph(pages, fail=None):
    """Facebook giả: trả lần lượt theo đường dẫn."""
    calls = []

    def go(token, path, **params):
        calls.append((path, params))
        if fail:
            raise fail
        return pages[path.split('/')[-1]](params)
    go.calls = calls
    return go


class ConnectTests(CampBase):
    KEY = 'mã-bí-mật-0123456789'

    def api(self, who, method, url, data=None, code=200):
        c = APIClient()
        c.force_authenticate(self.u[who])
        with self.captureOnCommitCallbacks(execute=True):
            r = getattr(c, method)(f'/api/integrations/connections/{url}', data, format='json')
        self.assertEqual(r.status_code, code, (url, r.data))
        self.assertNotIn(self.KEY, json.dumps(r.data, default=str))
        return r.data

    def pages(self, cost='1500.4'):
        row = lambda day, i: {'campaign_id': f'12021{i}', 'campaign_name': f'SEORO_{i}', 'ad_id': f'55501{i}', 'ad_name': 'x', 'spend': cost, 'impressions': '1000', 'inline_link_clicks': '9', 'account_currency': 'VND',
                              'date_start': day, 'actions': [{'action_type': 'video_view', 'value': '300'}, {'action_type': 'onsite_conversion.messaging_conversation_started_7d', 'value': '4'}]}
        def insights(p):
            until = json.loads(p['time_range'])['until']
            if not p.get('after'):
                return {'data': [row(until, 1)], 'paging': {'next': 'https://x?access_token=lo', 'cursors': {'after': 'B'}}}
            return {'data': [row(until, 2)], 'paging': {'cursors': {'after': 'C'}}}
        return {'adaccounts': lambda p: {'data': [{'account_id': '111', 'name': 'TK 1', 'currency': 'VND'}, {'account_id': '222', 'name': 'TK 2', 'currency': 'USD'}]},
                'campaigns': lambda p: {'data': [{'id': '120211', 'effective_status': 'ACTIVE'}, {'id': '120212', 'effective_status': 'PAUSED'}]}, 'insights': insights}

    def save(self, code=200, fail=None, **kw):
        g = graph(self.pages(), fail)
        with patch.object(providers, '_graph', g):
            d = self.api('chu', 'post', 'fb_ads/save/', {'token': self.KEY, 'accounts': ['111'], 'times': 4, 'back': 3, **kw}, code)
        return d, g

    def test_only_owner(self):
        self.api('lead', 'get', '', code=403)
        self.assertEqual([r['open'] for r in self.api('chu', 'get', '')['rows']], [True, True, True, False, False, False])
        self.api('chu', 'post', 'tt_ads/check/', {'token': 'x'}, 400)

    def test_connect_and_first_pull(self):
        self.approve()
        PlanLine.objects.update(start=None)
        self.save(400, accounts=[]), self.save(400, accounts=['222']), self.save(400, accounts=['9']), self.save(400, times=3), self.save(400, expires_on=str(T()))
        d, g = self.save(since=str(T() - timedelta(days=9)))
        self.assertEqual([p for p, _ in g.calls].count('act_111/insights'), 4)                # 10 ngày chia hai tuần, mỗi tuần hai trang
        self.assertFalse(any('access_token' in str(p) for p in g.calls))
        c = Connection.objects.get()
        self.assertNotIn(self.KEY, c.secret)
        self.assertEqual((c.status, d['rows'][0]['accounts'][0]['name'], d['logs'][0]['ok']), ('on', 'TK 1', True))
        self.assertEqual(self.cost(T()), (3000, True))
        x = Campaign.objects.get(external_id='120211')
        self.assertEqual((x.program_id, x.is_on, x.account, x.days.get(date=T()).msg), (self.seo, True, '111', 4))
        idle = AdCost.objects.filter(platform='fb', date__lt=T(), cost=0, auto=True)
        self.assertTrue(idle.exists() or T().day == 1)                                       # ngày không chạy ghi 0, không báo thiếu số

    def test_file_campaign_gets_id_later(self):
        self.up(self.csv(self.line(self.d[1], 'SEORO_1', 700)))
        self.save()
        self.assertEqual(Campaign.objects.get(name='SEORO_1').external_id, '120211')
        self.up(self.csv(self.line(self.d[0], 'SEORO_1', 900)))
        self.assertEqual(Campaign.objects.filter(name='SEORO_1').count(), 1)

    def test_lost_and_busy(self):
        self.save()
        c = Connection.objects.get()
        with patch.object(providers, '_graph', graph({}, providers.ConnectError('Bận'))):
            self.assertEqual(sync.run(c.pk), (False, 'Bận'))
        c.refresh_from_db()
        self.assertEqual((c.status, c.error, c.running_since), ('on', 'Bận', None))
        with patch.object(providers, '_graph', graph({}, providers.ConnectError('Hết hạn', lost=True))), self.captureOnCommitCallbacks(execute=True):
            sync.run(c.pk), sync.run(c.pk)
        c.refresh_from_db()
        self.assertEqual((c.status, Notification.objects.filter(recipient=self.u['lead'], notif_type='mkt_connect').count()), ('lost', 1))
        self.assertEqual(self.cost(T()), (3000, True))                                       # số cũ còn nguyên
        with patch.object(providers, '_graph', graph(self.pages('2000'))):
            self.api('chu', 'post', 'fb_ads/run/')
        c.refresh_from_db()
        self.assertEqual((c.status, c.error, self.cost(T())), ('on', '', (4000, True)))

    def test_schedule_pause_off(self):
        self.save(expires_on=str(T() + timedelta(days=5)))
        c, now = Connection.objects.get(), timezone.now()
        self.assertFalse(sync.due(c, now))
        self.assertTrue(sync.due(c, now + timedelta(hours=6, minutes=1)))
        c.error = 'x'
        self.assertTrue(sync.due(c, now + timedelta(hours=1, minutes=1)))
        sync.warn_expiry(), sync.warn_expiry()
        self.assertEqual(Notification.objects.filter(recipient=self.u['chu'], notif_type='mkt_connect').count(), 1)
        Connection.objects.update(running_since=now)
        self.assertFalse(sync.run(c.pk)[0])                                                  # đang chạy thì không chạy chồng
        Connection.objects.update(running_since=None)
        self.api('chu', 'post', 'fb_ads/pause/')
        self.api('chu', 'post', 'fb_ads/run/', code=400)
        self.assertEqual(sync.run_due(), [])
        self.api('chu', 'post', 'fb_ads/resume/')
        self.api('chu', 'post', 'fb_ads/off/')
        self.assertEqual((Connection.objects.count(), self.cost(T()), SyncLog.objects.count() > 0), (0, (3000, True), True))
        self.api('chu', 'post', 'fb_ads/check/', {'token': ''}, 400)

    def test_keep_old_token(self):
        self.save()
        old = Connection.objects.get().secret
        self.save(token='', times=2)
        c = Connection.objects.get()
        self.assertEqual((c.config['times'], sync.unseal(c.secret), sync.unseal(old)), (2, self.KEY, self.KEY))

    def test_facebook_errors_read(self):
        import urllib.error
        def http(code):
            return urllib.error.HTTPError('u', 400, 'x', {}, io.BytesIO(json.dumps({'error': {'code': code, 'message': 'm'}}).encode()))
        for code, lost in ((190, True), (200, True), (17, False), (999, False)):
            with patch('urllib.request.urlopen', side_effect=http(code)), self.assertRaises(providers.ConnectError) as e:
                providers._graph('t', 'me')
            self.assertEqual(e.exception.lost, lost, code)
        with patch('urllib.request.urlopen', side_effect=urllib.error.URLError('x')), self.assertRaises(providers.ConnectError):
            providers._graph('t', 'me')
