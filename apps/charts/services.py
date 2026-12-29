import math
import re

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.services.models import Service

from .models import (
    BILLINGS, DEFAULT_BILLING, KINDS, MAP_GROUP, MAPS, SEVERITIES, STATES, SURFACES,
    ChartCondition, ChartMapSetting, ChartMarker, ChartRevision, ChartServiceRule, ChartStroke, TreatmentChart,
)

MAX_MARKERS = 500
MAX_STROKES = 300
MIN_POINTS, MAX_POINTS = 2, 2000
MAX_STROKE_WIDTH = 50
MAX_INT = 2 ** 63 - 1
# Danh mục dịch vụ không có màu nên mọi mốc dịch vụ dùng chung màu này.
SERVICE_COLOR, SERVICE_PATTERN = '#6d28d9', 'solid'
DEFAULT_STROKE_COLOR = '#ef4444'

ZONE_RE = re.compile(r'[A-Za-z0-9_]{1,40}')
# Đuôi mã vùng cơ thể: _l/_r trái/phải, _f/_b trước/sau (vd dui_l_f).
SIDE_RE = re.compile(r'(?:_[lrfb])+$')
COLOR_RE = re.compile(r'#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})')
TEETH = frozenset(
    f'R{q}{n}' for quadrants, last in (((1, 2, 3, 4), 8), ((5, 6, 7, 8), 5))
    for q in quadrants for n in range(1, last + 1)
)

MARKER_FIELDS = ('map', 'zone', 'zone_name', 'kind', 'condition_id', 'service_id', 'item_name', 'color', 'pattern',
                 'severity', 'state', 'surfaces', 'product', 'dose', 'note', 'unit_price', 'order')


class ChartError(Exception):
    """Dữ liệu gửi lên sai -> 400."""


class ChartConflict(Exception):
    """Sơ đồ đã đổi phiên bản -> 409."""
    def __init__(self, version):
        super().__init__('Sơ đồ vừa được người khác cập nhật. Tải lại để xem bản mới.')
        self.version = version


# ── Kiểm dữ liệu dùng chung ──

def to_int(value, label, minimum=0, maximum=MAX_INT):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,19}', value):
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ChartError(f'{label} không hợp lệ.')
    return value


def to_id(value, label):
    return None if value in (None, '') else to_int(value, label, minimum=1)


def clean_choice(value, choices, label, blank=False):
    if blank and value in (None, ''):
        return ''
    if not isinstance(value, str) or value not in dict(choices):
        raise ChartError(f'{label} không hợp lệ.')
    return value


def clean_text(value, label, max_length=None, required=False):
    if value is None:
        value = ''
    if not isinstance(value, str):
        raise ChartError(f'{label} phải là chữ.')
    value = value.strip()
    if required and not value:
        raise ChartError(f'Thiếu {label.lower()}.')
    if max_length and len(value) > max_length:
        raise ChartError(f'{label} tối đa {max_length} ký tự.')
    return value


def clean_color(value):
    if not isinstance(value, str) or not COLOR_RE.fullmatch(value):
        raise ChartError('Màu không hợp lệ (dạng #rrggbb).')
    return value


def clean_zone(map_key, zone):
    if not isinstance(zone, str) or not ZONE_RE.fullmatch(zone):
        raise ChartError('Mã vùng không hợp lệ.')
    if map_key == 'rang' and zone not in TEETH:
        raise ChartError('Số răng không hợp lệ.')
    return zone


def clean_zone_name(value, zone):
    return clean_text(value, 'Tên vùng', 80) or zone


# ── Mốc ──

def _clean_surfaces(value, map_key):
    if map_key != 'rang':
        return []
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(s, str) or s not in SURFACES for s in value):
        raise ChartError('Mặt răng không hợp lệ.')
    return [s for s in SURFACES if s in value]


