"""Số bài đăng: nhập từ file của từng kênh hoặc tự lấy qua kết nối, cùng đi qua một cửa là write().

Nhận bài: nhớ lần trước > đúng link > đúng tên và ngày > gần giống (người chọn). Ô nào nguồn không có thì số nhập tay giữ nguyên."""
import json
import re
from datetime import date, timedelta
from difflib import SequenceMatcher
from urllib.parse import unquote, urlsplit

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.codes import next_code
from apps.cauhinh.services import catalog_items, catalog_name
from apps.quyen.services import can
from apps.quyen.views import needs

from . import importer as I
from .campaigns import plain
from .flow import fail
from .models import ContentTask, PostBatch, PostMatch, TaskStep
from .quality import outputs

T = ContentTask
MAX = 3000
FIELDS = {
    'title': ('Tên bài, nội dung', True, ('tieu de', 'title', 'video title', 'ten video', 'mo ta', 'description', 'noi dung', 'caption', 'post', 'bai viet')),
    'date': ('Ngày đăng', True, ('thoi gian dang', 'thoi gian dang bai', 'thoi diem dang', 'publish time', 'post time', 'ngay dang', 'posted date', 'thoi gian', 'date', 'ngay')),
    'link': ('Link bài', False, ('lien ket vinh vien', 'permalink', 'video link', 'lien ket video', 'lien ket', 'link', 'url')),
    'id': ('Mã bài', False, ('id bai viet', 'post id', 'id tai san video', 'video id', 'id')),
    'view': ('Lượt xem', False, ('luot xem', 'views', 'total views', 'tong so luot xem', 'tong luot xem', 'video views', 'so luot xem', 'nguoi tiep can', 'so nguoi tiep can', 'reach', 'luot hien thi', 'impressions')),
    'like': ('Thích, cảm xúc', False, ('cam xuc', 'reactions', 'likes', 'total likes', 'luot thich', 'tong luot thich', 'tong so luot thich', 'thich')),
    'comment': ('Bình luận', False, ('binh luan', 'comments', 'total comments', 'tong binh luan', 'tong so binh luan', 'luot binh luan')),
    'share': ('Chia sẻ', False, ('luot chia se', 'chia se', 'shares', 'total shares', 'tong luot chia se', 'tong so luot chia se')),
    'save': ('Lưu', False, ('luot luu', 'saves', 'total saves', 'so luot luu', 'luu', 'add to favorites')),
    'react': ('Tổng tương tác', False, ('cam xuc, binh luan va luot chia se', 'cam xuc, binh luan va chia se', 'reactions, comments and shares', 'tong tuong tac', 'engagement', 'interactions', 'luot tuong tac', 'tuong tac')),
    'msg': ('Tin nhắn', False, ('tin nhan', 'messages', 'messaging conversations started', 'luot bat dau cuoc tro chuyen')),
    'avg': ('Xem trung bình (giây)', False, ('so giay xem trung binh', 'average seconds viewed', 'average watch time', 'thoi gian xem trung binh')),
    'full': ('Xem hết (%)', False, ('ty le xem het', 'watched full video', 'da xem toan bo video')),
}
NUMS = ('view', 'like', 'comment', 'share', 'save', 'react', 'msg', 'avg', 'full')
KEEP = ('view', 'react', 'msg', 'save', 'share', 'comment', 'hook', 'full', 'avg', 'len')
MONTHS = {m: n for n, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}


def channel_of(code):
    i = next((i for i in catalog_items('mkt_channel') if i.code == code), None)
    return i or fail('Chọn kênh.')


