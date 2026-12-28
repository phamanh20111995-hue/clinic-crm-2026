"""Trực page: trạng thái tự chuyển, đồng hồ theo giờ trực, tạo khách giao Tele, phạm vi, báo cáo, cửa nhận tin của kết nối."""
import io
import tempfile
from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Clinic, User
from apps.appointments.models import Appointment
from apps.attendance.models import WorkShift
from apps.cauhinh.catalog import seed_catalogs
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification
from apps.customers.models import Customer, CustomerImage, CustomerNote, CustomerTouch
from apps.marketing.models import Program

from . import core
from .models import Conversation, Message


def png(name='da.png'):
    b = io.BytesIO()
    Image.new('RGB', (4, 4)).save(b, 'PNG')
    return SimpleUploadedFile(name, b.getvalue(), 'image/png')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class Base(TestCase):
    def setUp(self):
        clear_cache()
        seed_catalogs()
        self.clinic = Clinic.objects.create(name='RIO HN', address='', phone='', is_main=True)
        self.u = {k: User.objects.create_user(username=k, email=f'{k}@t.local', password='x', role=r, first_name=k, home_clinic=self.clinic) for k, r in (
            ('chu', 'CHU_DN'), ('hoa', 'TRUC_PAGE'), ('my', 'TRUC_PAGE'), ('lead', 'LEAD_MKT'), ('ltp', 'LEAD_TRUC_PAGE'), ('ltele', 'LEAD_TELE'), ('tele', 'TELE'), ('sale', 'SALE'), ('cs', 'CSKH'))}
        save_settings(self.u['chu'], {'inbox.hours': [0, 24]})

    def call(self, who, method, path='', data=None, code=200, fmt='json'):
        c = APIClient()
        c.force_authenticate(self.u[who])
        with self.captureOnCommitCallbacks(execute=True):
            r = getattr(c, method)(f'/api/inbox/{path}', data, format=fmt) if method != 'get' else c.get(f'/api/inbox/{path}', data)
        self.assertEqual(r.status_code, code, getattr(r, 'data', None))
        return getattr(r, 'data', None)

    def conv(self, who='hoa', code=201, **kw):
        return self.call(who, 'post', '', {'name': 'Minh Hằng', 'page': 'fb', 'text': 'Trị sẹo giá sao', **kw}, code)

    def act(self, c, action, who='hoa', code=200, fmt='json', **kw):
        return self.call(who, 'post', f'{c["id"]}/{action}/', kw, code, fmt)

    def lead(self, who='hoa', code=201, **kw):
        return self.call(who, 'post', 'leads/', {'name': 'Minh Hằng', 'phone': '0912345678', 'page': 'fb', **kw}, code, 'multipart')

    def back(self, c, minutes):
        """Lùi giờ khách nhắn."""
        Conversation.objects.filter(pk=c['id']).update(wait_since=timezone.now() - timedelta(minutes=minutes))


