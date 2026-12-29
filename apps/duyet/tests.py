"""Luồng duyệt: ai ký bước nào, tự duyệt, đổi luồng giữa chừng; tách người ghi và người xác nhận tiền."""
from datetime import timedelta, time

from django.utils import timezone

from apps.attendance.models import AttendanceRecord, LeaveRequest, ShiftAssignment, WorkShift
from apps.audit.models import ActivityLog
from apps.cauhinh.services import clear_cache as clear_settings
from apps.chat.models import Notification
from apps.accounts.models import Clinic, UserClinicAccess
from apps.contracts.models import Contract, Payment
from apps.quyen.tests import Base

from .registry import FLOWS
from .services import build_chain, clear_cache


class Flow(Base):
    def setUp(self):
        super().setUp()
        for f in (clear_cache, clear_settings):
            f()
            self.addCleanup(f)

    def expense(self, who, amount=500_000, **kw):
        return self.call(who, 'post', '/api/contracts/expenses/', {'title': 'Mua mực', 'amount': amount, 'clinic_id': self.clinic.id, **kw})

    def act(self, who, eid, what='approve', data=None):
        return self.call(who, 'post', f'/api/contracts/expenses/{eid}/{what}/', data or {})

    def leave(self, who):
        self.day = getattr(self, 'day', timezone.localdate() + timedelta(days=2)) + timedelta(days=1)      # mỗi đơn một ngày làm việc khác nhau
        self.day += timedelta(days=self.day.weekday() == 6)
        d = self.day.isoformat()
        with self.captureOnCommitCallbacks(execute=True):
            return self.call(who, 'post', '/api/attendance/leaves/', {'start_date': d, 'end_date': d, 'leave_type': 'annual', 'reason': 'việc nhà'})

    def sign(self, who, lid, action='approve', reason=''):
        return self.call(who, 'post', f'/api/attendance/leaves/{lid}/approve/', {'action': action, 'reason': reason})

    def flow(self, who, code, **data):
        return self.call(who, 'put', f'/api/duyet/flows/{code}/', data)


class ChainTests(Flow):
    def test_defaults(self):
        roles = lambda code, role, amt=0: [s['role'] for s in build_chain(code, role, amt)]
        for role, amt, want in (('SALE', 999_999, ['LEAD_SALE', 'QUAN_LY', 'KE_TOAN']), ('SALE', 1_000_000, ['LEAD_SALE', 'QUAN_LY', 'KE_TOAN', 'CHU_DN']),
                                ('LEAD_SALE', 0, ['QUAN_LY', 'KE_TOAN']), ('MKT', 2_000_000, ['LEAD_MKT', 'KE_TOAN', 'CHU_DN']), ('KTV', 0, ['QUAN_LY', 'KE_TOAN']),
                                ('LEAD_TELE', 0, ['KE_TOAN']), ('KE_TOAN', 0, ['QUAN_LY']), ('QUAN_LY', 2_000_000, ['KE_TOAN', 'CHU_DN'])):
            self.assertEqual(roles('expense', role, amt), want, (role, amt))
        for role, want in (('TELE', ['LEAD_TELE']), ('LE_TAN', ['QUAN_LY']), ('LEAD_SALE', ['QUAN_LY']), ('QUAN_LY', ['CHU_DN']), ('CHU_DN', [])):
            self.assertEqual(roles('leave', role), want, role)

    def test_every_role_in_exactly_one_group(self):
        from apps.accounts.models import ROLE_CHOICES
        for f in FLOWS.values():
            self.assertEqual(sorted(r for g in f.groups for r in g.roles), sorted(r for r, _ in ROLE_CHOICES), f.code)


