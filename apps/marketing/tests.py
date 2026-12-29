"""Việc nội dung: đi hết quy trình, đường lùi, quyền, chống bấm hai lần, quy tắc trong Cài đặt phải có tác dụng."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import ActivityLog
from apps.cauhinh.catalog import KINDS, seed_catalogs
from apps.cauhinh.models import CatalogItem
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification

from .models import ContentTask, MktRequest

User = get_user_model()
NEED = {'need': 'Làm 1 ảnh', 'sizes': ['4_5'], 'pics': 1, 'want': 'nhan', 'sources': [{'link': 'https://drive.vn/goc'}]}
BRIEF = {'aud': 'a', 'pain': 'b', 'msg': 'c', 'proof': 'd'}
CHECKS = ['ten', 'pham_vi', 'cam_ket']


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}, MEDIA_ROOT='/tmp/mkt_media')
class MarketingTests(APITestCase):
    def setUp(self):
        clear_cache()
        seed_catalogs()
        self.u = {k: User.objects.create_user(username=k, email=f'{k}@t.local', password='x', role=r, first_name=k) for k, r in (
            ('chu', 'CHU_DN'), ('lead', 'LEAD_MKT'), ('viet', 'MKT'), ('anh', 'MKT'), ('bs', 'BS'), ('bs2', 'BS'), ('sale', 'SALE'), ('khac', 'KHAC'))}
        for code, who in (('content', 'viet'), ('design', 'anh'), ('social', 'viet'), ('bs', 'bs')):
            CatalogItem.objects.filter(kind='mkt_dept', code=code).update(data={'members': [self.u[who].pk], 'default': None, 'roles': []})
        clear_cache()
        self.day = timezone.localdate() + timedelta(days=10)

    def tearDown(self):
        clear_cache()

    def call(self, who, method, url, data=None, code=200, fmt='json'):
        c = APIClient()
        c.force_authenticate(self.u[who])
        with self.captureOnCommitCallbacks(execute=True):
            r = getattr(c, method)(f'/api/marketing/{url}', data, format=fmt)
        self.assertEqual(r.status_code, code, (who, method, url, getattr(r, 'data', None)))
        return r.data

    def new(self, by='lead', code=201, **kw):
        return self.call(by, 'post', 'tasks/', {'title': 'Bài', 'type': 'anh', 'channels': ['fb', 'zl'], 'due': str(self.day), **NEED, **kw}, code)

    def go(self, who, t, action='next', code=200, **kw):
        if action in ('next', 'back', 'assign'):
            kw.setdefault('step', t['steps'][min(t['current'], len(t['steps']) - 1)]['id'])
        return self.call(who, 'post', f'tasks/{t["id"]}/{action}/', kw, code)

    def cat(self, kind, code):
        return CatalogItem.objects.get(kind=kind, code=code)

    # ---- quy trình ----
    def test_full_run(self):
        t = self.new(medical=True)
        self.assertEqual((t['code'], t['status'], [s['key'] for s in t['steps']]), ('ND-0001', 'lam', ['viet', 'tk', 'bs', 'lead', 'dang']))
        self.assertEqual([s['assignee_name'] for s in t['steps']], ['viet', 'anh', 'bs', 'lead', 'viet'])
        self.assertEqual(t['steps'][-1]['due'], self.day)
        self.assertLess(t['steps'][0]['end'], t['steps'][1]['end'])
        self.assertTrue(Notification.objects.filter(recipient=self.u['viet'], notif_type='mkt_task', data__task_id=t['id']).exists())
        for who in ('viet', 'anh', 'bs', 'lead'):
            t = self.go(who, t)
        self.go('viet', t, code=400)                                                   # chưa có link
        links = {'fb': 'https://fb.com/1', 'zl': 'https://zalo.me/1'}
        self.go('viet', t, code=400, links=links, checks=['ten'])                       # chưa xác nhận đủ
        self.go('viet', t, code=400, links={**links, 'fb': 'javascript:alert(1)'}, checks=CHECKS)
        t = self.go('viet', t, links=links, checks=CHECKS)
        self.assertEqual((t['status'], t['links'], len(t['checks']), t['mine']), ('xong', links, 3, ''))
        self.go('lead', t, 'next', 400)
        self.assertGreaterEqual(ActivityLog.objects.filter(target_type='marketing.contenttask', target_id=t['id']).count(), 7)

    def test_program_link(self):
        pid = self.call('lead', 'post', 'programs/', {'name': 'Sẹo'}, 201)['id']
        self.call('lead', 'post', 'tasks/', {'title': 'x', 'type': 'anh', 'channels': ['fb'], 'due': str(self.day), 'program': 9999}, 400)
        t = self.new(program=pid)
        self.assertEqual((t['program_name'], t['can_info']), ('Sẹo', True))
        row = next(x for x in self.call('lead', 'get', f'programs/?month={self.day:%Y-%m}')['results'] if x['id'] == pid)
        self.assertEqual((row['tasks'], row['used']), ({'n': 1, 'done': 0}, 1))
        self.assertEqual([x['step'] for x in self.call('lead', 'get', f'programs/{pid}/?month={self.day:%Y-%m}')['tasks']], ['Viết bài'])
        self.call('lead', 'delete', f'programs/{pid}/', code=400)
        self.call('lead', 'patch', f'programs/{pid}/', {'is_active': False, 'reason': 'x', 'lesson': 'y'})
        self.new(program=pid, code=400)                                                 # đã ngưng thì không gắn mới
        self.call('lead', 'patch', f'tasks/{t["id"]}/', {'title': 'Đổi', 'program': pid})      # việc cũ vẫn giữ
        self.assertEqual(self.call('lead', 'patch', f'tasks/{t["id"]}/', {'program': None})['program_name'], '')
        self.assertEqual(ActivityLog.objects.filter(action='mkt.edit').first().changes['program'], ['Sẹo', None])
        nxt = [x for x in self.call('anh', 'get', 'tasks/')['results'] if x['mine'] == 'next'][0]
        self.assertEqual(nxt['my_step']['name'], 'Thiết kế')

    def test_double_click_moves_once(self):
        t = self.new()
        self.go('viet', t)
        self.assertIn('đã sang bước', self.go('chu', t, code=400)['detail'])
        self.assertEqual(ContentTask.objects.get(pk=t['id']).current, 1)

    def test_need_gate(self):
        self.new(need=' ', code=400)
        self.new(sizes=[], code=400)
        self.new(pics=None, code=400)
        self.new(want='', code=400)
        self.new(type='web', sizes=[], pics=None)                                         # bài website không hỏi kích thước, số ảnh
        ContentTask.objects.all().delete()
        t = self.new()
        ContentTask.objects.filter(pk=t['id']).update(status='cho', need='')              # việc tạo hàng loạt từ bộ mẫu chưa có yêu cầu
        t = self.call('lead', 'get', f'tasks/{t["id"]}/')
        self.assertEqual(t['brief_missing'], 1)
        self.assertIn('yêu cầu', self.go('viet', t, code=400)['detail'])
        self.call('viet', 'patch', f'tasks/{t["id"]}/', {'need': 'x'}, 403)
        t = self.call('lead', 'patch', f'tasks/{t["id"]}/', {'need': 'Làm ảnh'})
        self.assertEqual(self.go('viet', t)['status'], 'lam')
        self.call('lead', 'patch', f'tasks/{t["id"]}/', {'need': ''}, 400)                # đang làm thì không xoá yêu cầu

    def test_brief_items_follow_type_and_setting(self):
        self.assertEqual(self.new()['status'], 'lam')
        save_settings(self.u['chu'], {'mkt.brief_min': 2})
        self.assertEqual(self.new()['status'], 'lam')                                     # bài ảnh không dùng mục đề bài
        t = self.new(type='qc', brief={'aud': 'x'})
        self.assertEqual((t['status'], t['brief_missing']), ('cho', 1))
        self.assertEqual(self.new(type='qc', brief=BRIEF)['status'], 'lam')

    def test_send_back(self):
        t = self.new()
        t = self.go('anh', self.go('viet', t))
        lead_step = t['steps'][2]['id']
        self.go('lead', t, 'back', 400, to=t['steps'][0]['id'], error='chinh_ta', text='')
        self.go('lead', t, 'back', 400, to=lead_step, error='chinh_ta', text='x')
        self.go('viet', t, 'back', 403, to=t['steps'][0]['id'], error='chinh_ta', text='x')
        t = self.go('lead', t, 'back', to=t['steps'][0]['id'], error='chinh_ta', text='Sai tên', at='Đoạn 2')
        self.assertEqual((t['current'], t['back_count'], t['open_fixes'], t['steps'][0]['done_at']), (0, 1, 1, None))
        self.assertTrue(Notification.objects.filter(recipient=self.u['viet'], title__startswith='Bài bị trả lại').exists())
        self.assertIn('ghi chú sửa', self.go('viet', t, code=400)['detail'])
        t = self.go('viet', t, 'fix', fix=t['fixes'][0]['id'], ok=True)
        self.assertEqual(self.go('viet', t)['current'], 1)

    def test_fix_block_can_be_off(self):
        t = self.go('viet', self.new())
        t = self.go('anh', t, 'back', to=t['steps'][0]['id'], error='thieu', text='x')
        save_settings(self.u['chu'], {'mkt.fix_block': False})
        self.assertEqual(self.go('viet', t)['current'], 1)

    def test_customer_photo_needs_consent(self):
        t = self.new(has_customer=True)
        self.assertIn('bs', [s['key'] for s in t['steps']])                              # ảnh khách cũng qua bác sĩ
        for who in ('viet', 'anh', 'bs'):
            t = self.go(who, t)
        self.assertIn('đồng ý', self.go('lead', t, code=400)['detail'])
        t = self.go('lead', t, 'consent', ok=True)
        self.assertEqual(self.go('lead', t)['current'], 4)

    def test_need_version_setting(self):
        save_settings(self.u['chu'], {'mkt.need_version': True})
        t = self.go('viet', self.new())
        self.go('anh', t, code=400)
        self.go('anh', t, 'version', 400, link='abc')
        t = self.go('anh', t, 'version', link='https://drive.google.com/x', note='v1')
        self.assertEqual(self.go('anh', t)['current'], 2)

    def test_version_files(self):
        t = self.new()
        ok = self.call('viet', 'post', f'tasks/{t["id"]}/version/', {'file': SimpleUploadedFile('a.png', b'x')}, fmt='multipart')
        self.assertEqual((ok['versions'][0]['no'], ok['versions'][0]['name']), (1, 'a.png'))
        for name in ('a.html', 'a.svg', 'a.exe'):
            self.call('viet', 'post', f'tasks/{t["id"]}/version/', {'file': SimpleUploadedFile(name, b'x')}, 400, 'multipart')
        self.call('anh', 'post', f'tasks/{t["id"]}/version/', {'link': 'https://a.vn'}, 403)

    # ---- quyền ----
    def test_who_can_push(self):
        t = self.new(medical=True)
        self.go('anh', t, code=403)
        t = self.go('lead', t)                                                            # Lead làm thay được
        t = self.go('anh', t)
        self.assertEqual(self.go('lead', t, code=403)['detail'], 'Bước "Bác sĩ duyệt" của bs, bạn không làm thay được.')
        self.assertEqual(self.go('chu', t)['current'], 3)                                 # Chủ doanh nghiệp luôn được

    def test_unassigned_step_taken_by_department(self):
        CatalogItem.objects.filter(kind='mkt_dept', code='content').update(data={'members': [self.u['viet'].pk, self.u['anh'].pk], 'default': None, 'roles': []})
        clear_cache()
        t = self.new()
        self.assertIsNone(t['steps'][0]['assignee'])
        t = self.go('anh', t)
        self.assertEqual(t['steps'][0]['assignee_name'], 'anh')

    def test_empty_department_does_not_block(self):
        """Phòng khám chưa có tài khoản Lead: Chủ doanh nghiệp vẫn được báo và duyệt được."""
        User.objects.filter(pk=self.u['lead'].pk).update(is_active=False)
        t = self.new('chu')
        self.assertIsNone(t['steps'][2]['assignee'])
        t = self.go('anh', self.go('viet', t))
        self.assertTrue(Notification.objects.filter(recipient=self.u['chu'], title='Tới lượt: Lead duyệt').exists())
        self.assertEqual(self.call('chu', 'get', 'team/')['counts']['review'], 1)
        t = self.go('chu', t)
        self.assertEqual((t['current'], t['steps'][2]['assignee_name']), (3, 'chu'))

    def test_visibility(self):
        a, b = self.new(medical=True), self.new()
        ids = lambda who: {r['id'] for r in self.call(who, 'get', 'tasks/')['results']}
        self.assertEqual(ids('lead'), {a['id'], b['id']})
        self.assertEqual(ids('viet'), {a['id'], b['id']})
        self.assertEqual(ids('bs'), {a['id']})
        self.assertEqual(ids('bs2'), set())
        self.call('bs2', 'get', f'tasks/{a["id"]}/', code=404)
        self.go('bs2', a, 'comment', 400, text='x')
        self.call('sale', 'get', 'tasks/', code=403)
        self.new('bs', 403)
        self.new('viet')
        self.assertEqual(self.call('bs', 'get', 'team/')['counts']['my'], 0)

    def test_only_manager(self):
        t = self.new()
        s = t['steps'][1]['id']
        for action, kw in (('assign', {'step': s, 'person': self.u['viet'].pk}), ('due', {'due': str(self.day)}), ('cancel', {'reason': 'x'})):
            self.go('viet', t, action, 403, **kw)
        self.go('lead', t, 'assign', 400, step=s, person=self.u['sale'].pk)
        t = self.go('lead', t, 'assign', step=s, person=self.u['viet'].pk)
        self.assertEqual(t['steps'][1]['assignee_name'], 'viet')
        self.new('viet', 403, who={'viet': self.u['anh'].pk})
        t = self.new(who={'tk': self.u['viet'].pk})
        self.assertEqual(t['steps'][1]['assignee_name'], 'viet')

    # ---- hạn, huỷ, mở lại ----
    def test_due_moves_open_steps_only(self):
        t = self.go('viet', self.new())
        before = [s['end'] for s in t['steps']]
        t = self.go('lead', t, 'due', due=str(self.day + timedelta(days=7)))
        self.assertEqual([(s['end'] - d).days for s, d in zip(t['steps'], before)], [0, 7, 7, 7])
        self.new(code=400, due=str(timezone.localdate() - timedelta(days=1)))

    def test_cancel_and_reopen(self):
        t = self.go('viet', self.new())
        self.go('lead', t, 'cancel', 400, reason=' ')
        t = self.go('lead', t, 'cancel', reason='Đổi kế hoạch')
        self.assertEqual(t['status'], 'huy')
        self.go('anh', t, code=400)
        self.assertEqual(self.call('lead', 'get', 'tasks/')['results'], [])
        self.assertEqual(len(self.call('lead', 'get', 'tasks/', {'cancelled': 1})['results']), 1)
        t = self.go('lead', t, 'reopen', reason='Làm tiếp')
        self.assertEqual((t['status'], t['current']), ('lam', 1))

    def test_reopen_published(self):
        t = self.new()
        for who in ('viet', 'anh', 'lead'):
            t = self.go(who, t)
        t = self.go('viet', t, links={'fb': 'https://a.vn/1', 'zl': 'https://a.vn/2'}, checks=CHECKS)
        self.go('viet', t, 'reopen', 403, reason='x')
        t = self.go('lead', t, 'reopen', reason='Sai link')
        self.assertEqual((t['status'], t['current'], t['steps'][-1]['done_at']), ('lam', 3, None))

    def test_period_keeps_open_tasks(self):
        self.new()
        far = {'from': '2020-01-01', 'to': '2020-01-31'}
        self.assertEqual(len(self.call('lead', 'get', 'tasks/', far)['results']), 1)
        ContentTask.objects.update(status='xong')
        self.assertEqual(len(self.call('lead', 'get', 'tasks/', far)['results']), 0)

    # ---- sửa ----
    def test_edit(self):
        t = self.new()
        url = f'tasks/{t["id"]}/'
        self.call('viet', 'patch', url, {'brief': {'aud': 'Nam'}})
        self.assertEqual(self.call('viet', 'patch', url, {'brief': {'cta': 'Nhắn tin'}})['brief'], {'aud': 'Nam', 'cta': 'Nhắn tin'})
        self.call('viet', 'patch', url, {'title': 'Khác'}, 403)
        self.call('anh', 'patch', url, {'brief': {'cta': 'x'}}, 403)
        self.call('lead', 'patch', url, {'channels': []}, 400)
        self.call('lead', 'patch', url, {'channels': ['la']}, 400)
        t = self.call('lead', 'patch', url, {'medical': True, 'title': 'Mới'})
        self.assertEqual((t['title'], len(t['steps']), t['steps'][0]['assignee_name']), ('Mới', 5, 'viet'))
        t = self.go('viet', t)
        self.call('lead', 'patch', url, {'medical': False}, 400)

    # ---- cài đặt ----
    def test_workflow_change_applies_to_new_tasks_only(self):
        old, item = self.new(), self.cat('mkt_type', 'anh')
        c = APIClient()
        c.force_authenticate(self.u['chu'])
        steps = item.data['steps']
        put = lambda s, code: self.assertEqual(c.patch(f'/api/cauhinh/catalog/mkt_type/{item.pk}/', {'data': {'steps': s}}, format='json').status_code, code)
        put([], 400)
        put(steps[2:], 400)                                                                # bước đầu là duyệt
        put([{**steps[-1]}, *steps], 400)                                                  # Đăng không ở cuối
        put([*steps[:1], {**steps[1], 'name': steps[0]['name']}, *steps[2:]], 400)
        put([*steps[:1], {'name': 'Soát lỗi', 'dept': 'content', 'kind': 'lam', 'time': 1, 'unit': 'gio'}, *steps[1:]], 200)
        self.assertEqual([s['name'] for s in self.new()['steps']], ['Viết bài', 'Soát lỗi', 'Thiết kế', 'Lead duyệt', 'Đăng'])
        self.assertEqual(len(self.call('lead', 'get', f'tasks/{old["id"]}/')['steps']), 4)
        r = c.delete(f'/api/cauhinh/catalog/mkt_type/{item.pk}/')
        self.assertEqual(r.status_code, 400)

    def test_department_members(self):
        c = APIClient()
        c.force_authenticate(self.u['chu'])
        pk = self.cat('mkt_dept', 'design').pk
        put = lambda d: c.patch(f'/api/cauhinh/catalog/mkt_dept/{pk}/', {'data': d}, format='json').status_code
        self.assertEqual(put({'members': [99999]}), 400)
        self.assertEqual(put({'members': [self.u['anh'].pk], 'default': self.u['viet'].pk}), 400)
        self.assertEqual(put({'members': [self.u['anh'].pk, self.u['viet'].pk], 'default': self.u['viet'].pk}), 200)
        self.assertEqual(self.new()['steps'][1]['assignee_name'], 'viet')

    def test_seeds_are_valid(self):
        for kind in (k for k in KINDS if k.startswith('mkt_')):
            for i in CatalogItem.objects.filter(kind=kind):
                if KINDS[kind].clean_data:
                    KINDS[kind].clean_data(i.data, i)
                if KINDS[kind].used:
                    self.assertGreaterEqual(KINDS[kind].used(i), 0)

    def test_lead_edits_only_marketing_settings(self):
        c = APIClient()
        c.force_authenticate(self.u['lead'])
        put = lambda k, v: c.patch('/api/cauhinh/settings/', {'clinic': None, 'values': {k: v}}, format='json').status_code
        self.assertEqual((put('mkt.brief_min', 2), put('appt.hours', [8, 20])), (200, 403))
        self.assertTrue(all(k.startswith(('mkt.', 'inbox.')) for k in c.get('/api/cauhinh/settings/').data))
        self.assertEqual((c.get('/api/cauhinh/catalog/mkt_type/').status_code, c.get('/api/cauhinh/catalog/source/').status_code), (200, 403))
        c.force_authenticate(self.u['viet'])
        self.assertEqual((put('mkt.brief_min', 1), c.get('/api/cauhinh/catalog/mkt_type/').status_code), (403, 403))

    # ---- yêu cầu ----
    def test_request_flow(self):
        body = {'title': 'Bảng giá quầy', 'why': 'Sai 2 dịch vụ', 'need_by': str(self.day), 'impact': 4, 'urgent': 5}
        self.call('khac', 'post', 'requests/', body, 403)
        r = self.call('sale', 'post', 'requests/', body, 201)
        self.assertEqual((r['code'], r['status'], r['score']), ('YC-0001', 'moi', None))
        self.assertTrue(Notification.objects.filter(recipient=self.u['lead'], notif_type='mkt_request').exists())
        url = f'requests/{r["id"]}/'
        self.call('sale', 'patch', url, {'action': 'score', 'impact': 5, 'urgent': 5, 'effort': 1}, 403)
        self.assertEqual(self.call('lead', 'patch', url, {'action': 'score', 'impact': 4, 'urgent': 5, 'effort': 1})['score'], 6.5)
        self.call('lead', 'patch', url, {'action': 'reject'}, 400)
        self.assertEqual(self.call('lead', 'patch', url, {'action': 'reject', 'answer': 'Chưa có máy'})['status'], 'tu_choi')
        self.assertEqual(self.call('lead', 'patch', url, {'action': 'new'})['status'], 'moi')
        self.new('viet', 403, request=r['id'])
        t = self.new(request=r['id'])
        self.assertEqual(t['request']['code'], 'YC-0001')
        self.new(code=400, request=r['id'])
        self.call('sale', 'patch', url, {'action': 'withdraw'}, 400)
        mine = self.call('sale', 'get', 'requests/')
        self.assertEqual((mine[0]['status'], mine[0]['task']['step']), ('nhan', 'Viết bài'))
        for who in ('viet', 'anh', 'lead'):
            t = self.go(who, t)
        self.go('viet', t, links={'fb': 'https://a.vn/1', 'zl': 'https://a.vn/2'}, checks=CHECKS)
        self.assertEqual(self.call('sale', 'get', 'requests/')[0]['status'], 'xong')
        self.assertTrue(Notification.objects.filter(recipient=self.u['sale'], title='Marketing đã làm xong yêu cầu của bạn').exists())

    def test_request_privacy(self):
        body = {'title': 'A', 'why': 'B', 'need_by': str(self.day)}
        r = self.call('sale', 'post', 'requests/', body, 201)
        self.assertEqual(self.call('bs', 'get', 'requests/'), [])
        self.call('bs', 'patch', f'requests/{r["id"]}/', {'action': 'withdraw'}, 404)
        self.assertEqual(len(self.call('viet', 'get', 'requests/')), 1)
        self.assertEqual(self.call('sale', 'patch', f'requests/{r["id"]}/', {'action': 'edit', 'why': 'C'})['why'], 'C')
        self.assertEqual(self.call('sale', 'patch', f'requests/{r["id"]}/', {'action': 'withdraw'})['status'], 'rut')
        self.assertEqual(MktRequest.objects.count(), 1)
