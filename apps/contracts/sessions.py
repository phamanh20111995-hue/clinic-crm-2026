"""MỘT chỗ duy nhất ghi / hoàn buổi liệu trình. Không nơi nào khác được tạo TreatmentSession.

- Chỉ lượt Điều trị mới tính buổi. Phải có người làm, phải thu tiền trước hay không: theo Cài đặt > Quy định lịch hẹn.
- Gói của hợp đồng nháp / bị từ chối / đã xoá: không được trừ.
- Gói hết hạn: không trừ được cho tới khi gia hạn, nếu Cài đặt chọn chặn (expiry.py).
- Hết buổi: từ chối, không ghi lố.
- Ghi lại lần nữa cho cùng lịch hẹn + gói: bỏ qua, không trừ hai lần.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cauhinh.services import get_setting

from . import expiry
from .ledger import open_ledger, post_entry, visit_doc, worker_note
from .models import TreatmentCourse, TreatmentSession


def _loi(msg):
    return ValidationError({'detail': msg})


def _ids(raw):
    try:
        return sorted({int(x) for x in (raw or [])})
    except (TypeError, ValueError):
        raise _loi('Danh sách gói liệu trình không hợp lệ.')


@transaction.atomic
def record_sessions(appt, course_ids, date=None, actor=None, workers=None):
    """Trừ 1 buổi ở mỗi gói đã chọn. workers: {id gói: người làm}, thiếu thì lấy KTV hoặc BS của lịch. Trả về số buổi vừa ghi."""
    ids, workers = _ids(course_ids), workers or {}
    if not ids or not appt.is_treatment:
        return 0
    if get_setting('appt.need_operator', appt.clinic_id) and not (appt.ktv_id or appt.bs_dieu_tri_id or all(workers.get(i) for i in ids)):
        raise _loi('Chưa chọn KTV hoặc BS điều trị cho buổi này. Chọn người làm rồi cho khách về.')

    courses = {c.id: c for c in TreatmentCourse.objects.select_for_update()
               .filter(id__in=ids, customer_id=appt.customer_id, is_deleted=False)
               .order_by('id')}
    count = 0
    for cid in ids:
        course = courses.get(cid)
        if course is None:
            raise _loi('Gói liệu trình đã chọn không còn (hợp đồng đã sửa hoặc xoá). Mở lại ô "Điều trị hôm nay" và chọn gói khác.')
        if course.sessions.filter(appointment=appt, is_deleted=False).exists():
            continue
        name, contract = course.service.name, course.contract
        if not course.usable:
            state = ('đã xoá' if contract.is_deleted else
                     contract.get_approval_status_display().lower() if contract.approval_status not in course.usable_statuses() else
                     'chưa thu đủ tiền')
            if course.order_ok:
                raise _loi(f'Gói "{name}" hết hạn ngày {course.expires_on:%d/%m/%Y} nên chưa trừ buổi được. Xin gia hạn ở hồ sơ khách, mục Gói và buổi.')
            raise _loi(f'Gói "{name}" thuộc hợp đồng {contract.contract_no} ({state}) nên chưa trừ buổi được.')
        if get_setting('appt.require_payment', appt.clinic_id) and contract.paid_total <= 0:
            raise _loi(f'Hợp đồng {contract.contract_no} chưa thu tiền nên chưa cho khách về được. Thu tiền trước.')
        if course.buoi_con_lai <= 0 and course.locked:
            raise _loi(f'Gói "{name}" đang khoá {course.locked} buổi chờ hoàn tiền (phiếu {contract.active_refund.code}). Bỏ chọn gói này, hoặc rút phiếu hoàn trước.')
        if course.buoi_con_lai <= 0:
            raise _loi(f'Gói "{name}" đã dùng hết {course.so_buoi} buổi. Bỏ chọn gói này hoặc làm hợp đồng mới.')
        open_ledger(course)
        who = workers.get(cid) or appt.ktv or appt.bs_dieu_tri
        session = TreatmentSession.objects.create(
            course=course, appointment=appt, date=date or timezone.localdate(),
            ktv=who,
        )
        post_entry(course, 'dung', -1, actor=actor, session=session, date=session.date, doc=visit_doc(appt),
                   reason=worker_note(appt, who))
        expiry.first_visit(course, session.date)
        count += 1
    return count


@transaction.atomic
def cancel_sessions(appt, actor=None, reason=''):
    """Hoàn lại các buổi đã trừ của lịch hẹn. Trả về số buổi hoàn."""
    sessions = list(TreatmentSession.objects.select_for_update().filter(appointment=appt, is_deleted=False).select_related('course'))
    for s in sessions:
        open_ledger(s.course)
        s.is_deleted = True
        s.save(update_fields=['is_deleted'])
        post_entry(s.course, 'hoan_buoi', 1, actor=actor, session=s, doc=visit_doc(appt), reason=reason)
        expiry.undo_visit(s.course, s.date)
    return len(sessions)
