"""Khiếu nại: ghi, giao, ý kiến bác sĩ, đền bù, đóng phiếu, nhắc, thống kê, mốc hỏi thăm."""
from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.chat.models import Notification
from apps.contracts.models import Contract, Refund, SessionAdjustment

from . import complaints as K
from .models import CareRule, Complaint, ComplaintOffer, Customer
from .test_calling import CallBase, at

API = '/api/complaints/'


class ComplaintTests(CallBase):
    def setUp(self):
        super().setUp()
        for r in ('BS', 'LE_TAN', 'QUAN_LY', 'KTV'):
            self.u[r].username = r
        self.k = Customer.objects.create(full_name='Trang', phone='0711111111', source='zalo', cskh=self.u['CSKH'], sale=self.u['SALE'], is_customer=True)
        self.visit = self.appt(customer=self.k, status='done', bs_dieu_tri=self.u['BS'], service=self.service, scheduled_at=at(9, days=-1))

    def do(self, who, method, path='', body=None, code=200):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.call(who, method, API + path, body)
        self.assertEqual(r.status_code, code, getattr(r, 'data', r))
        return r.data

    def new(self, who='CSKH', code=201, **kw):
        return self.do(who, 'post', '', {'customer': self.k.pk, 'appointment': self.visit.pk, 'types': ['gia'], 'level': 'vua', 'channel': 'quay', 'content': 'Giá khác lúc tư vấn', **kw}, code)

    def told(self, who, text):
        return Notification.objects.filter(recipient=self.u[who], title__contains=text).count()

    def care(self):
        return Customer.objects.get(pk=self.k.pk).care_status

    def test_full_path(self):
        x = self.new(types=['tac_dung_phu'], level='nang', content='Đỏ rát')
        self.assertEqual((x['code'], x['status'], x['doctor']['id'], x['due_at'] - x['received_at'], self.care()), ('KN-0001', 'moi', self.u['BS'].pk, timedelta(days=1), 'khieu_nai'))
        for who in ('LEAD_CSKH', 'QUAN_LY', 'CHU_DN'):
            self.assertEqual(self.told(who, 'nghiêm trọng'), 1, who)
        self.assertEqual(self.told('BS', 'Cho ý kiến'), 1)
        p = f"{x['id']}/"
        self.do('CSKH', 'post', p + 'contacted/', {}, 403)                       # chưa được giao
        self.do('CSKH', 'post', p + 'assign/', {'user': self.u['CSKH'].pk}, 403)
        self.do('LEAD_CSKH', 'post', p + 'assign/', {'user': self.u['SALE'].pk}, 400)
        self.assertEqual(self.do('LEAD_CSKH', 'post', p + 'assign/', {'user': self.u['CSKH'].pk})['status'], 'dang')
        self.assertEqual(self.told('CSKH', 'Bạn được giao'), 1)
        self.assertEqual(len(self.do('CSKH', 'post', p + 'contacted/', {})['missing']), 3)
        self.do('CSKH', 'patch', p, {'result': 'Khám lại miễn phí', 'cause': 'dan_do', 'remind': True, 'remind_text': 'Hỏi da còn đỏ không'})
        self.assertIn('bác sĩ', self.do('CSKH', 'post', p + 'close/', {}, 400)['detail'])
        self.do('CSKH', 'post', p + 'opinion/', {'verdict': 'theo_doi', 'opinion': 'x'}, 403)
        self.assertEqual(self.do('BS', 'get', 'waiting/')['count'], 1)
        self.do('BS', 'post', p + 'opinion/', {'verdict': 'theo_doi'}, 400)
        self.do('BS', 'post', p + 'opinion/', {'verdict': 'theo_doi', 'opinion': 'Bôi phục hồi'})
        self.assertEqual(self.told('CSKH', 'đã có ý kiến'), 1)
        y = self.do('CSKH', 'post', p + 'close/', {})
        self.assertEqual((y['status'], y['follow_on'], self.care()), ('xong', timezone.localdate() + timedelta(days=3), 'dang_theo'))
        self.do('CSKH', 'patch', p, {'result': 'sửa'}, 400)
        # ba hôm sau vào danh sách gọi lại, nói chuyện xong thì thôi
        self.assertNotIn('hoi', self.groups('CSKH', 'cskh'))
        self.clock.return_value = at(14, days=3)
        self.assertEqual(self.groups('CSKH', 'cskh')['hoi'], ['Trang'])
        self.assertEqual(self.call('CSKH', 'get', f'/api/calls/khach/{self.k.pk}/?dept=cskh').data['complaint']['open'], False)
        self.log('CSKH', self.k, 'on', dept='cskh', next='xong')
        self.assertIsNotNone(Complaint.objects.get().followed_at)
        self.assertNotIn('hoi', self.groups('CSKH', 'cskh'))
        # lưu ý khi quay lại
        d = self.call('LE_TAN', 'get', f'/api/appointments/customer/{self.k.pk}/').data
        self.assertEqual([r['text'] for r in d['reminds']], ['Hỏi da còn đỏ không'])
        self.do('LE_TAN', 'post', p + 'reminded/', {})
        self.assertEqual(self.call('LE_TAN', 'get', f'/api/appointments/customer/{self.k.pk}/').data['reminds'], [])
        self.assertEqual(self.do('LEAD_CSKH', 'post', p + 'reopen/', {})['status'], 'dang')
        self.assertEqual(self.care(), 'khieu_nai')

    def test_scope_and_hidden(self):
        x = self.new('LE_TAN')
        self.assertEqual((x['can']['handle'], x['can']['edit'], x['offers'], x['phone']), (False, True, None, ''))
        self.assertEqual(self.do('SALE', 'get')['results'], [])
        self.do('SALE', 'get', f"{x['id']}/", code=403)
        self.assertEqual(self.do('BS', 'get')['results'], [])
        self.do('TELE', 'get', code=403)
        self.assertEqual(self.do('CSKH', 'get')['counts']['moi'], 1)
        self.assertEqual(self.do('CSKH', 'get', '?status=late')['results'], [])
        self.do('CSKH', 'get', 'stats/', code=403)
        self.do('KTV', 'get', 'stats/', code=403)
        self.assertEqual(self.do('LEAD_CSKH', 'get', 'stats/')['now']['count'], 1)
        self.do('LEAD_CSKH', 'delete', f"{x['id']}/", {'reason': 'nhầm'}, 403)
        self.do('QUAN_LY', 'delete', f"{x['id']}/", {}, 400)
        self.do('QUAN_LY', 'delete', f"{x['id']}/", {'reason': 'nhầm'}, 204)
        self.assertEqual((self.do('CSKH', 'get')['results'], self.care()), ([], 'dang_theo'))

    def test_form_checks_and_edit(self):
        self.new(content='', code=400)
        self.new(types=[], code=400)
        self.new(types=['la'], code=400)
        self.new(appointment=self.appt(status='done').pk, code=400)
        self.new(customer=None, code=400)
        self.new('TELE', code=403)
        x = self.new(level='nhe')
        self.assertEqual(x['due_at'] - x['received_at'], timedelta(days=7))
        y = self.do('CSKH', 'put', f"{x['id']}/", {'customer': self.k.pk, 'types': ['ky_thuat'], 'level': 'nang', 'content': 'Đau'})
        self.assertEqual((y['due_at'] - y['received_at'], y['need_doctor'], y['doctor']['id'], self.told('QUAN_LY', 'nghiêm trọng')), (timedelta(days=1), True, self.u['BS'].pk, 1))
        g = self.do('LE_TAN', 'post', '', {'kind': 'gop_y', 'contact': 'Anh Khôi', 'content': 'Mở thêm ca tối'}, 201)
        self.assertEqual((g['kind'], g['due_at'], g['missing']), ('gop_y', None, []))
        self.assertEqual(self.do('CSKH', 'get')['counts']['gop_y'], 1)
        self.do('LEAD_CSKH', 'post', f"{g['id']}/close/", {})

    def test_care_status_follows_complaint(self):
        url = f'/api/customers/{self.k.pk}/'
        self.assertEqual(self.call('LEAD_CSKH', 'patch', url, {'care_status': 'khieu_nai'}).status_code, 400)
        Customer.objects.filter(pk=self.k.pk).update(care_status='tam_dung')
        a, b = self.new(), self.new()
        self.assertEqual(b['nth'], 2)
        self.assertEqual(self.call('LEAD_CSKH', 'patch', url, {'care_status': 'dang_theo'}).status_code, 400)
        for x in (a, b):
            self.assertEqual(self.care(), 'khieu_nai')
            Complaint.objects.filter(pk=x['id']).update(contacted_at=timezone.now(), result='x', cause='khac', assignee=self.u['CSKH'])
            self.do('CSKH', 'post', f"{x['id']}/close/", {})
        self.assertEqual(self.care(), 'tam_dung')

    def test_from_call(self):
        r = self.log('CSKH', self.k, 'van_de', dept='cskh', issue='khieu_nai', notes='Thâm lại')
        x = self.do('CSKH', 'get', f"{r['complaint']}/")
        self.assertEqual((x['content'], x['visit']['id'], x['channel'], x['can']['edit'], self.told('LEAD_CSKH', 'mới')), ('Thâm lại', self.visit.pk, 'goi', True, 0))
        K.run_due(timezone.now() + timedelta(minutes=11))
        r2 = self.log('CSKH', self.k, 'van_de', dept='cskh', issue='khieu_nai', notes='Vẫn thâm')
        self.assertEqual((r2['complaint'], Complaint.objects.count()), (r['complaint'], 1))
        with self.captureOnCommitCallbacks(execute=True):
            K.run_due(timezone.now() + timedelta(minutes=11))
        self.do('CSKH', 'put', f"{x['id']}/", {'customer': self.k.pk, 'appointment': self.visit.pk, 'types': ['ket_qua'], 'level': 'vua', 'content': 'Thâm lại'})
        self.assertEqual(self.told('BS', 'Cho ý kiến'), 1)

    def test_offers(self):
        from apps.contracts.models import TreatmentCourse
        order = self.make_contract(self.k, 'SALE')
        g = TreatmentCourse.objects.create(customer=self.k, contract=order, service=self.service, so_buoi=5)
        other = TreatmentCourse.objects.create(customer=self.customer, contract=self.make_contract(self.customer, 'SALE'), service=self.service, so_buoi=5)
        x = self.do('LEAD_CSKH', 'post', f"{self.new()['id']}/assign/", {'user': self.u['CSKH'].pk})
        p = f"{x['id']}/"
        self.do('CSKH', 'post', p + 'offer/', {'kind': 'buoi', 'course': other.pk, 'count': 1}, 404)
        y = self.do('CSKH', 'post', p + 'offer/', {'kind': 'buoi', 'course': g.pk, 'count': 1, 'note': 'xin lỗi'})
        self.assertIn('đền bù chưa duyệt', y['missing'])
        a = SessionAdjustment.objects.get()
        self.assertEqual(self.call('QUAN_LY', 'post', f'/api/session-adjustments/{a.pk}/approve/', {}).status_code, 200)
        g.refresh_from_db()
        self.assertEqual((g.buoi_con_lai, 'đền bù chưa duyệt' in self.do('CSKH', 'get', p)['missing']), (6, False))
        # giảm giá: Quản lý duyệt, dùng cho một đơn
        self.do('CSKH', 'post', p + 'offer/', {'kind': 'giam', 'amount': 200}, 400)
        self.do('CSKH', 'post', p + 'offer/', {'kind': 'giam', 'amount': 200000, 'note': 'đơn tới'})
        o = ComplaintOffer.objects.get(kind='giam')
        todo = [r for r in self.call('QUAN_LY', 'get', '/api/don/todo/').data['approve'] if r['type'] == 'complaint']
        self.assertEqual((todo[0]['id'], todo[0]['acts'], todo[0]['turn']), (o.pk, ['approve', 'reject'], True))
        self.assertEqual(self.do('SALE', 'get', f'discounts/?customer={self.k.pk}')['results'], [])
        self.do('CSKH', 'post', f'offers/{o.pk}/approve/', {}, 403)
        self.do('QUAN_LY', 'post', f'offers/{o.pk}/reject/', {}, 400)
        self.do('QUAN_LY', 'post', f'offers/{o.pk}/approve/', {})
        self.assertEqual(self.told('CSKH', 'đã được duyệt'), 1)
        self.assertEqual(self.do('SALE', 'get', f'discounts/?customer={self.k.pk}')['results'][0]['amount'], 200000)
        body = {'customer': self.k.pk, 'items': [{'service_id': self.service.pk, 'name': 'DV', 'sessions': 1, 'price': 1000000, 'discount': 200000}], 'total_amount': 1000000, 'discount_amount': 0, 'final_amount': 800000,
                'payment_method': 'cash', 'cash_amount': 800000, 'complaint_offer': o.pk}
        self.assertEqual(self.call('SALE', 'post', '/api/contracts/', body).status_code, 400)
        r = self.call('SALE', 'post', '/api/contracts/', {**body, 'discount_amount': 200000})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.do('SALE', 'get', f'discounts/?customer={self.k.pk}')['results'], [])
        self.assertEqual(self.call('SALE', 'post', '/api/contracts/', {**body, 'discount_amount': 200000}).status_code, 400)
        Contract.objects.filter(pk=r.data['id']).update(is_deleted=True)                    # đơn bị xoá thì mức giảm dùng lại được
        self.assertEqual(len(self.do('SALE', 'get', f'discounts/?customer={self.k.pk}')['results']), 1)
        # hoàn tiền: gắn phiếu hoàn do chính mình vừa lập
        f = Refund.objects.create(code='HT-9', contract=order, customer=self.k, amount=50000, value=50000, user=self.u['LEAD_CSKH'], method='cash', reason='x')
        self.do('CSKH', 'post', p + 'offer/', {'kind': 'hoan', 'refund': f.pk}, 400)
        self.assertEqual(self.do('LEAD_CSKH', 'post', p + 'offer/', {'kind': 'hoan', 'refund': f.pk})['offers'][-1]['state'], 'pending')

    def test_reminders_told_once(self):
        x = self.do('LEAD_CSKH', 'post', f"{self.new()['id']}/assign/", {'user': self.u['CSKH'].pk})
        for days, want in ((1, (1, 0)), (4, (1, 1)), (5, (1, 1))):
            with self.captureOnCommitCallbacks(execute=True):
                K.run_due(timezone.now() + timedelta(days=days, minutes=1)) if days < 4 else None
                if days >= 4:
                    self.clock.return_value = at(15, days=days)
                    K.run_due(timezone.now())
            self.assertEqual((self.told('CSKH', 'chưa liên hệ'), self.told('CSKH', 'quá hạn')), want, days)
        self.assertEqual((self.told('QUAN_LY', 'quá hạn'), self.told('LEAD_CSKH', 'chưa liên hệ')), (1, 1))
        self.assertTrue(self.do('CSKH', 'get')['results'][0]['late'])
        self.assertEqual(x['code'], 'KN-0001')

    def test_switches_off(self):
        self.setting(complaint__need_doctor=False, complaint__need_cause=False, complaint__follow_days=0)
        x = self.new(types=['tac_dung_phu'])
        Complaint.objects.update(contacted_at=timezone.now(), result='x', assignee=self.u['CSKH'])
        self.assertIsNone(self.do('CSKH', 'post', f"{x['id']}/close/", {})['follow_on'])

    def test_stats(self):
        for n in range(3):
            x = self.new()
            Complaint.objects.filter(pk=x['id']).update(cause='tu_van', contacted_at=timezone.now())
        d = self.do('QUAN_LY', 'get', 'stats/')
        self.assertEqual((d['now']['count'], d['now']['contact'], d['causes'][0]['n'], d['people'][0]['n'], d['repeats'][0]['n']), (3, 100, 3, 3, 3))
        self.assertEqual(self.do('QUAN_LY', 'get', 'stats/?month=2020-01')['now']['per100'], None)
        self.do('QUAN_LY', 'get', 'stats/?month=xx', code=400)

    def test_photo_merge_old(self):
        x, b = self.new(), BytesIO()
        Image.new('RGB', (60, 60), 'red').save(b, 'PNG')
        from .photos import add_photo
        i = add_photo(SimpleUploadedFile('a.png', b.getvalue()), self.u['CSKH'], customer=self.k)
        i.complaint_id = x['id']
        i.save()
        self.assertEqual(len(self.do('CSKH', 'get', f"{x['id']}/")['photos']), 1)
        t = Customer.objects.create(full_name='Đích', phone='0799999999', source='zalo', is_customer=True)
        self.assertEqual(self.call('QUAN_LY', 'post', f'/api/customers/{t.pk}/merge/', {'source_id': self.k.pk}).status_code, 200)
        t.refresh_from_db()
        self.assertEqual((t.complaints.count(), t.care_status), (1, 'khieu_nai'))
        old = Customer.objects.create(full_name='Cũ', phone='0788888888', source='zalo', is_customer=True, care_status='khieu_nai')
        K.take_old()
        K.take_old()
        self.assertEqual(old.complaints.count(), 1)


