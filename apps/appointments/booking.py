"""Xét một giờ hẹn: trùng người, phòng, máy; cơ sở có mở cửa không; còn nhận thêm được khách không.

Sức chứa = số nhỏ hơn giữa giường đang dùng được và người đang trực, tính theo khoảng khách nằm chứ không theo giờ bắt đầu.
Điều trị: giường phòng điều trị và KTV. Tư vấn: phòng tư vấn và bác sĩ. Chưa ai có ca được duyệt hôm đó thì lấy mọi người của cơ sở."""
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.attendance.models import Holiday, ShiftAssignment
from apps.attendance.off import OffDays, closed_at
from apps.cauhinh.services import get_setting
from apps.clinics.models import Room

from .models import Appointment

RUNNING, WAITING, DEAD = ('consulting', 'in_progress'), ('confirmed', 'waiting_consult', 'waiting_treat'), ('cancelled', 'chua_chot', 'done')
WEEK = ('Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy', 'Chủ nhật')


def hhmm(at):
    return f'{timezone.localtime(at):%H:%M}'


def span(appt, now):
    """Khoảng khách chiếm phòng. Đang làm quá giờ thì coi như còn làm tới lúc này."""
    size = timedelta(minutes=appt.duration)
    if appt.status in RUNNING:
        start = appt.started_at or appt.status_changed_at or appt.scheduled_at
        return start, max(start + size, now + timedelta(minutes=5))
    if appt.status in WAITING and appt.scheduled_at + size <= now:
        return now, now + size
    return appt.scheduled_at, appt.scheduled_at + size


def uses(appt):
    """(đang ở chặng điều trị, người, phòng, máy) của chặng khách đang hoặc sắp làm."""
    treat = appt.status in ('waiting_treat', 'in_progress') or (appt.status != 'consulting' and appt.is_treatment)
    if treat:
        return True, {appt.bs_dieu_tri_id, appt.ktv_id} - {None}, appt.treatment_room_id, {m.pk for m in appt.machines.all()}
    return False, {appt.doctor_id, appt.sale_id} - {None}, appt.room_id, set()


def peak(spans, start, end):
    """Lúc đông nhất trong khoảng start đến end có bao nhiêu khoảng chồng nhau."""
    hit = [(a, b) for a, b in spans if a < end and b > start]
    return max((sum(a <= t < b for a, b in hit) for t in [start] + [a for a, _ in hit if a > start]), default=0)


def open_hours(clinic_id, day):
    """(giờ mở, giờ đóng) hoặc None nếu ngày đó không nhận lịch."""
    week = get_setting('appt.week', clinic_id)
    if str(day.weekday()) in week:
        v = week[str(day.weekday())]
        return v and tuple(time.fromisoformat(x) for x in v)
    a, b = get_setting('appt.hours', clinic_id)
    return time(a), time(23, 59) if b == 24 else time(b)


