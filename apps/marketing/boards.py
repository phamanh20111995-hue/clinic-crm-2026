"""Số riêng của từng kênh: người theo dõi, từ khoá, bản đồ và đánh giá, tin gửi người quan tâm, livestream. Kênh dùng bảng nào chọn ở Cài đặt."""
import io
import zipfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic
from apps.audit.services import diff, log
from apps.cauhinh.services import catalog_items, catalog_name
from apps.quyen.views import needs

from . import importer as I
from . import planning as P
from .campaigns import plain
from .flow import fail
from .models import ChannelRow, ContentTask
from .posts import channel_of

C = ChannelRow
# bảng: {ô: (tên, số lẻ, lớn nhất)}
BOARDS = {
    C.WORD: {'rank': ('Thứ hạng', 1, 1000), 'click': ('Lượt vào', 0, 10 ** 9), 'view': ('Hiển thị', 0, 10 ** 9)},
    C.MAP: {'star': ('Điểm đánh giá', 1, 5), 'new': ('Đánh giá mới', 0, 10 ** 5), 'wait': ('Chưa trả lời', 0, 10 ** 5), 'call': ('Bấm gọi điện', 0, 10 ** 6), 'way': ('Bấm chỉ đường', 0, 10 ** 6)},
    C.SEND: {'sent': ('Đã gửi', 0, 10 ** 8), 'open': ('Đã mở', 0, 10 ** 8), 'reply': ('Trả lời', 0, 10 ** 8)},
    C.LIVE: {'view': ('Người xem', 0, 10 ** 9), 'comment': ('Bình luận', 0, 10 ** 8), 'lead': ('Để lại số', 0, 10 ** 6)},
}
QUERY = {
    'name': ('Từ khoá', True, ('cum tu tim kiem hang dau', 'top queries', 'queries', 'query', 'cum tu tim kiem', 'truy van hang dau', 'truy van', 'tu khoa')),
    'click': ('Lượt vào', True, ('so luot nhap', 'luot nhap', 'clicks', 'so lan nhap')),
    'view': ('Hiển thị', True, ('so luot hien thi', 'luot hien thi', 'impressions', 'so lan hien thi')),
    'rank': ('Thứ hạng', True, ('vi tri', 'position', 'vi tri trung binh', 'average position')),
}


def waiting(month=None):
    """Đánh giá chưa trả lời theo số nhập gần nhất của từng cơ sở trong tháng: [(kênh, cơ sở, số)]"""
    month = month or P.first_of(timezone.localdate())
    on = {i.code for i in catalog_items('mkt_channel') if i.is_active and i.data.get('board') == C.MAP}
    return [(r.channel, r.clinic.name, r.data['wait']) for r in C.objects.filter(board=C.MAP, month=month, channel__in=on, clinic__is_active=True).select_related('clinic') if r.data.get('wait')]


def fans_of(month):
    """{kênh: {n, before}} số tháng này và số gần nhất trước đó."""
    out = {}
    for r in C.objects.filter(board=C.FAN, month__lte=month, month__gte=month - timedelta(days=370)).order_by('month'):
        x = out.setdefault(r.channel, {'n': None, 'before': None, 'before_month': None})
        if r.month == month:
            x['n'] = r.data.get('n')
        else:
            x['before'], x['before_month'] = r.data.get('n'), f'{r.month:%Y-%m}'
    return out


def rows_of(channel, board, month, tasks=()):
    """Các dòng của bảng riêng trong tháng. Từ khoá kèm hạng lần trước; cơ sở nào chưa nhập, buổi livestream nào đã đăng mà chưa có số cũng hiện."""
    if board not in BOARDS:
        return []
    rows = list(C.objects.filter(channel=channel, board=board, month=month).select_related('clinic', 'task'))
    one = lambda r, **kw: {'id': r.pk, 'name': r.clinic.name if r.clinic else r.name, 'clinic': r.clinic_id, 'day': r.day, 'task': r.task_id, 'data': r.data, **kw}
    if board == C.WORD:
        last = {}
        for r in C.objects.filter(channel=channel, board=board, month__lt=month, month__gte=month - timedelta(days=100)).order_by('month'):
            last[plain(r.name)] = r
        have = {plain(r.name) for r in rows}
        before = P.first_of(month - timedelta(days=1))
        out = [one(r, before=last[plain(r.name)].data.get('rank') if plain(r.name) in last else None) for r in rows]
        out += [{'id': None, 'name': r.name, 'clinic': None, 'day': None, 'task': None, 'data': {}, 'before': r.data.get('rank')} for k, r in last.items() if k not in have and r.month == before and not r.data.get('stop')]
        return sorted(out, key=lambda r: (r['data'].get('rank') is None, r['data'].get('rank') or r['before'] or 0))
    if board == C.MAP:
        have = {r.clinic_id: r for r in rows}
        return [one(have[c.pk]) if c.pk in have else {'id': None, 'name': c.name, 'clinic': c.pk, 'day': None, 'task': None, 'data': {}} for c in Clinic.objects.filter(Q(is_active=True) | Q(pk__in=have)).order_by('pk')]
    out = [one(r) for r in rows]
    if board == C.LIVE:
        have = {r.task_id for r in rows}
        out += [{'id': None, 'name': t.title, 'clinic': None, 'day': t.due, 'task': t.pk, 'data': {}} for t in tasks if t.type == 'live' and t.status == ContentTask.DONE and t.pk not in have]
    return sorted(out, key=lambda r: str(r['day']), reverse=True)


