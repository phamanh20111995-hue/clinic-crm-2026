import io
import shutil
import tempfile
from datetime import datetime, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Clinic, User
from apps.appointments.models import Appointment
from apps.customers.models import Customer
from apps.services.models import Service, ServiceCategory

from .models import (
    ChartCondition, ChartMapSetting, ChartMedia, ChartNotePreset, ChartQuickTemplate, ChartRevision, TreatmentChart,
)

MEDIA_DIR = tempfile.mkdtemp(prefix='charts-test-')


@override_settings(MEDIA_ROOT=MEDIA_DIR)
class ChartTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_DIR, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        call_command('seed_charts', stdout=io.StringIO())
        cls.users = {
            role: User.objects.create_user(username=role.lower(), email=f'{role.lower()}@test.local',
                                           password='x', role=role)
            for role in ('QUAN_LY', 'CHU_DN', 'BS', 'KTV', 'SALE', 'CSKH', 'MKT', 'LE_TAN')
        }
        cls.other_bs = User.objects.create_user(username='bs2', email='bs2@test.local', password='x', role='BS')
        cls.clinic = Clinic.objects.create(name='Cơ sở 1', address='HN', phone='0900000000')
        cls.customer = Customer.objects.create(full_name='Nguyễn Thị A', phone='0911111111', source='facebook',
                                               sale=cls.users['SALE'])
        cls.other_customer = Customer.objects.create(full_name='Trần B', phone='0922222222', source='zalo')
        cls.appointment = Appointment.objects.create(
            customer=cls.customer, doctor=cls.users['BS'], clinic=cls.clinic,
            scheduled_at=timezone.make_aware(datetime(2026, 3, 5, 0, 30)))
        category = ServiceCategory.objects.create(name='Laser', clinic_type='daLieu')
        cls.service = Service.objects.create(category=category, name='Laser CO2', unit_price=1000000, tua_rate=50000)
        cls.condition = ChartCondition.objects.get(group='da', code='mun_viem')
        cls.tooth_condition = ChartCondition.objects.get(group='rang', code='sau_rang')

    def setUp(self):
        self.login('QUAN_LY')

    def login(self, role):
        self.client.force_authenticate(self.users[role] if isinstance(role, str) else role)

    def create(self, **body):
        return self.client.post(f'/api/charts/customer/{self.customer.id}/', body, format='json')

    def put(self, chart, **body):
        body.setdefault('version', chart['version'])
        return self.client.put(f"/api/charts/{chart['id']}/", body, format='json')

    def cond(self, zone='ma_l', **extra):
        return {'map': 'mat', 'zone': zone, 'zone_name': 'Má trái', 'kind': 'tinh_trang',
                'condition': self.condition.id, 'state': 'hien_tai', **extra}

    def serv(self, zone='tran', map='mat', **extra):
        return {'map': map, 'zone': zone, 'zone_name': zone, 'kind': 'dich_vu',
                'service': self.service.id, 'state': 'ke_hoach', **extra}

    def stroke(self, **extra):
        return {'map': 'mat', 'color': '#ff0000', 'width': 4, 'points': [[0, 0], [1.5, 2]], **extra}

    # ── Tạo ──

    def test_create_twice_same_day_returns_same_chart(self):
        first, second = self.create(), self.create()
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        self.assertEqual(first.data['id'], second.data['id'])
        self.assertEqual(first.data['chart_date'], timezone.localdate())

    def test_create_from_appointment_uses_local_date_and_clinic(self):
        r = self.create(appointment=self.appointment.id)
        self.assertEqual(str(r.data['chart_date']), '2026-03-05')
        self.assertEqual(r.data['clinic'], self.clinic.id)

    def test_create_rejects_bad_input(self):
        foreign = Appointment.objects.create(customer=self.other_customer, scheduled_at=timezone.now())
        for body in ({'appointment': foreign.id}, {'appointment': 'abc'}, {'chart_date': '2026-02-31'},
                     {'chart_date': 'hôm nay'}, {'chart_date': 5}):
            self.assertEqual(self.create(**body).status_code, 400, body)
        self.assertFalse(TreatmentChart.objects.exists())

    def test_recreate_after_delete(self):
        first = self.create().data
        self.assertEqual(self.client.delete(f"/api/charts/{first['id']}/").status_code, 204)
        again = self.create()
        self.assertEqual(again.status_code, 201)
        self.assertNotEqual(again.data['id'], first['id'])

    # ── Lưu ──

    def test_save_and_read_back(self):
        chart = self.create().data
        r = self.put(chart, summary='Buổi 1', strokes=[self.stroke()], markers=[
            self.cond(severity='vua', note='Đỏ', surfaces=['ngoai']),
            {'map': 'rang', 'zone': 'R11', 'kind': 'tinh_trang', 'condition': self.tooth_condition.id,
             'state': 'hien_tai', 'surfaces': ['nhai', 'ngoai']},
        ])
        self.assertEqual(r.status_code, 200, r.data)
        data = self.client.get(f"/api/charts/{chart['id']}/").data
        self.assertEqual((data['version'], data['summary']), (1, 'Buổi 1'))
        skin, tooth = data['markers']
        self.assertEqual((skin['item_name'], skin['color'], skin['pattern']), ('Mụn viêm', '#ef4444', 'dots'))
        self.assertEqual((skin['severity'], skin['note'], skin['surfaces']), ('vua', 'Đỏ', []))
        self.assertEqual(tooth['surfaces'], ['ngoai', 'nhai'])
        self.assertEqual(data['strokes'][0]['points'], [[0, 0], [1.5, 2]])
        revision = ChartRevision.objects.get(chart_id=chart['id'])
        self.assertEqual((revision.version, len(revision.snapshot['markers'])), (1, 2))

    def test_old_version_conflict_keeps_data(self):
        chart = self.create().data
        self.put(chart, markers=[self.cond()], summary='Mới')
        r = self.put(chart, markers=[], summary='Cũ')
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data['version'], 1)
        data = self.client.get(f"/api/charts/{chart['id']}/").data
        self.assertEqual((data['summary'], len(data['markers']), data['version']), ('Mới', 1, 1))

    def test_missing_version(self):
        chart = self.create().data
        self.assertEqual(self.put(chart, version=None, markers=[]).status_code, 400)

    def test_missing_keys_keep_existing_parts(self):
        chart = self.create().data
        chart = self.put(chart, strokes=[self.stroke()], markers=[self.cond()], summary='S').data
        chart = self.put(chart, markers=[]).data
        self.assertEqual((len(chart['strokes']), len(chart['markers']), chart['summary']), (1, 0, 'S'))

    def test_update_marker_keeps_creator_and_deletes_missing(self):
        chart = self.create().data
        chart = self.put(chart, markers=[self.cond(), self.cond('ma_r')]).data
        kept = chart['markers'][0]
        self.login('CHU_DN')
        chart = self.put(chart, markers=[{'id': kept['id'], 'state': 'da_lam'}, self.serv()]).data
        self.assertEqual(len(chart['markers']), 2)
        self.assertEqual(chart['markers'][0]['id'], kept['id'])
        self.assertEqual(chart['markers'][0]['state'], 'da_lam')
        self.assertEqual(chart['markers'][0]['created_by'], self.users['QUAN_LY'].id)
        self.assertEqual(chart['markers'][1]['created_by'], self.users['CHU_DN'].id)

    def test_client_price_ignored_and_captured_price_kept(self):
        chart = self.create().data
        chart = self.put(chart, markers=[self.serv(unit_price=1, item_name='Giả', color='#000000')]).data
        marker = chart['markers'][0]
        self.assertEqual((marker['unit_price'], marker['item_name']), (1000000, 'Laser CO2'))
        self.assertNotEqual(marker['color'], '#000000')

        Service.objects.filter(pk=self.service.pk).update(unit_price=2000000, name='Đổi tên', is_active=False)
        chart = self.put(chart, markers=[{**marker, 'unit_price': 5}]).data
        self.assertEqual((chart['markers'][0]['unit_price'], chart['markers'][0]['item_name']),
                         (1000000, 'Laser CO2'))

    def test_marker_survives_deleted_service(self):
        chart = self.create().data
        self.put(chart, markers=[self.serv()])
        self.service.delete()
        chart = self.client.get(f"/api/charts/{chart['id']}/").data
        r = self.put(chart, markers=chart['markers'])
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['plan']['total'], 1000000)

    def test_invalid_payload_saves_nothing(self):
        chart = self.create().data
        chart = self.put(chart, markers=[self.cond()], strokes=[self.stroke()]).data
        other = self.client.post(f'/api/charts/customer/{self.other_customer.id}/', {}, format='json').data
        foreign = self.put(other, markers=[self.cond()]).data['markers'][0]['id']
        bad_markers = [
            self.cond(map='x'), self.cond(map=['mat']), self.cond(state='x'), self.cond(severity='x'),
            self.cond('má'), self.cond('a\n'), self.cond(condition=None), self.cond(condition=999999),
            self.cond(condition=self.tooth_condition.id), self.cond(service=self.service.id),
            self.serv(service=None), self.serv('R19', 'rang'), self.serv('R56', 'rang'),
            self.serv('R11', 'rang', surfaces=['x']), self.cond(id=foreign), self.cond(note=5), 'x',
        ]
        bodies = [{'summary': 'Hỏng', 'markers': [self.cond(), m]} for m in bad_markers]
        bodies += [{'summary': 'Hỏng', 'markers': [], 'strokes': [s]} for s in (
            self.stroke(map='rang'), self.stroke(points=[[0, 0]]), self.stroke(points=[[0, 0], [1, 'a']]),
            self.stroke(points=[[0, 0], [1, 10 ** 400]]), self.stroke(map='cothe', side='x'),
            self.stroke(points=[[0, 0]] * 2001), self.stroke(color='red'),
        )]
        bodies += [{'markers': [self.cond()] * 501}, {'strokes': [self.stroke()] * 301}, {'markers': None}]
        for body in bodies:
            r = self.put(chart, **body)
            self.assertEqual(r.status_code, 400, str(body)[:200])
        after = self.client.get(f"/api/charts/{chart['id']}/").data
        self.assertEqual((after['version'], after['summary']), (1, ''))
        self.assertEqual((after['markers'], after['strokes']), (chart['markers'], chart['strokes']))
        self.assertEqual(ChartRevision.objects.filter(chart_id=chart['id']).count(), 1)

    # ── Tổng kế hoạch ──

    def test_plan_face_once_teeth_each(self):
        chart = self.create().data
        chart = self.put(chart, markers=[self.serv('tran'), self.serv('ma_l')]).data
        self.assertEqual(chart['plan']['total'], 1000000)
        self.assertEqual(chart['plan']['items'][0]['zones'], ['tran', 'ma_l'])
        chart = self.put(chart, markers=[self.serv(z, 'rang') for z in ('R11', 'R12', 'R51')]).data
        self.assertEqual(chart['plan']['total'], 3000000)
        self.assertEqual(chart['plan']['items'][0]['quantity'], 3)

    def test_plan_body_by_region_sides_merged(self):
        chart = self.create().data
        def total(*zones):
            body = self.put(chart, version=TreatmentChart.objects.get(pk=chart['id']).version,
                            markers=[self.serv(z, 'cothe') for z in zones]).data
            return body['plan']['total']
        self.assertEqual(total('dui_l_f', 'dui_r_f'), 1000000)
        self.assertEqual(total('dui_l_f', 'dui_l_b'), 1000000)
        self.assertEqual(total('dui_l_f', 'dui_r_f', 'mong_l_b', 'mong_r_b'), 2000000)
        self.assertEqual(total('lung_tren', 'lung_duoi', 'bung'), 3000000)

    def test_plan_ignores_other_states_and_counts_unpriced(self):
        chart = self.create().data
        chart = self.put(chart, markers=[self.serv(state='hien_tai'), self.serv(state='da_lam'), self.cond()]).data
        self.assertEqual(chart['plan'], {'items': [], 'total': 0, 'unpriced': 0})
        free = Service.objects.create(category=self.service.category, name='Chưa giá', unit_price=0)
        chart = self.put(chart, markers=[self.serv(service=free.id), self.serv()]).data
        self.assertEqual((chart['plan']['total'], chart['plan']['unpriced']), (1000000, 1))
        self.assertIsNone(chart['plan']['items'][0]['amount'])

    # ── Cài đặt cách tính ──

    def settings(self, **body):
        return self.client.patch('/api/charts/settings/', body, format='json')

    def total(self, *zones, map='cothe'):
        chart = self.create().data
        return self.put(chart, markers=[self.serv(z, map) for z in zones]).data['plan']['total']

    def test_settings_merge_flags(self):
        body = ('dui_l_f', 'dui_r_f', 'dui_l_b')
        self.assertEqual(self.total(*body), 1000000)
        self.settings(maps={'cothe': {'merge_front_back': False}})
        self.assertEqual(self.total(*body), 2000000)
        self.settings(maps={'cothe': {'merge_sides': False}})
        self.assertEqual(self.total(*body), 3000000)
        self.settings(maps={'cothe': {'merge_front_back': True}})
        self.assertEqual(self.total(*body), 2000000)
        self.settings(maps={'cothe': {'billing': 'mot_lan'}})
        self.assertEqual(self.total(*body, 'mong_l_b'), 1000000)

    def test_settings_service_rule_beats_map(self):
        key = str(self.service.id)
        self.assertEqual(self.total('dui_l_f', 'mong_l_b'), 2000000)
        r = self.settings(services={key: 'mot_lan'})
        self.assertEqual([s['billing'] for s in r.data['services']], ['mot_lan'])
        self.assertEqual(self.total('dui_l_f', 'mong_l_b'), 1000000)
        chart = self.create().data
        chart = self.put(chart, markers=[self.serv('dui_l_f', 'cothe'), self.serv('tran')]).data
        self.assertEqual(chart['plan']['total'], 1000000)
        self.settings(services={key: 'theo_vung'})
        self.assertEqual(self.total('ma_l', 'ma_r', 'tran', map='mat'), 2000000)
        self.settings(services={key: ''})
        self.assertEqual(self.total('ma_l', 'ma_r', 'tran', map='mat'), 1000000)

    def test_settings_do_not_change_old_chart(self):
        old = self.create(chart_date='2026-03-01').data
        markers = [self.serv('dui_l_f', 'cothe'), self.serv('mong_l_b', 'cothe')]
        self.put(old, markers=markers)
        self.settings(maps={'cothe': {'billing': 'mot_lan'}})
        after = self.client.get(f"/api/charts/{old['id']}/").data
        self.assertEqual(after['plan']['total'], 2000000)
        self.assertEqual(self.put(after, summary='x').data['plan']['total'], 2000000)

    def test_settings_map_off_blocks_new_keeps_old(self):
        chart = self.put(self.create().data, markers=[self.serv()]).data
        self.settings(maps={'mat': {'is_active': False}})
        self.assertEqual(self.put(chart, markers=chart['markers']).status_code, 200)
        other = self.create(chart_date='2026-03-02').data
        self.assertEqual(self.put(other, markers=[self.serv()]).status_code, 400)
        maps = self.client.get('/api/charts/catalog/').data['maps']
        self.assertEqual({m['map']: m['is_active'] for m in maps}, {'mat': False, 'cothe': True, 'rang': True})

    def test_settings_access_bad_input_and_defaults(self):
        for body in ({'maps': {'x': {}}}, {'maps': []}, {'maps': {'mat': {'billing': 'x'}}},
                     {'maps': {'mat': {'is_active': 1}}}, {'services': {'999999': 'mot_lan'}},
                     {'services': {'a': 'mot_lan'}},
                     {'maps': {'mat': {'billing': 'theo_vung'}}, 'services': {str(self.service.id): 'x'}}):
            self.assertEqual(self.settings(**body).status_code, 400, body)
        self.assertEqual(ChartMapSetting.objects.get(map='mat').billing, 'mot_lan')
        ChartMapSetting.objects.all().delete()
        maps = self.client.get('/api/charts/settings/').data['maps']
        self.assertEqual([m['billing'] for m in maps], ['mot_lan', 'theo_vung', 'theo_vung'])
        self.assertEqual(self.settings(maps={'cothe': {'merge_sides': False}}).status_code, 200)
        for role in ('BS', 'SALE', 'KTV', 'LE_TAN'):
            self.login(role)
            self.assertEqual(self.client.get('/api/charts/settings/').status_code, 403, role)
            self.assertEqual(self.settings(maps={}).status_code, 403, role)

    # ── Quyền ──

    def test_role_access(self):
        chart = self.create().data
        url, list_url = f"/api/charts/{chart['id']}/", f'/api/charts/customer/{self.customer.id}/'
        for who, get_code, put_code in (('BS', 200, 200), (self.other_bs, 404, 404), ('KTV', 404, 404),
                                        ('SALE', 200, 200), ('CSKH', 200, 403), ('LE_TAN', 200, 403),
                                        ('MKT', 404, 404)):
            self.login(who)
            self.assertEqual(self.client.get(url).status_code, get_code, who)
            self.assertEqual(self.client.get(list_url).status_code, get_code, who)
            version = TreatmentChart.objects.get(pk=chart['id']).version
            self.assertEqual(self.put(chart, version=version, markers=[]).status_code, put_code, who)
        self.login('CSKH')
        self.assertEqual(self.create().status_code, 403)

    def test_ktv_in_charge_views_but_cannot_write(self):
        chart = self.create().data
        Appointment.objects.create(customer=self.customer, ktv=self.users['KTV'], scheduled_at=timezone.now())
        self.login('KTV')
        self.assertEqual(self.client.get(f"/api/charts/{chart['id']}/").status_code, 200)
        self.assertEqual(self.put(chart, markers=[]).status_code, 403)
        self.assertEqual(self.create().status_code, 403)

    def test_delete_only_creator_or_management(self):
        self.login('SALE')
        chart = self.create().data
        url = f"/api/charts/{chart['id']}/"
        self.login('BS')
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.login('SALE')
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertTrue(TreatmentChart.objects.get(pk=chart['id']).is_deleted)

    # ── Danh sách, lịch sử vùng ──

    def test_list_and_zone_history(self):
        today = timezone.localdate()
        for days in (3, 1):
            chart = self.create(chart_date=str(today - timedelta(days=days))).data
            self.put(chart, markers=[self.cond(note=f'{days} ngày'), self.serv('R11', 'rang')],
                     strokes=[self.stroke(map='cothe', side='back')])
        url = f'/api/charts/customer/{self.customer.id}/'
        data = self.client.get(url).data
        self.assertEqual(data['count'], 2)
        self.assertEqual((data['results'][0]['marker_count'], data['results'][0]['maps']),
                         (2, ['mat', 'cothe', 'rang']))
        history = self.client.get(url + 'zone-history/?map=mat&zone=ma_l').data['results']
        self.assertEqual([h['note'] for h in history], ['1 ngày', '3 ngày'])
        self.assertEqual(self.client.get(url + 'zone-history/').status_code, 400)

    def test_detail_query_count_is_constant(self):
        chart = self.create().data
        chart = self.put(chart, markers=[self.cond()]).data
        url = f"/api/charts/{chart['id']}/"

        def count():
            with CaptureQueriesContext(connection) as ctx:
                self.client.get(url)
            return len(ctx)
        before = count()
        self.put(chart, markers=[self.cond(f'z{i}') for i in range(30)])
        self.assertEqual(count(), before)

    # ── Ảnh / video ──

    def test_media_upload_and_delete(self):
        chart = self.create().data
        url = f"/api/charts/{chart['id']}/media/"

        def upload(name, content_type, content=b'data'):
            return self.client.post(url, {'file': SimpleUploadedFile(name, content, content_type),
                                          'map': 'mat', 'zone': 'ma_l', 'zone_name': 'Má trái'}, format='multipart')
        for name, content_type in (('a.exe', 'image/jpeg'), ('a.jpg', 'text/html'), ('a.jpg', 'video/mp4')):
            self.assertEqual(upload(name, content_type).status_code, 400, name)
        self.assertEqual(upload('a.jpg', 'image/jpeg', b'x' * (10 * 1024 * 1024 + 1)).status_code, 400)
        self.assertEqual(upload('v.mp4', 'video/mp4').data['media_type'], 'video')
        r = upload('A.JPG', 'image/jpeg')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data['file_url'].startswith('http://'))

        media = ChartMedia.objects.get(pk=r.data['id'])
        storage, name = media.file.storage, media.file.name
        self.assertTrue(storage.exists(name))
        self.login('BS')
        self.assertEqual(self.client.delete(f'/api/charts/media/{media.id}/').status_code, 403)
        self.login('QUAN_LY')
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f'/api/charts/media/{media.id}/').status_code, 204)
        self.assertFalse(storage.exists(name))

    # ── Danh mục ──

    def test_catalog(self):
        self.login('BS')
        data = self.client.get('/api/charts/catalog/').data
        self.assertEqual((len(data['conditions']['da']), len(data['conditions']['rang'])), (9, 13))
        self.assertEqual((len(data['templates']['da']), len(data['note_presets'])), (3, 7))
        self.assertEqual((data['services'][0]['unit_price'], data['sees_price'], data['billing_rules']['maps']['mat']['billing']), (None, False, 'mot_lan'))      # BS không thấy tiền
        self.assertNotIn('tua_rate', data['services'][0])
        self.assertEqual((data['can_write'], data['can_manage']), (True, False))
        self.assertEqual(self.client.post('/api/charts/catalog/notes/', {'text': 'x'}, format='json').status_code, 403)

    def test_catalog_manage(self):
        base = '/api/charts/catalog/'
        body = {'group': 'da', 'code': 'moi', 'name': 'Mới', 'color': '#123456'}
        r = self.client.post(base + 'conditions/', body, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.client.post(base + 'conditions/', body, format='json').status_code, 400)
        url = f"{base}conditions/{r.data['id']}/"
        self.assertEqual(self.client.patch(url, {'code': 'khac'}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'name': 'Đổi'}, format='json').data['name'], 'Đổi')
        t = self.client.post(base + 'templates/', {'condition': r.data['id'], 'state': 'ke_hoach'}, format='json')
        self.assertEqual((t.status_code, t.data['group']), (201, 'da'))
        self.assertEqual(self.client.post(base + 'templates/', {'state': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.client.post(base + 'notes/', {'text': 'Câu mới'}, format='json').status_code, 201)
        self.assertEqual(self.client.post(base + 'khac/', {}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(ChartCondition.objects.get(pk=r.data['id']).is_active)

    def test_seed_twice_keeps_edits(self):
        ChartCondition.objects.filter(code='mun_viem').update(name='Tên riêng', color='#000000')
        counts = [m.objects.count() for m in (ChartCondition, ChartQuickTemplate, ChartNotePreset)]
        call_command('seed_charts', stdout=io.StringIO())
        self.assertEqual(counts, [m.objects.count() for m in (ChartCondition, ChartQuickTemplate, ChartNotePreset)])
        self.assertEqual(ChartCondition.objects.get(code='mun_viem').name, 'Tên riêng')
