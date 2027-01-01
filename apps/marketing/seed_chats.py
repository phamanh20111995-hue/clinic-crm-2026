"""Khách nhắn vào nick: trả lời, hẹn nhắn lại, hỏi bác sĩ, có số thì tạo khách giao Tele. Khách đã có số và báo cáo seeding.
Nhân viên chỉ thấy khách của mình; tiền của từng khách không trả về ở đây."""
import re
from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import DateTimeField, ImageField

from apps.accounts.models import User
from apps.audit.services import log
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.customers.models import Customer, CustomerImage, CustomerNote, CustomerTouch
from apps.quyen.services import can, scope
from apps.quyen.views import needs
from apps.services.models import Service

from . import planning as P
from . import results as R
from .assets import clean_url
from .flow import DjangoError, fail
from .models import Program, SeedAccount, SeedAsk, SeedChat, SeedLead, SeedPost
from .seeding import COUNTED, NO_NICK, _name, workers

C = SeedChat


def _mine(user, qs):
    return qs if scope(user, 'seed.read') in ('all', 'team') else qs.filter(user=user)


def nick(a):
    return f'{a.name}, {catalog_name("source", a.platform)}'


def waiting(user):
    """Khách chưa trả lời, cần nhắn lại: số đỏ ở tab."""
    qs = _mine(user, C.objects.all())
    return qs.filter(Q(step=C.NEW) | Q(step__in=C.OPEN, remind_at__lte=timezone.now())).count()


# ---- dữ liệu chung cho các form ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('seed.read')])
def base_view(request):
    user, manage = request.user, can(request.user, 'seed.manage')
    nicks = SeedAccount.objects.select_related('owner')
    return Response({
        'accounts': [{'id': a.pk, 'name': nick(a), 'owner': a.owner_id, 'is_active': a.is_active, 'mine': manage or a.owner_id == user.pk} for a in nicks],
        'posts': [{'id': p.pk, 'title': p.title, 'group': p.group.name} for p in SeedPost.objects.filter(status__in=(SeedPost.WAIT, *COUNTED)).select_related('group')[:200]],
        'people': [{'id': u.pk, 'name': u.display_name} for u in workers()],
        'doctors': [{'id': u.pk, 'name': u.display_name} for u in User.objects.filter(role='BS', is_active=True).order_by('first_name')],
        'programs': [{'id': p.pk, 'name': p.name, 'is_active': p.is_active} for p in Program.objects.all()],
        'services': [{'id': s.pk, 'name': s.name} for s in Service.objects.filter(is_active=True).order_by('name')],
        'platforms': [{'code': i.code, 'name': i.name, 'is_active': i.is_active} for i in catalog_items('source') if i.code not in NO_NICK],
        'counts': {'chat': waiting(user), 'review': SeedPost.objects.filter(status=SeedPost.REVIEW).count() if manage else 0},
        'manage': manage, 'work': can(user, 'seed.work'), 'all': scope(user, 'seed.read') in ('all', 'team'), 'money': bool(scope(user, 'seed.money')),
    })


# ---- khách nhắn ----
def chat_row(c, user):
    asks = list(c.asks.all())
    return {'id': c.pk, 'name': c.name, 'account': c.account_id, 'account_name': nick(c.account), 'post': c.post_id, 'post_title': c.post.title if c.post else '', 'text': c.text, 'link': c.link,
            'step': c.step, 'step_at': c.step_at, 'user': c.user_id, 'user_name': _name(c.user), 'remind_at': c.remind_at, 'reason': catalog_name('mkt_seed_drop', c.reason) if c.reason else '',
            'created_at': c.created_at, 'can_edit': can(user, 'seed.work') and (can(user, 'seed.manage') or c.user_id == user.pk),
            'asks': [{'id': a.pk, 'doctor': _name(a.doctor), 'text': a.text, 'answer': a.answer, 'at': a.created_at, 'answered_at': a.answered_at} for a in asks],
            'asking': any(not a.answered_at for a in asks)}


def _chats():
    return C.objects.select_related('account', 'post', 'user').prefetch_related('asks__doctor')


def _account(raw, keep=None):
    a = SeedAccount.objects.filter(pk=raw).first() if isinstance(raw, int) else None
    if a is None or (not a.is_active and a.pk != keep):
        fail('Chọn nick khách nhắn vào.')
    return a


def _post(raw):
    return SeedPost.objects.filter(pk=raw).first() if isinstance(raw, int) else None


