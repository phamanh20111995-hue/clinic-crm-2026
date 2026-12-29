import os

from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic
from apps.accounts.scoping import accessible_clinic_ids, get_active_clinic
from apps.appointments.models import Appointment
from apps.services.models import Service

from .access import can_manage_catalog, can_remove, can_write, get_chart_for, get_customer_for, sees_price
from .models import (
    BILLINGS, GROUPS, MAPS, PATTERNS, SEVERITIES, STATES,
    ChartCondition, ChartMarker, ChartMedia, ChartNotePreset, ChartQuickTemplate, ChartServiceRule,
    ChartStroke, TreatmentChart,
)
from .services import (
    ZONE_RE, ChartConflict, ChartError, clean_choice, clean_color, clean_text, clean_zone, clean_zone_name,
    current_billing_rules, map_settings, money, plan_summary, save_chart, save_settings, to_id, to_int,
)

MB = 1024 * 1024
IMAGE_TYPES = {
    '.jpg': ('image/jpeg', 'image/jpg'),
    '.jpeg': ('image/jpeg', 'image/jpg'),
    '.png': ('image/png',),
    '.webp': ('image/webp',),
}
VIDEO_TYPES = {
    '.mp4': ('video/mp4',),
    '.mov': ('video/quicktime',),
    '.webm': ('video/webm',),
}


def _bad(message):
    return Response({'detail': str(message)}, status=400)


def _forbidden():
    return Response({'detail': 'Bạn không có quyền thực hiện thao tác này.'}, status=403)


def _chart_not_found():
    return Response({'detail': 'Không tìm thấy sơ đồ.'}, status=404)


def _customer_not_found():
    return Response({'detail': 'Không tìm thấy khách hàng.'}, status=404)


def _name(user):
    return getattr(user, 'display_name', '') if user else ''


# ── Serialize ──

def _serialize_map(s):
    return {'map': s.map, 'name': s.get_map_display(), 'is_active': s.is_active, 'billing': s.billing,
            'merge_sides': s.merge_sides, 'merge_front_back': s.merge_front_back}


def _serialize_condition(c):
    return {'id': c.id, 'group': c.group, 'code': c.code, 'name': c.name, 'color': c.color,
            'pattern': c.pattern, 'order': c.order, 'is_active': c.is_active}


def _serialize_template(t):
    return {
        'id': t.id, 'group': t.group, 'condition': t.condition_id, 'condition_name': t.condition.name,
        'color': t.condition.color, 'pattern': t.condition.pattern,
        'state': t.state, 'state_display': t.get_state_display(),
        'severity': t.severity, 'severity_display': t.get_severity_display(),
        'order': t.order, 'is_active': t.is_active,
    }


def _serialize_note(n):
    return {'id': n.id, 'text': n.text, 'order': n.order, 'is_active': n.is_active}


def _serialize_marker(m, price=True):
    return {
        'id': m.id, 'map': m.map, 'zone': m.zone, 'zone_name': m.zone_name, 'kind': m.kind,
        'condition': m.condition_id, 'service': m.service_id, 'item_name': m.item_name,
        'color': m.color, 'pattern': m.pattern, 'severity': m.severity, 'state': m.state,
        'surfaces': m.surfaces, 'product': m.product, 'dose': m.dose, 'note': m.note,
        'unit_price': money(m.unit_price) if price else None, 'order': m.order,
        'created_by': m.created_by_id, 'created_by_name': _name(m.created_by),
        'created_at': m.created_at, 'updated_at': m.updated_at,
    }


def _serialize_stroke(s):
    return {'id': s.id, 'map': s.map, 'side': s.side, 'color': s.color, 'width': s.width, 'points': s.points}


def _serialize_media(m, request):
    return {
        'id': m.id, 'map': m.map, 'zone': m.zone, 'zone_name': m.zone_name,
        'file_url': request.build_absolute_uri(m.file.url), 'media_type': m.media_type, 'caption': m.caption,
        'uploaded_by': m.uploaded_by_id, 'uploaded_by_name': _name(m.uploaded_by), 'uploaded_at': m.uploaded_at,
    }


def _detail(chart_id, request):
    price = sees_price(request.user)
    chart = (TreatmentChart.objects
             .select_related('customer', 'clinic', 'created_by', 'updated_by')
             .prefetch_related('markers__created_by', 'strokes', 'media__uploaded_by')
             .get(pk=chart_id))
    return {
        'id': chart.id,
        'customer': chart.customer_id,
        'customer_name': chart.customer.full_name,
        'appointment': chart.appointment_id,
        'clinic': chart.clinic_id,
        'clinic_name': chart.clinic.name if chart.clinic else '',
        'chart_date': chart.chart_date,
        'summary': chart.summary,
        'version': chart.version,
        'created_by': chart.created_by_id,
        'created_by_name': _name(chart.created_by),
        'updated_by_name': _name(chart.updated_by),
        'created_at': chart.created_at,
        'updated_at': chart.updated_at,
        'markers': [_serialize_marker(m, price) for m in chart.markers.all()],
        'strokes': [_serialize_stroke(s) for s in chart.strokes.all()],
        'media': [_serialize_media(m, request) for m in chart.media.all()],
        'plan': plan_summary(chart) if price else None,
        'billing_rules': chart.billing_rules or current_billing_rules(),
        'can_write': can_write(request.user),
    }


