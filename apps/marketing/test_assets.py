"""Kho tư liệu, seeding, cộng tác viên, ai viết thì người đó đăng."""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.cauhinh.models import CatalogItem
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification
from apps.contracts.models import ExpenseRequest

from apps.accounts.models import User

from . import tests as base
from .models import Asset, ContentTask, Freelancer, Hire, SeedPost


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}, MEDIA_ROOT='/tmp/mkt_media')
class C2Base(APITestCase):
    setUp, tearDown, call, new, go = (getattr(base.MarketingTests, k) for k in ('setUp', 'tearDown', 'call', 'new', 'go'))

    def set(self, **kw):
        save_settings(self.u['chu'], {f'mkt.{k}': v for k, v in kw.items()})

    def file(self, name='a.jpg'):
        return SimpleUploadedFile(name, b'x')

    def asset(self, who='viet', code=201, **kw):
        return self.call(who, 'post', 'assets/', {'kind': 'anh', 'name': 'Ảnh ca A', 'file': self.file(), **kw}, code, 'multipart')

    def reply(self, who='viet', **kw):
        return self.call(who, 'post', 'assets/', {'kind': 'tl', 'name': 'Có đau không', 'text': 'Dạ có ủ tê ạ.', **kw}, 201)


class AssetTests(C2Base):
    def test_file_asset_versions_and_consent(self):
        today = timezone.localdate()
        a = self.asset(has_customer=True, consent_until=(today - timedelta(days=1)).isoformat())
        self.assertEqual((a['consent'], a['preview'], a['no']), ('dead', 'image', 1))
        self.assertNotIn('/a.jpg', a['url'])                               # đường dẫn ngẫu nhiên
        d = self.call('viet', 'patch', f"assets/{a['id']}/", {'consent_until': (today + timedelta(days=5)).isoformat()})
        self.assertEqual(d['consent'], 'soon')
        d = self.call('viet', 'patch', f"assets/{a['id']}/", {'consent_until': None})
        self.assertEqual(d['consent'], 'missing')
        d = self.call('viet', 'post', f"assets/{a['id']}/version/", {'link': 'https://drive.vn/x'})
        self.assertEqual((d['no'], len(d['versions'])), (2, 2))
        self.asset(code=400, file=self.file('a.exe'))
        self.asset(code=400, name='  ')
        self.asset(code=400, kind='khong')
        self.call('sale', 'get', 'assets/', code=403)

    def test_reply_needs_approval_and_old_version_stays(self):
        a = self.reply()
        self.assertTrue(a['waiting'])
        self.assertEqual(self.call('sale', 'get', 'replies/'), [])
        self.assertTrue(Notification.objects.filter(recipient=self.u['lead'], title__contains='chờ bạn duyệt').exists())
        self.call('viet', 'post', f"assets/{a['id']}/approve/", {'no': 1}, 403)
        self.call('lead', 'post', f"assets/{a['id']}/approve/", {'no': 1})
        self.assertEqual(self.call('sale', 'get', 'replies/')[0]['text'], 'Dạ có ủ tê ạ.')
        d = self.call('viet', 'post', f"assets/{a['id']}/version/", {'text': 'Bản mới'})
        self.assertEqual((d['waiting'], d['text'], d['new_text']), (True, 'Dạ có ủ tê ạ.', 'Bản mới'))
        self.assertEqual(self.call('sale', 'get', 'replies/')[0]['text'], 'Dạ có ủ tê ạ.')
        self.call('lead', 'post', f"assets/{a['id']}/approve/", {'no': 1}, 400)       # đang nhìn bản cũ
        self.call('lead', 'post', f"assets/{a['id']}/approve/", {'no': 2})
        self.assertEqual(self.call('sale', 'get', 'replies/')[0]['text'], 'Bản mới')
        self.call('viet', 'post', f"assets/{a['id']}/off/")
        self.assertEqual(self.call('sale', 'get', 'replies/'), [])
        self.call('khac', 'get', 'replies/', code=403)

    def test_doctor_only_setting(self):
        self.assertFalse(self.reply('lead')['waiting'])                   # người duyệt tự viết thì dùng được luôn
        self.set(reply_doctor=True)
        a = self.reply('lead', name='Khác')
        self.assertTrue(a['waiting'])
        self.call('lead', 'post', f"assets/{a['id']}/approve/", {'no': 1}, 403)
        self.call('bs', 'post', f"assets/{a['id']}/approve/", {'no': 1})

    def test_expired_photo_blocks_publishing(self):
        t = self.new()
        a = self.asset(has_customer=True, consent_until=(timezone.localdate() - timedelta(days=1)).isoformat())
        self.call('viet', 'post', f"tasks/{t['id']}/sources/", {'items': [{'asset': a['id']}]}, 400)      # đã hết hạn thì không lấy vào bài được
        Asset.objects.filter(pk=a['id']).update(consent_until=timezone.localdate() + timedelta(days=9))
        src = self.call('viet', 'post', f"tasks/{t['id']}/sources/", {'items': [{'asset': a['id']}]})['sources'][-1]['id']
        Asset.objects.filter(pk=a['id']).update(consent_until=timezone.localdate() - timedelta(days=1))   # hết hạn sau khi đã gắn
        self.call('viet', 'delete', f"assets/{a['id']}/", code=400)
        for who in ('viet', 'anh', 'lead'):
            t = self.go(who, t)
        links = {'links': {'fb': 'https://fb.com/1', 'zl': 'https://zalo.me/1'}, 'checks': base.CHECKS}
        self.call('viet', 'post', f"tasks/{t['id']}/next/", {'step': t['steps'][t['current']]['id'], **links}, 400)
        self.assertIn('Hết hạn dùng ảnh', [x['label'] for x in self.call('lead', 'get', 'month/')['todos']])
        self.call('viet', 'post', f"tasks/{t['id']}/sources/", {'drop': [src]})
        self.go('viet', t, **links)
        self.call('viet', 'delete', f"assets/{a['id']}/", code=204)

    def test_published_goes_to_store_once(self):
        t = self.new()
        self.call('viet', 'post', f"tasks/{t['id']}/version/", {'link': 'https://drive.vn/1'})
        for who in ('viet', 'anh', 'lead'):
            t = self.go(who, t)
        links = {'links': {'fb': 'https://fb.com/1', 'zl': 'https://zalo.me/1'}, 'checks': base.CHECKS}
        self.go('viet', t, **links)
        a = Asset.objects.get()
        self.assertEqual((a.source_id, a.versions.count(), a.tasks.count()), (t['id'], 1, 1))
        t = self.call('lead', 'post', f"tasks/{t['id']}/reopen/", {'reason': 'sửa'})
        t = self.go('viet', t, **links)
        self.assertEqual((Asset.objects.count(), a.versions.count()), (1, 1))
        t = self.call('lead', 'post', f"tasks/{t['id']}/reopen/", {'reason': 'sửa'})
        self.call('viet', 'post', f"tasks/{t['id']}/version/", {'link': 'https://drive.vn/2'})
        self.go('viet', t, **links)
        self.assertEqual((Asset.objects.count(), a.versions.count()), (1, 2))

    def test_auto_store_off(self):
        self.set(asset_auto=False)
        t = self.new()
        self.call('viet', 'post', f"tasks/{t['id']}/version/", {'link': 'https://drive.vn/1'})
        for who in ('viet', 'anh', 'lead'):
            t = self.go(who, t)
        self.go('viet', t, links={'fb': 'https://fb.com/1', 'zl': 'https://zalo.me/1'}, checks=base.CHECKS)
        self.assertFalse(Asset.objects.exists())


