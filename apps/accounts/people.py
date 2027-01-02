"""Nhân viên, tài khoản: tạo, sửa, giao vị trí, khoá, chuyển việc. Cài đặt > Nhân viên, tài khoản."""
import unicodedata
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import ActivityLog
from apps.audit.services import log
from apps.quyen.services import DEPARTMENTS, OWNER_FIELDS, custom_roles, role_perms
from apps.quyen.services import clear_cache as clear_roles
from apps.quyen.views import needs

from . import security
from .models import ROLE_CHOICES, AccountToken, Clinic, User, UserClinicAccess
from .scoping import accessible_clinic_ids
from .security import fail, setting

OWNER, MKT_ROLES = 'CHU_DN', ('MKT', 'LEAD_MKT')
CAN_MANAGE = [IsAuthenticated, needs('users.manage')]
ROLE_NAME = dict(ROLE_CHOICES)


# ---- quyền trên từng người ----
def owner_only(role_key):
    """Vai Quản lý, và mọi vai tạo được tài khoản hoặc sửa được phân quyền: chỉ Chủ doanh nghiệp đụng tới."""
    custom = custom_roles().get(role_key)
    base = custom.base if custom else role_key
    perms = role_perms(role_key)
    return base in (OWNER, 'QUAN_LY') or bool(perms['users.manage'] or perms['roles.update'])


def guard(actor, *role_keys):
    if actor.role != OWNER and any(owner_only(r) for r in role_keys):
        raise PermissionDenied('Chỉ Chủ doanh nghiệp mới tạo, sửa, khoá được tài khoản Chủ doanh nghiệp, Quản lý và vai có quyền quản trị.')


def role_label(key):
    custom = custom_roles().get(key)
    return custom.name if custom else ROLE_NAME.get(key, key)


# ---- bộ phận, kênh Marketing ----
class Mkt:
    def __init__(self):
        from apps.cauhinh.models import CatalogItem
        from apps.marketing.flow import Team
        self.team = Team()
        self.channels = list(CatalogItem.objects.filter(kind='mkt_channel', is_active=True))
        self.depts = list(CatalogItem.objects.filter(kind='mkt_dept', is_active=True))

    def of(self, user):
        return self.team.of(user) if user.is_active else []

    def owned(self, user):
        return [c.code for c in self.channels if c.data.get('owner') == user.pk]


def _roles(dept):
    """Vai của bộ phận. Bộ phận sửa từ bản cũ có thể mất ô này thì suy ra theo mã."""
    return dept.data.get('roles') or {'bs': ['BS'], 'ctv': ['KHAC'], 'lead': ['LEAD_MKT']}.get(dept.code, ['MKT'])


def fits(dept, role):
    roles = _roles(dept)
    return role in roles or role.removeprefix('LEAD_') in roles


def _save_item(actor, item, data, what):
    from apps.cauhinh.services import clear_cache
    if data != item.data:
        log(actor, 'catalog.update', item, summary=f'{what}: {item.name}', changes={'data': [item.data, data]})
        item.data = data
        item.save(update_fields=['data'])
        clear_cache()


