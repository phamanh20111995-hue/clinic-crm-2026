from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.cauhinh.services import get_setting

from .access import get_viewable_customer

DEFAULT_CARE = (1, 14, 21)

def get_care_rule(service=None):
    from .models import CareRule
    rule = None
    if service is not None:
        rule = CareRule.objects.filter(service=service).first()
    if rule is None:
        rule = CareRule.objects.filter(service__isnull=True).first()
    if rule is None:
        return DEFAULT_CARE
    return (rule.care_days, rule.rebook_days, rule.risk_days)

WAYS = {'goi': 'Gọi', 'tin': 'Nhắn tin', 'lich': 'Nhắc đặt lịch'}


def get_touches(service=None):
    """Các mốc hỏi thăm sau buổi [{days, name, way, text}], ngày tăng dần. Chưa cài thì chỉ có một mốc ở ngày hỏi thăm đầu."""
    from .models import CareRule
    rules = {r.service_id: r for r in CareRule.objects.filter(Q(service=service) | Q(service__isnull=True))} if service else {None: CareRule.objects.filter(service__isnull=True).first()}
    rule = rules.get(service.pk if service else None) or rules.get(None)
    if rule and rule.touches:
        return sorted(rule.touches, key=lambda t: t['days'])
    days = rule.care_days if rule else DEFAULT_CARE[0]
    return [{'days': days, 'name': 'Hôm sau' if days == 1 else f'{days} ngày', 'way': 'goi', 'text': ''}]


def spans(touches):
    """[(mốc, từ ngày, hết hạn gọi, tới ngày)]: liên hệ trong từ..tới thì tính cho mốc đó; chưa gọi được thì nhắc tới hết hạn."""
    keep, out = get_setting('care.keep_days'), []
    for n, t in enumerate(touches):
        last = touches[n + 1]['days'] - 1 if n + 1 < len(touches) else None
        end = t['days'] + keep if last is None else min(t['days'] + keep, last)
        out.append([t, 0 if n == 0 else out[-1][2] + 1, end, last])
    for n in range(len(out) - 1):
        out[n][3] = out[n + 1][1] - 1
    return out


def due_touch(touches, days, care_day):
    """Mốc đang tới hạn mà chưa hỏi thăm. days: số ngày từ buổi gần nhất; care_day: lần hỏi thăm gần nhất là ngày thứ mấy (None: chưa)."""
    for t, start, end, _ in spans(touches):
        if t['days'] <= days <= end:
            return t if care_day is None or care_day < start else None
    return None


def timeline(customer):
    """Đường mốc sau buổi gần nhất: từng mốc đã ổn, có vấn đề, đang tới hạn hay bỏ lỡ."""
    sess, today = last_session(customer), timezone.localdate()
    if sess is None:
        return None
    day = lambda at: (timezone.localtime(at).date() - sess.date).days      # noqa: E731
    calls = [(day(c.called_at), c.kind) for c in customer.calls.filter(dept='cskh', kind__in=('talk', 'issue'), called_at__date__gte=sess.date)]
    calls += [(day(n.created_at), 'talk') for n in customer.note_entries.filter(channel='cham_soc', is_deleted=False, created_at__date__gte=sess.date)]
    now, out = (today - sess.date).days, []
    for t, start, end, last in spans(get_touches(sess.course.service)):
        got = {k for d, k in calls if d >= start and (last is None or d <= last)}
        state = 'vd' if 'issue' in got else 'ok' if got else 'nay' if t['days'] <= now <= end else 'qua' if now > end else ''
        out.append({**t, 'date': sess.date + timedelta(days=t['days']), 'state': state})
    return {'service': sess.course.service.name, 'date': sess.date, 'touches': out}


def message_for(customer, touch, service, day):
    from apps.accounts.models import Clinic
    clinic = customer.appointments.filter(clinic__isnull=False).order_by('-scheduled_at').values_list('clinic__name', flat=True).first() or Clinic.objects.values_list('name', flat=True).first() or 'phòng khám'
    text = (touch or {}).get('text') or get_setting('care.message')
    for k, v in {'{ten}': customer.full_name.strip().split(' ')[-1], '{dich_vu}': service, '{ngay}': f'{day:%d/%m}', '{phong_kham}': clinic}.items():
        text = text.replace(k, v)
    return text


def courses(customer):
    return list(customer.treatment_courses.filter(is_deleted=False).select_related('service', 'contract'))

def get_buoi_con_lai(customer):
    return sum(c.buoi_con_lai for c in courses(customer))

def last_session(customer):
    from apps.contracts.models import TreatmentSession
    return (TreatmentSession.objects
            .filter(course__customer=customer, is_deleted=False, date__isnull=False)
            .select_related('course', 'course__service')
            .order_by('-date').first())

