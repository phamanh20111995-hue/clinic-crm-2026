"""Đo chất lượng: mẫu quảng cáo, bài đăng, quay dựng thiết kế, họp tuần, bài học.

- Mẫu quảng cáo kết luận theo thứ tự: chưa đủ số, đã nhàm, ra khách rẻ, mở đầu yếu, nên dừng. Mức rẻ hay đắt lấy từ kế hoạch tháng.
- Bài đăng so với mức giữa của các bài cùng kênh, cùng loại; chấm theo mục đích của bài (Cài đặt, Giai đoạn khách).
- Khách đến từ bài, mẫu nào do người tạo khách chọn; đếm qua results.customers để khớp với các màn khác. Mọi ngưỡng nằm trong Cài đặt."""
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.services import diff, log, snapshot
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import planning as P
from . import results as R
from .flow import Team, fail, need_manage
from .models import AdCreative, ContentTask, Decision, FixNote, Lesson, Program, TaskStep

T, S = ContentTask, TaskStep


def _all_only(user):
    if scope(user, 'mkt.read') not in ('all', 'team'):
        raise PermissionDenied('Bạn không xem được mục này.')


def _date(raw, what='Ngày'):
    if raw in (None, ''):
        return None
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        fail(f'{what} không hợp lệ.')


def _name(u):
    return u.display_name if u else ''


# ---- loại việc, ai làm ----
def outputs():
    """{mã loại việc: 'video' | 'anh' | 'qc' | ''}"""
    return {i.code: i.data.get('out', '') for i in catalog_items('mkt_type')}


def _doer(steps, dept, last):
    work = [s for s in steps if s.kind == S.WORK]
    own = [s for s in work if s.dept == dept] or work
    s = (own[-1] if last else own[0]) if own else None
    return (s.assignee or s.done_by) if s else None


def writer_of(t):
    return _doer(list(t.steps.all()), 'content', False)


def maker_of(t, media):
    """Người dựng (video) hoặc thiết kế (ảnh): người làm bước Làm cuối cùng của bộ phận đó."""
    return _doer(list(t.steps.all()), 'video' if media == 'video' else 'design', True)


# ---- mẫu quảng cáo ----
NUMS = {'cost': ('Đã chi', 10 ** 10), 'view': ('Hiển thị', 10 ** 10), 'click': ('Bấm', 10 ** 8), 'hook': ('Dừng xem 3 giây', 100), 'hold': ('Xem tiếp', 100), 'leads': ('SĐT', 10 ** 6)}
FIELDS = ('program', 'platform', 'month', 'angle', 'media', 'version', 'external_id', 'maker', *NUMS, 'freq', 'counted_at', 'is_off')


def _slug(text):
    s = unicodedata.normalize('NFD', text.replace('đ', 'd').replace('Đ', 'D'))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ''.join(w[0].upper() + w[1:] for w in re.sub(r'[^A-Za-z0-9]+', ' ', s).split())


def ad_name(a):
    """Tên đặt theo quy tắc: tháng, dịch vụ, góc nội dung, dạng, phiên bản."""
    p = a.program
    return f'{a.month:%y%m}_{_slug(p.service.name if p.service else p.name)}_{_slug(a.angle)}_{"Video" if a.media == a.VIDEO else "Anh"}_V{a.version}'


def ad_caps():
    """Hàm (chương trình, nền tảng) -> chi phí mỗi SĐT tối đa theo kế hoạch đang chạy, None nếu chưa có kế hoạch."""
    rows, more = P.running(P.first_of(timezone.localdate())), 1 + get_setting('mkt.cpl_over_pct') / 100
    line = {(i.program_id, x.platform): x.budget / x.leads * more for i, x, _ in rows if x.leads and x.budget}
    budget, leads = sum(x.budget for _, x, _ in rows), sum(x.leads for _, x, _ in rows)
    every = budget / leads * more if budget and leads else None
    return lambda pid, pf: line.get((pid, pf), every)