def save_mkt(actor, user, depts, channels):
    """Bộ phận để trống danh sách nghĩa là mọi người đúng vai. Ghi tên ai vào thì phải ghi luôn những người đang có, không ai bị rơi ra."""
    from apps.cauhinh.models import CatalogItem
    items = list(CatalogItem.objects.select_for_update().filter(kind='mkt_dept'))
    if user.role not in MKT_ROLES:             # bác sĩ, cộng tác viên tự vào bộ phận của vai mình, vai khác thì không thuộc bộ phận nào
        depts = [i.code for i in items if user.role in _roles(i)]
    if depts is not None:
        known = {i.code for i in items if fits(i, user.role)}
        if set(depts) - known:
            fail('Bộ phận Marketing không hợp với vai trò này.')
        active = list(User.objects.filter(is_active=True).values_list('pk', 'role'))
        for i in items:
            members, roles, want = i.data.get('members') or [], i.data.get('roles') or [], i.code in depts
            others = [m for m in members if m != user.pk] if members else [pk for pk, r in active if r in roles and pk != user.pk]
            after = others + [user.pk] if want else others
            if members:
                same = set(after) == set(members)
            else:
                same = want == (user.role in roles)
            if same:
                continue
            if not after and user.role in roles:
                fail(f'{user.display_name} là người duy nhất của bộ phận {i.name}. Thêm người khác vào bộ phận này trước.')
            data = {**i.data, 'members': after}
            if data.get('default') == user.pk and not want:
                data['default'] = None
            _save_item(actor, i, data, 'Bộ phận Marketing')
    if channels is not None:
        if user.role not in MKT_ROLES:
            channels = []
        rows = list(CatalogItem.objects.select_for_update().filter(kind='mkt_channel'))
        if set(channels) - {c.code for c in rows}:
            fail('Kênh không còn trong danh mục.')
        for c in rows:
            if c.code in channels:
                _save_item(actor, c, {**c.data, 'owner': user.pk}, 'Kênh')
            elif c.data.get('owner') == user.pk:
                _save_item(actor, c, {**c.data, 'owner': None}, 'Kênh')


# ---- một dòng trong danh sách ----
def status_of(u, link):
    if not u.is_active:
        return 'khoa'
    if u.is_slot:
        return 'cho'
    if u.has_usable_password():
        return 'on'
    return 'moi' if link else 'het'


def rows(qs, me, mkt=None):
    mkt, now = mkt or Mkt(), timezone.now()
    users = list(qs.prefetch_related('clinic_access__clinic'))
    links = {}
    for t in AccountToken.objects.filter(user__in=users).exclude(kind=AccountToken.CODE).order_by('id'):
        links[t.user_id] = t
    out = []
    for u in users:
        t = links.get(u.pk)
        live = t if t and not t.used_at and t.expires_at > now else None
        out.append({
            'id': u.pk, 'name': u.display_name, 'display_name': u.display_name, 'phone': u.phone, 'email': u.email or '', 'username': u.username,
            'role': u.role, 'role_key': u.role_key, 'role_display': u.get_role_display(), 'is_active': u.is_active,
            'avatar': u.avatar.url if u.avatar else None, 'created_at': u.created_at, 'last_login': u.last_login,
            'home_clinic': u.home_clinic_id, 'assigned_clinics': [{'id': a.clinic_id, 'name': a.clinic.name} for a in u.clinic_access.all()],
            'depts': mkt.of(u), 'channels': mkt.owned(u), 'is_tech_support': u.is_tech_support, 'me': u.pk == me.pk,
            'status': status_of(u, live), 'trial': u.is_slot and u.has_usable_password(), 'reset': bool(live and live.kind == AccountToken.RESET and u.has_usable_password() and live.created_by_id),
            'link_until': t.expires_at if t else None, 'locked_at': u.locked_at,
            'can_edit': me.role == OWNER or not owner_only(u.role_key), 'blocked': bool(u.login_until and u.login_until > now),
        })
    return out


def one(u, me):
    return rows(User.objects.filter(pk=u.pk), me)[0]


def link_data(t, user):
    return {'token': security.link_token(t), 'kind': t.kind, 'until': t.expires_at, 'user': user.pk}


# ---- kiểm và lưu ----
def _names(v):
    return ' '.join(str(v or '').split())


def _username(name):
    s = unicodedata.normalize('NFD', name.replace('đ', 'd').replace('Đ', 'D'))
    base = ''.join(c for c in s if c.isascii() and c.isalnum()).lower()[:30] or 'nhanvien'
    code, n = base, 2
    while User.objects.filter(username__iexact=code).exists():
        code, n = f'{base}{n}', n + 1
    return code