def compute_care_flag(customer, today=None):
    from apps.contracts.expiry import expiring
    if today is None:
        today = timezone.localdate()
    cs = customer.care_status
    packs = courses(customer)
    remain = sum(c.con_lai for c in packs)          # gói hết hạn vẫn là buổi của khách, phải gọi

    sess = last_session(customer)
    last_treat = sess.date if sess else None
    svc = sess.course.service if sess else None
    care_d, book_d, risk_d = get_care_rule(svc)
    note = (customer.note_entries
            .filter(channel='cham_soc', is_deleted=False)
            .order_by('-created_at').first())
    last_care = timezone.localtime(note.created_at).date() if note else None
    days = (today - last_treat).days if last_treat else None
    has_upcoming = (customer.appointments
                    .filter(scheduled_at__date__gte=today)
                    .exclude(status='cancelled').exists())
    has_missed = (customer.appointments
                  .filter(scheduled_at__date__lt=today, status='pending')
                  .exists())
    care_day = (last_care - last_treat).days if last_treat and last_care and last_care >= last_treat else None
    touch = due_touch(get_touches(svc), days, care_day) if days is not None else None

    # Khieu nai - uu tien cao nhat
    if cs == 'khieu_nai':
        return {'kind': 'complaint', 'label': 'Xu ly khieu nai gap'}

    # Lan gan nhat khach co phan ung sau khi lam - goi hoi, bat ke dich vu hay da co lich sau
    react = customer.appointments.filter(status='done', checked_out_at__isnull=False).exclude(reaction='').order_by('-checked_out_at').first()
    if react and care_d <= (today - timezone.localtime(react.checked_out_at).date()).days <= care_d + 6 and not (note and note.created_at > react.checked_out_at):
        return {'kind': 'care', 'label': 'Hoi phan ung sau khi lam'}

    # Tam dung - moi quay lai lam tiep
    if cs == 'tam_dung':
        return {'kind': 'winback', 'label': 'Moi quay lai lam tiep'}

    # Ngung/bo - con buoi thi moi lam not, het buoi thi dong
    if cs == 'ngung':
        if remain > 0:
            return {'kind': 'winback', 'label': f'Moi lam not ({remain} buoi)'}
        return {'kind': 'muted', 'label': 'Khong nhac'}

    # Hoan thanh (xong goi) - D+1 goi danh gia + moi mua, goi xong thi thoi
    if cs == 'hoan_thanh':
        if touch:
            return {'kind': 'review', 'label': 'Danh gia + moi mua tiep', 'touch': touch}
        return {'kind': 'muted', 'label': 'Khong nhac'}

    # Hen quay lai - dung cot Ngay hen
    if cs == 'hen_quay_lai':
        if has_upcoming:
            return {'kind': 'wait', 'label': 'Cho den hen'}
        return {'kind': 'callback', 'label': 'Goi theo hen'}

    # Dang theo lieu trinh - nhip chuan
    if has_missed and not has_upcoming:
        return {'kind': 'missed', 'label': 'Lo hen - goi lai'}
    # hoi tham sau buoi ke ca khi da co lich buoi sau
    if touch:
        return {'kind': 'care', 'label': f'Goi cham soc ({days}d)', 'touch': touch}
    near = expiring(packs, today)
    if has_upcoming and not (near and near[0].expired):
        return {'kind': 'ok', 'label': 'Da co lich'}
    if near:
        return {'kind': 'expire', 'label': 'Goi sap het han', 'pack': {'name': near[0].service.name, 'left': near[0].con_lai, 'until': near[0].expires_on, 'expired': near[0].expired}}
    if remain > 0 and days is not None and days >= risk_d:
        return {'kind': 'risk', 'label': f'Qua han {days}d'}
    done = customer.appointments.filter(status='done').order_by('-scheduled_at').first()      # khach bao khong can hen thi khong nhac, qua han moi bao
    if remain > 0 and days is not None and days >= book_d and not (done and done.next_plan == 'khong'):
        return {'kind': 'book', 'label': 'Nhac dat lich'}
    if 0 < remain <= get_setting('care.low_sessions'):
        return {'kind': 'low', 'label': f'Sap het goi ({remain})'}
    return {'kind': 'ok', 'label': 'OK'}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def care_view(request, pk):
    """GET /api/customers/<id>/care/: đường mốc hỏi thăm sau buổi gần nhất, cho hồ sơ khách."""
    customer = get_viewable_customer(request.user, pk)
    if not customer:
        return Response({'detail': 'Không tìm thấy khách hàng.'}, status=404)
    return Response({'timeline': timeline(customer)})