def verdict(cost, leads, media, hook, freq, cap):
    """[kết luận, màu, nên làm gì]. leads None: chưa biết ra bao nhiêu khách."""
    if not cost or cost < get_setting('mkt.ad_min_cost'):
        return ['Chưa đủ số', '', 'Chờ chi thêm mới kết luận' if cost else 'Chưa nhập số']
    if freq is not None and freq > get_setting('mkt.ad_freq'):
        return ['Đã nhàm', 'wa', 'Người xem gặp lại quá nhiều lần, làm bản mới']
    if leads and cap is None:
        return ['Chưa có mức', '', 'Chưa có kế hoạch tháng để biết khách rẻ hay đắt']
    if leads and cost / leads <= cap:
        return ['Thắng', 'ok', 'Tăng ngân sách, làm thêm bản cùng góc']
    if media == AdCreative.VIDEO and hook is not None and hook < get_setting('mkt.ad_hook'):
        return ['Mở đầu yếu', 'rd', 'Giữ nội dung, thay 3 giây đầu']
    return ['Nên dừng', 'rd', 'Khách quá đắt' if leads else 'Chưa ra khách nào']


JUDGED = ('Thắng', 'Đã nhàm', 'Mở đầu yếu', 'Nên dừng')


def _runs(user):
    """Các (chương trình, nền tảng) người này đang chạy."""
    return {(i.program_id, x.platform) for i, x, _ in P.running(P.first_of(timezone.localdate())) if x.runner_id == user.pk}


def _ad_right(user):
    sc = scope(user, 'mkt.cost')
    if sc == 'all':
        return lambda pid, pf: True
    runs = _runs(user) if sc else set()
    return lambda pid, pf: (pid, pf) in runs


def ad_rows(qs, user=None):
    ads = list(qs.select_related('program__service', 'maker', 'task'))
    got = dict(R.customers().filter(mkt_ad__in=[a.pk for a in ads]).values('mkt_ad').annotate(n=Count('pk')).values_list('mkt_ad', 'n')) if ads else {}
    cap, right = ad_caps(), _ad_right(user) if user else lambda *a: False
    out = []
    for a in ads:
        n, top, freq = a.leads if a.leads is not None else got.get(a.pk, 0), cap(a.program_id, a.platform), float(a.freq) if a.freq is not None else None
        out.append({'id': a.pk, 'name': ad_name(a), 'program': a.program_id, 'program_name': a.program.name, 'platform': a.platform, 'month': f'{a.month:%Y-%m}', 'angle': a.angle,
                    'media': a.media, 'version': a.version, 'external_id': a.external_id, 'task': a.task_id, 'link': next(iter(a.task.links.values()), '') if a.task else '', 'maker': a.maker_id,
                    'maker_name': _name(a.maker), **{k: getattr(a, k) for k in ('cost', 'view', 'click', 'hook', 'hold')}, 'freq': freq, 'typed': a.leads, 'linked': got.get(a.pk, 0), 'leads': n,
                    'cap': top, 'counted_at': a.counted_at, 'auto': a.auto, 'is_off': a.is_off, 'verdict': verdict(a.cost, n, a.media, a.hook, freq, top), 'can_edit': right(a.program_id, a.platform)})
    return sorted(out, key=lambda x: (x['is_off'], -(x['cost'] or 0), -x['id']))