# ---- hiểu từng ô ----
def _ymd(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def days_of(cells, end, known=()):
    """Cột ngày -> danh sách ngày. 03/12/2026 có thể là 3 tháng 12 hoặc 12 tháng 3 (Meta ghi tháng trước): thử cả hai trên cả cột, lấy cách đọc hợp với ngày các bài đã đăng."""
    def read(v, month_first):
        if isinstance(v, float):
            return I.day(v)
        s = str(v or '').strip()
        m = re.match(r'(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})', s)
        if m:
            a, b, y = (int(x) for x in m.groups())
            return _ymd(y, a, b) if month_first else _ymd(y, b, a)
        m = re.match(r'(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})', s)
        if m:
            return _ymd(*(int(x) for x in m.groups()))
        p = plain(s)
        m = re.match(r'(\d{1,2}) (?:thang|thg) (\d{1,2})(?:,? (?:nam )?(\d{4}))?', p)
        if m:
            d, mo, y = int(m[1]), int(m[2]), m[3]
        else:
            m = re.match(r'([a-z]{3})[a-z]*\.? (\d{1,2})(?:,? (\d{4}))?', p)
            if not m or m[1] not in MONTHS:
                return None
            d, mo, y = int(m[2]), MONTHS[m[1]], m[3]
        out = _ymd(int(y) if y else end.year, mo, d)                     # TikTok không ghi năm
        return _ymd(end.year - 1, mo, d) if out and not y and out > end else out

    def score(l):
        good = [x for x in l if x and end - timedelta(days=800) <= x <= end]
        return len(good), sum(x in known for x in good)
    a, b = ([read(v, mf) for v in cells] for mf in (False, True))
    return b if score(b) > score(a) else a


def link_key(url):
    """Phần không đổi của link: mã video, mã bài; không có thì tên miền và đường dẫn."""
    u = urlsplit(str(url or '').strip())
    if not u.netloc:
        return ''
    path = unquote(u.path).rstrip('/')
    m = re.search(r'/(?:video|photo|videos|posts|reel|reels|p|shorts|tv)/(?:[^/]*[^\w-])?([\w-]{6,})$', path) or re.search(r'(?:^|&)(?:story_fbid|v|fbid)=([\w-]{6,})', u.query)
    return m.group(1) if m else re.sub(r'^(www|m|web|vt|vm)\.', '', u.netloc.lower()) + path.lower()


def _id(v):
    return '' if isinstance(v, float) and v >= 10 ** 15 else re.sub(r"^'", '', I.text_of(v))[:120]


def _seconds(v):
    m = re.fullmatch(r'(?:(\d+):)?(\d+):(\d+)', str(v or '').strip())
    return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3]) if m else None


def rows_of(head, lines, cols, end, known):
    """([dòng], số dòng bỏ vì không có tên hoặc ngày)"""
    get = lambda r, f: r[cols[f]] if f in cols and cols[f] < len(r) else ''
    lines = [r for r in lines if I.text_of(get(r, 'title')) or get(r, 'link') or get(r, 'id')]
    out, bad = [], 0
    for r, d in zip(lines, days_of([get(r, 'date') for r in lines], end, known)):
        title = ' '.join(I.text_of(get(r, 'title')).split())
        if d is None or d > end:
            bad += 1
            continue
        x = {}
        for f in NUMS:
            v = get(r, f)
            if f not in cols or v in ('', '-', '--', '—'):
                continue
            n = _seconds(v) if f == 'avg' and ':' in str(v) else I.number(str(v).replace('%', '') if f == 'full' else v)
            if f == 'full' and isinstance(v, float) and 0 < v <= 1:
                n = round(v * 100)
            if n is not None and 0 <= n <= (100 if f == 'full' else 10 ** 10):
                x[f] = n
        out.append({'title': title[:300], 'date': d, 'link': I.text_of(get(r, 'link'))[:500], 'id': _id(get(r, 'id')), **numbers(x)})
    return out, bad


def numbers(x):
    """Chỉ giữ ô có số. Nguồn không ghi tổng tương tác thì cộng các phần."""
    if x.get('react') is None:
        parts = [x[k] for k in ('like', 'comment', 'share', 'save') if x.get(k) is not None]
        if parts:
            x = {**x, 'react': sum(parts)}
    return {k: x[k] for k in KEEP if x.get(k) is not None}


