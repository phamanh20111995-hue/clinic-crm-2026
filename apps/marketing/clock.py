"""Đồng hồ giờ làm việc (Cài đặt > Đề bài, việc). Mọi hạn, giờ còn lại, giờ trễ của việc Marketing đều tính qua đây.

Đơn vị là phút làm việc: bỏ qua giờ nghỉ trưa, ngoài giờ và ngày nghỉ trong tuần.
who (id người làm): bỏ qua thêm ngày nghỉ chung, đơn nghỉ đã duyệt của người đó và tính cả ngày đi làm bù. Không truyền thì theo giờ làm chung."""
from datetime import datetime, time, timedelta

from django.utils import timezone

from apps.cauhinh.services import get_setting

MAX_DAYS = 800


class Clock:
    """Đọc cài đặt một lần, dùng cho cả lượt gọi API."""

    def __init__(self, off=None):
        self._off = off if get_setting('mkt.holiday') else None
        self._skip = not get_setting('mkt.holiday')
        spans = sorted(tuple(time.fromisoformat(x) for x in get_setting(k)) for k in ('mkt.work_am', 'mkt.work_pm'))
        self.mid, self.spans = spans[0][1], [spans[0]]
        for a, b in spans[1:]:                                        # chiều gối lên sáng thì nối lại, không đếm hai lần
            x, y = self.spans[-1]
            self.spans[-1:] = [(x, max(y, b))] if a <= y else [(x, y), (a, b)]
        self.off, self.tz = set(get_setting('mkt.work_off')), timezone.get_current_timezone()
        self.day = sum((b.hour - a.hour) * 60 + b.minute - a.minute for a, b in self.spans)

    @property
    def off_days(self):
        if self._off is None:
            from apps.attendance.off import OffDays
            self._off = OffDays()
        return self._off

    def cuts(self, day, who):
        """Các khoảng giờ người này nghỉ trong một ngày."""
        return [] if who is None or self._skip else self.off_days.spans(who, day, self.mid)

    def _of(self, day, who=None):
        spans, made = self.spans, None
        if day.weekday() in self.off:
            made = None if who is None or self._skip else self.off_days.makeup(who, day)
            if not made:
                return []
        cuts = self.cuts(day, who)
        if made in ('sang', 'chieu'):                                 # ngày nghỉ trong tuần chỉ làm bù một buổi
            cuts = [*cuts, (self.mid, time.max) if made == 'sang' else (time.min, self.mid)]
        for x, y in cuts:
            spans = [p for a, b in spans for p in ((a, min(b, x)), (max(a, y), b)) if p[0] < p[1]]
        return [(datetime.combine(day, a, self.tz), datetime.combine(day, b, self.tz)) for a, b in spans]

    def settle(self, end, who):
        """Hạn rơi đúng lúc người làm nghỉ thì kéo về phút cuối người đó còn làm trước đó."""
        end = timezone.localtime(end)
        day = end.date()
        cut = self.cuts(day, who)
        if not any(x < end.time() <= y or (x < end.time() and y >= self.spans[-1][1]) for x, y in cut):
            return end
        for _ in range(MAX_DAYS):
            for x, y in reversed(self._of(day, who)):
                if x < end:
                    return min(y, end)
            day -= timedelta(days=1)
        return end

    def close(self, day):
        """Hết giờ làm của một ngày, kể cả ngày nghỉ."""
        return datetime.combine(day, self.spans[-1][1], self.tz)

    def between(self, a, b, who=None):
        """Số phút làm việc từ a tới b."""
        if b <= a:
            return 0
        a, b, total = timezone.localtime(a), timezone.localtime(b), 0
        day = a.date()
        if (b.date() - day).days > MAX_DAYS:
            return (b.date() - day).days * self.day
        while day <= b.date():
            total += sum(max(0, (min(y, b) - max(x, a)).total_seconds()) for x, y in self._of(day, who))
            day += timedelta(days=1)
        return int(total // 60)

    def back(self, end, minutes, who=None):
        """Lùi lại từ end. Vừa chạm đầu buổi thì trả về cuối buổi làm trước đó."""
        if not minutes:
            return end
        left, end = timedelta(minutes=minutes), timezone.localtime(end)
        day = end.date()
        for _ in range(MAX_DAYS):
            for x, y in reversed(self._of(day, who)):
                have = min(y, end) - x
                if have <= timedelta(0):
                    continue
                if have > left:
                    return min(y, end) - left
                left -= have
            day -= timedelta(days=1)
        return end

    def ahead(self, start, minutes, who=None):
        """Làm từ start, bao giờ xong."""
        left, start = timedelta(minutes=minutes), timezone.localtime(start)
        day = start.date()
        for _ in range(MAX_DAYS):
            for x, y in self._of(day, who):
                have = y - max(x, start)
                if have <= timedelta(0):
                    continue
                if have >= left:
                    return max(x, start) + left
                left -= have
            day += timedelta(days=1)
        return start

    def opening(self, at, who=None):
        """Giờ bắt đầu làm được, không sớm hơn at."""
        at = timezone.localtime(at)
        for n in range(30):
            for x, y in self._of(at.date() + timedelta(days=n), who):
                if y > at:
                    return max(x, at)
        return at

    def minutes(self, step):
        """Thời gian mặc định của một bước trong Quy trình."""
        return round(step['time'] * (self.day if step['unit'] == 'ngay' else 60))
