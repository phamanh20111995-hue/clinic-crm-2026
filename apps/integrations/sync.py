"""Lấy số về theo lịch. Không cần chương trình chạy nền riêng: có người mở màn Marketing mà tới giờ thì tự lấy,
hoặc máy chủ gọi lệnh `python manage.py lay_so` theo lịch của hệ điều hành."""
import logging
import sys
import threading
from datetime import timedelta

from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from apps.chat.notifications import notify_event

from .models import Connection, SyncLog
from .providers import PROVIDERS, ConnectError
from .secret import unseal

logger = logging.getLogger(__name__)
STUCK = timedelta(minutes=20)            # quá lâu thì coi như lần trước bị ngắt giữa chừng
WARN_DAYS = 7


def note(kind, ok, text, user=None):
    SyncLog.objects.create(kind=kind, ok=ok, text=text[:300], by=user)
    SyncLog.objects.filter(created_at__lt=timezone.now() - timedelta(days=60)).delete()


def due(c, now=None):
    now = now or timezone.now()
    if c.status != c.ON:
        return False
    gap = timedelta(hours=24 / max(1, c.config.get('times', 4)))
    if c.error:
        gap = min(gap, timedelta(hours=1))             # lần trước trục trặc thì thử lại sớm hơn
    return c.last_try is None or now - c.last_try >= gap


def run(pk, user=None):
    """Lấy số của một nơi. Trả (được không, câu báo). Hai người bấm cùng lúc thì chỉ một lần chạy."""
    from apps.marketing import campaigns
    now = timezone.now()
    if not Connection.objects.filter(Q(running_since=None) | Q(running_since__lt=now - STUCK), pk=pk).exclude(status=Connection.PAUSED).update(running_since=now, last_try=now):
        return False, 'Đang lấy số rồi, đợi một lát.'
    c = Connection.objects.get(pk=pk)
    p, today = PROVIDERS[c.kind], timezone.localdate()
    try:
        token = unseal(c.secret)
        if not token:
            raise ConnectError('Không mở được mã đã lưu. Dán lại mã truy cập.', lost=True)
        since = today - timedelta(days=c.config.get('back', 3))
        if c.last_ok is None:
            since = min(since, c.since or since)
        elif timezone.localtime(c.last_ok).date() < since:
            since = timezone.localtime(c.last_ok).date()               # nghỉ mấy hôm thì lấy bù
        if p.into == 'posts':
            text = _posts(p, c, token, since, today)
        else:
            rows = [r for a in c.config.get('accounts', []) for r in p.fetch(token, a, since, today)]
            with transaction.atomic():
                s = campaigns.ingest(p.platform, rows, source='api')
                campaigns.fill_idle(p.platform, since, today - timedelta(days=1))
            text = f'{s["campaigns"]} chiến dịch, từ {since:%d/%m} đến {today:%d/%m}' + (f', {s["new"]} chiến dịch mới' if s['new'] else '')
        Connection.objects.filter(pk=pk).update(status=Connection.ON, error='', last_ok=timezone.now(), running_since=None)
        note(c.kind, True, text, user)
        return True, text
    except Exception as e:
        known = isinstance(e, ConnectError)
        if not known:
            logger.exception('Lay so %s that bai', c.kind)
        text, lost = str(e) if known else 'Phần mềm gặp lỗi khi lấy số, xem nhật ký máy chủ.', known and e.lost
        first_loss = lost and c.status != c.LOST
        Connection.objects.filter(pk=pk).update(error=text[:300], running_since=None, **({'status': Connection.LOST} if lost else {}))
        note(c.kind, False, text, user)
        if first_loss:
            notify_event('mkt_connect', f'Mất kết nối {p.name}', body=f'{text} Trong lúc chờ thì nhập tay hoặc nhập từ file.')
        return False, text


def _posts(p, c, token, since, today):
    """Số từng bài và người theo dõi. Nhiều trang cùng một kênh thì người theo dõi cộng lại."""
    from apps.cauhinh.services import catalog_items
    from apps.marketing import boards, posts
    rows, fans, done, miss = {}, {}, 0, 0
    for a in c.config.get('accounts', []):
        d = p.fetch(token, a, since, today)
        for ch, l in d['posts'].items():
            rows.setdefault(ch, []).extend(l)
        for ch, n in d['fans'].items():
            if n is not None:
                fans[ch] = fans.get(ch, 0) + n
    on = {i.code: i for i in catalog_items('mkt_channel') if i.is_active}
    for ch, l in rows.items():
        if ch in on and l:
            n, x = posts.take(ch, l)
            done, miss = done + n, miss + x
    for ch, n in fans.items():
        if ch in on and on[ch].data.get('fans'):
            boards.save_fans(ch, today.replace(day=1), n)
    return f'{done} bài có số' + (f', {miss} bài không có trong kế hoạch' if miss else '')


def warn_expiry():
    today = timezone.localdate()
    for c in Connection.objects.filter(kind__in=PROVIDERS, expires_on__isnull=False, expires_on__lte=today + timedelta(days=WARN_DAYS)).exclude(status=Connection.PAUSED):
        if Connection.objects.filter(pk=c.pk).filter(Q(warned_on=None) | ~Q(warned_on=c.expires_on)).update(warned_on=c.expires_on):     # mỗi hạn chỉ nhắc một lần
            notify_event('mkt_connect', f'Mã kết nối {PROVIDERS[c.kind].name} sắp hết hạn', body=f'Hết hạn ngày {c.expires_on:%d/%m/%Y}. Tạo mã mới rồi dán ở Cài đặt, Kết nối.')


def run_due():
    warn_expiry()
    return [run(c.pk) for c in Connection.objects.filter(kind__in=PROVIDERS, status=Connection.ON) if due(c)]


def _background():
    try:
        run_due()
    finally:
        close_old_connections()


def start(pk, user=None):
    """Bấm Lấy số ngay hoặc vừa nối: chạy ở luồng riêng vì lần đầu có thể lấy số nhiều tháng."""
    if 'test' in sys.argv:
        run(pk, user)
        return

    def work():
        try:
            run(pk, user)
        finally:
            close_old_connections()
    threading.Thread(target=work, daemon=True).start()


def kick():
    """Gọi khi có người mở màn Marketing. Tới giờ thì lấy số ở luồng riêng, người mở không phải chờ."""
    if 'test' in sys.argv:
        return
    try:
        if any(due(c) for c in Connection.objects.filter(kind__in=PROVIDERS, status=Connection.ON, running_since=None)):
            threading.Thread(target=_background, daemon=True).start()
    except Exception:
        logger.exception('Khong khoi dong duoc viec lay so')
