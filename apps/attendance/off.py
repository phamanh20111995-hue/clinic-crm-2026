"""Nơi duy nhất trả lời "hôm đó người này có đi làm không". Ngày nghỉ chung, làm bù, đơn nghỉ đã duyệt đều đọc ở đây.

Một ngày vừa nghỉ chung vừa làm bù thì tính là đi làm. Đơn nghỉ của riêng ai thì vẫn là nghỉ dù hôm đó công ty làm bù."""
from datetime import time, timedelta

from django.contrib.auth import get_user_model

from apps.cauhinh.services import get_setting

from .models import Holiday, LeaveRequest, ShiftAssignment
from .people import dept_of

PART_OF = {'full_day': 'ca', 'half_morning': 'sang', 'half_afternoon': 'chieu'}
START, END = time(0, 0), time(23, 59, 59)


def days(first, last):
    while first <= last:
        yield first
        first += timedelta(days=1)


def join(parts):
    """{'sang', 'chieu'} -> 'ca'."""
    return None if not parts else 'ca' if 'ca' in parts or len(parts) > 1 else next(iter(parts))


class OffDays:
    """extra: ngày nghỉ đang soạn, chưa lưu (thay bản cũ cùng id nếu có)."""

    def __init__(self, extra=None, leaves=None):
        self.rows = [h for h in Holiday.objects.filter(is_deleted=False) if extra is None or h.pk != extra.pk] + ([extra] if extra else [])
        self.use_leaves = get_setting('work.leave_off') if leaves is None else leaves
        self._people, self._leaves = None, {}

    # ---- áp cho ai ----
    def people(self):
        if self._people is None:
            self._people = {u.pk: (dept_of(u), u.home_clinic_id, u) for u in get_user_model().objects.filter(is_active=True)}
        return self._people

    def covers(self, row, uid):
        if uid in row.minus:
            return False
        if uid in row.add:
            return True
        if uid not in self.people():
            return False
        dept, clinic, _ = self.people()[uid]
        if not row.clinics and not row.depts:
            return row.everyone
        return (not row.clinics or clinic in row.clinics) and (not row.depts or dept in row.depts)

    def members(self, row):
        return [u for uid, (_, _, u) in self.people().items() if self.covers(row, uid)]

    # ---- một ngày của một người ----
    def rows_on(self, uid, day, kind=Holiday.OFF):
        return [h for h in self.rows if h.kind == kind and h.start <= day <= h.end and self.covers(h, uid)]

    def makeup(self, uid, day):
        return join({h.part for h in self.rows_on(uid, day, Holiday.WORK)})

    def common(self, uid, day):
        """Nghỉ chung: (phần nghỉ | None, ngày nghỉ). Phần đã làm bù thì trừ ra."""
        found = self.rows_on(uid, day)
        if not found:
            return None, None
        part, made = join({h.part for h in found}), self.makeup(uid, day)
        if made == 'ca' or made == part:
            return None, None
        if made and part == 'ca':
            part = 'chieu' if made == 'sang' else 'sang'
        return part, found[0]

    def leave(self, uid, day):
        """Các đơn nghỉ đã duyệt của ngày đó."""
        if uid not in self._leaves:
            self._leaves[uid] = list(LeaveRequest.objects.filter(user_id=uid, status='approved'))
        return [x for x in self._leaves[uid] if x.start_date <= day <= x.end_date]

    def spans(self, uid, day, mid):
        """Các khoảng giờ người này không làm trong ngày. mid: ranh giới sáng, chiều."""
        half = {'ca': (START, END), 'sang': (START, mid), 'chieu': (mid, END)}
        part, _ = self.common(uid, day)
        out = [half[part]] if part else []
        for x in self.leave(uid, day) if self.use_leaves else ():
            if x.duration_type != 'hourly':
                out.append(half[PART_OF[x.duration_type]])
            elif x.start_time and x.end_time:
                out.append((x.start_time, x.end_time))
        return out


# ---- số ngày phép của một đơn ----
def leave_days(user, start, end, duration, off=None):
    """(số ngày tính phép, [[tên ngày đã nghỉ sẵn, số ngày]]). Theo giờ thì (None, [])."""
    if duration == 'hourly':
        return None, []
    off, want, total, skip = off or OffDays(leaves=False), PART_OF[duration], 0, {}
    weekly = get_setting('salary.days_off', user.home_clinic_id)
    worked = set(ShiftAssignment.objects.filter(user=user, date__range=(start, end), status__in=('pending', 'approved')).values_list('date', flat=True))
    size = 1 if want == 'ca' else 0.5
    for d in days(start, end):
        part, row = off.common(user.pk, d)
        made = off.makeup(user.pk, d)
        if d.weekday() in weekly and d not in worked and not made:
            free, name = size, 'Chủ nhật' if d.weekday() == 6 else 'nghỉ trong tuần'
        elif part and (part == 'ca' or part == want):
            free, name = size, row.name
        elif part and want == 'ca':
            free, name = 0.5, row.name
        else:
            free, name = 0, ''
        total += size - free
        if free:
            skip[name] = skip.get(name, 0) + free
    return total, [[k, v] for k, v in skip.items()]


def closed_at(clinic_id, day, at=None, rows=None):
    """Ngày nghỉ khiến cơ sở đóng cửa vào lúc đó, hoặc None."""
    mid = time.fromisoformat(get_setting('mkt.work_am')[1])
    for h in rows if rows is not None else Holiday.objects.filter(is_deleted=False, closed=True, kind=Holiday.OFF, start__lte=day, end__gte=day):
        if h.closed and h.start <= day <= h.end and (not h.clinics or clinic_id in h.clinics):
            if h.part == 'ca' or at is None or (at < mid) == (h.part == 'sang'):
                return h
