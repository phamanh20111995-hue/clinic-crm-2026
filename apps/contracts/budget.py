"""Tiền Marketing xin chi so với kế hoạch tháng đã duyệt. Kế hoạch là duyệt ngân sách, đề xuất chi là xin tiền thật.

Hai phần tính riêng: nạp quảng cáo (Cài đặt mkt.expense_ads) so với tổng ngân sách các chương trình; chi khác (mkt.expense_other) so với chi phí ngoài quảng cáo."""
from datetime import date

from django.utils import timezone

from apps.cauhinh.services import get_setting

OWNER = 'CHU_DN'
OWNER_STEP = {'role': OWNER, 'label': 'Chủ doanh nghiệp'}


def kind_of(category):
    return 'ads' if category in get_setting('mkt.expense_ads') else 'other' if category in get_setting('mkt.expense_other') else None


def this_month():
    return timezone.localdate().replace(day=1)


def parse_month(raw):
    """'2027-01' hoặc '2027-01-01' -> ngày đầu tháng; trống hay sai thì tháng này."""
    try:
        return date.fromisoformat(f'{str(raw)[:7]}-01')
    except ValueError:
        return this_month()


def month_of(e):
    """Khoản cũ chưa ghi tháng: theo ngày chi, chưa chi thì theo ngày gửi."""
    return e.plan_month or (e.paid_at or timezone.localtime(e.created_at).date()).replace(day=1)


def state(kind, month, skip=None, upto=None):
    """{'has', 'plan', 'asked', 'left'}. asked: đã xin, gồm cả phiếu đang chờ. skip: phiếu đang xét.
    upto: khi duyệt bước cuối chỉ tính phiếu gửi trước nó và phiếu đã duyệt, để phiếu gửi sau không đẩy phiếu trước thành vượt."""
    from apps.marketing.models import Plan, PlanLine

    from .models import ExpenseRequest
    plan = Plan.objects.filter(month=month, status=Plan.APPROVED).first()
    total = 0
    if plan and kind == 'ads':
        total = sum(PlanLine.objects.filter(item__plan=plan).values_list('budget', flat=True))
    elif plan:
        total = sum(int(x.get('amount') or 0) for x in plan.other)
    rows = ExpenseRequest.objects.filter(category__in=get_setting(f'mkt.expense_{kind}'), is_deleted=False).exclude(status='tu_choi').exclude(pk=skip)
    asked = sum(int(e.amount) for e in rows if month_of(e) == month and (upto is None or e.status != 'cho_duyet' or e.pk < upto))
    return {'has': plan is not None, 'plan': total, 'asked': asked, 'left': total - asked}


def fits(st, amount):
    return st['has'] and amount <= st['left']


def adjust(chain, requester_role, st, amount):
    """Trong ngân sách: bỏ bước Chủ doanh nghiệp. Vượt hoặc chưa có kế hoạch: thêm bước đó. Bỏ mà không còn ai duyệt thì giữ."""
    if fits(st, amount):
        rest = [s for s in chain if s['role'] != OWNER]
        return rest if rest and get_setting('mkt.budget_skip') else chain
    if get_setting('mkt.budget_over') and requester_role != OWNER and all(s['role'] != OWNER for s in chain):
        return [*chain, dict(OWNER_STEP)]
    return chain


def needs_owner(e):
    """Duyệt xong bước cuối mà lúc này khoản đã vượt ngân sách (kế hoạch vừa đổi, phiếu trước vừa duyệt) thì phải qua Chủ doanh nghiệp."""
    kind = kind_of(e.category)
    if not kind or not get_setting('mkt.budget_over') or (e.requested_by and e.requested_by.role == OWNER):
        return False
    if any(a.role == OWNER or (a.approver and a.approver.role == OWNER) for a in e.approvals.select_related('approver')):
        return False
    return not fits(state(kind, month_of(e), skip=e.pk, upto=e.pk), int(e.amount))


def can_see(user):
    from apps.quyen.services import can
    return can(user, 'mkt.read') or can(user, 'expense.read_all')


def note(e):
    """Câu nhắc cho người duyệt."""
    kind = kind_of(e.category)
    if not kind:
        return ''
    month, over = month_of(e), None
    st = state(kind, month, skip=e.pk, upto=e.pk)
    if not st['has']:
        return f'Tháng {month:%m/%Y} chưa có kế hoạch được duyệt'
    over = int(e.amount) - st['left']
    return f'Vượt ngân sách {over:,}đ'.replace(',', '.') if over > 0 else f'Trong ngân sách, còn {-over:,}đ'.replace(',', '.')
