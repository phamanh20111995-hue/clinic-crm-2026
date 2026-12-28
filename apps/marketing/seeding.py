"""Seeding: bài đăng ở nhóm, diễn đàn. Soạn -> Lead duyệt -> nhóm duyệt -> đang hiện -> kết thúc; bị gỡ thì ghi lý do."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import DateField

from apps.accounts.models import User
from apps.audit.services import diff, log
from apps.cauhinh.codes import next_code
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can, users_with_q
from apps.quyen.views import needs

from .assets import clean_url
from .flow import fail
from .models import ContentTask, Program, SeedAccount, SeedChat, SeedGroup, SeedLead, SeedPost

P = SeedPost
COUNTED = (P.LIVE, P.DONE)                         # bài đã lên nhóm
HOLD = (P.REVIEW, P.WAIT, P.LIVE, P.DONE)          # bài giữ chỗ trong nhóm, tính khoảng cách


def gap_of(g):
    return get_setting('mkt.seed_gap') if g.gap_days is None else g.gap_days


def block(g, day, is_reply=False, skip=None):
    """Vì sao chưa đăng nhóm này vào ngày đó được; rỗng là được."""
    if not g.is_active:
        return 'Nhóm này đã ngừng dùng.'
    if is_reply:
        return ''
    if not g.allow_ads:
        return 'Nhóm không cho quảng cáo. Chỉ trả lời khi có người hỏi.'
    gap = gap_of(g)
    near = P.objects.filter(group=g, is_reply=False, status__in=HOLD, date__gt=day - timedelta(days=gap), date__lt=day + timedelta(days=gap)).exclude(pk=skip).order_by('-date').first() if gap else None
    return f'Nhóm này có bài ngày {near.date:%d/%m}, hai bài phải cách nhau ít nhất {gap} ngày. Từ {near.date + timedelta(days=gap):%d/%m} đăng được.' if near else ''


def approvers():
    """Lead Seeding duyệt; chưa có Lead Seeding thì mọi người đang có quyền duyệt."""
    have = list(User.objects.filter(users_with_q('seed.manage'), is_active=True))
    return [u for u in have if u.role == 'LEAD_SEEDING'] or have


def _name(u):
    return u.display_name if u else ''


def post_row(p, user):
    manage, seed = can(user, 'seed.manage'), can(user, 'seed.work')
    e = p.expense if p.expense and not p.expense.is_deleted else None
    return {'id': p.pk, 'code': p.code, 'title': p.title, 'text': p.text, 'group': p.group_id, 'group_name': p.group.name, 'platform': p.group.platform, 'account': p.account_id, 'account_name': p.account.name,
            'program': p.program_id, 'program_name': p.program.name if p.program else '', 'task': p.task_id, 'task_title': p.task.title if p.task else '', 'is_reply': p.is_reply, 'date': p.date, 'status': p.status,
            'note': p.note, 'link': p.link, 'comments': p.comments, 'messages': p.n_chats, 'leads': p.n_leads, 'fee': p.fee, 'by': _name(p.created_by), 'approved_by': _name(p.approved_by),
            'expense': {'code': e.code, 'status': e.status, 'label': e.get_status_display()} if e else None,
            'can_edit': seed, 'can_next': seed and p.status in P.OPEN and (p.status != P.REVIEW or manage), 'can_reopen': manage and p.status in (P.DONE, P.GONE)}


def _posts():
    return P.objects.annotate(n_chats=Count('chats', distinct=True), n_leads=Count('seed_leads', distinct=True)).select_related('group', 'account', 'program', 'task', 'expense', 'created_by', 'approved_by')


def group_rows():
    today = timezone.localdate()
    on = Q(posts__status__in=COUNTED)
    out, got = [], dict(SeedLead.objects.filter(post__isnull=False).order_by().values_list('post__group').annotate(n=Count('pk')))
    for g in SeedGroup.objects.annotate(n=Count('posts', filter=on), total=Count('posts'), last=Max('posts__date', filter=on & Q(posts__is_reply=False))):
        left = max(0, gap_of(g) - (today - g.last).days) if g.last else 0
        out.append({'id': g.pk, 'name': g.name, 'platform': g.platform, 'link': g.link, 'members': g.members, 'rule': g.rule, 'allow_ads': g.allow_ads, 'fee': g.fee, 'gap_days': g.gap_days, 'gap': gap_of(g),
                    'is_active': g.is_active, 'posts': g.n, 'used': g.total, 'leads': got.get(g.pk, 0), 'last': g.last, 'left': left})
    return out


def account_rows():
    leads, open_ = (dict(q.order_by().values_list('account').annotate(n=Count('pk'))) for q in (SeedLead.objects.all(), SeedChat.objects.filter(step__in=SeedChat.OPEN)))
    return [{'id': a.pk, 'name': a.name, 'platform': a.platform, 'platform_name': catalog_name('source', a.platform), 'owner': a.owner_id, 'owner_name': _name(a.owner), 'leads': leads.get(a.pk, 0), 'open': open_.get(a.pk, 0), 'kind': a.kind, 'kind_name': a.get_kind_display(), 'link': a.link, 'is_active': a.is_active, 'posts': a.n, 'used': a.total + leads.get(a.pk, 0) + open_.get(a.pk, 0)}
            for a in SeedAccount.objects.select_related('owner').annotate(n=Count('posts', filter=Q(posts__status__in=COUNTED)), total=Count('posts'))]


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('seed.read')])
def seeding_view(request):
    """?from=&to= theo ngày đăng, bài chưa xong luôn trả về. Thẻ số chỉ tính bài đã lên nhóm trong khoảng xem."""
    user = request.user
    base = _posts()
    counted = in_period(base.filter(status__in=COUNTED), request.query_params, 'date').order_by()
    fee, days = counted.aggregate(c=Sum('fee'))['c'] or 0, lambda q, f: in_period(q, request.query_params, f'{f}__date').count()
    return Response({
        'posts': [post_row(p, user) for p in in_period(base, request.query_params, 'date', keep=Q(status__in=P.OPEN))[:1000]],
        'groups': group_rows(), 'accounts': account_rows(), 'account_kinds': [{'code': c, 'name': n} for c, n in SeedAccount.KIND],
        'stats': {'live': P.objects.filter(status=P.LIVE).count(), 'messages': days(SeedChat.objects.all(), 'created_at'), 'leads': days(SeedLead.objects.all(), 'at'), 'fee': fee},
        'sources': [{'id': x.pk, 'title': x.title, 'program': x.program_id} for x in ContentTask.objects.filter(status=ContentTask.DONE).order_by('-finished_at')[:50]],
        'gap': get_setting('mkt.seed_gap'), 'can_edit': can(user, 'seed.work'), 'manage': can(user, 'seed.manage'), 'need_approve': get_setting('mkt.seed_approve'),
    })


# ---- bài ----
def _int(v, what, hi=10 ** 9):
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= hi:
        fail(f'{what} phải là số từ 0 trở lên.')
    return v


def _pick(model, pk, what, keep=None):
    x = model.objects.filter(pk=pk).first() if isinstance(pk, int) and not isinstance(pk, bool) else None
    if x is None or (not x.is_active and x.pk != keep):
        fail(f'Chọn {what}.')
    return x


def _fill(p, d):
    new = p.pk is None
    if new or 'title' in d:
        p.title = ' '.join(str(d.get('title') or '').split())[:200]
        if not p.title:
            fail('Nhập tên bài.')
    if 'text' in d:
        p.text = str(d.get('text') or '').strip()[:5000]
    if new or 'group' in d:
        old = p.group_id
        p.group = _pick(SeedGroup, d.get('group'), 'nhóm', old)
        if p.group_id != old and 'fee' not in d:
            p.fee = p.group.fee
    if new or 'account' in d:
        p.account = _pick(SeedAccount, d.get('account'), 'tài khoản đăng', p.account_id)
    if 'program' in d:
        p.program = Program.objects.filter(pk=d.get('program')).first() if d.get('program') else None
    if 'task' in d:
        p.task = ContentTask.objects.filter(pk=d.get('task'), status=ContentTask.DONE).first() if d.get('task') else None
    if 'is_reply' in d:
        p.is_reply = d.get('is_reply') is True
    if 'fee' in d:
        p.fee = _int(d.get('fee'), 'Phí', 10 ** 11)
    if new or 'date' in d:
        try:
            day = DateField().run_validation(d.get('date'))
        except ValidationError:
            fail('Chọn ngày đăng.')
        if day != p.date and day < timezone.localdate():
            fail('Ngày đăng đã qua.')
        p.date = day


FIELDS = {'Tên bài': 'title', 'Ngày đăng': 'date', 'Phí': 'fee', 'Trả lời câu hỏi': 'is_reply'}


def _snap(p):
    return {**{k: str(getattr(p, f)) for k, f in FIELDS.items()}, 'Nhóm': p.group.name, 'Đăng bằng': p.account.name, 'Chương trình': p.program.name if p.program else None}


def _tell(p, title, people, by, body=''):
    people = [u for u in people if u and u.pk != by.pk]
    transaction.on_commit(lambda: notify_event('mkt_seed', title, body=body or f'{p.title}, {p.group.name}', data={'seed_id': p.pk}, people=people))


def _send(p, user):
    why = block(p.group, p.date, p.is_reply, p.pk)
    if why:
        fail(why)
    if not get_setting('mkt.seed_approve'):
        p.status, p.note = P.WAIT, ''
        return 'Gửi nhóm duyệt'
    p.status, p.note = P.REVIEW, ''
    _tell(p, 'Bài seeding chờ bạn duyệt', approvers(), user)
    return 'Gửi Lead duyệt'


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def posts_view(request):
    """{title, text, group, account, program, task, is_reply, date, fee, send: gửi duyệt luôn}"""
    user = request.user
    with transaction.atomic():
        p = P(created_by=user)
        _fill(p, request.data)
        p.code = next_code('mkt_seed')
        p.save()
        log(user, 'mkt.seed.create', p, summary=p.title)
        if request.data.get('send') is True:
            what = _send(p, user)
            p.save()
            log(user, 'mkt.seed.step', p, summary=f'{p.title}: {what.lower()}')
    return Response(post_row(_posts().get(pk=p.pk), user), status=201)


def _lock(pk):
    p = P.objects.select_for_update().filter(pk=pk).first()
    if p is None:
        raise NotFound('Bài này không còn.')
    return p


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def post_view(request, pk):
    user = request.user
    with transaction.atomic():
        p = _lock(pk)
        if request.method == 'DELETE':
            if p.status != P.DRAFT:
                fail('Chỉ xoá được bài đang soạn.')
            log(user, 'mkt.seed.delete', p, summary=p.title)
            p.delete()
            return Response(status=204)
        if p.status not in (P.DRAFT, P.REVIEW, P.WAIT):
            fail('Bài đã lên nhóm nên không sửa được nội dung.')
        if p.status != P.DRAFT and not can(user, 'seed.manage'):
            fail('Bài đang chờ duyệt. Nhờ Lead trả lại rồi sửa.')
        was = _snap(p)
        _fill(p, request.data)
        if p.status != P.DRAFT:
            why = block(p.group, p.date, p.is_reply, p.pk)
            if why:
                fail(why)
        p.save()
        changes = diff(was, _snap(p))
        if changes:
            log(user, 'mkt.seed.edit', p, summary=p.title, changes=changes)
    return Response(post_row(_posts().get(pk=pk), user))


def _results(p, d):
    for k, label in (('comments', 'Bình luận'),):
        if k in d:
            setattr(p, k, _int(d[k], label))


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def post_action(request, pk, action):
    """send · approve · back {note} · live {link, date} · result {comments} · end {như result} · gone {note} · reopen · expense {amount}.
    status: trạng thái đang nhìn thấy, chống hai người cùng bấm."""
    user, d = request.user, request.data
    manage = can(user, 'seed.manage')
    with transaction.atomic():
        p = _lock(pk)
        if d.get('status') and d['status'] != p.status:
            fail(f'Bài đã sang bước "{p.get_status_display()}". Tải lại để xem.')
        need = {'send': (P.DRAFT,), 'approve': (P.REVIEW,), 'back': (P.REVIEW, P.WAIT), 'live': (P.WAIT,), 'result': COUNTED, 'end': (P.LIVE,), 'gone': (P.WAIT, P.LIVE),
                'reopen': (P.DONE, P.GONE), 'expense': (P.WAIT, P.LIVE, P.DONE)}
        if action not in need:
            raise NotFound('Không có thao tác này.')
        if p.status not in need[action]:
            fail(f'Bài đang ở bước "{p.get_status_display()}", không làm việc này được.')
        if action in ('approve', 'reopen') or (action == 'back' and p.status == P.REVIEW):
            if not manage:
                raise PermissionDenied('Lead Seeding duyệt bước này.')
        note, text = str(d.get('note') or '').strip()[:300], ''
        if action == 'send':
            text = _send(p, user)
        elif action == 'approve':
            why = block(p.group, p.date, p.is_reply, p.pk)
            if why:
                fail(why)
            p.status, p.approved_by, text = P.WAIT, user, 'Duyệt'
            _tell(p, 'Bài seeding đã được duyệt', [p.created_by], user)
        elif action == 'back':
            if not note:
                fail('Ghi cần sửa gì.')
            p.status, p.note, text = P.DRAFT, note, 'Trả lại'
            _tell(p, 'Bài seeding bị trả lại', [p.created_by], user, body=f'{p.title}. {note}')
        elif action == 'live':
            p.link = clean_url(d.get('link'), 'Link bài')
            if not p.link:
                fail('Dán link bài đã lên nhóm.')
            try:
                p.date = DateField().run_validation(d['date']) if d.get('date') else timezone.localdate()
            except ValidationError:
                fail('Ngày lên nhóm không hợp lệ.')
            if p.date > timezone.localdate():
                fail('Ngày lên nhóm chưa tới.')
            p.status, text = P.LIVE, 'Đã lên nhóm'
        elif action == 'result':
            _results(p, d)
            text = 'Nhập kết quả'
        elif action == 'end':
            _results(p, d)
            p.status, text = P.DONE, 'Kết thúc'
        elif action == 'gone':
            if not note:
                fail('Ghi lý do bị gỡ hoặc từ chối.')
            p.status, p.note, text = P.GONE, note, 'Bị gỡ, từ chối'
        elif action == 'reopen':
            p.status, p.note, text = (P.LIVE, '', 'Mở lại, đang hiện') if p.status == P.DONE else (P.DRAFT, '', 'Mở lại, soạn tiếp')
        elif action == 'expense':
            p.expense, text = _pay(p, d, user), 'Tạo đề xuất chi phí nhóm'
        p.save()
        log(user, 'mkt.seed.step', p, summary=f'{p.title}: {text.lower()}', reason=note)
    return Response(post_row(_posts().get(pk=pk), user))


def open_expense(e):
    """Đề xuất còn hiệu lực thì không tạo thêm; bị từ chối hoặc đã xoá thì tạo lại được."""
    return e is not None and not e.is_deleted and e.status != 'tu_choi'


def expense_category():
    have = {i.code for i in catalog_items('expense') if i.is_active}
    code = next((c for c in get_setting('mkt.expense_other') if c in have), None)
    if code is None:
        fail('Chưa chọn loại chi nào là chi phí khác của Marketing. Đặt ở Cài đặt, Marketing, Nền tảng, kế hoạch, chi phí.')
    return code


def _pay(p, d, user):
    from apps.contracts.expense_api import create_expense
    if open_expense(p.expense):
        fail(f'Đã có đề xuất chi {p.expense.code} cho bài này.')
    p.fee = _int(d.get('amount', p.fee), 'Số tiền', 10 ** 11)
    if not p.fee:
        fail('Nhập số tiền.')
    return create_expense(user, p.fee, f'Phí nhóm seeding: {p.group.name}', expense_category(), program=p.program, clinic_id=p.program.clinic_id if p.program else None, reason=f'{p.code} {p.title}')


NO_NICK = ('walkin', 'gioi_thieu', 'khac')          # nguồn khách không phải là mạng xã hội


def workers():
    """Người phụ trách nick, trả lời khách được."""
    return User.objects.filter(users_with_q('seed.work') | Q(role='CHU_DN'), is_active=True).order_by('first_name', 'pk')


# ---- danh sách nhóm, tài khoản ----
LISTS = {'groups': SeedGroup, 'accounts': SeedAccount}


def _list_guard(kind, user):
    if kind not in LISTS:
        raise NotFound('Không có danh sách này.')
    if kind == 'accounts' and not can(user, 'seed.manage'):
        raise PermissionDenied('Tài khoản đăng do Lead Seeding quản lý.')


def _fill_item(x, d):
    model, new = type(x), x.pk is None
    if new or 'name' in d:
        x.name = ' '.join(str(d.get('name') or '').split())[:150 if model is SeedGroup else 100]
        if not x.name:
            fail('Nhập tên.')
        if model is SeedGroup and model.objects.filter(name__iexact=x.name).exclude(pk=x.pk).exists():
            fail(f'Đã có "{x.name}".')
    if 'link' in d:
        x.link = clean_url(d.get('link'))
    if 'is_active' in d:
        x.is_active = d.get('is_active') is True
    if model is SeedAccount:
        if new or 'kind' in d:
            if d.get('kind') not in dict(SeedAccount.KIND):
                fail('Chọn loại tài khoản.')
            x.kind = d['kind']
        if new or 'platform' in d:
            if not any(i.code == d.get('platform') and i.code not in NO_NICK and (i.is_active or x.platform == i.code) for i in catalog_items('source')):
                fail('Chọn nền tảng.')
            x.platform = d['platform']
        if SeedAccount.objects.filter(name__iexact=x.name, platform=x.platform).exclude(pk=x.pk).exists():
            fail(f'Đã có nick "{x.name}" trên {catalog_name("source", x.platform)}.')
        if 'owner' in d:
            u = workers().filter(pk=d['owner']).first() if isinstance(d['owner'], int) else None
            if d['owner'] and u is None:
                fail('Người phụ trách phải là người đang làm Seeding.')
            x.owner = u
        return
    if new or 'platform' in d:
        if not any(i.code == d.get('platform') and (i.is_active or x.platform == i.code) for i in catalog_items('mkt_seed_place')):
            fail('Chọn nơi đăng.')
        x.platform = d['platform']
    if 'rule' in d:
        x.rule = str(d.get('rule') or '').strip()[:300]
    if 'allow_ads' in d:
        x.allow_ads = d.get('allow_ads') is True
    if 'fee' in d:
        x.fee = _int(d['fee'], 'Phí mỗi bài', 10 ** 11)
    for k, label, hi in (('members', 'Số thành viên', 2 * 10 ** 9), ('gap_days', 'Số ngày cách nhau', 365)):
        if k in d:
            setattr(x, k, None if d[k] is None else _int(d[k], label, hi))


def _item_snap(x):
    if isinstance(x, SeedAccount):
        return {'Tên': x.name, 'Nền tảng': catalog_name('source', x.platform), 'Người phụ trách': _name(x.owner), 'Loại': x.get_kind_display(), 'Link': x.link, 'Đang dùng': x.is_active}
    return {'Tên': x.name, 'Nơi đăng': catalog_name('mkt_seed_place', x.platform), 'Link': x.link, 'Thành viên': x.members, 'Quy định': x.rule, 'Cho quảng cáo': x.allow_ads, 'Phí mỗi bài': x.fee, 'Cách nhau': x.gap_days, 'Đang dùng': x.is_active}


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def lists_view(request, kind):
    _list_guard(kind, request.user)
    with transaction.atomic():
        x = LISTS[kind]()
        _fill_item(x, request.data)
        x.save()
        log(request.user, 'mkt.seed.list', x, summary=f'Thêm {"nhóm" if kind == "groups" else "tài khoản"} {x.name}')
    return Response({'id': x.pk}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('seed.work')])
def list_item(request, kind, pk):
    _list_guard(kind, request.user)
    with transaction.atomic():
        x = LISTS[kind].objects.select_for_update().filter(pk=pk).first()
        if x is None:
            raise NotFound('Mục này không còn.')
        if request.method == 'DELETE':
            if x.posts.exists() or (kind == 'accounts' and (x.chats.exists() or x.leads.exists())):
                fail('Đã có bài đăng hoặc khách nhắn nên không xoá được. Hãy ngừng dùng.')
            log(request.user, 'mkt.seed.list', x, summary=f'Xoá {x.name}')
            x.delete()
            return Response(status=204)
        was, owner = _item_snap(x), getattr(x, 'owner_id', None)
        _fill_item(x, request.data)
        x.save()
        if kind == 'accounts' and owner != x.owner_id:           # khách đang nói chuyện theo người mới, khách đã có số vẫn của người cũ
            SeedChat.objects.filter(account=x, step__in=SeedChat.OPEN).update(user=x.owner)
        changes = diff(was, _item_snap(x))
        if changes:
            log(request.user, 'mkt.seed.list', x, summary=f'Sửa {x.name}', changes=changes)
    return Response({'id': x.pk})