class TouchTests(CallBase):
    def setUp(self):
        super().setUp()
        from .test_calling import CareTests
        self.bought = CareTests.bought.__get__(self)
        CareRule.objects.create(service=self.service, care_days=1, rebook_days=20, risk_days=40, touches=[
            {'days': 1, 'name': 'Hôm sau', 'way': 'goi', 'text': ''}, {'days': 3, 'name': '3 ngày', 'way': 'tin', 'text': 'Chào {ten}'}, {'days': 7, 'name': '1 tuần', 'way': 'goi', 'text': ''}])

    def test_many_touches(self):
        c = self.bought(1)
        row = self.call('CSKH', 'get', '/api/calls/viec/?dept=cskh').data['groups'][0]['items'][0]
        self.assertEqual(row['why'], 'Hỏi thăm, mốc Hôm sau')
        self.log('CSKH', c, 'on', dept='cskh', next='xong')
        start = at(14)
        for day, want in ((1, False), (2, True), (3, True), (5, False), (6, True)):          # buổi làm là hôm qua
            self.clock.return_value = start + timedelta(days=day)
            self.assertEqual('tham' in self.groups('CSKH', 'cskh'), want, day)
        d = self.call('CSKH', 'get', f'/api/calls/khach/{c.pk}/?dept=cskh').data
        self.assertEqual([t['state'] for t in d['timeline']['touches']], ['ok', 'qua', 'nay'])
        self.assertIn('hỏi thăm sau buổi', d['message'])
        self.clock.return_value = start + timedelta(days=2)
        self.assertEqual(self.call('CSKH', 'get', f'/api/calls/khach/{c.pk}/?dept=cskh').data['message'], 'Chào K1')

    def test_settings_api(self):
        url = '/api/cauhinh/care-rules/'
        t = [{'days': 5, 'name': 'Năm ngày', 'way': 'goi'}, {'days': 2, 'name': 'Hai ngày', 'way': 'lich', 'text': 'x'}]
        r = self.call('CHU_DN', 'put', url, {'service': None, 'touches': t, 'rebook_days': 10, 'risk_days': 20})
        self.assertEqual((r.status_code, r.data[0]['care_days'], [x['days'] for x in r.data[0]['touches']]), (200, 2, [2, 5]), r.data)
        for bad in ([], [{'days': 0, 'name': 'a'}], [{'days': 2, 'name': ''}], [t[0], t[0]], [{'days': 2, 'name': 'a', 'way': 'x'}]):
            self.assertEqual(self.call('CHU_DN', 'put', url, {'service': None, 'touches': bad, 'rebook_days': 10, 'risk_days': 20}).status_code, 400)
