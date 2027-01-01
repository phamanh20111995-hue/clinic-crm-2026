"""/api/complaints/*. Luật nằm ở complaints.py."""
from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.cauhinh.period import in_period
from apps.quyen.services import can, customer_q, scope

from . import complaints as K
from . import photos as P
from .models import Complaint, Customer


def _one(request, c):
    from .photo_views import row
    c = K.get(request.user, c.pk) if K.visible(request.user).filter(pk=c.pk).exists() else c
    return K.detail(request.user, c, [row(i, request) for i in c.photos.select_related('appointment', 'uploaded_by', 'deleted_by')])


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def list_view(request):
    """GET ?kind=&status=moi|dang|xong|late|doctor&level=&who=&q=&customer=&from=&to= : phiếu đang mở luôn hiện dù ngoài khoảng ngày."""
    if request.method == 'POST':
        return Response(_one(request, K.create(request.user, request.data)), status=201)
    from django.utils import timezone
    p, base = request.query_params, K.visible(request.user)
    now, still = timezone.now(), ~Q(status='xong')
    kn = base.filter(kind='khieu_nai')
    late, doc = still & Q(due_at__lt=now), still & Q(need_doctor=True, opinion_at__isnull=True)
    first = timezone.localdate().replace(day=1)
    closed = list(kn.filter(status='xong', closed_at__date__gte=first).values_list('received_at', 'closed_at'))
    counts = {'moi': kn.filter(status='moi').count(), 'dang': kn.filter(status='dang').count(), 'late': kn.filter(late).count(), 'doctor': kn.filter(doc).count(), 'xong': len(closed),
              'days': round(sum((b - a).total_seconds() for a, b in closed) / 86400 / len(closed), 1) if closed else None, 'open': kn.filter(still).count(), 'gop_y': base.filter(kind='gop_y').filter(still).count()}
    qs = base.filter(kind='gop_y' if p.get('kind') == 'gop_y' else 'khieu_nai')
    st = p.get('status')
    if st in ('moi', 'dang', 'xong'):
        qs = qs.filter(status=st)
    elif st in ('late', 'doctor'):
        qs = qs.filter(late if st == 'late' else doc)
    if p.get('level') in K.LEVELS:
        qs = qs.filter(level=p['level'])
    if K.num(p.get('who')):
        qs = qs.filter(assignee_id=int(p['who']))
    if K.num(p.get('customer')):
        qs = qs.filter(customer_id=int(p['customer']))
    if p.get('q'):
        q = p['q'].strip()
        qs = qs.filter(Q(code__icontains=q) | Q(customer__full_name__icontains=q) | Q(contact__icontains=q) | Q(content__icontains=q))
    else:
        qs = in_period(qs, p, 'received_at__date', keep=still)
    return Response({'counts': counts, 'results': K.rows(qs)})


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def one_view(request, pk):
    """PUT: cả form. PATCH: result, cause, remind, remind_text."""
    if request.method == 'DELETE':
        K.remove(request.user, pk, K.text(request.data, 'reason', 300))
        return Response(status=204)
    c = K.update(request.user, pk, request.data) if request.method == 'PUT' else K.set_fields(request.user, pk, request.data) if request.method == 'PATCH' else K.get(request.user, pk)
    return Response(_one(request, c))


