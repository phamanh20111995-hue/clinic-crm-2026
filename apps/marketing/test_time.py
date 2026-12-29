"""Hạn theo giờ làm việc, tư liệu gốc, nội dung từng ảnh, việc trễ, giao trùng, nhắc hạn, chuyển dữ liệu cũ."""
import json
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.cauhinh.models import CatalogItem
from apps.cauhinh.registry import _span
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification

from . import flow, tests as base
from .clock import Clock
from .models import ContentTask, TaskSource, TaskStep
from .upgrade import upgrade

TZ = timezone.get_current_timezone()
at = lambda d, h, m=0: datetime(2027, 1, d, h, m, tzinfo=TZ)            # 12/01/2027 là thứ Ba


class TimeTests(base.MarketingTests):
    """Chỉ chạy các bài của lớp này, không chạy lại bài của lớp cha."""

    def now(self, moment):
        p = patch('django.utils.timezone.now', return_value=moment)
        p.start()
        self.addCleanup(p.stop)
        return p

    def ends(self, t):
        return [f'{timezone.localtime(s["end"]):%d %H:%M}' for s in t['steps']]

    # ---- đồng hồ ----
    def test_clock(self):
        c = Clock()
        self.assertEqual((c.day, c.back(at(12, 19), 60), c.back(at(12, 16, 30), 120)), (450, at(12, 16, 30), at(12, 14, 30)))
        self.assertEqual(c.back(at(11, 10), 90), at(9, 17, 30))                              # vừa hết đầu sáng thứ Hai thì là chiều thứ Bảy
        self.assertEqual((c.between(at(9, 17), at(11, 9)), c.between(at(10, 8), at(10, 20)), c.between(at(12, 9), at(11, 9))), (60, 0, 0))
        self.assertEqual((c.ahead(at(9, 17), 60), c.ahead(at(10, 9), 30), c.opening(at(10, 9))), (at(11, 9), at(11, 9), at(11, 8, 30)))
        for m in (1, 29, 210, 450, 451, 3000):
            self.assertEqual(c.between(c.back(at(12, 11), m), at(12, 11)), m)
        save_settings(self.u['chu'], {'mkt.work_pm': ['11:00', '17:30'], 'mkt.work_off': []})
        self.assertEqual((Clock().day, Clock().between(at(10, 8), at(10, 20))), (540, 540))   # hai buổi gối nhau thì không đếm hai lần
        for bad in (['12:00', '08:00'], ['x', 'y'], ['08:00'], None):
            with self.assertRaises(ValueError):
                _span(bad)

    def test_create_lays_by_hour(self):
        self.now(at(4, 9))
        t = self.new(due='2027-01-12', time='19:00')
        self.assertEqual(self.ends(t), ['12 09:00', '12 14:30', '12 16:30', '12 19:00'])
        self.assertEqual(self.ends(self.new(due='2027-01-12', time='19:00', minutes={'lead': 30})), ['12 10:30', '12 16:00', '12 16:30', '12 19:00'])
        self.assertEqual(self.ends(self.new(due='2027-01-12'))[-1], '12 17:30')               # chưa ghi giờ đăng
        self.new('viet', 403, due='2027-01-12', minutes={'lead': 30})
        self.new(code=400, due='2027-01-12', minutes={'lead': -5})

    # ---- xem trước ----
    def pre(self, by='lead', code=200, **kw):
        return self.call(by, 'post', 'tasks/preview/', {'type': 'anh', 'due': '2027-01-12', 'time': '19:00', **kw}, code)

    def test_preview_and_pin(self):
        self.now(at(4, 9))
        d = self.pre()
        self.assertEqual((d['start'], d['late'], [s['minutes'] for s in d['steps']]), (at(11, 14), False, [240, 240, 120, 60]))
        d = self.pre(pin={'key': 'viet', 'end': at(11, 17, 30).isoformat()})
        self.assertEqual(([s['minutes'] for s in d['steps']], d['steps'][0]['end']), ([240, 270, 120, 60], at(11, 17, 30)))
        self.assertIn('Phải trước', self.pre(pin={'key': 'viet', 'end': at(13, 9).isoformat()}, code=400)['detail'])
        self.pre(pin={'key': 'dang', 'end': at(12, 9).isoformat()}, code=400)
        self.pre(due='x', code=400)
        self.assertTrue(self.pre(due='2027-01-04')['late'])
        self.pre('bs', 403)

    def test_clash_suggests_free_person(self):
        self.now(at(4, 9))
        CatalogItem.objects.filter(kind='mkt_dept', code='design').update(data={'members': [self.u['anh'].pk, self.u['viet'].pk], 'default': self.u['anh'].pk, 'roles': []})
        clear_cache()
        self.assertIsNone(self.pre()['steps'][1]['clash'])
        t = self.new(title='Banner Tết', due='2027-01-12', time='16:00', who={'viet': None, 'dang': None})
        c = self.pre()['steps'][1]['clash']
        self.assertEqual((c['items'][0]['title'], c['minutes'], c['free']['name']), ('Banner Tết', 150, 'viet'))
        self.assertIsNone(self.pre(who={'tk': self.u['viet'].pk})['steps'][1]['clash'])
        self.assertIsNone(self.pre(task=t['id'], time='16:00')['steps'][1]['clash'])          # không tự trùng với chính nó
        self.pre('viet', 403, task=t['id'])
        save_settings(self.u['chu'], {'mkt.clash': False})
        self.assertIsNone(self.pre()['steps'][1]['clash'])

    # ---- đổi hạn, đổi người một lần ----
    def test_replan(self):
        self.now(at(4, 9))
        t = self.go('viet', self.new(due='2027-01-12', time='19:00'))
        rows = [{'key': s['key'], 'minutes': s['minutes'], 'person': s['assignee']} for s in t['steps'][1:]]
        self.go('viet', t, 'plan', 403, due='2027-01-12', time='19:00', steps=rows)
        self.go('lead', t, 'plan', 400, due='2027-01-12', time='19:00', steps=rows[1:])        # thiếu bước
        self.go('lead', t, 'plan', 400, due='2027-01-02', time='19:00', steps=rows)
        rows[0].update(minutes=60, person=self.u['viet'].pk)
        n = Notification.objects.filter(recipient=self.u['viet'], title__startswith='Đổi hạn').count()
        t = self.go('lead', t, 'plan', due='2027-01-13', time='10:00', steps=rows)
        self.assertEqual((self.ends(t), t['steps'][1]['assignee_name'], t['due'], t['time']), (['12 09:00', '12 16:00', '13 09:00', '13 10:00'], 'viet', date(2027, 1, 13), '10:00'))
        self.assertEqual(Notification.objects.filter(recipient=self.u['viet'], title__startswith='Đổi hạn').count(), n + 1)      # một người một tin
        t = self.call('lead', 'patch', f'tasks/{t["id"]}/', {'time': '15:00'})
        self.assertEqual(self.ends(t)[1:], ['13 10:30', '13 14:00', '13 15:00'])

    # ---- trễ ----
    def test_rescue(self):
        p = self.now(at(11, 9))
        t = self.go('viet', self.new(due='2027-01-12', time='19:00', minutes={'lead': 270, 'dang': 180}))
        self.assertEqual((self.ends(t)[1:], t['tight'], t['late']), (['11 17:30', '12 14:30', '12 19:00'], False, 0))
        self.call('lead', 'get', f'tasks/{t["id"]}/late/?need=120', code=400)
        p.stop()
        self.now(at(12, 9, 30))
        t = self.call('lead', 'get', f'tasks/{t["id"]}/')
        self.assertEqual((t['tight'], t['late'], self.call('anh', 'get', f'tasks/{t["id"]}/')['tight']), (True, 60, False))
        self.call('anh', 'get', f'tasks/{t["id"]}/late/?need=120', code=403)
        self.call('lead', 'get', f'tasks/{t["id"]}/late/?need=0', code=400)
        d = self.call('lead', 'get', f'tasks/{t["id"]}/late/?need=120')
        self.assertEqual((d['done'], d['want'], d['have'], d['ok'], [x['to'] for x in d['steps']], d['due'], d['moved']), (at(12, 11, 30), 450, 270, True, [150, 90], date(2027, 1, 13), True))
        self.assertFalse(self.call('lead', 'get', f'tasks/{t["id"]}/late/?need=900')['ok'])
        self.go('lead', t, 'rescue', 400, need=900, how='keep')
        self.go('lead', t, 'rescue', 400, need=120, how='x')
        self.go('anh', t, 'rescue', 403, need=120, how='keep')
        a = self.go('lead', t, 'rescue', need=120, how='keep')
        self.assertEqual((self.ends(a)[1:], a['late'], a['tight']), (['12 12:00', '12 16:00', '12 19:00'], 0, False))
        self.go('lead', a, 'rescue', 400, need=120, how='move')                               # hết trễ rồi

    def test_rescue_moves_day(self):
        p = self.now(at(8, 9))
        t = self.go('viet', self.new(due='2027-01-09', time='19:00'))
        p.stop()
        self.now(at(9, 16))
        t = self.go('lead', t, 'rescue', need=240, how='move')
        self.assertEqual((t['due'], t['late']), (date(2027, 1, 11), 0))                       # Chủ nhật nghỉ nên sang thứ Hai

    def test_remind_once(self):
        p = self.now(at(11, 9))
        t = self.go('viet', self.new(due='2027-01-12', time='19:00'))
        p.stop()
        count = lambda who, x: Notification.objects.filter(recipient=self.u[who], title__startswith=x).count()
        p = self.now(at(12, 12))
        flow.remind(), flow.remind()
        self.assertEqual((count('anh', 'Sắp tới hạn'), count('lead', 'Trễ hạn')), (1, 0))
        p.stop()
        p = self.now(at(12, 15))
        flow.remind(), flow.remind()
        self.assertEqual((count('anh', 'Trễ hạn'), count('lead', 'Trễ hạn'), count('chu', 'Trễ hạn')), (1, 1, 0))
        self.go('lead', t, 'due', due='2027-01-13')                                            # hạn mới thì được nhắc lại
        p.stop()
        self.now(at(13, 12))
        flow.remind()
        self.assertEqual(count('anh', 'Sắp tới hạn'), 2)

    # ---- giờ làm thật ----
    def test_worked_and_step_times(self):
        p = self.now(at(11, 9))
        t = self.new(due='2027-01-12', time='19:00')
        p.stop()
        p = self.now(at(11, 14))
        t = self.go('viet', t)
        self.assertEqual(t['steps'][0]['worked'], 210)
        t = self.go('anh', t, 'back', to=t['steps'][0]['id'], error='thieu', text='x')
        p.stop()
        self.now(at(11, 15))
        t = self.go('viet', self.go('viet', t, 'fix', fix=t['fixes'][0]['id'], ok=True))
        self.assertEqual(t['steps'][0]['worked'], 270)                                         # cộng cả lần sửa
        self.assertEqual(self.call('lead', 'get', 'step-times/?type=anh'), {'viet': {'n': 1, 'minutes': None}})
        save_settings(self.u['chu'], {'mkt.real_min': 1})
        self.assertEqual(self.call('lead', 'get', 'step-times/?type=anh')['viet']['minutes'], 270)
        self.call('viet', 'get', 'step-times/?type=anh', code=403)

    # ---- tư liệu gốc, nội dung từng ảnh ----
    def test_sources(self):
        body = {'title': 'A', 'type': 'anh', 'channels': ['fb'], 'due': str(self.day), **base.NEED, 'caption': 'Chữ', 'refs': [{'url': 'https://fb.com/1', 'note': 'bố cục'}, {'url': ''}],
                'sources': [{'link': 'https://a.vn/1', 'note': 'ảnh 2'}, {'file': 0}], 'shots': [{'text': 'Tiêu đề', 'pic': 'Nền tím', 'src': 1}, {'text': ''}, {'text': 'B', 'src': 9}]}
        send = lambda code=201, **kw: self.call('lead', 'post', 'tasks/', {'data': json.dumps({**body, **kw}), 'f0': SimpleUploadedFile('goc.jpg', b'x')}, code, 'multipart')
        t = send()
        a, b = t['sources']
        self.assertEqual((a['name'], a['note'], b['name'], b['kind'], len(t['refs']), len(t['shots']), t['caption']), ('https://a.vn/1', 'ảnh 2', 'goc.jpg', 'file', 1, 2, 'Chữ'))
        self.assertEqual([x['src'] for x in t['shots']], [b['id'], None])
        self.assertNotIn('goc', TaskSource.objects.get(pk=b['id']).file.name)
        for bad in ({'sources': [{'link': 'javascript:1'}]}, {'sources': [{'link': ''}]}, {'sources': [{'file': 5}]}, {'refs': [{'url': 'abc'}]}, {'sources': 'x'}, {'sources': [{'asset': 999}]}, {'shots': [{'sec': -1, 'pic': 'x'}]}):
            self.assertIsInstance(send(400, **bad)['detail'], str)
        self.assertEqual(ContentTask.objects.count(), 1)
        url = f'tasks/{t["id"]}/sources/'
        self.call('anh', 'post', url, {'items': []}, 403)
        other = self.call('viet', 'post', url, {'items': [{'link': 'https://b.vn'}]})['sources'][-1]
        t = self.call('lead', 'post', url, {'items': [{'id': a['id'], 'link': 'https://a.vn/2', 'note': ''}], 'drop': [b['id']]})
        self.assertEqual([x['id'] for x in t['sources']], [a['id'], other['id']])              # cái người khác thêm vẫn còn
        self.assertEqual((t['sources'][0]['link'], t['shots'][0]['src']), ('https://a.vn/2', None))
        self.call('lead', 'post', url, {'items': [{'id': b['id']}]}, 400)
        t = self.call('viet', 'patch', f'tasks/{t["id"]}/', {'shots': [{'text': 'Mới', 'src': a['id']}, {'text': 'C', 'src': 12345}], 'caption': 'Đổi'})
        self.assertEqual(([x['src'] for x in t['shots']], t['caption']), ([a['id'], None], 'Đổi'))
        self.call('anh', 'patch', f'tasks/{t["id"]}/', {'shots': []}, 403)

    def test_source_gate(self):
        t = self.new(sources=[])
        self.assertIn('tư liệu gốc', self.go('viet', t, code=400)['detail'])
        t = self.go('viet', t, 'sources', items=[{'link': 'https://a.vn'}])
        self.assertEqual(self.go('viet', t)['current'], 1)

    # ---- dữ liệu cũ ----
    def test_upgrade_old_data(self):
        t = self.new(time='10:00')
        TaskStep.objects.filter(task=t['id']).update(end=None, minutes=0, days=2, due=self.day)
        TaskStep.objects.filter(task=t['id'], order=0).update(due=date(2026, 1, 5))
        ContentTask.objects.filter(pk=t['id']).update(need='', brief={'msg': 'Thông điệp'})
        a = self.call('viet', 'post', 'assets/', {'kind': 'anh', 'name': 'Ảnh', 'link': 'https://a.vn'}, 201)
        ContentTask.objects.get(pk=t['id']).assets.add(a['id'])
        upgrade(), upgrade()
        s = list(TaskStep.objects.filter(task=t['id']))
        self.assertEqual([(timezone.localtime(x.end).time(), x.minutes, x.warned) for x in s], [(time(17, 30), 900, 2), (time(17, 30), 900, 0), (time(17, 30), 900, 0), (time(10), 900, 0)])
        self.assertEqual((ContentTask.objects.get(pk=t['id']).need, TaskSource.objects.filter(task=t['id'], asset=a['id']).count()), ('Thông điệp', 1))

    def test_upgrade_old_catalog(self):
        item = self.cat('mkt_type', 'anh')
        strip = lambda x, days: {**{k: v for k, v in x.items() if k not in ('time', 'unit', 'src')}, 'days': days}
        item.data = {'out': 'anh', 'steps': [strip(item.data['steps'][0], 3), *(strip(x, 1) for x in item.data['steps'][1:])]}
        item.save()
        ch = self.cat('mkt_channel', 'fb')
        ch.data = {k: v for k, v in ch.data.items() if not k.startswith('size')}
        ch.save()
        base.seed_catalogs(), base.seed_catalogs()
        item.refresh_from_db(), ch.refresh_from_db()
        self.assertEqual([(x['time'], x['unit']) for x in item.data['steps']], [(3, 'ngay'), (4, 'gio'), (4, 'gio'), (2, 'gio'), (1, 'gio')])      # bước đã sửa thì giữ số của mình
        self.assertEqual(([x['src'] for x in item.data['steps']], item.data['detail'], ch.data['size_anh']), ([False, True, False, False, False], 'anh', '4_5'))


for name in [n for n in dir(base.MarketingTests) if n.startswith('test_') and n not in vars(TimeTests)]:
    setattr(TimeTests, name, None)
