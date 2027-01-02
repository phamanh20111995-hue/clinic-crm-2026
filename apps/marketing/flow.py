"""Luật chạy của một việc. View chỉ gọi các hàm ở đây, không tự đổi trạng thái.

cho (chờ đề bài) -> lam (đi từng bước) -> xong (đã đăng) · huy (đã huỷ). Đường lùi: trả lại bước trước,
mở lại bài đã đăng, khôi phục việc đã huỷ. Mọi hàm chạy trong transaction, việc đã khoá dòng."""
from collections import defaultdict
from datetime import datetime, timedelta

from django.core.exceptions import ValidationError as DjangoError
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.audit.services import log
from apps.cauhinh.services import catalog_data, catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.quyen.registry import OWNER
from apps.quyen.services import can, scope, users_with_q

from .clock import Clock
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
        self.people, self.clock = {}, Clock()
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


# ---- giờ, hạn ----
def publish_at(day, at, clock):
    """Giờ đăng; chưa ghi giờ thì hết giờ làm hôm đó."""
    return datetime.combine(day, at, clock.tz) if at else clock.close(day)


def late_of(step, clock, now=None):
    """Trễ bao nhiêu phút làm việc, 0 là chưa trễ. Quá hạn mà chưa tới giờ làm thì tính là 1."""
    now = now or timezone.now()
    return max(1, clock.between(step.end, now, step.assignee_id)) if step and step.end and step.end < now else 0


def lay(rows, end, clock):
    """Xếp hạn lùi từ giờ đăng, tránh ngày nghỉ của người làm từng bước. rows: [{minutes, assignee}], thêm start, end cho từng bước.
    Giờ đăng do người đặt nên giữ nguyên dù hôm đó người đăng nghỉ."""
    for n, x in enumerate(reversed(rows)):
        who = x.get('assignee')
        x['end'] = clock.settle(end, who) if n and who else end
        end = x['start'] = clock.back(x['end'], x['minutes'], who)
    return rows


def pin(rows, key, at, end, clock):
    """Đặt hạn cho một bước: bước ngay sau nhận phần giờ còn lại, các bước trước dời theo."""
    lay(rows, end, clock)
    n = next((i for i, x in enumerate(rows) if x['key'] == key), None)
    if n is None or n == len(rows) - 1:
        fail('Hạn của bước cuối theo ngày, giờ đăng.')
    if at > rows[n + 1]['end']:
        fail(f'Phải trước {rows[n + 1]["end"]:%H:%M %d/%m}, hạn của bước "{rows[n + 1]["name"]}".')
    rows[n + 1]['minutes'] = clock.between(at, rows[n + 1]['end'], rows[n + 1].get('assignee'))
    return lay(rows, end, clock)


def _minutes(raw, name):
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 30000:
        fail(f'Thời gian làm của bước "{name}" không hợp lệ.')
    return raw


def _windows(skip=None):
    """Ai đang bận việc nào, từ giờ nào tới giờ nào."""
    clock, out = Clock(), defaultdict(list)
    qs = S.objects.filter(task__status__in=T.OPEN, order__gte=F('task__current'), assignee__isnull=False, end__gte=timezone.now()).select_related('task')
    for s in qs.exclude(task=skip) if skip else qs:
        out[s.assignee_id].append((clock.back(s.end, s.minutes, s.assignee_id), s.end, s))
    return out


def clashes(rows, team, user, skip=None):
    """Bước nào giao cho người đang kín việc, và ai cùng bộ phận còn rảnh. Chỉ báo, không chặn."""
    if not get_setting('mkt.clash'):
        return {}
    busy, clock, names, out = _windows(skip), team.clock, scope(user, 'mkt.read') in ('all', 'team'), {}

    def hits(person, x):
        return [(clock.between(max(a, x['start']), min(b, x['end']), person), b, s) for a, b, s in busy.get(person, []) if a < x['end'] and b > x['start']]
    for x in rows:
        found = [h for h in hits(x['assignee'], x) if h[0]] if x['assignee'] and x['minutes'] else []
        if found:
            free = next((u for u in team.people.get(x['dept'], []) if u.pk != x['assignee'] and not any(h[0] for h in hits(u.pk, x))), None)
            out[x['key']] = {'items': [{'title': s.task.title if names else 'việc khác', 'end': b} for _, b, s in found[:3]], 'more': max(0, len(found) - 3),
                             'minutes': min(x['minutes'], sum(h[0] for h in found)), 'free': {'id': free.pk, 'name': free.display_name} if free else None}
    return out