def _save_ad(a, d, user):
    new, before = a.pk is None, None if a.pk is None else snapshot(a, FIELDS)
    right = _ad_right(user)
    if not new and not right(a.program_id, a.platform):
        raise PermissionDenied('Mẫu này của người khác chạy, bạn không sửa được.')
    if 'program' in d:
        p = Program.objects.filter(pk=d['program'] if isinstance(d['program'], int) else 0).first()
        if p is None or (not p.is_active and a.program_id != p.pk):
            fail('Chương trình này không còn hoặc đã ngưng.')
        a.program = p
    if 'platform' in d:
        i = next((i for i in catalog_items('mkt_platform') if i.code == d['platform']), None)
        if i is None or (not i.is_active and a.platform != i.code):
            fail('Nền tảng này không còn dùng.')
        a.platform = i.code
    if 'angle' in d:
        a.angle = ' '.join(str(d['angle'] or '').split())[:100]
    if 'media' in d:
        if d['media'] not in dict(AdCreative.MEDIA):
            fail('Chọn video hoặc ảnh.')
        a.media = d['media']
    if 'month' in d:
        a.month = P.parse_month(d['month'])
    if 'external_id' in d:
        a.external_id = str(d['external_id'] or '').strip()[:60]
    if 'maker' in d:
        if d['maker'] is not None and not User.objects.filter(pk=d['maker'] if isinstance(d['maker'], int) else 0).exists():
            fail('Người làm không còn trong hệ thống.')
        a.maker_id = d['maker']
    if not a.program_id or not a.platform or not a.angle:
        fail('Chọn chương trình, nền tảng và ghi góc nội dung.')
    if not right(a.program_id, a.platform):
        raise PermissionDenied('Bạn không chạy chương trình này trên nền tảng này.')
    if a.external_id and AdCreative.objects.filter(platform=a.platform, external_id=a.external_id).exclude(pk=a.pk).exists():
        fail('Mã quảng cáo này đã gắn cho mẫu khác.')
    if a.auto and any(k in d and d[k] != getattr(a, k) for k in ('cost', 'view', 'click')):
        fail('Chi phí, hiển thị, bấm của mẫu này cộng từ file hoặc kết nối, không sửa tay.')
    touched = False
    for k, (label, top) in NUMS.items():
        if k in d:
            v = d[k]
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= top):
                fail(f'{label} không hợp lệ.')
            touched |= v != getattr(a, k)
            setattr(a, k, v)
    if 'freq' in d:
        v = d['freq']
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1000):
            fail('Số lần gặp lại không hợp lệ.')
        touched |= v != (float(a.freq) if a.freq is not None else None)
        a.freq = v
    if a.view is not None and a.click is not None and a.click > a.view:
        fail('Số bấm nhiều hơn số hiển thị, kiểm tra lại.')
    if 'counted_at' in d and d['counted_at'] and not a.auto:
        a.counted_at = _date(d['counted_at'], 'Ngày của số')
        if a.counted_at > timezone.localdate():
            fail('Số tính tới ngày chưa tới.')
    elif touched and not a.auto:
        a.counted_at = timezone.localdate()
    if a.media == a.IMAGE:
        a.hook = a.hold = None
    if 'is_off' in d:
        a.is_off = bool(d['is_off'])
    same = AdCreative.objects.filter(program=a.program, platform=a.platform, angle=a.angle).exclude(pk=a.pk)
    if new or same.filter(version=a.version).exists():
        a.version = (same.aggregate(m=Max('version'))['m'] or 0) + 1
    try:
        with transaction.atomic():
            a.save()
    except IntegrityError:
        fail('Vừa có người thêm mẫu cùng góc. Thử lại.')
    a.refresh_from_db()
    changes = None if new else diff(before, snapshot(a, FIELDS))
    if new or changes:
        log(user, 'mkt.ad.create' if new else 'mkt.ad.edit', a, summary=ad_name(a), changes=changes)


