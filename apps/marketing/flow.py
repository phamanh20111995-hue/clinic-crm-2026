"""Luật chạy của một việc. View chỉ gọi các hàm ở đây, không tự đổi trạng thái.

cho (chờ đề bài) -> lam (đi từng bước) -> xong (đã đăng) · huy (đã huỷ). Đường lùi: trả lại bước trước,
mở lại bài đã đăng, khôi phục việc đã huỷ. Mọi hàm chạy trong transaction, việc đã khoá dòng."""
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoError
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.audit.services import log
from apps.cauhinh.services import catalog_data, catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.registry import OWNER
from apps.quyen.services import can, scope, users_with_q

from .models import ContentTask, FixNote, MktRequest, TaskStep

T, S = ContentTask, TaskStep


def fail(text):
    raise ValidationError({'detail': text})


# ---- bộ phận, người ----
class Team:
    """Ai thuộc bộ phận nào. Tạo một lần cho mỗi lượt gọi API để khỏi truy vấn lặp."""

    def __init__(self):
        self.depts = {i.code: i for i in catalog_items('mkt_dept')}
        users = list(User.objects.filter(is_active=True).order_by('first_name', 'email'))
        self.people = {}
        for code, i in self.depts.items():
            members, roles = i.data.get('members') or [], i.data.get('roles') or []
            self.people[code] = [u for u in users if (u.pk in members if members else u.role in roles)]

    def of(self, user):
        return [code for code, people in self.people.items() if any(u.pk == user.pk for u in people)]

    def default(self, code):
        """Người nhận mặc định; bộ phận chỉ có một người thì là người đó."""
        people, i = self.people.get(code, []), self.depts.get(code)
        chosen = next((u for u in people if i and u.pk == i.data.get('default')), None)
        return chosen or (people[0] if len(people) == 1 else None)

    def has(self, code, user_id):
        return any(u.pk == user_id for u in self.people.get(code, []))

    def managers(self):
        """Bộ phận chưa có ai thì báo người quản lý Marketing để việc không bị bỏ quên."""
        return list(User.objects.filter(users_with_q('mkt.manage'), is_active=True))

    def anywhere(self, user_id):
        return any(self.has(code, user_id) for code in self.people)


def visible_q(user, team=None):
    sc = scope(user, 'mkt.read')
    if sc in ('all', 'team'):
        return Q(pk__isnull=False)
    if sc is None:
        return Q(pk__in=[])
    team = team or Team()
    mine = S.objects.filter(Q(assignee=user) | Q(assignee__isnull=True, dept__in=team.of(user))).values('task')
    return Q(pk__in=mine) | Q(created_by=user)


def step_of(task):
    """Bước đang tới lượt; việc đã đăng thì None."""
    return next((s for s in task.steps.all() if s.order == task.current), None)


def can_act(user, task, team, step=None):
    """Được bấm chuyển bước hiện tại không."""
    step = step or step_of(task)
    if task.status not in T.OPEN or step is None:
        return False
    if user.role == OWNER or step.assignee_id == user.pk:
        return True
    if step.assignee_id is None and team.has(step.dept, user.pk):
        return True
    return can(user, 'mkt.manage') and not step.strict


def _need_act(user, task, team, step):
    if not can_act(user, task, team, step):
        who = step.assignee.display_name if step.assignee else catalog_name('mkt_dept', step.dept)
        raise PermissionDenied(f'Bước "{step.name}" của {who}, bạn không làm thay được.')


def need_manage(user):
    if not can(user, 'mkt.manage'):
        raise PermissionDenied('Việc này cần quyền quản lý của Marketing.')


# ---- báo tin ----
def _tell(event, title, task, people, by, body=''):
    people = [u for u in people if u and u.pk != by.pk]
    data = {'task_id': task.pk}
    transaction.on_commit(lambda: notify_event(event, title, body=body or f'{task.code} {task.title}', data=data, people=people))


def _tell_turn(task, step, team, by):
    people = [step.assignee] if step.assignee_id else team.people.get(step.dept) or team.managers()
    _tell('mkt_step', f'Tới lượt: {step.name}' if not step.assignee_id else f'Tới lượt bạn: {step.name}', task, people, by)