def _clean_marker(raw, old, conditions, services):
    def pick(key, default=None):
        if key in raw:
            return raw[key]
        return getattr(old, key) if old else default

    map_key = clean_choice(pick('map'), MAPS, 'Bản đồ')
    zone = clean_zone(map_key, pick('zone'))
    kind = clean_choice(pick('kind'), KINDS, 'Loại mốc')
    same_kind = bool(old) and old.kind == kind

    def pick_fk(key, label):
        if key in raw:
            return to_id(raw[key], label)
        return getattr(old, f'{key}_id') if same_kind else None

    condition_id = pick_fk('condition', 'Tình trạng')
    service_id = pick_fk('service', 'Dịch vụ')
    if condition_id and service_id:
        raise ChartError('Mỗi mốc chỉ chọn tình trạng hoặc dịch vụ, không chọn cả hai.')

    unchanged = same_kind and old.condition_id == condition_id and old.service_id == service_id
    fields = {
        'map': map_key,
        'zone': zone,
        'zone_name': clean_zone_name(pick('zone_name'), zone),
        'kind': kind,
        'condition_id': condition_id,
        'service_id': service_id,
        'severity': clean_choice(pick('severity'), SEVERITIES, 'Mức độ', blank=True),
        'state': clean_choice(pick('state'), STATES, 'Trạng thái'),
        'surfaces': _clean_surfaces(pick('surfaces'), map_key),
        'product': clean_text(pick('product'), 'Sản phẩm', 200),
        'dose': clean_text(pick('dose'), 'Liều', 100),
        'note': clean_text(pick('note'), 'Ghi chú'),
    }

    if kind == 'tinh_trang':
        if service_id:
            raise ChartError('Mốc tình trạng không được kèm dịch vụ.')
        if not condition_id:
            raise ChartError('Chưa chọn tình trạng.')
        condition = conditions.get(condition_id)
        if not condition or not (condition.is_active or unchanged):
            raise ChartError('Tình trạng không tồn tại hoặc đã ngừng dùng.')
        if condition.group != MAP_GROUP[map_key]:
            raise ChartError('Tình trạng không thuộc nhóm của bản đồ này.')
        captured = {'item_name': condition.name, 'color': condition.color,
                    'pattern': condition.pattern, 'unit_price': None}
    else:
        if condition_id:
            raise ChartError('Mốc dịch vụ không được kèm tình trạng.')
        # Dịch vụ đã bị xoá khỏi danh mục thì mốc cũ có service rỗng, vẫn phải lưu lại được.
        if not service_id and not unchanged:
            raise ChartError('Chưa chọn dịch vụ.')
        service = services.get(service_id)
        if not unchanged and not (service and service.is_active):
            raise ChartError('Dịch vụ không tồn tại hoặc đã ngừng dùng.')
        captured = {'item_name': service.name, 'color': SERVICE_COLOR,
                    'pattern': SERVICE_PATTERN, 'unit_price': service.unit_price} if service else {}

    if unchanged:
        captured = {k: getattr(old, k) for k in ('item_name', 'color', 'pattern', 'unit_price')}
    return {**fields, **captured}


def _blocked_maps(chart):
    off = set(ChartMapSetting.objects.filter(is_active=False).values_list('map', flat=True))
    return off - {m.map for m in chart.markers.all()}