def ad_from_task(t, user):
    """Việc loại Mẫu quảng cáo làm xong thì thành mẫu để theo dõi số. Đăng mấy kênh có quảng cáo thì mấy mẫu."""
    if outputs().get(t.type) != 'qc' or not t.program_id or t.ads.exists():
        return
    old, platforms = t.ad_parent, [i.code for i in catalog_items('mkt_platform') if i.is_active]
    codes = [c for c in t.channels if c in platforms]
    if not codes:
        run = next((x.platform for i, x, _ in P.running(P.first_of(timezone.localdate())) if i.program_id == t.program_id), None)
        codes = [old.platform if old else run or platforms[0]] if platforms else []
    media = old.media if old else 'video' if any(s.kind == S.WORK and s.dept == 'video' for s in t.steps.all()) else 'anh'
    angle = old.angle if old and old.program_id == t.program_id else t.title[:100]
    for pf in codes:
        top = AdCreative.objects.filter(program=t.program, platform=pf, angle=angle).aggregate(m=Max('version'))['m'] or 0
        a = AdCreative.objects.create(program=t.program, platform=pf, month=P.first_of(timezone.localdate()), angle=angle, media=media, version=top + 1, task=t, maker=maker_of(t, media), created_by=user)
        log(user, 'mkt.ad.create', a, summary=f'{ad_name(a)}, từ việc {t.code}')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def ads_view(request):
    """GET ?program=: các mẫu quảng cáo · POST thêm mẫu"""
    user = request.user
    _all_only(user)
    if request.method == 'POST':
        with transaction.atomic():
            a = AdCreative(created_by=user, month=P.first_of(timezone.localdate()))
            _save_ad(a, request.data, user)
        return Response(ad_rows(AdCreative.objects.filter(pk=a.pk), user)[0], status=201)
    qs, pid = AdCreative.objects.all(), request.query_params.get('program', '')
    if pid.isdigit():
        qs = qs.filter(program=pid)
    sc = scope(user, 'mkt.cost')
    return Response({'results': ad_rows(qs[:500], user), 'can_add': bool(sc), 'only': None if sc == 'all' else [f'{p}|{pf}' for p, pf in _runs(user)] if sc else []})


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def ad_view(request, pk):
    user = request.user
    _all_only(user)
    with transaction.atomic():
        a = AdCreative.objects.select_for_update().filter(pk=pk).first()
        if a is None:
            raise NotFound('Mẫu này không còn.')
        if request.method == 'DELETE':
            if not _ad_right(user)(a.program_id, a.platform):
                raise PermissionDenied('Mẫu này của người khác chạy, bạn không xoá được.')
            if a.cost or a.customers.exists():
                fail('Mẫu đã có số hoặc đã có khách, chỉ tắt được.')
            log(user, 'mkt.ad.delete', a, summary=ad_name(a))
            a.delete()
            return Response(status=204)
        _save_ad(a, request.data, user)
    return Response(ad_rows(AdCreative.objects.filter(pk=a.pk), user)[0])


# ---- bài đăng ----
RESULT = {'view': 'Lượt xem', 'react': 'Tương tác', 'msg': 'Tin nhắn', 'save': 'Lưu', 'share': 'Chia sẻ', 'comment': 'Bình luận',
          'hook': 'Dừng xem 3 giây', 'full': 'Xem hết', 'avg': 'Xem trung bình', 'len': 'Độ dài video'}
PERCENT = ('hook', 'full')
METRIC = {'view': 'Xem', 'care': 'Lưu, chia sẻ, bình luận trên 1.000 xem', 'msg': 'Tin nhắn trên 1.000 xem'}


def metric(r, by):
    """Con số để chấm một bài; chưa đủ số thì None."""
    view = r.get('view')
    if not view:
        return None
    if by == 'view':
        return view
    if by == 'msg':
        return r['msg'] / view * 1000 if r.get('msg') is not None else None
    parts = [r[k] for k in ('save', 'share', 'comment') if r.get(k) is not None]
    n = sum(parts) if parts else r.get('react')
    return None if n is None else n / view * 1000


def _posted(t):
    return timezone.localtime(t.finished_at).date() if t.finished_at else t.due


def _video_note(r):
    if r.get('hook') is None and r.get('full') is None:
        return ['Chưa nhập số', '', 'Nhập ở Các kênh, mở từng kênh']
    if r.get('hook') is not None and r['hook'] < get_setting('mkt.ad_hook'):
        return ['Mở đầu yếu', 'rd', 'Thay 3 giây đầu']
    if r.get('full') is not None and r['full'] < get_setting('mkt.video_keep'):
        return ['Tụt giữa video', 'wa', 'Cắt ngắn, đẩy ý chính lên trước']
    return ['Giữ chân tốt', 'ok', 'Làm mẫu cho video sau']


