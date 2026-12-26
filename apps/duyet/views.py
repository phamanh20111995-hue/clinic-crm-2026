from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ROLE_CHOICES
from apps.audit.services import log
from apps.quyen.views import needs

from .models import ApprovalFlow
from .registry import FLOWS, LEAD_OF, OWNER, WHO, clean_steps, describe
from .services import build_chain, clear_cache, flow_config


def _flow(f):
    cfg = flow_config(f.code)
    return {
        'code': f.code, 'label': f.label, 'has_amount': f.has_amount, 'manager_override': cfg['manager_override'],
        'groups': [{'code': g.code, 'label': g.label, 'roles': g.roles, 'steps': cfg['groups'][g.code]} for g in f.groups],
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('settings.update')])
def flows_view(request):
    clear_cache()
    people = {}
    for r in get_user_model().objects.filter(is_active=True).values_list('role', flat=True):
        people[r] = people.get(r, 0) + 1
    return Response({
        'flows': [_flow(f) for f in FLOWS.values()],
        'who': [{'code': k, 'label': v} for k, v in WHO.items()],
        'roles': [{'code': r, 'label': l, 'lead': LEAD_OF.get(r), 'people': people.get(r, 0)} for r, l in ROLE_CHOICES],
    })


@api_view(['PUT'])
@permission_classes([IsAuthenticated, needs('settings.update')])
def flow_detail(request, code):
    """PUT {groups: {mã nhóm: [{who, min}]}, manager_override}. Phiếu đang chờ giữ nguyên các bước cũ."""
    f = FLOWS.get(code)
    if not f:
        return Response({'detail': 'Không có luồng duyệt này.'}, status=404)
    groups, override = request.data.get('groups', {}), request.data.get('manager_override')
    labels = {g.code: g.label for g in f.groups}
    if not isinstance(groups, dict) or set(groups) - set(labels) or not isinstance(override, (bool, type(None))):
        raise ValidationError({'detail': 'Dữ liệu luồng duyệt không hợp lệ.'})
    with transaction.atomic():
        clear_cache()
        row = ApprovalFlow.objects.select_for_update().filter(code=code).first()
        before = flow_config(code)
        after, changes = dict(before['groups']), {}
        for g, steps in groups.items():
            try:
                after[g] = clean_steps(f, steps)
            except ValueError as e:
                raise ValidationError({'detail': f'{labels[g]}: {e}'})
            if after[g] != before['groups'][g]:
                changes[f'{f.label}: {labels[g]}'] = [describe(before['groups'][g]), describe(after[g])]
        override = before['manager_override'] if override is None else override
        if override != before['manager_override']:
            changes[f'{f.label}: Quản lý duyệt thay mọi bước'] = [before['manager_override'], override]
        if request.user.role != OWNER:
            own = lambda steps: [s for s in steps if s['who'] == OWNER]
            if any(own(after[g]) != own(before['groups'][g]) for g in labels) or (override and not before['manager_override']):
                raise PermissionDenied('Bước của Chủ doanh nghiệp và quyền duyệt thay chỉ Chủ doanh nghiệp chỉnh được.')
        if changes:
            row = row or ApprovalFlow(code=code)
            row.groups, row.manager_override, row.updated_by = after, override, request.user
            row.save()
            log(request.user, 'flow.update', row, summary=f'Luồng duyệt {f.label}', changes=changes)
        clear_cache()
    transaction.on_commit(clear_cache)
    return Response(_flow(f))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def preview(request):
    """?flow=expense&amount=1500000[&role=SALE] -> các bước mà phiếu sẽ đi qua (mặc định: của chính mình)."""
    code, role = request.query_params.get('flow'), request.query_params.get('role') or request.user.role
    if code not in FLOWS or role not in dict(ROLE_CHOICES):
        raise ValidationError({'detail': 'Tham số không hợp lệ.'})
    try:
        amount = int(float(request.query_params.get('amount') or 0))
    except (ValueError, OverflowError):
        amount = 0
    return Response(build_chain(code, role, amount))
