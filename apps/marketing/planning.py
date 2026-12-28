"""Kế hoạch tháng: kế hoạch nào đang chạy, so sánh hai bản, gửi duyệt, duyệt."""
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from apps.audit.services import log
from apps.cauhinh.services import catalog_items, catalog_name, get_setting
from apps.chat.notifications import notify_event
from apps.duyet import services as duyet

from .flow import fail
from .models import Plan, PlanItem, PlanLine

FLOW = 'mkt_plan'
GOALS = {'arrive': ('Có số thì đến', '%'), 'close': ('Đến thì mua', '%'), 'aov': ('Trung bình mỗi đơn', 'đ')}

EXTRA = {'msg': ('Nhắn tin thì để lại số', '%'), 'book': ('Có số thì đặt lịch', '%')}          # không bắt buộc, dùng cho phễu


def first_of(d):
    return d.replace(day=1)


def next_month(d):
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def money(n):
    return f'{int(n):,}'.replace(',', '.') + 'đ'


def deadline(month, day):
    """Hạn ngày `day` của tháng trước."""
    last = month - timedelta(days=1)
    return last.replace(day=min(day, last.day))


def full(qs):
    return qs.select_related('user').prefetch_related('items__program', 'items__lines__runner')


def live_plan(month):
    """(kế hoạch đang áp dụng cho tháng, có phải mượn tháng trước không).
    Tháng chưa duyệt kịp: chương trình lâu dài chạy tiếp ngân sách của kế hoạch duyệt gần nhất, không có quà."""
    p = full(Plan.objects.filter(month=month, status=Plan.APPROVED)).first()
    if p:
        return p, False
    return full(Plan.objects.filter(month__lt=month, status=Plan.APPROVED)).order_by('-month').first(), True


def running(month):
    """[(PlanItem, PlanLine, ưu đãi)] các dòng đang chạy của tháng. Tháng tương lai chưa duyệt thì chưa có gì chạy."""
    plan, borrowed = live_plan(month)
    if plan is None or (borrowed and (month > first_of(timezone.localdate()) or not get_setting('mkt.plan_carry'))):
        return []
    return [(i, ln, '' if borrowed else i.offer) for i in plan.items.all() if i.on and (not borrowed or (i.program.long_term and i.program.is_active))
            for ln in i.lines.all()]


def totals(plan):
    lines = [ln for i in plan.items.all() if i.on for ln in i.lines.all()]
    ads, leads = sum(x.budget for x in lines), sum(x.leads for x in lines)
    other = sum(x['amount'] for x in plan.other)
    arrive = round(leads * plan.goal.get('arrive', 0) / 100)
    close = round(arrive * plan.goal.get('close', 0) / 100)
    revenue = close * plan.goal.get('aov', 0)
    return {'ads': ads, 'other': other, 'all': ads + other, 'leads': leads, 'arrive': arrive, 'close': close, 'revenue': revenue,
            'cpl': round(ads / leads) if leads else None, 'cpa': round(ads / arrive) if arrive else None, 'roas': round(revenue / ads, 2) if ads else None}


def create_draft(month, user):
    """Bản mới cho tháng: đã có bản duyệt thì chép bản đó để đề xuất thay đổi, chưa có thì chép kế hoạch duyệt gần nhất."""
    if month < first_of(timezone.localdate()):
        fail('Tháng này đã qua, không lập kế hoạch được nữa.')
    if Plan.objects.select_for_update().filter(month=month, status__in=Plan.OPEN).exists():
        fail('Tháng này đang có một bản chưa duyệt xong.')
    src, borrowed = live_plan(month)
    last = Plan.objects.filter(month=month).order_by('-version').values_list('version', flat=True).first() or 0
    p = Plan.objects.create(month=month, version=last + 1, focus='' if borrowed or not src else src.focus,
                            goal=dict(src.goal) if src else {'arrive': 0, 'close': 0, 'aov': 0},
                            other=list(src.other) if src else [{'name': i.name, 'amount': 0} for i in catalog_items('mkt_other_cost') if i.is_active],
                            content=dict(src.content) if src else {})
    on = {i.code for i in catalog_items('mkt_platform') if i.is_active}
    for i in src.items.all() if src else ():
        if borrowed and not (i.on and i.program.long_term and i.program.is_active):
            continue
        item = PlanItem.objects.create(plan=p, program=i.program, order=i.order, on=i.on, offer=i.offer, condition=i.condition)
        PlanLine.objects.bulk_create([PlanLine(item=item, platform=x.platform, runner=x.runner, budget=x.budget, leads=x.leads, start=None if borrowed else x.start)
                                      for x in i.lines.all() if x.platform in on or not borrowed])
    log(user, 'mkt.plan.create', p, summary=f'Lập kế hoạch {month:%m/%Y}' if last == 0 else f'Đề xuất thay đổi kế hoạch {month:%m/%Y}, bản {p.version}')
    return p