def post_rows(start=None, end=None):
    """Mỗi bài trên mỗi kênh một dòng, đã chấm. start, end theo ngày đăng của việc, tính cả hai đầu."""
    today, out = timezone.localdate(), outputs()
    since = today - timedelta(days=get_setting('mkt.post_window'))
    by = {i.code: i.data.get('by', 'view') for i in catalog_items('mkt_stage')}
    qs = T.objects.filter(status=T.DONE).exclude(type__in=[c for c, o in out.items() if o == 'qc'])
    base = qs.filter(due__gte=min(since, start)) if start else qs
    tasks = list(base.prefetch_related('steps__assignee', 'steps__done_by').order_by('-due', '-id'))
    ripe, need, good, bad = get_setting('mkt.post_days'), get_setting('mkt.post_min'), get_setting('mkt.post_good') / 100, get_setting('mkt.post_bad') / 100
    peers = defaultdict(list)
    for t in tasks:
        day = _posted(t)
        if day >= since and (today - day).days >= ripe:
            for c in t.channels:
                peers[c, t.type].append((t.pk, t.results.get(c, {})))
    got = {(p, c): n for p, c, n in R.customers().filter(mkt_post__isnull=False).values('mkt_post', 'mkt_channel').annotate(n=Count('pk')).values_list('mkt_post', 'mkt_channel', 'n')}
    rows = []
    for t in tasks:
        if (start and t.due < start) or (end and t.due > end):
            continue
        day, how, w, media = _posted(t), by.get(t.stage, 'view'), writer_of(t), out.get(t.type, '')
        m = maker_of(t, media) if media else None
        for c in t.channels:
            r = t.results.get(c, {})
            v, ratio = metric(r, how), None
            others = [x for x in (metric(pr, how) for pk, pr in peers[c, t.type] if pk != t.pk) if x is not None]
            if not r:
                note = ['Chưa nhập số', '']
            elif (today - day).days < ripe:
                note = [f'Chưa đủ {ripe} ngày', '']
            elif v is None:
                note = ['Thiếu số để chấm', '']
            elif len(others) < need or not median(others):
                note = ['Ít bài để so', '']
            else:
                ratio = v / median(others)
                note = ['Tốt', 'ok'] if ratio >= good else ['Kém', 'rd'] if ratio < bad else ['Bình thường', '']
            rows.append({'id': t.pk, 'title': t.title, 'channel': c, 'day': day, 'due': t.due, 'type': t.type, 'media': media, 'stage': t.stage, 'pillar': t.pillar, 'link': t.links.get(c, ''),
                         'writer': w.pk if w else None, 'writer_name': _name(w), 'maker': m.pk if m else None, 'maker_name': _name(m), **{k: r.get(k) for k in RESULT}, 'leads': got.get((t.pk, c), 0),
                         'by': how, 'by_name': METRIC[how], 'value': v, 'ratio': ratio, 'verdict': note, 'video': _video_note(r) if media == 'video' else None})
    return rows


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def posts_view(request):
    """?from=&to=: từng bài và điểm của bài"""
    _all_only(request.user)
    q = request.query_params
    rows = post_rows(_date(q.get('from')), _date(q.get('to')))
    return Response({'results': rows[:1000], 'more': len(rows) > 1000, 'days': get_setting('mkt.post_days'), 'good': get_setting('mkt.post_good'), 'bad': get_setting('mkt.post_bad'),
                     'can_result': can(request.user, 'mkt.create')})