# ---- nhận ra bài ----
def keys_of(r):
    return [k for k in (r.get('id') and f'id:{r["id"]}', link_key(r.get('link')) and f'link:{link_key(r["link"])}', r['title'] and f'{r["date"]}:{plain(r["title"])[:120]}') if k]


def match(channel, rows):
    """Thêm vào mỗi dòng: to (id việc | 0), by (vì sao), ask (phải người xem lại), old (bài đã có số)."""
    tasks = [t for t in T.objects.filter(status=T.DONE).order_by('-due', '-id') if channel in t.channels]
    by_pk, qc = {t.pk: t for t in tasks}, {c for c, o in outputs().items() if o == 'qc'}
    links = {link_key(t.links.get(channel)): t.pk for t in tasks if t.links.get(channel)}
    names = [(t, plain(t.title), plain(t.captions.get(channel) or t.caption)[:80]) for t in tasks if t.type not in qc]
    memory = {m.key: m.task_id for m in PostMatch.objects.filter(channel=channel, key__in=[k for r in rows for k in keys_of(r)])}
    taken, out = set(), []
    for r in rows:
        keys, name = keys_of(r), plain(r['title'])
        to, by, ask = 0, 'Không có trong kế hoạch', False
        hit = next((k for k in keys if k in memory), None)
        link = links.get(link_key(r.get('link'))) or next((pk for k, pk in links.items() if r.get('id') and k and k in r['id'].split('_')), None)
        if hit:
            to, by = memory[hit] if memory[hit] in by_pk else 0, 'Nhớ từ lần trước'
        elif link:
            to, by = link, 'Khớp link'
        elif name:
            near = [(t, n, c) for t, n, c in names if abs((_day(t, r['date']) - r['date']).days) <= 2]
            same = [t for t, n, c in near if len(n) >= 6 and (name.startswith(n) or n in name or n.startswith(name) and len(name) >= 12) or len(c) >= 20 and name.startswith(c[:60])]
            if len(same) == 1:
                to, by = same[0].pk, 'Khớp tên và ngày'
            else:
                wide = [(SequenceMatcher(None, name[:120], n).ratio(), t.pk) for t, n, c in names if abs((_day(t, r['date']) - r['date']).days) <= 7]
                best = max(wide, default=(0, 0))
                if len(same) > 1 or best[0] >= .55:
                    by, ask = 'Gần giống, bạn chọn bài', True
        if to and to in taken:
            to, by, ask = 0, 'Bài này đã có dòng khác trong file', True
        if to:
            taken.add(to)
        old = bool(to and by_pk[to].results.get(channel))
        out.append({**r, 'to': to, 'by': by + (', thay số cũ' if old else ''), 'ask': ask})
    return out, tasks


def _day(t, near):
    """Ngày đăng của việc: ngày dự định và ngày bấm Đã đăng, lấy ngày gần hơn."""
    done = timezone.localtime(t.finished_at).date() if t.finished_at else t.due
    return min((t.due, done), key=lambda d: abs((d - near).days))


# ---- ghi, bỏ ----
def write(channel, pairs, as_of, user=None, name='', columns=None):
    """pairs: [(dòng, id việc | 'new' | 0)]. Gọi trong transaction. Trả PostBatch, chưa lưu nếu không ghi bài nào."""
    b = PostBatch(channel=channel, file_name=name[-200:], columns=columns or {}, as_of=as_of, user=user)
    todo = [(r, to) for r, to in pairs if to]
    if todo:
        b.save()
    have = {t.pk: t for t in T.objects.select_for_update().filter(pk__in=[to for _, to in todo if to != 'new'], status=T.DONE)}
    for r, to in todo:
        t = have.get(to) if to != 'new' else _extra(channel, r, user)
        if t is None:
            continue
        old, new = t.results.get(channel), numbers(r)
        (b.made.append(t.pk) if to == 'new' else b.undo.append([t.pk, old]))
        t.results = {**t.results, channel: {**(old or {}), **new, 'at': as_of.isoformat(), 'batch': b.pk}}
        fields = ['results']
        if r.get('link') and not t.links.get(channel):
            t.links, fields = {**t.links, channel: r['link']}, ['results', 'links']
        t.save(update_fields=fields)
        _remember(channel, r, t)
    for r, to in pairs:
        if not to and r.get('picked'):
            _remember(channel, r, None)
    if todo:
        b.save()
    return b


