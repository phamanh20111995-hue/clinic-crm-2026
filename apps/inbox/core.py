"""Luật của hội thoại. Tin ghi tay và tin lấy qua kết nối đều đi qua add_message(), nên trạng thái, đồng hồ, báo cáo luôn giống nhau.

Ghép kết nối thật (Facebook, Zalo, TikTok, Pancake): lấy tin về rồi gọi receive(mã trang, các dòng); gửi tin thì khai hàm gửi vào SENDERS."""
import re
from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.cauhinh.services import catalog_data, catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can, scope, users_with_q

from .models import Conversation, Message

C, M = Conversation, Message
AGENTS = ('TRUC_PAGE', 'LEAD_TRUC_PAGE')
SENDERS = {}                   # mã nguồn khách -> hàm gửi(hội thoại, chữ, ảnh) trả mã tin. Chưa khai: nhân viên chép câu trả lời sang trang rồi ghi lại
# Hạn trả lời do nền tảng đặt: (giờ máy còn được trả lời, giờ nhân viên còn được nhắn)
WINDOW = {'facebook': (24, 168), 'instagram': (24, 168), 'zalo': (48, 168), 'tiktok': (48, 48)}


def page_source(page):
    return catalog_data('inbox_page', page).get('source', '')


def pages():
    return [{'code': i.code, 'name': i.name, 'color': i.color, 'is_active': i.is_active, 'source': i.data.get('source', ''), 'source_name': catalog_name('source', i.data.get('source', '')),
             'connected': i.data.get('source') in SENDERS} for i in catalog_items('inbox_page')]


def staff():
    """Người nhận được hội thoại: ai được trả lời khách, trừ Chủ doanh nghiệp và Quản lý."""
    return User.objects.filter(users_with_q('inbox.work'), is_active=True).exclude(role__in=('CHU_DN', 'QUAN_LY')).order_by('first_name', 'pk')


def visible(user, qs):
    """Của mình: hội thoại mình phụ trách và hội thoại chưa ai nhận."""
    from django.db.models import Q
    sc = scope(user, 'inbox.read')
    return qs if sc in ('all', 'team') else qs.filter(Q(user=user) | Q(user=None)) if sc else qs.none()


# ---- đồng hồ ----
def busy_seconds(start, end):
    """Số giây khách chờ, chỉ tính trong giờ trực (Cài đặt > Trực page)."""
    if end <= start:
        return 0
    lo, hi = get_setting('inbox.hours')
    if (lo, hi) == (0, 24):
        return int((end - start).total_seconds())
    tz, a, b, total = timezone.get_current_timezone(), timezone.localtime(start), timezone.localtime(end), 0
    day, last = a.date(), b.date()
    if (last - day).days > 60:                                       # để quá lâu thì con số chính xác không còn ý nghĩa
        return 60 * (hi - lo) * 3600
    while day <= last:
        s = datetime.combine(day, time(lo), tz)
        e = datetime.combine(day, time(hi), tz) if hi < 24 else datetime.combine(day + timedelta(days=1), time(0), tz)
        total += max(0, (min(b, e) - max(a, s)).total_seconds())
        day += timedelta(days=1)
    return int(total)


def waiting(c):
    """Số phút khách đang chờ, None là không chờ ai."""
    if c.wait_since is None or c.status in (C.DONE, C.HOLD):
        return None
    return busy_seconds(c.wait_since, timezone.now()) // 60


def due(c):
    return bool(c.status == C.HOLD and c.remind_at and c.remind_at <= timezone.now())


def step(c):
    """Bước trên kanban: tự suy ra, không ai phải chọn."""
    if c.reason:
        return 'bo'
    if c.customer_id:
        return 'co'
    if c.replied_at is None and c.status != C.DONE:
        return 'moi'
    return 'so' if c.photo_at else 'anh'


# ---- tin nhắn ----
PHONE = re.compile(r'(?<!\d)(?:\+?84|0)(?:[ .\-]?\d){9}(?!\d)')


def find_phone(text):
    for m in PHONE.findall(text or ''):
        p = re.sub(r'\D', '', m)
        p = '0' + p[2:] if p.startswith('84') else p
        if re.fullmatch(r'0[35789]\d{8}', p):
            return p
    return ''


