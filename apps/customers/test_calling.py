"""Gọi khách: việc hôm nay, ghi kết quả, hẹn gọi lại, chia và thu hồi data, hoàn số."""
from datetime import datetime, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.cauhinh.catalog import seed_catalogs
from apps.cauhinh.models import CatalogItem, Setting
from apps.cauhinh.services import clear_cache
from apps.chat.models import Notification
from apps.contracts.models import TreatmentCourse, TreatmentSession
from apps.quyen.tests import Base

from . import calling
from .models import CallBack, CallHistory, Customer, CustomerNote


def at(h, m=0, days=0):
    d = timezone.localdate() + timedelta(days=days)
    return timezone.make_aware(datetime(d.year, d.month, d.day, h, m))


class CallBase(Base):
    def setUp(self):
        super().setUp()
        seed_catalogs()
        clear_cache()
        for r in ('TELE', 'CSKH', 'LEAD_TELE'):
            self.u[r].username = r
        self.u['TELE2'] = type(self.u['TELE']).objects.create_user(username='TELE2', email='t2@t.local', password='x', role='TELE', home_clinic=self.clinic)
        self.u['LEAD_CSKH'] = type(self.u['TELE']).objects.create_user(username='LC', email='lc@t.local', password='x', role='LEAD_CSKH', home_clinic=self.clinic)
        p = patch('django.utils.timezone.now', return_value=at(14))
        self.clock = p.start()
        self.addCleanup(p.stop)

    def lead(self, name='Data', who='TELE', mins=5, **kw):
        c = Customer.objects.create(full_name=name, phone=f'09{Customer.objects.count():08}', source='zalo', tele=who and self.u[who], **kw)
        Customer.objects.filter(pk=c.pk).update(created_at=timezone.now() - timedelta(minutes=mins), tele_at=who and timezone.now() - timedelta(minutes=mins))
        return Customer.objects.get(pk=c.pk)

    def setting(self, **kw):
        for k, v in kw.items():
            Setting.objects.update_or_create(key=k.replace('__', '.'), clinic=None, defaults={'value': v})
        clear_cache()

    def groups(self, who, dept='tele', **q):
        r = self.call(who, 'get', f'/api/calls/viec/?dept={dept}' + ''.join(f'&{k}={v}' for k, v in q.items()))
        self.assertEqual(r.status_code, 200, r.data)
        return {g['key']: [x['name'] for x in g['items']] for g in r.data['groups']}

    def log(self, who, c, result='nghe', dept='tele', code=201, **kw):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.call(who, 'post', '/api/calls/', {'customer_id': c.pk, 'dept': dept, 'result': result, **kw})
        self.assertEqual(r.status_code, code, r.data)
        return r.data


