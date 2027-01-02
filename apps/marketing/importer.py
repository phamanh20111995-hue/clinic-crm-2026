"""Đọc file xuất từ trình quản lý quảng cáo (Excel, CSV) thành dòng số cho campaigns.ingest. Không cần cài thêm thư viện."""
import csv
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.services import catalog_items, catalog_name
from apps.quyen.views import needs

from .campaigns import ingest, plain, undo
from .flow import fail
from .models import ImportBatch

MAX_FILE, MAX_ROWS, MAX_XML = 15 * 1024 * 1024, 50000, 200 * 1024 * 1024
# ô: (tên, bắt buộc, các tên cột hay gặp, đã bỏ dấu; tên đứng trước được ưu tiên)
FIELDS = {
    'date': ('Ngày', True, ('ngay', 'day', 'theo ngay', 'by day', 'date', 'stat time day', 'bat dau bao cao', 'reporting starts')),
    'campaign': ('Chiến dịch', True, ('ten chien dich', 'campaign name', 'chien dich', 'campaign')),
    'cost': ('Chi phí', True, ('so tien da chi tieu', 'amount spent', 'tong chi phi', 'total cost', 'chi phi', 'cost', 'spend')),
    'view': ('Hiển thị', False, ('luot hien thi', 'impressions', 'so lan hien thi', 'hien thi')),
    'click': ('Bấm', False, ('luot click vao lien ket', 'link clicks', 'clicks (destination)', 'luot click (tat ca)', 'clicks (all)', 'luot nhap', 'clicks', 'click', 'bam')),
    'msg': ('Tin nhắn', False, ('luot bat dau cuoc tro chuyen qua tin nhan', 'luot bat dau cuoc tro chuyen', 'messaging conversations started', 'cuoc tro chuyen', 'conversations', 'tin nhan')),
    'campaign_id': ('Mã chiến dịch', False, ('id chien dich', 'campaign id', 'ma chien dich')),
    'ad': ('Mẫu quảng cáo', False, ('ten quang cao', 'ad name', 'mau quang cao')),
    'ad_id': ('Mã quảng cáo', False, ('id quang cao', 'ad id', 'ma quang cao')),
    'plays': ('Dừng xem 3 giây (lượt)', False, ('luot phat video trong 3 giay', '3-second video plays', '3 second video plays', 'video views at 3s')),
}
END = ('ket thuc bao cao', 'reporting ends')


# ---- đọc file ----
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def _column(ref):
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


def _sheet(z, name, shared):
    rows = []
    for r in ElementTree.fromstring(z.read(name)).iter(f'{NS}row'):
        line = []
        for i, c in enumerate(r.iter(f'{NS}c')):
            at = _column(c.get('r')) if c.get('r') else i
            if at > 500:
                break
            line += [''] * (at + 1 - len(line))
            kind, v = c.get('t'), c.find(f'{NS}v')
            if kind == 'inlineStr':
                line[at] = ''.join(t.text or '' for t in c.iter(f'{NS}t'))
            elif v is not None and v.text is not None:
                line[at] = shared[int(v.text)] if kind == 's' else v.text if kind in ('str', 'b', 'e') else float(v.text)
        rows.append(line)
        if len(rows) > MAX_ROWS + 20:
            break
    return rows


