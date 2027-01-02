"""Kho ảnh từng khách và việc chép lên Google Drive. Google giả chạy trong bộ nhớ, nhận đúng các lời gọi của gdrive.py."""
import hashlib
import io
import json
import re
import urllib.error
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone
from PIL import Image

from apps.accounts.models import User
from apps.audit.models import ActivityLog
from apps.contracts.models import Contract, TreatmentCourse
from apps.integrations import gdrive, sync
from apps.integrations.models import Connection
from apps.marketing.models import Asset

from . import photo_drive as D
from .models import CustomerImage, PhotoFolder, PhotoLink
from .test_photos import SIGN, AnhKhachTests, shot

PEM = rsa.generate_private_key(65537, 2048).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
KEY = json.dumps({'type': 'service_account', 'client_email': 'rio@du-an.iam.gserviceaccount.com', 'private_key': PEM})
ROOT = 'bonho0000000001'


class Answer(io.BytesIO):
    def __init__(self, data=b'', status=200, headers=None):
        super().__init__(data if isinstance(data, bytes) else json.dumps(data).encode())
        self.status, self.headers = status, headers or {}


class Google:
    def __init__(self):
        self.files, self.data, self.log, self.n, self.calls, self.down, self.spoil = {ROOT: {'id': ROOT, 'name': 'Drive', 'mimeType': gdrive.FOLDER, 'parents': [], 'driveId': ROOT}}, {}, [], 0, [], '', False

    def add(self, name, parent, data=None, **kw):
        self.n += 1
        pk = f'f{self.n:012d}'
        self.files[pk] = {'id': pk, 'name': name, 'parents': [parent], 'trashed': False, 'driveId': ROOT, 'mimeType': gdrive.FOLDER if data is None else kw.pop('mime', 'image/jpeg'), 'appProperties': {}, **kw}
        if data is not None:
            self.data[pk] = data
            self.files[pk].update(size=str(len(data)), md5Checksum=hashlib.md5(data).hexdigest() if not self.spoil else 'sai')
        self.log.append(pk)
        return pk

    def fail(self, code, reason):
        raise urllib.error.HTTPError('x', code, 'x', {}, io.BytesIO(json.dumps({'error': {'errors': [{'reason': reason}]}}).encode()))

    def tree(self, pk=ROOT):
        """{tên thư mục: {...}} và tên file."""
        kids = [f for f in self.files.values() if pk in f['parents'] and not f['trashed']] if pk in self.files else []
        return {f['name']: self.tree(f['id']) if f['mimeType'] == gdrive.FOLDER else len(self.data[f['id']]) for f in kids}

    def __call__(self, req, timeout=0):
        u, m = urlsplit(req.full_url), req.get_method()
        q, path, body = {k: v[0] for k, v in parse_qs(u.query).items()}, u.path, req.data
        self.calls.append((m, path))
        if self.down == 'mang':
            raise urllib.error.URLError('x')
        if 'token' in path and 'oauth2' in u.netloc:
            return Answer({'access_token': 't', 'expires_in': 3600})
        assert req.get_header('Authorization') == 'Bearer t'
        if self.down:
            self.fail(403, self.down)
        if path.startswith('/upload/phien/'):
            want = json.loads(self.data.pop(path))
            data = body.read()
            assert len(data) == int(req.get_header('Content-length'))
            return Answer(self.files[self.add(want['name'], want['parents'][0], data, appProperties=want['appProperties'])])
        if path == '/upload/drive/v3/files':
            self.data[f'/upload/phien/{len(self.calls)}'] = body
            if json.loads(body)['parents'][0] not in self.files:
                self.fail(404, 'notFound')
            return Answer(b'', headers={'Location': f'https://www.googleapis.com/upload/phien/{len(self.calls)}'})
        path = path.replace('/drive/v3/', '')
        if path.startswith('drives/'):
            return Answer({'id': ROOT, 'name': 'Ảnh khách RIO'})
        if path == 'changes/startPageToken':
            return Answer({'startPageToken': str(len(self.log))})
        if path == 'changes':
            return Answer({'newStartPageToken': str(len(self.log)), 'changes': [{'fileId': i, 'removed': i not in self.files, 'changeType': 'file', 'file': self.files.get(i)} for i in self.log[int(q['pageToken']):]]})
        if path == 'files' and m == 'GET':
            name, parent, tag = re.search(r"name = '(.*?)' and", q['q']), re.search(r"and '(\w+)' in parents", q['q']), re.search(r"value = '(\d+)'", q['q'])
            return Answer({'files': [f for f in self.files.values() if not f.get('trashed') and (f.get('appProperties', {}).get('crm') == tag[1] if tag else f['name'] == name[1] and parent[1] in f['parents'])]})
        if path == 'files':
            d = json.loads(body)
            if d['parents'][0] not in self.files:
                self.fail(404, 'notFound')
            return Answer(self.files[self.add(d['name'], d['parents'][0])])
        f = self.files.get(path.split('/')[1])
        if not f:
            self.fail(404, 'notFound')
        if m == 'PATCH':
            f.update(json.loads(body))
            if 'addParents' in q:
                f['parents'] = [q['addParents']]
            self.log.append(f['id'])
        elif q.get('alt') == 'media':
            part = re.fullmatch(r'bytes=(\d+)-(\d*)', req.get_header('Range') or '')
            d = self.data[f['id']]
            return Answer(d[int(part[1]):int(part[2] or len(d)) + 1], 206, {'Content-Range': 'x'}) if part else Answer(d)
        return Answer({**f, 'capabilities': {'canAddChildren': f.get('can', True)}, **({'driveId': None} if f.get('rieng') else {})})