# ---- quay dựng, thiết kế ----
@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def media_view(request):
    """?from=&to=: sản lượng và chất lượng của người dựng, thiết kế. Hai phần đọc riêng, không cộng chung."""
    _all_only(request.user)
    q = request.query_params
    start, end = _date(q.get('from')), _date(q.get('to'))
    rows, ads = post_rows(start, end), ad_rows(AdCreative.objects.filter(maker__isnull=False))
    ads = [a for a in ads if (not start or a['month'] >= f'{start:%Y-%m}') and (not end or a['month'] <= f'{end:%Y-%m}')]
    by = defaultdict(lambda: {'name': '', 'video': set(), 'image': set(), 'hook': [], 'full': [], 'won': 0, 'judged': 0, 'back': {}})
    for r in rows:
        if r['media']:
            x = by[r['maker'] or 0]
            x['name'] = r['maker_name'] or 'Chưa giao ai'
            x['video' if r['media'] == 'video' else 'image'].add(('t', r['id']))
            if r['media'] == 'video':
                for k in ('hook', 'full'):
                    if r[k] is not None:
                        x[k].append(r[k])
    for a in ads:
        x = by[a['maker']]
        x['name'] = a['maker_name']
        # một thiết kế chạy nhiều nền tảng chỉ tính một sản phẩm
        x['video' if a['media'] == 'video' else 'image'].add(('t', a['task']) if a['task'] else ('a', a['id']))
        if a['hook'] is not None:
            x['hook'].append(a['hook'])
        if a['verdict'][0] in JUDGED:
            x['judged'] += 1
            x['won'] += a['verdict'][0] == 'Thắng'
    ids = {pk for x in by.values() for k, pk in (*x['video'], *x['image']) if k == 't'}
    back = dict(T.objects.filter(pk__in=ids).values_list('pk', 'back_count'))
    ontime = defaultdict(lambda: [0, 0])
    for who, due, at in S.objects.filter(assignee__in=list(by), done_at__isnull=False).exclude(task__status=T.CANCELLED).values_list('assignee', 'end', 'done_at'):
        day = timezone.localtime(at).date()
        if (not start or day >= start) and (not end or day <= end):
            ontime[who][0] += 1
            ontime[who][1] += at <= due
    pv, pi, avg = get_setting('mkt.point_video'), get_setting('mkt.point_image'), lambda a: round(sum(a) / len(a)) if a else None
    people = [{'id': k, 'name': x['name'], 'video': len(x['video']), 'image': len(x['image']), 'points': len(x['video']) * pv + len(x['image']) * pi,
               'on_time': round(ontime[k][1] / ontime[k][0] * 100) if ontime[k][0] else None, 'back': sum(back.get(pk, 0) for t, pk in (*x['video'], *x['image']) if t == 't'),
               'hook': avg(x['hook']), 'full': avg(x['full']), 'won': x['won'], 'judged': x['judged']} for k, x in by.items()]
    videos = sorted((r for r in rows if r['media'] == 'video'), key=lambda r: (-(r['full'] if r['full'] is not None else -1), -(r['view'] or 0)))
    return Response({'people': sorted(people, key=lambda x: (-x['points'], x['name'])), 'videos': videos[:300], 'point_video': pv, 'point_image': pi, 'hook_min': get_setting('mkt.ad_hook')})


# ---- họp tuần, bài học ----
def decision_row(x, user):
    return {'id': x.pk, 'text': x.text, 'user': x.user_id, 'user_name': _name(x.user), 'due': x.due, 'done': bool(x.done_at), 'done_at': x.done_at,
            'late': not x.done_at and x.due < timezone.localdate(), 'can_done': x.user_id == user.pk or can(user, 'mkt.manage'), 'can_edit': can(user, 'mkt.manage')}


def lesson_row(x):
    return {'id': x.pk, 'text': x.text, 'source': x.program.name if x.program else x.source, 'program': x.program_id, 'by': _name(x.created_by), 'at': x.created_at}