class FlowTests(Base):
    def test_steps_and_status_follow_messages(self):
        c = self.conv()
        self.assertEqual((c['status'], c['step'], c['user_name'], c['wait'], c['unread']), ('moi', 'moi', 'hoa', 0, 1))
        c = self.act(c, 'out', text='Anh gửi em ảnh nhé')
        self.assertEqual((c['status'], c['step'], c['wait'], c['unread'], c['messages'][-1]['by']), ('dang', 'anh', None, 0, 'hoa'))
        c = self.act(c, 'in', fmt='multipart', images=[png()], text='Đây em')
        self.assertEqual((c['step'], c['has_photo'], len(c['messages'])), ('so', True, 4))
        c = self.act(c, 'in', text='số em 0912.345.678 nhé')
        self.assertEqual((c['phone'], c['wait'], c['step']), ('0912345678', 0, 'so'))
        c = self.act(c, 'hold', at=(timezone.now() + timedelta(days=1)).isoformat())
        self.assertEqual((c['status'], c['wait']), ('giu', None))
        self.act(c, 'hold', code=400, at=(timezone.now() - timedelta(days=1)).isoformat())
        c = self.act(c, 'in', text='alo')
        self.assertEqual((c['status'], c['remind_at']), ('dang', None))
        self.act(c, 'drop', code=400)
        c = self.act(c, 'drop', reason='gia')
        self.assertEqual((c['status'], c['step'], c['reason'], c['wait']), ('xong', 'bo', 'Chê giá', None))
        c = self.act(c, 'in', text='Cho hỏi lại')                  # nhắn lại thì sống lại
        self.assertEqual((c['status'], c['step'], c['reason']), ('moi', 'so', ''))

    def test_reopen_puts_customer_back_in_queue(self):
        c = self.act(self.conv(), 'drop', reason='gia')
        c = self.act(c, 'reopen')
        self.assertEqual((c['status'], c['step'], c['wait'], c['reason']), ('moi', 'moi', 0, ''))
        c = self.act(self.act(c, 'out', text='Dạ'), 'drop', reason='xa')
        self.assertEqual(self.act(c, 'reopen')['wait'], None)
        self.assertEqual(self.call('hoa', 'patch', f'{c["id"]}/', {'status': 'giu'})['status'], 'giu')

    def test_validation_and_perms(self):
        self.conv(code=400, name=' ')
        self.conv(code=400, page='x')
        self.conv(code=400, text='')
        self.conv('sale', 403)
        c = self.conv()
        self.act(c, 'out', code=400, text='  ')
        self.act(c, 'zzz', code=404)
        self.act(c, 'out', who='sale', code=403, text='a')
        self.assertEqual(self.call('hoa', 'patch', f'{c["id"]}/', {'tags': ['hoi_gia', 'la'], 'note': 'x'})['tags'], ['hoi_gia'])
        self.call('my', 'delete', f'{c["id"]}/', code=403)
        self.call('hoa', 'delete', f'{c["id"]}/', code=204)

    def test_first_replier_takes_and_handover(self):
        c = self.conv('lead')
        self.assertIsNone(c['user'])
        c = self.act(c, 'out', who='my', text='Dạ')
        self.assertEqual(c['user_name'], 'my')
        self.call('my', 'patch', f'{c["id"]}/', {'user': self.u['sale'].pk}, 400)
        c = self.call('my', 'patch', f'{c["id"]}/', {'user': self.u['hoa'].pk})
        self.assertEqual(c['user_name'], 'hoa')
        self.assertTrue(Notification.objects.filter(recipient=self.u['hoa'], notif_type='inbox').exists())
        d = self.conv('lead', name='B')
        self.assertIsNone(self.act(d, 'out', who='chu', text='Dạ')['user'])          # chủ trả lời hộ thì không thành người phụ trách

    def test_mine_scope(self):
        from apps.quyen.models import RolePermission
        from apps.quyen.services import clear_cache as clear
        a, b = self.conv('hoa'), self.conv('lead', name='Chưa ai')
        RolePermission.objects.create(role='TRUC_PAGE', perms={'inbox.read': 'mine'})
        clear()
        self.assertEqual({x['id'] for x in self.call('my', 'get')['results']}, {b['id']})
        self.call('my', 'get', f'{a["id"]}/', code=404)
        self.act(a, 'out', who='my', code=404, text='x')
        self.assertEqual(self.call('hoa', 'patch', f'{a["id"]}/', {'user': self.u['my'].pk}), {'gone': True})
        clear()

    def test_search_and_period(self):
        c = self.conv()
        self.act(c, 'in', text='0912345678 gọi em')
        self.assertEqual(len(self.call('hoa', 'get', '', {'q': '345678'})['results']), 1)
        self.assertEqual(len(self.call('hoa', 'get', '', {'q': 'sẹo giá'})['results']), 1)
        self.assertEqual(self.call('hoa', 'get', '', {'q': 'zzz'})['results'], [])
        far = {'from': '2020-01-01', 'to': '2020-01-02'}
        self.assertEqual(len(self.call('hoa', 'get', '', far)['results']), 1)          # chưa xong thì luôn thấy
        self.call('hoa', 'patch', f'{c["id"]}/', {'status': 'xong'})
        self.assertEqual(self.call('hoa', 'get', '', far)['results'], [])


class ClockTests(Base):
    def test_only_working_hours(self):
        save_settings(self.u['chu'], {'inbox.hours': [8, 22]})
        at = lambda d, h, m=0: datetime.combine(d, time(h, m), timezone.get_current_timezone())
        d = timezone.localdate()
        n = d + timedelta(days=1)
        self.assertEqual(core.busy_seconds(at(d, 23), at(n, 8, 4)), 240)
        self.assertEqual(core.busy_seconds(at(d, 21, 50), at(n, 8, 10)), 1200)
        self.assertEqual(core.busy_seconds(at(d, 23), at(n, 6)), 0)
        self.assertEqual(core.busy_seconds(at(d, 10), at(d, 9)), 0)
        save_settings(self.u['chu'], {'inbox.hours': [8, 24]})
        self.assertEqual(core.busy_seconds(at(d, 23), at(n, 1)), 3600)

    def test_warns_lead_once(self):
        c = self.conv()
        self.back(c, 14)
        self.assertEqual(core.warn_late(), 0)
        self.back(c, 16)
        self.call('hoa', 'get', 'count/')
        self.assertEqual(core.warn_late(), 0)
        n = Notification.objects.filter(title__contains='chờ trả lời quá 15 phút')
        self.assertEqual({x.recipient_id for x in n}, {self.u[k].pk for k in ('hoa', 'lead', 'ltp')})
        self.act(c, 'out', text='Dạ')
        self.act(c, 'in', text='?')
        self.back(c, 20)
        self.assertEqual(core.warn_late(), 1)                                            # lần chờ mới thì báo lại

    def test_count(self):
        c = self.conv()
        self.conv(name='B')
        self.assertEqual(self.call('hoa', 'get', 'count/')['count'], 2)
        self.act(c, 'hold')
        self.assertEqual(self.call('hoa', 'get', 'count/')['count'], 1)
        Conversation.objects.filter(pk=c['id']).update(remind_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.call('hoa', 'get', 'count/')['count'], 2)
        self.assertEqual(self.call('sale', 'get', 'count/')['count'], 0)

    def test_phone_finder(self):
        for t, p in (('sdt 0912 345 678', '0912345678'), ('+84912345678', '0912345678'), ('84.912.345.678 nha', '0912345678'), ('1.200.000đ', ''), ('09123456789', ''), ('0112345678', ''), ('', '')):
            self.assertEqual(core.find_phone(t), p, t)


