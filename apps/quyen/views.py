from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ROLE_CHOICES, User
from apps.audit.services import diff, log

from .models import RolePermission
from .registry import GROUPS, OWNER, PERMS, clean_value, default_perms
from .services import can, clear_cache, role_perms

_NAME = {p.code: f'{l}: {p.label}' for l, _, items in GROUPS for p in items}      # nhật ký ghi tên, không ghi mã
_ORDER = (OWNER, 'QUAN_LY', 'KE_TOAN', 'LE_TAN', 'LEAD_SALE', 'SALE', 'LEAD_TELE', 'TELE', 'LEAD_CSKH', 'CSKH', 'LEAD_MKT', 'MKT',
          'LEAD_TRUC_PAGE', 'TRUC_PAGE', 'BS', 'KTV')
RANK = {None: 0, False: 0, 'mine': 1, 'team': 2, 'all': 3, True: 3}


def needs(code):
    """Lớp quyền DRF: permission_classes = [IsAuthenticated, needs('users.manage')]"""
    class Needs(BasePermission):
        message = f'Bạn không có quyền: {PERMS[code].label}.'

        def has_permission(self, request, view):
            return can(request.user, code)
    return Needs


def _row(role, label, counts):
    return {'role': role, 'label': label, 'locked': role == OWNER, 'users': counts.get(role, 0),
            'perms': role_perms(role), 'defaults': role_perms(OWNER) if role == OWNER else default_perms(role)}


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('roles.update')])
def roles_view(request):
    clear_cache()
    counts = {}
    for r in User.objects.filter(is_active=True).values_list('role', flat=True):
        counts[r] = counts.get(r, 0) + 1
    labels = dict(ROLE_CHOICES)
    order = sorted(labels, key=lambda r: _ORDER.index(r) if r in _ORDER else len(_ORDER))
    return Response({
        'groups': [{'code': g, 'label': l, 'perms': [{'code': p.code, 'label': p.label, 'scoped': p.scoped, 'help': p.help} for p in items]}
                   for l, g, items in GROUPS],
        'roles': [_row(r, labels[r], counts) for r in order],
    })


@api_view(['PUT', 'DELETE'])
@permission_classes([IsAuthenticated, needs('roles.update')])
def role_detail(request, role):
    """PUT {perms: {mã: giá trị}} chỉ gửi quyền thay đổi cũng được. DELETE = về mặc định."""
    labels = dict(ROLE_CHOICES)
    if role not in labels:
        return Response({'detail': 'Không có vai trò này.'}, status=404)
    if role == OWNER:
        raise ValidationError({'detail': 'Chủ doanh nghiệp luôn đủ quyền, không sửa được.'})
    with transaction.atomic():
        clear_cache()
        row = RolePermission.objects.select_for_update().filter(role=role).first()
        before = role_perms(role)
        if request.method == 'DELETE':
            after = default_perms(role)
        else:
            changes = request.data.get('perms')
            if not isinstance(changes, dict):
                raise ValidationError({'detail': 'Không có gì để lưu.'})
            try:
                after = {**before, **{k: clean_value(k, v) for k, v in changes.items()}}
            except ValueError as e:
                raise ValidationError({'detail': str(e)})
        me = request.user
        if me.role != OWNER:
            mine = role_perms(me.role)
            if role == me.role and not after['roles.update']:
                raise ValidationError({'detail': 'Không tự tắt quyền sửa Phân quyền của chính mình được.'})
            over = [PERMS[k].label for k, v in after.items() if RANK[v] > RANK[before[k]] and RANK[v] > RANK[mine[k]]]
            if over:
                raise PermissionDenied(f'Bạn không cấp được quyền mà mình không có: {", ".join(over)}.')
        delta = diff(before, after)
        if delta:
            row = row or RolePermission(role=role)
            row.perms, row.updated_by = after, me
            row.save()
            log(me, 'role.update', row, summary=f'Quyền của {labels[role]}', changes={_NAME[k]: v for k, v in delta.items()})
        clear_cache()
    transaction.on_commit(clear_cache)
    return Response(_row(role, labels[role], {role: User.objects.filter(role=role, is_active=True).count()}))