def save_person(actor, data, user=None, slot=False):
    """Tạo (user=None) hoặc sửa. Khi sửa chỉ đụng tới ô có gửi lên. Trả (người, danh sách thay đổi)."""
    clear_roles()
    new = user is None
    if new:
        user = User(is_slot=slot)
    changes, has = {}, lambda *k: any(x in data for x in k)

    def put(field, value, label, show=lambda v: v or ''):
        old = getattr(user, field)
        if old != value:
            if not new:
                changes[label] = [show(old), show(value)]
            setattr(user, field, value)

    if not new:
        guard(actor, user.role_key)
    if new or has('role'):
        key = str(data.get('role') or '')
        custom = custom_roles().get(key)
        if not custom and key not in ROLE_NAME:
            fail('Chọn vai trò.')
        guard(actor, key)
        if not new and key != user.role_key:
            if user.pk == actor.pk:
                fail('Không tự đổi vai trò của chính mình.')
            changes['Vai trò'] = [role_label(user.role_key), role_label(key)]
        user.role, user.custom_role = (custom.base, custom.code) if custom else (key, '')
    if new or has('name'):
        name = _names(data.get('name'))
        if not name:
            fail('Nhập tên vị trí.' if slot else 'Nhập họ và tên.')
        if len(name) > 100:
            fail('Tên dài quá 100 ký tự.')
        if name != user.get_full_name():
            if not new:
                changes['Họ tên'] = [user.display_name, name]
            user.first_name, user.last_name = name, ''
    if not (slot or user.is_slot):
        if new or has('phone'):
            if new or security.digits(data.get('phone')) != security.digits(user.phone):
                put('phone', security.clean_phone(data.get('phone'), user, required=True), 'Điện thoại')
        if new or has('email'):
            put('email', security.clean_email(data.get('email'), user), 'Email')
        if not user.phone and not user.email:
            fail('Cần số điện thoại hoặc email để đăng nhập.')
    if has('is_tech_support'):
        put('is_tech_support', data['is_tech_support'] is True, 'Nhận báo cáo sự cố', lambda v: 'Có' if v else 'Không')

    # cơ sở
    clinic_ids = None
    if user.role == OWNER:
        user.home_clinic, clinic_ids = (None, []) if new else (user.home_clinic, None)
    elif new or has('clinic_ids', 'home_clinic'):
        now_ids = [] if new else list(user.clinic_access.values_list('clinic_id', flat=True))
        ids = data.get('clinic_ids', now_ids)
        if not isinstance(ids, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
            fail('Cơ sở không hợp lệ.')
        names = dict(Clinic.objects.values_list('id', 'name'))
        if set(ids) - set(names):
            fail('Cơ sở không còn trong hệ thống.')
        allowed = accessible_clinic_ids(actor)
        if allowed is not None and (set(ids) ^ set(now_ids)) - set(allowed):
            fail('Bạn chỉ gán được cơ sở mà mình đang quản lý.')
        if not ids:
            fail('Chọn ít nhất một cơ sở.')
        home = data.get('home_clinic', user.home_clinic_id)
        if home is None and ids:
            home = ids[0]
        if home not in ids and has('home_clinic'):
            fail('Cơ sở chính phải nằm trong các cơ sở đã chọn.')
        home = home if home in ids else (ids[0] if ids else None)
        if home != user.home_clinic_id:
            if not new:
                changes['Cơ sở chính'] = [names.get(user.home_clinic_id, ''), names.get(home, '')]
            user.home_clinic_id = home
        if set(ids) != set(now_ids):
            changes['Cơ sở'] = [', '.join(names[i] for i in now_ids), ', '.join(names[i] for i in ids)]
        clinic_ids = ids
    if new:
        user.username = _username(user.first_name)
        user.set_unusable_password()
    user.save()
    if clinic_ids is not None:
        UserClinicAccess.objects.filter(user=user).exclude(clinic_id__in=clinic_ids).delete()
        for cid in clinic_ids:
            UserClinicAccess.objects.get_or_create(user=user, clinic_id=cid)

    # Marketing
    depts, channels = data.get('depts'), data.get('channels')
    if any(v is not None and (not isinstance(v, list) or any(not isinstance(x, str) for x in v)) for v in (depts, channels)):
        fail('Bộ phận, kênh không hợp lệ.')
    if user.role in MKT_ROLES and not slot and not depts and (new or has('depts')):
        fail('Chọn bộ phận Marketing.')
    if depts is not None or channels is not None or 'Vai trò' in changes or new:
        before = Mkt()
        old = (before.of(user), before.owned(user))
        if depts is None and user.role in MKT_ROLES:
            depts = [d for d in old[0] if any(i.code == d and fits(i, user.role) for i in before.depts)]
        save_mkt(actor, user, depts, channels if channels is not None or user.role in MKT_ROLES else [])
        after = Mkt()
        if not new:
            dn, cn = {i.code: i.name for i in after.depts}, {i.code: i.name for i in after.channels}
            for label, a, b, nm in (('Bộ phận Marketing', old[0], after.of(user), dn), ('Kênh', old[1], after.owned(user), cn)):
                if set(a) != set(b):
                    changes[label] = [', '.join(nm.get(x, x) for x in a), ', '.join(nm.get(x, x) for x in b)]
    if not new and 'Vai trò' in changes:
        security.end_sessions(user)         # màn hình đang mở vẫn theo vai cũ, đăng nhập lại cho đúng
    return user, changes


def tell(user, title, body):
    from apps.chat.notifications import send_notification
    transaction.on_commit(lambda: send_notification(user, 'general', title, body=body))
    if user.email and security.email_ready():
        transaction.on_commit(lambda: security.deliver(title, f'Chào {user.display_name},\n\n{body}\n\nKhông phải bạn thì báo ngay cho chủ phòng khám.', user.email))


def tell_owners(actor, title, body):
    from apps.chat.notifications import send_notification
    for o in User.objects.filter(role=OWNER, is_active=True).exclude(pk=actor.pk):
        transaction.on_commit(lambda o=o: send_notification(o, 'general', title, body=body))


def create(actor, data):
    slot = data.get('is_slot') is True
    user, _ = save_person(actor, data, slot=slot)
    log(actor, 'user.create', user, summary=f'{user.display_name}, {"vị trí tạo sẵn, " if slot else ""}vai {user.get_role_display()}', clinic_id=user.home_clinic_id)
    return user, None if slot else security.make_link(user, AccountToken.INVITE, actor)


# ---- API ----
@api_view(['GET', 'POST'])
@permission_classes(CAN_MANAGE)
def users_view(request):
    if request.method == 'POST':
        with transaction.atomic():
            user, t = create(request.user, request.data)
        return Response({**one(user, request.user), 'link': t and link_data(t, user)}, status=201)
    qs = User.objects.all()
    if request.query_params.get('role'):
        qs = qs.filter(role=request.query_params['role'])
    return Response(rows(qs, request.user))


@api_view(['POST'])
@permission_classes(CAN_MANAGE)
def bulk_view(request):
    """{rows: [...]}: được hết hoặc không tạo ai. Lỗi trả theo từng dòng."""
    items = request.data.get('rows')
    if not isinstance(items, list) or not 1 <= len(items) <= 200 or any(not isinstance(x, dict) for x in items):
        fail('Dán từ 1 đến 200 dòng.')
    made, errors = [], {}
    with transaction.atomic():
        for n, x in enumerate(items):
            try:
                with transaction.atomic():
                    made.append(create(request.user, x))
            except (ValidationError, PermissionDenied) as e:
                d = e.detail.get('detail') if isinstance(e.detail, dict) else e.detail
                errors[n] = str(d[0] if isinstance(d, list) else d)
        if errors:
            transaction.set_rollback(True)
    if errors:
        from apps.cauhinh.services import clear_cache
        clear_cache()
        return Response({'detail': 'Có dòng chưa đúng, chưa tạo ai.', 'rows': errors}, status=400)
    return Response([{**one(u, request.user), 'link': t and link_data(t, u)} for u, t in made], status=201)


def _live(u):
    return u.is_active and not u.is_slot and u.has_usable_password()


def _login_changes(u, data):
    return _live(u) and (('phone' in data and bool(u.phone) and security.digits(data['phone']) != security.digits(u.phone))
                         or ('email' in data and str(data['email'] or '').strip().lower() != (u.email or '').lower()))


def _get(request, pk, lock=False):
    qs = User.objects.select_for_update() if lock else User.objects
    user = qs.filter(pk=pk).first()
    if user is None:
        fail('Tài khoản này không còn.')
    return user


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes(CAN_MANAGE)
def user_view(request, pk):
    me = request.user
    if request.method == 'GET':
        return Response(one(_get(request, pk), me))
    if request.method == 'PATCH' and _login_changes(_get(request, pk), request.data):
        security.need_password(me, request.data.get('password'))       # ngoài transaction: sai thì vẫn phải đếm số lần sai
    with transaction.atomic():
        user = _get(request, pk, True)
        guard(me, user.role_key)
        if request.method == 'DELETE':
            if user.pk == me.pk or user.last_login or user.has_usable_password() or not user.is_active or holdings(user) or _tied(user):
                fail('Chỉ xoá được người chưa đăng nhập lần nào và chưa giữ việc gì. Người đã làm việc thì khoá tài khoản.')
            clear_mkt(me, user)
            log(me, 'user.delete', user, summary=f'{user.display_name}, vai {user.get_role_display()}')
            user.delete()
            return Response(status=204)
        old_phone, old_email = user.phone, user.email
        live = _live(user)
        user, changes = save_person(me, request.data, user)
        if live and ('Điện thoại' in changes and old_phone or 'Email' in changes):
            if user.pk != me.pk:
                tell(user, 'Thông tin đăng nhập của bạn vừa đổi', f'{me.display_name} đã đổi {" và ".join(x for x in ("Điện thoại", "Email") if x in changes).lower()} dùng để đăng nhập.')
                if old_email and old_email != user.email and security.email_ready():
                    transaction.on_commit(lambda: security.deliver('Email đăng nhập của bạn vừa đổi', f'{me.display_name} đã thay email này bằng email khác. Không phải bạn yêu cầu thì báo ngay cho chủ phòng khám.', old_email))
        if changes:
            log(me, 'user.update', user, summary=user.display_name, changes=changes, clinic_id=user.home_clinic_id)
    return Response(one(user, me))


@api_view(['GET', 'POST'])
@permission_classes(CAN_MANAGE)
def link_view(request, pk):
    """GET: lấy lại link còn hạn · POST: tạo link mới, link cũ hỏng."""
    me = request.user
    with transaction.atomic():
        user = _get(request, pk, True)
        guard(me, user.role_key)
        if not user.is_active:
            fail('Tài khoản đang khoá. Mở lại trước đã.')
        if request.method == 'GET':
            t = security.open_link(user)
            if t is None or t.created_by_id is None:
                fail('Link đã dùng hoặc hết hạn. Tạo link mới.')
            return Response(link_data(t, user))
        kind = AccountToken.RESET if user.has_usable_password() else AccountToken.INVITE
        t = security.make_link(user, kind, me)
        what = 'Tạo link dùng thử' if user.is_slot else 'Tạo link đặt lại mật khẩu' if kind == AccountToken.RESET else 'Tạo link mời mới'
        log(me, 'user.link', user, summary=f'{user.display_name}: {what.lower()}', clinic_id=user.home_clinic_id)
        if kind == AccountToken.RESET and not user.is_slot and user.pk != me.pk:
            tell(user, 'Có link đặt lại mật khẩu cho bạn', f'{me.display_name} vừa tạo link đặt lại mật khẩu tài khoản của bạn.')
            tell_owners(me, f'Đặt lại mật khẩu của {user.display_name}', f'{me.display_name} vừa tạo link đặt lại mật khẩu.')
    return Response(link_data(t, user), status=201)


@api_view(['POST'])
@permission_classes(CAN_MANAGE)
def give_view(request, pk):
    """Giao vị trí tạo sẵn cho người thật."""
    me = request.user
    with transaction.atomic():
        user = _get(request, pk, True)
        guard(me, user.role_key)
        if not user.is_slot or not user.is_active:
            fail('Vị trí này đã có người.')
        old = user.display_name
        user.is_slot = False
        user.phone, user.email, user.last_login = '', None, None
        user, _ = save_person(me, {**request.data, 'phone': request.data.get('phone'), 'email': request.data.get('email')}, user)
        user.set_unusable_password()
        user.lock_pin_hash, user.username = '', _username(user.first_name)
        user.save()
        security.end_sessions(user)
        t = security.make_link(user, AccountToken.INVITE, me)
        log(me, 'user.give', user, summary=f'Giao vị trí {old} cho {user.display_name}', clinic_id=user.home_clinic_id)
    return Response({**one(user, me), 'link': link_data(t, user)})


@api_view(['GET'])
@permission_classes(CAN_MANAGE)
def user_log(request, pk):
    _get(request, pk)
    return Response([{'id': x.pk, 'at': x.created_at, 'by': x.actor_name, 'action': x.action, 'summary': x.summary, 'changes': x.changes}
                     for x in ActivityLog.objects.filter(target_type='accounts.user', target_id=pk)[:100]])


# ---- việc đang giữ, khoá, mở lại ----
def holdings(user):
    """[{key, label, count, unit, qs, field, roles, later}] những gì đang đứng tên người này và phải có người làm tiếp."""
    from apps.appointments.models import Appointment
    from apps.cauhinh.models import CatalogItem
    from apps.customers.models import Customer
    from apps.inbox.models import Conversation
    from apps.marketing.models import DriveMail, Plan, PlanLine, SeedAccount, SeedChat, Shoot, TaskStep
    out, now, today = [], timezone.now(), timezone.localdate()

    def add(key, label, unit, qs, field, roles, later='Để trống, giao sau'):
        n = qs.count()
        if n:
            out.append({'key': key, 'label': label, 'count': n, 'unit': unit, 'qs': qs, 'field': field, 'roles': roles, 'later': later})
    names = {'sale': 'Sale', 'tele': 'Tele', 'cskh': 'CSKH', 'ads': 'Ads', 'truc_page': 'Trực page'}
    team = {f: roles for f, roles in DEPARTMENTS.values()}
    for f in OWNER_FIELDS:
        add(f'kh_{f}', f'Khách đang phụ trách ({names[f]})', 'khách', Customer.objects.filter(is_deleted=False, **{f: user}), f, team[f], 'Đưa về chưa phân, chia sau')
    ahead = Appointment.objects.filter(scheduled_at__gte=now, status__in=('pending', 'confirmed'))
    for f, label, roles in (('doctor', 'bác sĩ tư vấn', ('BS',)), ('bs_dieu_tri', 'bác sĩ điều trị', ('BS',)), ('ktv', 'KTV', ('KTV',)), ('sale', 'Sale', team['sale'])):
        add(f'lich_{f}', f'Lịch hẹn sắp tới ({label})', 'lịch', ahead.filter(**{f: user}), f, roles)
    add('ct', 'Quảng cáo đang chạy, từ tháng này', 'dòng kế hoạch', PlanLine.objects.filter(runner=user, item__plan__month__gte=today.replace(day=1)).exclude(item__plan__status=getattr(Plan, 'OLD', '')), 'runner', team['ads'])
    mkt_roles = team['ads'] if user.role in MKT_ROLES else (user.role,)
    add('viec', 'Việc Marketing chưa xong', 'bước', TaskStep.objects.filter(assignee=user, done_at__isnull=True, task__status__in=('cho', 'lam')), 'assignee', mkt_roles)
    add('quay_bs', 'Buổi quay sắp tới (bác sĩ)', 'buổi', Shoot.objects.filter(doctor=user, cancelled=False, start__gte=now), 'doctor', ('BS',))
    add('quay', 'Buổi quay sắp tới (người quay)', 'buổi', Shoot.objects.filter(crew=user, cancelled=False, start__gte=now), 'crew', mkt_roles)
    seeders = ('SEEDING', 'LEAD_SEEDING')
    add('mail_kho', 'Mail giữ tư liệu trên Drive', 'mail', DriveMail.objects.filter(keeper=user, is_active=True), 'keeper', mkt_roles)
    add('seed_nick', 'Nick seeding phụ trách', 'nick', SeedAccount.objects.filter(owner=user), 'owner', seeders)
    add('seed_chat', 'Khách đang nhắn nick', 'khách', SeedChat.objects.filter(user=user, step__in=SeedChat.OPEN), 'user', seeders)
    add('hoi_thoai', 'Hội thoại Trực page đang mở', 'hội thoại', Conversation.objects.filter(user=user).exclude(status=Conversation.DONE), 'user', team['truc_page'])
    add('kenh', 'Kênh phụ trách', 'kênh', CatalogItem.objects.filter(kind='mkt_channel', data__owner=user.pk), 'owner', team['ads'])
    return out


def _tied(user):
    """Đã xếp ca hoặc đặt lương thì không xoá hẳn được, xoá là mất theo."""
    return any(getattr(user, n).exists() for n in ('shift_assignments', 'attendances', 'leave_requests', 'monthly_salaries', 'tua_allocations')) or hasattr(user, 'salary_config')


def clear_mkt(actor, user):
    from apps.cauhinh.models import CatalogItem
    for i in CatalogItem.objects.select_for_update().filter(kind='mkt_dept'):
        if user.pk in (i.data.get('members') or []) or i.data.get('default') == user.pk:
            _save_item(actor, i, {**i.data, 'members': [m for m in i.data.get('members') or [] if m != user.pk],
                                  'default': None if i.data.get('default') == user.pk else i.data.get('default')}, 'Bộ phận Marketing')
    for c in CatalogItem.objects.select_for_update().filter(kind='mkt_channel', data__owner=user.pk):
        _save_item(actor, c, {**c.data, 'owner': None}, 'Kênh')


def _receivers(h, user):
    return [u for u in User.objects.filter(role__in=h['roles'], is_active=True, is_slot=False).exclude(pk=user.pk).order_by('first_name') if u.has_usable_password()]


@api_view(['GET'])
@permission_classes(CAN_MANAGE)
def holdings_view(request, pk):
    user = _get(request, pk)
    return Response([{**{k: h[k] for k in ('key', 'label', 'count', 'unit', 'later')}, 'people': [{'id': u.pk, 'name': u.display_name} for u in _receivers(h, user)]}
                     for h in holdings(user)])


@api_view(['POST'])
@permission_classes(CAN_MANAGE)
def lock_view(request, pk):
    """{moves: {key: id người nhận | 'later'}}"""
    me, moves = request.user, request.data.get('moves') or {}
    if not isinstance(moves, dict):
        fail('Dữ liệu không hợp lệ.')
    with transaction.atomic():
        user = _get(request, pk, True)
        guard(me, user.role_key)
        if user.pk == me.pk:
            fail('Không tự khoá tài khoản của chính mình.')
        if not user.is_active:
            fail('Tài khoản này đã khoá rồi.')
        done, got = [], {}
        for h in holdings(user):
            to = moves.get(h['key'])
            if to in (None, ''):
                if setting('need_handover'):
                    fail(f'Chọn người nhận cho mục {h["label"]}, hoặc chọn để giao sau.')
                continue
            new = None
            if to != 'later':
                new = next((u for u in _receivers(h, user) if u.pk == to), None)
                if new is None:
                    fail(f'Người nhận mục {h["label"]} không phù hợp.')
            _move(me, h, user, new)
            text = f'{h["count"]} {h["unit"]}'
            done.append(f'{text} {"cho " + new.display_name if new else "để giao sau"}')
            if new:
                got.setdefault(new, []).append(f'{h["label"]}: {text}')
        user.is_active, user.locked_at = False, timezone.now()
        user.save(update_fields=['is_active', 'locked_at'])
        user.account_tokens.filter(used_at__isnull=True).update(used_at=timezone.now())
        security.end_sessions(user)
        log(me, 'user.lock', user, summary=f'{user.display_name}{": chuyển " + ", ".join(done) if done else ""}', clinic_id=user.home_clinic_id)
        from apps.chat.notifications import send_notification
        for u, items in got.items():
            transaction.on_commit(lambda u=u, items=items: send_notification(u, 'general', f'Bạn nhận việc của {user.display_name}', body='. '.join(items)))
    return Response(one(user, me))


def _move(actor, h, old, new):
    if h['field'] == 'owner':
        for c in h['qs'].select_for_update():
            _save_item(actor, c, {**c.data, 'owner': new and new.pk}, 'Kênh')
    elif h['field'] == 'crew':
        for s in h['qs']:
            s.crew.remove(old)
            if new:
                s.crew.add(new)
    else:
        h['qs'].update(**{h['field']: new}, **({'tele_at': new and timezone.now(), 'late_told_at': None} if h['key'] == 'kh_tele' else {}))


@api_view(['POST'])
@permission_classes(CAN_MANAGE)
def unlock_view(request, pk):
    me = request.user
    with transaction.atomic():
        user = _get(request, pk, True)
        guard(me, user.role_key)
        if user.is_active:
            fail('Tài khoản này đang hoạt động.')
        user.is_active, user.locked_at = True, None
        user.login_fails, user.login_until = 0, None
        user.save(update_fields=['is_active', 'locked_at', 'login_fails', 'login_until'])
        log(me, 'user.unlock', user, summary=user.display_name, clinic_id=user.home_clinic_id)
    return Response(one(user, me))


# ---- công khai: đặt mật khẩu qua link, quên mật khẩu ----
def public(fn):
    return api_view(['POST'])(authentication_classes([])(permission_classes([AllowAny])(fn)))


def _me_card(t):
    u = t.user
    return {'name': u.display_name, 'phone': u.phone, 'email': u.email or '', 'username': u.username, 'role': u.get_role_display(), 'slot': u.is_slot,
            'kind': t.kind, 'min': setting('min_password'), 'until': t.expires_at}


@public
def link_check(request):
    return Response(_me_card(security.read_link(request.data.get('token'))))


@public
def link_accept(request):
    from .serializers import CustomTokenObtainPairSerializer
    with transaction.atomic():
        t = security.read_link(request.data.get('token'))
        # chỉ một lượt giành được link, kể cả khi bấm hai lần cùng lúc
        security.check_password_rule(request.data.get('password'), t.user)
        if not AccountToken.objects.filter(pk=t.pk, used_at__isnull=True).update(used_at=timezone.now()):
            fail('Link này đã dùng rồi.')
        user = t.user
        security.set_password(user, request.data.get('password'))
        log(t.created_by if user.is_slot else user, 'user.password', user, summary=f'{user.display_name}: {"mở dùng thử" if user.is_slot else "tự đặt mật khẩu"}', clinic_id=user.home_clinic_id)
        data = CustomTokenObtainPairSerializer.session_for(user)
    return Response(data)


@public
def forgot_view(request):
    if not setting('forgot'):
        fail('Phòng khám chưa mở tự lấy lại mật khẩu. Xin quản lý link đặt lại.')
    if not security.email_ready():
        fail('Phần mềm chưa nối hộp thư để gửi mã. Xin quản lý link đặt lại.')
    if not str(request.data.get('login') or '').strip():
        fail('Nhập số điện thoại hoặc email.')
    security.send_code(request.data['login'])
    return Response({'minutes': setting('code_minutes')})


@public
def forgot_check(request):
    t = security.check_code(request.data.get('login'), request.data.get('code'))
    return Response({'token': security.link_token(t), 'min': setting('min_password')})


@api_view(['GET', 'POST'])
@permission_classes(CAN_MANAGE)
def email_view(request):
    """GET: đã nối hộp thư chưa · POST: gửi thử một thư về email của chính mình."""
    from django.conf import settings
    from django.core.mail import send_mail
    ready = security.email_ready()
    if request.method == 'POST':
        if not ready:
            fail('Chưa nối hộp thư.')
        if not request.user.email:
            fail('Tài khoản của bạn chưa có email để nhận thư thử.')
        try:
            send_mail('Thư thử từ RIO CRM', 'Hộp thư đã nối đúng. Nhân viên tự lấy lại mật khẩu được.', None, [request.user.email])
        except Exception as e:
            fail(f'Chưa gửi được: {type(e).__name__}. Kiểm tra lại địa chỉ và mật khẩu ứng dụng của hộp thư.')
        return Response({'to': request.user.email})
    return Response({'ready': ready, 'from': settings.DEFAULT_FROM_EMAIL if ready else ''})