# ---- quy trình ----
def _plan(type_code, medical, due):
    """Các bước của loại việc kèm hạn, tính lùi từ ngày đăng."""
    steps = [x for x in catalog_data('mkt_type', type_code).get('steps', []) if not x['cond'] or medical]
    if not steps:
        fail('Loại việc này chưa có quy trình. Đặt trong Cài đặt, Marketing, Quy trình.')
    out = []
    for x in reversed(steps):
        out.insert(0, {**x, 'due': due})
        due -= timedelta(days=x['days'])
    return out


def _defaults(plan, team, who=None):
    """Người nhận sẵn của từng bước. Bước đăng về đúng người viết bài đó nếu Cài đặt bật và người đó thuộc bộ phận đăng."""
    out = [team.default(x['dept']) for x in plan]
    if get_setting('mkt.post_by_writer') and plan[0]['kind'] == S.WORK:
        first = (who or {}).get(plan[0]['key'], out[0].pk if out[0] else None)
        for n, x in enumerate(plan):
            if x['kind'] == S.PUBLISH and first:
                out[n] = next((u for u in team.people.get(x['dept'], []) if u.pk == first), out[n])
    return out


def _writer_posts(task, team, step, before):
    """Đổi người viết (hoặc biết ai viết) thì bước đăng đổi theo. Đã giao tay cho người khác thì giữ nguyên."""
    if step.order or step.kind != S.WORK or not step.assignee_id or not get_setting('mkt.post_by_writer'):
        return
    for s in task.steps.all():
        if s.kind == S.PUBLISH and s.done_at is None and s.assignee_id in (None, before) and s.assignee_id != step.assignee_id and team.has(s.dept, step.assignee_id):
            s.assignee_id = step.assignee_id
            s.save(update_fields=['assignee'])


def preview(type_code, medical, due, team):
    out, plan = [], _plan(type_code, medical, due)
    for x, who in zip(plan, _defaults(plan, team)):
        out.append({'key': x['key'], 'name': x['name'], 'dept': x['dept'], 'kind': x['kind'], 'due': x['due'],
                    'assignee': who.pk if who else None, 'assignee_name': who.display_name if who else ''})
    return out


def build_steps(task, team, who=None):
    """who: {key bước: id người} chọn tay lúc tạo; không chọn thì theo mặc định của bộ phận."""
    who = who or {}
    rows, plan = [], _plan(task.type, task.medical or task.has_customer, task.due)
    auto = _defaults(plan, team, who)
    for n, x in enumerate(plan):
        if x['key'] in who:
            person = who[x['key']]
            if person is not None and not team.anywhere(person):
                fail(f'Người làm bước "{x["name"]}" không thuộc Marketing.')
        else:
            person = auto[n].pk if auto[n] else None
        rows.append(S(task=task, order=n, key=x['key'], name=x['name'], dept=x['dept'], kind=x['kind'], days=x['days'],
                      strict=x['strict'], shoot=x.get('shoot', False), due=x['due'], assignee_id=person))
    S.objects.bulk_create(rows)


def brief_count(task):
    live = {i.code for i in catalog_items('mkt_brief') if i.is_active}
    return sum(bool(str(v).strip()) for k, v in task.brief.items() if k in live), len(live)


def brief_missing(task):
    """Còn thiếu bao nhiêu mục đề bài. Danh mục có ít mục hơn mức yêu cầu thì chỉ đòi đủ số mục đang có."""
    have, total = brief_count(task)
    return max(0, min(get_setting('mkt.brief_min'), total) - have)


def lock(pk, user, team):
    task = T.objects.select_for_update().filter(visible_q(user, team), pk=pk).first()
    if task is None:
        fail('Việc này không còn hoặc bạn không được xem.')
    return task


def _here(task, step_id):
    """Người bấm đang nhìn thấy đúng bước hiện tại không (chống bấm hai lần, hai người cùng bấm)."""
    step = step_of(task)
    if task.status not in T.OPEN or step is None:
        fail('Việc này đã đóng.')
    if step_id != step.pk:
        fail(f'Việc đã sang bước "{step.name}". Tải lại để xem.')
    return step


def start(task, user, team, step):
    missing = brief_missing(task)
    if missing:
        have, total = brief_count(task)
        fail(f'Đề bài mới có {have} trên {total} mục, còn thiếu {missing}.')
    task.status, task.step_since = T.DOING, timezone.now()
    task.save(update_fields=['status', 'step_since'])
    log(user, 'mkt.start', task, summary='Bắt đầu làm')
    _tell_turn(task, step, team, user)