def _save_markers(chart, user, rows):
    if not isinstance(rows, list):
        raise ChartError('Danh sách mốc không hợp lệ.')
    if len(rows) > MAX_MARKERS:
        raise ChartError(f'Tối đa {MAX_MARKERS} mốc trên một sơ đồ.')

    existing = {m.id: m for m in chart.markers.all()}
    condition_ids = {m.condition_id for m in existing.values() if m.condition_id}
    service_ids = {m.service_id for m in existing.values() if m.service_id}
    olds, seen = [], set()
    for i, raw in enumerate(rows, 1):
        try:
            if not isinstance(raw, dict):
                raise ChartError('Dữ liệu không hợp lệ.')
            marker_id = to_id(raw.get('id'), 'Mã mốc')
            if marker_id is not None:
                if marker_id not in existing:
                    raise ChartError('Mốc không thuộc sơ đồ này.')
                if marker_id in seen:
                    raise ChartError('Mốc bị gửi trùng.')
                seen.add(marker_id)
            olds.append(existing.get(marker_id))
            condition_ids.add(to_id(raw.get('condition'), 'Tình trạng'))
            service_ids.add(to_id(raw.get('service'), 'Dịch vụ'))
        except ChartError as e:
            raise ChartError(f'Mốc thứ {i}: {e}') from None

    conditions = ChartCondition.objects.in_bulk(condition_ids - {None})
    services = Service.objects.in_bulk(service_ids - {None})

    off_maps = _blocked_maps(chart)
    now = timezone.now()
    to_create, to_update = [], []
    for i, (raw, old) in enumerate(zip(rows, olds), 1):
        try:
            fields = _clean_marker(raw, old, conditions, services)
            if fields['map'] in off_maps:
                raise ChartError('Loại sơ đồ này đang tắt trong cài đặt.')
        except ChartError as e:
            raise ChartError(f'Mốc thứ {i}: {e}') from None
        fields['order'] = i - 1
        if old is None:
            to_create.append(ChartMarker(chart=chart, created_by=user, **fields))
        elif any(getattr(old, k) != v for k, v in fields.items()):
            for k, v in fields.items():
                setattr(old, k, v)
            old.updated_at = now
            to_update.append(old)

    chart.markers.exclude(pk__in=seen).delete()
    ChartMarker.objects.bulk_update(to_update, [*MARKER_FIELDS, 'updated_at'], batch_size=50)
    ChartMarker.objects.bulk_create(to_create)


# ── Nét vẽ ──