class Desk:
    """Lịch và nguồn lực của một cơ sở, tải một lần rồi xét nhiều giờ."""

    def __init__(self, clinic_id, first, last=None, exclude=None):
        last = last or first
        self.clinic_id, self.now = clinic_id, timezone.now()
        rows = Appointment.objects.filter(scheduled_at__date__gte=first, scheduled_at__date__lte=last).exclude(status__in=DEAD)
        if exclude:
            rows = rows.exclude(pk=exclude)
        self.rows = [(a, *span(a, self.now), *uses(a)) for a in rows.select_related('customer').prefetch_related('machines')]
        self.off, self.mid = OffDays(), time.fromisoformat(get_setting('mkt.work_am')[1])
        self.closed = list(Holiday.objects.filter(is_deleted=False, closed=True, kind=Holiday.OFF, start__lte=last, end__gte=first))
        self.beds = {True: 0, False: 0}
        for kind, n in Room.objects.filter(clinic_id=clinic_id, is_active=True).values_list('room_type', 'capacity'):
            self.beds[kind != 'consultation'] += max(n, 0)
        self.shifts = {}
        for d, uid, a, b in ShiftAssignment.objects.filter(clinic_id=clinic_id, status='approved', date__gte=first, date__lte=last).values_list('date', 'user_id', 'shift__start_time', 'shift__end_time'):
            self.shifts.setdefault(d, {}).setdefault(uid, []).append((a, b))
        self.roles = dict(get_user_model().objects.filter(is_active=True, role__in=('BS', 'KTV')).values_list('pk', 'role'))
        self.home = set(get_user_model().objects.filter(is_active=True, home_clinic_id=clinic_id).values_list('pk', flat=True))

    def away(self, uid, day, a, b):
        return any(x < b and y > a for x, y in self.off.spans(uid, day, self.mid))

    def staff(self, treat, day, a, b):
        """(số người trực lúc đó, đã có ca được duyệt chưa)"""
        role, plan = 'KTV' if treat else 'BS', self.shifts.get(day, {})
        on = {u for u in plan if self.roles.get(u) == role}
        planned = bool(on)
        if planned:
            on = {u for u in on if any(x < b and y > a for x, y in plan[u])}
        else:
            on = {u for u in self.home if self.roles.get(u) == role}
        return sum(not self.away(u, day, a, b) for u in on), planned

    def capacity(self, treat, start, end):
        """{dang, nhan, chu} hoặc None nếu không giới hạn, hoặc chưa khai phòng, chưa có người."""
        mode = get_setting('appt.capacity', self.clinic_id)
        here = [r for r in self.rows if r[0].clinic_id == self.clinic_id]
        if mode == 'none':
            return None
        if mode == 'fixed':
            n = peak([(r[1], r[2]) for r in here], start, end)
            top = get_setting('appt.capacity_fixed', self.clinic_id)
            return {'dang': n, 'nhan': top, 'chu': f'đang có {n} trên {top} khách cùng lúc'}
        a, b = timezone.localtime(start), timezone.localtime(end)
        ppl, planned = self.staff(treat, a.date(), a.time(), b.time() if b.date() == a.date() else time(23, 59))
        beds = self.beds[treat]
        if not beds or (not ppl and not planned):
            return None
        n = peak([(r[1], r[2]) for r in here if r[3] == treat], start, end)
        top = int(min(beds, ppl) * (100 + get_setting('appt.overbook', self.clinic_id)) / 100)
        return {'dang': n, 'nhan': top, 'chu': f'{n} trên {beds} {"giường" if treat else "phòng tư vấn"} có khách, {ppl} {"KTV" if treat else "bác sĩ"} {"trực" if planned else "của cơ sở (chưa ai có ca được duyệt)"}'}

    def check(self, start, minutes, treat, people=(), room=None, machines=(), customer_id=None, now=False, me=True):
        """[{kind, text}]. people: các User; room, machines: đối tượng. now: khách đang ở quầy, không xét giờ mở cửa."""
        end, out = start + timedelta(minutes=minutes), []
        a, b = timezone.localtime(start), timezone.localtime(end)
        day, ta, tb = a.date(), a.time(), b.time() if b.date() == a.date() else time(23, 59)
        add = lambda kind, text: out.append({'kind': kind, 'text': text})
        if not now:
            shut, hours = closed_at(self.clinic_id, day, ta, self.closed), open_hours(self.clinic_id, day)
            if shut:
                add('closed', f'Cơ sở nghỉ ngày {day:%d/%m}: {shut.name}')
            elif hours is None:
                add('closed', f'Cơ sở không nhận lịch {WEEK[day.weekday()].lower()}')
            elif ta < hours[0] or tb > hours[1]:
                add('hours', f'Ngoài giờ nhận lịch {hours[0]:%H:%M} đến {hours[1]:%H:%M}')
        hit = [r for r in self.rows if r[1] < end and r[2] > start]
        who = lambda r: f'{r[0].customer.full_name}, {hhmm(r[1])} đến {hhmm(r[2])}' if r[0].clinic_id == self.clinic_id else 'đang có lịch ở cơ sở khác'
        for u in people:
            if self.away(u.pk, day, ta, tb):
                add('off', f'{u.display_name} nghỉ ngày {day:%d/%m}')
            for r in hit:
                if u.pk in r[4]:
                    add('person', f'{u.display_name}: {who(r)}')
        if room:
            same = [r for r in hit if r[5] == room.pk]
            if peak([(r[1], r[2]) for r in same], start, end) >= max(room.capacity, 1):
                add('room', f'{room.name} đã đủ {max(room.capacity, 1)} giường: ' + '; '.join(who(r) for r in same))
        for m in machines:
            for r in hit:
                if m.pk in r[6]:
                    add('machine', f'Máy {m.name}: {who(r)}')
        if customer_id and me:
            for r in self.rows:
                if r[0].customer_id == customer_id and timezone.localtime(r[0].scheduled_at).date() == day:
                    add('customer', f'Khách đã có lịch {hhmm(r[0].scheduled_at)} cùng ngày')
        cap = self.capacity(treat, start, end)
        if cap and cap['dang'] >= cap['nhan']:
            add('full', f'Hết chỗ lúc {a:%H:%M}: {cap["chu"]}')
        seen = []
        return [x for x in out if x not in seen and not seen.append(x)]

    def slots(self, day, minutes, treat, **kw):
        """(các giờ còn trống trong ngày, lý do nếu cả ngày không nhận)."""
        hours, shut = open_hours(self.clinic_id, day), closed_at(self.clinic_id, day, None, self.closed)
        if hours is None or (shut and shut.part == 'ca'):
            return [], shut.name if shut else 'Không nhận lịch'
        zone = timezone.get_current_timezone()
        at, close, out = timezone.make_aware(datetime.combine(day, hours[0]), zone), timezone.make_aware(datetime.combine(day, hours[1]), zone), []
        while at + timedelta(minutes=minutes) <= close:
            if at >= self.now and not self.check(at, minutes, treat, me=False, **kw):
                out.append(f'{timezone.localtime(at):%H:%M}')
            at += timedelta(minutes=get_setting('appt.step', self.clinic_id))
        return out, '' if out else 'Hết giờ trống'


def minutes_for(services, visit_type):
    """Số phút của buổi: cộng các dịch vụ, chưa khai thì theo loại lượt."""
    from apps.cauhinh.services import catalog_data
    return sum(s.minutes for s in services) or catalog_data('visit_type', visit_type).get('minutes') or 30


def check_appt(appt, now=False):
    """Xét một lịch đã có đủ trường (đã lưu hoặc sắp lưu)."""
    treat, _, _, _ = uses(appt)
    people = [u for u in ((appt.bs_dieu_tri, appt.ktv) if treat else (appt.doctor, appt.sale)) if u]
    start = appt.scheduled_at if appt.status == 'pending' else max(appt.scheduled_at, timezone.now())
    day = timezone.localtime(start).date()
    return Desk(appt.clinic_id, day, exclude=appt.pk).check(
        start, appt.duration, treat, people, appt.treatment_room if treat else appt.room,
        appt.machines.all() if treat else (), appt.customer_id, now=now or appt.status != 'pending')


def may_save(user, clinic_id, warnings):
    """Đang trùng mà có được lưu không (Cài đặt > Lịch hẹn: 'appt.conflict')."""
    from apps.quyen.services import can
    mode = get_setting('appt.conflict', clinic_id)
    return not warnings or mode == 'warn' or (mode == 'manager' and can(user, 'appointments.force'))