def gaps(plan):
    """[(mục trên màn Kế hoạch, còn thiếu gì)], có thì chưa gửi duyệt được."""
    out, items = [], [i for i in plan.items.all() if i.on]
    live = {i.code for i in catalog_items('mkt_platform') if i.is_active}
    if not plan.focus.strip():
        out.append(('focus', 'Chưa ghi trọng tâm tháng.'))
    if not items:
        out.append(('items', 'Chưa có chương trình nào chạy.'))
    for i in items:
        lines, name = list(i.lines.all()), i.program.name
        if not lines:
            out.append(('items', f'{name}: chưa chọn nền tảng.'))
        if not i.program.is_active:
            out.append(('items', f'{name}: chương trình đã ngưng.'))
        if (i.program.start and i.program.start >= next_month(plan.month)) or (i.program.end and i.program.end < plan.month):
            out.append(('items', f'{name}: thời gian chạy của chương trình không nằm trong tháng này.'))
        for x in lines:
            where = f'{name}, {catalog_name("mkt_platform", x.platform)}'
            if x.platform not in live:
                out.append(('items', f'{where}: nền tảng đã ngưng dùng.'))
            if not x.budget or not x.leads:
                out.append(('items', f'{where}: thiếu ngân sách hoặc số SĐT.'))
    if not all(plan.goal.get(k) for k in GOALS):
        out.append(('goal', 'Chưa điền đủ tỷ lệ và giá trị trung bình mỗi đơn.'))
    if plan.goal.get('book') and plan.goal['book'] < plan.goal.get('arrive', 0):
        out.append(('goal', 'Tỷ lệ có số thì đặt lịch phải từ tỷ lệ có số thì đến trở lên.'))
    return out


def missing(plan):
    return [text for _, text in gaps(plan)]


def changes(new, old):
    """Khác gì giữa hai bản, từng dòng chữ để người duyệt đọc trước."""
    if old is None:
        return []
    out, was = [], {i.program_id: i for i in old.items.all() if i.on}
    for i in new.items.all():
        o, name = was.pop(i.program_id, None), i.program.name
        if not i.on:
            if o:
                out.append(f'Dừng chương trình {name}')
            continue
        if o is None:
            out.append(f'Thêm chương trình {name}, ngân sách {money(sum(x.budget for x in i.lines.all()))}')
            continue
        if i.offer != o.offer:
            out.append(f'{name}: ưu đãi từ "{o.offer or "không có"}" sang "{i.offer or "không có"}"')
        if i.condition != o.condition:
            out.append(f'{name}: điều kiện "{i.condition or "không có"}"')
        lines = {x.platform: x for x in o.lines.all()}
        for x in i.lines.all():
            y, where = lines.pop(x.platform, None), f'{name}, {catalog_name("mkt_platform", x.platform)}'
            who = x.runner.display_name if x.runner else 'chưa giao'
            if y is None:
                out.append(f'{name}: thêm {catalog_name("mkt_platform", x.platform)}, ngân sách {money(x.budget)}, {who} chạy')
                continue
            if x.budget != y.budget:
                out.append(f'{where}: ngân sách {money(y.budget)} sang {money(x.budget)}')
            if x.leads != y.leads:
                out.append(f'{where}: mục tiêu {y.leads} sang {x.leads} SĐT')
            if x.runner_id != y.runner_id:
                out.append(f'{where}: người chạy {y.runner.display_name if y.runner else "chưa giao"} sang {who}')
        out += [f'{name}: bỏ {catalog_name("mkt_platform", c)}' for c in lines]
    out += [f'Dừng chương trình {o.program.name}' for o in was.values()]
    a, b = {x['name']: x['amount'] for x in old.other}, {x['name']: x['amount'] for x in new.other}
    out += [f'{k}: {money(a.get(k, 0))} sang {money(b.get(k, 0))}' for k in [*b, *(k for k in a if k not in b)] if a.get(k, 0) != b.get(k, 0)]
    for k in dict.fromkeys([*new.content, *old.content]):
        if new.content.get(k, 0) != old.content.get(k, 0):
            out.append(f'{catalog_name("mkt_type", k)}: {old.content.get(k, 0)} sang {new.content.get(k, 0)} bài')
    for k, (label, unit) in {**GOALS, **EXTRA}.items():
        x, y = old.goal.get(k, 0), new.goal.get(k, 0)
        if x != y:
            out.append(f'{label}: {money(x) if unit == "đ" else f"{x}%"} sang {money(y) if unit == "đ" else f"{y}%"}')
    return out