class WriterPostsTests(C2Base):
    def setUp(self):
        super().setUp()
        for code in ('content', 'social'):
            CatalogItem.objects.filter(kind='mkt_dept', code=code).update(data={'members': [self.u['viet'].pk, self.u['anh'].pk], 'default': None, 'roles': []})
        clear_cache()

    def who(self, t):
        return [s['assignee_name'] for s in t['steps'] if s['kind'] == 'dang'][0]

    def test_follows_writer(self):
        t = self.new()
        self.assertEqual(self.who(t), '')
        t = self.go('viet', t)                                            # viet nhận bước viết
        self.assertEqual(self.who(t), 'viet')
        t2 = self.new('lead', who={'viet': self.u['anh'].pk})
        self.assertEqual(self.who(t2), 'anh')
        t2 = self.call('lead', 'post', f"tasks/{t2['id']}/assign/", {'step': t2['steps'][0]['id'], 'person': self.u['viet'].pk})
        self.assertEqual(self.who(t2), 'viet')
        t2 = self.call('lead', 'post', f"tasks/{t2['id']}/assign/", {'step': t2['steps'][-1]['id'], 'person': self.u['anh'].pk})
        t2 = self.go('viet', t2)
        self.assertEqual(self.who(t2), 'anh')                             # đã giao tay thì giữ

    def test_off(self):
        self.set(post_by_writer=False)
        self.assertEqual(self.who(self.go('viet', self.new())), '')