def _remember(channel, r, t):
    for k in keys_of(r):
        PostMatch.objects.update_or_create(channel=channel, key=k, defaults={'task': t})


def _extra(channel, r, user):
    """Bài đăng không qua kế hoạch: ghi thành việc đã đăng để vẫn được tính và chấm."""
    kinds, video = {i.code: i.data.get('out', '') for i in catalog_items('mkt_type') if i.is_active}, channel in ('tt', 'yt', 'zalo_video', 'shopee_video') or '/reel' in r.get('link', '') or '/video' in r.get('link', '')
    want = 'video' if video else 'anh'
    kind = next((c for c, o in kinds.items() if o == want), None) or next((c for c, o in kinds.items() if o != 'qc'), None) or fail('Chưa có loại việc nào để ghi bài ngoài kế hoạch.')
    now, at = timezone.now(), timezone.make_aware(timezone.datetime(r['date'].year, r['date'].month, r['date'].day, 12))
    t = T.objects.create(code=next_code('mkt_task'), title=(r['title'] or 'Bài ngoài kế hoạch')[:200], type=kind, channels=[channel], need='Đăng ngoài kế hoạch, ghi từ file số bài đăng.', due=r['date'], status=T.DONE,
                            step_since=now, finished_at=at, links={channel: r['link']} if r.get('link') else {}, created_by=user)
    TaskStep.objects.create(task=t, order=0, key='dang', name='Đăng', dept='social', kind=TaskStep.PUBLISH, due=r['date'], end=at, done_at=at, done_by=user, assignee=user)
    return t


def undo(b):
    """Trả lại số trước lần nhập. Bài nào sau đó đã sửa tay hoặc nhập lại thì giữ số mới."""
    n = 0
    tasks = {t.pk: t for t in T.objects.select_for_update().filter(pk__in=[*(pk for pk, _ in b.undo), *b.made])}
    for pk, old in b.undo:
        t = tasks.get(pk)
        if t is None or t.results.get(b.channel, {}).get('batch') != b.pk:
            continue
        t.results = {**{k: v for k, v in t.results.items() if k != b.channel}, **({b.channel: old} if old else {})}
        t.save(update_fields=['results'])
        n += 1
    from apps.customers.models import Customer
    for pk in b.made:
        t = tasks.get(pk)
        if t and t.results.get(b.channel, {}).get('batch') == b.pk and not t.assets.exists() and not Customer.objects.filter(mkt_post=t).exists():
            t.delete()
            n += 1
    b.delete()
    return n


def take(channel, rows):
    """Số tự lấy qua kết nối: chỉ ghi bài nhận ra chắc chắn, không đoán thay người."""
    rows, _ = match(channel, [r for r in rows if r['date'] <= timezone.localdate()])
    with transaction.atomic():
        today = timezone.localdate()
        PostBatch.objects.filter(channel=channel, user=None, created_at__lt=timezone.now() - timedelta(days=14)).delete()
        write(channel, [(r, r['to']) for r in rows if r['to'] and not r['ask']], today, name='Tự lấy từ kênh')
    return sum(bool(r['to']) for r in rows), sum(not r['to'] for r in rows)


