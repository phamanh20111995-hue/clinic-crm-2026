"""Dòng lịch hẹn cho màn Lịch hẹn: tải kèm mọi thứ một lần, không hỏi cơ sở dữ liệu theo từng dòng."""
from django.db.models import Count, Q

from apps.contracts.models import TreatmentCourse, TreatmentSession
from apps.customers import complaints, health
from apps.customers.models import CustomerNote

from .models import Appointment
from .serializers import AppointmentRowSerializer

def related(qs):
    return qs.select_related(
        'customer', 'service', 'room__floor', 'treatment_room__floor', 'clinic', 'end_reason', 'booked_by', 'doctor', 'bs_dieu_tri', 'ktv', 'sale',
        'customer__tele', 'customer__sale', 'customer__cskh', 'customer__ads',
    ).prefetch_related('services', 'machines', 'tua_allocations', 'customer__services_interest', 'customer__contracts')


def serialize(rows, request):
    rows = list(rows)
    people = {a.customer_id for a in rows}
    ctx = {'request': request}
    ctx['visits'] = dict(Appointment.objects.filter(customer_id__in=people, status='done').values_list('customer_id').annotate(n=Count('id')))
    courses = TreatmentCourse.objects.filter(Q(customer_id__in=people), is_deleted=False).select_related('service', 'contract')
    used = dict(TreatmentSession.objects.filter(course__in=courses, is_deleted=False).values_list('course_id').annotate(n=Count('id')))
    ctx['courses'] = {c.pk: {'id': c.pk, 'name': c.service.name, 'used': used.get(c.pk, 0), 'total': c.so_buoi, 'service': c.service_id} for c in courses}
    ctx['reminds'] = complaints.reminders(people)
    ctx['alerts'], ctx['notes'] = health.alerts_for(people), {}
    for cid, text in CustomerNote.objects.filter(customer_id__in=people, channel='dieu_tri', is_deleted=False).order_by('created_at').values_list('customer_id', 'content'):
        ctx['notes'][cid] = text[:200]
    return AppointmentRowSerializer(rows, many=True, context=ctx).data


def one(appt, request):
    return serialize(related(Appointment.objects.filter(pk=appt.pk)), request)[0]