class SeedTests(C2Base):
    def setUp(self):
        super().setUp()
        for k, r in (('sd', 'SEEDING'), ('sd2', 'SEEDING'), ('ld', 'LEAD_SEEDING')):
            self.u[k] = User.objects.create_user(username=k, email=f'{k}@t.local', password='x', role=r, first_name=k)
        self.g = self.call('sd', 'post', 'seeding/groups/', {'name': 'Hội chăm da', 'platform': 'fb', 'fee': 500000}, 201)['id']
        self.a = self.call('ld', 'post', 'seeding/accounts/', {'name': 'Fanpage RIO', 'kind': 'page', 'platform': 'facebook'}, 201)['id']
        self.today = timezone.localdate()

    def post(self, who='sd', code=201, **kw):
        return self.call(who, 'post', 'seeding/posts/', {'title': 'Hỏi đáp', 'group': self.g, 'account': self.a, 'date': self.today.isoformat(), 'send': True, **kw}, code)

    def act(self, who, p, action, code=200, **kw):
        return self.call(who, 'post', f"seeding/posts/{p['id']}/{action}/", {'status': p['status'], **kw}, code)

    def test_whole_path(self):
        p = self.post()
        self.assertEqual((p['status'], p['fee']), ('duyet', 500000))
        self.act('sd', p, 'approve', 403)
        p = self.act('ld', p, 'approve')
        self.act('sd', p, 'live', 400, link='abc')
        p = self.act('sd', p, 'live', link='https://fb.com/groups/1')
        self.act('sd', {**p, 'status': 'cho'}, 'live', 400, link='https://fb.com/1')          # bấm từ màn cũ
        p = self.act('sd', p, 'result', comments=40)
        p = self.act('sd', p, 'end')
        d = self.call('sd', 'get', 'seeding/')
        self.assertEqual((p['status'], p['comments'], d['stats']['leads'], d['stats']['fee']), ('xong', 40, 0, 500000))
        g = d['groups'][0]
        self.assertEqual((g['leads'], g['left'], g['posts']), (0, 7, 1))
        self.act('sd', p, 'reopen', 403)
        self.assertEqual(self.act('ld', p, 'reopen')['status'], 'hien')

    def test_group_rules(self):
        self.post()
        self.post(code=400)                                               # cùng nhóm, cùng ngày
        self.post(code=400, date=(self.today + timedelta(days=6)).isoformat())
        self.post(date=(self.today + timedelta(days=7)).isoformat())
        self.post(is_reply=True)
        self.assertEqual(self.post(send=False)['status'], 'viet')         # bản nháp thì chưa chặn
        self.call('sd', 'patch', f'seeding/groups/{self.g}/', {'allow_ads': False})
        self.post(code=400, date=(self.today + timedelta(days=60)).isoformat())
        self.call('sd', 'patch', f'seeding/groups/{self.g}/', {'allow_ads': True, 'gap_days': 0})
        self.post()
        self.call('sd', 'patch', f'seeding/groups/{self.g}/', {'is_active': False})
        self.post(code=400)
        self.call('sd', 'delete', f'seeding/groups/{self.g}/', code=400)

    def test_back_gone_and_edit(self):
        p = self.post()
        self.call('sd', 'patch', f"seeding/posts/{p['id']}/", {'title': 'B'}, 400)
        self.call('ld', 'patch', f"seeding/posts/{p['id']}/", {'title': 'B'})
        self.act('ld', p, 'back', 400)
        p = self.act('ld', p, 'back', note='Bỏ số điện thoại')
        self.assertTrue(Notification.objects.filter(recipient=self.u['sd'], body__contains='Bỏ số điện thoại').exists())
        p = self.act('ld', self.act('sd', p, 'send'), 'approve')
        p = self.act('sd', p, 'gone', note='Nhóm không nhận')
        self.assertEqual((p['status'], p['note']), ('go', 'Nhóm không nhận'))
        self.call('sd', 'delete', f"seeding/posts/{p['id']}/", code=400)
        self.call('sd', 'delete', f"seeding/posts/{self.act('ld', p, 'reopen')['id']}/", code=204)

    def test_approval_can_be_off_and_accounts_are_managed(self):
        self.set(seed_approve=False)
        self.assertEqual(self.post()['status'], 'cho')
        self.call('sd', 'post', 'seeding/accounts/', {'name': 'X', 'kind': 'page', 'platform': 'facebook'}, 403)
        self.call('ld', 'post', 'seeding/accounts/', {'name': 'Khách mẫu', 'kind': 'fake', 'platform': 'facebook'}, 400)
        self.call('bs', 'get', 'seeding/', code=403)

    def test_fee_goes_through_expense_once(self):
        p = self.act('ld', self.post(), 'approve')
        p = self.act('sd', p, 'expense')
        e = ExpenseRequest.objects.get()
        self.assertEqual((int(e.amount), e.category, p['expense']['status'], e.approvals.count() > 0), (500000, 'mkt', 'cho_duyet', True))
        self.act('sd', p, 'expense', 400)
        ExpenseRequest.objects.update(status='tu_choi')
        self.act('sd', p, 'expense', amount=300000)
        self.assertEqual(ExpenseRequest.objects.count(), 2)