def my_decisions(user):
    return Decision.objects.filter(user=user, done_at__isnull=True).select_related('user')


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def meeting_view(request):
    """?week=: ngày cuối của 7 ngày cần xem, mặc định hôm qua vì chi phí hôm nay chưa nhập. So với 7 ngày liền trước."""
    from .report_views import spent
    user, today = request.user, timezone.localdate()
    _all_only(user)
    yesterday = today - timedelta(days=1)
    last = min(_date(request.query_params.get('week')) or yesterday, yesterday)
    first = last - timedelta(days=6)
    book, week = R.Book(), timedelta(days=7)

    def numbers(a, b):
        end = b + timedelta(days=1)
        n = book.sum(a, end, lambda pid, pf, s, d: 0 if pid else None).get(0, dict.fromkeys(R.ALL, 0))
        c = spent(a, end, lambda *k: 0)[0]
        return {'cost': c['cost'], 'msg': c['msg'], 'leads': n['leads'], 'booked': n['booked'], 'cpl': c['cost'] / n['leads'] if n['leads'] else None}
    month = P.first_of(today)
    got, money, lines = R.tally(month, book)[0], spent(month, P.next_month(month), lambda pid, pf, s, d: (pid, pf)), []
    for i, x, _ in P.running(month):
        h = R.health(x.budget, x.leads, money[i.program_id, x.platform]['cost'], got.get((i.program_id, x.platform), {}).get('leads', 0),
                     max(d for d in (month, x.start, i.program.start) if d), i.program.end, month)
        if h and h['level'] == 'rd':
            lines.append({'program': i.program_id, 'name': f'{i.program.name}, {catalog_name("mkt_platform", x.platform)}', 'text': h['text']})
    late = Counter(S.objects.filter(task__status__in=T.OPEN, order=F('task__current'), end__lt=timezone.now()).values_list('name', flat=True))
    ads = [{'id': a['id'], 'angle': f'{a["angle"]}, bản {a["version"]}', 'verdict': a['verdict']} for a in ad_rows(AdCreative.objects.filter(is_off=False)) if a['verdict'][0] in JUDGED]
    done_from = timezone.now() - week
    decisions = Decision.objects.select_related('user')
    errors = Counter(FixNote.objects.filter(created_at__gte=timezone.now() - timedelta(days=30)).values_list('error', flat=True))
    return Response({
        'start': first, 'end': last, 'prev_start': first - week, 'prev_end': last - week, 'latest': last == yesterday, 'now': numbers(first, last), 'prev': numbers(first - week, last - week),
        'programs': lines, 'ads': ads[:10], 'late': {'n': sum(late.values()), 'step': late.most_common(1)[0][0]} if late else None,
        'decisions': [decision_row(x, user) for x in (*decisions.filter(done_at__isnull=True), *decisions.filter(done_at__gte=done_from).order_by('-done_at'))],
        'lessons': [lesson_row(x) for x in Lesson.objects.select_related('program', 'created_by')[:100]],
        'errors': [{'name': catalog_name('mkt_error', k), 'n': n} for k, n in errors.most_common()], 'can_edit': can(user, 'mkt.manage')})


