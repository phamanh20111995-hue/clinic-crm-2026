"""File tải lên chỉ mở được bằng link có chữ ký còn hạn."""
import io
import tempfile
import time
from datetime import timedelta
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Clinic, User
from apps.appointments.models import Appointment
from apps.cauhinh.catalog import seed_catalogs
from apps.contracts.expense_api import _doc_links, _docs
from apps.customers.models import Customer
from config import media


def png():
    b = io.BytesIO()
    Image.new('RGB', (4, 4)).save(b, 'PNG')
    return SimpleUploadedFile('mat trai.png', b.getvalue(), 'image/png')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class MediaTests(TestCase):
    def setUp(self):
        seed_catalogs()
        self.clinic = Clinic.objects.create(name='A', address='', phone='')
        self.u = {r: User.objects.create_user(username=r, password='x', role=r, home_clinic=self.clinic) for r in ('BS', 'KTV', 'SALE', 'TELE', 'QUAN_LY')}
        self.k = Customer.objects.create(full_name='Khách', phone='0900000001', source='khac', sale=self.u['SALE'])
        Appointment.objects.create(customer=self.k, scheduled_at=timezone.now() + timedelta(hours=1), doctor=self.u['BS'], clinic=self.clinic)

    def up(self, role):
        c = APIClient()
        c.force_authenticate(self.u[role])
        return c.post(f'/api/customers/{self.k.pk}/images/', {'image': png(), 'image_type': 'truoc'}, format='multipart')

    def test_link_opens_only_with_signature(self):
        r = self.up('BS')
        self.assertEqual(r.status_code, 201, r.data)
        url = r.data['image'].replace('http://testserver', '')
        got = self.client.get(url)
        self.assertEqual((got.status_code, got['Content-Type'], got['X-Content-Type-Options']), (200, 'image/jpeg', 'nosniff'))
        bare = url.split('?')[0]
        for bad in (bare, bare + '?e=9999999999&k=x', url[:-1] + ('A' if url[-1] != 'A' else 'B'), url.replace('.jpg', 'x.jpg'), bare + '?e=abc&k=x'):
            self.assertEqual(self.client.get(bad).status_code, 403, bad)
        with patch.object(media.time, 'time', return_value=time.time() + 13 * 3600):
            self.assertIn('hết hạn', self.client.get(url).content.decode())

    def test_link_is_stable_within_block(self):
        name = default_storage.save('customer_images/a.png', ContentFile(b'x'))
        base = int(time.time()) // media.BLOCK * media.BLOCK
        at = lambda s: patch.object(media.time, 'time', return_value=base + s)
        with at(1):
            a = default_storage.url(name)
        with at(media.BLOCK - 1):
            self.assertEqual(default_storage.url(name), a)
            self.assertEqual(self.client.get(a).status_code, 200)

    def test_public_and_traversal_and_types(self):
        default_storage.save('avatars/a.png', ContentFile(b'x'))
        default_storage.save('customer_images/b.png', ContentFile(b'x'))
        n = default_storage.save('chat_files/c.html', ContentFile(b'<script>'))
        self.assertEqual(self.client.get('/media/avatars/a.png').status_code, 200)
        self.assertEqual(self.client.get('/media/avatars/../customer_images/b.png').status_code, 404)
        self.assertEqual(self.client.get('/media/avatars/%2e%2e/customer_images/b.png').status_code, 404)
        self.assertIn('attachment', self.client.get(default_storage.url(n))['Content-Disposition'])
        self.assertEqual(self.client.get(default_storage.url('chat_files/khong_co.png')).status_code, 404)
        self.assertEqual(self.client.post('/media/avatars/a.png').status_code, 405)

    def test_who_can_upload(self):
        self.assertEqual([self.up(r).status_code for r in ('BS', 'SALE', 'KTV', 'TELE')], [201, 201, 404, 404])      # KTV, Tele: không phải khách của mình

    def test_expense_docs_saved_bare_and_reissued(self):
        n = default_storage.save('expense_docs/hd 1.pdf', ContentFile(b'x'))
        saved = _docs([default_storage.url(n), 'https://drive.google.com/x', ''])
        self.assertEqual(saved[1], 'https://drive.google.com/x')
        self.assertNotIn('?', saved[0])
        self.assertEqual(self.client.get(_doc_links(saved)[0]).status_code, 200)
        self.assertEqual(_doc_links(['/media/customer_images/b.png', '/media/expense_docs/../customer_images/b.png']), ['/media/customer_images/b.png', '/media/expense_docs/../customer_images/b.png'])