def _is_coord(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _clean_stroke(raw):
    if not isinstance(raw, dict):
        raise ChartError('Dữ liệu không hợp lệ.')
    map_key = clean_choice(raw.get('map'), MAPS, 'Bản đồ')
    if map_key == 'rang':
        raise ChartError('Bản đồ răng không hỗ trợ vẽ tay.')
    side = ''
    if map_key == 'cothe':
        side = clean_choice(raw.get('side'), [('front', ''), ('back', '')], 'Mặt trước/sau cơ thể')
    points = raw.get('points')
    if not isinstance(points, list) or not MIN_POINTS <= len(points) <= MAX_POINTS:
        raise ChartError(f'Mỗi nét phải có từ {MIN_POINTS} đến {MAX_POINTS} điểm.')
    if any(not isinstance(p, list) or len(p) != 2 or not all(map(_is_coord, p)) for p in points):
        raise ChartError('Toạ độ điểm không hợp lệ.')
    return {
        'map': map_key,
        'side': side,
        'color': clean_color(raw.get('color') or DEFAULT_STROKE_COLOR),
        'width': to_int(raw.get('width', 3), 'Độ dày nét', 1, MAX_STROKE_WIDTH),
        'points': points,
    }


def _save_strokes(chart, user, rows):
    if not isinstance(rows, list):
        raise ChartError('Danh sách nét vẽ không hợp lệ.')
    if len(rows) > MAX_STROKES:
        raise ChartError(f'Tối đa {MAX_STROKES} nét vẽ trên một sơ đồ.')
    strokes = []
    for i, raw in enumerate(rows, 1):
        try:
            strokes.append(ChartStroke(chart=chart, created_by=user, **_clean_stroke(raw)))
        except ChartError as e:
            raise ChartError(f'Nét vẽ thứ {i}: {e}') from None
    chart.strokes.all().delete()
    ChartStroke.objects.bulk_create(strokes)


# ── Lưu sơ đồ ──

def money(value):
    return None if value is None else int(value)


def _snapshot(chart):
    markers = []
    for m in chart.markers.all():
        row = {k: getattr(m, k) for k in MARKER_FIELDS}
        row.update(id=m.id, unit_price=money(m.unit_price), created_by_id=m.created_by_id)
        markers.append(row)
    return {
        'summary': chart.summary,
        'markers': markers,
        'strokes': list(chart.strokes.values('map', 'side', 'color', 'width', 'points')),
    }


def save_chart(chart, user, data):
    """Lưu cả sơ đồ. Raise ChartError (400), ChartConflict (409), TreatmentChart.DoesNotExist (404)."""
    if not isinstance(data, dict):
        raise ChartError('Dữ liệu gửi lên không hợp lệ.')
    if data.get('version') is None:
        raise ChartError('Thiếu phiên bản sơ đồ (version).')
    version = to_int(data['version'], 'Phiên bản sơ đồ')

    with transaction.atomic():
        # SQLite bỏ qua select_for_update, nên giành phiên bản bằng UPDATE có điều kiện trước tiên:
        # người lưu sau phải chờ, rồi thấy version đã đổi.
        live = TreatmentChart.objects.filter(pk=chart.pk, is_deleted=False)
        claimed = live.filter(version=version).update(version=F('version') + 1)
        locked = live.select_for_update().get()
        if not claimed:
            raise ChartConflict(locked.version)

        if 'summary' in data:
            locked.summary = clean_text(data['summary'], 'Tóm tắt')
        if 'markers' in data:
            _save_markers(locked, user, data['markers'])
        if 'strokes' in data:
            _save_strokes(locked, user, data['strokes'])
        locked.updated_by = user
        # Sơ đồ ngày cũ giữ luật lúc đó, để tổng đã báo khách không tự đổi khi sửa cài đặt.
        if not locked.billing_rules or locked.chart_date >= timezone.localdate():
            locked.billing_rules = current_billing_rules()
        locked.save(update_fields=['summary', 'billing_rules', 'updated_by', 'updated_at'])
        ChartRevision.objects.create(chart=locked, version=locked.version, snapshot=_snapshot(locked), saved_by=user)
    return locked


def mark_done(customer_id, date, service_ids, user):
    """Buổi làm xong thì mốc Kế hoạch của dịch vụ đó thành Đã làm."""
    chart = TreatmentChart.objects.filter(customer_id=customer_id, chart_date=date, is_deleted=False).first()
    if not chart or not chart.markers.filter(kind='dich_vu', state='ke_hoach', service_id__in=service_ids).exists():
        return
    TreatmentChart.objects.filter(pk=chart.pk).update(version=F('version') + 1, updated_by=user, updated_at=timezone.now())
    chart.markers.filter(kind='dich_vu', state='ke_hoach', service_id__in=service_ids).update(state='da_lam', updated_at=timezone.now())
    chart = TreatmentChart.objects.get(pk=chart.pk)
    ChartRevision.objects.create(chart=chart, version=chart.version, snapshot=_snapshot(chart), saved_by=user)


# ── Tổng kế hoạch ──

def map_settings():
    """Cài đặt của mọi loại sơ đồ; loại chưa có dòng cấu hình thì dùng mặc định."""
    saved = {s.map: s for s in ChartMapSetting.objects.all()}
    return [saved.get(key) or ChartMapSetting(map=key, billing=DEFAULT_BILLING[key]) for key, _ in MAPS]


def current_billing_rules():
    return {
        'maps': {s.map: {'billing': s.billing, 'merge_sides': s.merge_sides,
                         'merge_front_back': s.merge_front_back} for s in map_settings()},
        'services': {str(k): v for k, v in ChartServiceRule.objects.values_list('service_id', 'billing')},
    }


def save_settings(data):
    """Sửa cài đặt. data = {'maps': {'cothe': {...}}, 'services': {'<id>': 'mot_lan' | 'theo_vung' | ''}}."""
    if not isinstance(data, dict):
        raise ChartError('Dữ liệu gửi lên không hợp lệ.')
    maps, services = data.get('maps', {}), data.get('services', {})
    if not isinstance(maps, dict) or not isinstance(services, dict):
        raise ChartError('Dữ liệu gửi lên không hợp lệ.')

    with transaction.atomic():
        current = {s.map: s for s in map_settings()}
        for key, values in maps.items():
            if key not in current or not isinstance(values, dict):
                raise ChartError('Loại sơ đồ không hợp lệ.')
            row = current[key]
            if 'billing' in values:
                row.billing = clean_choice(values['billing'], BILLINGS, 'Cách tính tiền')
            for flag in ('is_active', 'merge_sides', 'merge_front_back'):
                if flag in values:
                    if not isinstance(values[flag], bool):
                        raise ChartError('Giá trị bật/tắt không hợp lệ.')
                    setattr(row, flag, values[flag])
            row.save()

        rules = {to_int(k, 'Dịch vụ', minimum=1): clean_choice(v, BILLINGS, 'Cách tính tiền', blank=True)
                 for k, v in services.items()}
        if len(Service.objects.in_bulk(rules)) != len(rules):
            raise ChartError('Dịch vụ không tồn tại.')
        for service_id, billing in rules.items():
            if billing:
                ChartServiceRule.objects.update_or_create(service_id=service_id, defaults={'billing': billing})
            else:
                ChartServiceRule.objects.filter(service_id=service_id).delete()


def billing_region(map_key, zone, service_id, rules):
    """Khoá gom tiền của một mốc: các mốc cùng khoá chỉ tính 1 lần.
    Cách tính riêng của dịch vụ thắng cách tính của loại sơ đồ."""
    own = rules['services'].get(str(service_id))
    if own == 'mot_lan':
        return ('', '')  # 1 lần cho cả sơ đồ, kể cả khi đánh dấu trên nhiều loại
    rule = rules['maps'][map_key]
    if (own or rule['billing']) == 'mot_lan':
        return (map_key, '')
    merged = ('lr' if rule['merge_sides'] else '') + ('fb' if rule['merge_front_back'] else '')
    sides = SIDE_RE.search(zone)
    if sides and merged:
        kept = [s for s in sides.group()[1:].split('_') if s not in merged]
        zone = '_'.join([zone[:sides.start()], *kept])
    return (map_key, zone)


def plan_summary(chart):
    """Chi phí dự kiến: chỉ tính mốc dịch vụ ở trạng thái Kế hoạch, theo luật đã chụp của sơ đồ."""
    rules = chart.billing_rules or current_billing_rules()
    markers = [m for m in chart.markers.all() if m.kind == 'dich_vu' and m.state == 'ke_hoach']
    # Service.unit_price không cho rỗng nên giá 0 nghĩa là chưa đặt giá; mốc có giá được xét trước.
    lines, line_of_region, first_at = {}, {}, {}
    for at, m in sorted(enumerate(markers), key=lambda x: not x[1].unit_price):
        price = money(m.unit_price) or None
        service_key = m.service_id or m.item_name
        region = (service_key, billing_region(m.map, m.zone, m.service_id, rules))
        line = line_of_region.get(region)
        if line is None:
            line_key = (service_key, m.map, price)
            first_at.setdefault(line_key, at)
            line = lines.setdefault(line_key, {
                'service': m.service_id, 'name': m.item_name, 'unit_price': price,
                'quantity': 0, 'amount': None, 'zones': [], 'map': m.map,
            })
            line['quantity'] += 1
            line_of_region[region] = line
        if m.zone_name not in line['zones']:
            line['zones'].append(m.zone_name)

    items = [lines[key] for key in sorted(lines, key=first_at.get)]  # giữ thứ tự đánh dấu
    for line in items:
        if line['unit_price'] is not None:
            line['amount'] = line['unit_price'] * line['quantity']
    return {
        'items': items,
        'total': sum(line['amount'] or 0 for line in items),
        'unpriced': sum(line['amount'] is None for line in items),
    }
