from django.db import transaction
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ROLE_CHOICES, Clinic
from apps.accounts.scoping import accessible_clinic_ids, get_active_clinic
from apps.audit.services import diff, log, snapshot
from apps.chat.events import EVENTS
from apps.customers.models import CareRule
from apps.duyet.registry import FLOWS
from apps.duyet.services import is_approver
from apps.quyen.services import can, role_perms
from apps.services.models import Service

from .catalog import KINDS, make_code
from .codes import TARGETS, preview_code
from .models import CatalogItem
from .registry import SETTINGS
from .services import can_edit_settings, catalog_items, clear_cache, get_setting, is_overridden, save_settings


class CanEditSettings(BasePermission):
    message = 'Bạn không có quyền sửa Cài đặt.'

    def has_permission(self, request, view):
        return can_edit_settings(request.user)


def _parts(user):
    """Người không sửa được cả Cài đặt nhưng được sửa riêng phần Marketing, Seeding, Trực page: các đầu mã cài đặt, danh mục. Sửa được hết thì None."""
    if can_edit_settings(user):
        return None
    own = ('mkt.', 'mkt_') if can(user, 'mkt.settings') else ('mkt.seed_', 'mkt_seed_') if can(user, 'seed.settings') else ()
    return own + (('inbox.', 'inbox_') if can(user, 'inbox.settings') else ())


class CanEditCatalog(CanEditSettings):
    def has_permission(self, request, view):
        p = _parts(request.user)
        return p is None or bool(p) and view.kwargs.get('kind', '').startswith(p)


class CanEditAnySettings(CanEditSettings):
    def has_permission(self, request, view):
        return _parts(request.user) != ()


def _clinic_param(request, raw):
    """'' / None = toàn hệ. Cơ sở ngoài phạm vi của người dùng thì từ chối."""
    if raw in (None, '', 'all'):
        return None
    try:
        cid = int(raw)
    except (TypeError, ValueError):
        raise ValidationError({'detail': 'Cơ sở không hợp lệ.'})
    allowed = accessible_clinic_ids(request.user)
    if not Clinic.objects.filter(pk=cid).exists() or (allowed is not None and cid not in allowed):
        raise ValidationError({'detail': 'Cơ sở không tồn tại hoặc ngoài phạm vi của bạn.'})
    return cid


def _item(i, used=None):
    d = {'id': i.id, 'code': i.code, 'name': i.name, 'color': i.color, 'order': i.order,
         'is_active': i.is_active, 'is_system': i.is_system, 'data': i.data}
    if used is not None:
        d['used'] = used
    return d


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def bootstrap(request):
    """Mọi màn gọi 1 lần: giá trị cài đặt của cơ sở đang xem + các danh mục."""
    clinic = get_active_clinic() or request.user.home_clinic_id
    return Response({
        'can_edit': can_edit_settings(request.user),
        'perms': {k: v for k, v in role_perms(request.user.role_key).items() if v},
        'role_name': request.user.get_role_display() if request.user.role_key != request.user.role else None,
        'approver': {code: is_approver(request.user, code) for code in FLOWS},
        'settings': {k: get_setting(k, clinic) for k in SETTINGS if not k.startswith('code.')},
        'catalogs': {k: [_item(i) for i in catalog_items(k)] for k in KINDS},
    })


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated, CanEditAnySettings])
def settings_view(request):
    """GET ?clinic= · PATCH {clinic, values: {key: giá trị | null}}"""
    part = _parts(request.user)
    if request.method == 'PATCH':
        clinic = _clinic_param(request, request.data.get('clinic'))
        values = request.data.get('values')
        if not isinstance(values, dict) or not values:
            raise ValidationError({'detail': 'Không có gì để lưu.'})
        if part and any(not k.startswith(part) for k in values):
            raise PermissionDenied(CanEditSettings.message)
        save_settings(request.user, values, clinic)
    else:
        clinic = _clinic_param(request, request.query_params.get('clinic'))
    return Response({k: {
        'label': d.label, 'value': get_setting(k, clinic), 'default': d.default, 'per_clinic': d.per_clinic, 'owner_only': d.owner_only,
        'overridden': clinic is not None and is_overridden(k, clinic),
    } for k, d in SETTINGS.items() if not part or k.startswith(part)})