ACTIONS = {
    'assign': lambda u, pk, d: K.assign(u, pk, d.get('user')), 'contacted': lambda u, pk, d: K.contacted(u, pk, K.text(d, 'text', 500)), 'log': lambda u, pk, d: K.add_log(u, pk, K.text(d, 'text', 1000)),
    'ask-doctor': lambda u, pk, d: K.want_opinion(u, pk, d.get('doctor')), 'opinion': K.opine, 'close': lambda u, pk, d: K.close(u, pk), 'reopen': lambda u, pk, d: K.reopen(u, pk), 'offer': K.add_offer,
}


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def act_view(request, pk, action):
    if action not in ACTIONS:
        return Response({'detail': 'Thao tác không hợp lệ.'}, status=404)
    return Response(_one(request, ACTIONS[action](request.user, pk, request.data)))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reminded_view(request, pk):
    c = K.reminded(request.user, pk)
    return Response({'id': c.pk, 'reminded_at': c.reminded_at})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def photo_view(request, pk):
    """Ảnh khách gửi kèm khiếu nại: vào thẳng hồ sơ khách, gắn buổi của phiếu."""
    c = K.get(request.user, pk)
    K.need(K.edits(request.user, c))
    K.opens(c)
    if not c.customer_id:
        K.bad('Khách chưa có hồ sơ nên chưa lưu ảnh được.')
    img = P.add_photo(request.FILES.get('image'), request.user, customer=c.customer, appointment=c.appointment, clinic_id=c.clinic_id, notes=f'Ảnh kèm khiếu nại {c.code}')
    img.complaint = c
    img.save(update_fields=['complaint'])
    return Response(_one(request, c), status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def offer_view(request, pk, action):
    if action not in ('approve', 'reject', 'withdraw'):
        return Response({'detail': 'Thao tác không hợp lệ.'}, status=404)
    o = K.act_offer(request.user, pk, action, K.text(request.data, 'reason', 255))
    return Response(K.offer_row(o, request.user))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def options_view(request):
    """?customer=: buổi, gói, đơn của khách để gắn vào phiếu, chọn đền bù. ?q=: tìm khách. Không có gì: người phụ trách, bác sĩ."""
    user, p = request.user, request.query_params
    if not (can(user, 'complaints.create') or scope(user, 'complaints.read')):
        K.need(False, 'Bạn không có quyền ghi khiếu nại.')
    seen = Q(pk__isnull=False) if can(user, 'appointments.reception') or can(user, 'complaints.assign') else customer_q(user, scope(user, 'customers.read'))
    base = Customer.objects.filter(seen, is_deleted=False)
    if 'q' in p:
        q = p['q'].strip()
        l = base.filter(Q(full_name__icontains=q) | Q(phone__icontains=q.replace(' ', '')))[:10] if len(q) >= 2 else []
        return Response({'results': [{'id': c.pk, 'name': c.full_name, 'phone': c.phone if can(user, 'customers.update') or can(user, 'appointments.create') else ''} for c in l]})
    if p.get('customer'):
        c = base.filter(pk=K.num(p['customer']) or 0).first()
        if not c:
            return Response({'detail': 'Không tìm thấy khách.'}, status=404)
        visits = c.appointments.filter(status__in=('done', 'chua_chot', 'in_progress', 'waiting_treat', 'consulting', 'waiting_consult', 'confirmed')).select_related('service', 'bs_dieu_tri', 'doctor', 'ktv').prefetch_related('services').order_by('-scheduled_at')[:20]
        courses = c.treatment_courses.filter(is_deleted=False, contract__is_deleted=False).exclude(contract__approval_status='cancelled').select_related('service', 'contract')
        orders = c.contracts.filter(is_deleted=False, approval_status='approved').order_by('-pk') if can(user, 'refunds.create') else []
        return Response({'id': c.pk, 'name': c.full_name, 'open': [{'id': x.pk, 'code': x.code} for x in c.complaints.filter(kind='khieu_nai', deleted_at__isnull=True).exclude(status='xong')],
                         'visits': [{'id': a.pk, 'at': a.scheduled_at, 'services': K.service_names(a), 'people': [u.display_name for u in K.people_of(a)]} for a in visits],
                         'courses': [{'id': x.pk, 'name': x.service.name, 'left': x.buoi_con_lai, 'contract': x.contract.contract_no} for x in courses],
                         'orders': [{'id': x.pk, 'no': x.contract_no} for x in orders]})
    from django.db.models import Count
    held = dict(Complaint.objects.filter(deleted_at__isnull=True, assignee__isnull=False).exclude(status='xong').order_by().values_list('assignee').annotate(n=Count('pk')))
    return Response({'people': [{'id': u.pk, 'name': u.display_name, 'held': held.get(u.pk, 0)} for u in K.handlers()], 'doctors': [{'id': u.pk, 'name': u.display_name} for u in K.doctors()]})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def waiting_view(request):
    """Khiếu nại chờ ý kiến bác sĩ đang đăng nhập. Chủ doanh nghiệp thấy của mọi bác sĩ."""
    user = request.user
    if not can(user, 'complaints.opinion'):
        return Response({'results': [], 'count': 0})
    qs = Complaint.objects.filter(kind='khieu_nai', deleted_at__isnull=True, need_doctor=True).exclude(status='xong')
    if user.role != 'CHU_DN':
        qs = qs.filter(Q(doctor=user) | Q(doctor__isnull=True))
    return Response({'results': K.rows(qs.order_by('opinion_at', 'due_at')), 'count': qs.filter(opinion_at__isnull=True).count()})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def stats_view(request):
    return Response(K.stats(request.user, request.query_params.get('month')))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def discounts_view(request):
    """?customer= : mức giảm đền bù đã duyệt, chưa dùng, để áp vào đơn đang lập."""
    c = Customer.objects.filter(pk=K.num(request.query_params.get('customer')) or 0, is_deleted=False).first()
    if not c or not can(request.user, 'contracts.create') or not Customer.objects.filter(customer_q(request.user, scope(request.user, 'contracts.read')), pk=c.pk).exists():
        return Response({'results': []})
    return Response({'results': [{'id': o.pk, 'amount': o.amount, 'code': o.complaint.code, 'note': o.note} for o in K.discounts(c)]})
