"""Lịch chung: ca, nghỉ phép, ngày nghỉ chung, làm bù của nhiều người trong một khoảng ngày."""
from collections import defaultdict
from datetime import date

from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.cauhinh.services import catalog_name, get_setting
from apps.duyet.registry import LEAD_OF
from apps.quyen.services import can

from .models import LeaveRequest, ShiftAssignment
from .off import PART_OF, OffDays, days
from .people import active_users, dept_of

MAX_DAYS = 45


def knows(viewer, user, every):
    """Được thấy loại nghỉ, lý do: chính mình, người xem hết, trưởng bộ phận của người đó."""
    return viewer.pk == user.pk or every or LEAD_OF.get(user.role) == viewer.role


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def schedule(request):
    """?from=&to=&who=mine|dept|all&dept=&clinic=
    cells: {id người: {ngày: [{k: hd|cn|bu|np|ca, t: chữ, wait: đang chờ duyệt, key: mở đơn nào}]}}"""
    p, me = request.query_params, request.user
    try:
        first, last = date.fromisoformat(p.get('from', '')), date.fromisoformat(p.get('to', ''))
    except ValueError:
        raise ValidationError({'detail': 'Ngày không hợp lệ.'})
    if not 0 <= (last - first).days < MAX_DAYS:
        raise ValidationError({'detail': f'Xem tối đa {MAX_DAYS} ngày một lần.'})
    every, who, users = can(me, 'attendance.read_all'), p.get('who', 'dept'), list(active_users())
    all_ok = every or can(me, 'attendance.manage')                             # xếp ca được thì xem được lịch mọi người, không thấy loại nghỉ
    if who == 'all' and not all_ok:
        who = 'dept'
    mine = dept_of(me)
    if who == 'mine' or (who == 'dept' and not mine):
        users = [me]
    elif who == 'dept':
        users = [u for u in users if dept_of(u) == mine]
    elif p.get('dept'):
        users = [u for u in users if dept_of(u) == p['dept']]
    if p.get('clinic', '').isdigit() and who != 'mine':
        users = [u for u in users if u.home_clinic_id == int(p['clinic'])]
    ids = [u.pk for u in users]
    shifts, leaves = defaultdict(list), defaultdict(list)
    for a in ShiftAssignment.objects.filter(user__in=ids, date__range=(first, last), status__in=('pending', 'approved')).select_related('shift').order_by('shift__start_time'):
        shifts[a.user_id, a.date].append(a)
    for v in LeaveRequest.objects.filter(user__in=ids, start_date__lte=last, end_date__gte=first, status__in=('pending', 'approved')):
        leaves[v.user_id].append(v)
    off, cells, clinics = OffDays(leaves=False), {}, {}
    part_name = {'ca': '', 'sang': ', buổi sáng', 'chieu': ', buổi chiều'}
    for u in users:
        weekly, known, out = get_setting('salary.days_off', u.home_clinic_id), knows(me, u, every), {}
        for d in days(first, last):
            cell, part, row = [], *off.common(u.pk, d)
            made = off.makeup(u.pk, d)
            if part:
                cell.append({'k': 'hd', 't': row.name + part_name[part], 'full': part == 'ca', 'id': row.pk})
            elif d.weekday() in weekly and not made and (u.pk, d) not in shifts:
                cell.append({'k': 'cn', 't': 'Chủ nhật' if d.weekday() == 6 else 'Nghỉ tuần', 'full': True})
            if made:
                cell.append({'k': 'bu', 't': 'Làm bù' + part_name[made]})
            full = bool(cell) and cell[0].get('full')
            for v in leaves[u.pk] if not full else ():
                if v.start_date <= d <= v.end_date:
                    label = v.get_leave_type_display() if known else 'Nghỉ'
                    when = f', {v.start_time:%H:%M} đến {v.end_time:%H:%M}' if v.duration_type == 'hourly' and v.start_time and v.end_time else part_name[PART_OF.get(v.duration_type, 'ca')]
                    cell.append({'k': 'np', 't': label + when, 'wait': v.status == 'pending', 'full': v.duration_type == 'full_day' and v.status == 'approved', 'key': f'leave-{v.pk}' if known else None})
            for a in shifts[u.pk, d] if (u.pk, d) in shifts else ():
                cell.append({'k': 'ca', 't': a.shift.title, 'time': f'{a.shift.start_time:%H:%M} đến {a.shift.end_time:%H:%M}', 's': a.shift.name, 'wait': a.status == 'pending', 'key': f'shift-{a.batch or a.pk}' if known else None})
            if cell:
                out[str(d)] = cell
        cells[u.pk] = out
        clinics[u.pk] = u.home_clinic.name if u.home_clinic_id else ''
    return Response({'who': who, 'dept': catalog_name('work_dept', mine) if mine else '', 'can_all': all_ok, 'today': timezone.localdate(),
                     'people': [{'id': u.pk, 'name': u.display_name, 'dept': catalog_name('work_dept', dept_of(u)) or u.get_role_display(), 'clinic': clinics[u.pk]} for u in users],
                     'cells': cells})