@api_view(['GET'])
@permission_classes([IsAuthenticated, CanEditSettings])
def codes_view(request):
    allowed = accessible_clinic_ids(request.user)
    clinics = Clinic.objects.all() if allowed is None else Clinic.objects.filter(pk__in=allowed)
    return Response([{
        'kind': kind, 'key': f'code.{kind}', 'label': SETTINGS[f'code.{kind}'].label,
        'per_clinic': SETTINGS[f'code.{kind}'].per_clinic,
        'rule': get_setting(f'code.{kind}'), 'next': preview_code(kind),
        'clinics': [{'clinic': c.id, 'name': c.name, 'rule': get_setting(f'code.{kind}', c.id), 'next': preview_code(kind, c.id)}
                    for c in clinics if is_overridden(f'code.{kind}', c.id)],
    } for kind in TARGETS])


@api_view(['GET'])
@permission_classes([IsAuthenticated, CanEditSettings])
def events_view(request):
    """Các việc có thông báo + mặc định; giá trị đang dùng nằm ở cài đặt notify.rules."""
    return Response({
        'events': [{'code': c, 'label': e.label, 'person': e.person, 'default': {'person': bool(e.person), 'roles': list(e.roles)}}
                   for c, e in EVENTS.items()],
        'roles': [{'code': r, 'label': l} for r, l in ROLE_CHOICES],
    })


# ---- danh mục ----
class CatalogInput(serializers.Serializer):
    name = serializers.CharField(max_length=100, error_messages={'blank': 'Nhập tên.', 'required': 'Nhập tên.'})
    color = serializers.RegexField(r'^#[0-9a-fA-F]{6}$', required=False, allow_blank=True, error_messages={'invalid': 'Màu không hợp lệ.'})
    order = serializers.IntegerField(min_value=0, max_value=9999, required=False)
    is_active = serializers.BooleanField(required=False)
    data = serializers.DictField(required=False)


def _kind(kind):
    if kind not in KINDS:
        raise ValidationError({'detail': 'Không có danh mục này.'})
    return KINDS[kind]


def _clean_item(kind, k, payload, instance=None):
    s = CatalogInput(data=payload, partial=instance is not None)
    if not s.is_valid():
        raise ValidationError({'detail': ' '.join(str(e) for errs in s.errors.values() for e in errs)})
    v = s.validated_data
    if 'name' in v and CatalogItem.objects.filter(kind=kind, name__iexact=v['name']).exclude(pk=instance and instance.pk).exists():
        raise ValidationError({'detail': f'Đã có "{v["name"]}" trong danh mục.'})
    if instance and instance.is_system and v.get('is_active') is False:
        raise ValidationError({'detail': f'"{instance.name}" là mục hệ thống cần dùng, không ngưng được.'})
    if instance and instance.is_active and v.get('is_active') is False and k.busy and k.busy(instance):
        raise ValidationError({'detail': k.busy(instance)})
    if not k.has_color:
        v.pop('color', None)
    if k.clean_data and ('data' in v or instance is None):
        try:
            v['data'] = k.clean_data(v.get('data') or {}, instance)
        except ValueError as e:
            raise ValidationError({'detail': str(e)})
    elif not k.clean_data:
        v.pop('data', None)
    return v


FIELDS = ('name', 'color', 'order', 'is_active', 'data')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, CanEditCatalog])
def catalog_list(request, kind):
    k = _kind(kind)
    if request.method == 'POST':
        with transaction.atomic():
            v = _clean_item(kind, k, request.data)
            taken = set(CatalogItem.objects.filter(kind=kind).values_list('code', flat=True))
            if 'order' not in v:
                v['order'] = max([i.order for i in CatalogItem.objects.filter(kind=kind)], default=-1) + 1
            item = CatalogItem.objects.create(kind=kind, code=make_code(v['name'], taken), **v)
            log(request.user, 'catalog.create', item, summary=f'{k.label}: {item.name}')
        clear_cache()
        return Response(_item(item, 0), status=201)
    return Response([_item(i, k.used(i) if k.used else None) for i in CatalogItem.objects.filter(kind=kind)])


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, CanEditCatalog])
def catalog_detail(request, kind, pk):
    k = _kind(kind)
    with transaction.atomic():
        item = CatalogItem.objects.select_for_update().filter(kind=kind, pk=pk).first()
        if not item:
            return Response({'detail': 'Mục này không còn.'}, status=404)
        used = k.used(item) if k.used else 0
        if request.method == 'DELETE':
            if item.is_system:
                raise ValidationError({'detail': f'"{item.name}" là mục hệ thống cần dùng, không xoá được.'})
            if used:
                raise ValidationError({'detail': f'"{item.name}" đang dùng ở {used} chỗ. Hãy ngưng dùng thay vì xoá.'})
            log(request.user, 'catalog.delete', item, summary=f'{k.label}: {item.name}')
            item.delete()
            clear_cache()
            return Response(status=204)
        before, old_name = snapshot(item, FIELDS), item.name
        for f, v in _clean_item(kind, k, request.data, item).items():
            setattr(item, f, v)
        item.save()
        if item.name != old_name and k.on_rename:
            k.on_rename(item, old_name)
        changes = diff(before, snapshot(item, FIELDS))
        if changes:
            log(request.user, 'catalog.update', item, summary=f'{k.label}: {old_name}', changes=changes)
    clear_cache()
    return Response(_item(item, used if k.used else None))