# ---- quy trình ----
def _plan(type_code, medical, clock, minutes=None):
    """Các bước của loại việc kèm thời gian làm. minutes: {key bước: số phút} sửa riêng cho việc này."""
    steps = [x for x in catalog_data('mkt_type', type_code).get('steps', []) if not x['cond'] or medical]
    if not steps:
        fail('Loại việc này chưa có quy trình. Đặt trong Cài đặt, Marketing, Quy trình.')
    minutes, out = minutes or {}, []
    for x in steps:
        base = clock.minutes(x)
        out.append({**x, 'base': base, 'minutes': _minutes(minutes[x['key']], x['name']) if x['key'] in minutes else base})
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


def preview(user, team, data, task=None):
    """Xem trước các bước, hạn, người làm, trùng việc. Chưa có việc thì theo loại việc; có rồi thì các bước chưa xong.
    data: {type, medical, due, time, who: {key: id}, minutes: {key: phút}, pin: {key, end}}"""
    clock, who, end = team.clock, data['who'], publish_at(data['due'], data['time'], team.clock)
    if task:
        rows = [{'key': s.key, 'name': s.name, 'dept': s.dept, 'kind': s.kind, 'src': s.src, 'base': s.minutes, 'assignee': s.assignee_id,
                 'minutes': _minutes(data['minutes'][s.key], s.name) if s.key in data['minutes'] else s.minutes} for s in task.steps.all() if s.order >= task.current]
    else:
        rows = _plan(data['type'], data['medical'], clock, data['minutes'])
        for x, u in zip(rows, _defaults(rows, team, who)):
            x['assignee'] = u.pk if u else None
    for x in rows:
        x['assignee'] = who.get(x['key'], x['assignee'])
    lay(rows, end, clock) if not data['pin'] else pin(rows, *data['pin'], end, clock)
    names, clash = {u.pk: u.display_name for p in team.people.values() for u in p}, clashes(rows, team, user, task)
    keys = ('key', 'name', 'dept', 'kind', 'src', 'base', 'minutes', 'start', 'end', 'assignee')
    return {'steps': [{**{k: x[k] for k in keys}, 'assignee_name': names.get(x['assignee'], ''), 'clash': clash.get(x['key'])} for x in rows],
            'start': clock.opening(rows[0]['start'], rows[0]['assignee']), 'end': end, 'late': rows[0]['start'] < timezone.now() if not task else any(x['end'] < timezone.now() for x in rows)}


def build_steps(task, team, who=None, minutes=None):
    """who: {key bước: id người} chọn tay lúc tạo; không chọn thì theo mặc định của bộ phận. minutes: {key bước: phút} đổi riêng cho việc này."""
    who, clock = who or {}, team.clock
    plan, rows = _plan(task.type, task.medical or task.has_customer, clock, minutes), []
    auto = _defaults(plan, team, who)
    for n, x in enumerate(plan):
        x['assignee'] = who[x['key']] if x['key'] in who else auto[n].pk if auto[n] else None
    lay(plan, publish_at(task.due, task.time, clock), clock)
    for x in plan:
        if x['key'] in who:
            if x['assignee'] is not None and not team.anywhere(x['assignee']):
                fail(f'Người làm bước "{x["name"]}" không thuộc Marketing.')
        rows.append(S(task=task, order=len(rows), key=x['key'], name=x['name'], dept=x['dept'], kind=x['kind'], minutes=x['minutes'], src=x['src'],
                      strict=x['strict'], shoot=x.get('shoot', False), due=timezone.localtime(x['end']).date(), end=x['end'], assignee_id=x['assignee']))
    S.objects.bulk_create(rows)


def _set_end(step, end, minutes=None):
    """Hạn mới của một bước. Trả True nếu có đổi. Đổi hạn thì được nhắc lại từ đầu."""
    minutes = step.minutes if minutes is None else minutes
    if (step.end, step.minutes) == (end, minutes):
        return False
    moved = step.end != end
    step.end, step.minutes, step.due = end, minutes, timezone.localtime(end).date()
    if moved:
        step.warned = 0
    step.save(update_fields=['end', 'minutes', 'due', 'warned'])
    return moved