def _fill(c, d):
    new = c.pk is None
    if new or 'name' in d:
        c.name = ' '.join(str(d.get('name') or '').split())[:100]
        if not c.name:
            fail('Nhập tên khách.')
    if new or 'account' in d:
        c.account = _account(d.get('account'), c.account_id)
    if 'post' in d:
        c.post = _post(d['post'])
    if 'text' in d:
        c.text = str(d.get('text') or '').strip()[:500]
    if 'link' in d:
        c.link = clean_url(d.get('link'), 'Link hội thoại')


def _holder(account, user):
    """Người lo khách: người phụ trách nick; nick chưa giao ai thì người đang nhập."""
    return account.owner or user


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('seed.read')])
def chats_view(request):
    """GET ?from=&to= theo ngày khách nhắn, khách đang nói chuyện luôn trả về · POST {name, account, post, text, link}"""
    user = request.user
    if request.method == 'POST':
        if not can(user, 'seed.work'):
            raise PermissionDenied('Bạn không thêm được khách nhắn.')
        with transaction.atomic():
            c = C(created_by=user, step_at=timezone.now())
            _fill(c, request.data)
            c.user = _holder(c.account, user)
            c.save()
            log(user, 'mkt.seed.chat', c, summary=f'Thêm khách nhắn {c.name}, {nick(c.account)}')
            _handed(c, user)
        return Response(chat_row(_chats().get(pk=c.pk), user), status=201)
    qs, now = _mine(user, _chats()), timezone.now()
    rows = [chat_row(c, user) for c in in_period(qs, request.query_params, 'created_at__date', keep=Q(step__in=C.OPEN))[:1000]]
    came = in_period(_mine(user, C.objects.all()), request.query_params, 'created_at__date')
    late = now - timedelta(minutes=get_setting('mkt.seed_wait'))
    return Response({'results': rows, 'stats': {
        'new': sum(r['step'] == C.NEW for r in rows), 'late': sum(r['step'] == C.NEW and r['step_at'] < late for r in rows), 'talk': sum(r['step'] == C.TALK for r in rows),
        'remind': sum(bool(r['remind_at']) and r['step'] in C.OPEN and timezone.localdate(r['remind_at']) <= timezone.localdate() for r in rows),
        'came': came.count(), 'got': came.filter(step=C.GOT).count()}})


def _handed(c, by):
    if c.user and c.user_id != by.pk:
        transaction.on_commit(lambda: notify_event('seed_chat', 'Có khách nhắn nick giao cho bạn', body=f'{c.name}, {nick(c.account)}. {c.text}'[:250], data={'chat_id': c.pk}, people=[c.user]))


def _lock(pk, user):
    c = _mine(user, C.objects.select_for_update(of=('self',))).filter(pk=pk).first()
    if c is None:
        raise NotFound('Khách này không còn hoặc đã giao cho người khác.')
    return c


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def chat_view(request, pk):
    user = request.user
    with transaction.atomic():
        c = _lock(pk, user)
        if c.step == C.GOT:
            fail('Khách đã có số, sửa ở hồ sơ khách.')
        if request.method == 'DELETE':
            log(user, 'mkt.seed.chat', c, summary=f'Xoá khách nhắn {c.name}')
            c.delete()
            return Response(status=204)
        old = c.account_id
        _fill(c, request.data)
        if c.account_id != old:
            c.user = _holder(c.account, user)
            _handed(c, user)
        c.save()
        log(user, 'mkt.seed.chat', c, summary=f'Sửa khách nhắn {c.name}')
    row = _chats().get(pk=pk)
    return Response(chat_row(row, user))