class LeadTests(Base):
    def test_new_customer_to_tele(self):
        c = self.conv()
        self.act(c, 'in', fmt='multipart', images=[png()])
        r = self.lead(conversation=c['id'], tele=self.u['tele'].pk, note='Sẹo rỗ 2 má')
        k = Customer.objects.get()
        self.assertEqual((r['new'], k.source, k.tele, k.truc_page, k.created_by, k.phone), (True, 'facebook', self.u['tele'], self.u['hoa'], self.u['hoa'], '0912345678'))
        self.assertEqual((CustomerImage.objects.count(), CustomerNote.objects.filter(content__contains='Sẹo rỗ 2 má').count()), (1, 1))
        d = r['conversation']
        self.assertEqual((d['status'], d['step'], d['is_lead'], d['card']['tele'], d['messages'][-1]['in_file']), ('xong', 'co', True, 'tele', True))
        self.assertFalse({'debt', 'paid', 'total_paid', 'total_debt'} & set(d['card']))
        self.assertTrue(Notification.objects.filter(recipient=self.u['tele']).exists() and Notification.objects.filter(recipient=self.u['ltele'], notif_type='new_lead_from_page').exists())
        self.lead(conversation=c['id'], code=400)
        self.act(c, 'unlink', code=400)
        self.call('lead', 'delete', f'{c["id"]}/', code=400)

    def test_old_number_is_linked_not_duplicated(self):
        p, q = Program.objects.create(name='A'), Program.objects.create(name='B')
        k = Customer.objects.create(full_name='Cũ', phone='0912345678', source='tiktok', program=p)
        self.assertEqual(self.call('hoa', 'get', 'phone/', {'phone': '0912 345 678'})['customer']['name'], 'Cũ')
        c = self.conv()
        r = self.lead(conversation=c['id'], program=q.pk)
        self.assertEqual((r['new'], r['moved'], r['conversation']['customer'], r['conversation']['is_lead'], Customer.objects.count(), CustomerTouch.objects.count()), (False, False, k.pk, False, 1, 1))
        save_settings(self.u['chu'], {'mkt.lead_first': False})
        self.assertTrue(self.lead(program=q.pk)['moved'])
        k.refresh_from_db()
        self.assertEqual(k.program, q)

    def test_rules(self):
        self.lead(code=400, phone='123')
        self.lead(code=400, name='')
        self.lead('sale', 403)
        self.lead('lead', 403, tele=self.u['tele'].pk)                                   # Lead Marketing không có quyền gán Tele
        save_settings(self.u['chu'], {'inbox.need_photo': True})
        self.lead(code=400)
        self.assertEqual((Customer.objects.count(), Conversation.objects.count()), (0, 0))
        r = self.lead(images=[png()])
        self.assertEqual((r['conversation']['status'], r['conversation']['user_name'], CustomerImage.objects.count()), ('xong', 'hoa', 1))

    def test_link_care_book_file(self):
        k = Customer.objects.create(full_name='Hương', phone='0900000001', source='zalo', cskh=self.u['cs'], is_customer=True)
        self.assertEqual([x['id'] for x in self.call('hoa', 'get', 'customers/', {'q': 'hương'})], [k.pk])
        c = self.act(self.conv(page='zl'), 'link', customer=k.pk)
        self.assertEqual((c['step'], c['customer_name'], c['is_lead']), ('co', 'Hương', False))
        self.act(c, 'care', result='van_de', note='Da đỏ')
        self.assertTrue(CustomerNote.objects.filter(channel='cham_soc', content__contains='Da đỏ').exists() and Notification.objects.filter(recipient=self.u['cs']).exists())
        day = timezone.localdate() + timedelta(days=2)
        at = lambda h: datetime.combine(day, time(h), timezone.get_current_timezone()).isoformat()
        book = lambda code=200, **kw: self.act(c, 'book', code=code, **{'at': at(9), 'clinic': self.clinic.pk, 'type': 'tu_van', **kw})
        book(400, at=at(23))
        book(400, clinic=0)
        self.assertEqual(book()['card']['ahead']['clinic'], 'RIO HN')
        book(at=at(15), type='tai_kham')
        a = Appointment.objects.get()                                                    # dời, không thêm lịch thứ hai
        self.assertEqual((timezone.localtime(a.scheduled_at).hour, a.visit_type), (15, 'tai_kham'))
        c = self.act(c, 'in', fmt='multipart', images=[png()])
        for _ in range(2):
            self.act(c, 'file', message=c['messages'][-1]['id'])
        self.assertEqual(k.images.count(), 1)
        self.assertIsNone(self.act(c, 'unlink')['customer'])