class ExpenseTests(Flow):
    def test_sign_in_order(self):
        r = self.expense('SALE', 1_500_000)
        self.assertEqual(r.status_code, 201)
        eid = r.data['id']
        for who, code in (('SALE', 403), ('KE_TOAN', 403), ('QUAN_LY', 403), ('LEAD_SALE', 200), ('LEAD_SALE', 403), ('QUAN_LY', 200), ('KE_TOAN', 200)):
            r = self.act(who, eid)
            self.assertEqual(r.status_code, code, (who, r.data))
        self.assertEqual(self.act('KE_TOAN', eid).data['detail'], 'Bước này do Chủ doanh nghiệp duyệt.')
        self.assertEqual(self.act('CHU_DN', eid).data['status'], 'da_duyet')

    def test_never_approve_own_request(self):
        """Quản lý gửi, Quản lý khác ký được; chính mình thì không."""
        self.flow('CHU_DN', 'expense', manager_override=True)
        eid = self.expense('QUAN_LY').data['id']
        r = self.act('QUAN_LY', eid)
        self.assertEqual((r.status_code, r.data['detail']), (403, 'Không tự duyệt đề xuất của mình được.'))
        self.assertEqual(self.act('KE_TOAN', eid).data['status'], 'da_duyet')

    def test_manager_of_other_clinic_cannot_sign(self):
        other = Clinic.objects.create(name='Cơ sở 2', address='SG', phone='1')
        eid = self.expense('LE_TAN', clinic_id=other.id).data['id']
        self.assertEqual(self.act('QUAN_LY', eid).status_code, 403)
        UserClinicAccess.objects.create(user=self.u['QUAN_LY'], clinic=other)
        self.assertEqual(self.act('QUAN_LY', eid).status_code, 200)

    def test_new_flow_applies_to_new_requests_only(self):
        old = self.expense('TELE').data
        r = self.flow('CHU_DN', 'expense', groups={'online': [{'who': 'KE_TOAN', 'min': 200_000}]})
        self.assertEqual(r.status_code, 200)
        new, small = self.expense('TELE').data, self.expense('TELE', 100_000).data
        self.assertEqual([len(x['approvals']) for x in (old, new, small)], [2, 1, 0])
        self.assertEqual(small['status'], 'da_duyet')
        self.assertEqual(self.act('KE_TOAN', old['id']).status_code, 403)
        self.assertEqual(self.act('KE_TOAN', new['id']).data['status'], 'da_duyet')
        self.assertEqual(ActivityLog.objects.get(action='flow.update').changes, {
            'Đề xuất chi: Marketing, Tele, CSKH, Trực page, Seeding': [
                'Trưởng bộ phận → Kế toán → Chủ doanh nghiệp (từ 1.000.000đ)', 'Kế toán (từ 200.000đ)']})

    def test_reject_then_edit_restarts(self):
        eid = self.expense('MKT').data['id']
        self.assertEqual(self.act('CHU_DN', eid, 'reject', {'reason': 'đắt'}).data['status'], 'tu_choi')
        r = self.act('MKT', eid, 'edit', {'amount': 2_000_000})
        self.assertEqual((r.data['status'], [a['status'] for a in r.data['approvals']]), ('cho_duyet', ['cho'] * 3))

    def test_preview(self):
        r = self.call('SALE', 'get', '/api/duyet/preview/?flow=expense&amount=1500000')
        self.assertEqual([s['role'] for s in r.data], ['LEAD_SALE', 'QUAN_LY', 'KE_TOAN', 'CHU_DN'])
        self.assertEqual(self.call('SALE', 'get', '/api/duyet/preview/?flow=x').status_code, 400)


