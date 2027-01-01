"""/api/calls/*: việc gọi khách của Tele, Sale, CSKH và hoàn số. Luật nằm ở calling.py."""
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log
from apps.cauhinh.period import in_period
from apps.cauhinh.services import catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import calling
from .models import CallHistory, Customer, ReturnRequest
from .pagination import CustomerPagination
from .serializers import ReturnRequestSerializer


def _who(request):
    v = request.query_params.get('nguoi', '')
    return int(v) if v.isdigit() else None


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def work_view(request):
    """GET /api/calls/viec/?dept=tele|sale|cskh&nguoi= : việc hôm nay, chia nhóm theo mức gấp."""
    dept = calling.dept_of(request.query_params.get('dept'))
    groups = calling.work(request.user, dept, _who(request))
    waiting = ReturnRequest.objects.filter(status='pending').count() if dept == 'tele' and can(request.user, 'leads.return') else 0
    return Response({'groups': groups, 'count': sum(g['count'] for g in groups), 'returns': waiting})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def staff_view(request):
    """GET /api/calls/nguoi/?dept= : người của bộ phận và số khách đang giữ, để lọc và chia."""
    dept = calling.dept_of(request.query_params.get('dept'))
    if scope(request.user, calling.PERM[dept]) in (None, 'mine') and not can(request.user, f'assign.{dept}'):
        raise PermissionDenied('Bạn không có quyền xem danh sách này.')
    held = dict(Customer.objects.filter(is_deleted=False, **{f'{dept}__isnull': False}).values_list(dept).annotate(n=Count('pk')).order_by())
    fresh = dict(Customer.objects.filter(is_deleted=False, status='chua_goi', tele__isnull=False).values_list('tele').annotate(n=Count('pk')).order_by()) if dept == 'tele' else {}
    return Response([{'id': u.pk, 'name': u.display_name, 'lead': u.role.startswith('LEAD_'), 'held': held.get(u.pk, 0), 'fresh': fresh.get(u.pk, 0)} for u in calling.staff(dept)])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def customer_view(request, pk):
    return Response(calling.detail(request.user, calling.dept_of(request.query_params.get('dept')), pk))


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def calls_view(request):
    """POST: ghi kết quả một cuộc gọi. GET ?dept=&from=&to=&nguoi=&kq=&q= : lịch sử gọi và số liệu trong khoảng."""
    if request.method == 'POST':
        return Response(calling.save_call(request.user, request.data), status=201)
    p, dept = request.query_params, calling.dept_of(request.query_params.get('dept'))
    sc = scope(request.user, calling.PERM[dept])
    if sc is None:
        raise PermissionDenied('Bạn không có quyền xem cuộc gọi của bộ phận này.')
    qs = CallHistory.objects.filter(dept=dept, customer__is_deleted=False).select_related('customer', 'tele').order_by('-called_at', '-pk')
    if sc == 'mine':
        qs = qs.filter(tele=request.user)
    elif sc == 'team':
        qs = qs.filter(tele__role__in=calling.ROLES[dept])
    if _who(request):
        qs = qs.filter(tele=_who(request))
    if p.get('q'):
        qs = qs.filter(Q(customer__full_name__icontains=p['q']) | Q(customer__phone__icontains=p['q'].replace(' ', '')))
    else:
        qs = in_period(qs, p, 'called_at__date')
    # cuộc gọi cũ chưa có ô kind: coi như nghe máy trừ khi ghi không nghe, thuê bao, sai số
    talk = Q(kind__in=('talk', 'issue')) | Q(kind='') & ~Q(result__in=('khong_nghe', 'thue_bao', 'sai_so'))
    n = qs.aggregate(total=Count('pk'), talk=Count('pk', filter=talk), book=Count('pk', filter=Q(next_kind='book') | Q(kind='', consult_result='dat_lich')), wait=Avg('wait_minutes'))
    if p.get('kq'):
        qs = qs.filter(result=p['kq'])
    page = CustomerPagination()
    rows = [{'id': c.pk, 'at': c.called_at, 'customer': c.customer_id, 'name': c.customer.full_name, 'phone': c.customer.phone, 'number': c.call_number, 'kind': c.kind,
             'result': calling.name_of('call_result', c.result), 'next': calling.ISSUES.get(c.consult_result) or calling.name_of('call_next', c.consult_result),
             'reason': catalog_name('lost_reason', c.reason) if c.reason else '', 'notes': c.notes, 'who': c.tele.display_name if c.tele else '', 'wait': c.wait_minutes}
            for c in page.paginate_queryset(qs, request)]
    return Response({'count': page.page.paginator.count, 'results': rows, 'numbers': {**n, 'wait': None if n['wait'] is None else round(n['wait'])}})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_view(request):
    """POST /api/calls/giao/ {dept, ids, users}: giao hoặc thu hồi rồi chia đều."""
    return Response(calling.assign_many(request.user, request.data))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tick_view(request):
    """GET /api/calls/nhac/: phần mềm đang mở thì gọi mỗi phút. Tới giờ hẹn nào thì báo chuông hẹn đó."""
    calling.run_due()
    return Response({'due': calling.attention(request.user)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_return_request(request):
    """POST /api/calls/return-request/ : Tele xin hoàn số, kèm ghi âm nếu Cài đặt bắt."""
    user = request.user
    if not can(user, 'leads.call'):
        return Response({'detail': 'Không có quyền.'}, status=403)
    customer = calling._get(user, 'tele', request.data.get('customer_id'))
    if customer.is_customer:
        calling.fail('Khách đã mua, không hoàn số được.')
    if get_setting('lead.return_audio') and not request.FILES.get('recording_file'):
        calling.fail('Đính kèm file ghi âm cuộc gọi.')
    s = ReturnRequestSerializer(data=request.data)
    if not s.is_valid():
        return Response({'detail': 'Chọn lý do hoàn số.' if 'reason_type' in s.errors else str(next(iter(s.errors.values()))[0])}, status=400)
    with transaction.atomic():
        Customer.objects.filter(pk=customer.pk).update(updated_at=timezone.now())
        if customer.return_requests.filter(status='pending').exists():
            calling.fail('Số này đang chờ duyệt hoàn rồi.')
        rr = s.save(customer=customer, requested_by=user)
        CallHistory.objects.create(customer=customer, tele=user, dept='tele', call_number=customer.calls.filter(dept='tele').count() + 1, result='hoan_so', kind='wrong', notes=rr.reason)
        customer.call_count += 1
        customer.status = 'hoan_so'
        customer.save(update_fields=['status', 'call_count', 'updated_at'])
        calling.close_callbacks(customer, 'tele')
        transaction.on_commit(lambda: notify_event('return_new', f'{user.display_name} xin hoàn số {customer.full_name}', body=rr.get_reason_type_display(), data={'customer_id': customer.pk}))
    return Response(ReturnRequestSerializer(rr).data, status=201)


class ReturnRequestListView(generics.ListAPIView):
    """GET /api/calls/return-requests/?status=pending|approved|rejected|all"""
    serializer_class = ReturnRequestSerializer
    permission_classes = [IsAuthenticated, needs('leads.return')]
    pagination_class = CustomerPagination

    def get_queryset(self):
        qs = ReturnRequest.objects.select_related('customer', 'requested_by', 'reviewed_by')
        want = self.request.query_params.get('status', 'pending')
        return qs if want == 'all' else qs.filter(status=want)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def review_return_request(request, pk):
    """POST /api/calls/return-request/{id}/approve/ {action, note}. Đồng ý: số ra khỏi data của Tele. Từ chối: trả lại Tele để gọi tiếp."""
    if not can(request.user, 'leads.return'):
        return Response({'detail': 'Chỉ Lead Tele mới duyệt.'}, status=403)
    action, note = request.data.get('action'), str(request.data.get('note') or '').strip()[:300]
    if action not in ('approve', 'reject'):
        return Response({'detail': 'action phải là approve hoặc reject.'}, status=400)
    if action == 'reject' and not note:
        calling.fail('Ghi lý do để Tele biết phải làm gì tiếp.')
    with transaction.atomic():
        if not ReturnRequest.objects.filter(pk=pk, status='pending').update(reviewed_at=timezone.now()):
            return Response({'detail': 'Không tìm thấy hoặc đã xử lý.'}, status=404)
        rr = ReturnRequest.objects.select_related('customer', 'requested_by').get(pk=pk)
        c = rr.customer
        rr.status, rr.reviewed_by, rr.review_note = 'approved' if action == 'approve' else 'rejected', request.user, note
        rr.save(update_fields=['status', 'reviewed_by', 'review_note'])
        if action == 'approve':
            c.status, c.tele = 'sai_so', None
            calling.close_callbacks(c)
        else:
            c.status = 'da_goi'
            calling.set_callback(c, 'tele', timezone.now(), request.user, note=f'Lead không duyệt hoàn số: {note}')
        c.save(update_fields=['status', 'tele', 'updated_at'])
        log(request.user, f'return.{action}', c, summary='Duyệt hoàn số' if action == 'approve' else 'Từ chối hoàn số', reason=note)
        transaction.on_commit(lambda: notify_event('return_done', f'Hoàn số {c.full_name}: {"được duyệt" if action == "approve" else "không duyệt"}', body=note, data={'customer_id': c.pk, 'dept': 'tele'}, people=[rr.requested_by]))
    return Response(ReturnRequestSerializer(rr).data)