# ---- nhịp chăm sóc (dùng bảng CareRule có sẵn) ----
CARE_FIELDS = ('care_days', 'rebook_days', 'risk_days')


class CareInput(serializers.Serializer):
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all(), allow_null=True)
    care_days = serializers.IntegerField(min_value=1, max_value=365)
    rebook_days = serializers.IntegerField(min_value=1, max_value=365)
    risk_days = serializers.IntegerField(min_value=1, max_value=365)


def _care_rows():
    from apps.customers.care import get_care_rule, get_touches
    rows = list(CareRule.objects.select_related('service').filter(service__isnull=False).order_by('service__name'))
    return [{'service': s and s.pk, 'service_name': s.name if s else 'Mặc định', **dict(zip(CARE_FIELDS, get_care_rule(s))), 'touches': get_touches(s)} for s in [None, *(r.service for r in rows)]]


def _touches(raw):
    """[{days, name, way: goi|tin|lich, text}], ngày tăng dần."""
    from apps.customers.care import WAYS
    if not isinstance(raw, list) or not 1 <= len(raw) <= 8:
        raise ValidationError({'detail': 'Cần từ 1 đến 8 mốc hỏi thăm.'})
    out = []
    for n, t in enumerate(raw, 1):
        d = t.get('days') if isinstance(t, dict) else None
        if isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 365:
            raise ValidationError({'detail': f'Mốc {n}: nhập số ngày từ 1 đến 365.'})
        name, way = str(t.get('name') or '').strip()[:40], t.get('way') or 'goi'
        if not name or way not in WAYS:
            raise ValidationError({'detail': f'Mốc {n}: nhập tên và chọn cách làm.'})
        out.append({'days': d, 'name': name, 'way': way, 'text': str(t.get('text') or '').strip()[:1000]})
    out.sort(key=lambda t: t['days'])
    if len({t['days'] for t in out}) < len(out):
        raise ValidationError({'detail': 'Hai mốc không được cùng một ngày.'})
    return out


@api_view(['GET', 'PUT', 'DELETE'])
@permission_classes([IsAuthenticated, CanEditSettings])
def care_rules(request):
    """PUT {service|null, touches, rebook_days, risk_days} · DELETE ?service=id (quay về mặc định)"""
    if request.method == 'PUT':
        touches = _touches(request.data['touches']) if 'touches' in request.data else None
        s = CareInput(data={**request.data, **({'care_days': touches[0]['days']} if touches else {})})
        if not s.is_valid():
            raise ValidationError({'detail': 'Chọn dịch vụ và nhập số ngày từ 1 đến 365.'})
        v = s.validated_data
        if not v['care_days'] < v['rebook_days'] < v['risk_days']:
            raise ValidationError({'detail': 'Số ngày phải tăng dần: mốc hỏi thăm đầu, rồi nhắc đặt lịch, rồi nguy cơ rơi.'})
        with transaction.atomic():
            rule = CareRule.objects.filter(service=v['service']).first()
            fields = (*CARE_FIELDS, 'touches')
            before = snapshot(rule, fields) if rule else dict.fromkeys(fields)
            rule = rule or CareRule(service=v['service'])
            for f in CARE_FIELDS:
                setattr(rule, f, v[f])
            rule.touches = touches or []
            rule.save()
            changes = diff(before, snapshot(rule, fields))
            if changes:
                log(request.user, 'care_rule.update', rule, changes=changes,
                    summary=f'Nhịp chăm sóc: {rule.service.name if rule.service else "Mặc định"}')
    elif request.method == 'DELETE':
        rule = CareRule.objects.filter(service_id=request.query_params.get('service') or 0).select_related('service').first()
        if not rule:
            return Response({'detail': 'Dịch vụ này không cài riêng.'}, status=404)
        with transaction.atomic():
            log(request.user, 'care_rule.delete', rule, summary=f'Nhịp chăm sóc: {rule.service.name}')
            rule.delete()
    return Response(_care_rows())