class LeaveTests(Flow):
    def test_lead_or_manager_signs_not_self(self):
        for approver in ('LEAD_SALE', 'QUAN_LY', 'CHU_DN'):
            r = self.leave('SALE')
            self.assertEqual((r.status_code, r.data['status']), (201, 'pending'))
            for who in ('SALE', 'TELE', 'KE_TOAN', 'LEAD_TELE'):
                self.assertEqual(self.sign(who, r.data['id']).status_code, 403, who)
            done = self.sign(approver, r.data['id'])
            self.assertEqual((done.status_code, done.data['status'], done.data['steps'][0]['by']), (200, 'approved', self.u[approver].id))
        self.assertTrue(AttendanceRecord.objects.filter(user=self.u['SALE'], status='leave').exists())
        self.assertEqual(self.sign('CHU_DN', r.data['id']).status_code, 400)

    def test_own_leave(self):
        lid = self.leave('QUAN_LY').data['id']
        self.assertEqual(self.sign('QUAN_LY', lid).data['detail'], 'Không tự duyệt phiếu của mình được.')
        self.assertEqual(self.sign('CHU_DN', lid).status_code, 200)
        self.assertEqual(self.leave('CHU_DN').data['status'], 'approved')

    def test_two_steps_and_visibility(self):
        self.assertEqual(self.flow('CHU_DN', 'leave', groups={'staff': [{'who': 'LEAD', 'min': 0}, {'who': 'KE_TOAN', 'min': 0}]}).status_code, 200)
        lid = self.leave('TELE').data['id']
        seen = lambda who: lid in [x['id'] for x in self.call(who, 'get', '/api/attendance/leaves/').data['results']]
        self.assertEqual((seen('LEAD_TELE'), seen('KE_TOAN'), seen('SALE')), (True, False, False))
        r = self.sign('LEAD_TELE', lid)
        self.assertEqual((r.data['status'], [s['status'] for s in r.data['steps']]), ('pending', ['duyet', 'cho']))
        self.assertFalse(AttendanceRecord.objects.filter(user=self.u['TELE']).exists())
        self.assertEqual((seen('LEAD_TELE'), seen('KE_TOAN')), (True, True))
        self.assertEqual(self.sign('KE_TOAN', lid).data['status'], 'approved')

    def test_reject_resubmit(self):
        lid = self.leave('SALE').data['id']
        self.assertEqual(self.sign('LEAD_SALE', lid, 'reject').status_code, 400)            # thiếu lý do
        self.assertEqual(self.sign('LEAD_SALE', lid, 'reject', 'đông khách').data['status'], 'rejected')
        r = self.call('SALE', 'post', f'/api/attendance/leaves/{lid}/resubmit/', {'reason': 'gấp'})
        self.assertEqual((r.data['status'], r.data['steps'][0]['status'], r.data['reject_reason']), ('pending', 'cho', ''))

    def test_old_leave_without_steps_still_works(self):
        d = timezone.localdate()
        old = LeaveRequest.objects.create(user=self.u['SALE'], start_date=d, end_date=d, leave_type='sick', reason='x')
        self.assertEqual(self.sign('LEAD_SALE', old.id).data['status'], 'approved')

    def test_shift(self):
        shift = WorkShift.objects.create(name='sang', start_time=time(8), end_time=time(12))
        r = self.call('LE_TAN', 'post', '/api/attendance/shift-assignments/', {'shift': shift.id, 'date': timezone.localdate().isoformat()})
        self.assertEqual(r.status_code, 201)
        a = ShiftAssignment.objects.get()
        url = f'/api/attendance/shift-assignments/{a.id}/approve/'
        for who, code in (('LE_TAN', 403), ('LEAD_SALE', 403), ('QUAN_LY', 200)):
            self.assertEqual(self.call(who, 'post', url, {'action': 'approve'}).status_code, code, who)

    def test_notify_falls_back_to_owner(self):
        self.leave('CSKH')                                  # chưa có ai là Lead CSKH
        self.assertEqual(list(Notification.objects.values_list('recipient__role', flat=True)), ['CHU_DN'])
        self.leave('SALE')
        self.assertTrue(Notification.objects.filter(recipient=self.u['LEAD_SALE']).exists())