# ---- API ----
def _ready():
    return [i.code for i in catalog_items('mkt_channel')]


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def import_view(request):
    """GET ?channel=: các lần đã nhập · POST file, channel, as_of, columns? (JSON), picks? (JSON {thứ tự dòng: id việc | 'new' | 0}), save=1 mới ghi."""
    d, user = request.data, request.user
    if not can(user, 'mkt.create'):
        raise PermissionDenied('Bạn không nhập được kết quả bài đăng.')
    if request.method == 'GET':
        qs = PostBatch.objects.filter(channel=request.query_params.get('channel', ''), user__isnull=False).select_related('user')[:20]
        return Response([{'id': b.pk, 'name': b.file_name, 'n': len(b.undo) + len(b.made), 'as_of': b.as_of, 'by': b.user.display_name, 'at': b.created_at} for b in qs])
    ch, today = channel_of(d.get('channel')).code, timezone.localdate()
    try:
        as_of = date.fromisoformat(d.get('as_of') or '')
    except ValueError:
        fail('Chọn ngày tải file.')
    if as_of > today or (today - as_of).days > 400:
        fail('Ngày tải file không hợp lý.')
    head, lines, _ = I.read(request.FILES.get('file'))
    before = PostBatch.objects.filter(channel=ch, user__isnull=False).values_list('columns', flat=True).first()
    cols = I.guess(head, before, FIELDS)
    if d.get('columns'):
        try:
            cols = {f: head.index(h) for f, h in json.loads(d['columns']).items() if f in FIELDS and h}
        except (ValueError, AttributeError):
            fail('Cột đã chọn không có trong file.')
    base = {'head': [h for h in head if h], 'columns': {f: head[i] for f, i in cols.items()}, 'fields': [{'key': f, 'name': n, 'need': need} for f, (n, need, _) in FIELDS.items()]}
    lack = [n for f, (n, need, _) in FIELDS.items() if need and f not in cols] + ([] if any(f in cols for f in NUMS) else ['ít nhất một cột số'])
    if lack:
        if d.get('save'):
            fail(f'Chọn cột cho: {", ".join(lack)}.')
        return Response({**base, 'lack': lack})
    known = {t for t in T.objects.filter(status=T.DONE).values_list('due', flat=True)}
    rows, bad = rows_of(head, lines, cols, as_of, known)
    if not rows:
        fail('Không có dòng nào đọc được ngày đăng. Kiểm tra cột Ngày đăng và ngày tải file.')
    if len(rows) > MAX:
        fail('File hơn 3.000 bài. Chọn khoảng ngày ngắn hơn rồi tải lại.')
    rows, tasks = match(ch, rows)
    if not d.get('save'):
        late = min(r['date'] for r in rows) - timedelta(days=10)
        return Response({**base, 'bad': bad, 'rows': [{k: v for k, v in r.items() if k != 'link'} for r in rows],
                         'tasks': [{'id': t.pk, 'title': t.title, 'due': t.due, 'has': bool(t.results.get(ch))} for t in tasks if t.due >= late or t.pk in {r['to'] for r in rows}]})
    try:
        picks = {int(k): v for k, v in json.loads(d.get('picks') or '{}').items()}
    except (ValueError, AttributeError):
        fail('Lựa chọn không hợp lệ.')
    ok, used, pairs = {t.pk for t in tasks}, set(), []
    for i, r in enumerate(rows):
        to = picks.get(i, r['to'])
        if to not in (0, 'new') and (isinstance(to, bool) or to not in ok):
            fail(f'"{r["title"][:60]}": bài đã chọn không còn.')
        if to in used:
            fail(f'"{r["title"][:60]}": bài này đã chọn cho dòng khác.')
        used |= {to} - {0, 'new'}
        pairs.append(({**r, 'picked': i in picks}, to))
    if not any(to for _, to in pairs):
        fail('Chưa chọn bài nào để ghi số.')
    with transaction.atomic():
        b = write(ch, pairs, as_of, user, request.FILES['file'].name, base['columns'])
        n = len(b.undo) + len(b.made)
        log(user, 'mkt.post.import', b, summary=f'{catalog_name("mkt_channel", ch)}: {b.file_name}, {n} bài'[:250])
    return Response({'n': n, 'made': len(b.made)}, status=201)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def import_item(request, pk):
    with transaction.atomic():
        b = PostBatch.objects.select_for_update().filter(pk=pk).first()
        if b is None:
            raise NotFound('Lần nhập này không còn.')
        name = b.file_name
        log(request.user, 'mkt.post.undo', b, summary=f'Bỏ số của {name}'[:250])
        n = undo(b)
    return Response({'n': n})