# ── Danh mục ──

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def catalog(request):
    conditions = {key: [] for key, _ in GROUPS}
    for c in ChartCondition.objects.filter(is_active=True):
        conditions[c.group].append(_serialize_condition(c))
    templates = {key: [] for key, _ in GROUPS}
    for t in (ChartQuickTemplate.objects.filter(is_active=True, condition__is_active=True)
              .select_related('condition')):
        templates[t.group].append(_serialize_template(t))
    services = Service.objects.filter(is_active=True).select_related('category').order_by('category__name', 'name')
    return Response({
        'maps': [_serialize_map(s) for s in map_settings()],
        'conditions': conditions,
        'templates': templates,
        'note_presets': [_serialize_note(n) for n in ChartNotePreset.objects.filter(is_active=True)],
        'services': [{
            'id': s.id, 'name': s.name, 'unit_price': money(s.unit_price) if sees_price(request.user) else None,
            'category': s.category.name, 'clinic_type': s.category.clinic_type,
        } for s in services],
        'billing_rules': current_billing_rules(),
        'sees_price': sees_price(request.user),
        'can_write': can_write(request.user),
        'can_manage': can_manage_catalog(request.user),
    })


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def chart_settings(request):
    """Màn cài đặt 'Sơ đồ vùng điều trị': loại sơ đồ + cách tính tiền."""
    if not can_manage_catalog(request.user):
        return _forbidden()
    if request.method == 'PATCH':
        try:
            save_settings(request.data)
        except ChartError as e:
            return _bad(e)
    rules = dict(ChartServiceRule.objects.values_list('service_id', 'billing'))
    services = Service.objects.select_related('category').order_by('category__name', 'name')
    return Response({
        'maps': [_serialize_map(s) for s in map_settings()],
        'billings': [{'value': value, 'label': label} for value, label in BILLINGS],
        'services': [{
            'id': s.id, 'name': s.name, 'category': s.category.name, 'unit_price': money(s.unit_price),
            'is_active': s.is_active, 'billing': rules.get(s.id, ''),
        } for s in services if s.is_active or s.id in rules],
    })


def _apply_common(obj, data):
    if 'order' in data:
        obj.order = to_int(data['order'], 'Thứ tự', maximum=2 ** 31 - 1)
    if 'is_active' in data:
        if not isinstance(data['is_active'], bool):
            raise ChartError('Trạng thái sử dụng không hợp lệ.')
        obj.is_active = data['is_active']


def _apply_condition(obj, data):
    if obj.pk:
        if any(key in data and data[key] != getattr(obj, key) for key in ('group', 'code')):
            raise ChartError('Không được đổi nhóm hoặc mã của tình trạng đã có.')
    else:
        obj.group = clean_choice(data.get('group'), GROUPS, 'Nhóm')
        obj.code = clean_text(data.get('code'), 'Mã', 40, required=True)
        if not ZONE_RE.fullmatch(obj.code):
            raise ChartError('Mã chỉ gồm chữ không dấu, số và dấu gạch dưới.')
        if ChartCondition.objects.filter(group=obj.group, code=obj.code).exists():
            raise ChartError('Mã này đã có trong nhóm (có thể đang bị ẩn).')
    if not obj.pk or 'name' in data:
        obj.name = clean_text(data.get('name'), 'Tên', 100, required=True)
    if not obj.pk or 'color' in data:
        obj.color = clean_color(data.get('color'))
    if 'pattern' in data:
        obj.pattern = clean_choice(data['pattern'], PATTERNS, 'Kiểu tô')


def _apply_template(obj, data):
    if not obj.pk or 'condition' in data:
        condition = ChartCondition.objects.filter(
            pk=to_id(data.get('condition'), 'Tình trạng'), is_active=True).first()
        if not condition:
            raise ChartError('Tình trạng không tồn tại hoặc đã ngừng dùng.')
        obj.condition = condition
    if 'group' in data and data['group'] != obj.condition.group:
        raise ChartError('Tình trạng không thuộc nhóm đã chọn.')
    obj.group = obj.condition.group
    if not obj.pk or 'state' in data:
        obj.state = clean_choice(data.get('state'), STATES, 'Trạng thái')
    if 'severity' in data:
        obj.severity = clean_choice(data['severity'], SEVERITIES, 'Mức độ', blank=True)


