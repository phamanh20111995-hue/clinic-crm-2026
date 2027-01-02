"""D3: số bài đăng từ file, người theo dõi, bảng riêng từng kênh, kho tư liệu nối Drive, kết nối TikTok Ads và Fanpage."""
import io
import json
import zipfile
from datetime import date, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.cauhinh.models import CatalogItem
from apps.chat.models import Notification
from apps.customers.test_photo_drive import KEY, Answer, Google
from apps.integrations import gdrive, providers

from . import drive, posts
from .models import Asset, ChannelRow, ContentTask, DriveFolder, DriveMail, PostBatch, PostMatch
from .test_assets import C2Base
from .test_campaigns import xlsx
from .test_quality import QBase

T = timezone.localdate


class D3Base(QBase):
    def post(self, title, ago=3, ch='fb', link='', r=None, type='anh'):
        d = T() - timedelta(days=ago)
        return ContentTask.objects.create(code=f'X{ContentTask.objects.count()}', title=title, type=type, channels=[ch], due=d, status='xong', step_since=timezone.now(), finished_at=timezone.now() - timedelta(days=ago),
                                          links={ch: link} if link else {}, results={ch: r} if r else {})

    def up(self, rows, head, ch='fb', code=None, name='bai.csv', raw=None, **kw):
        raw = raw if raw is not None else '\n'.join(','.join(f'"{c}"' for c in r) for r in [head, *rows]).encode()
        return self.call('viet', 'post', 'posts/import/', {'file': SimpleUploadedFile(name, raw), 'channel': ch, 'as_of': T().isoformat(), **kw}, code or (201 if kw.get('save') else 200), 'multipart')


META = ['ID bài viết', 'Tiêu đề', 'Thời gian đăng', 'Liên kết vĩnh viễn', 'Lượt xem', 'Cảm xúc', 'Bình luận', 'Lượt chia sẻ']