# ---- lưu ----
def _month(raw):
    m = P.parse_month(raw or '')
    if m > timezone.localdate():
        fail('Tháng này chưa tới.')
    return m


def _numbers(board, d, old=None):
    d, out = d if isinstance(d, dict) else {}, dict(old or {})
    for k, (name, dec, top) in BOARDS[board].items():
        if k not in d:
            continue
        v = d[k]
        if v is None:
            out.pop(k, None)
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= top or (not dec and v != int(v)):
            fail(f'{name} không hợp lệ.')
        out[k] = round(v, dec) if dec else int(v)
    if not out:
        fail('Nhập ít nhất một số.')
    if board == C.SEND and (out.get('open') or 0) > (out.get('sent') or 0):
        fail('Số đã mở nhiều hơn số đã gửi.')
    return out


def _words(board, data):
    return {name: data.get(k) for k, (name, _, _) in BOARDS[board].items()}


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def rows_view(request, code):
    """{month, board, name | clinic | task, day, data}: thêm dòng, hoặc ghi đè dòng cùng từ khoá, cùng cơ sở của tháng đó."""
    i, d, user = channel_of(code), request.data, request.user
    board = i.data.get('board', '')
    if board not in BOARDS or d.get('board') != board:
        fail('Kênh này không dùng bảng đó. Tải lại trang.')
    month = _month(d.get('month'))
    r = C(channel=code, board=board, month=month)
    if board == C.MAP:
        r.clinic = Clinic.objects.filter(pk=d['clinic']).first() if isinstance(d.get('clinic'), int) else None
        if r.clinic is None:
            fail('Chọn cơ sở.')
        have = C.objects.filter(channel=code, board=board, month=month, clinic=r.clinic).first()
    else:
        r.name = ' '.join(str(d.get('name') or '').split())[:150]
        if not r.name:
            fail('Nhập tên.')
        have = None
        if board == C.WORD:
            have = next((x for x in C.objects.filter(channel=code, board=board, month=month) if plain(x.name) == plain(r.name)), None)
        else:
            r.day = _day(d.get('day'), month)
            if isinstance(d.get('task'), int):
                r.task = ContentTask.objects.filter(pk=d['task']).first()
                have = C.objects.filter(channel=code, board=board, task=r.task).first() if r.task else None
    return _store(have or r, d, user, r)


def _day(raw, month):
    try:
        day = date.fromisoformat(raw or '')
    except ValueError:
        fail('Chọn ngày.')
    if P.first_of(day) != month:
        fail(f'Ngày phải nằm trong tháng {month:%m/%Y}.')
    if day > timezone.localdate():
        fail('Ngày này chưa tới.')
    return day


def _store(r, d, user, fresh=None):
    was, new = _words(r.board, r.data), r.pk is None
    r.data = _numbers(r.board, d.get('data'), r.data)
    if fresh is not None and not new:
        r.day = fresh.day or r.day
    r.user = user
    r.save()
    changes = diff(was, _words(r.board, r.data))
    if changes or new:
        log(user, 'mkt.channel.number', r, summary=f'{catalog_name("mkt_channel", r.channel)}, {r.clinic.name if r.clinic else r.name}, tháng {r.month:%m/%Y}'[:250], changes=changes)
    return Response({'id': r.pk}, status=201 if new else 200)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def row_view(request, pk):
    d, user = request.data, request.user
    with transaction.atomic():
        r = C.objects.select_for_update().filter(pk=pk).exclude(board=C.FAN).first()
        if r is None:
            raise NotFound('Dòng này không còn.')
        if request.method == 'DELETE':
            log(user, 'mkt.channel.number', r, summary=f'Xoá {r.clinic.name if r.clinic else r.name}, tháng {r.month:%m/%Y}'[:250])
            r.delete()
            return Response(status=204)
        if 'name' in d and r.board != C.MAP:
            r.name = ' '.join(str(d['name'] or '').split())[:150] or fail('Nhập tên.')
            if r.board == C.WORD and any(plain(x.name) == plain(r.name) for x in C.objects.filter(channel=r.channel, board=r.board, month=r.month).exclude(pk=r.pk)):
                fail('Từ khoá này đã có trong tháng.')
        if 'day' in d and r.board in (C.SEND, C.LIVE):
            r.day = _day(d['day'], r.month)
        return _store(r, d, user)


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def stop_view(request, code):
    """Thôi theo dõi một từ khoá: tháng này và các tháng sau không hiện nữa, số cũ vẫn giữ. {name}"""
    want, n = plain(request.data.get('name')), 0
    for r in C.objects.filter(channel=code, board=C.WORD):
        if plain(r.name) == want:
            r.data = {**r.data, 'stop': True}
            r.save(update_fields=['data'])
            n += 1
    return Response({'n': n})