def _save_decision(x, d, user):
    if 'text' in d:
        x.text = ' '.join(str(d['text'] or '').split())[:300]
    if 'due' in d:
        x.due = _date(d['due'], 'Hạn làm')
    old = x.user_id
    if 'user' in d:
        x.user_id = d['user'] if isinstance(d['user'], int) and Team().anywhere(d['user']) else None
    if not x.text or not x.due or not x.user_id:
        fail('Ghi việc cần làm, người làm thuộc Marketing và hạn.')
    x.save()
    if x.user_id not in (old, user.pk):
        who = User.objects.get(pk=x.user_id)
        transaction.on_commit(lambda: notify_event('mkt_decision', 'Bạn có việc từ họp tuần', body=f'{x.text}, trước {x.due:%d/%m}', data={'decision_id': x.pk}, people=[who]))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def decisions_view(request):
    """GET: việc họp tuần của tôi chưa xong · POST {text, user, due}"""
    user = request.user
    if request.method == 'GET':
        return Response([decision_row(x, user) for x in my_decisions(user)])
    need_manage(user)
    with transaction.atomic():
        x = Decision(created_by=user)
        _save_decision(x, {'text': '', 'user': None, 'due': None, **request.data}, user)
        log(user, 'mkt.decision.create', x, summary=x.text)
    return Response(decision_row(Decision.objects.select_related('user').get(pk=x.pk), user), status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def decision_view(request, pk):
    """PATCH {done} người làm hoặc Lead · {text, user, due} Lead"""
    user, d = request.user, request.data
    with transaction.atomic():
        x = Decision.objects.select_for_update().filter(pk=pk).first()
        if x is None:
            raise NotFound('Việc này không còn.')
        if request.method == 'DELETE':
            need_manage(user)
            log(user, 'mkt.decision.delete', x, summary=x.text)
            x.delete()
            return Response(status=204)
        if set(d) - {'done'}:
            need_manage(user)
            _save_decision(x, d, user)
            log(user, 'mkt.decision.edit', x, summary=x.text)
        if 'done' in d:
            if x.user_id != user.pk:
                need_manage(user)
            x.done_at = timezone.now() if d['done'] else None
            x.save(update_fields=['done_at'])
            log(user, 'mkt.decision.done', x, summary=f'{"Xong" if d["done"] else "Mở lại"}: {x.text}')
    return Response(decision_row(Decision.objects.select_related('user').get(pk=pk), user))


def _save_lesson(x, d):
    if 'text' in d:
        x.text = str(d['text'] or '').strip()[:1000]
    if 'program' in d:
        x.program = Program.objects.filter(pk=d['program']).first() if isinstance(d['program'], int) else None
    if 'source' in d:
        x.source = ' '.join(str(d['source'] or '').split())[:100]
    if not x.text:
        fail('Ghi bài học.')
    x.save()


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def lessons_view(request):
    need_manage(request.user)
    x = Lesson(created_by=request.user)
    _save_lesson(x, {'text': '', **request.data})
    log(request.user, 'mkt.lesson.create', x, summary=x.text[:200])
    return Response(lesson_row(x), status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def lesson_view(request, pk):
    need_manage(request.user)
    x = Lesson.objects.select_related('program', 'created_by').filter(pk=pk).first()
    if x is None:
        raise NotFound('Bài học này không còn.')
    if request.method == 'DELETE':
        log(request.user, 'mkt.lesson.delete', x, summary=x.text[:200])
        x.delete()
        return Response(status=204)
    _save_lesson(x, request.data)
    log(request.user, 'mkt.lesson.edit', x, summary=x.text[:200])
    return Response(lesson_row(x))


# ---- khách đến từ bài, mẫu nào ----
def origins():
    """Ô chọn khi tạo khách: mẫu đang chạy và bài đăng gần đây, kèm nguồn khách tương ứng."""
    pf = defaultdict(list)
    for s, p in R.source_map().items():
        pf[p].append(s)
    ch = {i.code: i.data.get('sources', []) for i in catalog_items('mkt_channel')}
    out = [{'key': f'ad:{a.pk}', 'name': f'{a.angle}, bản {a.version}', 'program': a.program_id, 'sources': pf[a.platform]}
           for a in AdCreative.objects.filter(is_off=False, program__is_active=True)[:200]]
    quiet = [c for c, o in outputs().items() if o == 'qc']
    for t in T.objects.filter(status=T.DONE).exclude(type__in=quiet).order_by('-finished_at')[:60]:
        out += [{'key': f'post:{t.pk}:{c}', 'name': f'{t.title} ({t.due:%d/%m}, {catalog_name("mkt_channel", c)})', 'program': None, 'sources': ch.get(c, [])} for c in t.channels]
    return out


def origin_of(c):
    if c.mkt_ad_id:
        return {'key': f'ad:{c.mkt_ad_id}', 'name': f'Mẫu quảng cáo {c.mkt_ad}'}
    if c.mkt_post_id:
        return {'key': f'post:{c.mkt_post_id}:{c.mkt_channel}', 'name': f'Bài {c.mkt_post.title}' + (f', {catalog_name("mkt_channel", c.mkt_channel)}' if c.mkt_channel else '')}
    return {'key': '', 'name': ''}


def parse_origin(key):
    """'ad:5' hoặc 'post:12:fb' -> các ô của khách. ValueError nếu sai."""
    none = {'mkt_ad': None, 'mkt_post': None, 'mkt_channel': ''}
    if not key:
        return none
    kind, pk, *rest = str(key).split(':')
    if kind == 'ad' and pk.isdigit():
        a = AdCreative.objects.filter(pk=pk).first()
        if a:
            return {**none, 'mkt_ad': a}
    if kind == 'post' and pk.isdigit() and rest:
        t = T.objects.filter(pk=pk, status=T.DONE).first()
        if t and rest[0] in t.channels:
            return {**none, 'mkt_post': t, 'mkt_channel': rest[0]}
    raise ValueError('Bài hoặc mẫu quảng cáo này không còn.')
