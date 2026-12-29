import secrets
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny

from . import health
from .access import get_viewable_customer
from .models import IntakeForm, Customer


def _end_of_today():
    now = timezone.localtime()
    return now.replace(hour=23, minute=59, second=59, microsecond=0)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def customer_intake(request, pk):
    customer = Customer.objects.filter(pk=pk, is_deleted=False).first()
    if not customer or not get_viewable_customer(request.user, pk):
        return Response({'detail': 'Không tìm thấy khách hàng.'}, status=404)

    if request.method == 'POST':
        form = IntakeForm.objects.create(
            customer=customer,
            token=secrets.token_urlsafe(32)[:48],
            language=request.data.get('language', 'vi'),
            expires_at=_end_of_today(),
            created_by=request.user,
        )
        return Response({
            'id': form.id,
            'token': form.token,
            'status': form.status,
            'expires_at': form.expires_at,
            'created_at': form.created_at,
        }, status=201)

    # GET — danh sách
    forms = IntakeForm.objects.filter(customer=customer).order_by('-created_at')
    data = [
        {
            'id': f.id,
            'language': f.language,
            'status': f.status,
            'created_at': f.created_at,
            'submitted_at': f.submitted_at,
            'expires_at': f.expires_at,
            'expired': f.status != 'submitted' and f.expires_at < timezone.now(),
            'token': f.token if f.status != 'submitted' and f.expires_at >= timezone.now() else '',      # để mở lại mã đang chờ khách quét
        }
        for f in forms
    ]
    return Response(data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def intake_detail(request, pk):
    form = IntakeForm.objects.filter(pk=pk).select_related('customer').first()
    if not form or not get_viewable_customer(request.user, form.customer_id):
        return Response({'detail': 'Không tìm thấy phiếu.'}, status=404)
    return Response({
        'id': form.id,
        'language': form.language,
        'status': form.status,
        'answers': form.answers,
        'consent': form.consent,
        'submitted_at': form.submitted_at,
        'created_at': form.created_at,
    })


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def intake_public(request, token):
    form = IntakeForm.objects.filter(token=token).select_related('customer').first()
    if not form:
        return Response({'detail': 'Link không hợp lệ'}, status=404)
    if form.expires_at < timezone.now():
        return Response({'detail': 'Link đã hết hạn'}, status=410)

    if request.method == 'GET':
        from django.apps import apps
        Service = apps.get_model('services', 'Service')
        services = [{'id': s.id, 'name': s.name} for s in Service.objects.all().order_by('name')]
        return Response({
            'clinic_name': 'Phòng khám',
            'language': form.language,
            'status': form.status,
            'services': services,
            'questions': [{'code': q.code, 'name': q.name} for q in health.questions()],
            'prefill': {
                'full_name': form.customer.full_name,
                'phone': form.customer.phone,
                'email': form.customer.email or '',
                'services_interest': list(form.customer.services_interest.values_list('id', flat=True)),
            },
        })

    # POST — submit
    if form.status == 'submitted':
        return Response({'detail': 'Phiếu đã được gửi'}, status=400)

    answers = request.data.get('answers', {})
    consent = request.data.get('consent')
    if consent is not True:
        return Response({'detail': 'Cần đồng ý xử lý dữ liệu'}, status=400)

    # Đồng bộ customer fields
    text_fields = [
        'full_name', 'dob', 'gender', 'quoc_tich', 'dan_toc', 'email',
        'nghe_nghiep', 'noi_lam_viec', 'province', 'phuong_xa', 'so_nha', 'duong',
    ]
    customer = form.customer
    for field in text_fields:
        val = answers.get(field)
        if val:
            setattr(customer, field, val)
    if answers.get('so_giay_to'):
        customer.so_giay_to = answers['so_giay_to']
        customer.loai_giay_to = answers.get('loai_giay_to') or 'cccd'
    customer.save()

    # Dich vu quan tam (M2M) — khach tich tren form tu khai
    svc_ids = answers.get('services_interest')
    if isinstance(svc_ids, list):
        clean_ids = [int(x) for x in svc_ids if str(x).isdigit()]
        customer.services_interest.set(clean_ids)

    form.answers = answers
    form.consent = True
    form.consent_at = timezone.now()
    form.status = 'submitted'
    form.submitted_at = timezone.now()
    form.save()
    said = health.from_form(answers)
    health.save(customer, None, {'answers': said['answers'], **{k: said[k] for k in health.TEXTS if said[k]}}, 'Khách tự khai qua QR')

    return Response({'detail': 'Đã gửi thông tin'})