def _relay(task, team, minutes=None):
    """Xếp lại hạn các bước chưa xong theo ngày, giờ đăng hiện tại. Trả các bước có hạn thay đổi."""
    clock, steps, minutes = team.clock, [s for s in task.steps.all() if s.order >= task.current], minutes or {}
    rows = lay([{'step': s, 'assignee': s.assignee_id, 'minutes': minutes.get(s.pk, s.minutes)} for s in steps], publish_at(task.due, task.time, clock), clock)
    return [x['step'] for x in rows if _set_end(x['step'], x['end'], x['minutes'])]


def _tell_due(task, steps, by):
    """Mỗi người một tin, ghi hạn mới của bước gần nhất."""
    first = {}
    for s in steps:
        if s.assignee_id:
            first.setdefault(s.assignee_id, s)
    for s in first.values():
        _tell('mkt_due', f'Đổi hạn: {s.name}', task, [s.assignee], by, body=f'{task.code} {task.title}. Xong trước {timezone.localtime(s.end):%H:%M %d/%m}')


def _hit(clock, step):
    """Hạn của bước đang rơi vào lúc người làm nghỉ."""
    return bool(step.assignee_id) and clock.settle(step.end, step.assignee_id) != step.end


def off_steps(clock, people, first, last):
    """Các bước chưa xong mà hạn rơi vào ngày nghỉ của người làm: [(bước, hạn mới hoặc None nếu xếp lại thì không còn kịp)].
    Hạn mới tính cho cả việc, đúng như khi lưu. Bước cuối theo giờ đăng nên không tính."""
    qs = S.objects.filter(task__status__in=T.OPEN, order__gte=F('task__current'), assignee__in=people, end__date__range=(first, last), end__gt=timezone.now()).select_related('task', 'assignee')
    out, now = [], timezone.now()
    plans = {}
    for s in qs.order_by('task', 'order'):
        t = s.task
        if t.pk not in plans:
            steps = [x for x in t.steps.all() if x.order >= t.current]
            plans[t.pk] = (steps[-1].order, dict(zip((x.pk for x in steps), lay([{'assignee': x.assignee_id, 'minutes': x.minutes} for x in steps], publish_at(t.due, t.time, clock), clock))))
        final, rows = plans[t.pk]
        if s.order < final and _hit(clock, s):
            out.append((s, None if any(x['end'] < now for x in rows.values()) else rows[s.pk]['end']))
    return out


def avoid_off(people, first, last, user):
    """Có người nghỉ thêm: việc nào có hạn trúng ngày nghỉ thì xếp lại cả việc. Xếp lại mà không còn kịp thì giữ nguyên. Trả số việc đã xếp."""
    team, n = Team(), 0
    ids = {s.task_id for s, end in off_steps(team.clock, people, first, last) if end}
    for t in T.objects.select_for_update().filter(pk__in=ids):
        moved = _relay(t, team)
        if moved:
            n += 1
            log(user, 'mkt.due', t, summary='Xếp lại hạn để tránh ngày nghỉ')
            _tell_due(t, moved, user)
    return n


def brief_count(task):
    live = {i.code for i in catalog_items('mkt_brief') if i.is_active}
    return sum(bool(str(v).strip()) for k, v in task.brief.items() if k in live), len(live)


