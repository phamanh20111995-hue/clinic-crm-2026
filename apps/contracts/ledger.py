"""Dòng đơn hàng và SỔ BUỔI. Mọi thay đổi số buổi đi qua post_entry(), không nơi nào khác ghi sổ.

Số buổi còn lại của một gói = cộng cột `change` của gói đó trong sổ. Dòng đã ghi thì không sửa, không xoá:
sai thì ghi thêm dòng ngược lại.
"""
from django.db import transaction
from django.utils import timezone

from .models import ContractLine, SessionEntry, TreatmentCourse

SOLD = ('pending_kt', 'approved')
OLD_NOTE = 'Dữ liệu trước khi có sổ'


# ---- dòng đơn hàng
def _int(v):
    try:
        return max(0, int(float(v or 0)))
    except (TypeError, ValueError):
        return 0


def _new_lines(contract):
    from apps.inventory.models import Product
    from apps.services.models import Service
    items = [i for i in (contract.items or []) if isinstance(i, dict)]
    services = set(Service.objects.filter(id__in=[i['service_id'] for i in items if i.get('service_id')]).values_list('id', flat=True))
    products = set(Product.objects.filter(id__in=[i['product_id'] for i in items if i.get('product_id')]).values_list('id', flat=True))
    lines = []
    for n, i in enumerate(items):
        is_product = bool(i.get('product_id')) and not i.get('service_id')
        sid, pid = _int(i.get('service_id')), _int(i.get('product_id'))
        lines.append(ContractLine.objects.create(
            contract=contract, position=n, kind='product' if is_product else 'service',
            service_id=sid if sid in services else None, product_id=pid if is_product and pid in products else None,
            name=str(i.get('name') or 'Dịch vụ')[:200], qty=_int(i.get('qty') if is_product else i.get('sessions')) or 1,
            price=_int(i.get('price')), discount=_int(i.get('discount')), is_gift=bool(i.get('is_gift'))))
    return lines


@transaction.atomic
def rebuild_lines(contract):
    """Đơn NHÁP: dựng lại dòng đơn và gói liệu trình theo nội dung vừa lưu."""
    contract.courses.filter(is_deleted=False).update(is_deleted=True, line=None)
    contract.lines.all().delete()
    for line in _new_lines(contract):
        if line.service_id:
            TreatmentCourse.objects.create(contract=contract, customer=contract.customer, line=line,
                                           service_id=line.service_id, so_buoi=line.qty)


@transaction.atomic
def attach_lines(contract):
    """Đơn có từ trước khi tách dòng: tạo dòng rồi nối vào gói đang có. Không đụng vào gói. Trả True nếu vừa tạo."""
    if contract.lines.exists() or not contract.items:
        return False
    free = list(contract.courses.filter(is_deleted=False, line=None).order_by('id'))
    for line in _new_lines(contract):
        same = [c for c in free if line.service_id and c.service_id == line.service_id]
        course = next((c for c in same if c.so_buoi == line.qty), same[0] if same else None)
        if course:
            free.remove(course)
            course.line = line
            course.save(update_fields=['line'])
    return True


# ---- sổ buổi
def _add(course, kind, change, before, **kw):
    kw.setdefault('date', timezone.localdate())
    kw.setdefault('doc', course.contract.contract_no)
    actor = kw.pop('actor', None)
    return SessionEntry.objects.create(course=course, kind=kind, before=before, change=change, after=before + change,
                                       actor=actor, actor_name=(getattr(actor, 'display_name', '') or '')[:150], **kw)


def worker_note(appt, user):
    return f'{user.display_name} làm' if user else ''


@transaction.atomic
def open_ledger(course, actor=None):
    """Gói chưa có sổ: ghi dòng Mua. Gói đã làm buổi từ trước khi có sổ thì ghi bù từng buổi. Trả True nếu vừa mở."""
    course = TreatmentCourse.objects.select_for_update().select_related('contract', 'contract__created_by').get(pk=course.pk)
    contract = course.contract
    if course.is_deleted or contract.is_deleted or contract.approval_status == 'draft' or course.entries.exists():
        return False
    used = list(course.sessions.filter(is_deleted=False).select_related('appointment', 'ktv').order_by('date', 'id'))
    old = actor is None
    _add(course, 'mua', course.so_buoi, 0, actor=actor or contract.created_by, is_backfill=old, reason=OLD_NOTE if old else '',
         date=timezone.localdate(contract.created_at) if old else timezone.localdate())
    left = course.so_buoi
    for s in used:
        _add(course, 'dung', -1, left, session=s, is_backfill=True, doc=visit_doc(s.appointment),
             date=s.date or timezone.localdate(s.created_at), reason=worker_note(s.appointment, s.ktv) or OLD_NOTE)
        left -= 1
    if contract.approval_status == 'rejected' and left > 0:
        _add(course, 'huy', -left, left, actor=contract.approved_by, is_backfill=True, reason='Đơn bị từ chối',
             date=timezone.localdate(contract.approved_at or contract.created_at))
    return True


def visit_doc(appt):
    return f'Lịch {timezone.localtime(appt.scheduled_at):%d/%m %H:%M}' if appt else ''


@transaction.atomic
def post_entry(course, kind, change, actor=None, **kw):
    """Cộng hoặc trừ buổi. Khoá gói trước khi đọc số cũ nên hai người bấm cùng lúc không ghi trùng số."""
    course = TreatmentCourse.objects.select_for_update().select_related('contract').get(pk=course.pk)
    open_ledger(course)
    return _add(course, kind, change, course.so_du, actor=actor, **kw)


def open_contract(contract, actor):
    """Đơn vừa gửi duyệt: buổi khách mua vào sổ."""
    for c in contract.courses.filter(is_deleted=False):
        open_ledger(c, actor)


def close_contract(contract, kind, actor, reason):
    """Đơn bị từ chối / huỷ: buổi còn lại ra khỏi sổ."""
    for c in contract.courses.filter(is_deleted=False):
        open_ledger(c)
        if c.so_du > 0:
            post_entry(c, kind, -c.so_du, actor=actor, reason=reason)