class KhoDriveTests(AnhKhachTests):
    def setUp(self):
        super().setUp()
        self.g = Google()
        gdrive._tokens.clear()
        p = patch.object(gdrive, 'urlopen', self.g)
        p.start()
        self.addCleanup(p.stop)
        self.u['chu'] = User.objects.create_user(username='chu', email='chu@t.vn', password='x', role='CHU_DN')

    def buy(self, c=0, status='approved'):
        o = Contract.objects.create(customer=self.c[c], clinic=self.hn, approval_status=status, contract_no=f'DH{c}', total_amount=1, final_amount=1, payment_method='cash')
        TreatmentCourse.objects.create(contract=o, customer=self.c[c], service=self.seo, so_buoi=6)
        return o

    def link(self, **kw):
        r = self.api('chu', 'post', 'drive/save/', {'key': KEY, 'link': f'https://drive.google.com/drive/folders/{ROOT}', 'tb': 2, **kw})
        self.assertEqual(r.status_code, 200, r.data)
        return r

    def go_(self):
        ok, text = D.run()
        self.assertTrue(ok, text)
        return text

    def home(self, c=0):
        return self.g.tree()['Ảnh khách RIO HN'][f'KH-{self.c[c].pk:06d} {self.c[c].full_name}']

    def test_connect(self):
        post = lambda a, **d: self.api('chu', 'post', f'drive/{a}/', d)
        self.assertEqual(self.api('ql', 'get', 'drive/').status_code, 403)
        for bad in ({'key': 'x'}, {'key': '{}'}, {'key': KEY, 'link': 'khong'}, {'key': KEY, 'link': 'https://drive.google.com/drive/folders/khongcothumuc'}, {'link': ROOT}):
            self.assertEqual(post('check', **bad).status_code, 400, bad)
        mine = self.g.add('Của Gmail', ROOT, rieng=True)
        self.assertIn('Gmail cá nhân', post('check', key=KEY, link=mine).data['detail'])
        look = self.g.add('Chỉ xem', ROOT, can=False)
        self.assertIn('mới chỉ được xem', post('check', key=KEY, link=look).data['detail'])
        self.assertEqual(post('check', key=KEY, link=ROOT).data, {'email': 'rio@du-an.iam.gserviceaccount.com', 'name': 'Ảnh khách RIO'})
        r = self.link()
        self.assertEqual((r.data['status'], r.data['name'], r.data['tb']), ('on', 'Ảnh khách RIO', 2))
        self.assertNotIn('PRIVATE', str(r.data) + Connection.objects.get().secret)
        self.assertEqual(self.api('chu', 'post', 'drive/save/', {'link': ROOT, 'tb': 3}).data['tb'], 3)        # không dán lại khoá
        sync.run_due()                                               # việc lấy số quảng cáo không đụng vào kết nối này
        self.assertEqual([post(a).data.get('status') for a in ('pause', 'resume')], ['paused', 'on'])
        self.assertEqual((post('off').data['on'], post('run').status_code), (False, 404))

    def test_copy(self):
        first = self.up(file=shot('blue', 'truoc mua.jpg'), customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc').data
        self.up(file=shot('pink'), customer=self.c[1].pk)
        self.link()
        self.go_()
        self.assertEqual((PhotoFolder.objects.count(), self.g.tree()), (0, {}))                 # chưa mua thì chưa có thư mục
        o = self.buy(status='pending_kt')
        self.go_()
        self.assertEqual(self.g.tree(), {})
        o.approval_status = 'approved'
        o.save()
        self.assertEqual(self.go_(), 'chép 1 file, tạo 1 thư mục')
        img = CustomerImage.objects.get(pk=first['id'])
        day = f'{timezone.localtime(self.a.scheduled_at):%Y-%m-%d} Buổi 1, Trị sẹo'
        self.assertEqual(self.home(), {day: {'Trước': {'truoc mua.jpg': img.size}}})
        self.assertEqual(self.g.data[img.drive_id], shot('blue').read())                       # đúng bản gốc
        n = len(self.g.calls)
        self.assertEqual((self.go_(), sum(m == 'POST' for m, _ in self.g.calls[n:])), ('', 0))
        v = self.up(file=SimpleUploadedFile('quay.mp4', b'\0\0\0\x18ftypmp42' + b'7' * 5000), customer=self.c[0].pk, appointment=self.a.pk, image_type='trong').data
        self.go_()
        self.assertEqual(self.home()[day]['Trong lúc làm'], {'quay.mp4': 5012})
        # đổi loại, đổi buổi, đổi tên khách, chuyển khách
        self.api('ktv', 'patch', f'{v["id"]}/', {'image_type': 'sau', 'appointment': None})
        self.c[0].full_name = 'Khách: mới/tên'
        self.c[0].save()
        self.go_()
        self.c[0].full_name = 'Khách mới tên'
        self.assertEqual(self.home()[D.NO_VISIT]['Sau'], {'quay.mp4': 5012})
        self.buy(1)
        self.api('lt', 'post', 'bulk/', {'ids': [v['id']], 'action': 'move', 'customer': self.c[1].pk, 'reason': 'nhầm'})
        self.go_()
        self.assertEqual((self.home(1)[D.NO_VISIT]['Sau'], self.home()[D.NO_VISIT]['Sau']), ({'quay.mp4': 5012}, {}))
        # thùng rác quá hạn: dọn cả hai nơi
        self.api('ql', 'post', 'bulk/', {'ids': [v['id']], 'action': 'delete', 'reason': 'x'})
        CustomerImage.all_objects.filter(pk=v['id']).update(deleted_at=timezone.now() - timedelta(days=31))
        self.api('ql', 'get', '', {'customer': self.c[1].pk, 'trash': 1})
        self.assertTrue(CustomerImage.all_objects.filter(pk=v['id']).exists())
        self.go_()
        self.assertEqual((CustomerImage.all_objects.filter(pk=v['id']).exists(), self.home(1)[D.NO_VISIT]['Sau']), (False, {}))

    def test_trouble(self):
        self.buy()
        i = self.up(customer=self.c[0].pk, appointment=self.a.pk, image_type='sau').data['id']
        self.link()
        self.g.down = 'mang'
        self.assertEqual(D.run()[0], False)
        self.assertEqual(Connection.objects.get().status, 'on')
        self.g.down, self.g.spoil = '', True                                                 # lên tới nơi mà không giống bản gốc
        self.go_()
        x = CustomerImage.objects.get(pk=i)
        self.assertEqual((x.drive_id, 'không giống' in x.drive_error), ('', True))
        self.g.spoil = False
        self.api('chu', 'post', 'drive/run/')
        self.go_()
        x.refresh_from_db()
        self.assertEqual((bool(x.drive_id), x.drive_error), (True, ''))
        CustomerImage.objects.update(drive_id='', drive_error='')                            # đứt ngay sau khi lên: không thành hai bản
        self.go_()
        self.assertEqual(sum(f['mimeType'] != gdrive.FOLDER and not f['trashed'] for f in self.g.files.values()), 1)
        f = PhotoFolder.objects.get()                                                         # ai đó xoá hẳn thư mục khách
        for k in [f.drive_id, *f.dirs.values(), *Connection.objects.get().config['clinics'].values()]:
            self.g.files.pop(k)
        j = self.up(file=shot('navy'), customer=self.c[0].pk, appointment=self.a.pk, image_type='sau').data['id']
        self.go_()
        self.assertTrue(CustomerImage.objects.get(pk=j).drive_id)
        self.assertEqual(len(self.home()), 1)
        self.g.down = 'accessNotConfigured'
        self.assertEqual((D.run()[0], Connection.objects.get().status), (False, 'lost'))

    def test_from_drive(self):
        self.buy()
        a = self.up(customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc').data['id']
        self.link()
        self.go_()
        f = PhotoFolder.objects.get()
        sau = self.g.add('Sau', f.dirs[str(self.a.pk)])
        raw = shot('gold').read()
        x = self.g.add('DSC_1.JPG', f.drive_id, raw)
        self.g.add('DSC_2.JPG', f.dirs[f'{self.a.pk}|truoc'], shot('gray').read())
        self.g.add('DSC_3.JPG', self.g.add('Máy ảnh', sau), shot('cyan').read())             # thư mục con tự tạo
        self.g.add('la.txt', f.drive_id, b'xxx', mime='text/plain')
        self.g.add('lac.jpg', ROOT, shot('lime').read())
        self.assertIn('nhận 3 file từ Drive', self.go_())
        got = {i.file_name: (i.appointment_id, i.image_type, i.source) for i in CustomerImage.objects.exclude(pk=a)}
        self.assertEqual(got, {'DSC_1.JPG': (None, 'khac', 'drive'), 'DSC_2.JPG': (self.a.pk, 'truoc', 'drive'), 'DSC_3.JPG': (self.a.pk, 'khac', 'drive')})
        self.assertEqual(CustomerImage.objects.get(drive_id=x).original.read(), raw)
        self.assertEqual(self.go_(), '')
        self.g.files[CustomerImage.objects.get(pk=a).drive_id]['trashed'] = True              # xoá nhầm trên Drive: chép lại
        self.g.log.append(CustomerImage.objects.get(pk=a).drive_id)
        self.go_()
        self.assertIn('chép 1 file', self.go_())

    def test_free(self):
        self.buy()
        a = self.up(customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc', file=shot('teal')).data
        v = self.up(file=SimpleUploadedFile('q.mp4', b'\0\0\0\x18ftypmp42' + bytes(range(200)) * 20), customer=self.c[0].pk, image_type='trong').data
        self.link()
        self.go_()
        CustomerImage.objects.update(drive_at=timezone.now() - timedelta(days=9))
        self.go_()
        self.assertFalse(CustomerImage.objects.filter(freed=True).exists())                  # mặc định giữ mãi
        self.opt('photo.drive_keep', 7)
        self.go_()
        x = CustomerImage.objects.get(pk=a['id'])
        self.assertEqual((x.freed, x.original.storage.exists(x.original.name), x.image.storage.exists(x.image.name)), (True, False, True))
        r = self.api('ktv', 'get', f'{a["id"]}/download/')
        self.assertEqual((b''.join(r.streaming_content), 'IMG_1.jpg' in r['Content-Disposition']), (shot('teal').read(), True))
        r = Client().get(v['url'].replace('http://testserver', ''), headers={'Range': 'bytes=12-21'})
        self.assertEqual((r.status_code, b''.join(r.streaming_content)), (206, bytes(range(10))))
        self.assertEqual(self.api('chu', 'post', 'drive/off/').status_code, 400)

    def test_range(self):
        v = self.up(file=SimpleUploadedFile('q.mp4', b'\0\0\0\x18ftypmp42' + bytes(range(200))), customer=self.c[0].pk, image_type='trong').data
        get = lambda part: Client().get(v['url'].replace('http://testserver', ''), headers={'Range': part})
        r = get('bytes=12-21')
        self.assertEqual((r.status_code, r['Content-Range'], b''.join(r.streaming_content)), (206, 'bytes 12-21/212', bytes(range(10))))
        self.assertEqual((b''.join(get('bytes=-5').streaming_content), get('bytes=900-').status_code), (bytes(range(195, 200)), 416))

    def test_store(self):
        a = self.up(customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc', angle='chinh_dien', notes='ghi riêng').data
        self.up(customer=self.c[1].pk)
        ls = lambda who, **q: self.api(who, 'get', 'store/', q)
        self.assertEqual((ls('ktv2').data['total'], ls('lt').status_code), (0, 403))
        self.buy()
        self.assertEqual(self.api('ktv2', 'get', '', {'customer': self.c[0].pk}).status_code, 404)          # hồ sơ thì vẫn không mở được
        for who, name in (('ktv', 'Khách 0'), ('ktv2', 'Khách 0'), ('truc', ''), ('ql', 'Khách 0')):
            r = ls(who).data['results']
            self.assertEqual([(x['id'], x['name'], x['count'], x['state']) for x in r], [(self.c[0].pk, name, 1, 'chua')], who)
        x = self.api('truc', 'get', f'store/{self.c[0].pk}/')
        self.assertEqual((x.status_code, x.data['name'], x.data['results'][0]['notes'], x.data['can_use']), (200, '', '', True))
        for hide in ('Khách 0', '0900000000', 'IMG_1'):
            self.assertNotIn(hide, str(x.data))
        self.assertEqual(self.api('truc', 'get', f'store/{self.c[1].pk}/').status_code, 404)
        self.assertEqual((ls('truc', q='khách 0').data['total'], ls('truc', q=f'kh-{self.c[0].pk:06d}').data['total'], ls('ktv2', q='khách 0').data['total']), (0, 1, 1))
        d = self.api('truc', 'get', f'{a["id"]}/download/')
        self.assertEqual((b''.join(d.streaming_content), 'IMG' in d['Content-Disposition']), (shot().read(), False))
        self.assertEqual(self.api('ktv2', 'patch', f'{a["id"]}/', {'zone': 'x'}).status_code, 404)           # chỉ xem
        self.assertEqual(ActivityLog.objects.filter(action='photo.view', actor=self.u['truc']).count(), 1)
        self.assertEqual(ActivityLog.objects.filter(action='photo.download').count(), 1)
        self.assertEqual((ls('ql', state='dung').data['total'], ls('ql', state='khong').data['total'], ls('ql', service=self.seo.pk).data['total'], ls('ql', service=999).data['total']), (0, 1, 1, 0))

    def test_use(self):
        self.buy()
        a = self.up(customer=self.c[0].pk, appointment=self.a.pk, image_type='truoc', angle='chinh_dien').data['id']
        v = self.up(file=SimpleUploadedFile('q.mp4', b'\0\0\0\x18ftypmp42' + b'1' * 90), customer=self.c[0].pk, image_type='trong').data['id']
        use = lambda *ids, who='truc': self.api(who, 'post', 'store/use/', {'ids': ids, 'note': 'bài sẹo'})
        self.assertEqual((use(a).status_code, use(a, who='ktv').status_code), (400, 403))
        self.sign(level='noi_bo')
        self.assertIn('không cho đăng', use(a).data['detail'])
        self.sign(face='che')
        self.assertEqual((use(a).status_code, use(v).status_code), (400, 400))
        self.sign()
        self.assertEqual(use(a, v).data, {'ok': 2, 'asked': False})                          # ký rồi thì dùng luôn, không chờ duyệt
        self.assertEqual(use(a).status_code, 400)
        x = Asset.objects.get(kind='anh')
        self.assertEqual((x.versions.first().file.read(), Asset.objects.filter(kind='video').count(), 'Khách' in x.name), (shot().read(), 1, False))
        self.assertEqual(self.api('ql', 'get', 'store/', {'state': 'dung'}).data['total'], 1)
        self.api('lt', 'post', f'consent/{self.c[0].pk}/revoke/', {'reason': 'đổi ý'})
        self.assertFalse(Asset.objects.filter(is_active=True).exists())

    def test_phone_sign(self):
        t = self.api('ktv', 'post', 'link/', {'appointment': self.a.pk}).data['token']
        sign = lambda **kw: self.api(None, 'post', f'link/{t}/consent/', {'level': 'quang_cao', 'face': 'ro', 'signature': SIGN, 'signer_name': 'Khách 0', **kw})
        self.assertEqual((sign(signature='').status_code, sign().status_code), (400, 201))
        c = self.c[0].photo_consents.get()
        self.assertEqual((c.witness, c.level, self.api(None, 'get', f'link/{t}/').data['consent']), (self.u['ktv'], 'quang_cao', True))
        PhotoLink.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(sign().status_code, 404)

    def test_heic(self):
        out = io.BytesIO()
        Image.new('RGB', (900, 600), 'red').save(out, 'HEIF')
        r = self.up(file=SimpleUploadedFile('IMG_9.HEIC', out.getvalue()), customer=self.c[0].pk)
        self.assertEqual(r.status_code, 201, r.data)
        x = CustomerImage.objects.get()
        self.assertEqual((x.original.read(), x.original.name[-5:], Image.open(x.image).format), (out.getvalue(), '.heic', 'JPEG'))


for _n in [n for n in dir(AnhKhachTests) if n.startswith('test_') and n not in KhoDriveTests.__dict__]:
    setattr(KhoDriveTests, _n, None)