def _apply_note(obj, data):
    if not obj.pk or 'text' in data:
        obj.text = clean_text(data.get('text'), 'Câu ghi chú', 200, required=True)


CATALOG_KINDS = {
    'conditions': (ChartCondition, _apply_condition, _serialize_condition),
    'templates': (ChartQuickTemplate, _apply_template, _serialize_template),
    'notes': (ChartNotePreset, _apply_note, _serialize_note),
}


def _save_catalog_item(obj, data, apply, serialize, status):
    try:
        if not isinstance(data, dict):
            raise ChartError('Dữ liệu gửi lên không hợp lệ.')
        apply(obj, data)
        _apply_common(obj, data)
        with transaction.atomic():
            obj.save()
    except ChartError as e:
        return _bad(e)
    except IntegrityError:
        return _bad('Mục này đã tồn tại.')
    return Response(serialize(obj), status=status)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def catalog_create(request, kind):
    if not can_manage_catalog(request.user):
        return _forbidden()
    if kind not in CATALOG_KINDS:
        return Response({'detail': 'Không tìm thấy danh mục.'}, status=404)
    model, apply, serialize = CATALOG_KINDS[kind]
    return _save_catalog_item(model(), request.data, apply, serialize, 201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def catalog_item(request, kind, pk):
    if not can_manage_catalog(request.user):
        return _forbidden()
    if kind not in CATALOG_KINDS:
        return Response({'detail': 'Không tìm thấy danh mục.'}, status=404)
    model, apply, serialize = CATALOG_KINDS[kind]
    obj = model.objects.filter(pk=pk).first()
    if not obj:
        return Response({'detail': 'Không tìm thấy mục này.'}, status=404)
    if request.method == 'DELETE':
        obj.is_active = False
        obj.save(update_fields=['is_active'])
        return Response(status=204)
    return _save_catalog_item(obj, request.data, apply, serialize, 200)


# ── Sơ đồ theo khách ──

def _pick_clinic(user, appointment):
    if appointment and appointment.clinic_id:
        return appointment.clinic
    active = get_active_clinic()
    if active is not None:
        allowed = accessible_clinic_ids(user)
        if allowed is None or active in allowed:
            clinic = Clinic.objects.filter(pk=active).first()
            if clinic:
                return clinic
    return user.home_clinic


def _parse_new_chart(customer, data):
    if not isinstance(data, dict):
        raise ChartError('Dữ liệu gửi lên không hợp lệ.')
    appointment = None
    appointment_id = to_id(data.get('appointment'), 'Lịch hẹn')
    if appointment_id:
        appointment = (Appointment.objects.filter(pk=appointment_id, customer=customer)
                       .select_related('clinic').first())
        if not appointment:
            raise ChartError('Lịch hẹn không thuộc khách hàng này.')

    raw_date = data.get('chart_date')
    if raw_date:
        try:
            chart_date = parse_date(raw_date)
        except (TypeError, ValueError):
            chart_date = None
        if not chart_date:
            raise ChartError('Ngày sơ đồ không hợp lệ (dạng YYYY-MM-DD).')
    elif appointment:
        chart_date = timezone.localdate(appointment.scheduled_at)
    else:
        chart_date = timezone.localdate()
    return chart_date, appointment


def _create_chart(request, customer):
    if not can_write(request.user):
        return _forbidden()
    try:
        chart_date, appointment = _parse_new_chart(customer, request.data)
    except ChartError as e:
        return _bad(e)

    same_day = TreatmentChart.objects.filter(customer=customer, chart_date=chart_date, is_deleted=False)
    chart, status = same_day.first(), 200
    if not chart:
        try:
            with transaction.atomic():
                chart = TreatmentChart.objects.create(
                    customer=customer, appointment=appointment, chart_date=chart_date,
                    clinic=_pick_clinic(request.user, appointment),
                    billing_rules=current_billing_rules(),
                    created_by=request.user, updated_by=request.user,
                )
            status = 201
        except IntegrityError:
            chart = same_day.first()
            if not chart:
                raise
    return Response(_detail(chart.id, request), status=status)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def customer_charts(request, customer_id):
    customer = get_customer_for(request.user, customer_id)
    if not customer:
        return _customer_not_found()
    if request.method == 'POST':
        return _create_chart(request, customer)

    charts = list(TreatmentChart.objects.filter(customer=customer, is_deleted=False)
                  .select_related('updated_by').annotate(marker_count=Count('markers')))
    used_maps = {c.id: set() for c in charts}
    for model in (ChartMarker, ChartStroke, ChartMedia):
        rows = (model.objects.filter(chart__customer=customer, chart__is_deleted=False)
                .order_by().values_list('chart_id', 'map').distinct())
        for chart_id, map_key in rows:
            used_maps.setdefault(chart_id, set()).add(map_key)
    results = [{
        'id': c.id,
        'chart_date': c.chart_date,
        'appointment': c.appointment_id,
        'summary': c.summary,
        'version': c.version,
        'marker_count': c.marker_count,
        'maps': [key for key, _ in MAPS if key in used_maps[c.id]],
        'updated_at': c.updated_at,
        'updated_by_name': _name(c.updated_by),
    } for c in charts]
    return Response({'results': results, 'count': len(results)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def zone_history(request, customer_id):
    customer = get_customer_for(request.user, customer_id)
    if not customer:
        return _customer_not_found()
    try:
        map_key = clean_choice(request.query_params.get('map'), MAPS, 'Bản đồ')
        zone = clean_zone(map_key, request.query_params.get('zone'))
    except ChartError as e:
        return _bad(e)
    markers = (ChartMarker.objects
               .filter(chart__customer=customer, chart__is_deleted=False, map=map_key, zone=zone)
               .select_related('chart', 'created_by').order_by('-chart__chart_date', '-id'))
    results = [{
        'chart_id': m.chart_id,
        'chart_date': m.chart.chart_date,
        'kind': m.kind,
        'item_name': m.item_name,
        'color': m.color,
        'pattern': m.pattern,
        'severity': m.severity,
        'state': m.state,
        'note': m.note,
        'dose': m.dose,
        'product': m.product,
        'created_by_name': _name(m.created_by),
    } for m in markers]
    return Response({'results': results, 'count': len(results)})


# ── Chi tiết sơ đồ ──

@api_view(['GET', 'PUT', 'DELETE'])
@permission_classes([IsAuthenticated])
def chart_detail(request, pk):
    chart = get_chart_for(request.user, pk)
    if not chart:
        return _chart_not_found()

    if request.method == 'PUT':
        if not can_write(request.user):
            return _forbidden()
        try:
            save_chart(chart, request.user, request.data)
        except ChartError as e:
            return _bad(e)
        except ChartConflict as e:
            return Response({'detail': str(e), 'version': e.version}, status=409)
        except TreatmentChart.DoesNotExist:
            return _chart_not_found()

    if request.method == 'DELETE':
        if not can_remove(request.user, chart.created_by_id):
            return _forbidden()
        chart.is_deleted = True
        chart.updated_by = request.user
        chart.save(update_fields=['is_deleted', 'updated_by', 'updated_at'])
        return Response(status=204)

    return Response(_detail(chart.id, request))


# ── Ảnh / video ──

def _check_file(upload):
    if not upload:
        raise ChartError('Chưa chọn tệp hoặc tệp rỗng.')
    ext = os.path.splitext(upload.name)[1].lower()
    content_type = (upload.content_type or '').lower()
    if content_type in IMAGE_TYPES.get(ext, ()):
        media_type, limit = 'image', 10
    elif content_type in VIDEO_TYPES.get(ext, ()):
        media_type, limit = 'video', 50
    else:
        raise ChartError('Chỉ nhận ảnh jpg, png, webp hoặc video mp4, mov, webm.')
    if upload.size > limit * MB:
        raise ChartError(f'Tệp quá lớn, tối đa {limit}MB.')
    return media_type


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def chart_media_upload(request, pk):
    chart = get_chart_for(request.user, pk)
    if not chart:
        return _chart_not_found()
    if not can_write(request.user):
        return _forbidden()
    upload = request.FILES.get('file')
    try:
        map_key = clean_choice(request.data.get('map'), MAPS, 'Bản đồ')
        zone = clean_zone(map_key, request.data.get('zone'))
        zone_name = clean_zone_name(request.data.get('zone_name'), zone)
        caption = clean_text(request.data.get('caption'), 'Chú thích', 200)
        media_type = _check_file(upload)
    except ChartError as e:
        return _bad(e)
    media = ChartMedia.objects.create(
        chart=chart, map=map_key, zone=zone, zone_name=zone_name, file=upload,
        media_type=media_type, caption=caption, uploaded_by=request.user,
    )
    return Response(_serialize_media(media, request), status=201)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def chart_media_delete(request, pk):
    media = ChartMedia.objects.filter(pk=pk).first()
    if not media or not get_chart_for(request.user, media.chart_id):
        return Response({'detail': 'Không tìm thấy tệp.'}, status=404)
    if not can_remove(request.user, media.uploaded_by_id):
        return _forbidden()
    storage, name = media.file.storage, media.file.name
    media.delete()
    transaction.on_commit(lambda: storage.delete(name))
    return Response(status=204)