def add_message(c, side, text='', image=None, at=None, user=None, external_id=''):
    """Thêm một tin và cập nhật hội thoại. c phải đang được khoá (select_for_update) hoặc vừa tạo."""
    at = at or timezone.now()
    m = M(conversation=c, side=side, text=text, user=user, at=at, external_id=external_id)
    if image is not None:
        m.image = image
    newest = at >= c.last_at
    if side == M.IN:
        if newest:
            c.wait_since = c.wait_since or at
            c.unread += 1
            if c.status == C.DONE:
                c.status = C.NEW                                      # xong rồi mà khách nhắn lại
            elif c.status == C.HOLD:
                c.status, c.remind_at = C.TALK, None
            c.reason = ''
        c.last_in_at = max(c.last_in_at or at, at)
        c.phone = find_phone(text) or c.phone
        if image is not None and c.photo_at is None:
            c.photo_at = at
    else:
        if c.wait_since and at >= c.wait_since:
            m.wait_from, m.wait_sec, m.is_first = c.wait_since, busy_seconds(c.wait_since, at), c.replied_at is None
            c.wait_since = c.warned_at = None
            c.unread = 0
        c.replied_at = c.replied_at or at
        if newest and c.status in (C.NEW, C.HOLD):
            c.status, c.remind_at = C.TALK, None
        if user and c.user_id is None and get_setting('inbox.auto_take') and user.role not in ('CHU_DN', 'QUAN_LY'):
            c.user = user
    if newest:
        c.last_at, c.last_side, c.last_text = at, side, (text or 'Đã gửi ảnh').replace('\n', ' ')[:200]
    m.save()
    c.save()
    return m


def reopen(c, status=None):
    """Mở lại hội thoại đã xong. Tin cuối là của khách thì khách lại thành đang chờ, tính từ lúc mở lại."""
    c.reason, c.remind_at, c.status = '', None, status or (C.TALK if c.replied_at else C.NEW)
    if c.last_side == M.IN:
        c.wait_since = c.wait_since or timezone.now()


def receive(page, rows, by=None):
    """Tin lấy qua kết nối. rows: [{thread, id, name, at, text, image: file | None, side: 'k' | 'n', link, origin: các ô của parse_origin, program}].
    Gọi lại nhiều lần với cùng dữ liệu không sinh tin trùng. Trả {'conversations', 'messages'} số mới."""
    n = {'conversations': 0, 'messages': 0}
    for r in sorted(rows, key=lambda x: x['at']):
        with transaction.atomic():
            c = C.objects.select_for_update(of=('self',)).filter(page=page, external_id=r['thread']).first()
            if c is None:
                c = C.objects.create(page=page, external_id=r['thread'], name=(r.get('name') or 'Khách chưa rõ tên')[:150], link=r.get('link') or '', created_by=by,
                                     created_at=r['at'], last_at=r['at'], program=r.get('program'), **(r.get('origin') or {}))
                n['conversations'] += 1
            if M.objects.filter(conversation=c, external_id=r['id']).exists():
                continue
            # câu nhân viên vừa gửi từ phần mềm quay về qua kết nối đã có sẵn mã nên không vào tới đây
            add_message(c, r['side'], r.get('text') or '', r.get('image'), at=r['at'], external_id=r['id'])
            n['messages'] += 1
    return n


# ---- nhắc ----
def warn_late():
    """Báo Lead khi khách chờ quá lâu, mỗi lần chờ báo một lần. Chạy khi có người mở Trực page và theo lệnh lay_so."""
    limit, now = get_setting('inbox.sla_lead'), timezone.now()
    if not limit:
        return 0
    late = []
    for c in C.objects.filter(wait_since__lte=now - timedelta(minutes=limit), warned_at__isnull=True, status__in=(C.NEW, C.TALK)).select_related('user')[:200]:
        if busy_seconds(c.wait_since, now) >= limit * 60 and C.objects.filter(pk=c.pk, warned_at__isnull=True).update(warned_at=now):
            late.append(c)
    if late:
        one = late[0]
        title = f'{one.name} chờ trả lời quá {limit} phút' if len(late) == 1 else f'{len(late)} khách chờ trả lời quá {limit} phút'
        body = f'{catalog_name("inbox_page", one.page)}, {one.user.display_name if one.user else "chưa ai nhận"}.' if len(late) == 1 else ', '.join(c.name for c in late[:6])
        notify_event('inbox_wait', title, body=body, data={'conversation_id': one.pk} if len(late) == 1 else {}, people=list({c.user for c in late if c.user}))
    return len(late)


def attention(user):
    """Số đỏ ở tab Hội thoại: khách đang chờ và khách tới giờ nhắn lại."""
    if not can(user, 'inbox.read'):
        return 0
    from django.db.models import Q
    return visible(user, C.objects.filter(Q(wait_since__isnull=False, status__in=(C.NEW, C.TALK)) | Q(status=C.HOLD, remind_at__lte=timezone.now()))).count()
