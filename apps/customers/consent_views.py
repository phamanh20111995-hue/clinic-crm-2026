from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .access import get_viewable_customer
from .models import ConsentForm


def _get_form(user, pk):
    """Phieu theo quyen xem khach; khong duoc xem -> None (tra 404)."""
    f = ConsentForm.objects.filter(pk=pk).select_related('witness', 'customer').first()
    if f and get_viewable_customer(user, f.customer_id):
        return f
    return None


def _serialize(f):
    return {
        'id': f.id,
        'customer': f.customer_id,
        'appointment': f.appointment_id,
        'form_type': f.form_type,
        'form_type_display': f.get_form_type_display(),
        'so_phieu': f.so_phieu,
        'status': f.status,
        'status_display': f.get_status_display(),
        'answers': f.answers,
        'signature': f.signature,
        'signer_name': f.signer_name,
        'place': f.place,
        'witness_name': getattr(f.witness, 'display_name', '') if f.witness_id else '',
        'signed_at': f.signed_at,
        'created_at': f.created_at,
    }


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def consent_list_create(request, pk):
    customer = get_viewable_customer(request.user, pk)
    if not customer:
        return Response({'detail': 'Không tìm thấy khách hàng.'}, status=404)

    if request.method == 'POST':
        f = ConsentForm.objects.create(
            customer=customer,
            appointment_id=request.data.get('appointment') or None,
            form_type=request.data.get('form_type', 'tien_su_di_ung'),
            created_by=request.user,
        )
        return Response(_serialize(f), status=201)

    qs = ConsentForm.objects.filter(customer=customer).select_related('witness').order_by('-created_at')
    appt = request.query_params.get('appointment')
    if appt:
        qs = qs.filter(appointment_id=appt)
    return Response([_serialize(f) for f in qs])


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def consent_detail(request, pk):
    f = _get_form(request.user, pk)
    if not f:
        return Response({'detail': 'Không tìm thấy phiếu.'}, status=404)

    if request.method == 'PATCH':
        if f.status == 'da_ky':
            return Response({'detail': 'Phiếu đã ký, không sửa được.'}, status=400)
        for field in ('answers', 'signer_name', 'place'):
            if field in request.data:
                setattr(f, field, request.data[field])
        if f.status == 'chua_lap':
            f.status = 'nhap'
        f.save()
    return Response(_serialize(f))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def consent_sign(request, pk):
    f = _get_form(request.user, pk)
    if not f:
        return Response({'detail': 'Không tìm thấy phiếu.'}, status=404)
    if f.status == 'da_ky':
        return Response({'detail': 'Phiếu đã ký.'}, status=400)
    sig = request.data.get('signature', '')
    if not sig:
        return Response({'detail': 'Thiếu chữ ký.'}, status=400)
    if request.data.get('answers') is not None:
        f.answers = request.data['answers']
    f.signature = sig
    f.signer_name = request.data.get('signer_name', '') or f.signer_name
    f.place = request.data.get('place', '') or f.place
    f.status = 'da_ky'
    f.witness = request.user
    f.signed_at = timezone.now()
    f.save()
    return Response(_serialize(f))