def save_fans(channel, month, n, user=None):
    r = C.objects.filter(channel=channel, board=C.FAN, month=month).first() or C(channel=channel, board=C.FAN, month=month)
    was = r.data.get('n')
    r.data, r.user = {'n': n}, user
    r.save()
    if user and was != n:
        log(user, 'mkt.channel.number', r, summary=f'{catalog_name("mkt_channel", channel)}, người theo dõi tháng {month:%m/%Y}', changes={'Người theo dõi': [was, n]})
    return r


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def fans_view(request, code):
    """{month, n}: số người theo dõi cuối tháng, tháng này thì là số hiện tại."""
    i, n = channel_of(code), request.data.get('n')
    if not i.data.get('fans'):
        fail('Kênh này không theo dõi số người theo dõi. Bật ở Cài đặt, Bộ phận, kênh.')
    if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 10 ** 9:
        fail('Nhập số người theo dõi.')
    save_fans(code, _month(request.data.get('month')), n, request.user)
    return Response({'ok': True})


# ---- file Google Search Console ----
def _is_query(head):
    names = {plain(h) for h in head}
    return bool(names & set(QUERY['name'][2])) and bool(names & set(QUERY['rank'][2]))


def _unzip(f):
    """Search Console tải về dạng .zip chứa nhiều CSV: lấy file có cột từ khoá."""
    if f is None or not f.name.lower().endswith('.zip'):
        return f
    if f.size > I.MAX_FILE:
        fail('File quá lớn.')
    try:
        z = zipfile.ZipFile(io.BytesIO(f.read()))
        for n in z.infolist():
            if n.filename.lower().endswith('.csv') and n.file_size <= I.MAX_FILE:
                raw = z.read(n)
                rows = I._csv(raw[:4000])
                if rows and _is_query(rows[0]):
                    return SimpleUploadedFile('tu-khoa.csv', raw)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        pass
    fail('Không thấy bảng từ khoá trong file này. Ở Search Console mở Hiệu suất, thẻ Cụm từ tìm kiếm rồi xuất.')


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('mkt.create')])
def words_view(request, code):
    """file từ Search Console, month · picks (JSON [từ khoá]), save=1 mới ghi. Không save: trả 200 từ nhiều lượt vào nhất và các từ đang theo dõi."""
    import json
    i, d, user = channel_of(code), request.data, request.user
    if i.data.get('board') != C.WORD:
        fail('Kênh này không dùng bảng từ khoá.')
    month = _month(d.get('month'))
    head, lines, _ = I.read(_unzip(request.FILES.get('file')), _is_query)
    cols = I.guess(head, None, QUERY)
    lack = [QUERY[k][0] for k in QUERY if k not in cols]
    if lack:
        fail(f'File thiếu cột: {", ".join(lack)}. Ở Search Console mở Hiệu suất, thẻ Cụm từ tìm kiếm rồi xuất.')
    found = {}
    for r in lines:
        name = ' '.join(I.text_of(r[cols['name']]).split())[:150] if cols['name'] < len(r) else ''
        x = {k: r[cols[k]] if cols[k] < len(r) else '' for k in ('click', 'view', 'rank')}
        try:
            rank = round(float(str(x['rank']).replace(',', '.')), 1)
        except ValueError:
            continue
        if name and 0 < rank <= 1000:
            found.setdefault(plain(name), {'name': name, 'data': {'rank': rank, 'click': I.number(x['click']) or 0, 'view': I.number(x['view']) or 0}})
    if not found:
        fail('File không có từ khoá nào.')
    mine = {plain(r['name']) for r in rows_of(code, C.WORD, month)}
    if not d.get('save'):
        top = sorted(found.items(), key=lambda kv: (kv[0] not in mine, -kv[1]['data']['click'], -kv[1]['data']['view']))[:200]
        return Response({'rows': [{**v, 'mine': k in mine} for k, v in top], 'n': len(found), 'miss': len(mine - set(found))})
    try:
        picks = [plain(x) for x in json.loads(d.get('picks') or '[]')]
    except (ValueError, TypeError):
        fail('Lựa chọn không hợp lệ.')
    picks = [k for k in dict.fromkeys(picks) if k in found]
    if not picks:
        fail('Chọn ít nhất một từ khoá.')
    with transaction.atomic():
        have = {plain(r.name): r for r in C.objects.select_for_update().filter(channel=code, board=C.WORD, month=month)}
        for k in picks:
            r = have.get(k) or C(channel=code, board=C.WORD, month=month, name=found[k]['name'])
            r.data, r.user = found[k]['data'], user
            r.save()
        log(user, 'mkt.channel.number', r, summary=f'{catalog_name("mkt_channel", code)}: {len(picks)} từ khoá từ file Search Console, tháng {month:%m/%Y}')
    return Response({'n': len(picks)}, status=201)