# ---- duyệt ----
def _label(p):
    return f'kế hoạch marketing tháng {p.month:%m/%Y}'


def _tell_next(p):
    step = duyet.current_step(p, FLOW)
    if step:
        duyet.notify(FLOW, step['role'], p.user, None, 'mkt_plan', f'Chờ bạn duyệt {_label(p)}', data={'month': f'{p.month:%Y-%m}'})


def submit(p, user):
    if p.status not in (Plan.DRAFT, Plan.RETURNED):
        fail('Kế hoạch này đã gửi rồi.')
    lack = missing(p)
    if lack:
        fail(lack[0])
    p.user, p.status, p.submitted_at, p.notes, p.back_note = user, Plan.PENDING, timezone.now(), {}, ''
    p.steps = [{**s, 'status': 'cho'} for s in duyet.build_chain(FLOW, user.role)]
    p.save()
    log(user, 'mkt.plan.submit', p, summary=f'Gửi duyệt {_label(p)}')
    if p.steps:
        _tell_next(p)
    else:
        _go_live(p, user)


def approve(p, user):
    if p.status != Plan.PENDING or not duyet.can_approve(user, p, FLOW):
        fail('Kế hoạch này không chờ bạn duyệt.')
    if p.notes:
        fail('Đang có góp ý chưa xử lý. Trả lại để sửa hoặc xoá góp ý.')
    done = duyet.sign(p, FLOW, user, True)
    p.save(update_fields=['steps', 'updated_at'])
    log(user, 'mkt.plan.approve', p, summary=f'Duyệt {_label(p)}')
    if done:
        _go_live(p, user)
    else:
        _tell_next(p)


def _go_live(p, user):
    today = timezone.localdate()
    old = full(Plan.objects.filter(month=p.month, status=Plan.APPROVED)).first()
    was = {(i.program_id, x.platform): x.start for i in old.items.all() if i.on for x in i.lines.all()} if old else {}
    if old:
        Plan.objects.filter(pk=old.pk).update(status=Plan.OLD)
    for i in p.items.all():
        for x in i.lines.all():
            x.start = was.get((i.program_id, x.platform)) or max(p.month, today)
            x.save(update_fields=['start'])
    p.status, p.approved_at = Plan.APPROVED, timezone.now()
    p.save(update_fields=['status', 'approved_at', 'updated_at'])
    if p.user_id and p.user_id != user.pk:
        transaction.on_commit(lambda: notify_event('mkt_plan_done', f'Đã duyệt {_label(p)}', data={'month': f'{p.month:%Y-%m}'}, people=[p.user]))


def send_back(p, user, note):
    if p.status != Plan.PENDING or not duyet.can_approve(user, p, FLOW):
        fail('Kế hoạch này không chờ bạn duyệt.')
    if not note and not p.notes:
        fail('Ghi lý do hoặc góp ý ở từng mục.')
    duyet.sign(p, FLOW, user, False, note)
    p.status, p.back_note = Plan.RETURNED, note[:500]
    p.save()
    log(user, 'mkt.plan.back', p, summary=f'Trả lại {_label(p)}', reason=note or f'{len(p.notes)} góp ý')
    transaction.on_commit(lambda: notify_event('mkt_plan_done', f'Bị trả lại: {_label(p)}', body=note, data={'month': f'{p.month:%Y-%m}'}, people=[p.user]))


def plans_waiting(user):
    return sum(duyet.can_approve(user, p, FLOW) for p in Plan.objects.filter(status=Plan.PENDING).select_related('user'))


def parse_month(raw):
    try:
        y, m = str(raw).split('-')[:2]
        return date(int(y), int(m), 1)
    except (ValueError, TypeError):
        fail('Tháng không hợp lệ.')
