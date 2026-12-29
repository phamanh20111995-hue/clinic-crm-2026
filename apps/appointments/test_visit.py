"""Buổi khám: từng dịch vụ, thông số, hàng chờ máy, hoàn thành 2 bước, tiền sử."""
from django.utils import timezone
from rest_framework.test import APIClient

from apps.charts.models import ChartMarker, TreatmentChart
from apps.contracts.models import TreatmentSession
from apps.customers.care import compute_care_flag
from apps.customers.models import CustomerNote, IntakeForm, MedicalHistory

from . import tests
from .models import Appointment, VisitService


class BuoiKhamTests(tests.LichHenTests):
    def go(self, c=0, status='in_progress', services=None, **kw):
        a = Appointment.objects.create(customer=self.c[c], clinic=self.hn, scheduled_at=kw.pop('at', timezone.now()), visit_type='dieu_tri', status=status, service=self.seo, **kw)
        a.services.set(services or [self.seo])
        return a

    def line(self, who, a, method='patch', **d):
        q = f'?service={d.pop("service")}' if method == 'delete' else ''
        return self.call(who, method, f'{a.pk}/lines/{q}', d)

    def cus(self, who, method, pk, data=None):
        c = APIClient()
        c.force_authenticate(self.u[who])
        return getattr(c, method)(f'/api/customers/{pk}/health/', data, format='json')

    def test_lines(self):
        self.seo.params = ['Năng lượng', 'Số lượt']
        self.seo.save()
        k, a = self.course(), self.go()
        x = self.call('lt', 'get', f'{a.pk}/visit/').data
        self.assertEqual([(i['name'], i['courses'], i['done'], i['param_names']) for i in x['lines']], [('Trị sẹo', [], False, ['Năng lượng', 'Số lượt'])])
        self.assertEqual(x['number'], 1)
        r = self.line('lt', a, service=self.seo.pk, course=k.pk, worker=self.u['ktv'].pk)
        self.assertEqual((r.data['lines'][0]['courses'], r.data['lines'][0]['worker_name']), ([k.pk], 'KTV'))
        a.refresh_from_db()
        self.assertEqual((a.treatment_course_ids, a.ktv), ([k.pk], self.u['ktv']))
        self.assertEqual(self.line('lt', a, service=self.seo.pk, done=True).status_code, 403)
        r = self.line('ktv', a, service=self.seo.pk, done=True, params={'Năng lượng': '300'})
        self.assertEqual((r.status_code, r.data['lines'][0]['done'], r.data['lines'][0]['params']), (200, True, {'Năng lượng': '300'}))
        self.assertEqual(self.line('ktv', a, service=self.seo.pk, params={'Số lượt': '2'}).data['lines'][0]['params'], {'Năng lượng': '300', 'Số lượt': '2'})
        self.assertEqual(self.line('ktv', a, service=self.seo.pk, params={'Lạ': '2'}).status_code, 400)
        self.assertEqual(self.line('lt', a, service=self.nam.pk).status_code, 400)
        self.assertEqual(len(self.line('lt', a, service=self.nam.pk, add=True).data['lines']), 2)
        self.assertEqual(self.line('lt', a, service=self.nam.pk, course=k.pk).status_code, 400)       # gói của dịch vụ khác
        self.assertEqual(len(self.line('lt', a, 'delete', service=self.nam.pk).data['lines']), 1)
        self.assertEqual(self.line('lt2', a, service=self.seo.pk, course=None).status_code, 404)
        self.assertEqual(self.line('lt', a, service=self.seo.pk, worker=self.u['sale'].pk).status_code, 400)
        self.assertTrue(any('Năng lượng' in i['changes'] for i in self.call('lt', 'get', f'{a.pk}/visit/').data['log']))

    def test_finish(self):
        k, a = self.course(), self.go(services=[self.seo, self.nam], treatment_course_ids=[])
        a.treatment_course_ids = [k.pk]
        a.save()
        chart = TreatmentChart.objects.create(customer=self.c[0], chart_date=timezone.localdate())
        for s in (self.seo, self.nam):
            ChartMarker.objects.create(chart=chart, map='mat', zone='cam', zone_name='Cằm', kind='dich_vu', service=s, item_name=s.name, color='#6d28d9', state='ke_hoach')
        self.assertEqual(self.call('lt', 'get', f'{a.pk}/visit/').data['lines'][0]['zones'], ['Cằm'])
        out = lambda **d: self.call('lt', 'post', f'{a.pk}/checkout/', d)
        self.assertIn('chưa chọn gói', out(done=[self.seo.pk, self.nam.pk]).data['detail'])
        self.assertIn('Chưa chọn dịch vụ', out(done=[]).data['detail'])
        self.assertIn('người làm', out(done=[self.seo.pk]).data['detail'])
        self.assertEqual(out(done=[999]).status_code, 400)
        self.line('lt', a, service=self.seo.pk, worker=self.u['ktv2'].pk)
        self.seo.params = ['Năng lượng']
        self.seo.save()
        self.put(need_params=True)
        self.assertIn('thông số', out(done=[self.seo.pk]).data['detail'])
        self.assertFalse(VisitService.objects.filter(done=True).exists())
        self.put(need_params=False)
        r = out(done=[self.seo.pk], reaction='Đỏ rát')
        self.assertEqual((r.status_code, r.data['ghi_buoi']), (200, 1), r.data)
        self.assertEqual(TreatmentSession.objects.get(appointment=a).ktv, self.u['ktv2'])
        self.assertEqual(set(ChartMarker.objects.values_list('service__name', 'state')), {('Trị sẹo', 'da_lam'), ('Trị nám', 'ke_hoach')})
        self.assertTrue(CustomerNote.objects.filter(content__contains='Đỏ rát', appointment=a).exists())
        flag = compute_care_flag(self.c[0], timezone.localdate() + timezone.timedelta(days=1))
        self.assertEqual((flag['kind'], 'phan ung' in flag['label']), ('care', True))
        self.assertEqual(self.line('ql', a, service=self.seo.pk, params={}).status_code, 400)        # đã về thì khoá
        # không làm gì, có lý do: không trừ gói đã chọn sẵn
        b = self.go(c=0)
        b.treatment_course_ids = [k.pk]
        b.save()
        r = self.call('lt', 'post', f'{b.pk}/checkout/', {'done': [], 'no_session_reason': 'Khách mệt'})
        self.assertEqual((r.status_code, r.data['ghi_buoi'], r.data['treatment_course_ids']), (200, 0, []))

    def test_next_plan(self):
        k, a = self.course(), self.go(ktv=self.u['ktv'])
        a.treatment_course_ids = [k.pk]
        a.save()
        self.assertEqual(self.call('lt', 'post', f'{a.pk}/checkout/', {'done': [self.seo.pk], 'next_plan': 'khong'}).status_code, 200)
        x = self.call('lt', 'get', f'{a.pk}/visit/').data
        self.assertEqual((x['next_plan'], x['lines'][0]['done']), ('khong', True))
        day = lambda n: timezone.localdate() + timezone.timedelta(days=n)
        n = x['lines'][0]['rebook_days']
        self.assertNotEqual(compute_care_flag(self.c[0], day(n))['kind'], 'book')
        c = x['lines'][0]['care_days']
        self.book(day=day(n + 5), visit_type='dieu_tri')          # có lịch sau vẫn phải gọi hỏi thăm
        self.assertEqual((compute_care_flag(self.c[0], day(c))['kind'], compute_care_flag(self.c[0], day(c + 3))['kind']), ('care', 'ok'))
        Appointment.objects.filter(status='pending').delete()
        Appointment.objects.filter(pk=a.pk).update(next_plan='goi')
        self.assertEqual(compute_care_flag(self.c[0], day(n))['kind'], 'book')

    def test_last_visit(self):
        self.seo.params = ['Năng lượng']
        self.seo.save()
        k, old = self.course(), self.go(at=timezone.now() - timezone.timedelta(days=28), ktv=self.u['ktv'])
        VisitService.objects.create(appointment=old, service=self.seo, params={'Năng lượng': '300'})
        Appointment.objects.filter(pk=old.pk).update(status='done')
        CustomerNote.objects.create(customer=self.c[0], channel='dieu_tri', content='Đỏ nhẹ', appointment=old)
        a = self.go()
        x = self.call('lt', 'get', f'{a.pk}/visit/').data
        self.assertEqual((x['last']['id'], x['last']['note'], x['last']['people'], x['lines'][0]['last']['params']), (old.pk, 'Đỏ nhẹ', ['KTV'], {'Năng lượng': '300'}))
        self.assertEqual((x['courses'][0]['left'], x['visits']), (5, 1))
        self.assertIsNone(self.call('lt', 'get', f'{old.pk}/visit/').data['last'])
        self.assertEqual(k.pk, x['courses'][0]['id'])

    def test_deleted_notes(self):
        n = CustomerNote.objects.create(customer=self.c[0], channel='noi_bo', content='Nhầm', author=self.u['lt'])
        def call(who, method, tail=''):
            c = APIClient()
            c.force_authenticate(self.u[who])
            return getattr(c, method)(f'/api/customers/notes/{tail}')
        q = f'?customer={self.c[0].pk}'
        self.assertEqual(call('lt', 'delete', f'{n.pk}/').status_code, 204)
        self.assertEqual(call('lt', 'get', q).data, [])
        r = call('ql', 'get', q + '&deleted=1').data
        self.assertEqual((r[0]['content'], r[0]['deleted_by_name'], bool(r[0]['deleted_at'])), ('Nhầm', self.u['lt'].display_name, True))
        self.assertEqual((len(call('lt', 'get', q + '&deleted=1').data), len(call('sale', 'get', q + '&deleted=1').data)), (1, 0))

    def test_machine_queue(self):
        a = self.go(0)
        a.machines.set([self.co2])
        b, c = self.go(1, 'waiting_treat'), self.go(2, 'waiting_treat')
        r = self.call('lt', 'get', 'machines/').data[0]
        self.assertEqual(([x['id'] for x in r['using']], [x['id'] for x in r['waiting']]), ([a.pk], [b.pk, c.pk]))
        self.assertEqual(self.call('lt', 'get', f'{c.pk}/visit/').data['lines'][0]['queue'], 2)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.call('lt', 'post', f'{a.pk}/checkout/', {'done': [], 'no_session_reason': 'x'}).status_code, 200)
        from apps.chat.models import Notification
        self.assertTrue(Notification.objects.filter(recipient=self.u['lt'], title__contains='CO2 vừa trống').exists())

    def test_health(self):
        pk = self.c[0].pk
        r = self.cus('lt', 'get', pk).data
        self.assertEqual((r['unasked'], r['alerts'], r['can_edit']), (len(r['questions']), [], True))
        IntakeForm.objects.create(customer=self.c[0], token='t', status='submitted', submitted_at=timezone.now(), expires_at=timezone.now(), answers={'ts_di_ung_te': 'co', 'ts_mang_thai': 'khong', 'di_ung': 'Không'})
        r = self.cus('lt', 'get', pk).data
        self.assertEqual((r['alerts'], r['answers']), (['Dị ứng thuốc tê'], {'ts_di_ung_te': 'co', 'ts_mang_thai': 'khong'}))
        r = self.cus('lt', 'patch', pk, {'answers': {'ts_mang_thai': 'co', 'ts_di_ung_te': ''}, 'allergy': 'Tôm'}).data
        self.assertEqual((r['alerts'], r['answers'], r['log'][0]['changes']['Đang mang thai']), (['Đang mang thai', 'Dị ứng: Tôm'], {'ts_mang_thai': 'co'}, ['Không', 'Có']))
        self.assertEqual(self.cus('sale', 'patch', pk, {'allergy': 'x'}).status_code, 403)
        self.assertEqual(self.cus('ktv', 'get', pk).status_code, 404)
        self.assertEqual(self.cus('lt', 'patch', pk, {'answers': {'ts_mang_thai': 'bua'}}).status_code, 400)

    def test_intake_fills_health(self):
        form = IntakeForm.objects.create(customer=self.c[0], token='abc', expires_at=timezone.now() + timezone.timedelta(hours=1))
        MedicalHistory.objects.create(customer=self.c[0], answers={'ts_seo_loi': 'co'}, drugs='Vitamin C')
        c = APIClient()
        self.assertIn({'code': 'ts_mang_thai', 'name': 'Đang mang thai'}, c.get('/api/intake/abc/').data['questions'])
        self.assertEqual(c.post('/api/intake/abc/', {'consent': True, 'answers': {'ts_mang_thai': 'co', 'di_ung': 'Phấn hoa'}}, format='json').status_code, 200)
        h = MedicalHistory.objects.get(customer=self.c[0])
        self.assertEqual((h.answers, h.allergy, h.drugs), ({'ts_seo_loi': 'co', 'ts_mang_thai': 'co'}, 'Phấn hoa', 'Vitamin C'))
        self.assertEqual(form.customer_id, h.customer_id)


for name in [n for n in dir(tests.LichHenTests) if n.startswith('test_')]:      # chỉ mượn phần dựng dữ liệu, không chạy lại bài cũ
    setattr(BuoiKhamTests, name, None)