def _when(raw):
    try:
        at = DateTimeField().run_validation(raw)
    except ValidationError:
        fail('Chọn ngày giờ nhắn lại.')
    if at < timezone.now():
        fail('Giờ nhắn lại đã qua.')
    return at


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def chat_action(request, pk, action):
    """reply: đã trả lời · asked {at}: đã xin số · remind {at} · drop {reason} · reopen · assign {user} · ask {doctor, text}"""
    user, d = request.user, request.data
    with transaction.atomic():
        c = _lock(pk, user)
        need = {'reply': (C.NEW,), 'asked': C.OPEN, 'remind': C.OPEN, 'drop': C.OPEN, 'reopen': (C.DROP,), 'assign': (*C.OPEN, C.DROP), 'ask': C.OPEN}
        if action not in need:
            raise NotFound('Không có thao tác này.')
        if c.step not in need[action]:
            fail(f'Khách đang ở bước "{c.get_step_display()}". Tải lại để xem.')
        step, text = c.step, ''
        if action == 'reply':
            c.step, c.remind_at, text = C.TALK, None, 'đã trả lời'
        elif action == 'asked':
            c.step, c.remind_at, text = C.ASKED, _when(d.get('at')) if d.get('at') else None, 'đã xin số'
        elif action == 'remind':
            c.remind_at, text = _when(d.get('at')), 'hẹn nhắn lại'
            c.step = C.TALK if c.step == C.NEW else c.step
        elif action == 'drop':
            i = next((i for i in catalog_items('mkt_seed_drop') if i.code == d.get('reason') and i.is_active), None)
            if i is None:
                fail('Chọn lý do.')
            c.step, c.reason, c.remind_at, text = C.DROP, i.code, None, f'không tiềm năng, {i.name.lower()}'
        elif action == 'reopen':
            c.step, c.reason, text = C.TALK, '', 'mở lại'
        elif action == 'assign':
            if not can(user, 'seed.manage'):
                raise PermissionDenied('Lead Seeding mới giao được cho người khác.')
            u = workers().filter(pk=d.get('user')).first() if isinstance(d.get('user'), int) else None
            if u is None:
                fail('Chọn người lo.')
            c.user, text = u, f'giao cho {u.display_name}'
            _handed(c, user)
        else:
            u = User.objects.filter(pk=d.get('doctor'), role='BS', is_active=True).first() if isinstance(d.get('doctor'), int) else None
            q = str(d.get('text') or '').strip()[:500]
            if u is None or not q:
                fail('Chọn bác sĩ và ghi câu hỏi.')
            SeedAsk.objects.create(chat=c, doctor=u, text=q, asked_by=user)
            c.step, text = C.TALK if c.step == C.NEW else c.step, f'hỏi {u.display_name}'
            transaction.on_commit(lambda: notify_event('seed_ask', 'Khách hỏi chuyên môn, cần bác sĩ trả lời', body=q, data={'chat_id': c.pk}, people=[u]))
        if c.step != step:
            c.step_at = timezone.now()
        c.save()
        log(user, 'mkt.seed.chat', c, summary=f'{c.name}: {text}')
    return Response(chat_row(_chats().get(pk=pk), user))


# ---- bác sĩ trả lời ----
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def asks_view(request):
    rows = SeedAsk.objects.filter(doctor=request.user, answered_at__isnull=True).select_related('chat', 'asked_by').order_by('id')
    return Response([{'id': a.pk, 'text': a.text, 'customer': a.chat.name, 'by': _name(a.asked_by), 'at': a.created_at} for a in rows])


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('seed.answer')])
def answer_view(request, pk):
    text = str(request.data.get('answer') or '').strip()
    if not text:
        fail('Nhập câu trả lời.')
    if len(text) > 2000:
        fail('Câu trả lời dài quá 2.000 ký tự.')
    with transaction.atomic():
        a = SeedAsk.objects.select_for_update(of=('self',)).select_related('chat__user').filter(pk=pk, doctor=request.user).first()
        if a is None:
            raise NotFound('Câu hỏi này không còn.')
        if a.answered_at:
            fail('Câu này đã trả lời rồi.')
        a.answer, a.answered_at = text, timezone.now()
        a.save(update_fields=['answer', 'answered_at'])
        log(request.user, 'mkt.seed.chat', a.chat, summary=f'{a.chat.name}: {_name(request.user)} trả lời câu hỏi')
        people = [u for u in {a.asked_by, a.chat.user} if u]
        transaction.on_commit(lambda: notify_event('seed_chat', f'Bác sĩ đã trả lời câu hỏi của {a.chat.name}', body=text[:200], data={'chat_id': a.chat_id}, people=people))
    return Response({'ok': True})


# ---- có số, tạo khách ----
def clean_phone(raw):
    p = re.sub(r'\D', '', str(raw or ''))
    p = '0' + p[2:] if p.startswith('84') and len(p) == 11 else p
    if not re.fullmatch(r'0\d{9}', p):
        fail('Số điện thoại phải đủ 10 số, bắt đầu bằng 0.')
    return p


def credit(c):
    """Số đã có mà nay nhắn nick: có tính cho seeding không. Đã từng tính cho seeding thì giữ người đầu tiên."""
    if SeedLead.objects.filter(customer=c).exists() or get_setting('mkt.seed_repeat') == 'first':
        return False
    last = c.program_at or c.created_at
    return last < timezone.now() - timedelta(days=get_setting('mkt.seed_repeat_days'))