class HireTests(C2Base):
    def setUp(self):
        super().setUp()
        self.f = self.call('lead', 'post', 'freelancers/', {'name': 'Khải', 'skills': 'Quay phim', 'rate': 900000, 'unit': 'mỗi video', 'payee_account': '0123', 'payee_bank': 'ACB'}, 201)['id']

    def hire(self, code=201, **kw):
        return self.call('lead', 'post', 'hires/', {'freelancer': self.f, 'title': 'Dựng video', 'amount': 900000, 'due': (timezone.localdate() + timedelta(days=3)).isoformat(), **kw}, code)

    def act(self, h, action, code=200, who='lead', **kw):
        return self.call(who, 'post', f"hires/{h['id']}/{action}/", kw, code)

    def test_accept_makes_one_expense(self):
        t = self.new()
        h = self.hire(task=t['id'], title='')
        self.assertEqual((h['title'], h['label']), ('Bài', 'Đang làm'))
        self.act(h, 'accept', 400)
        self.act(h, 'sent', link='https://drive.vn/v')
        self.act(h, 'redo', 400)
        self.act(h, 'redo', note='Âm thanh nhỏ')
        self.act(h, 'sent')
        h = self.act(h, 'accept', amount=800000)
        e = ExpenseRequest.objects.get()
        self.assertEqual((int(e.amount), e.payee_account, e.payment_method, h['label'], h['expense']), (800000, '0123', 'transfer', 'Chờ duyệt chi', e.code))
        self.act(h, 'accept', 400)
        self.act(h, 'expense', 400)
        self.act(h, 'cancel', 400, note='x')
        ExpenseRequest.objects.update(status='da_chi')
        self.assertEqual(self.call('lead', 'get', 'freelancers/')['hires'][0]['label'], 'Đã chi')
        ExpenseRequest.objects.update(status='tu_choi')
        self.assertTrue(self.call('lead', 'get', 'freelancers/')['hires'][0]['unpaid'])
        self.act(h, 'expense')
        self.assertEqual(ExpenseRequest.objects.count(), 2)

    def test_money_hidden(self):
        self.hire()
        d = self.call('viet', 'get', 'freelancers/')
        self.assertNotIn('payee_account', d['people'][0])
        self.assertNotIn('rate', d['people'][0])
        self.assertIsNone(d['hires'][0]['amount'])
        self.call('viet', 'post', 'hires/', {}, 403)
        self.call('viet', 'patch', f'freelancers/{self.f}/', {'name': 'x'}, 403)

    def test_validation(self):
        for kw in ({'freelancer': 99}, {'amount': 0}, {'amount': 'a'}, {'title': ''}, {'due': 'x'}):
            self.hire(400, **kw)
        self.call('lead', 'post', 'freelancers/', {'name': 'khải'}, 400)
        self.hire()
        self.call('lead', 'delete', f'freelancers/{self.f}/', code=400)
        self.call('lead', 'patch', f'freelancers/{self.f}/', {'is_active': False})
        self.hire(400)
        self.assertEqual((Freelancer.objects.count(), Hire.objects.count(), SeedPost.objects.count(), ContentTask.objects.count()), (1, 1, 0, 0))
