from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Clinic, UserClinicAccess
from apps.appointments.models import Appointment
from apps.cauhinh.services import clear_cache as clear_settings, save_settings
from apps.chat.models import Notification
from apps.contracts.models import Contract, ContractLine, Deposit, Payment, Refund, TreatmentCourse, TreatmentSession, TuaAllocation
from apps.customers.models import CallHistory, Complaint, Customer
from apps.inventory.models import Product, StockMovement, VisitMaterial
from apps.quyen.services import clear_cache
from apps.services.models import Service, ServiceCategory

from . import home, people
from .base import View, add_months, last_of
from .models import DayReport, Goal

User = get_user_model()
K = '/api/kpi/'
NOW = timezone.make_aware(datetime(2026, 12, 20, 14, 0))
ROLES = ('CHU_DN', 'QUAN_LY', 'KE_TOAN', 'THU_NGAN', 'LE_TAN', 'LEAD_TELE', 'TELE', 'LEAD_SALE', 'SALE', 'LEAD_CSKH', 'CSKH', 'LEAD_MKT', 'MKT', 'LEAD_TRUC_PAGE', 'TRUC_PAGE', 'LEAD_SEEDING', 'SEEDING', 'BS', 'KTV')


class KpiTest(TestCase):
    """Một tháng nhỏ tính tay được: mọi con số dưới đây đều cộng nhẩm lại được từ setUp."""

    def setUp(self):
        clear_cache(); clear_settings()
        p = patch('django.utils.timezone.now', return_value=NOW)
        p.start(); self.addCleanup(p.stop)
        self.hn = Clinic.objects.create(name='RIO HN', address='a', phone='1', is_main=True)
        self.sg = Clinic.objects.create(name='RIO SG', address='b', phone='2')
        self.u = {}
        for r in ROLES:
            self.u[r] = User.objects.create(username=r, email=f'{r}@t.local', role=r, first_name=r, home_clinic=self.hn)
            UserClinicAccess.objects.create(user=self.u[r], clinic=self.hn)
        UserClinicAccess.objects.create(user=self.u['KE_TOAN'], clinic=self.sg)
        self.u['SALE2'] = User.objects.create(username='SALE2', email='s2@t.local', role='SALE', first_name='SALE2', home_clinic=self.sg)
        UserClinicAccess.objects.create(user=self.u['SALE2'], clinic=self.sg)
        self.sv = Service.objects.create(category=ServiceCategory.objects.create(name='c', clinic_type='daLieu'), name='Sẹo', unit_price=1000, minutes=60)
        self.n = 0

    # ---- dựng dữ liệu
    def at(self, d, h=10, m=0):
        return timezone.make_aware(datetime(2026, 12 if isinstance(d, int) else d[1], d if isinstance(d, int) else d[0], h, m))

    def day(self, d):
        return self.at(d).date()

    def kh(self, name='K', at=1, **kw):
        self.n += 1
        c = Customer.objects.create(full_name=f'{name}{self.n}', phone=f'09{self.n:08d}', source=kw.pop('source', 'facebook'), **kw)
        Customer.objects.filter(pk=c.pk).update(created_at=self.at(at))
        c.refresh_from_db()
        return c

    def lich(self, c, d, status='done', h=10, clinic=None, **kw):
        a = Appointment.objects.create(customer=c, scheduled_at=self.at(d, h), status=status, clinic=clinic or self.hn, service=self.sv, **kw)
        Appointment.objects.filter(pk=a.pk).update(created_at=self.at(d, 8))
        return a

    def don(self, c, d, amount, goc=None, buoi=0, pay=None, clinic=None, seller='SALE', due=None):
        self.n += 1
        k = Contract.objects.create(contract_no=f'HD{self.n}', customer=c, clinic=clinic or self.hn, total_amount=goc or amount, final_amount=amount, payment_method='cash', approval_status='approved',
                                    approved_at=self.at(d, 11), created_by=self.u[seller], approved_by=self.u['KE_TOAN'], due_date=due)
        Contract.objects.filter(pk=k.pk).update(created_at=self.at(d, 10))
        line = ContractLine.objects.create(contract=k, service=self.sv, name='Sẹo', qty=buoi or 1, price=goc or amount, discount=(goc or amount) - amount)
        if buoi:
            k.goi = TreatmentCourse.objects.create(contract=k, line=line, customer=c, service=self.sv, so_buoi=buoi)
        if pay:
            self.thu(k, d, pay)
        return k

    def thu(self, k, d, n, h=12, **kw):
        p = Payment.objects.create(contract=k, total=n, cash_amount=n, received_at=self.day(d), received_by=self.u['THU_NGAN'], **kw)
        Payment.objects.filter(pk=p.pk).update(created_at=self.at(d, h))
        return p

    def lam(self, k, a, d):
        return TreatmentSession.objects.create(course=k.goi, appointment=a, date=self.day(d), ktv=a.ktv)

    def get(self, who, url, ok=200, **q):
        c = APIClient(); c.force_authenticate(self.u[who])
        r = c.get(K + url, {'from': '2026-12-01', 'to': '2026-12-31', 'prev_from': '2026-11-01', 'prev_to': '2026-11-20', **q})
        self.assertEqual(r.status_code, ok, r.data)
        return r.data

    def post(self, who, url, ok=200, **d):
        c = APIClient(); c.force_authenticate(self.u[who])
        r = c.post(K + url, d, format='json')
        self.assertEqual(r.status_code, ok, r.data)
        return r.data

    def so(self, data):
        return {x['key'].split('.')[-1]: x['value'] for x in data['kpis']}

    def card(self, data, title):
        return next(c for c in data['cards'] if c['title'].startswith(title))

    def rows(self, card):
        v = lambda x: x['v'] if isinstance(x, dict) and 'v' in x else x          # noqa: E731
        return [[v(x) for x in r] for r in card['rows']] if card['type'] == 'table' else [(r['label'], r['value']) for r in card['rows']]

    # ---- tiền
    def test_money(self):
        a, b = self.kh(), self.kh()
        k = self.don(a, 5, 900, goc=1000, buoi=3, pay=600)
        self.don(b, 6, 500, pay=500, clinic=self.sg, seller='SALE2')
        self.don(a, (5, 11), 400, pay=400)
        Deposit.objects.create(code='C1', customer=b, clinic=self.hn, amount=100, cash_amount=100, received_at=self.day(7), received_by=self.u['THU_NGAN'])
        d2 = Deposit.objects.create(code='C2', customer=a, clinic=self.hn, amount=50, transfer_amount=50, method='transfer', received_at=self.day(8), status='da_dung', applied_contract=k)
        Refund.objects.create(code='R1', contract=k, customer=a, clinic=self.hn, value=300, fee=20, amount=200, method='transfer', reason='x', status='paid', paid_at=self.day(9))
        Payment.objects.create(contract=k, total=999, cash_amount=999, received_at=self.day(9), void_at=NOW)
        d = self.get('CHU_DN', 'report/money/')
        s = self.so(d)
        self.assertEqual(s['ds'], 900 + 500 - 300)
        self.assertEqual(s['thu'], 600 + 500 + 100 + 50 - 200)
        self.assertEqual((s['giam'], s['hoan'], s['tb']), (100, 200, 700))
        self.assertEqual(s['no'], (900 - 300) - (600 + 50 - 200 - 20))               # giá trị còn lại - tiền đang giữ của khách
        self.assertEqual(dict(self.rows(self.card(d, 'Khách trả bằng gì'))), {'Tiền mặt': 1200, 'Chuyển khoản': -150})
        self.assertEqual(sum(x for x in self.card(d, 'Thực thu theo ngày')['series'][0]['values']), s['thu'])
        self.assertEqual(self.card(d, '12 tháng')['series'][0]['values'][-2:], [400, s['thu']])
        self.assertEqual(self.so(self.get('CHU_DN', 'report/money/', clinic=self.sg.pk))['thu'], 500)
        self.assertEqual(self.so(self.get('QUAN_LY', 'report/money/', clinic=self.sg.pk))['thu'], 550)           # cơ sở ngoài phạm vi thì bỏ qua
        kpi = {x['key']: x for x in d['kpis']}
        self.assertEqual((kpi['thu']['prev'], kpi['ds']['prev']), (400, 400))
        # dòng gốc cộng lại bằng ô số
        for key in ('ds', 'thu', 'no', 'giam', 'hoan'):
            self.assertEqual(self.get('CHU_DN', f'rows/{key}/')['total'], s[key], key)
        self.assertEqual(self.get('CHU_DN', 'rows/giu/')['total'], s['giu'])
        self.assertTrue(d2.pk)

    def test_profit_only_owner_and_accountant(self):
        a = self.kh()
        k = self.don(a, 5, 1000, buoi=2, pay=1000)
        v = self.lich(a, 6, visit_type='dieu_tri', ktv=self.u['KTV'], bs_dieu_tri=self.u['BS'])
        self.lam(k, v, 6)
        TuaAllocation.objects.create(appointment=v, user=self.u['KTV'], role='KTV', amount=70)
        TuaAllocation.objects.create(appointment=v, user=self.u['BS'], role='BS_DIEU_TRI', amount=30, status='tu_choi')
        p = Product.objects.create(name='Tê', unit='Tuýp', cost_price=10, stock=5)
        m = StockMovement.objects.create(product=p, clinic=self.hn, change=-3, reason='dich_vu', ref_type='appointment', ref_id=v.pk, cost_at_time=10)
        g = StockMovement.objects.create(product=p, clinic=self.hn, change=-2, reason='ban', ref_type='contract', ref_id=k.pk, cost_at_time=10)
        StockMovement.objects.filter(pk__in=[m.pk, g.pk]).update(created_at=self.at(6))
        VisitMaterial.objects.create(appointment=v, service=self.sv, product=p, plan=2, qty=3, taken=3, day=self.day(6))
        for who in ('CHU_DN', 'KE_TOAN'):
            d = self.get(who, 'report/money/')
            self.assertEqual(self.so(d)['lai'], 1000 - 70 - 30 - 20)
            self.assertEqual(self.rows(self.card(d, 'Lãi gộp'))[-1][1], 880)
            r = self.rows(self.card(self.get(who, 'report/services/'), 'Từng dịch vụ'))[0]
            self.assertEqual(r[:7], ['Sẹo', 1, 2, 500, 30, 70, 400])
            self.assertEqual(self.get(who, 'rows/lai/')['card']['rows'][-1][1]['v'], 880)
        for tab in ('sum', 'money', 'services'):
            text = str(self.get('QUAN_LY', f'report/{tab}/')).lower()
            for bad in ('lãi gộp', 'tua', 'còn lại mỗi giờ'):
                self.assertNotIn(bad, text, tab)
        self.get('QUAN_LY', 'rows/lai/', 403)
        norm = self.card(self.get('QUAN_LY', 'report/services/'), 'Vật tư so')
        self.assertEqual(self.rows(norm), [['Tê, Tuýp', 2, 3, 50]])
        self.assertIn('định mức', str(self.card(self.get('QUAN_LY', 'report/sum/'), 'Đáng chú ý')))

    # ---- lượt khách
    def test_visits_and_customers(self):
        old, new, lost, gone = self.kh(at=(1, 8)), self.kh(source='tiktok'), self.kh(), self.kh()
        self.lich(old, (5, 9)); self.lich(old, (20, 9)); self.lich(old, 3)
        self.lich(lost, (6, 9))
        self.lich(new, 4, 'chua_chot'); self.lich(new, 10, 'done', is_walkin=True)
        self.lich(gone, 5, 'cancelled', cancel_reason='khong_den'); self.lich(gone, 6, 'cancelled', cancel_reason='huy')
        self.lich(gone, 7, 'pending')                          # đã qua ngày mà không ai ghi: tính là không đến
        self.lich(gone, 25, 'pending')                         # chưa tới ngày
        d = self.get('CHU_DN', 'report/visits/')
        s = self.so(d)
        self.assertEqual((s['lich'], s['den'], s['huy'], s['vl']), (7, 3, 1, 1))
        self.assertEqual(s['khong'], 40)                       # 2 không đến trên 5 lịch đặt trước đã qua
        self.assertIsNone(s['lap'])
        self.assertEqual(self.get('CHU_DN', 'rows/den/')['count'], 3)
        self.assertEqual(self.get('CHU_DN', 'rows/khong/')['count'], 2)
        self.assertEqual(self.rows(self.card(d, 'Huỷ, không đến'))[0], ['Sẹo', 5, 1, 2, 60])
        c = self.get('CHU_DN', 'report/customers/')
        self.assertEqual(self.so(c)['moi'], 1)
        self.assertEqual(self.so(c)['ve'], 50)                 # old, lost đến lần đầu tháng 9; old quay lại trong 90 ngày
        self.assertEqual(self.get('CHU_DN', 'rows/ve/')['count'], 2)
        self.assertEqual(len(self.get('CHU_DN', 'rows/moi/')['card']['rows']), 1)
        cohort = {r['label']: r['values'] for r in self.card(c, 'Khách mới từng tháng')['rows']}
        self.assertEqual(cohort['09/2026'], [2, 50, 50, None, None])
        self.assertEqual(self.rows(self.card(c, 'Khách mới từ')), [('TikTok', 1)])

    def test_idle_and_todo(self):
        a = self.kh(at=(1, 8))
        self.lich(a, (1, 9)); self.don(a, (1, 9), 900, buoi=3, pay=100, due=self.day(1))
        late = self.kh(at=18, tele=self.u['TELE'])
        Customer.objects.filter(pk=late.pk).update(tele_at=self.at(18))
        Complaint.objects.create(code='KN1', customer=a, clinic=self.hn, content='x', received_at=self.at(1), due_at=self.at(5))
        Product.objects.create(name='Gạc', min_stock=5)
        t = {x['key']: x for x in self.card(self.get('CHU_DN', 'report/sum/'), 'Cần xử lý')['rows']}
        self.assertEqual({k: x['count'] for k, x in t.items()}, {'qua_han': 1, 'vang': 1, 'data_cham': 1, 'kn_han': 1, 'hang_thieu': 2, 'cho_xn': 1})
        self.assertEqual(t['qua_han']['money'], 800)
        self.assertEqual(self.get('CHU_DN', 'rows/data_cham/')['card']['rows'][0][0]['kh'], late.pk)
        self.lich(a, 28, 'pending')
        self.assertEqual(self.get('CHU_DN', 'rows/vang/')['count'], 0)

    # ---- từng người
    def test_tele_rate_follows_month_rule(self):
        t = self.u['TELE']
        a, b, c = self.kh(at=2, tele=t), self.kh(at=3, tele=t), self.kh(at=(28, 11), tele=t)
        late = self.kh(at=(20, 10), tele=t)
        CallHistory.objects.create(customer=a, tele=t, call_number=1, result='x', kind='talk', wait_minutes=4)
        CallHistory.objects.create(customer=b, tele=t, call_number=1, result='x', kind='miss', wait_minutes=40)
        self.lich(a, 9)
        self.lich(c, 8)                                         # để số tháng 11, đến trước ngày chốt 10/12: tính tháng 11
        self.lich(late, 12)                                     # để số tháng 10, đến 12/12 là sau ngày chốt: tính tháng 12
        d = self.get('CHU_DN', 'report/people/', dept='tele')
        row = next(r for r in self.rows(self.card(d, 'Từng người')) if r[0] == 'TELE')
        self.assertEqual(row[1:], [2, 50, 2, 50, 1, 2, 100, None])
        p = self.get('CHU_DN', f'person/tele/{t.pk}/')
        self.assertEqual(self.so(p)['ty_le'], 100)
        year = self.card(p, '12 tháng')['series'][0]['values']
        self.assertEqual(year[-2:], [100, 100])                # tháng 11: 1 data, 1 đến
        self.assertEqual(len(p['cards'][-1]['rows']), 2)
        self.assertEqual(sum(self.card(p, 'Khách đến mỗi ngày')['series'][0]['values']), 2)

    def test_sale_close_and_bill(self):
        a, b = self.kh(sale=self.u['SALE']), self.kh(sale=self.u['SALE'])
        self.lich(a, 2, 'done'); self.lich(a, 3, 'done')        # tư vấn hai lần vẫn là một khách
        self.lich(b, 4, 'chua_chot')
        self.lich(b, 5, 'done', visit_type='dieu_tri')          # lượt điều trị không phải tư vấn
        self.don(a, 3, 800, pay=500); self.don(a, 9, 400)
        self.post('CHU_DN', 'goals/', month='2026-12', dept='sale', values=[{'id': self.u['SALE'].pk, 'code': 'chot', 'value': 60}, {'id': self.u['SALE'].pk, 'code': 'bill', 'value': 500}])
        row = next(r for r in self.rows(self.card(self.get('LEAD_SALE', 'report/people/'), 'Từng người')) if r[0] == 'SALE')
        self.assertEqual(row, ['SALE', 2, 1, 50, 60, 2, 600, 500, 500])
        names = [r[0] for r in self.rows(self.card(self.get('QUAN_LY', 'report/people/', dept='sale'), 'Từng người'))]
        self.assertEqual(names, ['LEAD_SALE', 'SALE'])          # người của RIO SG không hiện
        p = self.get('SALE', f'person/sale/{self.u["SALE"].pk}/')
        self.assertEqual({k['key']: k['goal'] for k in p['kpis']}['sale.bill'], 500)
        self.assertEqual(self.rows(self.card(p, 'Theo dịch vụ')), [['Sẹo', 2, 1, 50, 2, 600]])

    def test_cskh(self):
        u = self.u['CSKH']
        a, b = self.kh(at=(1, 11), cskh=u), self.kh(at=(1, 11), cskh=u)
        for c, called in ((a, 6), (b, 7)):
            k = self.don(c, 1, 900, buoi=3)
            v = self.lich(c, 5, visit_type='dieu_tri')
            self.lam(k, v, 5)
            h = CallHistory.objects.create(customer=c, tele=u, dept='cskh', call_number=1, result='x', kind='talk')
            CallHistory.objects.filter(pk=h.pk).update(called_at=self.at(called))
        self.lich(a, 15, booked_by=u)
        self.post('CHU_DN', 'goals/', month='2026-11', dept='cskh', values=[{'id': u.pk, 'code': 'quay_lai', 'value': 4}])
        row = next(r for r in self.rows(self.card(self.get('LEAD_CSKH', 'report/people/'), 'Từng người')) if r[0] == 'CSKH')
        self.assertEqual(row, ['CSKH', 2, 50, 1, 1, 4, 0])      # phải gọi ngày 6: a đúng hạn, b muộn một ngày; chỉ tiêu tháng 11 còn áp cho tháng 12
        self.assertIsNone(next(r for r in self.rows(self.card(self.get('LEAD_CSKH', 'report/people/', to='2026-12-20'), 'Từng người')) if r[0] == 'CSKH')[5])

    def test_doctor_reception_desk(self):
        a = self.kh()
        k = self.don(a, 2, 900, buoi=3, pay=900)
        v = self.lich(a, 3, visit_type='dieu_tri', bs_dieu_tri=self.u['BS'], ktv=self.u['KTV'], is_walkin=True, booked_by=self.u['LE_TAN'])
        Appointment.objects.filter(pk=v.pk).update(arrived_at=self.at(3, 10), started_at=self.at(3, 10, 20), checked_out_at=self.at(3, 11, 20))
        self.lam(k, v, 3)
        Complaint.objects.create(code='KN1', customer=a, clinic=self.hn, appointment=v, content='x', received_at=self.at(4))
        b = self.so(self.get('CHU_DN', f'person/bs/{self.u["BS"].pk}/'))
        self.assertEqual((b['buoi'], b['kh'], b['tien'], b['gio'], b['tb'], b['kn']), (1, 1, 300, 300, 60, 1))
        mine = self.get('BS', f'person/bs/{self.u["BS"].pk}/')
        self.assertNotIn('tien', self.so(mine))
        self.assertNotIn('đ"', str(mine))
        self.assertEqual(self.so(self.get('QUAN_LY', f'person/ktv/{self.u["KTV"].pk}/'))['buoi'], 1)
        r = next(r for r in self.rows(self.card(self.get('CHU_DN', 'report/people/', dept='letan'), 'Từng người')) if r[0] == 'LE_TAN')
        self.assertEqual(r, ['LE_TAN', 1, 20, 1, 0, 0])
        t = {r[0]: r[1:] for r in self.rows(self.card(self.get('CHU_DN', 'report/people/', dept='kt'), 'Từng người'))}
        self.assertEqual(t['KE_TOAN'], [1, 60, 0, 0, 0, 1])
        self.assertEqual(t['THU_NGAN'][2], 1)

    def test_marketing_people(self):
        from apps.inbox.models import Conversation, Message
        from apps.marketing.models import AdCost, ContentTask, Plan, PlanItem, PlanLine, Program, SeedAccount, SeedLead, TaskStep
        m, pg = self.u['MKT'], Program.objects.create(name='Sẹo')
        plan = Plan.objects.create(month=date(2026, 12, 1), status='approved', goal={'arrive': 50, 'close': 50, 'aov': 1})
        PlanLine.objects.create(item=PlanItem.objects.create(plan=plan, program=pg), platform='fb', runner=m, budget=1000, leads=10)
        AdCost.objects.create(date=self.day(3), program=pg, platform='fb', cost=600)
        a, b = self.kh(at=3, program=pg), self.kh(at=4, program=pg)
        self.lich(a, 6)
        t = self.rows(self.card(self.get('LEAD_MKT', 'report/people/', dept='ads'), 'Từng người'))
        self.assertEqual(t, [['MKT', 600, 2, 300, 1, 600, 200]])                # mục tiêu kế hoạch: 1000đ / 5 khách
        x = ContentTask.objects.create(code='V1', title='x', type='video', due=self.day(9), step_since=NOW, back_count=1)
        TaskStep.objects.create(task=x, order=0, key='k', name='Dựng', dept='d', kind='lam', assignee=m, due=self.day(8), end=self.at(8, 17), done_at=self.at(8, 15))
        TaskStep.objects.create(task=x, order=1, key='k', name='Sửa', dept='d', kind='lam', assignee=m, due=self.day(9), end=self.at(9, 17))
        self.assertEqual(self.rows(self.card(self.get('LEAD_MKT', 'report/people/', dept='nd'), 'Từng người')), [['MKT', 2, 1, 100, 1, 1]])
        self.assertEqual([x['name'] for x in self.get('MKT', 'home/')['blocks']], ['Ads', 'Nội dung, sản xuất'])
        acc = SeedAccount.objects.create(name='BS', platform='facebook', kind='doctor', owner=self.u['SEEDING'])
        c = self.kh(at=5)
        SeedLead.objects.create(customer=c, user=self.u['SEEDING'], account=acc, at=self.at(5)); self.lich(c, 6); self.don(c, 6, 700, pay=700)
        want = ['SEEDING', 0, 1, 1, 100]
        self.assertEqual(self.rows(self.card(self.get('LEAD_SEEDING', 'report/people/'), 'Từng người'))[1], want + [700])
        self.assertNotIn('tien', self.so(self.get('SEEDING', f'person/seed/{self.u["SEEDING"].pk}/')))
        for i, sec in enumerate((60, 120, 3600)):
            v = Conversation.objects.create(page='p', name='x', user=self.u['TRUC_PAGE'], created_at=self.at(7), last_at=self.at(7), **({'customer': b, 'lead_at': self.at(7)} if not i else {}))
            Message.objects.create(conversation=v, side='n', user=self.u['TRUC_PAGE'], wait_from=self.at(7), wait_sec=sec, is_first=True, at=self.at(7, 11))
        self.assertEqual(self.rows(self.card(self.get('LEAD_TRUC_PAGE', 'report/people/'), 'Từng người'))[1], ['TRUC_PAGE', 3, 2, 33.3, 1, 33.3, 0])

    # ---- quyền
    def test_scope(self):
        for r in ROLES:
            if r == 'THU_NGAN':
                self.get(r, 'home/', 403)
                continue
            self.assertIn(self.get(r, 'home/')['kind'], ('day', 'mine'), r)
        for r in ('TELE', 'SALE', 'CSKH', 'BS', 'KTV', 'MKT', 'TRUC_PAGE', 'SEEDING', 'LE_TAN'):
            self.assertEqual(self.get(r, 'base/')['tabs'], [], r)
            for url in ('report/money/', 'report/people/', 'rows/thu/', f'person/sale/{self.u["SALE2"].pk}/'):
                self.get(r, url, 403)
        for r, d in (('LEAD_TELE', 'tele'), ('LEAD_SALE', 'sale'), ('LEAD_CSKH', 'cskh'), ('LEAD_TRUC_PAGE', 'page'), ('LEAD_SEEDING', 'seed')):
            self.assertEqual(self.get(r, 'report/people/')['dept'], d)
            self.get(r, 'report/people/', 403, dept='kt')
            self.get(r, 'report/sum/', 403)
        self.assertEqual({x['code'] for x in self.get('LEAD_MKT', 'report/people/')['depts']}, {'ads', 'nd'})
        self.assertEqual(self.get('CHU_DN', 'base/')['tabs'], ['sum', 'money', 'customers', 'visits', 'services', 'people', 'branches'])
        self.assertNotIn('branches', self.get('QUAN_LY', 'base/')['tabs'])
        self.assertEqual(len(self.get('CHU_DN', 'report/people/')['depts']), 11)
        self.get('QUAN_LY', f'person/sale/{self.u["SALE2"].pk}/', 403)
        for t in ('sum', 'money', 'customers', 'visits', 'services', 'branches'):
            self.get('CHU_DN', f'report/{t}/')
        for d in people.DEPTS:
            self.get('CHU_DN', 'report/people/', dept=d)
            for u in self.u.values():
                self.get('CHU_DN', f'person/{d}/{u.pk}/', 200 if u.role in people.DEPTS[d].roles else 403)
        self.get('CHU_DN', 'report/sum/', 400, to='2026-11-01')
        self.get('CHU_DN', 'report/sum/', 400, **{'from': 'x'})

    def test_goals(self):
        for r in ('QUAN_LY', 'KE_TOAN', 'LEAD_SALE'):
            self.post(r, 'goals/', 403, month='2026-12', values=[])
        self.don(self.kh(), 5, 300, pay=300); self.don(self.kh(), (5, 11), 700, pay=700)
        d = self.post('CHU_DN', 'goals/', month='2026-12', values=[{'id': self.hn.pk, 'code': 'thu', 'value': 600}])
        self.assertEqual((d['rows'][0]['values'], d['rows'][0]['last']), ({'thu': 600}, {'thu': 700}))
        g = self.card(self.get('QUAN_LY', 'report/money/'), 'Mục tiêu')
        self.assertEqual((g['value'], g['goal'], g['left']), (300, 600, 11))
        self.assertIsNone(self.card(self.get('QUAN_LY', 'report/money/', to='2026-12-10'), 'Mục tiêu')['goal'])
        self.assertEqual(self.card(self.get('QUAN_LY', 'report/money/', **{'from': '2026-10-01'}), 'Mục tiêu')['goal'], 600)
        v = View(self.u['CHU_DN'])
        self.assertEqual(v.goal(date(2027, 1, 1), date(2027, 3, 31)), 1800)                     # các tháng sau giữ nguyên
        self.post('CHU_DN', 'goals/', month='2027-02', values=[{'id': self.hn.pk, 'code': 'thu', 'value': 0}])
        self.assertEqual(v.goal(date(2027, 1, 1), date(2027, 3, 31)), 600)
        for bad in ({'id': 999, 'code': 'thu', 'value': 1}, {'id': self.hn.pk, 'code': 'chot', 'value': 1}, {'id': self.hn.pk, 'code': 'thu', 'value': -1}, {'id': self.hn.pk, 'code': 'thu', 'value': '5'}, 'x'):
            self.post('CHU_DN', 'goals/', 400, month='2026-12', values=[bad])
        self.post('CHU_DN', 'goals/', 400, month='2026-10', values=[])
        self.post('CHU_DN', 'goals/', 400, month='2026-12', dept='kt', values=[])
        self.post('CHU_DN', 'goals/', 400, month='2026-12', dept='sale', values=[{'id': self.u['SALE'].pk, 'code': 'chot', 'value': 101}])
        self.assertEqual(Goal.objects.count(), 2)

    def test_today(self):
        a = self.kh()
        k = self.don(a, 19, 900, pay=100)                       # hôm qua 12h
        self.thu(k, 19, 200, h=18)                               # hôm qua sau giờ này
        self.thu(k, 20, 50, h=9)
        self.lich(a, 20, 'waiting_consult', h=9); self.lich(a, 20, 'pending', h=17); self.lich(a, 21, 'pending')
        d = self.get('QUAN_LY', 'home/')
        x = {i['key']: i for i in d['kpis']}
        self.assertEqual((x['nay']['value'], x['nay']['prev'], x['den']['value'], x['dang']['value'], x['mai']['value']), (50, 100, 1, 1, 1))
        self.assertIn('550đ', x['mai']['sub'])
        l = d['cards'][0]['series']
        self.assertEqual((l[0]['values'][6], l[0]['values'][-1], l[1]['values'][-1]), (50, None, 300))
        self.assertEqual(self.get('CHU_DN', 'rows/nay/')['total'], 50)

    def test_digest(self):
        self.don(self.kh(), 20, 300, pay=300)
        home.digest()                                            # mới cài, chưa tới giờ: không gửi ngày hôm qua
        self.assertFalse(DayReport.objects.exists())
        with patch('django.utils.timezone.now', return_value=NOW + timedelta(hours=7)):
            home.digest(); home.digest()
        n = Notification.objects.filter(notif_type='report_day')
        self.assertEqual({x.recipient.role for x in n}, {'CHU_DN', 'QUAN_LY'})
        self.assertEqual(n.count(), 2)
        self.assertIn('Thu 300đ', n[0].body)
        with patch('django.utils.timezone.now', return_value=NOW + timedelta(days=1, hours=20)):      # bỏ lỡ tối 21, sáng 22 gửi bù
            home.digest()
        self.assertEqual(DayReport.objects.count(), 2)
        save_settings(self.u['CHU_DN'], {'report.digest': False})
        with patch('django.utils.timezone.now', return_value=NOW + timedelta(days=5)):
            home.digest()
        self.assertEqual(DayReport.objects.count(), 2)

    def test_empty_system(self):
        for t in ('sum', 'money', 'customers', 'visits', 'services', 'people', 'branches'):
            self.get('CHU_DN', f'report/{t}/')
        self.assertEqual(add_months(date(2026, 1, 31), -1), date(2025, 12, 1))
        self.assertEqual(last_of(date(2028, 2, 3)), date(2028, 2, 29))
