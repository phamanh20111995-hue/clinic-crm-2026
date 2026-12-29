"""Tiền sử của khách: một chỗ đọc, một chỗ ghi. Nguồn: phiếu khách tự khai (QR) và nhân viên hỏi rồi sửa.

Khách cũ chưa có dòng tiền sử thì đọc tạm từ phiếu tự khai gần nhất, khi sửa lần đầu mới tạo dòng."""
from django.db import transaction
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import ActivityLog
from apps.audit.services import log
from apps.cauhinh.models import CatalogItem
from apps.quyen.services import can

from .access import get_viewable_customer
from .models import IntakeForm, MedicalHistory

TEXTS = ('allergy', 'drugs', 'other')
NONE = {'không', 'khong', 'không có', 'khong co', 'ko', 'k'}
VI = {'co': 'Có', 'khong': 'Không', '': 'Chưa hỏi'}


def questions(all_=False):
    qs = CatalogItem.objects.filter(kind='health_q').order_by('order', 'id')
    return list(qs if all_ else qs.filter(is_active=True))


def from_form(answers):
    a = answers if isinstance(answers, dict) else {}
    codes = {q.code for q in questions(True)}
    text = lambda k: ' '.join(str(a.get(k) or '').split())[:500]
    return {'answers': {k: v for k, v in a.items() if k in codes and v in ('co', 'khong')}, 'allergy': text('di_ung'), 'drugs': text('thuoc'), 'other': text('benh_khac'), 'skin_type': ''}


def states(customer_ids):
    """{id khách: tiền sử}. Khách chưa khai gì thì không có mặt."""
    ids = set(customer_ids)
    out = {h.customer_id: {'answers': h.answers, 'skin_type': h.skin_type, **{k: getattr(h, k) for k in TEXTS}} for h in MedicalHistory.objects.filter(customer_id__in=ids)}
    for cid, a in IntakeForm.objects.filter(customer_id__in=ids - set(out), status='submitted').order_by('submitted_at').values_list('customer_id', 'answers'):
        out[cid] = from_form(a)
    return out


def alerts(state, qs=None):
    """Điều phải nhớ trước khi làm."""
    if not state:
        return []
    qs = questions() if qs is None else qs
    allergy = state['allergy']
    return [q.name for q in qs if q.data.get('alert') and state['answers'].get(q.code) == 'co'] + ([f'Dị ứng: {allergy[:80]}'] if allergy and allergy.lower().strip(' .') not in NONE else [])


def alerts_for(customer_ids):
    qs = questions()
    return {cid: a for cid, s in states(customer_ids).items() if (a := alerts(s, qs))}


def unasked(state, qs):
    return sum(q.code not in (state['answers'] if state else {}) for q in qs)


@transaction.atomic
def save(customer, user, data, summary='Sửa tiền sử'):
    """data: các ô muốn đổi. Ô không gửi thì giữ nguyên."""
    now = states([customer.pk]).get(customer.pk) or {'answers': {}, 'skin_type': '', **dict.fromkeys(TEXTS, '')}
    h, _ = MedicalHistory.objects.select_for_update().get_or_create(customer=customer, defaults=now)
    names, changes = {q.code: q.name for q in questions(True)}, {}
    for code, v in (data.get('answers') or {}).items():
        old = h.answers.get(code, '')
        if code in names and v != old:
            changes[names[code]] = [VI[old], VI[v]]
            h.answers = {**{k: x for k, x in h.answers.items() if k != code}, **({code: v} if v else {})}
    for k, label in (('allergy', 'Dị ứng'), ('drugs', 'Thuốc đang dùng'), ('other', 'Bệnh khác'), ('skin_type', 'Tuýp da')):
        if k in data and data[k] != getattr(h, k):
            changes[label] = [getattr(h, k), data[k]]
            setattr(h, k, data[k])
    if changes:
        h.updated_by = user
        h.save()
        log(user, 'health.edit', customer, summary=summary, changes=changes)
    return h


class HealthSerializer(serializers.Serializer):
    answers = serializers.DictField(child=serializers.ChoiceField(choices=['co', 'khong', ''], error_messages={'invalid_choice': 'Câu trả lời không hợp lệ.'}), required=False)
    allergy = serializers.CharField(max_length=500, allow_blank=True, required=False)
    drugs = serializers.CharField(max_length=500, allow_blank=True, required=False)
    other = serializers.CharField(max_length=500, allow_blank=True, required=False)
    skin_type = serializers.ChoiceField(choices=['', 'I', 'II', 'III', 'IV', 'V', 'VI'], required=False)


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def health_view(request, pk):
    """GET, PATCH /api/customers/<id>/health/"""
    customer = get_viewable_customer(request.user, pk)
    if not customer:
        return Response({'detail': 'Không tìm thấy khách hàng.'}, status=404)
    edit = can(request.user, 'customers.health')
    if request.method == 'PATCH':
        if not edit:
            return Response({'detail': 'Bạn không có quyền sửa tiền sử.'}, status=403)
        s = HealthSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        save(customer, request.user, s.validated_data)
    state, qs = states([pk]).get(pk), questions()
    form = IntakeForm.objects.filter(customer=customer, status='submitted').order_by('-submitted_at').first()
    empty = {'answers': {}, 'skin_type': '', **dict.fromkeys(TEXTS, '')}
    return Response({**(state or empty), 'questions': [{'code': q.code, 'name': q.name, 'alert': bool(q.data.get('alert'))} for q in qs],
                     'alerts': alerts(state, qs), 'unasked': unasked(state, qs), 'can_edit': edit, 'declared_at': form and form.submitted_at,
                     'log': list(ActivityLog.objects.filter(action='health.edit', target_type='customers.customer', target_id=pk).values('id', 'actor_name', 'summary', 'changes', 'created_at')[:20])})