class PostFileTests(D3Base):
    def us(self, ago):
        return f'{T() - timedelta(days=ago):%m/%d/%Y} 03:15'

    def test_match_save_undo_and_memory(self):
        a = self.post('Ca trị sẹo sau 6 tháng', 5, link='https://www.facebook.com/rio/posts/123456789?x=1', r={'view': 10, 'msg': 7})
        b = self.post('Bảng giá tháng này', 9)
        self.post('Bảng giá tháng trước', 60)
        rows = [['123456789', 'Chữ khác hẳn', self.us(5), 'https://facebook.com/rio/posts/123456789', '15.800', '200', '48', '34'],
                ['222222222', 'Bảng giá tháng này. Nhắn tin để được tư vấn', self.us(9), 'https://facebook.com/rio/posts/222222222', '9100', '50', '31', '2'],
                ['333333333', 'Một ngày ở phòng khám', self.us(7), 'https://facebook.com/rio/posts/333333333', '500', '5', '1', '']]
        d = self.up(rows, META)
        self.assertEqual([r['to'] for r in d['rows']], [a.pk, b.pk, 0])
        self.assertEqual([r['date'] for r in d['rows']][0], T() - timedelta(days=5))
        self.assertIn('thay số cũ', d['rows'][0]['by'])
        self.assertFalse(PostBatch.objects.exists())
        r = self.up(rows, META, save='1', picks=json.dumps({'2': 'new'}))
        self.assertEqual((r['n'], r['made']), (3, 1))
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual({k: a.results['fb'].get(k) for k in ('view', 'react', 'msg', 'comment', 'share', 'at')}, {'view': 15800, 'react': 282, 'msg': 7, 'comment': 48, 'share': 34, 'at': T().isoformat()})
        self.assertEqual(b.links['fb'], rows[1][3])
        extra = ContentTask.objects.get(title='Một ngày ở phòng khám')
        self.assertEqual((extra.status, extra.due, extra.type), ('xong', T() - timedelta(days=7), 'anh'))
        self.assertEqual(extra.steps.get().kind, 'dang')
        self.call('lead', 'get', f'tasks/{extra.pk}/')
        d = self.up([[*rows[2][:1], 'Đổi chữ rồi', *rows[2][2:]]], META)
        self.assertEqual((d['rows'][0]['to'], d['rows'][0]['by'][:12]), (extra.pk, 'Nhớ từ lần t'))
        lan = self.call('viet', 'get', 'posts/import/?channel=fb')
        self.assertEqual((len(lan), lan[0]['n']), (1, 3))
        b.results['fb'] = {'view': 1}                                    # sửa tay sau đó thì bỏ lần nhập không đụng
        b.save()
        self.assertEqual(self.call('viet', 'delete', f"posts/import/{lan[0]['id']}/")['n'], 2)
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual((a.results['fb'], b.results['fb'], ContentTask.objects.filter(pk=extra.pk).exists()), ({'view': 10, 'msg': 7}, {'view': 1}, False))

    def test_skip_remembered_and_same_post_twice(self):
        a = self.post('Trị mụn ẩn', 4)
        row = ['9', 'Trị mụn ẩn', self.us(4), '', '100', '1', '1', '1']
        other = ['8', 'Trị mụn ẩn bản 2', self.us(4), '', '90', '1', '1', '1']
        d = self.up([row, other], META)
        self.assertEqual([(r['to'], r['ask']) for r in d['rows']], [(a.pk, False), (0, True)])
        self.up([row, other], META, code=400, save='1', picks=json.dumps({'1': a.pk}))
        self.up([row, other], META, save='1', picks=json.dumps({'1': 0}))
        self.assertIsNone(PostMatch.objects.get(key='id:8').task)
        self.assertEqual(self.up([other], META)['rows'][0]['by'], 'Nhớ từ lần trước')
        self.up([row], META, code=400, save='1', picks=json.dumps({'0': 0}))

    def test_tiktok_file_no_year_and_columns(self):
        a = self.post('Sẹo rỗ có mấy loại', 6, 'tt', type='video')
        d = T() - timedelta(days=6)
        head = ['Time', 'Video title', 'Video link', 'Post time', 'Total likes', 'Total comments', 'Total shares', 'Total views']
        en = f'{["January","February","March","April","May","June","July","August","September","October","November","December"][d.month - 1]} {d.day}'
        raw = xlsx([head, ['x', 'Sẹo rỗ có mấy loại #seoro', 'https://www.tiktok.com/@rio/video/7300000000000000001', en, 800, 92, 50, 86000]])
        r = self.up([], head, 'tt', name='tt.xlsx', raw=raw)
        self.assertEqual((r['columns']['date'], r['rows'][0]['to'], r['rows'][0]['view'], r['rows'][0]['date']), ('Post time', a.pk, 86000, d))
        r = self.up([['a', 'b']], ['Cột A', 'Cột B'])
        self.assertIn('Ngày đăng', r['lack'])
        self.call('bs', 'get', 'posts/import/?channel=fb', code=403)

    def test_dates(self):
        end = date(2027, 1, 2)
        self.assertEqual(posts.days_of(['12/05/2026 10:00', '12/25/2026 10:00'], end), [date(2026, 12, 5), date(2026, 12, 25)])
        self.assertEqual(posts.days_of(['05/12/2026', '25/12/2026'], end), [date(2026, 12, 5), date(2026, 12, 25)])
        self.assertEqual(posts.days_of(['10/12/2026'], end, {date(2026, 10, 12)}), [date(2026, 10, 12)])
        self.assertEqual(posts.days_of(['28 tháng 12', 'Jan 1', '2026-11-03T08:00:00', 'x'], end), [date(2026, 12, 28), date(2027, 1, 1), date(2026, 11, 3), None])
        k = posts.link_key
        self.assertEqual(k('https://www.tiktok.com/@a/video/730?lang=vi'), k('https://tiktok.com/@a/video/730'))
        self.assertEqual(k('https://www.instagram.com/p/Cabc123/'), 'Cabc123')
        self.assertEqual(k('https://www.facebook.com/permalink.php?story_fbid=12345678&id=9'), '12345678')

    def test_manual_edit_marks_date(self):
        a = self.post('Bài tay', 3)
        d = self.call('viet', 'post', f'tasks/{a.pk}/channel/', {'channel': 'fb', 'result': {'view': 5}})
        self.assertEqual(d['results']['fb'], {'view': 5, 'at': T().isoformat()})
        d = self.call('viet', 'post', f'tasks/{a.pk}/channel/', {'channel': 'fb', 'result': {'view': None}})
        self.assertEqual(d['results'], {})