class ReceiveTests(Base):
    def row(self, i, side='k', text='chào', m=0, **kw):
        return {'thread': 'T1', 'id': f'm{i}', 'name': 'Lan', 'at': timezone.now() - timedelta(minutes=30 - m), 'side': side, 'text': text, **kw}

    def test_same_batch_twice_and_out_of_order(self):
        rows = [self.row(1), self.row(2, 'n', 'dạ', 3), self.row(3, text='0912345678', m=5)]
        self.assertEqual(core.receive('fb', rows[::-1]), {'conversations': 1, 'messages': 3})
        self.assertEqual(core.receive('fb', rows), {'conversations': 0, 'messages': 0})
        c = Conversation.objects.get()
        self.assertEqual((c.status, c.phone, core.waiting(c), c.last_text), ('dang', '0912345678', 25, '0912345678'))
        core.receive('fb', [self.row(0, 'n', 'tin cũ', -5)])                             # tin cũ về muộn không đè tin mới
        c.refresh_from_db()
        self.assertEqual((c.last_text, core.waiting(c)), ('0912345678', 25))
        self.call('lead', 'delete', f'{c.pk}/', code=400)

    def test_send_through_connection(self):
        core.receive('fb', [self.row(1)])
        c, sent = {'id': Conversation.objects.get().pk}, []
        with patch.dict(core.SENDERS, {'facebook': lambda conv, text, image: sent.append(text) or 'x9'}):
            self.act(c, 'out', text='Dạ chào chị')
            self.act(c, 'in', code=400, text='ghi tay')
            self.assertTrue(self.call('hoa', 'get', 'base/')['pages'][0]['connected'])
        self.assertEqual(sent, ['Dạ chào chị'])
        self.assertEqual(core.receive('fb', [{**self.row(9, 'n', 'Dạ chào chị', 29), 'id': 'x9'}])['messages'], 0)


class ReportTests(Base):
    def setUp(self):
        super().setUp()
        WorkShift.objects.all().delete()
        for n, a, b in (('sang', 0, 12), ('chieu', 12, 23), ('full', 0, 23)):
            WorkShift.objects.create(name=n, start_time=time(a), end_time=time(b))

    def test_people_and_shifts(self):
        a, b = self.conv(), self.conv('my', name='B')
        noon = datetime.combine(timezone.localdate() - timedelta(days=1), time(9), timezone.get_current_timezone())
        for c, wait, who in ((a, 4, 'hoa'), (b, 20, 'my')):
            Conversation.objects.filter(pk=c['id']).update(created_at=noon, wait_since=noon, last_at=noon)
            x = Conversation.objects.get(pk=c['id'])
            core.add_message(x, Message.OUT, 'Dạ', at=noon + timedelta(minutes=wait), user=self.u[who])
        self.lead(conversation=a['id'])
        d = self.call('lead', 'get', 'report/')
        r = {x['user']: x for x in d['rows']}
        self.assertEqual((r['hoa']['shift'], r['hoa']['msg'], r['hoa']['lead'], r['hoa']['first'], r['hoa']['ok'], r['my']['ok'], r['my']['first']), ('Sáng', 1, 1, 4.0, 1, 0, 20.0))
        self.assertEqual((d['total']['msg'], d['total']['lead'], d['all']), (2, 1, True))
        d = self.call('my', 'get', 'report/')
        self.assertEqual(([x['user'] for x in d['rows']], d['all']), (['my'], False))
        self.call('my', 'get', 'report/', {'from': '2020-01-01', 'to': '2026-01-01'}, 400)

    def test_settings_scope(self):
        c = APIClient()
        c.force_authenticate(self.u['ltp'])
        self.assertEqual(c.patch('/api/cauhinh/settings/', {'values': {'mkt.over_pct': 90}}, format='json').status_code, 403)
        self.assertEqual(c.get('/api/cauhinh/catalog/inbox_tag/').status_code, 200)
