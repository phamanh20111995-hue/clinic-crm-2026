from django.db import transaction
from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ROLE_CHOICES, User
from apps.audit.services import diff, log

from .models import CustomRole, RolePermission
from .registry import GROUPS, OWNER, PERMS, clean_value, default_perms
from .services import base_role, can, clear_cache, custom_roles, role_perms

_NAME = {p.code: f'{l}: {p.label}' for l, _, items in GROUPS for p in items}      # nhật ký ghi tên, không ghi mã
_ORDER = (OWNER, 'QUAN_LY', 'KE_TOAN', 'THU_NGAN', 'LE_TAN', 'LEAD_SALE', 'SALE', 'LEAD_TELE', 'TELE', 'LEAD_CSKH', 'CSKH', 'LEAD_MKT', 'MKT',
          'LEAD_TRUC_PAGE', 'TRUC_PAGE', 'LEAD_SEEDING', 'SEEDING', 'BS', 'KTV', 'KHAC')
RANK = {None: 0, False: 0, 'mine': 1, 'team': 2, 'all': 3, True: 3}


def needs(code):
    """Lớp quyền DRF: permission_classes = [IsAuthenticated, needs('users.manage')]"""
    class Needs(BasePermission):
        message = f'Bạn không có quyền: {PERMS[code].label}.'

        def has_permission(self, request, view):
            return can(request.user, code)
    return Needs


def _labels():
    """{mã: tên} mọi vai, vai tự tạo xếp cuối."""
    fixed = dict(ROLE_CHOICES)
    order = sorted(fixed, key=lambda r: _ORDER.index(r) if r in _ORDER else len(_ORDER))
    return {**{r: fixed[r] for r in order}, **{c: x.name for c, x in custom_roles().items()}}


def _count(role):
    custom = Q(custom_role=role) if role in custom_roles() else Q(role=role) & ~Q(custom_role__in=list(custom_roles()))
    return User.objects.filter(custom, is_active=True).count()


def _row(role, label):
    base = base_role(role)
    return {'role': role, 'label': label, 'locked': role == OWNER, 'users': _count(role), 'base': base if base != role else None,
            'perms': role_perms(role), 'defaults': role_perms(OWNER) if role == OWNER else default_perms(base)}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('roles.update')])
def roles_view(request):
    clear_cache()
    return Response({
        'groups': [{'code': g, 'label': l, 'perms': [{'code': p.code, 'label': p.label, 'scoped': p.scoped, 'help': p.help} for p in items]}
                   for l, g, items in GROUPS],
        'roles': [_row(r, label) for r, label in _labels().items()],
        'bases': [{'value': r, 'label': l} for r, l in _labels().items() if r != OWNER and r not in custom_roles()],
    })


def _check_grant(me, before, after):
    """Không ai cấp được quyền mà mình không có."""
    if me.role == OWNER:
        return
    mine = role_perms(me.role_key)
    over = [PERMS[k].label for k, v in after.items() if RANK[v] > RANK[before[k]] and RANK[v] > RANK[mine[k]]]
    if over:
        raise PermissionDenied(f'Bạn không cấp được quyền mà mình không có: {", ".join(over)}.')


def _role_name(raw, current=None):
    name = ' '.join(str(raw or '').split())
    if not name or len(name) > 60:
        raise ValidationError({'detail': 'Nhập tên vai, tối đa 60 ký tự.'})
    if any(name.lower() == label.lower() for code, label in _labels().items() if code != current):
        raise ValidationError({'detail': f'Đã có vai "{name}".'})
    return name


@api_view(['POST'])
@permission_classes([IsAuthenticated, needs('roles.update')])
def custom_role_create(request):
    """POST {name, base}. Vai mới chép quyền hiện tại của vai gốc."""
    clear_cache()
    name, base = _role_name(request.data.get('name')), request.data.get('base')
    if base == OWNER or base not in dict(ROLE_CHOICES):
        raise ValidationError({'detail': 'Chọn vai gốc.'})
    perms = role_perms(base)
    _check_grant(request.user, dict.fromkeys(perms, False), perms)
    with transaction.atomic():
        n = 1
        while CustomRole.objects.filter(code=f'VAI_{n}').exists() or User.objects.filter(custom_role=f'VAI_{n}').exists():
            n += 1
        role = CustomRole.objects.create(code=f'VAI_{n}', name=name, base=base)
        RolePermission.objects.update_or_create(role=role.code, defaults={'perms': perms, 'updated_by': request.user})
        log(request.user, 'role.create', role, summary=f'{name} (dựa trên {_labels()[base]})')
    clear_cache()
    return Response(_row(role.code, name), status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, needs('roles.update')])
def custom_role_detail(request, role):
    clear_cache()
    item = CustomRole.objects.filter(code=role).first()
    if not item:
        return Response({'detail': 'Vai này không còn.'}, status=404)
    with transaction.atomic():
        if request.method == 'DELETE':
            holders = User.objects.filter(custom_role=role).count()
            if holders:
                raise ValidationError({'detail': f'Còn {holders} tài khoản giữ vai này. Đổi vai cho họ trước rồi xoá.'})
            RolePermission.objects.filter(role=role).delete()
            log(request.user, 'role.delete', item, summary=item.name)
            item.delete()
        else:
            old, item.name = item.name, _role_name(request.data.get('name'), role)
            item.save()
            if old != item.name:
                log(request.user, 'role.rename', item, summary=old, changes={'name': [old, item.name]})
    clear_cache()
    return Response(status=204) if request.method == 'DELETE' else Response(_row(role, item.name))


@api_view(['PUT', 'DELETE'])
@permission_classes([IsAuthenticated, needs('roles.update')])
def role_detail(request, role):
    """PUT {perms: {mã: giá trị}} chỉ gửi quyền thay đổi cũng được. DELETE = về mặc định."""
    labels = _labels()
    if role not in labels:
        return Response({'detail': 'Không có vai trò này.'}, status=404)
    if role == OWNER:
        raise ValidationError({'detail': 'Chủ doanh nghiệp luôn đủ quyền, không sửa được.'})
    with transaction.atomic():
        clear_cache()
        row = RolePermission.objects.select_for_update().filter(role=role).first()
        before = role_perms(role)
        if request.method == 'DELETE':
            after = default_perms(base_role(role))
        else:
            changes = request.data.get('perms')
            if not isinstance(changes, dict):
                raise ValidationError({'detail': 'Không có gì để lưu.'})
            try:
                after = {**before, **{k: clean_value(k, v) for k, v in changes.items()}}
            except ValueError as e:
                raise ValidationError({'detail': str(e)})
        me = request.user
        if me.role != OWNER and role == me.role_key and not after['roles.update']:
            raise ValidationError({'detail': 'Không tự tắt quyền sửa Phân quyền của chính mình được.'})
        _check_grant(me, before, after)
        delta = diff(before, after)
        if delta:
            row = row or RolePermission(role=role)
            row.perms, row.updated_by = after, me
            row.save()
            log(me, 'role.update', row, summary=f'Quyền của {labels[role]}', changes={_NAME[k]: v for k, v in delta.items()})
        clear_cache()
    transaction.on_commit(clear_cache)
    return Response(_row(role, labels[role]))
