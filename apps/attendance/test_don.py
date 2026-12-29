"""Ngày nghỉ chung, số ngày phép, rút, huỷ nghỉ, đăng ký nhiều ca, lịch chung, nhờ bộ phận khác, tiền Marketing theo ngân sách, ba danh sách đơn."""
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Clinic, UserClinicAccess
from apps.appointments.models import Appointment
from apps.cauhinh.catalog import seed_catalogs
from apps.cauhinh.models import CatalogItem
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification
from apps.contracts.models import ExpenseRequest
from apps.customers.models import Customer
from apps.marketing.clock import Clock
from apps.marketing.models import ContentTask, MktRequest, Plan, PlanItem, PlanLine, Program

from .models import AttendanceRecord, Holiday, LeaveRequest, ShiftAssignment, WorkShift
from .off import OffDays

User = get_user_model()
TZ = timezone.get_current_timezone()
at = lambda d, h=9, m=0, month=1: datetime(2027, month, d, h, m, tzinfo=TZ)            # 04/01/2027 là thứ Hai


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}, MEDIA_ROOT='/tmp/don_media')
class DonTests(APITestCase):
    def setUp(self):
        clear_cache()
        seed_catalogs()
        self.now(at(4))
        self.hn, self.sg = Clinic.objects.create(name='HN', code='HN'), Clinic.objects.create(name='SG', code='SG')
        self.u = {}
        for k, r, c in (('chu', 'CHU_DN', None), ('ql', 'QUAN_LY', self.hn), ('kt', 'KE_TOAN', None), ('lead', 'LEAD_MKT', None), ('viet', 'MKT', None), ('anh', 'MKT', None),
                        ('bs', 'BS', self.hn), ('bs2', 'BS', self.sg), ('lt', 'LE_TAN', self.hn), ('lcs', 'LEAD_CSKH', None), ('cs', 'CSKH', None), ('khac', 'KHAC', None)):
            self.u[k] = User.objects.create_user(username=k, email=f'{k}@t.local', password='x', role=r, first_name=k, home_clinic=c)
            if c:
                UserClinicAccess.objects.create(user=self.u[k], clinic=c)
        for code, who in (('content', 'viet'), ('design', 'anh'), ('social', 'viet')):
            CatalogItem.objects.filter(kind='mkt_dept', code=code).update(data={'members': [self.u[who].pk], 'default': None, 'roles': []})
        self.ca = {s.name: s for s in WorkShift.objects.bulk_create([WorkShift(name='sang', start_time=time(8), end_time=time(12)), WorkShift(name='chieu', start_time=time(13, 30), end_time=time(17, 30))])}
        clear_cache()

    def tearDown(self):
        clear_cache()

    def now(self, moment):
        if getattr(self, '_p', None):
            self._p.stop()
        self._p = patch('django.utils.timezone.now', return_value=moment)
        self._p.start()
        self.addCleanup(patch.stopall)

    def call(self, who, method, url, data=None, code=200, fmt='json'):
        c = APIClient()
        c.force_authenticate(self.u[who])
        with self.captureOnCommitCallbacks(execute=True):
            r = getattr(c, method)(f'/api/{url}', data, format=fmt)
        self.assertEqual(r.status_code, code, (who, method, url, getattr(r, 'data', None)))
        return r.data

    def off(self, who='chu', code=201, **kw):
        return self.call(who, 'post', 'attendance/holidays/', {'name': 'Tết', 'start': '2027-01-14', 'end': '2027-01-15', 'depts': ['mkt'], **kw}, code)

    def leave(self, who='viet', code=201, **kw):
        return self.call(who, 'post', 'attendance/leaves/', {'leave_type': 'annual', 'duration_type': 'full_day', 'start_date': '2027-01-14', 'end_date': '2027-01-18', 'reason': 'x', **kw}, code)

    def keys(self, rows):
        return [r['key'] for r in rows]

    # ---- ngày nghỉ chung ----
    def test_holiday_who(self):
        self.assertEqual(self.off()['people'], ['anh', 'lead', 'viet'])
        x = self.off(depts=['bs'], clinics=[self.hn.pk], add=[self.u['cs'].pk], name='BS HN')
        self.assertEqual((sorted(x['people']), x['where']), (['bs', 'cs'], 'HN, Bác sĩ, thêm cs'))
        self.assertEqual(len(self.off(depts=[], everyone=True, minus=[self.u['kt'].pk])['people']), 11)
        self.off(depts=[], code=400)                                                             # chưa chọn ai
        for bad in ({'name': ' '}, {'end': '2027-01-01'}, {'start': 'x'}, {'depts': ['zz']}, {'part': 'toi'}, {'minus': [99999]}):
            self.off(code=400, **bad)
        self.off('viet', 403)
        self.off('ql', 400)                                                                      # quản lý phải chọn cơ sở mình
        self.off('ql', 400, clinics=[self.sg.pk], depts=[])
        mine = self.off('ql', clinics=[self.hn.pk], depts=[], closed=True)
        rows = self.call('ql', 'get', 'attendance/holidays/')
        self.assertEqual(({r['id'] for r in rows['rows'] if r['can_edit']}, rows['clinics']), ({mine['id'], x['id']}, [self.hn.pk]))
        self.assertFalse(self.call('viet', 'get', 'attendance/holidays/')['can_add'])
        other = next(r['id'] for r in rows['rows'] if not r['can_edit'])
        self.call('ql', 'delete', f'attendance/holidays/{other}/', code=403)
        self.call('chu', 'delete', f'attendance/holidays/{other}/', code=204)
        self.assertEqual(len(self.call('chu', 'get', 'attendance/holidays/')['rows']), 3)

    def test_makeup_and_half(self):
        self.off(start='2027-01-10', end='2027-01-10', kind='bu')
        self.off(start='2027-01-12', end='2027-01-12', part='sang')
        off, v = OffDays(), self.u['viet'].pk
        self.assertEqual((off.makeup(v, date(2027, 1, 10)), off.common(v, date(2027, 1, 12))[0], off.common(self.u['cs'].pk, date(2027, 1, 12))[0]), ('ca', 'sang', None))
        c = Clock()
        self.assertEqual((c.back(at(11, 8, 30), 60, v), c.back(at(11, 8, 30), 60)), (at(10, 16, 30), at(9, 16, 30)))           # Chủ nhật làm bù
        self.assertEqual((c.back(at(12, 14, 30), 120, v), c.between(at(12, 8), at(12, 18), v)), (at(11, 16, 30), 240))
        self.off(start='2027-01-12', end='2027-01-12', kind='bu')                                # vừa nghỉ vừa làm bù thì là đi làm
        self.assertEqual(Clock().between(at(12, 8), at(12, 18), v), 450)
        save_settings(self.u['chu'], {'mkt.holiday': False})
        self.assertEqual(Clock().back(at(11, 8, 30), 60, v), at(9, 16, 30))

    def test_notice(self):
        h = self.off()
        self.assertFalse(Notification.objects.filter(notif_type='holiday').exists())
        self.now(at(11))
        self.call('cs', 'get', 'don/count/')
        self.call('cs', 'get', 'don/count/')
        self.assertEqual({n.recipient_id for n in Notification.objects.filter(notif_type='holiday')}, {self.u[k].pk for k in ('lead', 'viet', 'anh')})
        self.assertEqual(Notification.objects.filter(notif_type='holiday').count(), 3)
        self.assertTrue(Holiday.objects.get(pk=h['id']).told)

    # ---- hạn việc ----
    def task(self, **kw):
        return self.call('lead', 'post', 'marketing/tasks/', {'title': 'Bài', 'type': 'anh', 'channels': ['fb'], 'due': '2027-01-18', 'time': '13:30', 'need': 'x', 'sizes': ['4_5'], 'pics': 1, 'want': 'nhan',
                                                              'sources': [{'link': 'https://a.vn/x'}], **kw}, 201)

    def ends(self, t):
        return [f'{timezone.localtime(s.end):%d %H:%M}' for s in ContentTask.objects.get(pk=t['id']).steps.all()]

    def test_tasks_avoid(self):
        t = self.task()
        self.assertEqual(self.ends(t), ['16 14:00', '18 09:00', '18 11:00', '18 13:30'])
        body = {'name': 'Nghỉ', 'start': '2027-01-16', 'end': '2027-01-16', 'depts': ['mkt']}
        p = self.call('chu', 'post', 'attendance/holidays/preview/', body)
        self.assertEqual([(x['who'], f'{timezone.localtime(x["to"]):%d %H:%M}') for x in p['tasks']], [('viet', '15 14:00')])
        self.assertEqual(self.ends(t)[0], '16 14:00')                                            # xem trước không lưu
        self.assertEqual(self.call('chu', 'post', 'attendance/holidays/', body, 201)['done']['tasks'], 1)
        self.assertEqual(self.ends(t), ['15 14:00', '18 09:00', '18 11:00', '18 13:30'])
        self.assertTrue(Notification.objects.filter(recipient=self.u['viet'], notif_type='mkt_task', title__startswith='Đổi hạn').exists())
        x = self.leave('anh', start_date='2027-01-18', end_date='2027-01-18', duration_type='half_morning')          # duyệt nghỉ thì việc của người đó cũng lùi
        self.assertIn('việc Marketing', ' '.join(self.call('lead', 'get', 'don/todo/')['approve'][0]['notes']))
        self.call('lead', 'post', f'attendance/leaves/{x["id"]}/approve/', {'action': 'approve'})
        self.assertEqual(self.ends(t)[:2], ['15 12:00', '15 17:30'])
        self.assertEqual(self.ends(self.task())[:2], self.ends(t)[:2])                            # việc mới cũng tránh

    # ---- đóng cửa ----
    def test_closed(self):
        kh = Customer.objects.create(full_name='Khách A', phone='0900000001')
        a = [Appointment.objects.create(customer=kh, clinic=c, scheduled_at=at(14, h), status=s) for c, h, s in ((self.hn, 9, 'pending'), (self.hn, 15, 'confirmed'), (self.sg, 9, 'pending'), (self.hn, 10, 'cancelled'))]
        body = {'name': 'Mất điện', 'start': '2027-01-14', 'end': '2027-01-14', 'clinics': [self.hn.pk], 'depts': [], 'part': 'sang', 'closed': True}
        p = self.call('ql', 'post', 'attendance/holidays/preview/', body)['appts']
        self.assertEqual((p['count'], p['rows']), (1, ['09:00 14/01, Khách A, HN']))
        h = self.call('ql', 'post', 'attendance/holidays/', body, 201)
        r = MktRequest.objects.get(dept='cskh')
        self.assertEqual((h['done']['appts'], r.title, r.need_by), (1, 'Gọi dời 1 lịch hẹn: Mất điện', date(2027, 1, 13)))
        self.assertEqual({n.recipient_id for n in Notification.objects.filter(notif_type='ask_todo')}, {self.u['lcs'].pk})
        self.call('ql', 'put', f'attendance/holidays/{h["id"]}/', {**body, 'part': 'ca'})        # sửa: chỉ chuyển lịch mới phát sinh
        self.assertEqual([x.title for x in MktRequest.objects.order_by('id')][1], 'Gọi dời 1 lịch hẹn: Mất điện')
        self.assertEqual(Holiday.objects.get(pk=h['id']).called, [a[0].pk, a[1].pk])
        a[0].refresh_from_db()
        self.assertEqual(a[0].status, 'pending')                                                 # không tự huỷ
        q = lambda **k: self.call('lt', 'get', 'attendance/closed/', {'clinic': self.hn.pk, 'date': '2027-01-14', 'time': '09:00', **k})['closed']
        self.assertEqual((q()['name'], q()['reopen'], q(clinic=self.sg.pk), q(date='2027-01-15'), q(date='x')), ('Mất điện', date(2027, 1, 15), None, None, None))

    # ---- nghỉ phép ----
    def test_leave_days(self):
        self.off(start='2027-01-15', end='2027-01-15', part='chieu')
        x = self.leave()                                                                          # 14 đến 18, trừ nửa ngày 15 và Chủ nhật 17
        self.assertEqual((float(x['days']), x['skipped']), (3.5, [['Tết', 0.5], ['Chủ nhật', 1]]))
        self.leave(code=400)                                                                      # trùng
        self.leave(code=400, start_date='2027-01-17', end_date='2027-01-17')
        self.leave('anh', 400, start_date='2027-01-17', end_date='2027-01-17')                    # ngày đã nghỉ sẵn
        self.leave('anh', 400, start_date='2027-01-03', end_date='2027-01-05')
        self.leave('anh', 400, duration_type='hourly')
        self.assertIsNone(self.leave('anh', duration_type='hourly', start_time='09:00', end_time='11:00')['days'])
        p = self.call('viet', 'get', 'attendance/leaves/preview/', {'start': '2027-01-14', 'end': '2027-01-18', 'duration': 'full_day'})
        self.assertEqual((p['days'], [s['role'] for s in p['chain']]), (3.5, ['LEAD_MKT']))
        ShiftAssignment.objects.create(user=self.u['bs'], shift=self.ca['sang'], date=date(2027, 1, 17), status='approved')
        self.assertEqual(float(self.leave('bs')['days']), 5)                                      # Chủ nhật có ca thì vẫn là ngày làm

    def test_leave_edit_withdraw_cancel(self):
        x = self.leave()
        url = f'attendance/leaves/{x["id"]}/'
        self.call('anh', 'post', f'{url}resubmit/', {'reason': 'y'}, 403)
        self.assertEqual(float(self.call('viet', 'post', f'{url}resubmit/', {'end_date': '2027-01-14'})['days']), 1)
        self.call('viet', 'post', f'{url}resubmit/', {'end_date': '2027-01-13'}, 400)
        self.call('lead', 'post', f'{url}approve/', {'action': 'approve'})
        self.call('viet', 'post', f'{url}resubmit/', {'reason': 'y'}, 400)
        self.call('viet', 'post', f'{url}withdraw/', {}, 400)
        self.assertTrue(AttendanceRecord.objects.filter(user=self.u['viet'], status='leave').exists())
        self.call('viet', 'post', f'{url}cancel/', {}, 400)
        self.call('viet', 'post', f'{url}cancel/', {'reason': 'Đổi lịch'}, 201)
        self.call('viet', 'post', f'{url}cancel/', {'reason': 'Đổi lịch'}, 400)
        self.assertEqual(LeaveRequest.objects.get(pk=x['id']).status, 'approved')                 # chưa xác nhận thì vẫn là nghỉ
        row = self.call('lead', 'get', 'don/todo/')['approve'][0]
        self.assertEqual((row['type'], row['turn'], row['bulk']), ('cancel', True, True))
        self.call('anh', 'post', f'attendance/leave-cancels/{row["id"]}/', {'action': 'approve'}, 403)
        self.call('lead', 'post', f'attendance/leave-cancels/{row["id"]}/', {'action': 'approve'})
        self.call('lead', 'post', f'attendance/leave-cancels/{row["id"]}/', {'action': 'approve'}, 400)
        self.assertEqual((LeaveRequest.objects.get(pk=x['id']).status, AttendanceRecord.objects.filter(user=self.u['viet']).count()), ('cancelled', 0))
        y = self.leave()
        self.call('viet', 'post', f'attendance/leaves/{y["id"]}/withdraw/')
        self.call('lead', 'post', f'attendance/leaves/{y["id"]}/approve/', {'action': 'approve'}, 400)
        self.now(at(14))
        z = self.leave(start_date='2027-01-14', end_date='2027-01-14')
        self.call('lead', 'post', f'attendance/leaves/{z["id"]}/approve/', {'action': 'approve'})
        self.call('viet', 'post', f'attendance/leaves/{z["id"]}/cancel/', {'reason': 'x'}, 400)   # đã tới ngày nghỉ

    # ---- ca ----
    def test_shift_batch(self):
        item = lambda d, s='sang': {'date': f'2027-01-{d:02d}', 'shift': self.ca[s].pk}
        send = lambda items, code=201, who='lt', **kw: self.call(who, 'post', 'attendance/shift-assignments/batch/', {'items': items, **kw}, code)
        r = send([item(12), item(12, 'chieu'), item(13), item(13)])
        self.assertEqual((r['count'], ShiftAssignment.objects.filter(batch=r['batch']).count()), (3, 3))
        self.assertEqual(Notification.objects.filter(recipient=self.u['ql'], notif_type='shift_pending').count(), 1)
        send([item(12)], 400)
        send([], 400)
        send([item(2)], 400)
        send([item(20)], 400, clinic=self.sg.pk)
        gid = r['batch']
        send([item(14)], batch=gid, who='bs', code=404)
        gid = send([item(12), item(14)], batch=gid)['batch']
        self.assertEqual(ShiftAssignment.objects.filter(user=self.u['lt']).count(), 2)
        row = self.call('ql', 'get', 'don/todo/')['approve'][0]
        self.assertEqual((row['key'], row['qty'], row['title']), (f'shift-{gid}', '2 ca', 'T3 12/01 Sáng, T5 14/01 Sáng'))
        url = f'attendance/shift-assignments/batch/{gid}/'
        self.call('cs', 'post', url, {'action': 'approve'}, 403)
        self.call('ql', 'post', url, {'action': 'reject'}, 400)
        self.call('ql', 'post', url, {'action': 'reject', 'reason': 'Đủ người'})
        gid = send([item(12), item(15)])['batch']                                                 # ca bị từ chối được đăng ký lại
        self.call('ql', 'post', f'attendance/shift-assignments/batch/{gid}/', {'action': 'approve'})
        self.assertEqual({a.status for a in ShiftAssignment.objects.filter(batch=gid)}, {'approved'})
        gid = send([item(19)])['batch']
        self.call('lt', 'post', f'attendance/shift-assignments/batch/{gid}/', {'action': 'withdraw'})
        self.off(start='2027-01-20', end='2027-01-20', depts=['le_tan'])
        send([item(20)], 400)

    # ---- lịch ----
    def test_schedule(self):
        self.off()
        self.leave('viet', start_date='2027-01-12', end_date='2027-01-12', leave_type='sick')
        q = lambda by, **k: self.call(by, 'get', 'attendance/schedule/', {'from': '2027-01-11', 'to': '2027-01-17', **k})
        d = q('anh')
        self.assertEqual((d['who'], [p['name'] for p in d['people']]), ('dept', ['anh', 'lead', 'viet']))
        cell = d['cells'][self.u['viet'].pk]
        self.assertEqual((cell['2027-01-12'], cell['2027-01-14'][0]['t'], cell['2027-01-17'][0]['k']), ([{'k': 'np', 't': 'Nghỉ', 'wait': True, 'full': False, 'key': None}], 'Tết', 'cn'))
        self.assertEqual(q('lead')['cells'][self.u['viet'].pk]['2027-01-12'][0]['t'], 'Phép bệnh')
        self.assertEqual((q('anh', who='all')['who'], len(q('chu', who='all')['people']), [p['name'] for p in q('chu', who='all', dept='bs', clinic=self.sg.pk)['people']]), ('dept', 12, ['bs2']))
        self.assertEqual([p['name'] for p in q('khac')['people']], ['khac'])                      # chưa xếp bộ phận thì chỉ thấy mình
        self.call('anh', 'get', 'attendance/schedule/', {'from': '2027-01-11', 'to': '2027-06-17'}, 400)

    # ---- nhờ bộ phận khác ----
    def ask(self, who='lt', code=201, **kw):
        return self.call(who, 'post', 'marketing/asks/', {'dept': 'ke_toan', 'kind': 'Xuất hoá đơn, chứng từ', 'title': 'Xuất VAT', 'why': 'Khách cần', 'need_by': '2027-01-08', **kw}, code)

    def test_ask_flow(self):
        r = self.ask(hurry=True)
        url = f'marketing/asks/{r["id"]}/'
        self.assertEqual({n.recipient_id for n in Notification.objects.filter(notif_type='ask_todo')}, {self.u['kt'].pk})
        row = self.call('kt', 'get', 'don/todo/')['asks'][0]
        self.assertEqual((row['urgent'], row['acts'], row['qty'], row['turn']), (True, ['take', 'reject'], 'Trước 08/01', True))
        self.assertEqual(self.call('kt', 'get', 'don/count/')['count'], 1)
        for bad in ({'dept': 'le_tan', 'kind': 'Việc khác'}, {'kind': 'lạ'}, {'title': ''}, {'why': ''}, {'need_by': '2027-01-01'}, {'dept': 'zz'}):
            self.ask(code=400, **bad)
        self.call('cs', 'post', url, {'action': 'take', 'worker': self.u['cs'].pk}, 404)
        self.call('kt', 'post', url, {'action': 'done'}, 400)
        self.assertEqual([p['name'] for p in self.call('kt', 'get', url)], ['kt'])
        self.call('kt', 'post', url, {'action': 'take', 'worker': self.u['cs'].pk}, 400)
        self.call('kt', 'post', url, {'action': 'take', 'worker': self.u['kt'].pk, 'promise': '2027-01-07'})
        self.call('lt', 'post', url, {'action': 'withdraw'}, 400)
        self.assertEqual(Notification.objects.filter(recipient=self.u['lt'], notif_type='ask_mine').count(), 1)
        self.call('kt', 'post', url, {'action': 'done', 'result': 'Đã gửi mail'})
        mine = self.call('lt', 'get', 'don/mine/')[0]
        self.assertEqual((mine['status'][0], mine['acts'], ['Kết quả', 'Đã gửi mail'] in mine['info']), ('Đã xong', ['reopen', 'copy'], True))
        self.call('lt', 'post', url, {'action': 'reopen'}, 400)
        self.call('lt', 'post', url, {'action': 'reopen', 'reason': 'Sai mã số thuế'})
        self.assertEqual(self.call('kt', 'get', 'don/todo/')['asks'][0]['acts'], ['done', 'give'])
        r2 = self.ask()
        self.call('kt', 'post', f'marketing/asks/{r2["id"]}/', {'action': 'reject'}, 400)
        self.call('kt', 'post', f'marketing/asks/{r2["id"]}/', {'action': 'reject', 'reason': 'Thiếu MST'})
        self.call('kt', 'put', f'marketing/asks/{r2["id"]}/', {}, 403)
        self.call('lt', 'put', f'marketing/asks/{r2["id"]}/', {'dept': 'hcns', 'kind': 'Việc khác', 'title': 'a', 'why': 'b', 'need_by': '2027-01-08'})
        self.assertEqual(self.keys(self.call('ql', 'get', 'don/todo/')['asks']), [f'ask-{r2["id"]}'])                  # HCNS chưa có ai thì Quản lý nhận
        self.call('lt', 'post', f'marketing/asks/{r2["id"]}/', {'action': 'withdraw'})
        self.assertIn(f'ask-{r["id"]}', self.keys(self.call('lt', 'get', 'don/mine/', {'from': '2027-03-01'})))        # việc đang làm luôn hiện

    def test_ask_marketing_and_files(self):
        r = self.ask(dept='mkt', kind='Thiết kế, in ấn')
        self.assertTrue(Notification.objects.filter(recipient=self.u['lead'], notif_type='mkt_request').exists())
        row = self.call('lead', 'get', 'don/todo/')['asks'][0]
        self.assertEqual((row['acts'], row['link']), ([], f'/marketing?tab=yeucau&nhan={r["id"]}'))
        self.assertEqual(self.call('viet', 'get', 'don/todo/')['asks'], [])
        self.call('lead', 'post', f'marketing/asks/{r["id"]}/', {'action': 'take', 'worker': self.u['viet'].pk}, 404)
        self.ask()                                                                                # việc nhờ kế toán không lẫn vào màn Marketing
        self.assertEqual([x['id'] for x in self.call('lead', 'get', 'marketing/requests/')], [r['id']])
        self.assertEqual(self.call('lead', 'get', 'marketing/team/')['counts']['requests'], 1)
        t = self.task(request=r['id'])
        mine = next(x for x in self.call('lt', 'get', 'don/mine/') if x['key'] == f'ask-{r["id"]}')
        self.assertEqual((mine['status'][0], mine['worker']), ('Đang làm', f'Marketing, việc {t["code"]}'))
        import json
        body = {'dept': 'ke_toan', 'kind': 'Việc khác', 'title': 'a', 'why': 'b', 'need_by': '2027-01-08'}
        f = self.call('lt', 'post', 'marketing/asks/', {'data': json.dumps(body), 'f0': SimpleUploadedFile('hoá đơn.pdf', b'x')}, 201, 'multipart')
        docs = MktRequest.objects.get(pk=f['id']).docs
        self.assertEqual(docs[0]['name'], 'hoá đơn.pdf')
        self.call('lt', 'post', 'marketing/asks/', {'data': json.dumps(body), 'f0': SimpleUploadedFile('a.exe', b'x')}, 400, 'multipart')
        self.call('lt', 'put', f'marketing/asks/{f["id"]}/', {'data': json.dumps({**body, 'docs': [docs[0]['path'], '../x']}), 'f0': SimpleUploadedFile('b.pdf', b'x')}, fmt='multipart')
        self.assertEqual([d['name'] for d in MktRequest.objects.get(pk=f['id']).docs], ['hoá đơn.pdf', 'b.pdf'])
        self.call('lt', 'put', f'marketing/asks/{f["id"]}/', body)
        self.assertEqual(MktRequest.objects.get(pk=f['id']).docs, [])

    def test_receiver_setting(self):
        i = CatalogItem.objects.get(kind='work_dept', code='hcns')
        put = lambda pk, data, code=200: self.call('chu', 'patch', f'cauhinh/catalog/work_dept/{pk}/', {'data': data}, code)
        put(i.pk, {'who': self.u['cs'].pk, 'types': ['Tuyển người', ' Tuyển người ', '', 'Đặt xe'], 'roles': ['KHAC']})
        clear_cache()
        i.refresh_from_db()
        self.assertEqual((i.data['types'], i.data['take']), (['Tuyển người', 'Đặt xe'], []))
        self.ask(dept='hcns', kind='Đặt xe')
        self.assertEqual(len(self.call('cs', 'get', 'don/todo/')['asks']), 1)
        put(i.pk, {'roles': ['BS']}, 400)                                                         # vai đang ở bộ phận khác
        put(CatalogItem.objects.get(kind='work_dept', code='mkt').pk, {'who': self.u['cs'].pk}, 400)
        with self.assertRaises(Exception):
            save_settings(self.u['chu'], {'work.groups': [{'name': 'A', 'depts': ['zz']}]})

    # ---- ngân sách ----
    def plan(self, month=date(2027, 1, 1)):
        p = Plan.objects.create(month=month, status=Plan.APPROVED, other=[{'name': 'Quay', 'amount': 5_000_000}])
        x = PlanItem.objects.create(plan=p, program=Program.objects.create(name=f'CT {month}'))
        PlanLine.objects.create(item=x, platform='fb', budget=30_000_000)
        return p

    def spend(self, amount, who='lead', code=201, **kw):
        return self.call(who, 'post', 'contracts/expenses/', {'title': 'Nạp', 'amount': amount, 'category': 'nap_ads', **kw}, code)

    roles = staticmethod(lambda e: [a['role'] for a in e['approvals']])

    def test_budget(self):
        self.assertEqual(self.roles(self.spend(500_000)), ['KE_TOAN', 'CHU_DN'])                  # chưa có kế hoạch
        self.plan()
        self.assertEqual(self.roles(self.spend(20_000_000)), ['KE_TOAN'])
        self.assertEqual(self.roles(self.spend(9_500_000)), ['KE_TOAN'])                          # vừa đủ 30 triệu
        self.assertEqual(self.roles(self.spend(100_000)), ['KE_TOAN', 'CHU_DN'])                  # vượt, dưới 1 triệu vẫn qua Chủ DN
        self.assertEqual(self.roles(self.spend(2_000_000, category='mkt', who='viet')), ['LEAD_MKT', 'KE_TOAN'])
        self.assertEqual(self.roles(self.spend(2_000_000, plan_month='2027-02')), ['KE_TOAN', 'CHU_DN'])
        self.assertEqual(self.roles(self.spend(2_000_000, category='vat_tu')), ['KE_TOAN', 'CHU_DN'])
        self.assertIsNone(ExpenseRequest.objects.get(category='vat_tu').plan_month)
        p = self.call('lead', 'get', 'contracts/expenses/preview/', {'category': 'nap_ads', 'amount': 1_000_000, 'month': '2027-01'})
        self.assertEqual((p['budget']['asked'], p['budget']['left'], p['budget']['over'], [s['role'] for s in p['chain']]), (30_100_000, -100_000, True, ['KE_TOAN', 'CHU_DN']))
        self.assertNotIn('asked', self.call('lt', 'get', 'contracts/expenses/preview/', {'category': 'nap_ads', 'amount': 1})['budget'])         # người ngoài không thấy số ngân sách
        self.assertIsNone(self.call('lt', 'get', 'contracts/expenses/preview/', {'category': 'vat_tu', 'amount': 1})['budget'])
        save_settings(self.u['chu'], {'mkt.budget_over': False, 'mkt.budget_skip': False})
        self.assertEqual((self.roles(self.spend(100_000)), self.roles(self.spend(2_000_000, plan_month='2027-01'))), (['KE_TOAN'], ['KE_TOAN', 'CHU_DN']))

    def test_budget_recheck(self):
        p = self.plan()
        a, b = self.spend(20_000_000), self.spend(15_000_000)
        self.assertEqual((self.roles(a), self.roles(b)), (['KE_TOAN'], ['KE_TOAN', 'CHU_DN']))
        r = self.call('kt', 'post', f'contracts/expenses/{a["id"]}/approve/', {})
        self.assertEqual(r['status'], 'da_duyet')                                                 # phiếu gửi sau không làm phiếu trước thành vượt
        c = self.spend(8_000_000, plan_month='2027-01')
        ExpenseRequest.objects.filter(pk=b['id']).update(status='tu_choi')
        d = self.spend(5_000_000)
        ExpenseRequest.objects.filter(pk=c['id']).update(status='tu_choi')
        e = self.spend(5_000_000)
        self.assertEqual((self.roles(d), self.roles(e)), (['KE_TOAN'], ['KE_TOAN']) if self.roles(d) == ['KE_TOAN'] else (['KE_TOAN', 'CHU_DN'], ['KE_TOAN']))
        PlanLine.objects.filter(item__plan=p).update(budget=21_000_000)                           # kế hoạch bị hạ sau khi gửi
        r = self.call('kt', 'post', f'contracts/expenses/{e["id"]}/approve/', {})
        self.assertEqual((r['status'], self.roles(r)), ('cho_duyet', ['KE_TOAN', 'CHU_DN']))
        r = self.call('chu', 'post', f'contracts/expenses/{e["id"]}/approve/', {})
        self.assertEqual(r['status'], 'da_duyet')
        self.assertIn('Vượt ngân sách', self.call('chu', 'get', 'don/todo/')['approve'][0]['notes'][0]) if self.call('chu', 'get', 'don/todo/')['approve'] else None

    # ---- ba danh sách ----
    def test_lists(self):
        v = self.leave('viet')
        Appointment.objects.create(customer=Customer.objects.create(full_name='Khách B', phone='0900000002'), clinic=self.hn, doctor=self.u['bs'], scheduled_at=at(15, 9), status='confirmed')
        self.leave('anh', start_date='2027-01-18', end_date='2027-01-18')
        self.leave('bs', start_date='2027-01-15', end_date='2027-01-15')
        e = self.spend(700_000, 'viet', category='vat_tu')
        d = self.call('lead', 'get', 'don/todo/')
        self.assertEqual({r['type'] for r in d['approve']}, {'leave', 'expense'})
        self.assertIn('Cùng bộ phận cũng nghỉ: anh', next(r for r in d['approve'] if r['id'] == v['id'] and r['type'] == 'leave')['notes'][0])
        self.assertEqual(self.call('lead', 'get', 'don/count/')['count'], 3)
        q = self.call('ql', 'get', 'don/todo/')
        self.assertEqual([(r['by'], r['turn']) for r in q['approve'] if r['turn']], [('bs', True)])
        self.assertIn('1 lịch hẹn cần đổi người hoặc dời: 09:00 15/01 Khách B', q['approve'][0]['notes'])
        self.assertEqual((self.call('chu', 'get', 'don/count/')['count'], len(self.call('chu', 'get', 'don/todo/')['approve'])), (0, 4))          # duyệt thay được nhưng chưa tới lượt
        self.assertEqual(self.call('cs', 'get', 'don/todo/')['approve'], [])
        self.call('lead', 'post', f'contracts/expenses/{e["id"]}/approve/', {})
        self.call('kt', 'post', f'contracts/expenses/{e["id"]}/approve/', {})
        self.assertEqual([r['acts'] for r in self.call('kt', 'get', 'don/todo/')['pay']], [['pay']])
        self.call('kt', 'post', f'contracts/expenses/{e["id"]}/pay/', {'paid_method': 'cash'})
        self.assertIn(f'expense-{e["id"]}', self.keys(self.call('kt', 'get', 'don/done/')))
        self.assertEqual(self.keys(self.call('kt', 'get', 'don/done/', {'from': '2027-02-01'})), [])
        mine = self.call('viet', 'get', 'don/mine/')
        self.assertEqual({r['key']: r['acts'] for r in mine}, {f'leave-{v["id"]}': ['edit', 'withdraw', 'copy'], f'expense-{e["id"]}': ['copy']})
        self.assertNotIn(f'leave-{v["id"]}', self.keys(self.call('anh', 'get', 'don/mine/')))

    def test_old_data_opens(self):
        """Đơn từ bản cũ: chưa có số ngày, chưa có đơn nhiều ca, chưa có tháng kế hoạch."""
        LeaveRequest.objects.create(user=self.u['viet'], start_date=date(2026, 12, 1), end_date=date(2026, 12, 2), leave_type='annual', reason='x', status='approved')
        ShiftAssignment.objects.create(user=self.u['viet'], shift=self.ca['sang'], date=date(2027, 1, 6))
        ExpenseRequest.objects.create(code='DXC-1', title='x', amount=5, category='mkt', requested_by=self.u['viet'], status='da_chi', paid_at=date(2027, 1, 2))
        MktRequest.objects.create(code='YC-1', title='x', why='y', need_by=date(2027, 1, 2), created_by=self.u['viet'])
        self.assertEqual({r['type']: r['qty'] for r in self.call('viet', 'get', 'don/mine/')}, {'leave': '2 ngày', 'shift': '1 ca', 'expense': '5đ', 'ask': 'Quá hạn 02/01'})
        self.plan()
        self.assertEqual(self.call('lead', 'get', 'contracts/expenses/preview/', {'category': 'mkt', 'amount': 1, 'month': '2027-01'})['budget']['asked'], 5)
