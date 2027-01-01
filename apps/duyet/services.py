"""Nơi duy nhất trả lời "phiếu này ai duyệt". Đề xuất chi, nghỉ phép, đăng ký ca đều gọi vào đây.

  build_chain('expense', user, 1_500_000) -> [{'role', 'label'}, ...]   các bước, chụp lại lúc tạo phiếu
  can_act(user, 'expense', role, requester, clinic_id)                  người này ký bước đó được không
"""
import time

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import ROLE_CHOICES
from apps.accounts.scoping import accessible_clinic_ids

from .registry import FLOWS, LEAD, LEAD_OF, OWNER, WHO

_ROLE = dict(ROLE_CHOICES)
_TTL = 5
_cache = {'at': None, 'rows': {}}


def clear_cache():
    _cache.update(at=None, rows={})


def flow_config(code):
    """{'groups': {mã nhóm: [{who, min}]}, 'manager_override': bool}"""
    from .models import ApprovalFlow
    if _cache['at'] is None or time.monotonic() - _cache['at'] > _TTL:
        _cache.update(at=time.monotonic(), rows={r.code: r for r in ApprovalFlow.objects.all()})
    f, row = FLOWS[code], _cache['rows'].get(code)
    saved = row.groups if row else {}
    return {
        'groups': {g.code: saved.get(g.code, [{'who': w, 'min': m} for w, m in g.steps]) for g in f.groups},
        'manager_override': row.manager_override if row else f.manager_override,
    }


def group_of(code, role):
    return next(g for g in FLOWS[code].groups if role in g.roles)


def _label(who, role):
    return f'{WHO[LEAD]} ({_ROLE[role]})' if who == LEAD else WHO[who]


def build_chain(code, requester_role, amount=0, steps=None):
    """Bước mà chính vai của người đề xuất phải ký thì bỏ; vai không có Lead riêng thì bỏ bước Trưởng bộ phận.
    Danh sách rỗng = tự thông qua."""
    if steps is None:
        steps = flow_config(code)['groups'][group_of(code, requester_role).code]
    chain = []
    for s in steps:
        role = LEAD_OF.get(requester_role) if s['who'] == LEAD else s['who']
        if role and role != requester_role and (amount or 0) >= s['min'] and role not in [c['role'] for c in chain]:
            chain.append({'role': role, 'label': _label(s['who'], role)})
    return chain


def can_act(user, code, step_role, requester, clinic_id=None):
    """Đúng vai của bước. Chủ DN ký thay mọi bước. Không ai tự duyệt phiếu của mình, trừ Chủ DN.
    Quản lý chỉ ký được phiếu của cơ sở mình phụ trách."""
    if not step_role or user is None:
        return False
    if user.role == OWNER:
        return True
    if requester is not None and user.id == requester.id:
        return False
    if user.role != 'QUAN_LY':
        return user.role == step_role
    if step_role != 'QUAN_LY' and not flow_config(code)['manager_override']:
        return False
    clinic_id = clinic_id or getattr(requester, 'home_clinic_id', None)
    allowed = accessible_clinic_ids(user)
    return clinic_id is None or allowed is None or clinic_id in allowed


def is_approver(user, code):
    """Có thể phải duyệt loại phiếu này (để hiện tab "Chờ tôi duyệt")."""
    if user.role in (OWNER, 'QUAN_LY') or user.role in LEAD_OF.values():
        return True
    return any(s['who'] == user.role for steps in flow_config(code)['groups'].values() for s in steps)


# ---- phiếu giữ các bước ngay trong ô JSON `steps` (nghỉ phép, đăng ký ca) ----
def start(obj, code, amount=0):
    obj.steps = [{**s, 'status': 'cho'} for s in build_chain(code, obj.user.role, amount)]


def steps_of(obj, code):
    """Phiếu tạo trước khi có luồng duyệt thì chưa chụp bước: tính theo luồng hiện tại."""
    if obj.steps or obj.status != 'pending':
        return obj.steps
    return [{**s, 'status': 'cho'} for s in build_chain(code, obj.user.role)] or [
        {'role': OWNER, 'label': WHO[OWNER], 'status': 'cho'}]


def current_step(obj, code):
    return next((s for s in steps_of(obj, code) if s['status'] == 'cho'), None) if obj.status == 'pending' else None


def can_approve(user, obj, code):
    step = current_step(obj, code)
    return bool(step) and can_act(user, code, step['role'], obj.user, obj.clinic_id)


def signed_by(user, obj):
    return any(s.get('by') == user.id for s in obj.steps)


def sign(obj, code, user, ok, note=''):
    """Ký bước hiện tại (chưa lưu). Trả True nếu phiếu đã xong (duyệt hết hoặc bị từ chối)."""
    steps = [dict(s) for s in steps_of(obj, code)]
    step = next(s for s in steps if s['status'] == 'cho')
    step.update(status='duyet' if ok else 'tu_choi', by=user.id, by_name=user.display_name,
                at=timezone.now().isoformat(), note=note)
    obj.steps = steps
    return not ok or all(s['status'] == 'duyet' for s in steps)


def approvers(code, step_role, requester, clinic_id=None):
    """Những người cần báo khi tới bước này. Không ai giữ vai đó thì báo Chủ DN."""
    from django.contrib.auth import get_user_model
    active = get_user_model().objects.filter(is_active=True)
    people = [u for u in active.filter(role=step_role) if can_act(u, code, step_role, requester, clinic_id)]
    return people or list(active.filter(role=OWNER).exclude(pk=getattr(requester, 'pk', None)))


def notify(code, step_role, requester, clinic_id, notif_type, title, body='', data=None):
    """Báo sau khi đã lưu xong; báo hỏng không làm hỏng phiếu."""
    from apps.chat.notifications import send_notification

    def run():
        for u in approvers(code, step_role, requester, clinic_id):
            send_notification(u, notif_type, title, body=body, data=data)
    transaction.on_commit(run, robust=True)