class TeleTests(CallBase):
    def test_work_groups(self):
        self.lead('Mới', mins=5)
        self.lead('Nóng', mins=2, data_type='nong')
        self.lead('Quá', mins=130)
        self.lead('Người khác', who='TELE2')
        self.lead('Chưa giao', who=None)
        self.lead('Đang theo', status='da_goi', mins=600)
        hen, sau = self.lead('Tới giờ', status='hen_goi'), self.lead('Chiều', status='hen_goi')
        calling.set_callback(hen, 'tele', at(13, 50), self.u['TELE'])
        calling.set_callback(sau, 'tele', at(16), self.u['TELE'])
        calling.set_callback(self.lead('Mai', status='hen_goi'), 'tele', at(9, days=1), self.u['TELE'])
        g = self.groups('TELE')
        self.assertEqual(list(g), ['qua', 'tre', 'moi', 'nay', 'cu'])
        self.assertEqual((g['qua'], g['tre'], g['moi'], g['nay'], g['cu']), (['Quá'], ['Tới giờ'], ['Nóng', 'Mới'], ['Chiều'], ['Đang theo']))
        lead = self.groups('LEAD_TELE')
        self.assertEqual((lead['chua'], 'Người khác' in lead['moi']), (['Chưa giao'], True))
        self.assertEqual(self.groups('LEAD_TELE', nguoi=self.u['TELE2'].pk), {'moi': ['Người khác']})
        for who, dept in (('TELE', 'sale'), ('SALE', 'tele'), ('MKT', 'tele'), ('LE_TAN', 'cskh')):
            self.assertEqual(self.call(who, 'get', f'/api/calls/viec/?dept={dept}').status_code, 403, who)

    def test_night_data_counts_from_opening(self):
        self.assertEqual(calling.minutes_between(at(23, days=-1), at(8, 10)), 10)
        self.assertEqual(calling.minutes_between(at(19, 50, days=-1), at(8, 5)), 15)
        self.assertEqual(calling.in_hours(at(19, 45)), at(19, 45))
        self.assertEqual(calling.in_hours(at(20, 15)), at(8, days=1))
        self.assertEqual(calling.in_hours(at(6)), at(8))

    def test_talk_needs_next_step(self):
        c = self.lead()
        self.log('TELE', c, code=400)
        self.log('TELE', c, next='hen_goi', code=400)
        self.log('TELE', c, next='hen_goi', again_at=at(13).isoformat(), code=400)
        self.log('TELE', c, next='khong_qt', code=400)
        self.log('TELE', c, next='len_don', code=400)                    # bước của Sale
        self.log('TELE2', c, next='dat_lich', code=403)
        self.assertEqual(CallHistory.objects.count(), 0)
        self.log('TELE', c, next='hen_goi', again_at=at(16).isoformat(), notes='Khách bận')
        c.refresh_from_db()
        b = CallBack.objects.get()
        self.assertEqual((c.status, c.call_count, b.due_at, b.note, b.told_at), ('hen_goi', 1, at(16), 'Khách bận', None))
        self.assertEqual(CallHistory.objects.get().wait_minutes, 5)
        self.assertIn('Gọi lần 1: Đã nghe máy, hẹn gọi lại. Khách bận', CustomerNote.objects.get().content)
        self.log('TELE', c, next='khong_qt', reason='gia_cao')
        c.refresh_from_db()
        self.assertEqual((c.status, CallBack.objects.filter(done_at=None).count(), self.groups('TELE')), ('khong_qt', 0, {}))
        d = self.call('TELE', 'get', f'/api/calls/khach/{c.pk}/?dept=tele').data
        self.assertEqual((d['number'], d['calls'][0]['reason'], d['calls'][1]['next'], d['debt']), (3, 'Giá cao', 'Hẹn gọi lại', None))

    def test_missed_calls_retry_then_stop(self):
        self.setting(call__max_miss=3)
        c = self.lead()
        r = self.log('TELE', c, 'khong_nghe')
        self.assertEqual((r['due_at'], r['auto']), (at(14, 30), True))
        self.clock.return_value = at(19, 50)
        self.assertEqual(self.log('TELE', c, 'thue_bao')['due_at'], at(8, days=1))
        r = self.log('TELE', c, 'khong_nghe')
        c.refresh_from_db()
        self.assertEqual((r['gave_up'], r['due_at'], c.status, self.groups('TELE')), (True, None, 'khong_ll', {}))
        self.log('TELE', c, next='hen_goi', again_at=at(9, days=1).isoformat())
        self.assertFalse(self.log('TELE', c, 'khong_nghe')['gave_up'])           # nghe máy rồi thì đếm lại từ đầu

    def test_customer_status_not_dragged_back(self):
        c = self.lead(is_customer=True, status='dang_cham_soc')
        self.log('TELE', c, 'khong_nghe')
        c.refresh_from_db()
        self.assertEqual(c.status, 'dang_cham_soc')

    def test_booking_closes_callback_and_cancel_reopens(self):
        c = self.lead(status='hen_goi')
        calling.set_callback(c, 'tele', at(13), self.u['TELE'])
        self.clock.return_value = at(14, 1)
        a = self.appt(customer=c, scheduled_at=at(10, days=1))
        self.assertEqual(self.groups('TELE').get('tre'), None)
        a.status = 'cancelled'
        a.save()
        self.assertEqual(self.groups('TELE')['tre'], ['Data'])

    def test_due_bell_once(self):
        c = self.lead(status='hen_goi')
        calling.set_callback(c, 'tele', at(13, 59), self.u['TELE'])
        calling.run_due(force=True)
        calling.run_due(force=True)
        n = Notification.objects.get(recipient=self.u['TELE'])
        self.assertEqual((n.title, n.notif_type, n.data['customer_id']), ('Tới giờ gọi lại Data', 'call', c.pk))
        self.assertEqual(self.call('TELE', 'get', '/api/calls/nhac/').data, {'due': 1})
        self.assertEqual(self.call('KE_TOAN', 'get', '/api/calls/nhac/').data, {'due': 0})

    def test_late_tells_lead_once_and_reassign_restarts_clock(self):
        a, b = self.lead('A', mins=125), self.lead('B', mins=119)
        calling.run_due(force=True)
        calling.run_due(force=True)
        n = Notification.objects.get(recipient=self.u['LEAD_TELE'])
        self.assertEqual((n.title, ' 1. Mở' in n.body), ('1 data quá 2 giờ chưa gọi', True), n.body)
        self.assertEqual(Notification.objects.filter(recipient=self.u['TELE']).count(), 1)
        body = {'dept': 'tele', 'ids': [a.pk, b.pk], 'users': [self.u['TELE'].pk, self.u['TELE2'].pk]}
        self.assertEqual(self.call('TELE', 'post', '/api/calls/giao/', body).status_code, 403)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.call('LEAD_TELE', 'post', '/api/calls/giao/', body)
        self.assertEqual(r.data, {'moved': 2, 'kept': 0, 'people': [{'id': self.u['TELE2'].pk, 'name': self.u['TELE2'].display_name, 'count': 2}]})
        a.refresh_from_db()
        self.assertEqual((a.tele, a.tele_at, a.late_told_at), (self.u['TELE2'], at(14), None))
        self.assertEqual(self.groups('TELE2'), {'moi': ['A', 'B']})
        self.assertEqual(ActivityLog.objects.filter(action='customer.assign').count(), 2)
        self.assertTrue(Notification.objects.filter(recipient=self.u['TELE'], title='2 khách của bạn được giao cho người khác').exists())
        self.clock.return_value = at(16, 1)
        calling.run_due(force=True)
        self.assertEqual(Notification.objects.filter(recipient=self.u['LEAD_TELE'], title__contains='quá 2 giờ').count(), 2)

    def test_auto_take_only_when_on(self):
        c = self.lead(mins=130)
        self.setting(lead__auto_take=True)
        with self.captureOnCommitCallbacks(execute=True):
            calling.run_due(force=True)
        c.refresh_from_db()
        self.assertEqual(c.tele, self.u['TELE2'])
        log = ActivityLog.objects.get(action='customer.assign')
        self.assertEqual((log.actor, 'tự chia lại' in log.summary), (None, True))

    def test_split_even_hot_first(self):
        ids = [self.lead(f'D{i}', who=None, data_type='nong' if i in (3, 4) else 'thuong').pk for i in range(5)]
        r = self.call('LEAD_TELE', 'post', '/api/calls/giao/', {'dept': 'tele', 'ids': ids, 'users': [self.u['TELE'].pk, self.u['TELE2'].pk]})
        self.assertEqual(sorted(p['count'] for p in r.data['people']), [2, 3])
        self.assertEqual(Customer.objects.filter(data_type='nong', tele=self.u['TELE']).count(), 1)
        for bad in ({'users': [self.u['SALE'].pk]}, {'users': []}, {'ids': []}, {'ids': ['x']}, {'ids': [999999]}):
            self.assertIn(self.call('LEAD_TELE', 'post', '/api/calls/giao/', {'dept': 'tele', 'ids': ids, 'users': [self.u['TELE'].pk], **bad}).status_code, (400, 403), bad)

    def test_tele_at_follows_any_change(self):
        c = self.lead(mins=500)
        c.address = 'HN'
        c.save(update_fields=['address'])
        self.assertLess(Customer.objects.get(pk=c.pk).tele_at, at(10))
        self.call('LEAD_TELE', 'patch', f'/api/customers/{c.pk}/', {'tele': self.u['TELE2'].pk})
        self.assertEqual(Customer.objects.get(pk=c.pk).tele_at, at(14))

    def test_return_number(self):
        c, url = self.lead(), '/api/calls/return-request/'
        from rest_framework.test import APIClient
        t = APIClient()
        t.force_authenticate(self.u['TELE'])
        self.assertEqual(t.post(url, {'customer_id': c.pk, 'reason_type': 'treu'}).status_code, 400)
        f = lambda: SimpleUploadedFile('a.mp3', b'x')      # noqa: E731
        self.assertEqual(t.post(url, {'customer_id': c.pk, 'recording_file': f()}).status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            r = t.post(url, {'customer_id': c.pk, 'reason_type': 'treu', 'reason': 'Trêu', 'recording_file': f()})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(Notification.objects.filter(recipient=self.u['LEAD_TELE'], notif_type='return').exists())
        self.assertEqual(t.post(url, {'customer_id': c.pk, 'reason_type': 'treu', 'recording_file': f()}).status_code, 400)
        go, body = f'{url}{r.data["id"]}/approve/', {'action': 'reject'}
        self.assertEqual(self.call('TELE', 'post', go, body).status_code, 403)
        self.assertEqual(self.call('LEAD_TELE', 'post', go, body).status_code, 400)
        self.assertEqual(self.call('LEAD_TELE', 'post', go, {**body, 'note': 'Số vẫn đổ chuông'}).status_code, 200)
        c.refresh_from_db()
        self.assertEqual((c.status, c.tele, self.groups('TELE')), ('da_goi', self.u['TELE'], {'tre': ['Data']}))
        self.setting(lead__return_audio=False)
        r = t.post(url, {'customer_id': c.pk, 'reason_type': 'khong_ton_tai'})
        self.assertEqual(self.call('LEAD_TELE', 'get', '/api/calls/viec/?dept=tele').data['returns'], 1)
        self.call('LEAD_TELE', 'post', f'{url}{r.data["id"]}/approve/', {'action': 'approve'})
        c.refresh_from_db()
        self.assertEqual((c.status, c.tele), ('sai_so', None))
        self.assertEqual(self.call('LEAD_TELE', 'post', f'{url}{r.data["id"]}/approve/', {'action': 'approve'}).status_code, 404)

    def test_history(self):
        a, b = self.lead('A'), self.lead('B', who='TELE2')
        self.log('TELE', a, 'khong_nghe')
        self.log('TELE', a, next='dat_lich')
        self.log('TELE2', b, 'sai_so')
        CallHistory.objects.create(customer=a, tele=self.u['TELE'], call_number=9, result='hen_goi')
        r = self.call('TELE', 'get', '/api/calls/?dept=tele').data
        self.assertEqual((r['count'], r['numbers']), (3, {'total': 3, 'talk': 2, 'book': 1, 'wait': 5}))
        self.assertIn('Hẹn gọi lại', [x['result'] for x in r['results']])
        self.assertEqual(self.call('LEAD_TELE', 'get', f'/api/calls/?dept=tele&nguoi={self.u["TELE2"].pk}').data['count'], 1)
        self.assertEqual(self.call('LEAD_TELE', 'get', '/api/calls/?dept=tele&kq=sai_so').data['results'][0]['name'], 'B')
        self.assertEqual(self.call('LEAD_TELE', 'get', '/api/calls/?dept=tele&from=2020-01-01&to=2020-02-01').data['count'], 0)


class SaleTests(CallBase):
    def visit(self, status, days=0, h=15, who='SALE', **kw):
        c = Customer.objects.create(full_name=f'{status}{days}', phone=f'08{Customer.objects.count():08}', source='zalo', sale=self.u[who])
        return c, self.appt(customer=c, status=status, visit_type='tu_van', scheduled_at=at(h, days=days), **kw)

    def test_sale_sees_unsold(self):
        """Chốt 20/11 và 29/12: khách tư vấn chưa mua thì Sale tự chăm tiếp."""
        cc, a = self.visit('chua_chot', -5, cancel_note='Giá cao')
        self.visit('pending')
        self.visit('chua_chot', -5, who='SALE2')
        draft = Customer.objects.create(full_name='Đơn', phone='0801', source='zalo', sale=self.u['SALE'])
        self.make_contract(draft, 'SALE', 'pending_kt')
        g = self.groups('SALE', 'sale')
        self.assertEqual(g, {'cho': ['pending0'], 'cc': ['chua_chot-5'], 'don': ['Đơn']})
        rows = {c['full_name']: c for c in self.call('SALE', 'get', '/api/customers/?man=sale').data['results']}
        self.assertEqual({k: v['step'] for k, v in rows.items()}, {'Khách A': '', 'Đơn': 'don', 'pending0': 'cho', 'chua_chot-5': 'cc'})
        self.assertEqual(rows['chua_chot-5']['unsold_reason'], 'Giá cao')
        self.assertEqual([c['full_name'] for c in self.call('SALE', 'get', '/api/customers/?man=sale&step=cc').data['results']], ['chua_chot-5'])
        s = self.call('SALE', 'get', '/api/customers/sale-stats/').data
        self.assertEqual((s['total'], s['cc'], s['cho'], s['don'], s['revenue_month'] is not None), (4, 1, 1, 1, True))
        self.assertEqual(self.call('TELE', 'get', '/api/customers/sale-stats/').status_code, 403)
        self.make_contract(self.customer, 'SALE', 'rejected')                    # khach da mua, them don moi bi tra lai: van dem
        Customer.objects.filter(pk=self.customer.pk).update(is_customer=True)
        self.assertEqual(self.call('SALE', 'get', '/api/customers/sale-stats/').data['don'], 2)
        self.assertEqual(self.call('SALE', 'get', '/api/customers/?man=sale&don=true').data['count'], 2)
        self.log('SALE', cc, dept='sale', next='khong_mua', reason='o_xa')
        self.clock.return_value = at(14, days=20)
        self.assertNotIn('cc', self.groups('SALE', 'sale'))
        self.appt(customer=cc, status='chua_chot', visit_type='tu_van', scheduled_at=at(10, days=1))      # tới tư vấn lại thì lại phải chăm
        self.assertEqual(self.groups('SALE', 'sale')['cc'], ['chua_chot-5'])

    def test_call_hides_for_some_days_and_does_not_touch_tele(self):
        cc, _ = self.visit('chua_chot', -5)
        self.log('SALE', cc, 'khong_nghe', dept='sale')
        cc.refresh_from_db()
        self.assertEqual((cc.status, cc.call_count, CallBack.objects.get().dept), ('chua_goi', 0, 'sale'))
        self.assertEqual(self.groups('SALE', 'sale'), {'nay': ['chua_chot-5']})
        self.assertEqual(self.groups('LEAD_TELE').get('nay'), None)


class CareTests(CallBase):
    def bought(self, days, n=5, **kw):
        c = Customer.objects.create(full_name=f'K{days}', phone=f'07{Customer.objects.count():08}', source='zalo', cskh=self.u['CSKH'], is_customer=True, status='dang_cham_soc', **kw)
        g = TreatmentCourse.objects.create(customer=c, contract=self.make_contract(c, 'SALE'), service=self.service, so_buoi=n)
        TreatmentSession.objects.create(course=g, date=timezone.localdate() - timedelta(days=days))
        return c

    def test_care_groups_and_talk_clears(self):
        c, _, _ = self.bought(1), self.bought(15), self.bought(25)
        self.bought(3, care_status='khieu_nai')
        self.assertEqual(self.groups('CSKH', 'cskh'), {'gap': ['K3'], 'tham': ['K1'], 'lich': ['K15'], 'roi': ['K25']})
        self.assertEqual(self.groups('LEAD_CSKH', 'cskh')['tham'], ['K1'])
        self.log('CSKH', c, 'on', dept='cskh', next='xong')
        self.assertEqual(CustomerNote.objects.get().channel, 'cham_soc')
        self.assertNotIn('tham', self.groups('CSKH', 'cskh'))
        r = self.call('QUAN_LY', 'get', '/api/customers/?can=risk,book').data
        self.assertEqual({x['full_name'] for x in r['results']}, {'K15', 'K25'})
        self.assertEqual(self.call('QUAN_LY', 'get', '/api/customers/?can=all').data['count'], 3)

    def test_miss_is_not_care(self):
        c = self.bought(1)
        self.log('CSKH', c, 'khong_nghe', dept='cskh', notes='Đổ chuông')
        self.assertEqual(CustomerNote.objects.get().channel, 'noi_bo')
        self.assertEqual(calling.care_kind(c), 'care')
        self.assertEqual((self.groups('CSKH', 'cskh'), CallBack.objects.get().due_at), ({}, at(8, days=1)))          # CSKH gọi hụt thì dời sang hôm sau

    def test_problem(self):
        c = self.bought(1)
        self.log('CSKH', c, 'van_de', dept='cskh', code=400)
        self.log('CSKH', c, 'van_de', dept='cskh', issue='hen', code=400)
        self.log('CSKH', c, 'van_de', dept='cskh', issue='bac_si', notes='Đỏ rát', code=400)
        self.appt(customer=c, status='done', bs_dieu_tri=self.u['BS'], scheduled_at=at(9, days=-1))
        self.assertEqual(self.log('CSKH', c, 'van_de', dept='cskh', issue='bac_si', notes='Đỏ rát')['due_at'], at(8, days=1))
        self.assertTrue(Notification.objects.filter(recipient=self.u['BS'], notif_type='care_doctor').exists())
        self.log('CSKH', c, 'van_de', dept='cskh', issue='khieu_nai', notes='Thâm lại')
        c.refresh_from_db()
        self.assertEqual(c.care_status, 'khieu_nai')
        self.assertEqual((c.complaints.get().content, c.complaints.get().doctor), ('Thâm lại', None))

    def test_money_hidden_in_detail(self):
        c = self.bought(1)
        self.assertEqual(self.call('CSKH', 'get', f'/api/calls/khach/{c.pk}/?dept=cskh').data['debt'], 1000)
        self.assertEqual(self.call('SALE', 'get', f'/api/calls/khach/{c.pk}/?dept=sale').status_code, 403)

    def test_old_catalog_gets_new_status(self):
        CatalogItem.objects.filter(kind='lead_status', code='khong_ll').delete()
        seed_catalogs()
        self.assertTrue(CatalogItem.objects.filter(kind='lead_status', code='khong_ll', is_system=True).exists())
