"""Các kênh, chữ và kết quả từng kênh, lịch quay, công suất."""
from datetime import datetime, time, timedelta

from django.utils import timezone

from apps.accounts.models import Clinic
from apps.appointments.models import Appointment
from apps.audit.models import ActivityLog
from apps.cauhinh.services import clear_cache, save_settings
from apps.chat.models import Notification
from apps.clinics.models import Room
from apps.customers.models import Customer

from . import tests as base
from .models import ContentTask, TaskStep


class WorkTests(base.MarketingTests):
    def setUp(self):
        super().setUp()
        self.room = Room.objects.create(clinic=Clinic.objects.create(name='RIO HN', code='HN'), name='Phòng 2', room_type='treatment')
        self.at = timezone.make_aware(datetime.combine(self.day - timedelta(days=5), time(9)))

    def done(self):
        t = self.new()
        for who in ('viet', 'anh', 'lead'):
            t = self.go(who, t)
        return self.go('viet', t, links={'fb': 'https://fb.com/1', 'zl': 'https://zalo.me/1'}, checks=base.CHECKS)

    def body(self, t, **kw):
        return {'start': self.at.isoformat(), 'minutes': 90, 'tasks': [t['id']], 'room': self.room.pk, 'doctor': self.u['bs'].pk, 'crew': [self.u['anh'].pk], 'talent': 'Khách mẫu', 'note': '2 đèn', **kw}

    # ---- từng kênh ----
    def test_channel_text_time_result(self):
        t = self.new()
        t = self.go('viet', t, 'channel', channel='fb', caption='Chữ riêng', time='08:30')
        self.assertEqual((t['captions'], t['times']), ({'fb': 'Chữ riêng'}, {'fb': '08:30'}))
        self.go('viet', t, 'channel', 400, channel='tt', caption='x')
        self.go('viet', t, 'channel', 400, channel='fb', time='99:00')
        self.go('viet', t, 'channel', 400, channel='fb', result={'view': 1})             # chưa đăng
        self.go('bs2', t, 'channel', 400, channel='fb', caption='x')
        t = self.go('viet', t, 'channel', channel='fb', caption='', time='')
        self.assertEqual((t['captions'], t['times']), ({}, {}))
        t = self.done()
        t = self.go('viet', t, 'channel', channel='fb', result={'view': 1000, 'react': 50, 'msg': 3})
        self.go('viet', t, 'channel', 400, channel='fb', result={'view': -1})
        c = {x['code']: x for x in self.call('lead', 'get', f'channels/?month={self.day:%Y-%m}')['results']}
        self.assertEqual((c['fb']['view'], c['fb']['msg'], len(c['fb']['posted']), c['fb']['target'], c['zl']['no_result']), (1000, 3, 1, 20, 1))
        self.assertIn(self.new()['id'], [q['id'] for q in {x['code']: x for x in self.call('lead', 'get', 'channels/')['results']}['fb']['queue']])
        self.call('bs', 'get', 'channels/', code=403)

    # ---- lịch quay ----
    def test_shoot_flow(self):
        t = self.new(type='video')
        d = self.call('viet', 'get', 'shoots/')
        self.assertEqual([x['id'] for x in d['need']], [t['id']])
        s = self.call('viet', 'post', 'shoots/', self.body(t), 201)
        self.assertEqual((s['where'], s['doctor_name'], [c['name'] for c in s['crew']]), ('Phòng 2, RIO HN', 'bs', ['anh']))
        self.assertTrue(Notification.objects.filter(recipient=self.u['bs'], notif_type='mkt_shoot').exists())
        self.assertEqual(self.call('lead', 'get', 'shoots/')['need'], [])
        self.assertEqual(len(self.call('bs', 'get', 'shoots/')['results']), 1)            # bác sĩ thấy buổi của mình
        self.assertEqual(self.call('bs2', 'get', 'shoots/')['results'], [])
        self.call('bs', 'post', 'shoots/', self.body(t), 403)
        self.assertEqual(self.call('lead', 'get', f'tasks/{t["id"]}/')['shoots'][0]['place'], 'Phòng 2')
        later = (self.at + timedelta(days=1)).isoformat()
        self.call('lead', 'patch', f'shoots/{s["id"]}/', self.body(t, start=later, doctor=None))
        self.assertEqual(Notification.objects.filter(recipient=self.u['bs'], notif_type='mkt_shoot').count(), 2)      # người bị bỏ ra cũng biết
        self.assertIn('Giờ quay', ActivityLog.objects.get(action='mkt.shoot.edit').changes)
        self.call('lead', 'delete', f'shoots/{s["id"]}/', {}, 400)
        self.call('lead', 'delete', f'shoots/{s["id"]}/', {'reason': 'Khách bận'})
        self.assertEqual([x['id'] for x in self.call('lead', 'get', 'shoots/')['need']], [t['id']])

    def test_shoot_rules_and_clash(self):
        t = self.new(type='video')
        for bad in ({'tasks': []}, {'room': None}, {'minutes': 5}, {'crew': [self.u['sale'].pk]}, {'start': 'x'}, {'start': (timezone.now() - timedelta(hours=1)).isoformat()}):
            self.call('lead', 'post', 'shoots/', self.body(t, **bad), 400)
        self.assertEqual(self.call('lead', 'post', 'shoots/check/', self.body(t))['warn'], [])
        s = self.call('lead', 'post', 'shoots/', self.body(t), 201)
        w = self.call('lead', 'post', 'shoots/check/', self.body(t, start=(self.at + timedelta(minutes=60)).isoformat()))['warn']
        self.assertEqual(len(w), 3)                                                       # bác sĩ, phòng, người quay
        self.assertEqual(self.call('lead', 'post', 'shoots/check/', self.body(t, start=(self.at + timedelta(minutes=90)).isoformat()))['warn'], [])
        self.assertEqual(self.call('lead', 'post', 'shoots/check/', self.body(t, id=s['id']))['warn'], [])
        c = Customer.objects.create(full_name='K', phone='0911')
        Appointment.objects.create(customer=c, scheduled_at=self.at + timedelta(minutes=30), doctor=self.u['bs'], treatment_room=self.room, status='confirmed')
        self.assertEqual(len(self.call('lead', 'get', 'shoots/')['results'][0]['warn']), 2)

    def test_step_flag_from_settings(self):
        t = self.new()
        self.assertFalse(TaskStep.objects.filter(task=t['id'], shoot=True).exists())
        item = self.cat('mkt_type', 'video')
        item.data = {'steps': [{k: v for k, v in s.items() if k != 'shoot'} for s in item.data['steps']]}
        item.save()
        clear_cache()
        v = self.new(type='video')
        self.assertFalse(TaskStep.objects.filter(task=v['id'], shoot=True).exists())
        base.seed_catalogs()                                                              # nâng cấp: việc cũ cũng có dấu
        self.assertEqual(list(TaskStep.objects.filter(shoot=True).values_list('key', flat=True)), ['quay'])

    # ---- công suất ----
    def test_capacity(self):
        self.new(due=str(timezone.localdate() + timedelta(days=2)))
        d = {p['name']: p for p in self.call('lead', 'get', 'capacity/')['people']}
        self.assertEqual((d['viet']['days'], d['viet']['tasks'], d['anh']['days'], d['viet']['done']), (.7, 1, .5, 0))
        save_settings(self.u['chu'], {'mkt.capacity': 1})
        clear_cache()
        self.new(due=str(timezone.localdate() + timedelta(days=2)))
        self.assertIn('viet', next(x for x in self.call('lead', 'get', 'month/')['todos'] if x['label'] == 'Quá tải')['text'])
        self.done()
        d = self.call('lead', 'get', 'capacity/')
        self.assertEqual({p['name']: p for p in d['people']}['viet']['on_time'], 100)
        self.assertEqual(d['steps'][0]['pct'], 0)
        ContentTask.objects.all().delete()
        self.call('bs', 'get', 'capacity/', code=403)


for name in dir(base.MarketingTests):
    if name.startswith('test_'):
        setattr(WorkTests, name, None)