def _xlsx(raw, want=None):
    """want(dòng đầu) -> có phải trang cần đọc; không trang nào đúng thì lấy trang đầu."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        if sum(i.file_size for i in z.infolist()) > MAX_XML:
            fail('File quá lớn.')
        names = z.namelist()
        shared = []
        if 'xl/sharedStrings.xml' in names:
            for si in ElementTree.fromstring(z.read('xl/sharedStrings.xml')).iter(f'{NS}si'):
                shared.append(''.join(t.text or '' for t in si.iter(f'{NS}t')))
        sheets = sorted((n for n in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', n)), key=lambda n: int(re.search(r'\d+', n.rsplit('/', 1)[1]).group()))
        if want:
            for n in sheets:
                rows = _sheet(z, n, shared)
                if rows and want(rows[0]):
                    return rows
        return _sheet(z, sheets[0], shared)
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError, ValueError):
        fail('Không đọc được file Excel này. Mở ra rồi lưu lại dạng .xlsx hoặc .csv.')


def _csv(raw):
    text = None
    for enc in (('utf-16',) if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else ('utf-8-sig', 'cp1258')):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        fail('Không đọc được chữ trong file. Lưu lại dạng CSV UTF-8 hoặc Excel.')
    head = '\n'.join(text.splitlines()[:5])
    sep = max(',;\t', key=head.count)
    out = []
    for r in csv.reader(io.StringIO(text), delimiter=sep):
        out.append(r)
        if len(out) > MAX_ROWS + 20:
            break
    return out


def read(f, want=None):
    if f is None:
        fail('Chọn file.')
    if f.size > MAX_FILE:
        fail('File lớn hơn 15 MB. Xuất ít ngày hơn.')
    raw, name = f.read(), f.name.lower()
    if name.endswith('.xls'):
        fail('File .xls đời cũ không đọc được. Lưu lại dạng .xlsx hoặc .csv.')
    if not name.endswith(('.xlsx', '.csv', '.txt')):
        fail('Chỉ nhận file .xlsx hoặc .csv.')
    rows = _xlsx(raw, want) if name.endswith('.xlsx') else _csv(raw)
    rows = [[c.strip() if isinstance(c, str) else c for c in r] for r in rows]
    rows = [r for r in rows if any(c != '' for c in r)]
    if not rows:
        fail('File không có dòng nào.')
    # vài báo cáo có mấy dòng tiêu đề ở trên: dòng tên cột là dòng nhiều chữ nhất trong 15 dòng đầu
    at = max(range(min(15, len(rows))), key=lambda i: (sum(isinstance(c, str) and c != '' and not _is_num(c) for c in rows[i]), -i))
    if len(rows) - at - 1 > MAX_ROWS:
        fail('File hơn 50.000 dòng. Xuất ít ngày hơn.')
    head = [str(c) if not isinstance(c, float) else str(int(c)) for c in rows[at]]
    return head, rows[at + 1:], at


# ---- hiểu từng ô ----
def _is_num(s):
    return bool(re.fullmatch(r'[\d.,\s₫đ%-]+', str(s)))


def number(v):
    """'1.234.567' · '1,234,567' · '1234.56' · '45.000 ₫' -> số nguyên; trống hoặc gạch thì 0; chữ thì None."""
    if isinstance(v, (int, float)):
        return round(v)
    s = re.sub(r'(?i)[\s₫đ]|vnd', '', str(v or ''))
    if s in ('', '-', '--', '—'):
        return 0
    if re.fullmatch(r'\d{1,3}([.,]\d{3})+', s):
        return int(re.sub(r'[.,]', '', s))
    if '.' in s and ',' in s:
        s = s.replace(',', '') if s.rfind('.') > s.rfind(',') else s.replace('.', '').replace(',', '.')
    try:
        return round(float(s.replace(',', '.')))
    except (ValueError, OverflowError):
        return None


def day(v):
    if isinstance(v, float):                                    # Excel lưu ngày là số ngày kể từ 30/12/1899
        return date(1899, 12, 30) + timedelta(days=int(v)) if 30000 < v < 80000 else None
    s = str(v or '').strip().split('T')[0].split(' ')[0]
    for f in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d', '%d.%m.%Y'):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def text_of(v):
    return str(int(v)) if isinstance(v, float) and v == int(v) else str(v or '').strip()


def guess(head, before=None, fields=None):
    """{ô: vị trí cột}. Lần trước chọn cột nào thì dùng lại nếu file còn cột đó."""
    names, out = [plain(h) for h in head], {}
    for f, (_, _, alias) in (fields or FIELDS).items():
        old = (before or {}).get(f)
        if old and old in head:
            out[f] = head.index(old)
            continue
        hit = next((names.index(a) for a in alias if a in names), None)
        if hit is None:                                         # tên cột có kèm đơn vị: "Số tiền đã chi tiêu (VND)"
            hit = next((i for a in alias if len(a) > 7 for i, n in enumerate(names) if n.startswith(a)), None)
        if hit is not None and hit not in out.values():
            out[f] = hit
    return out


def rows_of(head, lines, cols, first):
    """(dòng dùng được, [(số dòng, lý do)], số dòng tổng bỏ qua)"""
    good, bad, total, today = [], [], 0, timezone.localdate()
    end = next((i for i, h in enumerate(head) if plain(h) in END), None)
    get = lambda r, f: r[cols[f]] if f in cols and cols[f] < len(r) else ''
    for n, r in enumerate(lines, first + 2):
        name, d = text_of(get(r, 'campaign')), day(get(r, 'date'))
        if not name:                                            # dòng cộng của báo cáo
            total += 1
            continue
        if d is None:
            bad.append((n, 'thiếu ngày hoặc ngày sai kiểu'))
            continue
        if end is not None and end < len(r) and plain(head[cols['date']]) in ('bat dau bao cao', 'reporting starts') and day(r[end]) not in (None, d):
            fail('Báo cáo này gộp nhiều ngày vào một dòng. Khi xuất, chọn chia theo ngày (Theo thời gian, Ngày) rồi nhập lại.')
        if d > today or (today - d).days > 800:
            bad.append((n, f'ngày {d:%d/%m/%Y} không hợp lý'))
            continue
        x = {f: number(get(r, f)) for f in ('cost', 'view', 'click', 'msg')}
        wrong = [FIELDS[f][0].lower() for f, v in x.items() if v is None or not 0 <= v <= 10 ** 10]
        if wrong:
            bad.append((n, f'{", ".join(wrong)} không phải số'))
            continue
        x['plays'] = number(get(r, 'plays')) if 'plays' in cols else None
        good.append({'date': d, 'campaign': name, 'campaign_id': _id(get(r, 'campaign_id')), 'ad': text_of(get(r, 'ad')), 'ad_id': _id(get(r, 'ad_id')), **x})
    return good, bad, total


def _id(v):
    """Mã dài mở bằng Excel hay bị làm tròn (1.2E+17): mã đó sai nên bỏ, nhận theo tên."""
    if isinstance(v, float) and v >= 10 ** 15:
        return ''
    s = re.sub(r'^[a-z]+:', '', text_of(v))
    return s if re.fullmatch(r'\d{5,25}', s) else ''


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('mkt.import')])
def import_view(request):
    """GET: các lần đã nhập · POST file, platform, columns? (JSON {ô: tên cột}), save=1 mới ghi. Không có save thì chỉ xem trước."""
    import json
    if request.method == 'GET':
        return Response([{'id': b.pk, 'platform': b.platform, 'name': b.file_name, 'by': b.user.display_name if b.user else '', 'at': b.created_at, 'left': b.days.count(), **{k: b.stats.get(k) for k in ('rows', 'campaigns', 'start', 'end')}}
                         for b in ImportBatch.objects.select_related('user')[:30]])
    d, user = request.data, request.user
    if not any(i.code == d.get('platform') and i.is_active for i in catalog_items('mkt_platform')):
        fail('Chọn nền tảng.')
    head, lines, at = read(request.FILES.get('file'))
    before = ImportBatch.objects.filter(platform=d['platform']).values_list('columns', flat=True).first()
    cols = guess(head, before)
    if d.get('columns'):
        try:
            picked = json.loads(d['columns'])
            cols = {f: head.index(h) for f, h in picked.items() if f in FIELDS and h}
        except (ValueError, AttributeError):
            fail('Cột đã chọn không có trong file.')
    base = {'head': [h for h in head if h], 'columns': {f: head[i] for f, i in cols.items()}, 'fields': [{'key': f, 'name': n, 'need': need} for f, (n, need, _) in FIELDS.items()]}
    lack = [n for f, (n, need, _) in FIELDS.items() if need and f not in cols]
    if lack:
        if d.get('save'):
            fail(f'Chọn cột cho: {", ".join(lack)}.')
        return Response({**base, 'lack': lack})
    good, bad, total = rows_of(head, lines, cols, at)
    if not good:
        fail(f'Không có dòng nào dùng được. Dòng {bad[0][0]}: {bad[0][1]}.' if bad else 'File không có dòng số nào.')
    with transaction.atomic():
        b = ImportBatch.objects.create(platform=d['platform'], file_name=request.FILES['file'].name[-200:], columns=base['columns'], user=user)
        stats = ingest(d['platform'], good, batch=b)
        stats.update(bad=len(bad), total=total)
        if d.get('save'):
            b.stats = {k: str(v) if isinstance(v, date) else v for k, v in stats.items()}
            b.save(update_fields=['stats'])
            log(user, 'mkt.import', b, summary=f'{catalog_name("mkt_platform", b.platform)}: {b.file_name}, {stats["campaigns"]} chiến dịch'[:250])
        else:
            transaction.set_rollback(True)                      # xem trước: tính y như thật rồi bỏ
    return Response({**base, **stats, 'errors': [{'row': n, 'text': t} for n, t in bad[:20]], 'saved': bool(d.get('save'))}, status=201 if d.get('save') else 200)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated, needs('mkt.import')])
def import_item(request, pk):
    with transaction.atomic():
        b = ImportBatch.objects.select_for_update().filter(pk=pk).first()
        if b is None:
            raise NotFound('Lần nhập này không còn.')
        n, locked = undo(b)
        log(request.user, 'mkt.import.undo', b, summary=f'Bỏ số của {b.file_name}, {n} dòng')
        if locked:
            b.stats = {**b.stats, 'undone': True}
            b.save(update_fields=['stats'])
        else:
            b.delete()
    return Response({'n': n, 'locked': locked})