def advance(task, user, team, step_id, links=None, checks=None):
    """Xong bước hiện tại, sang bước kế. Bước Đăng phải kèm link từng kênh và xác nhận đủ mục kiểm tra."""
    step = _here(task, step_id)
    _need_act(user, task, team, step)
    if task.status == T.WAIT:
        return start(task, user, team, step)
    if step.assignee_id is None:
        step.assignee = user            # chưa giao ai thì người bấm (đã qua kiểm tra quyền) nhận luôn bước này
        _writer_posts(task, team, step, None)
    if step.kind == S.WORK and get_setting('mkt.fix_block'):
        left = task.fixes.filter(is_done=False).count()
        if left:
            fail(f'Còn {left} ghi chú sửa chưa xong.')
    following = [s for s in task.steps.all() if s.order > step.order]
    after = following[0] if following else None
    if step.kind == S.WORK and after and after.kind == S.REVIEW and get_setting('mkt.need_version') and not task.versions.exists():
        fail('Chưa nộp bản nào để duyệt.')
    if task.has_customer and not task.consent and get_setting('mkt.need_consent') and (
            step.kind == S.PUBLISH or after is None or after.kind == S.PUBLISH):
        fail('Bài có ảnh khách nhưng chưa có đồng ý dùng ảnh.')
    if step.kind == S.PUBLISH:
        _publish(task, links or {}, checks or [])
    now = timezone.now()
    step.done_at, step.done_by = now, user
    step.save(update_fields=['assignee', 'done_at', 'done_by'])
    task.current, task.step_since = step.order + 1, now
    if after is None:
        task.status, task.finished_at = T.DONE, now
    task.save()
    if after is None:
        from .assets import store_task
        from .quality import ad_from_task
        store_task(task, user)
        ad_from_task(task, user)
    log(user, 'mkt.step', task, summary=f'{"Duyệt" if step.kind == S.REVIEW else "Xong"}: {step.name}')
    if after:
        _tell_turn(task, after, team, user)
        return
    ask = MktRequest.objects.filter(task=task).select_related('created_by').first()
    if ask and ask.created_by_id != user.pk:
        transaction.on_commit(lambda: notify_event('mkt_answer', 'Marketing đã làm xong yêu cầu của bạn', body=f'{ask.code} {ask.title}',
                                                   data={'request_id': ask.pk}, people=[ask.created_by]))


def _publish(task, links, checks):
    if not isinstance(links, dict) or not isinstance(checks, list):
        fail('Dữ liệu không hợp lệ.')
    clean, ok = {}, URLValidator(schemes=['http', 'https'])
    for ch in task.channels:
        url = str(links.get(ch) or '').strip()
        name = catalog_name('mkt_channel', ch)
        if not url:
            fail(f'Chưa có link bài trên {name}.')
        try:
            ok(url)
        except DjangoError:
            fail(f'Link trên {name} chưa đúng, phải bắt đầu bằng http.')
        clean[ch] = url[:500]
    need = [i for i in catalog_items('mkt_check') if i.is_active]
    if any(i.code not in checks for i in need):
        fail('Chưa xác nhận đủ các mục kiểm tra trước khi đăng.')
    from .assets import expired
    old = expired(task.assets.filter(is_active=True))
    if old and get_setting('mkt.need_consent'):
        fail(f'Tư liệu đã hết hạn khách đồng ý dùng: {", ".join(a.name for a in old)}. Gia hạn trong Kho tư liệu hoặc bỏ khỏi bài.')
    task.links, task.checks = clean, [i.name for i in need]      # giữ câu chữ lúc xác nhận


