"""Tổng quan, Báo cáo, chỉ tiêu. Quyền: reports.read (của mình, bộ phận, tất cả), reports.revenue (tiền), reports.profit (lãi gộp), reports.goals (đặt chỉ tiêu)."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Clinic
from apps.audit.services import log
from apps.quyen.services import can, scope
from apps.quyen.views import needs

from . import home, people, reports, rows
from .base import View, add_months, fail, first_of, last_of, live, parse
from .models import Goal

User = get_user_model()
SEE = [IsAuthenticated, needs('reports.read')]


def _full(user):
    if scope(user, 'reports.read') != 'all':
        raise PermissionDenied('Bạn chỉ xem được kết quả của mình và nhóm mình.')


@api_view(['GET'])
@permission_classes(SEE)
def home_view(request):
    """Màn Tổng quan. ?clinic="""
    if scope(request.user, 'reports.read') != 'all':
        return Response(home.mine(request.user))
    v = View(request.user, {'clinic': request.query_params.get('clinic')})
    return Response({**home.today(v), 'clinics': _clinics(request.user)})


def _clinics(user):
    return [{'id': c.pk, 'name': c.name} for c in View(user, {'clinic': 'all'}).clinics]


@api_view(['GET'])
@permission_classes(SEE)
def base_view(request):
    """Các mục được xem, các cơ sở chọn được."""
    user = request.user
    sc, depts = scope(user, 'reports.read'), people.allowed(user)
    if sc == 'all':
        tabs = [t for t in ('sum', 'money', 'customers', 'visits', 'services') if t not in reports.MONEY or can(user, 'reports.revenue')] + ['people']
        clinics = _clinics(user)
        if len(clinics) > 1 and can(user, 'reports.revenue'):
            tabs.append('branches')
    else:
        tabs, clinics = ['people'] if depts else [], []
    return Response({'tabs': tabs, 'clinics': clinics, 'team': sc == 'team', 'goals': can(user, 'reports.goals')})


@api_view(['GET'])
@permission_classes(SEE)
def report_view(request, tab):
    """?from=&to=&prev_from=&prev_to=&clinic=&dept="""
    user, v = request.user, View(request.user, request.query_params)
    if tab == 'people':
        code, depts = request.query_params.get('dept'), {d.code: d for d in people.allowed(user)}
        if not depts or (code and code not in depts):
            raise PermissionDenied('Bạn không xem được bộ phận này.')
        return Response(reports.tab_people(v, depts.get(code)))
    if tab not in reports.TABS:
        fail('Không có mục này.')
    _full(user)
    if tab in reports.MONEY and not v.money:
        raise PermissionDenied('Bạn không có quyền xem doanh thu.')
    return Response(reports.TABS[tab](v))


@api_view(['GET'])
@permission_classes(SEE)
def person_view(request, dept, pk):
    d, user = people.DEPTS.get(dept), request.user
    who = User.objects.filter(pk=pk).first()
    if not d or not who or who.role not in d.roles or not (d in people.allowed(user) or pk == user.pk):
        raise PermissionDenied('Bạn không xem được người này.')
    v = View(user, request.query_params)
    if not d.shared and v.ids is not None and pk != user.pk and scope(user, 'reports.read') == 'all':
        own = set(who.clinic_access.values_list('clinic_id', flat=True)) | {who.home_clinic_id}
        if own - {None} and not own & set(v.ids):
            raise PermissionDenied('Người này thuộc cơ sở khác.')
    return Response(people.person(v, d, pk))


@api_view(['GET'])
@permission_classes(SEE)
def rows_view(request, key):
    """Cách tính và dòng gốc của một ô số."""
    _full(request.user)
    v = View(request.user, request.query_params)
    if not rows.may(v, key):
        raise PermissionDenied('Bạn không có quyền xem số này.')
    return Response(rows.detail(v, key))


# ---- chỉ tiêu
LIMIT = {'ty_le': 100, 'chot': 100, 'bill': 10 ** 10, 'quay_lai': 100_000, 'thu': 10 ** 12}


def _month(raw):
    d = parse(f'{raw}-01' if raw and len(raw) == 7 else raw)
    return first_of(d or timezone.localdate())


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, needs('reports.goals')])
def goals_view(request):
    """GET ?month=&dept= (trống: các cơ sở). POST {month, dept, values: [{id, code, value}]}. Có hiệu lực từ ngày 1 tháng đó, các tháng sau giữ nguyên tới khi đặt lại."""
    d = request.data if request.method == 'POST' else request.query_params
    month, dept = _month(d.get('month')), d.get('dept') or ''
    if dept:
        x = people.DEPTS.get(dept)
        if not x or not x.goals:
            fail('Bộ phận này chưa có chỉ tiêu.')
        codes, field = list(x.goals.values()), 'user'
        who = {u.pk: (u.display_name, u.home_clinic.name if u.home_clinic else '') for u in sorted(User.objects.filter(role__in=x.roles, is_active=True).select_related('home_clinic'), key=lambda u: u.display_name)}
    else:
        codes, field = ['thu'], 'clinic'
        who = {c.pk: (c.name, '') for c in Clinic.objects.filter(is_active=True).order_by('-is_main', 'name')}
    if request.method == 'POST':
        values = d.get('values')
        if not isinstance(values, list):
            fail('Không có gì để lưu.')
        if month < add_months(first_of(timezone.localdate()), -1):
            fail('Chỉ đặt được cho tháng trước, tháng này và các tháng sau.')
        with transaction.atomic():
            for i in values:
                pk, code, n = (i.get(k) for k in ('id', 'code', 'value')) if isinstance(i, dict) else (None, None, None)
                if pk not in who or code not in codes or isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= LIMIT[code]:
                    fail(f'{Goal.CODES.get(code, "Chỉ tiêu")} của {who.get(pk, ("người này",))[0]} không hợp lệ.')
                old = live(list(Goal.objects.filter(**{field: pk}, code=code)), f'{field}_id', pk, code, month)
                if (old or 0) == n:
                    continue
                g, _ = Goal.objects.update_or_create(**{f'{field}_id': pk}, code=code, month=month, defaults={'value': n, 'set_by': request.user})
                log(request.user, 'kpi.goal', g, summary=f'{Goal.CODES[code]} của {who[pk][0]}, từ tháng {month:%m/%Y}', changes={'value': [old or 0, n]})
    rows_ = list(Goal.objects.filter(**{f'{field}__in': list(who)}))
    past = _last(x if dept else None, month, request.user, who)
    return Response({'month': f'{month:%Y-%m}', 'codes': [{'code': c, 'name': Goal.CODES[c]} for c in codes], 'rows': [
        {'id': pk, 'name': n, 'sub': s, 'values': {c: live(rows_, f'{field}_id', pk, c, month) for c in codes}, 'last': past.get(pk, {})} for pk, (n, s) in who.items()]})


def _last(dept, month, user, who):
    """Kết quả tháng trước để tham khảo khi đặt."""
    v = View(user, {'clinic': 'all'})
    v.a = add_months(month, -1)
    v.b = v.end = last_of(v.a)
    if dept is None:
        return {pk: {'thu': v.at(pk).paid(v.a, v.b)} for pk in who}
    t = people.Team(v, dept, year=False)
    by = people.roll(t.inside(v.a, v.b), lambda f: f[0])
    return {u.pk: {code: people.value(dept.col(k), by.get(u.pk)) for k, code in dept.goals.items()} for u in t.people}