class BoardTests(D3Base):
    def ch(self, code, month=None):
        return next(r for r in self.call('viet', 'get', f'channels/?month={month or f"{T():%Y-%m}"}')['results'] if r['code'] == code)

    def test_fans(self):
        m, last = f'{T():%Y-%m}', f'{T().replace(day=1) - timedelta(days=1):%Y-%m}'
        self.call('viet', 'post', 'channels/tt/fans/', {'month': last, 'n': 42100})
        self.call('viet', 'post', 'channels/tt/fans/', {'month': m, 'n': 45380})
        self.assertEqual(self.ch('tt')['fans'], {'n': 45380, 'before': 42100, 'before_month': last})
        self.call('viet', 'post', 'channels/web/fans/', {'month': m, 'n': 1}, 400)
        self.call('viet', 'post', 'channels/tt/fans/', {'month': '2099-01', 'n': 1}, 400)
        self.assertTrue(self.ch('threads')['idle'])
        self.assertFalse(self.ch('tt')['idle'])

    def test_words_carry_and_search_console(self):
        m, last = f'{T():%Y-%m}', f'{T().replace(day=1) - timedelta(days=1):%Y-%m}'
        p = lambda month, name, **d: self.call('viet', 'post', 'channels/web/rows/', {'month': month, 'board': 'tk', 'name': name, 'data': d}, 201)
        p(last, 'trị sẹo rỗ hà nội', rank=9, click=300, view=4000)
        p(last, 'trị nám', rank=20, click=1, view=40)
        r = self.ch('web')['rows']
        self.assertEqual([(x['name'], x['id'], x['before']) for x in r], [('trị sẹo rỗ hà nội', None, 9), ('trị nám', None, 20)])
        self.call('viet', 'post', 'channels/web/stop/', {'name': 'trị nám'})
        csv = 'Top queries,Clicks,Impressions,CTR,Position\nTrị sẹo rỗ Hà Nội,412,5200,7.9%,6.24\ntrị mụn ẩn,74,1600,4%,18\n'.encode()
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            z.writestr('Chart.csv', 'Date,Clicks\n2026-12-01,5\n')
            z.writestr('Queries.csv', csv)
        f = lambda **kw: self.call('viet', 'post', 'channels/web/words/', {'month': m, 'file': SimpleUploadedFile('sc.zip', b.getvalue()), **kw}, 201 if kw else 200, 'multipart')
        d = f()
        self.assertEqual([(x['name'], x['mine']) for x in d['rows']], [('Trị sẹo rỗ Hà Nội', True), ('trị mụn ẩn', False)])
        f(save='1', picks=json.dumps(['Trị sẹo rỗ Hà Nội']))
        r = self.ch('web')['rows']
        self.assertEqual([(x['data']['rank'], x['before'], x['data']['click']) for x in r], [(6.2, 9, 412)])

    def test_map_waiting_send_live(self):
        m = f'{T():%Y-%m}'
        from apps.accounts.models import Clinic
        Clinic.objects.create(name='RIO HN')
        rows = self.ch('gg')['rows']
        self.assertTrue(rows and all(r['id'] is None for r in rows))
        r = self.call('viet', 'post', 'channels/gg/rows/', {'month': m, 'board': 'bd', 'clinic': rows[0]['clinic'], 'data': {'star': 4.7, 'new': 12, 'wait': 2}}, 201)
        self.call('viet', 'patch', f"channels/rows/{r['id']}/", {'data': {'star': 5.5}}, 400)
        self.assertEqual(self.ch('gg')['wait'], 2)
        self.assertTrue(any(x['label'] == 'Đánh giá' for x in self.call('lead', 'get', f'month/?month={m}')['todos']))
        self.call('viet', 'patch', f"channels/rows/{r['id']}/", {'data': {'wait': 0}})
        self.assertEqual((self.ch('gg')['wait'], self.ch('gg')['rows'][0]['data']['star']), (0, 4.7))
        self.call('viet', 'post', 'channels/zl/rows/', {'month': m, 'board': 'tin', 'name': 'Tin', 'day': T().isoformat(), 'data': {'sent': 10, 'open': 20}}, 400)
        self.call('viet', 'post', 'channels/zl/rows/', {'month': m, 'board': 'tk', 'name': 'x', 'data': {'rank': 1}}, 400)
        t = self.post('Hỏi đáp sẹo', 0, 'tt', type='live')
        row = self.ch('tt')['rows'][0]
        self.assertEqual((row['task'], row['id']), (t.pk, None))
        self.call('viet', 'post', 'channels/tt/rows/', {'month': m, 'board': 'live', 'name': row['name'], 'day': row['day'].isoformat(), 'task': t.pk, 'data': {'view': 1840}}, 201)
        r = self.ch('tt')['rows']
        self.assertEqual((len(r), r[0]['data']), (1, {'view': 1840}))
        self.call('viet', 'delete', f"channels/rows/{r[0]['id']}/", code=204)

    def test_settings_and_deadline(self):
        t = self.post('Video chưa số', 0, 'tt', type='video')
        self.assertEqual(self.ch('tt')['lose'], t.due + timedelta(days=60))
        i = CatalogItem.objects.get(kind='mkt_channel', code='fb')
        self.assertEqual((i.data['board'], i.data['fans'], i.data['keep']), ('live', True, 0))