def send_back(task, user, team, step_id, to_id, error, text, at=''):
    step = _here(task, step_id)
    _need_act(user, task, team, step)
    steps = list(task.steps.all())
    to = next((s for s in steps if s.pk == to_id), None)
    if task.status != T.DOING or to is None or to.order >= step.order or to.kind != S.WORK:
        fail('Chọn một bước Làm đứng trước để trả về.')
    if not text.strip():
        fail('Ghi cần sửa gì.')
    if not any(i.code == error and i.is_active for i in catalog_items('mkt_error')):
        fail('Chọn loại lỗi.')
    now, today = timezone.now(), timezone.localdate()
    for s in steps:
        if s.order >= to.order:
            s.done_at = s.done_by = None
            if s is to:
                s.due = max(s.due, today + timedelta(days=s.days))     # cho lại đủ ngày để sửa, ngày đăng giữ nguyên
            s.save(update_fields=['done_at', 'done_by', 'due'])
    task.current, task.step_since, task.back_count = to.order, now, task.back_count + 1
    task.save(update_fields=['current', 'step_since', 'back_count'])
    FixNote.objects.create(task=task, error=error, at=at.strip()[:80], text=text.strip()[:500], from_step=step.name, created_by=user)
    log(user, 'mkt.back', task, summary=f'Trả từ "{step.name}" về "{to.name}"', reason=f'{catalog_name("mkt_error", error)}: {text.strip()}')
    people = [to.assignee] if to.assignee_id else team.people.get(to.dept) or team.managers()
    _tell('mkt_back', f'Bài bị trả lại: {to.name}', task, people, user, body=f'{task.code} {task.title}. {text.strip()[:200]}')


def assign(task, user, team, step_id, person_id):
    need_manage(user)
    step = next((s for s in task.steps.all() if s.pk == step_id), None)
    if task.status not in T.OPEN or step is None or step.order < task.current:
        fail('Bước này đã xong, không đổi người được.')
    if person_id is not None and not team.anywhere(person_id):
        fail('Người này không thuộc bộ phận nào của Marketing.')
    if step.assignee_id == person_id:
        return
    old, step.assignee_id = step.assignee, person_id
    step.save(update_fields=['assignee'])
    step.refresh_from_db()
    _writer_posts(task, team, step, old.pk if old else None)
    name = step.assignee.display_name if step.assignee else 'chưa ai'
    log(user, 'mkt.assign', task, summary=f'Giao "{step.name}" cho {name}', changes={step.name: [old.display_name if old else None, name]})
    if task.status == T.DOING and step.order == task.current and step.assignee_id:
        _tell_turn(task, step, team, user)


def move_due(task, user, day):
    """Đổi ngày đăng: các bước chưa xong dời theo đúng số ngày."""
    need_manage(user)
    if task.status not in T.OPEN:
        fail('Việc này đã đóng.')
    shift = day - task.due
    if not shift:
        return
    for s in task.steps.all():
        if s.order >= task.current:
            s.due += shift
            s.save(update_fields=['due'])
    log(user, 'mkt.due', task, summary='Đổi ngày đăng', changes={'due': [task.due.isoformat(), day.isoformat()]})
    task.due = day
    task.save(update_fields=['due'])


def cancel(task, user, reason):
    need_manage(user)
    if task.status not in T.OPEN:
        fail('Việc này đã đóng.')
    if not reason.strip():
        fail('Ghi lý do huỷ.')
    task.status, task.cancel_reason, task.finished_at = T.CANCELLED, reason.strip()[:300], timezone.now()
    task.save(update_fields=['status', 'cancel_reason', 'finished_at'])
    log(user, 'mkt.cancel', task, summary='Huỷ việc', reason=reason.strip())


def reopen(task, user, team, reason):
    """Việc đã huỷ: chạy tiếp từ chỗ dừng. Bài đã đăng: quay lại bước cuối."""
    need_manage(user)
    if task.status in T.OPEN:
        fail('Việc này đang chạy.')
    if not reason.strip():
        fail('Ghi lý do mở lại.')
    was_done = task.status == T.DONE
    if was_done:
        last = list(task.steps.all())[-1]
        last.done_at = last.done_by = None
        last.save(update_fields=['done_at', 'done_by'])
        task.current = last.order
    started = was_done or task.current > 0 or not brief_missing(task)
    task.status, task.finished_at, task.cancel_reason, task.step_since = T.DOING if started else T.WAIT, None, '', timezone.now()
    task.save()
    log(user, 'mkt.reopen', task, summary='Mở lại bài đã đăng' if was_done else 'Khôi phục việc đã huỷ', reason=reason.strip())
    if started:
        _tell_turn(task, next(s for s in task.steps.all() if s.order == task.current), team, user)
