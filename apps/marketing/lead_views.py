"""API khách của Marketing: chọn chương trình, gắn chương trình, danh sách khách của một chương trình. Không trả tiền của khách."""
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.services import catalog_name, get_setting
from apps.customers.models import Customer, CustomerTouch
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import planning as P
from . import results as R
from .flow import fail
from .quality import origins
from .models import Program


def set_program(c, program, user, at=None, source=''):
    """Đổi chương trình của khách, có lịch sử. at: lúc nhắn lại, khi đó SĐT tính lại từ ngày này."""
    old, fields = c.program, ['program', 'updated_at']
    if old == program:
        return
    c.program = program
    if at or program is None:
        c.program_at = at
        fields.append('program_at')
    if program and not c.ads_id:
        c.ads = R.runner_of(program.pk, source or c.source)
        fields.append('ads')
    c.save(update_fields=fields)
    log(user, 'customer.program', c, summary=f'Khách {c.full_name}', changes={'program': [old.name if old else None, program.name if program else None]})


def _program(pk):
    p = Program.objects.filter(pk=pk if isinstance(pk, int) else 0, is_active=True).first()
    if p is None:
        fail('Chương trình này không còn hoặc đã ngưng.')
    return p


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def choices_view(request):
    """Ô chọn chương trình trong form khách."""
    if not any(can(request.user, x) for x in ('customers.create', 'customers.update', 'mkt.manage')):
        raise PermissionDenied('Bạn không có quyền tạo khách.')
    return Response({'need': get_setting('mkt.lead_need_program'), 'first': get_setting('mkt.lead_first'),
                     'origins': origins(), 'items': [{k: v for k, v in x.items() if k != 'runners'} for x in R.choices()]})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def touch_view(request):
    """Khách đã có số nay nhắn lại. {customer, program, source}"""
    user, d = request.user, request.data
    if not can(user, 'customers.create'):
        raise PermissionDenied('Bạn không có quyền tạo khách.')
    program = _program(d['program']) if d.get('program') else None
    with transaction.atomic():
        c = Customer.objects.select_for_update().filter(pk=d.get('customer') if isinstance(d.get('customer'), int) else 0, is_deleted=False).first()
        if c is None:
            raise NotFound('Không tìm thấy khách.')
        t = CustomerTouch.objects.create(customer=c, program=program, source=str(d.get('source') or '')[:60], created_by=user)
        moved = bool(program) and c.program_id != program.pk and (c.program_id is None or not get_setting('mkt.lead_first'))
        if moved:
            set_program(c, program, user, at=t.created_at, source=t.source)
    return Response({'moved': moved, 'program': c.program.name if c.program else ''}, status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated, needs('mkt.read')])
def leads_view(request):
    """?month=&program=<id | none>: khách có mặt trong số của tháng. Số điện thoại che bớt, không có tiền."""
    user, raw = request.user, request.query_params.get('program', '')
    month = P.parse_month(request.query_params.get('month'))
    if scope(user, 'mkt.read') == 'mine':
        raise PermissionDenied('Bạn không xem được khách của chương trình.')
    if raw == 'none':
        qs = R.unassigned(month)
    elif raw.isdigit():
        qs = R.customers().filter(program=raw)
    else:
        fail('Chọn chương trình.')
    out, end = [], P.next_month(month)
    for c in qs.select_related('created_by').order_by('-lead_at'):
        lead = R._day(c.lead_at)
        days = {k: R.counted_day(lead, R._day(at)) if at else None for k, at in (('booked', c.booked_at), ('arrived', c.arrived_at), ('closed', c.closed_at))}
        if not any(d and month <= d < end for d in (lead, *days.values())):
            continue
        out.append({'id': c.pk, 'name': c.full_name, 'phone': f'{c.phone[:4]}***{c.phone[-3:]}', 'source': c.lead_source, 'source_name': catalog_name('source', c.lead_source),
                    'day': lead, 'status': catalog_name('lead_status', c.status), 'by': c.created_by.display_name if c.created_by else '',
                    **{k: bool(d) for k, d in days.items()}})
    return Response({'results': out[:500], 'more': len(out) > 500})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_view(request):
    """{items: [{id, program}]}: gắn hoặc sửa chương trình cho khách."""
    user, items = request.user, request.data.get('items')
    if not (can(user, 'mkt.manage') or can(user, 'assign.ads')):
        raise PermissionDenied('Việc này cần quyền quản lý của Marketing.')
    if not isinstance(items, list) or not 0 < len(items) <= 500:
        fail('Chưa chọn khách nào.')
    with transaction.atomic():
        for x in items:
            c = Customer.objects.select_for_update().filter(pk=x.get('id') if isinstance(x.get('id'), int) else 0, is_deleted=False).first()
            if c is None:
                fail('Có khách không còn trong hệ thống.')
            set_program(c, _program(x['program']) if x.get('program') else None, user)
    return Response({'n': len(items)})