ROOT = 'bonho0000000001'


class Kho(Google):
    """Thêm: liệt kê theo thư mục, chủ thư mục, ảnh xem nhanh."""
    def __call__(self, req, timeout=0):
        from urllib.parse import parse_qs, urlsplit
        u = urlsplit(req.full_url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.netloc.endswith('googleusercontent.com'):
            return Answer(b'\xff\xd8\xff' + b'x' * 20)
        if u.path.endswith('/files') and q.get('q', '').endswith('in parents and trashed = false'):
            pk = q['q'].split("'")[1]
            return Answer({'files': [f for f in self.files.values() if pk in f['parents'] and not f.get('trashed')]})
        return super().__call__(req, timeout)


class DriveKhoTests(C2Base):
    def setUp(self):
        C2Base.setUp(self)
        self.g = Kho()
        gdrive._tokens.clear()
        p = patch.object(gdrive, 'urlopen', self.g)
        p.start()
        self.addCleanup(p.stop)
        self.f = self.g.add('Ảnh ca sẹo', ROOT, owners=[{'emailAddress': 'kho1@gmail.com'}])
        self.a = self.g.add('IMG_1.jpg', self.f, b'anh1', thumbnailLink='https://lh3.googleusercontent.com/a=s220')
        sub = self.g.add('Tháng 12', self.f)
        self.b = self.g.add('VID_2.mp4', sub, b'video2', mime='video/mp4')
        self.g.add('IMG_1 ban sao.jpg', self.f, b'anh1')
        self.g.add('ghi chu', self.f, b'x', mime='application/vnd.google-apps.document')

    def nối(self, **kw):
        self.call('chu', 'post', 'drive/key/', {'key': KEY})
        return self.call('chu', 'post', 'drive/mails/', {'mail': 'kho1@gmail.com', 'name': 'Ảnh ca', 'keeper': self.u['viet'].pk, 'links': [f'https://drive.google.com/drive/folders/{self.f}'], **kw})

    def kho(self, **q):
        return self.call('viet', 'get', 'assets/?' + '&'.join(f'{k}={v}' for k, v in q.items()))

    def test_connect_and_pull(self):
        self.call('lead', 'get', 'drive/', code=403)
        self.call('chu', 'post', 'drive/key/', {'key': '{}'}, 400)
        d = self.nối()
        self.assertNotIn('PRIVATE', json.dumps(d, default=str))
        f = d['mails'][0]['folders'][0]
        self.assertEqual((f['name'], f['n'], f['skipped'], f['has_customer']), ('Ảnh ca sẹo', 2, 1, True))
        k = self.kho()
        self.assertEqual((k['total'], k['fresh'], {a['name'] for a in k['results']}), (2, 2, {'IMG_1', 'VID_2'}))
        a = next(a for a in k['results'] if a['name'] == 'IMG_1')
        self.assertEqual((a['block'], a['mail'], bool(a['thumb']), a['preview']), ('Chưa ghi khách cho dùng tới khi nào', 'kho1@gmail.com', True, 'image'))
        url = a['url'].replace('http://testserver', '')
        r = Client().get(url)
        self.assertEqual(b''.join(r.streaming_content), b'anh1')
        self.assertEqual(Client().get(url.split('?')[0]).status_code, 403)
        r = Client().get(url, HTTP_RANGE='bytes=1-2')
        self.assertEqual((r.status_code, b''.join(r.streaming_content)), (206, b'nh'))
        drive.run()
        self.assertEqual(Asset.objects.count(), 2)

    def test_arrange_use_and_gone(self):
        self.nối()
        ids = [a['id'] for a in self.kho()['results']]
        t = self.new()
        self.call('viet', 'post', f"tasks/{t['id']}/sources/", {'items': [{'asset': ids[0]}]}, 400)
        self.call('viet', 'post', 'assets/arrange/', {'ids': ids, 'name': 'Ca sẹo rỗ', 'service': None, 'consent_open': True})
        self.assertEqual([a['name'] for a in self.kho()['results']], ['Ca sẹo rỗ, 1', 'Ca sẹo rỗ, 2'])
        d = self.call('viet', 'post', f"tasks/{t['id']}/sources/", {'items': [{'asset': ids[0]}, {'asset': ids[1]}]})
        self.assertIn('/media/drive-kho/', d['sources'][-1]['url'])
        self.call('viet', 'delete', f'assets/{ids[1]}/', code=400)
        self.call('viet', 'post', f'assets/{ids[1]}/version/', {'link': 'https://x.vn/a'}, 400)
        self.g.files[self.a]['trashed'] = True
        drive.run()
        a = Asset.objects.get(drive_id=self.a)
        self.assertEqual((a.drive_gone, a.tasks.count()), (True, 1))
        self.assertEqual(next(x for x in self.kho()['results'] if x['id'] == a.pk)['block'], 'File không còn trên Drive')
        self.g.files[self.a]['trashed'] = False
        drive.run()
        a.refresh_from_db()
        self.assertEqual((a.drive_gone, a.name), (False, a.name))

    def test_lost_then_back(self):
        self.nối()
        gone = self.g.files.pop(self.f)
        drive.run()
        m = DriveMail.objects.get()
        self.assertTrue(m.lost_at)
        self.assertEqual(Asset.objects.filter(drive_gone=True).count(), 0)
        self.assertEqual(Notification.objects.filter(recipient=self.u['lead'], title__contains='mất quyền').count(), 1)
        drive.run()
        self.assertEqual(Notification.objects.filter(recipient=self.u['lead'], title__contains='mất quyền').count(), 1)
        self.assertTrue(any('mất quyền xem' in x['text'] for x in self.call('lead', 'get', f'month/?month={T():%Y-%m}')['todos']))
        self.g.files[self.f] = gone
        drive.run()
        m.refresh_from_db()
        self.assertIsNone(m.lost_at)

    def test_rules_filters_and_mail_checks(self):
        self.nối()
        f = DriveFolder.objects.get()
        self.call('chu', 'patch', f'drive/folders/{f.pk}/', {'kind': 'video', 'has_customer': False})
        k = self.kho(kind='video', place=f.mail_id, q='anh ca seo')
        self.assertEqual((k['total'], k['results'][0]['block']), (2, ''))
        self.assertEqual((self.kho(place=0)['total'], self.kho(loc='xep')['total'], self.kho(loc='tot')['total']), (0, 2, 0))
        self.call('chu', 'post', 'drive/mails/', {'mail': 'khac@gmail.com', 'keeper': self.u['viet'].pk, 'links': [self.f]}, 400)
        self.call('chu', 'post', 'drive/mails/', {'mail': 'khac@gmail.com', 'keeper': self.u['viet'].pk, 'links': ['https://drive.google.com/drive/folders/khongcothumuc1']}, 400)
        self.call('chu', 'patch', f'drive/mails/{f.mail_id}/', {'on': False, 'quota': '11 / 15 GB'})
        self.assertFalse(DriveMail.objects.get().is_active)
        self.call('chu', 'delete', f'drive/mails/{f.mail_id}/')
        self.assertEqual(Asset.objects.count(), 0)
        self.assertFalse(self.call('chu', 'post', 'drive/off/')['on'])


class ConnectD3Tests(D3Base):
    def api(self, kind, action, data, code=200):
        self.client.force_authenticate(self.u['chu'])
        r = self.client.post(f'/api/integrations/connections/{kind}/{action}/', data, format='json')
        self.assertEqual(r.status_code, code, r.data)
        return r.data

    def test_tiktok(self):
        day = T() - timedelta(days=1)

        def tk(token, path, **p):
            if path == 'advertiser/info':
                return {'list': [{'advertiser_id': i, 'name': f'TK {i}', 'currency': 'VND'} for i in p['advertiser_ids']]}
            return {'list': [{'dimensions': {'ad_id': '11', 'stat_time_day': f'{day} 00:00:00'}, 'metrics': {'campaign_id': '99', 'campaign_name': 'TT_SEO', 'ad_name': 'm1', 'spend': '150000.00', 'impressions': '900', 'clicks': '12'}}], 'page_info': {'total_page': 1}}
        with patch.object(providers, '_tiktok', tk):
            self.api('tt_ads', 'check', {'token': 'a' * 20}, 400)
            self.assertEqual(self.api('tt_ads', 'check', {'token': 'a' * 20, 'ids': ['712345']})['accounts'][0]['name'], 'TK 712345')
            self.api('tt_ads', 'save', {'token': 'a' * 20, 'accounts': ['712345'], 'times': 4, 'back': 3, 'since': day.isoformat()})
        from .models import CampaignDay
        x = CampaignDay.objects.get(campaign__name='TT_SEO')
        self.assertEqual((x.cost, x.view, x.click, x.campaign.platform), (150000, 900, 12, 'tt'))

    def test_page(self):
        a = self.post('Ca trị sẹo sau 6 tháng', 2)
        stamp = f'{T() - timedelta(days=2)}T03:00:00+0000'

        def graph(token, path, **p):
            if path == 'me/accounts':
                return {'data': [{'id': '5', 'name': 'RIO', 'instagram_business_account': {'id': '6', 'username': 'rio'}}]}
            if path == '5':
                return {'access_token': 'trang', 'followers_count': 18965, 'instagram_business_account': {'id': '6', 'followers_count': 6244}}
            self.assertEqual(token, 'trang')
            if path == '5/published_posts':
                return {'data': [{'id': '5_777777', 'created_time': stamp, 'message': 'Ca trị sẹo sau 6 tháng nè', 'permalink_url': 'https://www.facebook.com/5/posts/777777', 'shares': {'count': 4}, 'comments': {'summary': {'total_count': 3}},
                                  'reactions': {'summary': {'total_count': 20}}, 'insights': {'data': [{'name': 'post_media_view', 'values': [{'value': 999}]}]}},
                                 {'id': '5_888888', 'created_time': stamp, 'message': 'Bài lạ', 'permalink_url': 'https://www.facebook.com/5/posts/888888'}]}
            return {'data': []}
        with patch.object(providers, '_graph', graph):
            self.assertIn('@rio', self.api('fb_page', 'check', {'token': 'a' * 20})['accounts'][0]['more'])
            self.api('fb_page', 'save', {'token': 'a' * 20, 'accounts': ['5'], 'times': 4, 'back': 3, 'since': None})
        a.refresh_from_db()
        self.assertEqual((a.results['fb']['view'], a.results['fb']['react'], a.links['fb'][-6:]), (999, 27, '777777'))
        self.assertEqual({r.channel: r.data['n'] for r in ChannelRow.objects.filter(board='fan')}, {'fb': 18965, 'ig': 6244})
        self.assertEqual(ContentTask.objects.filter(title='Bài lạ').count(), 0)
        self.assertEqual(self.call('viet', 'get', 'posts/import/?channel=fb'), [])