def brief_missing(task):
    """Còn thiếu mấy mục mới bắt đầu được: ô Yêu cầu, và các mục đề bài nếu loại việc có dùng."""
    out = 0 if task.need.strip() else 1
    if catalog_data('mkt_type', task.type).get('brief'):
        have, total = brief_count(task)
        out += max(0, min(get_setting('mkt.brief_min'), total) - have)
    return out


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
    if not task.need.strip():
        fail('Chưa có yêu cầu. Ghi muốn làm gì rồi mới bắt đầu.')
    missing = brief_missing(task)
    if missing:
        fail(f'Đề bài còn thiếu {missing} mục.')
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
    if after and after.src and not task.sources.exists():
        fail(f'Thêm tư liệu gốc trước khi chuyển sang "{after.name}".')
    if task.has_customer and not task.consent and get_setting('mkt.need_consent') and (
            step.kind == S.PUBLISH or after is None or after.kind == S.PUBLISH):
        fail('Bài có ảnh khách nhưng chưa có đồng ý dùng ảnh.')
    if step.kind == S.PUBLISH:
        _publish(task, links or {}, checks or [])
    now = timezone.now()
    step.done_at, step.done_by = now, user
    step.worked = (step.worked or 0) + team.clock.between(task.step_since, now, step.assignee_id)
    step.save(update_fields=['assignee', 'done_at', 'done_by', 'worked'])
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
    now = timezone.now()
    step.worked = (step.worked or 0) + team.clock.between(task.step_since, now, step.assignee_id)
    step.save(update_fields=['worked'])
    for s in steps:
        if s.order >= to.order:
            s.done_at = s.done_by = None
            if s is to:
                _set_end(s, max(s.end, team.clock.ahead(now, s.minutes, s.assignee_id)))     # cho lại đủ giờ để sửa, giờ đăng giữ nguyên
            s.save(update_fields=['done_at', 'done_by'])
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


def move_due(task, user, team, day, at=False):
    """Đổi ngày đăng, giờ đăng: các bước chưa xong xếp lại. at=False là giữ giờ cũ."""
    need_manage(user)
    if task.status not in T.OPEN:
        fail('Việc này đã đóng.')
    old = (task.due, task.time)
    task.due, task.time = day, task.time if at is False else at
    if (task.due, task.time) == old:
        return
    task.save(update_fields=['due', 'time'])
    show = lambda d, t: f'{d:%d/%m/%Y}' + (f' {t:%H:%M}' if t else '')
    log(user, 'mkt.due', task, summary='Đổi ngày đăng', changes={'due': [show(*old), show(task.due, task.time)]})
    _tell_due(task, _relay(task, team), user)


def _hm(m, clock):
    return f'{m / clock.day:.4g} ngày'.replace('.', ',') if m >= clock.day else f'{m / 60:.3g} giờ'.replace('.', ',')


def replan(task, user, team, day, at, rows):
    """Lưu cả bảng Giao người, đổi hạn một lần. rows: [{key, minutes, person}] của các bước chưa xong."""
    need_manage(user)
    if task.status not in T.OPEN:
        fail('Việc này đã đóng.')
    if day < timezone.localdate() and day != task.due:
        fail('Ngày đăng đã qua.')
    steps, minutes, changes = {s.key: s for s in task.steps.all() if s.order >= task.current}, {}, {}
    if {x['key'] for x in rows} != set(steps):
        fail('Việc vừa sang bước khác. Tải lại để xem.')
    for x in rows:
        s = steps[x['key']]
        minutes[s.pk] = _minutes(x['minutes'], s.name)
        if minutes[s.pk] != s.minutes:
            changes[f'{s.name}, thời gian làm'] = [_hm(s.minutes, team.clock), _hm(minutes[s.pk], team.clock)]
    for x in rows:                                           # đổi người trước để báo hạn mới cho đúng người
        if x['person'] != steps[x['key']].assignee_id:
            assign(task, user, team, steps[x['key']].pk, x['person'])
    old, new = (task.due, task.time), (day, at)
    if old != new:
        show = lambda d, t: f'{d:%d/%m/%Y}' + (f' {t:%H:%M}' if t else '')
        changes['due'] = [show(*old), show(*new)]
        task.due, task.time = new
        task.save(update_fields=['due', 'time'])
    task = T.objects.get(pk=task.pk)
    moved = _relay(task, team, minutes)
    if changes:
        log(user, 'mkt.due', task, summary='Đổi hạn', changes=changes)
    _tell_due(task, moved, user)



# ---- cứu việc trễ ----
def tight(task, team):
    """Bước đang làm đã trễ, hoặc phần giờ còn lại không đủ cho các bước sau."""
    steps = [s for s in task.steps.all() if s.order >= task.current]
    if task.status != T.DOING or len(steps) < 2:
        return False
    return steps[0].end < timezone.now() or any(a.end > b.end for a, b in zip(steps, steps[1:]))


