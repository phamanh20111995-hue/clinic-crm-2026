"""Ảnh khách: xử lý file, góc cần chụp, thùng rác, đồng ý, mã chụp điện thoại, xin dùng cho Marketing."""
import base64
import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import User, UserClinicAccess
from apps.appointments.models import Appointment
from apps.appointments import tests
from apps.cauhinh.models import Setting
from apps.cauhinh.services import clear_cache
from apps.marketing.models import Asset

from .models import CustomerImage, PhotoLink, PhotoRequest

SIGN = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG' + b'0' * 40).decode()


def shot(color='red', name='IMG_1.jpg', gps=False, at=None, size=(1200, 900), orient=None):
    im, out, ex = Image.new('RGB', size, color), io.BytesIO(), Image.Exif()
    if gps:
        ex.get_ifd(0x8825)[1] = 'N'
        ex.get_ifd(0x8825)[2] = (21.0, 2.0, 3.0)
    if at:
        ex.get_ifd(0x8769)[0x9003] = at
    if orient:
        ex[0x0112] = orient
    im.save(out, 'JPEG', exif=ex)
    return SimpleUploadedFile(name, out.getvalue(), 'image/jpeg')


class AnhKhachTests(tests.LichHenTests):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()
        o = override_settings(MEDIA_ROOT=self.dir)
        o.enable()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(o.disable)
        self.u['lm'] = User.objects.create_user(username='lm', email='lm@t.vn', password='x', role='LEAD_MKT', home_clinic=self.hn, first_name='LM')
        UserClinicAccess.objects.create(user=self.u['lm'], clinic=self.hn)
        self.a = self.go()

    def go(self, c=0, status='in_progress', at=None, kind='dieu_tri'):
        a = Appointment.objects.create(customer=self.c[c], clinic=self.hn, scheduled_at=at or timezone.now(), visit_type=kind, status=status, service=self.seo, ktv=self.u['ktv'])
        a.services.set([self.seo])
        return a

    def api(self, who, method, url='', data=None, fmt='json'):
        c = APIClient()
        if who:
            c.force_authenticate(self.u[who])
        return getattr(c, method)(f'/api/photos/{url}', data, format=fmt) if method != 'get' else c.get(f'/api/photos/{url}', data or {})

    def up(self, who='lt', file=None, **kw):
        return self.api(who, 'post', '', {'file': file or shot(), **kw}, 'multipart')

    def opt(self, key, value):
        Setting.objects.update_or_create(key=key, clinic=None, defaults={'value': value})
        clear_cache()

    def sign(self, who='lt', c=0, **kw):
        return self.api(who, 'post', f'consent/{self.c[c].pk}/', {'level': 'quang_cao', 'face': 'ro', 'signature': SIGN, 'signer_name': 'Khách 0', **kw})

    def pair(self, c=0, angle='chinh_dien'):
        a = self.up(file=shot('red', at='2026:01:01 09:00:00'), customer=self.c[c].pk, appointment=self.a.pk, image_type='truoc', angle=angle).data
        b = self.up(file=shot('green', at='2026:02:01 09:00:00'), customer=self.c[c].pk, appointment=self.a.pk, image_type='sau', angle=angle).data
        return a, b

    def test_file(self):
        r = self.up(file=shot(gps=True, at='2026:05:06 07:08:09', size=(4000, 3000), orient=6), customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc', angle='chinh_dien')
        self.assertEqual(r.status_code, 201, r.data)
        img = CustomerImage.objects.get()
        self.assertEqual((img.original.read(), img.size > 0, len(img.md5)), (shot(gps=True, at='2026:05:06 07:08:09', size=(4000, 3000), orient=6).read(), True, 32))       # bản gốc nguyên từng byte
        im = Image.open(img.image.path)
        self.assertEqual((im.size, dict(im.getexif()), timezone.localtime(img.taken_at).strftime('%d/%m/%Y %H:%M')), ((1800, 2400), {}, '06/05/2026 07:08'))
        self.assertEqual((max(Image.open(img.thumb.path).size), img.file_name, img.clinic, 'IMG' in img.image.name), (480, 'IMG_1.jpg', self.hn, False))
        self.assertEqual(self.up(file=shot(gps=True, at='2026:05:06 07:08:09', size=(4000, 3000), orient=6), customer=self.c[0].pk).data['id'], img.pk)      # trùng file
        for bad in (SimpleUploadedFile('a.jpg', b'<script>'), SimpleUploadedFile('a.mp4', b'x' * 50), SimpleUploadedFile('a.exe', b'MZ' * 30)):
            self.assertEqual(self.up(file=bad, customer=self.c[0].pk).status_code, 400)
        v = self.up(file=SimpleUploadedFile('a.mp4', b'\0\0\0\x18ftypmp42' + b'0' * 50), customer=self.c[0].pk, image_type='trong')
        self.assertEqual((v.status_code, v.data['media']), (201, 'video'))
        self.assertEqual(self.up(customer=self.c[0].pk, angle='la').status_code, 400)
        self.assertEqual(self.up('truc', customer=self.c[0].pk).status_code, 403)
        self.assertEqual(self.up('ktv2', customer=self.c[1].pk).status_code, 404)
        self.assertEqual(self.up(customer=self.c[1].pk, appointment=self.a.pk).status_code, 404)       # buổi của khách khác

    def test_need(self):
        x = self.api('lt', 'get', f'need/{self.a.pk}/').data
        self.assertEqual((x['missing'], [n['phase'] for n in x['need']], len(x['need'][0]['angles'])), (6, ['truoc', 'sau'], 3))
        self.up(customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc', angle='chinh_dien')
        self.assertEqual(self.api('lt', 'get', f'need/{self.a.pk}/').data['missing'], 5)
        t = self.api('ktv', 'get', 'today/').data
        self.assertEqual([(i['id'], i['missing'], i['consent']) for i in t['results']], [(self.a.pk, 5, '')])
        self.assertEqual(self.api('ktv2', 'get', 'today/').data['results'], [])
        self.assertEqual(self.api('lt', 'post', 'sets/', {'ids': [self.seo.pk], 'set': 'vung'}).status_code, 403)
        self.u['chu'] = User.objects.create_user(username='chu', email='chu@t.vn', password='x', role='CHU_DN')
        self.assertEqual(self.api('chu', 'post', 'sets/', {'ids': [self.seo.pk], 'set': 'la'}).status_code, 400)
        self.assertEqual(self.api('chu', 'post', 'sets/', {'ids': [self.seo.pk], 'set': 'vung'}).status_code, 200)
        self.assertEqual(self.api('lt', 'get', f'need/{self.a.pk}/').data['missing'], 2)
        self.api('chu', 'post', 'sets/', {'ids': [self.seo.pk], 'set': '-'})
        self.assertEqual(self.api('lt', 'get', f'need/{self.a.pk}/').data['need'], [])
        self.assertEqual([n['phase'] for n in self.api('lt', 'get', f'need/{self.go(1, kind="tai_kham").pk}/').data['need']], [])

    def test_edit_trash(self):
        a, b = self.pair()
        r = self.api('ktv', 'patch', f'{a["id"]}/', {'zone': 'Má trái', 'marks': [{'k': 'khoanh', 'x': 10, 'y': 10, 'w': 20, 'h': 20}, {'k': 'chuan', 'x': 1, 'y': 1, 'x2': 20, 'y2': 1, 'mm': 10}]})
        self.assertEqual((r.status_code, r.data['zone'], len(r.data['marks'])), (200, 'Má trái', 2))
        for m in ([{'k': 'la'}], [{'k': 'ghim', 'x': 900, 'y': 1}], [{'k': 'chuan', 'x': 1, 'y': 1, 'x2': 2, 'y2': 2, 'mm': 0}], 'x'):
            self.assertEqual(self.api('ktv', 'patch', f'{a["id"]}/', {'marks': m}).status_code, 400)
        cut = lambda who, **d: self.api(who, 'post', 'bulk/', {'ids': [a['id']], **d})
        self.assertEqual(cut('ktv', action='delete', reason='mờ').status_code, 403)
        self.assertEqual(cut('ql', action='delete').status_code, 400)
        self.assertEqual(cut('ql', action='delete', reason='mờ').status_code, 200)
        x = self.api('ql', 'get', '', {'customer': self.c[0].pk}).data
        self.assertEqual(([i['id'] for i in x['results']], x['trash'], self.c[0].images.count()), ([b['id']], 1, 1))
        self.assertEqual(self.api('lt', 'get', '', {'customer': self.c[0].pk, 'trash': 1}).status_code, 403)
        self.assertEqual(self.api('ql', 'get', '', {'customer': self.c[0].pk, 'trash': 1}).data[0]['delete_reason'], 'mờ')
        self.assertEqual(cut('ql', action='restore').status_code, 200)
        cut('ql', action='delete', reason='mờ')
        CustomerImage.all_objects.filter(pk=a['id']).update(deleted_at=timezone.now() - timedelta(days=31))
        path = CustomerImage.all_objects.get(pk=a['id']).image
        self.api('ql', 'get', '', {'customer': self.c[0].pk, 'trash': 1})
        self.assertFalse(CustomerImage.all_objects.filter(pk=a['id']).exists() or path.storage.exists(path.name))
        d = self.api('lt', 'get', f'{b["id"]}/download/')
        self.assertEqual((d.status_code, d['Content-Type'], self.api('truc', 'get', f'{b["id"]}/download/').status_code), (200, 'image/jpeg', 404))        # chưa mua liệu trình thì kho chung không thấy
        d.close()

    def test_waiting(self):
        i = self.up().data['id']
        w = self.api('ktv', 'get', 'waiting/').data
        self.assertEqual(([x['id'] for x in w['results']], [v['customer'] for v in w['visits']]), ([i], [self.c[0].pk]))
        self.assertEqual((self.api('lt2', 'get', 'waiting/').data['results'], self.api('lt2', 'patch', f'{i}/', {'zone': 'x'}).status_code), ([], 404))
        go = lambda **d: self.api('lt', 'post', 'bulk/', {'ids': [i], **d})
        self.assertEqual(go(action='assign', customer=self.c[1].pk, appointment=self.a.pk).status_code, 404)
        self.assertEqual(go(action='assign', customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc').status_code, 200)
        self.assertEqual(go(action='assign', customer=self.c[0].pk).status_code, 400)
        self.assertEqual(go(action='move', customer=self.c[1].pk).status_code, 400)
        self.assertEqual(go(action='move', customer=self.c[1].pk, reason='nhầm').status_code, 200)
        img = CustomerImage.objects.get(pk=i)
        self.assertEqual((img.customer, img.appointment), (self.c[1], None))

    def test_link(self):
        self.up(file=shot('blue', at='2026:01:01 09:00:00'), customer=self.c[0].pk, image_type='truoc', angle='chinh_dien')
        self.assertEqual(self.api('truc', 'post', 'link/', {'appointment': self.a.pk}).status_code, 403)
        t = self.api('ktv', 'post', 'link/', {'appointment': self.a.pk}).data['token']
        x = self.api(None, 'get', f'link/{t}/').data
        self.assertEqual((x['customer_name'], list(x['ghosts']), x['consent'], 'phone' in x), ('Khách 0', ['chinh_dien'], False, False))
        r = self.api(None, 'post', f'link/{t}/', {'file': shot('pink'), 'image_type': 'truoc', 'angle': 'trai_45'}, 'multipart')
        self.assertEqual(r.status_code, 201, r.data)
        img = CustomerImage.objects.get(pk=r.data['id'])
        self.assertEqual((img.source, img.uploaded_by, img.appointment), ('chup', self.u['ktv'], self.a))
        PhotoLink.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        send = lambda c: self.api(None, 'post', f'link/{t}/', {'file': shot(c), 'image_type': 'sau', 'angle': 'trai_45'}, 'multipart').status_code
        self.assertEqual(send('navy'), 201)
        PhotoLink.objects.update(expires_at=timezone.now() - timedelta(minutes=11))
        self.assertEqual(send('gold'), 410)
        self.assertEqual((self.api(None, 'get', f'link/{t}/').status_code, self.api(None, 'get', 'link/abc/').status_code), (410, 404))

    def test_consent_marketing(self):
        self.opt('photo.need_approve', True)
        a, b = self.pair()
        lib = lambda who='truc': self.api(who, 'get', 'library/').data['results']
        self.assertEqual((lib(), self.api('lt', 'get', 'library/').status_code), ([], 403))
        self.assertEqual((self.sign(signature='').status_code, self.sign(level='la').status_code, self.sign('truc').status_code), (400, 400, 404))
        self.assertEqual(self.sign(level='noi_bo').status_code, 201)
        self.assertEqual(lib(), [])
        self.assertEqual(self.sign(face='che').status_code, 201)
        ask = lambda: self.api('truc', 'post', 'library/', {'before': a['id'], 'after': b['id'], 'note': 'bài sẹo'})
        self.assertEqual(([(x['unmasked'], x['image']) for x in lib()], ask().status_code), ([(True, '')], 400))
        self.assertEqual(len(self.api('ktv', 'get', 'waiting/').data['mask']), 2)
        for i in (a, b):
            self.api('ktv', 'patch', f'{i["id"]}/', {'marks': [{'k': 'che', 'x': 10, 'y': 30, 'w': 80, 'h': 10}]})
        x = lib()[0]
        self.assertNotIn('Khách 0', str(x))
        self.assertNotIn('0900000000', str(x))
        self.assertEqual((x['code'], x['days'], x['service'], bool(x['image'])), (f'KH-{self.c[0].pk:06d}', 31, 'Trị sẹo', True))
        self.assertEqual((ask().status_code, ask().status_code, Asset.objects.count()), (201, 400, 0))
        r = PhotoRequest.objects.get()
        self.assertEqual((self.api('truc', 'post', f'library/{r.pk}/approve/').status_code, self.api('lm', 'post', f'library/{r.pk}/approve/').status_code), (403, 200))
        asset = Asset.objects.get()
        self.assertEqual((asset.consent_open, asset.consent_until, asset.is_active, asset.has_customer, 'Khách 0' in asset.name), (True, None, True, True, False))
        with asset.versions.first().file.open('rb') as f:
            im = Image.open(f).convert('RGB')
        self.assertEqual(im.height, 900)                                          # đúng cỡ ảnh gốc, không thu nhỏ
        self.assertLess(sum(im.getpixel((600, int(im.height * .35)))), 150)         # chỗ che đã in đen vào bản sao
        self.assertEqual(self.api('ql', 'post', 'bulk/', {'ids': [a['id']], 'action': 'delete', 'reason': 'x'}).status_code, 400)
        self.assertEqual(self.api('lt', 'post', f'consent/{self.c[0].pk}/revoke/', {'reason': 'đổi ý'}).status_code, 200)
        asset.refresh_from_db()
        r.refresh_from_db()
        self.assertEqual((asset.is_active, r.status, lib()), (False, 'go', []))
        c = APIClient()
        c.force_authenticate(self.u['lm'])
        self.assertEqual(c.post(f'/api/marketing/assets/{asset.pk}/on/').status_code, 400)
        self.assertEqual(self.api('lt', 'post', f'consent/{self.c[0].pk}/revoke/').status_code, 400)

    def test_until(self):
        self.pair()
        self.sign(until=str(timezone.localdate() + timedelta(days=1)))
        self.assertEqual(len(self.api('truc', 'get', 'library/').data['results']), 1)
        self.assertEqual(self.sign(until=str(timezone.localdate())).status_code, 400)
        self.c[0].photo_consents.update(until=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.api('truc', 'get', 'library/').data['results'], [])

    def test_no_approve(self):
        a, b = self.pair()
        self.sign()
        self.assertEqual(self.api('truc', 'post', 'library/', {'before': a['id'], 'after': b['id']}).data['status'], 'duyet')


for _n in [n for n in dir(tests.LichHenTests) if n.startswith('test_')]:       # chỉ mượn dữ liệu mẫu, không chạy lại bài của Lịch hẹn
    setattr(AnhKhachTests, _n, None)