def _where(c):
    seed = getattr(c, 'seed_lead', None)
    return f'seeding, {_name(seed.user)} xin số' if seed else f'chương trình {c.program.name}' if c.program else catalog_name('source', c.source)


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def phone_view(request):
    """?phone=: số này có trong hệ thống chưa, nếu có thì khách tính cho ai."""
    c = Customer.objects.select_related('program', 'tele', 'seed_lead__user').filter(phone=clean_phone(request.query_params.get('phone')), is_deleted=False).first()
    if c is None:
        return Response({'exists': False})
    return Response({'exists': True, 'name': c.full_name, 'at': c.created_at, 'where': _where(c), 'tele': _name(c.tele), 'status': c.get_status_display(), 'credit': credit(c), 'days': get_setting('mkt.seed_repeat_days')})


def _int(raw):
    return int(raw) if str(raw or '').isdigit() else None


def _images(files):
    if len(files) > 6:
        fail('Mỗi lần tối đa 6 ảnh.')
    for f in files:
        if f.size > 15 * 1024 * 1024:
            fail('Mỗi ảnh tối đa 15 MB.')
        try:
            ImageField().run_validation(f)
        except (ValidationError, DjangoError):
            fail(f'{f.name} không phải là ảnh đọc được.')
    return files


STATUS = (('closed_at', 'chot', 'Đã chốt', 'ok'), ('arrived_at', 'den', 'Đã đến', 'wa'), ('booked_at', 'hen', 'Đã đặt lịch', 'bl'))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('seed.read')])
def leads_view(request):
    """GET ?from=&to=: khách seeding đã xin được số · POST FormData {chat, name, phone, account, post, service, program, note, images}"""
    user = request.user
    if request.method == 'POST':
        return _make(request)
    marks = {pk: x for pk, *x in R.customers(seed=True).values_list('pk', 'booked_at', 'arrived_at', 'closed_at')}
    out = []
    qs = _mine(user, SeedLead.objects.filter(customer__is_deleted=False)).select_related('customer__tele', 'account', 'post', 'user').prefetch_related('customer__services_interest')
    for x in in_period(qs, request.query_params, 'at__date')[:1000]:
        c, m = x.customer, dict(zip(('booked_at', 'arrived_at', 'closed_at'), marks.get(x.customer_id, (None,) * 3)))
        code, label, tone = next(((k, l, t) for f, k, l, t in STATUS if m[f]), ('goi', 'Tele chưa gọi' if c.status == 'chua_goi' else c.get_status_display(), ''))
        out.append({'id': x.pk, 'name': c.full_name, 'phone': c.phone, 'at': x.at, 'service': ', '.join(s.name for s in c.services_interest.all()), 'account': x.account_id, 'account_name': nick(x.account),
                    'post_title': x.post.title if x.post else '', 'user': x.user_id, 'user_name': _name(x.user), 'tele': _name(c.tele), 'state': code, 'label': label, 'tone': tone, 'is_new': x.is_new,
                    'booked': bool(m['booked_at']), 'arrived': bool(m['arrived_at']), 'closed': bool(m['closed_at'])})
    return Response(out)


def _make(request):
    user, d = request.user, request.data
    if not can(user, 'seed.work'):
        raise PermissionDenied('Bạn không tạo được khách.')
    phone, name, images = clean_phone(d.get('phone')), ' '.join(str(d.get('name') or '').split())[:200], _images(request.FILES.getlist('images'))
    if not name:
        fail('Nhập họ tên.')
    with transaction.atomic():
        chat = _lock(_int(d.get('chat')), user) if d.get('chat') else None
        if chat and chat.step == C.GOT:
            fail('Khách này đã tạo rồi.')
        a, post = _account(_int(d.get('account')), chat and chat.account_id), _post(_int(d.get('post')))
        holder = chat.user if chat and chat.user else user if user.role in ('SEEDING', 'LEAD_SEEDING') else _holder(a, user)
        program, note = Program.objects.filter(pk=_int(d.get('program')), is_active=True).first(), str(d.get('note') or '').strip()[:1000]
        c = Customer.objects.select_for_update(of=('self',)).filter(phone=phone).first()
        if c and c.is_deleted:
            fail('Số này thuộc hồ sơ đã xoá. Nhờ Quản lý khôi phục.')
        new, counted, now = c is None, True, timezone.now()
        if new:
            c = Customer.objects.create(full_name=name, phone=phone, source=a.platform, program=program, created_by=user)
            SeedLead.objects.create(customer=c, user=holder, account=a, post=post, at=c.created_at)
        else:
            counted = credit(c)
            CustomerTouch.objects.create(customer=c, program=program, source=a.platform, created_by=user)
            if counted:
                SeedLead.objects.create(customer=c, user=holder, account=a, post=post, at=now, is_new=False)
        service = Service.objects.filter(pk=_int(d.get('service'))).first()
        if service:
            c.services_interest.add(service)
        CustomerNote.objects.create(customer=c, author=user, channel='khai_thac', content=f'Nhắn vào nick {nick(a)}{f", từ bài: {post.title}" if post else ""}.{f" {note}" if note else ""}')
        for f in images:
            CustomerImage.objects.create(customer=c, image=f, image_type='tinh_trang', source='tin', uploaded_by=user, notes='Khách gửi qua tin nhắn')
        if chat:
            chat.step, chat.step_at, chat.customer, chat.remind_at, chat.account, chat.post = C.GOT, now, c, None, a, post
            chat.save()
        log(user, 'mkt.seed.lead', c, summary=f'{c.full_name}: {"khách mới" if new else "số đã có, tính cho seeding" if counted else "số đã có, ghi thêm lần nhắn"}, {nick(a)}')
        if new:
            transaction.on_commit(lambda: notify_event('lead_new', f'KH mới từ Seeding: {c.full_name}', data={'customer_id': c.id}))
        elif c.tele:
            transaction.on_commit(lambda: notify_event('customer_assigned', f'Khách {c.full_name} vừa nhắn lại qua nick', data={'customer_id': c.id}, people=[c.tele]))
    return Response({'new': new, 'counted': counted, 'where': '' if new else _where(c), 'tele': _name(c.tele)}, status=201)