def rescue(task, team, need):
    """Bước đang làm cần thêm `need` phút nữa. Hai cách: giữ giờ đăng và rút giờ các bước sau, hoặc lùi ngày đăng. Chỉ tính, không lưu."""
    clock, steps = team.clock, [s for s in task.steps.all() if s.order >= task.current]
    done, rest = clock.ahead(timezone.now(), need, steps[0].assignee_id), steps[1:]
    want, have = sum(s.minutes for s in rest), clock.between(done, publish_at(task.due, task.time, clock))
    rate = min(1, have / want) if want else 1
    cut = {s.pk: s.minutes if rate == 1 else min(s.minutes, max(30, int(s.minutes * rate // 30 * 30))) for s in rest}
    day = max(task.due, timezone.localdate())
    for _ in range(366):
        rows = lay([{'minutes': s.minutes, 'assignee': s.assignee_id} for s in steps], publish_at(day, task.time, clock), clock)
        if rows[0]['end'] >= done and day.weekday() not in clock.off:
            break
        day += timedelta(days=1)
    return {'done': done, 'want': want, 'have': have, 'rate': rate, 'cut': cut, 'ok': have > 0 and sum(cut.values()) <= have, 'day': day}


def rescue_view(task, team, need):
    x = rescue(task, team, need)
    steps = [s for s in task.steps.all() if s.pk in x['cut']]
    return {'done': x['done'], 'want': x['want'], 'have': x['have'], 'rate': round(x['rate'], 2), 'ok': x['ok'], 'due': x['day'], 'moved': x['day'] != task.due,
            'steps': [{'name': s.name, 'from': s.minutes, 'to': x['cut'][s.pk]} for s in steps]}


def apply_rescue(task, user, team, need, how):
    need_manage(user)
    if not tight(task, team):
        fail('Việc này không còn trễ. Tải lại để xem.')
    x = rescue(task, team, need)
    if how == 'keep':
        if not x['ok']:
            fail('Không còn đủ giờ cho các bước sau. Lùi ngày đăng.')
        moved = _relay(task, team, x['cut'])
        log(user, 'mkt.due', task, summary='Giữ giờ đăng, rút giờ các bước sau')
    elif how == 'move':
        old, task.due = task.due, x['day']
        task.save(update_fields=['due'])
        moved = _relay(task, team)
        log(user, 'mkt.due', task, summary='Lùi ngày đăng vì có bước trễ', changes={'due': [f'{old:%d/%m/%Y}', f'{task.due:%d/%m/%Y}']})
    else:
        fail('Chọn một cách.')
    _tell_due(task, moved, user)


def remind():
    """Báo bước sắp tới hạn và bước đã trễ, mỗi hạn báo một lần. Chạy khi có người mở Marketing và theo lệnh lay_so."""
    now, clock, soon, bosses = timezone.now(), Clock(), get_setting('mkt.remind') * 60, None
    qs = S.objects.filter(task__status=T.DOING, order=F('task__current'), end__lte=now + timedelta(days=10)).exclude(warned=2).select_related('task', 'assignee')
    n = 0
    for s in qs[:300]:
        level = 2 if s.end < now else 1 if soon and not s.warned and clock.between(now, s.end, s.assignee_id) <= soon else 0
        if not level or not S.objects.filter(pk=s.pk, warned=s.warned).update(warned=level):      # hai người mở cùng lúc thì chỉ một bên báo
            continue
        n += 1
        what, data = f'{s.task.code} {s.task.title}', {'task_id': s.task_id}
        if level == 1:
            notify_event('mkt_soon', f'Sắp tới hạn: {s.name}', body=f'{what}. Xong trước {timezone.localtime(s.end):%H:%M %d/%m}', data=data, people=[s.assignee])
        else:
            if bosses is None:                              # có người quản lý riêng thì không làm phiền Chủ doanh nghiệp
                everyone = Team.managers(None)
                bosses = [u for u in everyone if u.role != OWNER] or everyone
            notify_event('mkt_late', f'Trễ hạn: {s.name}', body=f'{what}. {s.assignee.display_name if s.assignee else "Chưa giao ai"}, hạn {timezone.localtime(s.end):%H:%M %d/%m}',
                         data=data, people=[s.assignee, *bosses])
    return n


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
        if not task.steps.exists():
            fail('Bài này ghi thêm từ file số bài đăng, không có bước nào để làm lại.')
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