class FlowScreenTests(Flow):
    def test_guards(self):
        self.assertEqual(self.flow('SALE', 'expense', groups={}).status_code, 403)
        self.assertEqual(self.flow('CHU_DN', 'khong_co', groups={}).status_code, 404)
        s = lambda who, low=0: {'who': who, 'min': low}
        for bad in ({'x': []}, {'online': [s('SALE')]}, {'online': [s('KE_TOAN'), s('KE_TOAN')]}, {'online': [s('KE_TOAN', -1)]}, {'online': 'x'}, {'online': ['x']}):
            self.assertEqual(self.flow('CHU_DN', 'expense', groups=bad).status_code, 400, bad)
        self.assertEqual(self.flow('CHU_DN', 'leave', groups={'staff': [s('LEAD', 5)]}).status_code, 400)

    def test_manager_cannot_remove_owner_step(self):
        s = lambda who, low=0: {'who': who, 'min': low}
        for steps in ([s('LEAD'), s('KE_TOAN')], [s('LEAD'), s('KE_TOAN'), s('CHU_DN', 50_000_000)]):
            self.assertEqual(self.flow('QUAN_LY', 'expense', groups={'online': steps}).status_code, 403)
        self.assertEqual(self.flow('QUAN_LY', 'expense', manager_override=True).status_code, 403)
        self.assertEqual(self.flow('QUAN_LY', 'expense', groups={'online': [s('KE_TOAN'), s('CHU_DN', 1_000_000)]}).status_code, 200)

    def test_bootstrap_says_who_approves(self):
        a = lambda who: {k: v for k, v in self.call(who, 'get', '/api/cauhinh/bootstrap/').data['approver'].items() if k in ('expense', 'leave')}
        self.assertEqual((a('SALE'), a('LEAD_SALE'), a('KE_TOAN')),
                         ({'expense': False, 'leave': False}, {'expense': True, 'leave': True}, {'expense': True, 'leave': False}))


class SeparateVerifyTests(Flow):
    def pay(self, who, contract=None):
        return self.call(who, 'post', f'/api/contracts/{(contract or self.contract).id}/payments/', {'cash_amount': 100})

    def verify(self, who, pid, action='confirm'):
        return self.call(who, 'post', f'/api/contracts/payments/{pid}/verify/', {'action': action, 'note': 'x'})

    def test_recorder_cannot_confirm(self):
        r = self.pay('KE_TOAN')
        self.assertEqual((r.status_code, r.data['verify_status']), (201, 'cho_xac_nhan'))
        mine = lambda who: self.call(who, 'get', '/api/contracts/payments/pending/').data[0]['can_i_verify']
        self.assertEqual((mine('KE_TOAN'), mine('QUAN_LY')), (False, True))
        self.assertEqual(self.verify('KE_TOAN', r.data['id']).status_code, 403)
        self.assertEqual(self.verify('QUAN_LY', r.data['id']).status_code, 200)
        self.assertEqual(self.verify('CHU_DN', r.data['id']).status_code, 400)

    def test_editing_makes_you_the_recorder(self):
        pid = self.pay('SALE').data['id']
        self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/payments/{pid}/edit/', {'cash_amount': 50}).status_code, 200)
        self.assertEqual(self.verify('KE_TOAN', pid).status_code, 403)
        self.assertEqual(self.verify('QUAN_LY', pid).status_code, 200)

    def test_owner_can_turn_off(self):
        put = lambda who, v: self.call(who, 'patch', '/api/cauhinh/settings/', {'clinic': None, 'values': {'pay.separate_verify': v}})
        self.assertEqual(put('QUAN_LY', False).status_code, 403)
        self.assertEqual(put('CHU_DN', False).status_code, 200)
        self.assertEqual(self.pay('KE_TOAN').data['verify_status'], 'da_xac_nhan')
        self.assertEqual(self.pay('SALE').data['verify_status'], 'cho_xac_nhan')

    def test_first_payment_when_contract_approved(self):
        for by, want in (('SALE', 'da_xac_nhan'), ('KE_TOAN', 'cho_xac_nhan')):
            c = self.make_contract(self.customer, by, 'pending_kt')
            self.assertEqual(self.call('KE_TOAN', 'post', f'/api/contracts/{c.id}/approve/').status_code, 200)
            self.assertEqual(Payment.objects.get(contract=c).verify_status, want, by)

    def test_deposit(self):
        r = self.call('KE_TOAN', 'post', '/api/contracts/deposits/', {'customer': self.customer.id, 'amount': 50, 'method': 'cash'})
        url = f"/api/contracts/deposits/{r.data['id']}/verify/"
        self.assertEqual(self.call('KE_TOAN', 'post', url, {'action': 'xac_nhan'}).status_code, 403)
        self.assertEqual(self.call('QUAN_LY', 'post', url, {'action': 'xac_nhan'}).status_code, 200)