# ---- báo cáo ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('seed.read')])
def report_view(request):
    """?month=&by=who|nick|group|post. Khách đến, chốt, tiền thu tính vào tháng theo đúng quy tắc chung của Marketing."""
    user, by = request.user, request.query_params.get('by') or 'nick'
    month = P.parse_month(request.query_params.get('month') or timezone.localdate().isoformat())
    end, every, money = P.next_month(month), scope(user, 'seed.read') in ('all', 'team'), scope(user, 'seed.money')
    keys = {'who': lambda x: (x.user_id, _name(x.user) or 'Chưa giao'), 'nick': lambda x: (x.account_id, nick(x.account)),
            'group': lambda x: (x.post.group_id, x.post.group.name) if x.post else (0, 'Chưa rõ từ nhóm nào'), 'post': lambda x: (x.post_id, x.post.title) if x.post else (0, 'Chưa rõ từ bài nào')}
    if by not in keys:
        fail('Cách nhóm không hợp lệ.')
    key, rows, names, total = keys[by], defaultdict(lambda: dict.fromkeys(('msg', *R.KEYS, 'pay', 'cost'), 0)), {}, dict.fromkeys(('msg', *R.KEYS, 'pay', 'cost'), 0)

    def add(k, field, n=1):
        names[k[0]] = k[1]
        rows[k[0]][field] += n
        total[field] += n
    inside = lambda day: month <= day < end
    for c in _mine(user, C.objects.select_related('account', 'post__group', 'user')).filter(created_at__date__gte=month, created_at__date__lt=end):
        add(key(c), 'msg')
    leads = {x.customer_id: x for x in _mine(user, SeedLead.objects.select_related('account', 'post__group', 'user'))}
    pays = R._payments() if money else {}
    for pk, lead_at, *marks in R.customers(seed=True).filter(pk__in=list(leads)).values_list('pk', 'lead_at', 'booked_at', 'arrived_at', 'closed_at'):
        k, lead = key(leads[pk]), R._day(lead_at)
        if inside(lead):
            add(k, 'leads')
        for f, at in zip(R.KEYS[1:], marks):
            if at and inside(R.counted_day(lead, R._day(at))):
                add(k, f)
        for day, n in pays.get(pk, ()):
            if day >= lead and inside(R.counted_day(lead, day)):
                add(k, 'pay', n)
    posts = SeedPost.objects.filter(status__in=COUNTED, date__gte=month, date__lt=end, fee__gt=0).select_related('account__owner', 'group')
    for p in posts if every else posts.filter(account__owner=user):
        add({'who': (p.account.owner_id, _name(p.account.owner) or 'Chưa giao'), 'nick': (p.account_id, nick(p.account)), 'group': (p.group_id, p.group.name), 'post': (p.pk, p.title)}[by], 'cost', p.fee)
    if not money:
        for x in (*rows.values(), total):
            x['pay'] = None
    return Response({'month': f'{month:%Y-%m}', 'money': bool(money), 'all': every, 'total': total, 'rows': sorted(({'key': k, 'name': names[k], **v} for k, v in rows.items()), key=lambda x: (-x['leads'], -x['msg'], x['name']))})
